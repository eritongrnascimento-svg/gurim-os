"""Monta o FFmpeg da gravação: codec, qualidade, resolução, som, webcam e GIF.

Nada aqui abre a tela nem a câmera; recebe os pedidos prontos e devolve comandos. Por isso dá para
testar com uma fonte sintética.
"""
from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

from . import ajustes

EXTENSAO_PROVISORIA = "mkv"
# bits por pixel de cada quadro, no H.264; os outros codecs precisam de cerca de 60% disso
_BITS = {"baixa": 0.04, "media": 0.07, "alta": 0.12, "maxima": 0.2}
_CRF = {"h264": (28, 22, 18, 14), "hevc": (30, 26, 21, 17), "av1": (45, 35, 28, 20), "vp9": (42, 34, 27, 20)}
_NIVEIS = ("baixa", "media", "alta", "maxima")
_PROGRAMA = {
    "h264": ("libx264", ["-preset", "veryfast", "-tune", "zerolatency"]),
    "hevc": ("libx265", ["-preset", "ultrafast", "-x265-params", "log-level=error"]),
    "av1": ("libsvtav1", ["-preset", "10"]),
    "vp9": ("libvpx-vp9", ["-deadline", "realtime", "-cpu-used", "8", "-row-mt", "1", "-b:v", "0"]),
}
_NVENC = {"h264": "h264_nvenc", "hevc": "hevc_nvenc", "av1": "av1_nvenc"}


