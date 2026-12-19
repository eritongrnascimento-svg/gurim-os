"""Gurim Smart, lado do PC: o celular pareado controla o computador (protocolo v1, recurso "comandos").

Rotas (todas pareadas, ver gurim_smart_servico):
  GET  /v1/estado              resumo do PC: tempo ligado, memória, disco, bateria, volume, o que está tocando,
                               atualizações e se falta reiniciar
  GET  /v1/comandos            os comandos que este PC aceita agora (cada um com grupo, nome e se pede confirmação)
  POST /v1/comandos/<id>       {"valor": ...} executa; responde {"ok", "msg", ...}
  GET  /v1/apps                programas abertos que o celular pode encerrar

Regras de segurança:
- Só um aparelho pareado, com os comandos ligados no Gurim Smart do PC ("comandos": false desliga por aparelho).
- Nada de comando livre: cada id é uma função daqui, sem texto vindo do celular na linha de comando
  (o texto da área de transferência entra pela entrada padrão do wl-copy).
- Energia (reiniciar, desligar, sair, suspender): aviso no PC com "Cancelar" por ATRASO_ENERGIA segundos.
  Reiniciar e desligar passam pelo Plasma (org.kde.Shutdown): a sessão é salva como no menu.
- Encerrar app: só processos do próprio usuário, fora da lista do que mantém a sessão de pé.
- Nada que peça senha de administrador. "Atualizar pacotes" usa a ação system-update do PackageKit (sem senha
  para o grupo sudo na sessão ativa) e segue as regras do Gurim Update: risco alto só se o celular pedir, nada
  é removido. Versão nova do sistema (ISO) e apps fora do repositório continuam no Gurim Update do PC.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

ATRASO_ENERGIA = 15            # segundos para cancelar no PC
LIMITE_TEXTO = 20000           # área de transferência
MPRIS = "org.mpris.MediaPlayer2"

# o que nunca aparece em "Apps abertos" (a sessão, o som, o próprio Smart…)
PROTEGIDOS = {
    "systemd", "sd-pam", "dbus-daemon", "dbus-broker", "dbus-broker-launch", "kwin_wayland", "kwin_x11", "kwin_wayland_wrapper",
    "plasmashell", "ksmserver", "kded6", "kded5", "kglobalacceld", "kactivitymanagerd", "startplasma-wayland",
    "startplasma-x11", "plasma_session", "xdg-desktop-portal", "xdg-desktop-portal-kde", "xdg-desktop-portal-gtk",
    "xdg-document-portal", "xdg-permission-store", "pipewire", "pipewire-pulse", "wireplumber", "Xwayland",
    "polkit-kde-authentication-agent-1", "org_kde_powerdevil", "kwalletd6", "kwalletd5", "baloo_file", "gmenudbusmenuproxy",
    "xembedsniproxy", "kaccess", "gurim-smart", "python3", "bash", "sh", "zsh", "fish", "sddm", "at-spi-bus-launcher",
    "at-spi2-registryd", "gvfsd", "gvfsd-fuse", "gvfs-udisks2-volume-monitor", "ksecretd", "kscreen_backend_launcher",
    "kdeconnectd", "agent", "gpg-agent", "ssh-agent", "flatpak-portal", "flatpak-session-helper", "bwrap", "dconf-service",
    "obexd", "ibus-daemon", "fcitx5", "gurim-layout", "gurim-tema-vigia",
}


def _rodar(cmd: list[str], entrada: str | None = None, tempo: float = 5) -> subprocess.CompletedProcess | None:
    try:
        return subprocess.run(cmd, input=entrada, capture_output=True, text=True, timeout=tempo)
    except (OSError, subprocess.SubprocessError):
        return None


def _ok(cmd: list[str], **kw) -> bool:
    r = _rodar(cmd, **kw)
    return bool(r) and r.returncode == 0


def _bus_json(*args: str):
    r = _rodar(["busctl", "--user", "--json=short", *args], tempo=3)
    if not r or r.returncode != 0 or not r.stdout.strip():
        return None
    try:
        return json.loads(r.stdout).get("data")
    except ValueError:
        return None


def _bus(*args: str) -> bool:
    return _ok(["busctl", "--user", *args], tempo=5)


def _avisar(titulo: str, texto: str) -> None:
    if os.environ.get("GURIM_SMART_SEM_AVISO"):
        return
    subprocess.Popen(["notify-send", "-a", "Gurim Smart", "-i", "gurim-smart", titulo, texto],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


# ── estado ────────────────────────────────────────────────────────────────
def _players() -> list[str]:
    nomes = _bus_json("call", "org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "ListNames")
    return [n for n in (nomes[0] if nomes else []) if n.startswith(MPRIS + ".")]


def _player() -> tuple[str, str] | None:
    """O player que está tocando; senão o pausado; senão o primeiro."""
    melhor = None
    for n in _players():
        st = _bus_json("get-property", n, "/org/mpris/MediaPlayer2", MPRIS + ".Player", "PlaybackStatus") or ""
        if st == "Playing":
            return n, st
        if melhor is None or (st == "Paused" and melhor[1] != "Paused"):
            melhor = (n, st)
    return melhor


def tocando() -> dict | None:
    p = _player()
    if not p:
        return None
    meta = _bus_json("get-property", p[0], "/org/mpris/MediaPlayer2", MPRIS + ".Player", "Metadata") or {}
    v = lambda k: (meta.get(k) or {}).get("data")
    artista = v("xesam:artist")
    nome = _bus_json("get-property", p[0], "/org/mpris/MediaPlayer2", MPRIS, "Identity") or p[0].rsplit(".", 1)[-1]
    return {"player": nome, "status": {"Playing": "tocando", "Paused": "pausado"}.get(p[1], "parado"),
            "titulo": (v("xesam:title") or "")[:120], "artista": ", ".join(artista)[:120] if isinstance(artista, list) else ""}


def volume() -> dict | None:
    r = _rodar(["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"])
    m = re.search(r"Volume:\s*([\d.]+)", r.stdout) if r and r.returncode == 0 else None
    return {"nivel": round(float(m.group(1)) * 100), "mudo": "MUTED" in r.stdout} if m else None


def _memoria() -> dict:
    info = {}
    try:
        for linha in open("/proc/meminfo"):
            k, v = linha.split(":", 1)
            info[k] = int(v.split()[0])
    except OSError:
        return {}
    total, livre = info.get("MemTotal", 0), info.get("MemAvailable", 0)
    return {"total_mb": total // 1024, "usada_pct": round(100 * (total - livre) / total) if total else 0}


def _bateria() -> dict | None:
    for p in Path("/sys/class/power_supply").glob("*"):
        try:
            if (p / "type").read_text().strip() == "Battery" and (p / "capacity").exists():
                return {"nivel": int((p / "capacity").read_text()),
                        "carregando": (p / "status").read_text().strip() in ("Charging", "Full")}
        except (OSError, ValueError):
            continue
    return None


def _tempo_ligado() -> int:
    try:
        return int(float(open("/proc/uptime").read().split()[0]))
    except (OSError, ValueError):
        return 0


def _versao_gurim() -> str:
    try:
        for linha in open("/etc/os-release"):
            if linha.startswith("VERSION="):
                return linha.split("=", 1)[1].strip().strip('"')
    except OSError:
        pass
    return ""


# ── atualizações ──────────────────────────────────────────────────────────
# Procurar: o levantamento do próprio Gurim Update (APT + Flatpak + apps do Gurim), num processo à parte
# (este arquivo com --levantar), sem abrir janela nenhuma; o resultado vai para o celular pelo /v1/estado.
# Atualizar: sistema pelo PackageKit (ação system-update, liberada sem senha para quem é do grupo sudo na sessão
# ativa), apps Flatpak e apps do Gurim (que vêm pelo repositório gurim-apt, então entram com o sistema).
# Igual ao Gurim Update: o que é de risco alto (kernel, NVIDIA, Plasma) só entra se o celular pedir, e nada
# é removido: se o apt quiser remover algum pacote, o sistema fica para o Gurim Update no PC.
GURIM_UPDATE = os.environ.get("GURIM_SMART_GURIM_UPDATE", "/usr/bin/gurim-update")
_atual: dict = {"total": None, "quando": 0.0, "rodando": False, "grupos": [], "remover": [], "erro": None}
_atual_trava = threading.Lock()
_tarefa: dict = {"rodando": False, "etapa": "", "pct": None, "resultado": None, "quando": 0.0}
_tarefa_trava = threading.Lock()


def _ajudante(args: list[str], tempo: float, linha=None) -> tuple[int, str]:
    """Roda este arquivo como programa (modos --levantar e --pk-atualizar); linha(texto) recebe cada linha."""
    try:
        p = subprocess.Popen([sys.executable or "python3", os.path.abspath(__file__), *args], stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, text=True, start_new_session=True)
    except OSError:
        return 127, ""
    fim, saida = time.monotonic() + tempo, []
    for l in p.stdout:
        saida.append(l)
        if linha:
            linha(l.rstrip("\n"))
        if time.monotonic() > fim:
            p.kill()
            break
    return p.wait(), "".join(saida)


def _levantar_lista(listas: bool = False) -> dict:
    """{"grupos": [{id, nome, risco, itens: [[nome, antiga, nova]]}], "remover": [...], "erro"}."""
    cod, saida = _ajudante(["--levantar"] + (["--listas"] if listas else []), 600)
    try:
        return json.loads(saida.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"grupos": [], "remover": [], "erro": "O Gurim Update não respondeu." if cod else "Resposta estranha."}


def _guardar_levantamento(lev: dict) -> None:
    with _atual_trava:
        _atual.update(total=None if lev.get("erro") and not lev.get("grupos") else sum(len(g["itens"]) for g in lev["grupos"]),
                      grupos=lev.get("grupos", []), remover=lev.get("remover", []), erro=lev.get("erro"),
                      quando=time.time(), rodando=False)


def atualizacoes(forcar: bool = False) -> dict:
    """Começa um levantamento em segundo plano (no máximo de hora em hora, ou já se forcar) e diz o que se sabe."""
    with _atual_trava:
        if not _atual["rodando"] and not _tarefa["rodando"] and os.path.exists(GURIM_UPDATE) \
                and (forcar or time.time() - _atual["quando"] > 3600):
            _atual["rodando"] = True
            threading.Thread(target=lambda: _guardar_levantamento(_levantar_lista(listas=forcar)), daemon=True).start()
        return _resumo_atualizacoes()


def _resumo_atualizacoes() -> dict:
    grupos = [{"nome": g["nome"], "risco": g["risco"], "total": len(g["itens"]),
               "itens": [i[0] for i in g["itens"][:8]]} for g in _atual["grupos"]]
    t = dict(_tarefa)
    return {"total": _atual["total"], "conferido_em": _atual["quando"] or None, "conferindo": _atual["rodando"],
            "grupos": grupos, "erro": _atual["erro"],
            "tarefa": {"rodando": t["rodando"], "etapa": t["etapa"], "pct": t["pct"], "resultado": t["resultado"],
                       "quando": t["quando"] or None}}


def _conferir() -> dict:
    with _atual_trava:
        rodando = _atual["rodando"]
    if _tarefa["rodando"]:
        return {"ok": False, "msg": "O computador está atualizando agora. Espere terminar."}
    a = atualizacoes(forcar=not rodando)
    return {"ok": True, "msg": "Procurando atualizações no computador. A resposta aparece aqui.", "atualizacoes": a}


APT_FORA = {"flatpak", "gurim"}       # grupos do Gurim Update que não são do APT


def _pk_atualizar(nomes: list[str], etapa) -> tuple[bool, str]:
    cod, saida = _ajudante(["--pk-atualizar", *nomes], 3 * 3600,
                           lambda l: etapa(None, int(l[4:])) if l.startswith("pct ") and l[4:].isdigit() else None)
    ultima = (saida.strip().splitlines() or [""])[-1]
    return cod == 0, "" if cod == 0 else (ultima[5:] if ultima.startswith("erro ") else "o PackageKit não terminou")


def _flatpak_atualizar() -> tuple[bool, str]:
    r = _rodar(["flatpak", "update", "-y", "--noninteractive"], tempo=1800)
    ok = bool(r) and r.returncode == 0
    return ok, "" if ok else ((r.stderr.strip().splitlines() or ["falhou"])[-1] if r else "não respondeu")


def _atualizar_tudo(com_alto: bool, quem: str) -> None:
    def etapa(texto, pct=None):
        with _tarefa_trava:
            if texto is not None:
                _tarefa["etapa"] = texto
            _tarefa["pct"] = pct
    feitos, ficaram, erros = [], [], []
    try:
        etapa("Procurando o que atualizar…")
        lev = _levantar_lista(listas=True)
        if lev.get("erro") and not lev.get("grupos"):
            erros.append(lev["erro"])
        apt, flatpak = [], False
        for g in lev.get("grupos", []):
            if g["id"] == "flatpak":
                flatpak = True
            elif g["id"] in APT_FORA:
                continue
            elif g["risco"] == "alto" and not com_alto:
                ficaram.append(f"{g['nome']} ({len(g['itens'])})")
            else:
                apt += [i[0] for i in g["itens"]]
        if apt and lev.get("remover"):
            ficaram.append("Sistema: o apt removeria " + ", ".join(r[0] for r in lev["remover"][:5]))
            apt = []
        if apt:
            etapa(f"Atualizando {len(apt)} pacote(s) do sistema…", 0)
            ok, erro = _pk_atualizar(apt, etapa)
            (feitos if ok else erros).append(f"Sistema: {len(apt)} pacote(s)" if ok else f"Sistema: {erro}")
        if flatpak and shutil.which("flatpak"):
            etapa("Atualizando os apps Flatpak…", None)
            ok, erro = _flatpak_atualizar()
            (feitos if ok else erros).append("Apps Flatpak" if ok else f"Flatpak: {erro}")
        etapa("Conferindo o que sobrou…", None)
        depois = _levantar_lista()
        _guardar_levantamento(depois)
        resto = [g for g in depois.get("grupos", []) if g["id"] == "gurim"]
        if resto:
            ficaram.append("Apps do Gurim fora do repositório (" + ", ".join(i[0] for i in resto[0]["itens"][:4])
                           + "): pedem a senha no Gurim Update")
    except Exception as e:                              # nunca deixa a tarefa presa em "rodando"
        erros.append(f"Falhou: {e}")
    if erros:
        msg = "Não terminou: " + "; ".join(erros)
    elif feitos:
        msg = "Atualizado: " + ", ".join(feitos) + "."
    else:
        msg = "Nada para atualizar." if not ficaram else "Nada foi atualizado pelo celular."
    if ficaram:
        msg += " Ficou para o PC: " + "; ".join(ficaram) + "."
    with _tarefa_trava:
        _tarefa.update(rodando=False, etapa="", pct=None, quando=time.time(),
                       resultado={"ok": not erros, "msg": msg, "feitos": feitos, "ficaram": ficaram, "erros": erros})
    _avisar("Atualização pelo celular: " + ("concluída" if not erros else "com problemas"), f"A pedido de {quem}. {msg}")


def _atualizar(valor, quem: str) -> dict:
    with _tarefa_trava:
        if _tarefa["rodando"]:
            return {"ok": False, "msg": "Já está atualizando. O andamento aparece aqui."}
        _tarefa.update(rodando=True, etapa="Começando…", pct=None, resultado=None)
    com_alto = bool(valor.get("alto")) if isinstance(valor, dict) else False
    threading.Thread(target=_atualizar_tudo, args=(com_alto, quem), daemon=True).start()
    return {"ok": True, "msg": "Atualizando os pacotes do computador. O andamento aparece aqui.", "acompanhar": True}


def estado() -> dict:
    disco = shutil.disk_usage("/")
    return {"versao_gurim": _versao_gurim(), "ligado_ha": _tempo_ligado(), "carga": round(os.getloadavg()[0], 2),
            "nucleos": os.cpu_count() or 1, "memoria": _memoria(),
            "disco": {"livre_gb": round(disco.free / 1e9, 1), "usado_pct": round(100 * disco.used / disco.total)},
            "bateria": _bateria(), "volume": volume(), "tocando": tocando(),
            "atualizacoes": atualizacoes(), "reiniciar_pendente": os.path.exists("/var/run/reboot-required"),
            "energia_pendente": _energia["acao"]}


# ── apps abertos ──────────────────────────────────────────────────────────
def _processos() -> dict[str, dict]:
    """Programas do usuário agrupados pelo nome, com a memória somada."""
    uid = os.getuid()
    grupos: dict[str, dict] = {}
    for p in Path("/proc").iterdir():
        if not p.name.isdigit():
            continue
        try:
            if p.stat().st_uid != uid:
                continue
            nome = (p / "comm").read_text().strip()
            rss = 0
            for linha in (p / "status").read_text().splitlines():
                if linha.startswith("VmRSS:"):
                    rss = int(linha.split()[1])
                    break
        except (OSError, ValueError):
            continue
        if not rss or nome in PROTEGIDOS or nome.startswith(("kworker", "systemd-")):
            continue
        g = grupos.setdefault(nome, {"nome": nome, "pids": [], "memoria_mb": 0})
        g["pids"].append(int(p.name))
        g["memoria_mb"] += rss // 1024
    return grupos


def apps() -> list[dict]:
    ls = [{"nome": g["nome"], "processos": len(g["pids"]), "memoria_mb": g["memoria_mb"]}
          for g in _processos().values() if g["memoria_mb"] >= 40]
    return sorted(ls, key=lambda x: -x["memoria_mb"])[:30]


def encerrar_app(nome: str, quem: str) -> dict:
    g = _processos().get(str(nome or ""))
    if not g:
        return {"ok": False, "msg": "Esse programa não está mais aberto (ou não pode ser encerrado pelo celular)."}
    for pid in g["pids"]:
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            pass

    def insistir():
        time.sleep(6)
        for pid in g["pids"]:
            try:
                if Path(f"/proc/{pid}/comm").read_text().strip() == g["nome"]:
                    os.kill(pid, signal.SIGKILL)
            except OSError:
                pass
    threading.Thread(target=insistir, daemon=True).start()
    _avisar(f"{g['nome']} encerrado", f"A pedido de {quem}.")
    return {"ok": True, "msg": f"{g['nome']} encerrado."}


# ── energia (com tempo para cancelar no PC) ───────────────────────────────
ENERGIA = {
    "reiniciar": ("Reiniciar", "o computador vai reiniciar",
                  ["call", "org.kde.Shutdown", "/Shutdown", "org.kde.Shutdown", "logoutAndReboot"]),
    "desligar": ("Desligar", "o computador vai desligar",
                 ["call", "org.kde.Shutdown", "/Shutdown", "org.kde.Shutdown", "logoutAndShutdown"]),
    "sair": ("Encerrar a sessão", "a sessão vai ser encerrada",
             ["call", "org.kde.Shutdown", "/Shutdown", "org.kde.Shutdown", "logout"]),
    "suspender": ("Suspender", "o computador vai suspender",
                  ["call", "org.kde.Solid.PowerManagement", "/org/kde/Solid/PowerManagement/Actions/SuspendSession",
                   "org.kde.Solid.PowerManagement.Actions.SuspendSession", "suspendToRam"]),
}
_energia: dict = {"acao": None, "cancelar": None}
_energia_trava = threading.Lock()


def energia(acao: str, quem: str) -> dict:
    with _energia_trava:
        if _energia["acao"]:
            return {"ok": False, "msg": f"Já tem um pedido em andamento ({ENERGIA[_energia['acao']][0].lower()})."}
        cancelar = threading.Event()
        _energia.update(acao=acao, cancelar=cancelar)
    nome, frase, chamada = ENERGIA[acao]

    def contar():
        try:
            aviso = None
            if not os.environ.get("GURIM_SMART_SEM_AVISO"):
                aviso = subprocess.Popen(
                    ["notify-send", "-a", "Gurim Smart", "-i", "gurim-smart", "-u", "critical", "--wait",
                     "-t", str(ATRASO_ENERGIA * 1000), "--action=cancelar=Cancelar",
                     f"{nome} em {ATRASO_ENERGIA} segundos", f"Pedido de {quem}: {frase}. Salve o que estiver aberto."],
                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
            fim = time.monotonic() + ATRASO_ENERGIA
            while time.monotonic() < fim and not cancelar.is_set():
                if aviso and aviso.poll() is not None and (aviso.stdout.read() or "").strip() == "cancelar":
                    cancelar.set()
                    break
                time.sleep(0.25)
            if aviso and aviso.poll() is None:
                aviso.terminate()
            if cancelar.is_set():
                _avisar(f"{nome}: cancelado", "Nada foi feito.")
            elif not _bus(*chamada):
                _avisar(f"{nome}: não deu certo", "O Plasma não aceitou o pedido. Tente pelo menu do computador.")
        finally:
            with _energia_trava:
                _energia.update(acao=None, cancelar=None)
    threading.Thread(target=contar, daemon=True).start()
    return {"ok": True, "msg": f"{nome} em {ATRASO_ENERGIA} s. Dá para cancelar aqui ou no computador.", "espera": ATRASO_ENERGIA}


def cancelar_energia() -> dict:
    with _energia_trava:
        if not _energia["cancelar"]:
            return {"ok": False, "msg": "Não há nada para cancelar."}
        _energia["cancelar"].set()
    return {"ok": True, "msg": "Cancelado."}


# ── os comandos ───────────────────────────────────────────────────────────
def _midia(metodo: str) -> dict:
    p = _player()
    if not p:
        return {"ok": False, "msg": "Nenhum player aberto no computador."}
    ok = _bus("call", p[0], "/org/mpris/MediaPlayer2", MPRIS + ".Player", metodo)
    return {"ok": ok, "msg": "" if ok else "O player não respondeu.", "tocando": tocando()}


def _volume(arg: str) -> dict:
    ok = _ok(["wpctl", "set-volume", "-l", "1.0", "@DEFAULT_AUDIO_SINK@", arg]) if arg != "mudo" else \
        _ok(["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "toggle"])
    return {"ok": ok, "msg": "" if ok else "Não consegui mudar o volume.", "volume": volume()}


def _volume_nivel(valor) -> dict:
    try:
        n = max(0, min(100, int(valor)))
    except (TypeError, ValueError):
        return {"ok": False, "msg": "Volume inválido."}
    return _volume(f"{n / 100:.2f}")


def _copiar(valor, quem: str) -> dict:
    texto = str(valor or "")[:LIMITE_TEXTO]
    if not texto.strip():
        return {"ok": False, "msg": "Nada para copiar."}
    ok = _ok(["wl-copy"], entrada=texto)
    if ok:
        _avisar(f"Texto de {quem}", "Está na área de transferência: é só colar (Ctrl+V).")
    return {"ok": ok, "msg": "Copiado no computador." if ok else "Não consegui copiar no computador."}


def _colar() -> dict:
    r = _rodar(["wl-paste", "--no-newline", "--type", "text/plain;charset=utf-8"])
    if not r or r.returncode != 0:
        r = _rodar(["wl-paste", "--no-newline"])
    if not r or r.returncode != 0:
        return {"ok": False, "msg": "A área de transferência do computador está vazia ou não é texto."}
    return {"ok": True, "msg": "", "texto": r.stdout[:LIMITE_TEXTO]}


def _print(aparelho: str, quem: str) -> dict:
    from gurim_smart_servico import enviar, pasta_dados
    pasta = pasta_dados() / "prints"
    pasta.mkdir(exist_ok=True, mode=0o700)
    for velho in pasta.glob("*.png"):               # um print some depois de 1 dia
        if time.time() - velho.stat().st_mtime > 86400:
            velho.unlink(missing_ok=True)
    alvo = pasta / time.strftime("Tela %Y-%m-%d %H-%M-%S.png")
    # Gurim Captura (a ferramenta do sistema); o Spectacle só se ainda estiver instalado
    cmd = ["gurim-captura"] if shutil.which("gurim-captura") else ["spectacle"]
    if not _ok(cmd + ["--background", "--nonotify", "--fullscreen", "--output", str(alvo)], tempo=20) \
            or not alvo.exists():
        return {"ok": False, "msg": "Não consegui capturar a tela."}
    enviar([str(alvo)], aparelho)
    _avisar("Captura de tela enviada", f"A pedido de {quem}.")
    return {"ok": True, "msg": "Captura pronta: chegando no celular.", "receber": True}


def _reiniciar_plasma(quem: str) -> dict:
    ok = _ok(["systemctl", "--user", "restart", "plasma-plasmashell.service"], tempo=20)
    if ok:
        _avisar("Barra e área de trabalho reiniciadas", f"A pedido de {quem}.")
    return {"ok": ok, "msg": "Barra e área de trabalho reiniciadas." if ok else "Não consegui reiniciar o Plasma."}


def _abrir(cmd: list[str], msg: str) -> dict:
    try:
        subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError:
        return {"ok": False, "msg": "Esse programa não está instalado no computador."}
    return {"ok": True, "msg": msg}


# id: (grupo, nome, ícone, confirmar, disponível?, função(valor, aparelho, quem))
COMANDOS = {
    "tocar":         ("midia", "Tocar / pausar", "play", False, lambda: True, lambda v, a, q: _midia("PlayPause")),
    "anterior":      ("midia", "Anterior", "anterior", False, lambda: True, lambda v, a, q: _midia("Previous")),
    "proxima":       ("midia", "Próxima", "proxima", False, lambda: True, lambda v, a, q: _midia("Next")),
    "volume_menos":  ("midia", "Volume −", "volume-1", False, lambda: bool(shutil.which("wpctl")), lambda v, a, q: _volume("5%-")),
    "volume_mais":   ("midia", "Volume +", "volume-2", False, lambda: bool(shutil.which("wpctl")), lambda v, a, q: _volume("5%+")),
    "mudo":          ("midia", "Mudo", "volume-x", False, lambda: bool(shutil.which("wpctl")), lambda v, a, q: _volume("mudo")),
    "volume":        ("midia", "Volume", "volume-2", False, lambda: bool(shutil.which("wpctl")), lambda v, a, q: _volume_nivel(v)),
    "bloquear":      ("tela", "Bloquear a tela", "lock", False, lambda: True,
                      lambda v, a, q: {"ok": _bus("call", "org.freedesktop.ScreenSaver", "/ScreenSaver", "org.freedesktop.ScreenSaver", "Lock"), "msg": "Tela bloqueada."}),
    "apagar_tela":   ("tela", "Apagar a tela", "moon", False, lambda: bool(shutil.which("kscreen-doctor")),
                      lambda v, a, q: {"ok": _ok(["kscreen-doctor", "--dpms", "off"]), "msg": "Tela apagada. Mexa no mouse para voltar."}),
    "print":         ("tela", "Capturar a tela", "camera", False, lambda: bool(shutil.which("gurim-captura") or shutil.which("spectacle")), lambda v, a, q: _print(a, q)),
    "copiar":        ("transferencia", "Enviar texto para o PC", "copy", False, lambda: bool(shutil.which("wl-copy")), lambda v, a, q: _copiar(v, q)),
    "colar":         ("transferencia", "Pegar o texto do PC", "clipboard", False, lambda: bool(shutil.which("wl-paste")), lambda v, a, q: _colar()),
    "encerrar_app":  ("apps", "Encerrar programa", "x", True, lambda: True, lambda v, a, q: encerrar_app(v, q)),
    "reiniciar_plasma": ("sistema", "Reiniciar barra e área de trabalho", "refresh", True, lambda: True, lambda v, a, q: _reiniciar_plasma(q)),
    "conferir_atualizacoes": ("sistema", "Procurar atualizações", "search", False, lambda: os.path.exists(GURIM_UPDATE),
                      lambda v, a, q: _conferir()),
    "abrir_update":  ("sistema", "Abrir o Gurim Update no PC", "download", False, lambda: bool(shutil.which("gurim-update")),
                      lambda v, a, q: _abrir(["gurim-update"], "Gurim Update aberto no computador: confirme lá com a sua senha.")),
    "atualizar_pacotes": ("sistema", "Atualizar pacotes", "package", True, lambda: os.path.exists(GURIM_UPDATE),
                      lambda v, a, q: _atualizar(v, q)),
    "abrir_monitor": ("sistema", "Abrir o Gurim Monitor no PC", "chart", False, lambda: bool(shutil.which("gurim-monitor")),
                      lambda v, a, q: _abrir(["gurim-monitor"], "Gurim Monitor aberto no computador.")),
    "suspender":     ("energia", "Suspender", "moon", True, lambda: True, lambda v, a, q: energia("suspender", q)),
    "reiniciar":     ("energia", "Reiniciar", "refresh", True, lambda: True, lambda v, a, q: energia("reiniciar", q)),
    "desligar":      ("energia", "Desligar", "power", True, lambda: True, lambda v, a, q: energia("desligar", q)),
    "sair":          ("energia", "Encerrar a sessão", "log-out", True, lambda: True, lambda v, a, q: energia("sair", q)),
    "cancelar_energia": ("energia", "Cancelar", "x", False, lambda: True, lambda v, a, q: cancelar_energia()),
}
GRUPOS = {"midia": "Mídia", "tela": "Tela", "transferencia": "Área de transferência", "apps": "Programas abertos",
          "sistema": "Sistema e atualizações", "energia": "Energia"}


def lista() -> dict:
    return {"grupos": GRUPOS, "comandos": [
        {"id": k, "grupo": g, "nome": n, "icone": i, "confirmar": c}
        for k, (g, n, i, c, disp, _) in COMANDOS.items() if disp()]}


def executar(cid: str, valor, aparelho: str, quem: str) -> tuple[int, dict]:
    c = COMANDOS.get(cid)
    if not c or not c[4]():
        return 404, {"erro": "Este computador não tem esse comando."}
    try:
        r = c[5](valor, aparelho, quem)
    except Exception:                                   # nunca derruba o serviço
        return 500, {"erro": "O comando falhou no computador."}
    return 200, r


# ── modos de programa (rodam num processo à parte, chamados por _ajudante) ──
def _modo_levantar(listas: bool) -> None:
    """Imprime numa linha JSON o levantamento do Gurim Update (o mesmo que a janela mostraria)."""
    import importlib.machinery
    import importlib.util
    carregador = importlib.machinery.SourceFileLoader("gurim_update_cli", GURIM_UPDATE)
    gu = importlib.util.module_from_spec(importlib.util.spec_from_loader(carregador.name, carregador))
    carregador.exec_module(gu)
    lev = gu.levantar(atualizar_listas=listas)
    print(json.dumps({"grupos": [{"id": g["id"], "nome": g["nome"], "risco": g["risco"],
                                  "itens": [[str(x) for x in i[:3]] for i in g["itens"]]} for g in lev["grupos"]],
                      "remover": [[str(x) for x in r[:2]] for r in lev["remover"]], "erro": lev["erro"]},
                     ensure_ascii=False))


def _modo_pk_atualizar(nomes: list[str]) -> int:
    """Atualiza só estes pacotes pelo PackageKit (system-update). Escreve "pct N" e, no fim, "ok" ou "erro texto"."""
    import gi
    gi.require_version("PackageKitGlib", "1.0")
    from gi.repository import PackageKitGlib as PK
    c = PK.Client()
    querer = set(nomes)

    def andamento(prog, tipo, *_):
        if tipo == PK.ProgressType.PERCENTAGE and 0 <= prog.props.percentage <= 100:
            print(f"pct {prog.props.percentage}", flush=True)
    try:
        sacola = c.get_updates(PK.FilterEnum.NONE, None, lambda *a: None, None).get_package_sack()
        ids = [p.get_id() for p in sacola.get_array() if p.get_name() in querer]
        if ids:
            r = c.update_packages(1 << PK.TransactionFlagEnum.ONLY_TRUSTED, ids, None, andamento, None)
            erro = r.get_error_code()
            if erro:
                print("erro " + erro.get_details().splitlines()[0][:200], flush=True)
                return 1
    except Exception as e:
        print("erro " + str(getattr(e, "message", e)).splitlines()[0][:200], flush=True)
        return 1
    print("ok", flush=True)
    return 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["--levantar"]:
        _modo_levantar("--listas" in sys.argv)
    elif sys.argv[1:2] == ["--pk-atualizar"]:
        sys.exit(_modo_pk_atualizar(sys.argv[2:]))
