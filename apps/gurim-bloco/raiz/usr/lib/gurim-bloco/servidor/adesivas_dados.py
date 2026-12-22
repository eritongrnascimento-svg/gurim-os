"""Notas adesivas guardadas só neste computador, fora da pasta publicada."""
from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path

NIVEIS = ("normal", "folga", "hoje", "perto", "vencida")


def arquivo() -> Path:
    bruto = os.environ.get("ADESIVAS_ARQUIVO", "").strip()
    if bruto:
        caminho = Path(bruto).expanduser()
        caminho.parent.mkdir(parents=True, exist_ok=True)
        return caminho
    pasta = Path.home() / ".local/share/gurim-bloco"
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta / "adesivas.json"


def ler() -> list[dict]:
    caminho = arquivo()
    if not caminho.is_file():
        return []
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    notas = dados.get("notas") if isinstance(dados, dict) else None
    return list(notas) if isinstance(notas, list) else []


def viva(nota: dict) -> bool:
    """A janela da nota está aberta? (o pid gravado ainda é o processo da nota)"""
    pid = nota.get("pid")
    if not isinstance(pid, int) or pid <= 0:
        return False
    try:
        linha = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
    except OSError:
        return False
    return b"--adesiva" in linha and str(nota.get("id")).encode() in linha


def gravar(notas: list[dict]) -> None:
    caminho = arquivo()
    # Um temporário por processo: cada nota é um processo, e duas gravando juntas no mesmo .tmp
    # derrubavam uma à outra (o os.replace da primeira levava o arquivo da segunda).
    tmp = caminho.with_name(f".{caminho.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps({"notas": notas}, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, caminho)


def data_brasil(valor: str | None) -> str:
    """Prazo no calendário daqui: 16-12-2026 ou 16-12-2026 15:30."""
    prazo = instante(valor)
    if prazo is None:
        return ""
    if "T" in str(valor) or prazo.hour or prazo.minute:
        return prazo.strftime("%d-%m-%Y %H:%M")
    return prazo.strftime("%d-%m-%Y")


def instante(valor: str | None) -> datetime | None:
    if not valor:
        return None
    try:
        return datetime.fromisoformat(str(valor))
    except ValueError:
        return None


def urgencia(vence_em: str | None, agora: datetime | None = None) -> str:
    """A cor acompanha o prazo: folga, o dia, as últimas horas e o vencimento."""
    prazo = instante(vence_em)
    if prazo is None:
        return "normal"
    agora = agora or datetime.now()
    falta = (prazo - agora).total_seconds()
    if falta < 0:
        return "vencida"
    if falta <= 3 * 3600:
        return "perto"
    if falta <= 24 * 3600:
        return "hoje"
    return "folga"


# Gurim OS: a nota segue o motor "vidro fino" dos apps do Gurim (gurim_motor): cartão marinho no
# escuro, claro no tema claro, borda fina, canto de 4 px. O prazo é a cor de destaque do cartão
# (faixa, borda e rótulo) e tinge o fundo de leve. Os tons de cada tema são os estados do motor
# (m_aviso, m_perigo...), com contraste certo em cada um.
DESTAQUES = {
    True: {   # escuro
        "normal": "#8eb4ff", "folga": "#8eb4ff", "hoje": "#ffd46b", "perto": "#ffa45c", "vencida": "#ff9b9b",
    },
    False: {  # claro
        "normal": "#1F3F8F", "folga": "#1F3F8F", "hoje": "#7a5200", "perto": "#a14400", "vencida": "#9a2a20",
    },
}
FUNDO = {True: "#0A1430", False: "#f3f4f8"}
TEXTO = {True: "#e8ecf6", False: "#0c1a42"}
# Sem prazo a nota é azul (como o Bloco avisa ao criar). Quanto o prazo tinge o fundo: nada sem prazo, mais forte quanto mais perto.
TINTA = {"normal": 0.0, "folga": 0.06, "hoje": 0.12, "perto": 0.16, "vencida": 0.18}
ACABAMENTOS = ("gurim", "vidro")   # "gurim": opaco. "claro" (versões antigas) vale como opaco.


def _misturar(base: str, cor: str, quanto: float) -> str:
    a = [int(base[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(cor[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * quanto):02x}" for x, y in zip(a, b))


def cor_de(nivel: str, tema: str = "gurim", escuro: bool = True) -> dict[str, str]:
    """Cores da nota: fundo, texto, destaque (o prazo), borda e opacidade do fundo."""
    nivel = nivel if nivel in TINTA else "normal"
    destaque = DESTAQUES[escuro][nivel]
    fundo = _misturar(FUNDO[escuro], destaque, TINTA[nivel])
    vidro = tema == "vidro"
    return {
        "fundo": fundo,
        "opacidade": "0.78" if vidro else "0.97",
        "texto": TEXTO[escuro],
        "destaque": destaque,
        "borda": destaque if nivel != "normal" else ("rgba(255,255,255,0.18)" if escuro else "rgba(12,26,66,0.22)"),
    }


def cor(nivel: str) -> dict[str, str]:
    return cor_de(nivel)