def _par(valor: float) -> int:
    return max(2, int(valor) // 2 * 2)


def tamanho_final(largura: int, altura: int, resolucao: str) -> tuple[int, int]:
    """Reduz até a altura pedida e guarda a proporção. Nunca amplia: só faria o arquivo crescer."""
    if resolucao == "original":
        return _par(largura), _par(altura)
    alvo = int(resolucao)
    menor = min(largura, altura)  # tela em pé: "1080p" é o lado menor
    if menor <= alvo:
        return _par(largura), _par(altura)
    escala = alvo / menor
    return _par(round(largura * escala)), _par(round(altura * escala))


def taxa_de_bits(codec: str, qualidade: str, largura: int, altura: int, fps: int) -> int:
    bits = largura * altura * fps * _BITS[qualidade] * (1 if codec == "h264" else 0.6)
    return int(min(80_000_000, max(1_000_000, bits)))


def candidatos(codec: str, qualidade: str, largura: int, altura: int, fps: int, placa: bool = True,
               dispositivos: list[Path] | None = None) -> list[dict]:
    """Do mais rápido para o que sempre funciona: NVIDIA, Intel, AMD/Intel (VA-API) e o processador."""
    taxa = taxa_de_bits(codec, qualidade, largura, altura, fps)
    comum = ["-b:v", str(taxa), "-maxrate", str(taxa * 3 // 2), "-bufsize", str(taxa * 2), "-g", str(fps * 2)]
    lista = []
    if placa:
        if codec in _NVENC:
            lista.append({"nome": _NVENC[codec], "init": [], "filtro": "format=nv12",
                          "video": ["-c:v", _NVENC[codec], "-preset", "p4", "-tune", "hq", *comum]})
        if dispositivos is None:
            dispositivos = sorted(Path("/dev/dri").glob("renderD*"))
        for no in dispositivos:
            lista.append({"nome": f"{codec}_qsv", "filtro": "format=nv12,hwupload=extra_hw_frames=64",
                          "init": ["-init_hw_device", f"qsv=hw:hw_any,child_device={no}", "-filter_hw_device", "hw"],
                          "video": ["-c:v", f"{codec}_qsv", *comum]})
            lista.append({"nome": f"{codec}_vaapi", "filtro": "format=nv12,hwupload",
                          "init": ["-init_hw_device", f"vaapi=va:{no}", "-filter_hw_device", "va"],
                          "video": ["-c:v", f"{codec}_vaapi", *comum]})
    nome, opcoes = _PROGRAMA[codec]
    lista.append({"nome": nome, "init": [], "filtro": "format=yuv420p",
                  "video": ["-c:v", nome, *opcoes, "-crf", str(_CRF[codec][_NIVEIS.index(qualidade)]),
                            "-g", str(fps * 2)]})
    return lista


def escolher_encoder(pref: dict, largura: int, altura: int) -> tuple[str, dict]:
    """Prova cada um com dois quadros no tamanho real: o driver pode existir e não aceitar a medida."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("FFmpeg não está instalado. Atualize o Gurim Captura para instalar o suporte de gravação.")
    fps = pref["video_fps"]
    falhas = []
    for candidato in candidatos(ajustes.codec_em_uso(pref), pref["video_qualidade"], largura, altura, fps,
                                pref["video_placa"]):
        comando = [ffmpeg, "-hide_banner", "-nostdin", "-loglevel", "error", *candidato["init"],
                   "-f", "lavfi", "-i", f"testsrc2=size={largura}x{altura}:rate={fps}", "-frames:v", "2",
                   "-vf", candidato["filtro"], *candidato["video"], "-an", "-f", "null", "-"]
        try:
            feito = subprocess.run(comando, capture_output=True, text=True, timeout=8, check=False)
        except subprocess.TimeoutExpired:
            falhas.append(f"{candidato['nome']}: o driver demorou para responder")
            continue
        if feito.returncode == 0:
            return ffmpeg, candidato
        detalhe = (feito.stderr or "").strip().splitlines()
        falhas.append(f"{candidato['nome']}: {detalhe[-1] if detalhe else 'indisponível'}")
    raise RuntimeError("Não consegui iniciar nenhum codificador de vídeo. " + "; ".join(falhas[-4:]))


def _mascara_circular(lado: int) -> Path:
    from PIL import Image, ImageDraw

    grande = Image.new("L", (lado * 4, lado * 4), 0)
    ImageDraw.Draw(grande).ellipse((0, 0, lado * 4 - 1, lado * 4 - 1), fill=255)
    with tempfile.NamedTemporaryFile(prefix="gurim-webcam-", suffix=".png", delete=False) as arquivo:
        grande.resize((lado, lado), Image.LANCZOS).save(arquivo, "PNG")
        return Path(arquivo.name)


def _filtro_webcam(pref: dict, largura: int, altura: int, indice: int, mascara: int | None) -> tuple[str, str]:
    """A câmera já no tamanho e na forma, e o ponto da tela onde ela entra."""
    tamanho = _par(min(largura * pref["webcam_tamanho"] / 100, altura * 0.8))
    margem = max(8, _par(min(largura, altura) * 0.025))
    passos = ["hflip"] if pref["webcam_espelhar"] else []
    if mascara is None:
        passos += [f"scale={tamanho}:-2", "format=yuva420p"]
        cadeia = f"[{indice}:v]{','.join(passos)}[cam]"
    else:
        passos += ["crop='min(iw,ih)':'min(iw,ih)'", f"scale={tamanho}:{tamanho}", "format=yuva420p"]
        cadeia = (f"[{indice}:v]{','.join(passos)}[quadrada];[{mascara}:v]format=gray[furo];"
                  f"[quadrada][furo]alphamerge[cam]")
    vertical, horizontal = pref["webcam_canto"].split("-")
    x = f"W-w-{margem}" if horizontal == "direito" else str(margem)
    y = f"H-h-{margem}" if vertical == "inferior" else str(margem)
    return cadeia, f"{x}:{y}"


def _audio(pref: dict) -> list[str]:
    if pref["video_formato"] == "webm":
        return ["-c:a", "libopus", "-b:a", "128k"]
    return ["-c:a", "aac", "-b:a", "160k"]


def comando(ffmpeg: str, encoder: dict, pref: dict, destino: Path, largura: int, altura: int,
            sons: list[str], webcam: list[str] | None = None, so_webcam: bool = False,
            tela: list[str] | None = None) -> tuple[list[str], list[Path]]:
    """O comando completo e os arquivos de apoio que quem chamou apaga no fim.

    tela: entrada no lugar do fluxo da tela (testes). so_webcam: a câmera é o vídeo inteiro.
    """
    fps = pref["video_fps"]
    apoio: list[Path] = []
    linha = [ffmpeg, "-hide_banner", "-loglevel", "error", *encoder["init"]]
    if so_webcam:
        if not webcam:
            raise RuntimeError("Nenhuma webcam foi encontrada.")
        linha += webcam
        espelho = "hflip," if pref["webcam_espelhar"] else ""
        filtro = f"[0:v]{espelho}scale={largura}:{altura},fps={fps},{encoder['filtro']}[v]"
        proxima = 1
    else:
        linha += tela or ["-nostdin", "-thread_queue_size", "64", "-f", "rawvideo", "-pixel_format", "bgra",
                          "-video_size", f"{largura}x{altura}", "-framerate", str(fps), "-i", "pipe:0"]
        proxima = 1
        filtro = f"[0:v]{encoder['filtro']}[v]"
        if webcam:
            linha += webcam
            camera, proxima = proxima, proxima + 1
            mascara = None
            if pref["webcam_forma"] == "circulo":
                lado = _par(min(largura * pref["webcam_tamanho"] / 100, altura * 0.8))
                furo = _mascara_circular(lado)
                apoio.append(furo)
                linha += ["-loop", "1", "-framerate", "30", "-i", str(furo)]
                mascara, proxima = proxima, proxima + 1
            cadeia, lugar = _filtro_webcam(pref, largura, altura, camera, mascara)
            # eof_action=pass: o vídeo acaba com a tela; se a câmera cair no meio, a tela continua
            filtro = f"{cadeia};[0:v][cam]overlay={lugar}:eof_action=pass,{encoder['filtro']}[v]"
    com_som = pref["video_formato"] != "gif"
    primeiros = []
    for som in sons if com_som else []:
        linha += ["-thread_queue_size", "512", "-f", "pulse", "-i", som]
        primeiros.append(proxima)
        proxima += 1
    if len(primeiros) == 2:
        filtro += (f";[{primeiros[0]}:a:0][{primeiros[1]}:a:0]"
                   "amix=inputs=2:duration=longest:dropout_transition=0:normalize=0,alimiter=limit=0.95[a]")
    linha += ["-filter_complex", filtro, "-map", "[v]"]
    if primeiros:
        linha += ["-map", "[a]" if len(primeiros) == 2 else f"{primeiros[0]}:a:0"]
    linha += encoder["video"]
    if primeiros:
        linha += _audio(pref)
        if not so_webcam:  # aqui quem encerra é a tela; na webcam é o "q", e o -shortest cortaria a fila
            linha.append("-shortest")
    if pref["video_formato"] in ("mp4", "mov"):
        if ajustes.codec_em_uso(pref) == "hevc":
            linha += ["-tag:v", "hvc1"]  # sem isso os aparelhos Apple não abrem
        linha += ["-movflags", "+faststart"]
    linha += ["-y", str(destino)]
    return linha, apoio


def montar_gif(ffmpeg: str, origem: Path, destino: Path, fps: int) -> None:
    """Duas passadas, com a paleta tirada do próprio clipe. O GIF não guarda bem mais de 25 quadros."""
    paleta = origem.with_suffix(".paleta.png")
    base = [ffmpeg, "-hide_banner", "-nostdin", "-loglevel", "error"]
    taxa = f"fps={min(fps, 25)}"
    try:
        for comando_gif in (
            [*base, "-i", str(origem), "-vf", f"{taxa},palettegen=stats_mode=diff", "-update", "1", "-frames:v", "1",
             "-y", str(paleta)],
            [*base, "-i", str(origem), "-i", str(paleta), "-lavfi",
             f"{taxa}[x];[x][1:v]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle", "-loop", "0",
             "-y", str(destino)],
        ):
            feito = subprocess.run(comando_gif, capture_output=True, text=True, check=False)
            if feito.returncode != 0:
                linhas = (feito.stderr or "").strip().splitlines()
                raise RuntimeError("Não consegui montar o GIF. " + (linhas[-1] if linhas else ""))
    finally:
        paleta.unlink(missing_ok=True)
