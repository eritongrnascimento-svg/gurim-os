"""Gurim Segurança: programas instalados para o firewall (modo simples, "Liberar programa").

O ufw não filtra por programa, só por porta. Então, para cada programa do menu (apps de verdade,
sem os serviços do sistema), o Gurim descobre as portas assim:
  1. perfil do ufw com o mesmo nome (ex.: KDE Connect) → regra "app" do ufw;
  2. portas conhecidas de programas comuns (tabela abaixo);
  3. portas que o programa está escutando agora (ss + cgroup do processo: o Plasma põe cada app numa
     unidade app-<id>-….scope, inclusive os Flatpak), quando ele está aberto.
Sem nenhum dos três, a interface pede para abrir o programa e procurar de novo.
Roda como o usuário (nada aqui precisa de root).
"""
import ipaddress
import os
import re
import subprocess

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio  # noqa: E402

# trecho do id/executável (minúsculo) → [(porta, proto)]; portas de entrada que o programa precisa
CONHECIDOS = [
    (("steam",), [("27031:27036", "udp"), ("27036:27037", "tcp")], "Remote Play e transferência na rede"),
    (("kdeconnect",), [("1714:1764", "tcp"), ("1714:1764", "udp")], ""),
    (("syncthing",), [("22000", "tcp"), ("22000", "udp"), ("21027", "udp")], ""),
    (("localsend",), [("53317", "tcp"), ("53317", "udp")], ""),
    (("warpinator",), [("42000", "tcp"), ("42000", "udp"), ("42001", "tcp")], ""),
    (("transmission",), [("51413", "tcp"), ("51413", "udp")], ""),
    (("spotify",), [("57621", "tcp"), ("57621", "udp")], "dispositivos na rede"),
    (("obs", "obsproject"), [("4455", "tcp")], "controle remoto (WebSocket)"),
    (("jellyfin",), [("8096", "tcp")], ""),
    (("plex",), [("32400", "tcp")], ""),
    (("sunshine",), [("47984:47990", "tcp"), ("48010", "tcp"), ("47998:48000", "udp"), ("48010", "udp")], ""),
    (("minecraft", "prismlauncher", "polymc", "atlauncher"), [("25565", "tcp"), ("25565", "udp")],
     "servidor Minecraft"),
    (("mumble",), [("64738", "tcp"), ("64738", "udp")], ""),
    (("teamspeak",), [("9987", "udp")], ""),
    (("ktorrent",), [("6881", "tcp"), ("6881", "udp")], ""),
]
# categorias de ferramenta do sistema (não são "programas" para o usuário liberar)
SISTEMA = {"Settings", "System", "Monitor", "PackageManager", "Security"}
ESPECIAIS = {"systemsettings", "kcm_", "org.kde.kinfocenter", "gurim-seguranca", "gurim-update", "polkit"}


def _id_sem_desktop(app):
    return (app.get_id() or "")[:-len(".desktop")] if (app.get_id() or "").endswith(".desktop") else (app.get_id() or "")


def programas():
    """[{id, nome, icone(Gio.Icon|None), exe, chave}] dos apps do menu, em ordem alfabética."""
    vistos, res = set(), []
    for app in Gio.AppInfo.get_all():
        if not isinstance(app, Gio.DesktopAppInfo) or not app.should_show():
            continue
        id_ = _id_sem_desktop(app)
        cats = set(filter(None, (app.get_categories() or "").split(";")))
        if (cats & SISTEMA and not cats & {"Game", "Network", "AudioVideo"}) or any(e in id_ for e in ESPECIAIS):
            continue
        nome = app.get_display_name() or app.get_name() or id_
        if nome.lower() in vistos:
            continue
        vistos.add(nome.lower())
        exe = os.path.basename(app.get_executable() or "")
        res.append({"id": id_, "nome": nome, "icone": app.get_icon(), "exe": exe,
                    "chave": f"{id_} {exe} {app.get_string('X-Flatpak') or ''}".lower()})
    return sorted(res, key=lambda p: p["nome"].lower())


def perfil_ufw(prog, perfis):
    """Perfil do ufw com o nome do programa (ex.: "KDE Connect"), ou ""."""
    nome = re.sub(r"\W", "", prog["nome"].lower())
    for p in perfis:
        if re.sub(r"\W", "", p.lower()) == nome:
            return p
    return ""


def conhecidas(prog):
    for trechos, portas, nota in CONHECIDOS:
        if any(t in prog["chave"] for t in trechos):
            return portas, nota
    return [], ""


def _unidade(pid):
    try:
        with open(f"/proc/{pid}/cgroup", encoding="utf-8") as f:
            return f.read().lower()
    except OSError:
        return ""


def escutando(prog):
    """[(porta, proto)] que o programa (aberto agora) escuta para fora da máquina."""
    try:
        saida = subprocess.run(["ss", "-tulpnH"], capture_output=True, text=True, timeout=10,
                               env={**os.environ, "LC_ALL": "C"}).stdout
    except (OSError, subprocess.TimeoutExpired):
        return []
    id_ = prog["id"].lower()
    exe = prog["exe"].lower()[:15]   # o kernel corta o nome do processo em 15 letras
    achadas = []
    for linha in saida.splitlines():
        p = linha.split()
        m = re.search(r'users:\(\("([^"]+)",pid=(\d+)', linha)
        if len(p) < 5 or not m or (p[0] == "tcp" and p[1] != "LISTEN"):
            continue
        cg = _unidade(m.group(2))
        if not ((id_ and (f"app-{id_}" in cg or f"app-flatpak-{id_}" in cg)) or (exe and m.group(1).lower() == exe)):
            continue
        end, _, porta = p[4].rpartition(":")
        end = end.strip("[]").split("%")[0]
        try:
            ip = ipaddress.ip_address(end) if end not in ("*", "") else None
        except ValueError:
            ip = None
        if ip is not None and (ip.is_loopback or ip.is_multicast):
            continue   # só a própria máquina, ou descoberta em grupo: não precisa de regra
        if not porta.isdigit() or int(porta) >= 32768:
            continue   # porta temporária (muda a cada vez que o programa abre)
        if (porta, p[0]) not in achadas:
            achadas.append((porta, p[0]))
    return sorted(achadas, key=lambda x: (int(x[0]), x[1]))


def portas_do(prog, perfis):
    """(perfil_ufw, [(porta, proto)], origem, nota). origem: "perfil" | "conhecidas" | "aberto" | ""."""
    perfil = perfil_ufw(prog, perfis)
    if perfil:
        return perfil, [], "perfil", ""
    portas, nota = conhecidas(prog)
    if portas:
        return "", portas, "conhecidas", nota
    portas = escutando(prog)
    return "", portas, "aberto" if portas else "", ""


def texto_portas(portas):
    junto = {}
    for porta, proto in portas:
        junto.setdefault(porta, []).append(proto.upper())
    return ", ".join(f"{p} ({'/'.join(sorted(v))})" for p, v in junto.items())
