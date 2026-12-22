"""Preferências locais da captura: foto, vídeo, som, webcam e pastas.

Os valores aceitos ficam aqui, num lugar só: a janela de configurações, a página e a linha de
comando leem as mesmas listas. Valor desconhecido volta ao padrão, nunca derruba a captura.
"""
from __future__ import annotations

import re
from pathlib import Path

from . import db

FORMATOS_FOTO = (
    ("png", "PNG", "Sem perda. Bom para textos e telas."),
    ("jpg", "JPEG", "Arquivo menor, abre em qualquer lugar."),
    ("webp", "WebP", "Menor que o JPEG. Com qualidade 100 não perde nada."),
    ("avif", "AVIF", "O menor de todos. Demora mais para salvar."),
    ("tiff", "TIFF", "Sem perda, para impressão e edição."),
    ("bmp", "BMP", "Sem compressão, para programas antigos."),
    ("pdf", "PDF", "Uma página com a imagem, para documentos."),
)
COM_QUALIDADE = ("jpg", "webp", "avif", "pdf")

FORMATOS_VIDEO = (
    ("mp4", "MP4", "Abre em celular, TV e redes sociais."),
    ("mkv", "MKV", "Não se perde se a gravação for interrompida."),
    ("webm", "WebM", "Para páginas da internet."),
    ("mov", "MOV", "Para editores de vídeo e aparelhos Apple."),
    ("gif", "GIF animado", "Clipes curtos e sem som."),
)
CODECS = (
    ("auto", "Automático"),
    ("h264", "H.264 (abre em tudo)"),
    ("hevc", "H.265 / HEVC (menor)"),
    ("av1", "AV1 (o menor)"),
    ("vp9", "VP9 (internet)"),
)
# O primeiro de cada formato é o que "Automático" usa.
CODECS_DO_FORMATO = {"mp4": ("h264", "hevc", "av1"), "mkv": ("h264", "hevc", "av1", "vp9"),
                     "webm": ("vp9", "av1"), "mov": ("h264", "hevc"), "gif": ()}
RESOLUCOES = (("original", "Original"), ("2160", "4K (2160p)"), ("1440", "2K (1440p)"),
              ("1080", "Full HD (1080p)"), ("720", "HD (720p)"), ("480", "480p"))
TAXAS = (10, 15, 24, 25, 30, 48, 50, 60, 75, 120, 144)
QUALIDADES = (("baixa", "Baixa (arquivo pequeno)"), ("media", "Média"), ("alta", "Alta"),
              ("maxima", "Máxima (arquivo grande)"))
CANTOS = (("inferior-direito", "Embaixo, à direita"), ("inferior-esquerdo", "Embaixo, à esquerda"),
          ("superior-direito", "Em cima, à direita"), ("superior-esquerdo", "Em cima, à esquerda"))
FORMAS = (("retangulo", "Retângulo"), ("circulo", "Círculo"))
DISPOSITIVO = re.compile(r"^/dev/video[0-9]{1,3}$")

PADRAO = {
    "formato": "png",
    "qualidade": 90,
    "ponteiro": False,
    "decoracao": True,
    "sombra": True,
    "atraso_s": 0,
    "microfone": False,
    "aplicativos": False,
    "video_formato": "mp4",
    "video_codec": "auto",
    "video_resolucao": "original",
    "video_fps": 30,
    "video_qualidade": "media",
    "video_placa": True,
    "webcam": False,
    "webcam_dispositivo": "",
    "webcam_canto": "inferior-direito",
    "webcam_tamanho": 20,
    "webcam_forma": "retangulo",
    "webcam_espelhar": True,
    "pasta_imagens": "",
    "pasta_videos": "",
}
LOGICOS = tuple(chave for chave, valor in PADRAO.items() if isinstance(valor, bool))
PASTAS = ("pasta_imagens", "pasta_videos")
_ESCOLHAS = {
    "formato": tuple(f[0] for f in FORMATOS_FOTO),
    "video_formato": tuple(f[0] for f in FORMATOS_VIDEO),
    "video_codec": tuple(c[0] for c in CODECS),
    "video_resolucao": tuple(r[0] for r in RESOLUCOES),
    "video_qualidade": tuple(q[0] for q in QUALIDADES),
    "webcam_canto": tuple(c[0] for c in CANTOS),
    "webcam_forma": tuple(f[0] for f in FORMAS),
}
_FAIXAS = {"qualidade": (50, 100), "atraso_s": (0, 30), "webcam_tamanho": (10, 50)}


