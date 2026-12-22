"""OCR sob demanda. O Paddle fica no pacote ocr_paddle e só acorda neste botão."""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
import threading
from pathlib import Path

from PIL import Image

from . import config

PACOTE = Path("/home/marceloalmeidav15/Documentos/Gurim OS - APPs/01 - Gurim Camera/PACOTES_CAMERA/ocr_paddle")
PYTHON = PACOTE / ".venv" / "bin" / "python"
WORKER = config.RAIZ / "servidor" / "ocr_worker.py"

_trava = threading.Lock()
_proc: subprocess.Popen | None = None


def recortar(im: Image.Image, a, b, folga: int = 8) -> Image.Image | None:
    """Recorte do parágrafo marcado. A folga evita cortar a borda das letras."""
    x1, y1 = a
    x2, y2 = b
    x, y = int(min(x1, x2)), int(min(y1, y2))
    largura, altura = int(abs(x2 - x1)), int(abs(y2 - y1))
    if largura < 8 or altura < 8:
        return None
    x0 = max(0, x - folga)
    y0 = max(0, y - folga)
    x1b = min(im.width, x + largura + folga)
    y1b = min(im.height, y + altura + folga)
    if x1b - x0 < 8 or y1b - y0 < 8:
        return None
    return im.crop((x0, y0, x1b, y1b))


def interpretar_saida(saida: str) -> tuple[str, float | None]:
    dados = json.loads(saida)
    if dados.get("erro"):
        raise RuntimeError(str(dados["erro"]))
    confianca = dados.get("confidence")
    return str(dados.get("text") or ""), confianca if isinstance(confianca, (int, float)) else None


def _ambiente() -> dict[str, str]:
    env = os.environ.copy()
    env.update(
        {
            "GURIM_OCR_RAIZ": str(PACOTE),
            "PYTHONUNBUFFERED": "1",
            "HF_HUB_OFFLINE": "1",
            "TRANSFORMERS_OFFLINE": "1",
            "PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK": "True",
            "OCR_DEVICE": "cpu",
            "OCR_CPU_THREADS": "4",
        }
    )
    return env


def _abrir() -> subprocess.Popen:
    if not PYTHON.is_file():
        raise RuntimeError("O leitor de texto ainda não está instalado no pacote ocr_paddle.")
    proc = subprocess.Popen(
        [str(PYTHON), str(WORKER)],
        cwd=str(PACOTE),
        env=_ambiente(),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert proc.stdout is not None
    linha = proc.stdout.readline()
    if proc.poll() is not None or not linha:
        erro = ""
        if proc.stderr is not None:
            erro = proc.stderr.read()[-800:]
        raise RuntimeError(erro.strip() or "O leitor de texto não iniciou.")
    dados = json.loads(linha)
    if dados.get("erro"):
        raise RuntimeError(str(dados["erro"]))
    return proc


def _motor() -> subprocess.Popen:
    global _proc
    with _trava:
        if _proc is None or _proc.poll() is not None:
            _proc = _abrir()
        return _proc


def ler_imagem(im: Image.Image) -> tuple[str, float | None]:
    with tempfile.NamedTemporaryFile(prefix="gurim-ocr-", suffix=".png", delete=False) as bruto:
        caminho = Path(bruto.name)
    try:
        im.convert("RGB").save(caminho, "PNG")
        proc = _motor()
        assert proc.stdin is not None and proc.stdout is not None
        with _trava:
            proc.stdin.write(str(caminho) + "\n")
            proc.stdin.flush()
            linha = proc.stdout.readline()
        if not linha:
            raise RuntimeError("O leitor de texto fechou antes de responder.")
        return interpretar_saida(linha)
    finally:
        caminho.unlink(missing_ok=True)


def encerrar() -> None:
    global _proc
    with _trava:
        proc = _proc
        _proc = None
    if proc is None or proc.poll() is not None:
        return
    try:
        if proc.stdin is not None:
            proc.stdin.write("sair\n")
            proc.stdin.flush()
            proc.wait(timeout=3)
    except Exception:
        proc.kill()
