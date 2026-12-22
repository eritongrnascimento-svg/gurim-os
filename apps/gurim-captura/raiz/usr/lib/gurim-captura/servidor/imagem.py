"""Pixels crus do KWin para os formatos de foto, nomes de arquivo e pastas do usuário.

O KWin manda a imagem em cru (QImage). Os formatos abaixo são os que o compositor
usa na prática. O JPEG e o PNG saem prontos para anexar no WhatsApp.
"""
from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

from PIL import Image

# QImage::Format no Qt 6
RGB32 = 4
ARGB32 = 5
ARGB32_PREMULTIPLIED = 6
RGBX8888 = 16
RGBA8888 = 17
RGBA8888_PREMULTIPLIED = 18

NOME = re.compile(
    r"^GurimCaptura_[0-9]{4}-[0-9]{2}-[0-9]{2}_[0-9]{2}-[0-9]{2}-[0-9]{2}(?:_[0-9]+)?\.(?:png|jpg|webp|avif|tiff|bmp|pdf|mp4|mkv|webm|mov|gif)$"
)
PASTAS = {"imagens", "videos"}
VIDEOS = ("mp4", "mkv", "webm", "mov", "gif")
TIPOS = {"png": "image/png", "jpg": "image/jpeg", "webp": "image/webp", "avif": "image/avif", "tiff": "image/tiff",
         "bmp": "image/bmp", "pdf": "application/pdf", "mp4": "video/mp4", "mkv": "video/x-matroska",
         "webm": "video/webm", "mov": "video/quicktime", "gif": "image/gif"}


def pastas_usuario() -> dict[str, Path]:
    """As pastas escolhidas nos ajustes; sem escolha (ou com o disco fora), as de sempre."""
    from . import ajustes

    try:
        pref = ajustes.ler()
    except Exception:
        pref = {}
    imagens = ajustes.pasta_escolhida(pref, "pasta_imagens")
    videos = ajustes.pasta_escolhida(pref, "pasta_videos")
    if imagens is None:
        imagens = Path.home() / "Imagens" / "Gurim Captura"
        imagens.mkdir(parents=True, exist_ok=True)
    if videos is None:
        videos = Path.home() / "Vídeos" / "Gurim Captura"
        videos.mkdir(parents=True, exist_ok=True)
    return {"imagens": imagens, "videos": videos}


def formato_da_extensao(extensao: str) -> str:
    ext = extensao.lower().lstrip(".")
    ext = {"jpeg": "jpg", "jpe": "jpg", "tif": "tiff"}.get(ext, ext)
    if ext not in TIPOS:
        raise ValueError(f"Formato {extensao} não é aceito.")
    return ext


def nome_arquivo(extensao: str, quando: datetime | None = None) -> str:
    ext = formato_da_extensao(extensao)
    momento = (quando or datetime.now()).strftime("%Y-%m-%d_%H-%M-%S")
    base = f"GurimCaptura_{momento}.{ext}"
    pasta = pastas_usuario()["videos" if ext in VIDEOS else "imagens"]
    candidato = pasta / base
    n = 2
    while candidato.exists():
        candidato = pasta / f"GurimCaptura_{momento}_{n}.{ext}"
        n += 1
    return candidato.name


def caminho_seguro(pasta: str, nome: str) -> Path:
    if pasta not in PASTAS or not NOME.fullmatch(nome):
        raise ValueError("Arquivo inválido.")
    alvo = (pastas_usuario()[pasta] / nome).resolve()
    raiz = pastas_usuario()[pasta].resolve()
    if alvo.parent != raiz:
        raise ValueError("Arquivo inválido.")
    return alvo


