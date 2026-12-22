"""Faz a Captura ficar com a tecla Print e os outros atalhos de captura quando o Spectacle sai.

O KDE guarda os atalhos de cada programa no kglobalaccel. Enquanto o Spectacle estava instalado ele
ficava com Print, Meta+Shift+S etc., e a Captura ficava com as ações zeradas no kglobalshortcutsrc.
Tirar o Spectacle não devolve as teclas: o "zerado" da Captura continua valendo.

    gurim-captura --assumir-atalhos            faz uma vez por usuário (autostart), só sem o Spectacle
    gurim-captura --assumir-atalhos --simular  mostra o que faria, sem mudar nada

Regras: só põe o atalho padrão da própria Captura numa ação que esteja sem tecla; tira a tecla do
Spectacle se ela ainda estiver presa nele; uma tecla que outro programa usa fica com esse programa.
"""
from __future__ import annotations

import os
from pathlib import Path

CAPTURA = "io.github.gurim.Captura.desktop"
SPECTACLE = "org.kde.spectacle.desktop"
_CAMINHO_CAPTURA = "/component/io_github_gurim_Captura_desktop"
_PASTAS_APPS = ("/usr/share/applications", "/usr/local/share/applications")


def spectacle_instalado() -> bool:
    pastas = list(_PASTAS_APPS)
    dados = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    pastas.append(os.path.join(dados, "applications"))
    return any(os.path.exists(os.path.join(p, SPECTACLE)) for p in pastas)


def marcador() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return Path(base) / "gurim" / "captura-atalhos-assumidos"


def _teclas(lista) -> list[int]:
    return [int(k) for k in lista if int(k)]


def planejar(infos_captura, donos_de) -> list[tuple]:
    """Plano puro (testável): infos = [(acao, rotulo, comp, comp_rotulo, teclas, padrao)];
    donos_de(tecla) -> [(comp, acao, comp_rotulo, rotulo)] de quem tem a tecla agora.
    Devolve [("soltar", id_spectacle) | ("dar", id_captura, [teclas])]."""
    passos = []
    for acao, rotulo, comp, comp_rotulo, teclas, padrao in infos_captura:
        if _teclas(teclas) or not _teclas(padrao):
            continue   # já tem tecla (o usuário escolheu) ou não tem padrão
        livres = []
        for tecla in _teclas(padrao):
            donos = [d for d in donos_de(tecla) if d[0] != CAPTURA]
            if any(d[0] != SPECTACLE for d in donos):
                continue   # outro programa usa: fica com ele
            for d in donos:
                passos.append(("soltar", list(d), tecla))
            livres.append(tecla)
        if livres:
            passos.append(("dar", [comp, acao, comp_rotulo, rotulo], livres))
    return passos


def assumir(simular: bool = False, forcar: bool = False) -> str:
    if spectacle_instalado() and not forcar:
        return "O Spectacle ainda está instalado: os atalhos ficam como estão."
    if marcador().exists() and not forcar and not simular:
        return "Já feito antes."
    import dbus

    try:
        bus = dbus.SessionBus()
        ga = dbus.Interface(bus.get_object("org.kde.kglobalaccel", "/kglobalaccel"), "org.kde.KGlobalAccel")
        comp = dbus.Interface(bus.get_object("org.kde.kglobalaccel", _CAMINHO_CAPTURA), "org.kde.kglobalaccel.Component")
        infos = [(str(i[0]), str(i[1]), str(i[2]), str(i[3]), list(i[6]), list(i[7])) for i in comp.allShortcutInfos()]
    except dbus.DBusException as exc:
        return f"kglobalaccel indisponível ({exc.get_dbus_name()}): nada feito."

    def donos_de(tecla: int):
        return [(str(i[2]), str(i[0]), str(i[3]), str(i[1])) for i in ga.getGlobalShortcutsByKey(tecla)]

    passos = planejar(infos, donos_de)
    linhas = []
    for passo in passos:
        if passo[0] == "soltar":
            _tipo, dono, tecla = passo
            linhas.append(f"tirar a tecla {tecla} de {dono[0]} / {dono[1]}")
            if not simular:
                atuais = [int(k) for i in ga.getGlobalShortcutsByKey(tecla) for k in i[6]
                          if str(i[2]) == dono[0] and str(i[0]) == dono[1]]
                restantes = [k for k in atuais if k and k != tecla]
                ga.setForeignShortcut(dbus.Array(dono, signature="s"), dbus.Array(restantes, signature="i"))
        else:
            _tipo, ident, teclas = passo
            linhas.append(f"dar {teclas} a {ident[1]}")
            if not simular:
                ga.setForeignShortcut(dbus.Array(ident, signature="s"), dbus.Array(teclas, signature="i"))
    if not simular:
        m = marcador()
        m.parent.mkdir(parents=True, exist_ok=True)
        m.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    return "\n".join(linhas) or "Nada a mudar."
