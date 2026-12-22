"""Lê uma foto com o PP-OCRv6 tiny do pacote ocr_paddle.

Roda no Python desse pacote, não no do Gurim Captura. Só usa os modelos
que já estão na pasta. Se o modelo local falhar, não baixa outro.
"""
from __future__ import annotations

import json
import os
import statistics
import sys
from pathlib import Path

RAIZ = Path(
    os.environ.get(
        "GURIM_OCR_RAIZ",
        "/home/marceloalmeidav15/Documentos/Gurim OS - APPs/01 - Gurim Camera/PACOTES_CAMERA/ocr_paddle",
    )
)


def _preparar() -> None:
    os.environ["HOME"] = str(RAIZ)
    os.environ["USERPROFILE"] = str(RAIZ)
    os.environ["OCR_CPU_THREADS"] = "4"
    os.environ["OMP_NUM_THREADS"] = "4"
    os.environ["OPENBLAS_NUM_THREADS"] = "4"
    os.environ["MKL_NUM_THREADS"] = "4"
    os.environ["XDG_CACHE_HOME"] = str(RAIZ / ".cache")
    os.environ["PADDLE_PDX_CACHE_HOME"] = str(RAIZ / ".paddlex")
    os.environ["PADDLEX_HOME"] = str(RAIZ / ".paddlex")
    os.environ["PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK"] = "True"
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    os.environ["FLAGS_use_mkldnn"] = "0"
    os.chdir(RAIZ)
    sys.path.insert(0, str(RAIZ))


def _motor():
    from paddleocr import PaddleOCR

    det = RAIZ / ".paddlex" / "official_models" / "PP-OCRv6_tiny_det"
    rec = RAIZ / ".paddlex" / "official_models" / "PP-OCRv6_tiny_rec"
    for pasta in (det, rec):
        if not (pasta / "inference.pdiparams").is_file():
            raise RuntimeError(f"Modelo OCR local não encontrado: {pasta}")
    return PaddleOCR(
        lang="pt",
        device="cpu",
        cpu_threads=4,
        enable_mkldnn=False,
        text_detection_model_name="PP-OCRv6_tiny_det",
        text_detection_model_dir=str(det),
        text_recognition_model_name="PP-OCRv6_tiny_rec",
        text_recognition_model_dir=str(rec),
        use_doc_orientation_classify=False,
        use_doc_unwarping=False,
        use_textline_orientation=False,
    )


def _ler(motor, caminho: Path) -> tuple[str, float | None]:
    from app import collect_result

    resultado = motor.predict(str(caminho)) if hasattr(motor, "predict") else motor.ocr(str(caminho), cls=False)
    textos, notas = collect_result(resultado)
    confianca = round(statistics.mean(notas), 2) if notas else None
    return "\n".join(textos), confianca


def _linha(dados: dict) -> None:
    print(json.dumps(dados, ensure_ascii=False), flush=True)


def main() -> int:
    _preparar()
    try:
        motor = _motor()
    except Exception as exc:
        _linha({"erro": str(exc)})
        return 1
    _linha({"pronto": True})
    for bruta in sys.stdin:
        caminho = bruta.strip()
        if not caminho or caminho == "sair":
            break
        try:
            texto, confianca = _ler(motor, Path(caminho))
            _linha({"text": texto, "confidence": confianca})
        except Exception as exc:
            _linha({"erro": str(exc)})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
