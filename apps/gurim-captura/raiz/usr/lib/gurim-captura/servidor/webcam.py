"""Webcams do computador: lista, teste e o pedaço do FFmpeg que as lê.

A câmera só abre enquanto se grava ou se testa. O celular ligado pela Câmera do Gurim aparece aqui
como mais uma webcam (câmera virtual), porque entrega vídeo do mesmo jeito.
"""
from __future__ import annotations

import fcntl
import os
import shutil
import struct
import subprocess
from pathlib import Path

_QUERYCAP = 0x80685600          # VIDIOC_QUERYCAP: struct v4l2_capability, 104 bytes
_CAPTURA = 0x1 | 0x1000         # VIDEO_CAPTURE, simples ou multiplano
_TEM_DEVICE_CAPS = 0x80000000


def _captura_video(caminho: str) -> bool:
    """Uma webcam cria mais de um /dev/video; só um deles entrega imagem."""
    try:
        fd = os.open(caminho, os.O_RDWR | os.O_NONBLOCK)
    except OSError:
        return False
    try:
        bruto = fcntl.ioctl(fd, _QUERYCAP, bytes(104))
    except OSError:
        return False
    finally:
        os.close(fd)
    gerais, do_no = struct.unpack_from("II", bruto, 84)
    return bool((do_no if gerais & _TEM_DEVICE_CAPS else gerais) & _CAPTURA)


def listar(raiz: Path = Path("/sys/class/video4linux")) -> list[tuple[str, str]]:
    """[("/dev/video0", "Nome da câmera"), ...]"""
    achadas = []
    try:
        nos = sorted(raiz.glob("video*"), key=lambda no: int(no.name[5:]) if no.name[5:].isdigit() else 999)
    except OSError:
        return []
    for no in nos:
        caminho = f"/dev/{no.name}"
        if not _captura_video(caminho):
            continue
        try:
            nome = (no / "name").read_text(encoding="utf-8", errors="replace").strip()
        except OSError:
            nome = ""
        achadas.append((caminho, nome or no.name))
    return achadas


def escolher(preferida: str) -> str:
    """A câmera escolhida, se estiver ligada; senão a primeira. "" quando não há nenhuma."""
    caminhos = [caminho for caminho, _nome in listar()]
    if preferida in caminhos:
        return preferida
    return caminhos[0] if caminhos else ""


def entrada(dispositivo: str, tentar_mjpeg: bool = True) -> list[str]:
    """Entrada do FFmpeg. MJPEG é o que as webcams entregam em HD a 30 quadros."""
    formato = ["-input_format", "mjpeg", "-video_size", "1280x720"] if tentar_mjpeg else []
    return ["-thread_queue_size", "512", "-f", "v4l2", *formato, "-i", dispositivo]


def explicar(texto: str) -> str:
    """Troca a mensagem do driver por uma que diz o que fazer."""
    baixo = texto.lower()
    if "device or resource busy" in baixo:
        return "A webcam está em uso por outro programa. Feche-o e tente de novo."
    if "permission denied" in baixo:
        return "Este usuário não tem permissão para usar a webcam."
    if "no such file or directory" in baixo or "no such device" in baixo:
        return "A webcam foi desligada."
    return texto


def entrada_que_funciona(dispositivo: str) -> list[str]:
    """Prova a câmera com um quadro: em HD com MJPEG e, se ela não tiver, no modo padrão dela."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("FFmpeg não está instalado.")
    ultimo = ""
    for mjpeg in (True, False):
        pedido = entrada(dispositivo, mjpeg)
        try:
            feito = subprocess.run([ffmpeg, "-hide_banner", "-nostdin", "-loglevel", "error", *pedido,
                                    "-frames:v", "1", "-f", "null", "-"],
                                   capture_output=True, text=True, timeout=8, check=False)
        except subprocess.TimeoutExpired:
            ultimo = "A webcam não mandou imagem."
            continue
        if feito.returncode == 0:
            return pedido
        linhas = (feito.stderr or "").strip().splitlines()
        ultimo = linhas[-1] if linhas else "A webcam não abriu."
        if "busy" in ultimo.lower():
            break
    raise RuntimeError(explicar(ultimo))


def fotografar(dispositivo: str, largura: int = 480) -> bytes:
    """Um quadro em PNG, para o botão Testar. Espera um pouco: o primeiro costuma sair escuro."""
    ffmpeg = shutil.which("ffmpeg") or "ffmpeg"
    pedido = entrada_que_funciona(dispositivo)
    try:
        feito = subprocess.run([ffmpeg, "-hide_banner", "-nostdin", "-loglevel", "error", *pedido,
                                "-vf", f"select=gte(n\\,8),scale={largura}:-2", "-frames:v", "1",
                                "-f", "image2pipe", "-c:v", "png", "-"],
                               capture_output=True, timeout=12, check=False)
    except subprocess.TimeoutExpired:
        raise RuntimeError("A webcam não mandou imagem.") from None
    if feito.returncode != 0 or not feito.stdout:
        linhas = feito.stderr.decode(errors="replace").strip().splitlines()
        raise RuntimeError(explicar(linhas[-1] if linhas else "A webcam não mandou imagem."))
    return feito.stdout