def _numero(valor, padrao: int, menor: int, maior: int) -> int:
    try:
        return min(maior, max(menor, int(valor)))
    except (TypeError, ValueError, OverflowError):
        return padrao


def normalizar(guardado: dict | None, migrar: bool = False) -> dict:
    """Ajustes válidos. Com migrar=True (ao ler), quem tinha o JPEG antigo, que era só o padrão,
    passa para PNG uma vez; quem escolher JPEG depois disso continua com JPEG."""
    atual = dict(PADRAO)
    dados = guardado or {}
    for chave in PADRAO:
        if chave in dados:
            atual[chave] = dados[chave]
    if migrar and dados and not dados.get("formato_v2"):
        atual["formato"] = "png"
    for chave, aceitos in _ESCOLHAS.items():
        if atual[chave] not in aceitos:
            atual[chave] = PADRAO[chave]
    for chave, (menor, maior) in _FAIXAS.items():
        atual[chave] = _numero(atual[chave], PADRAO[chave], menor, maior)
    fps = _numero(atual["video_fps"], PADRAO["video_fps"], TAXAS[0], TAXAS[-1])
    atual["video_fps"] = min(TAXAS, key=lambda taxa: abs(taxa - fps))
    if atual["video_codec"] != "auto" and atual["video_codec"] not in CODECS_DO_FORMATO[atual["video_formato"]]:
        atual["video_codec"] = "auto"
    if not DISPOSITIVO.fullmatch(str(atual["webcam_dispositivo"])):
        atual["webcam_dispositivo"] = ""
    for chave in PASTAS:
        texto = atual[chave] if isinstance(atual[chave], str) else ""
        atual[chave] = texto if texto.startswith("/") and "\0" not in texto else ""
    for chave in LOGICOS:
        atual[chave] = bool(atual[chave])
    atual["formato_v2"] = True
    return atual


def codec_em_uso(pref: dict) -> str:
    aceitos = CODECS_DO_FORMATO[pref["video_formato"]]
    if not aceitos:
        return "h264"  # o GIF é montado a partir de um vídeo provisório
    return pref["video_codec"] if pref["video_codec"] in aceitos else aceitos[0]


def resumo_video(pref: dict) -> str:
    """Uma linha com o que vai ser gravado: "MP4 · Full HD (1080p) · 60 quadros por segundo"."""
    nome = {f[0]: f[1] for f in FORMATOS_VIDEO}[pref["video_formato"]]
    resolucao = dict(RESOLUCOES)[pref["video_resolucao"]]
    resolucao = "resolução original" if pref["video_resolucao"] == "original" else resolucao
    return f"{nome} · {resolucao} · {pref['video_fps']} quadros por segundo"


def ler() -> dict:
    conn = db.conectar()
    try:
        return normalizar(db.cfg_get(conn, "ajustes", {}) or {}, migrar=True)
    finally:
        conn.close()


def gravar(dados: dict) -> dict:
    """Junta o que veio com o que já estava guardado: quem grava só uma opção não apaga as outras."""
    conn = db.conectar()
    try:
        with db.tx(conn):
            antes = normalizar(db.cfg_get(conn, "ajustes", {}) or {}, migrar=True)
            atual = normalizar({**antes, **dados})
            db.cfg_put(conn, "ajustes", atual)
    finally:
        conn.close()
    return atual


def pasta_escolhida(pref: dict, chave: str) -> Path | None:
    """A pasta que a pessoa escolheu, se existir e aceitar arquivos (disco externo pode ter saído)."""
    import os

    texto = pref.get(chave) or ""
    if not texto:
        return None
    pasta = Path(texto)
    return pasta if pasta.is_dir() and os.access(pasta, os.W_OK | os.X_OK) else None