def _desfazer_premultiplicacao(im: Image.Image) -> Image.Image:
    alfa = im.getchannel("A")
    if alfa.getextrema() == (255, 255):
        return im
    cru = bytearray(im.tobytes())
    for i in range(0, len(cru), 4):
        a = cru[i + 3]
        if a == 0:
            cru[i] = cru[i + 1] = cru[i + 2] = 0
        elif a != 255:
            cru[i] = min(255, (cru[i] * 255 + a // 2) // a)
            cru[i + 1] = min(255, (cru[i + 1] * 255 + a // 2) // a)
            cru[i + 2] = min(255, (cru[i + 2] * 255 + a // 2) // a)
    return Image.frombytes("RGBA", im.size, bytes(cru))


def raw_para_imagem(dados: bytes, largura: int, altura: int, stride: int, formato: int) -> Image.Image:
    if largura < 1 or altura < 1 or stride < largura * 4:
        raise ValueError("Medidas da captura inválidas.")
    preciso = stride * altura
    if len(dados) < preciso or preciso > 800 * 1024 * 1024:
        raise ValueError("Captura incompleta.")
    bruto = "BGRA" if formato in (RGB32, ARGB32, ARGB32_PREMULTIPLIED) else "RGBA"
    if formato not in (RGB32, ARGB32, ARGB32_PREMULTIPLIED, RGBX8888, RGBA8888, RGBA8888_PREMULTIPLIED):
        raise ValueError(f"Formato de imagem {formato} ainda não é aceito.")
    im = Image.frombytes("RGBA", (largura, altura), dados if len(dados) == preciso else dados[:preciso], "raw", bruto, stride, 1)
    if formato in (ARGB32_PREMULTIPLIED, RGBA8888_PREMULTIPLIED):
        im = _desfazer_premultiplicacao(im)
    if formato in (RGB32, RGBX8888):
        fundo = Image.new("RGBA", im.size, (0, 0, 0, 255))
        rgb = im.convert("RGB")
        fundo.paste(rgb)
        im = fundo
    return im


def png_de_imagem(im: Image.Image) -> bytes:
    from io import BytesIO

    buf = BytesIO()
    # Sem optimize: é PNG intermediário (quadros, área de transferência); os arquivos
    # finais saem por salvar_imagem, que mantém optimize=True.
    im.save(buf, "PNG")
    return buf.getvalue()


def ler_png_seguro(dados: bytes, max_bytes: int = 40_000_000) -> Image.Image:
    from io import BytesIO

    if not dados or len(dados) > max_bytes:
        raise ValueError("A imagem passa do tamanho aceito.")
    Image.MAX_IMAGE_PIXELS = 80_000_000
    im = Image.open(BytesIO(dados))
    im.load()
    if im.width * im.height > 80_000_000:
        raise ValueError("A imagem é grande demais.")
    if im.format not in ("PNG", "JPEG", "WEBP"):
        raise ValueError("Use uma imagem PNG, JPEG ou WebP.")
    return im.convert("RGBA")


def _sobre_branco(im: Image.Image) -> Image.Image:
    rgba = im.convert("RGBA")
    fundo = Image.new("RGB", im.size, (255, 255, 255))
    fundo.paste(rgba, mask=rgba.getchannel("A"))
    return fundo


def _salvar_avif(im: Image.Image, destino: Path, qualidade: int) -> None:
    """O Pillow do Ubuntu vem sem AVIF; o FFmpeg, que o pacote já exige, escreve."""
    import subprocess

    crf = round((100 - qualidade) * 0.63)  # 100 = sem perda visível (0); 50 = 32
    entrada = _sobre_branco(im)
    feito = subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "rawvideo", "-pixel_format", "rgb24",
         "-video_size", f"{entrada.width}x{entrada.height}", "-i", "pipe:0", "-frames:v", "1",
         "-vf", "scale=out_color_matrix=bt709:out_range=full,format=yuv444p", "-color_range", "pc",
         "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "iec61966-2-1",
         "-c:v", "libaom-av1", "-still-picture", "1", "-cpu-used", "8", "-row-mt", "1", "-crf", str(crf),
         "-f", "avif", "-y", str(destino)],
        input=entrada.tobytes(), capture_output=True, check=False)
    if feito.returncode != 0:
        destino.unlink(missing_ok=True)
        linhas = feito.stderr.decode(errors="replace").strip().splitlines()
        raise RuntimeError("Não consegui salvar em AVIF. " + (linhas[-1] if linhas else ""))


def salvar_imagem(im: Image.Image, destino: Path, formato: str, qualidade: int) -> None:
    destino.parent.mkdir(parents=True, exist_ok=True)
    formato = formato_da_extensao(formato)
    if formato == "jpg":
        _sobre_branco(im).save(destino, "JPEG", quality=min(95, qualidade), optimize=True, progressive=True)
    elif formato == "webp":
        im.convert("RGBA").save(destino, "WEBP", quality=qualidade, lossless=qualidade >= 100, method=4)
    elif formato == "avif":
        _salvar_avif(im, destino, qualidade)
    elif formato == "tiff":
        im.convert("RGBA").save(destino, "TIFF", compression="tiff_lzw")
    elif formato == "bmp":
        _sobre_branco(im).save(destino, "BMP")
    elif formato == "pdf":
        _sobre_branco(im).save(destino, "PDF", resolution=96.0, quality=min(95, qualidade))
    elif formato == "png":
        im.convert("RGBA").save(destino, "PNG", optimize=True)
    else:
        raise ValueError(f"{formato} não é formato de foto.")
