"""Gurim OS: núcleo do otimizador de memória (sem D-Bus, sem GTK: lido pelo serviço, pelo Gurim Monitor
e pelos testes).

O que é um "app" aqui: uma unidade systemd do usuário em app.slice (app-*.scope / app-*.service). No
Plasma 6 cada app aberto pelo menu, pelo autostart ou por ativação D-Bus ganha uma unidade própria, e
tudo o que ele abre (subprocessos, helpers, sandbox do Flatpak) fica no mesmo cgroup. Por isso dá para
achar e limpar todo o rastro de um app sem adivinhar pela árvore de processos.

Fluxo:
    q = ler_quadro()                      # unidades + processos + memória (só /sys e /proc)
    q.janelas, q.bandeja, ... = ...       # sinais vindos de fora (KWin, D-Bus, PipeWire): gurim_otimizador_sinais
    decisoes = classificar(q, cfg, ...)   # regras puras (testadas com fixtures)
    encerrar_unidade(u)                   # SIGTERM, espera, SIGKILL (cgroup.kill) só no fim

Perfis:
    rigoroso     encerra tudo o que estiver em segundo plano, menos essenciais, exceções e trabalho em
                 andamento (inclusive apps na bandeja)
    recomendado  idem, mas mantém quem depende de notificação: ícone na bandeja, mensageiros, sincronização
    completo     só encerra resíduo: unidade sem janela onde só sobraram helpers/subprocessos
Sempre: app fechado (a última janela sumiu) e que não é exceção é limpo por inteiro. No Recomendado e no
Completo quem fica na bandeja ou é mensageiro conta como exceção automática.
"""
import json
import os
import re
import signal
import time

VERSAO = "1.0.0"
PERFIS = ("rigoroso", "recomendado", "completo")
NOMES_PERFIS = {"rigoroso": "Rigoroso", "recomendado": "Recomendado", "completo": "Completo"}
DESCR_PERFIS = {
    "rigoroso": "Para PCs fracos: encerra tudo o que estiver em segundo plano, inclusive apps na bandeja, "
                "menos o essencial, as exceções e o que estiver trabalhando.",
    "recomendado": "Encerra o que está em segundo plano sem precisar, mas mantém quem mostra notificações: "
                   "ícone na bandeja, mensageiros e sincronização.",
    "completo": "Mexe o mínimo: só limpa resíduos, como helpers e subprocessos que ficaram depois de o app "
                "fechar.",
}
# por perfil: tempo sem janela antes da varredura agir, intervalo da varredura, CPU que conta como "trabalhando"
OCIOSIDADE_S = {"rigoroso": 60, "recomendado": 300, "completo": 600}
INTERVALO_S = {"rigoroso": 120, "recomendado": 300, "completo": 600}
CPU_ATIVO = {"rigoroso": 15.0, "recomendado": 5.0, "completo": 2.0}   # % de um núcleo, na amostra
IO_ATIVO = 1024 * 1024        # bytes/s lidos+escritos (downloads, cópias, gravações)
CARENCIA_INICIO_S = 45        # app recém-aberto ainda sem janela (splash, carregando)

CONFIG_PADRAO = {
    "ativo": True,
    "perfil": "recomendado",
    "excecoes": [],                 # ids de app (ex.: "org.telegram.desktop") que podem ficar em segundo plano
    "limpar_ao_fechar": True,
    "espera_fechar_s": 10,          # depois da última janela sumir, quanto esperar antes de olhar
    "espera_term_s": 5,             # SIGTERM → espera → SIGKILL
    "recuperar_memoria": False,     # memory.reclaim nos apps permitidos em segundo plano
    "baloo_pode_encerrar": False,   # indexação de arquivos (baloo) só sai se o usuário quiser
    "pausar_em_tela_cheia": True,   # jogo em tela cheia: varredura e limpezas esperam ele sair
}

# ------------------------------------------------------------------ listas
# Processos que nunca são tocados (nome do executável ou comm). Unidade que tiver um deles fica inteira.
ESSENCIAIS = {
    # Plasma e KWin
    "plasmashell", "kwin_wayland", "kwin_wayland_wrapper", "kwin_x11", "Xwayland", "ksmserver", "kded6",
    "kded5", "kglobalacceld", "kglobalaccel", "kglobalaccel5", "kactivitymanagerd", "kaccess", "ksecretd",
    "kwalletd6", "kwalletd5", "kscreen_backend_launcher", "kscreenlocker_greet", "xembedsniproxy",
    "gmenudbusmenuproxy", "org_kde_powerdevil", "powerdevil", "knighttimed", "ksystemstats", "krunner",
    "plasma_session", "startplasma-wayland", "startplasma-x11", "ksplashqml",
    "kdeinit5", "klauncher", "polkit-kde-authentication-agent-1", "polkit-gnome-authentication-agent-1",
    "lxpolkit", "polkit-mate-authentication-agent-1", "xsettingsd", "sddm", "sddm-helper",
    # portais e sessão
    "xdg-desktop-portal", "xdg-desktop-portal-kde", "xdg-desktop-portal-gtk", "xdg-desktop-portal-gnome",
    "xdg-document-portal", "xdg-permission-store", "dbus-daemon", "dbus-broker", "dbus-broker-launch",
    "systemd", "flatpak-session-helper", "flatpak-portal", "at-spi-bus-launcher", "at-spi2-registryd",
    "gvfsd", "gnome-keyring-daemon", "gcr-ssh-agent", "ssh-agent", "gpg-agent", "dconf-service",
    # som (e efeitos de som: matar muda o áudio do sistema)
    "pipewire", "pipewire-pulse", "wireplumber", "pulseaudio", "easyeffects", "jamesdsp", "pulseeffects",
    "noisetorch",
    # entrada, acessibilidade, rede, bluetooth, jogos
    "ibus-daemon", "ibus-x11", "ibus-ui-gtk3", "ibus-extension-gtk3", "ibus-engine-simple", "fcitx5", "fcitx",
    "orca", "onboard", "gurim-leitor-tela", "gurim-teclado-virtual", "gurim-teclas", "maliit-server", "nm-applet", "NetworkManager", "blueman-applet", "blueman-tray",
    "obexd", "gamemoded", "geoclue",
    # docks e painéis de terceiros
    "latte-dock", "plank", "gurim-dock", "tmux", "screen",
    # o próprio otimizador
    "gurim-otimizador",
}
ESSENCIAIS_PREFIXOS = ("ibus-", "fcitx", "xdg-desktop-portal", "gvfsd-", "gvfs-", "at-spi", "polkit-",
                       "geoclue", "kwin_", "pipewire")
BALOO = {"baloo_file", "baloo_file_extractor", "baloorunner", "balooctl6", "balooctl"}
# processos do Gurim que rodam em segundo plano de propósito (autostart do Gurim)
# (e agentes que só se reconhecem pela linha de comando: o da localização se chama "agent")
GURIM_FUNDO = re.compile(r"(/usr/lib/gurim/|/usr/libexec/gurim-|geoclue|polkit|gurim-(dock|desempenho|resolucao-vm|audio-efeitos)"
                         r"|gurim-layout\s+--vigiar|gurim-teclado\s+--sessao|gurim-update\s+--verificar)")

# trabalho em andamento: compilação, pacotes, cópias, downloads, gravação, backup, mídia
TRABALHO = {
    "make", "gmake", "ninja", "cmake", "meson", "cc1", "cc1plus", "gcc", "g++", "clang", "clang++", "rustc",
    "cargo", "go", "javac", "gradle", "mvn", "ld", "ld.lld", "ld.gold", "mold", "dpkg", "apt", "apt-get",
    "aptitude", "pkcon", "flatpak", "snap", "rsync", "scp", "sftp", "cp", "mv", "dd", "tar", "zip", "unzip",
    "7z", "7za", "xz", "zstd", "gzip", "bzip2", "unrar", "ffmpeg", "HandBrakeCLI", "melt", "wget", "curl",
    "aria2c", "yt-dlp", "youtube-dl", "transmission-gtk", "transmission-qt", "transmission-daemon",
    "qbittorrent", "qbittorrent-nox", "ktorrent", "deluge", "deluged", "fragments", "motrix", "obs",
    "simplescreenrecorder", "kooha", "gpu-screen-recorder", "wf-recorder", "git", "pip", "pip3", "npm",
    "docker", "podman", "timeshift", "borg", "restic", "rclone", "deja-dup", "duplicity", "k3b", "brasero",
    "cdrecord", "wodim", "growisofs", "isoimagewriter", "popsicle", "mkfs", "fsck", "badblocks", "smartctl",
    "upscayl-bin", "realesrgan-ncnn-vulkan",
}
TERMINAIS = {"konsole", "yakuake", "gnome-terminal-server", "kgx", "kitty", "alacritty", "wezterm-gui", "foot",
             "xterm", "tilix", "terminator", "ptyxis", "xfce4-terminal", "qterminal", "lxterminal", "cool-retro-term"}
SHELLS = {"bash", "zsh", "fish", "sh", "dash", "tcsh", "csh", "ksh", "nu", "elvish", "xonsh"}
# helpers: o que sobra de um app que já fechou (resíduo). Unidade só com eles = resíduo.
HELPERS = {"chrome_crashpad_handler", "crashpad_handler", "zypak-helper", "zypak-sandbox", "bwrap",
           "xdg-dbus-proxy", "flatpak-spawn", "kioworker", "kioslave5", "kio_http_cache_cleaner",
           "QtWebEngineProcess", "steamwebhelper", "wineserver", "winedevice.exe", "services.exe",
           "plugplay.exe", "explorer.exe", "conhost.exe", "rpcss.exe", "svchost.exe", "tabtip.exe",
           "sleep", "cat", "dbus-launch", "socat", "electron-helper", "WebKitNetworkProcess",
           "WebKitWebProcess", "WebKitGPUProcess", "plasma-browser-integration-host"} | SHELLS
# apps que existem para ficar em segundo plano (sugestões de exceção; no Recomendado já ficam)
FUNDO_CONHECIDOS = {
    # mensageiros
    "org.telegram.desktop": "Telegram", "telegram-desktop": "Telegram", "com.discordapp.Discord": "Discord",
    "discord": "Discord", "dev.vencord.Vesktop": "Vesktop", "org.signal.Signal": "Signal",
    "signal-desktop": "Signal", "com.rtosta.zapzap": "ZapZap (WhatsApp)", "gurimzap": "GurimZap",
    "io.github.mimbrero.WhatsAppDesktop": "WhatsApp", "com.github.eneshecan.WhatsAppForLinux": "WhatsApp",
    "im.riot.Riot": "Element", "element-desktop": "Element", "com.slack.Slack": "Slack", "slack": "Slack",
    "com.github.IsmaelMartinez.teams_for_linux": "Teams", "com.skype.Client": "Skype",
    "org.kde.neochat": "NeoChat", "org.mozilla.Thunderbird": "Thunderbird", "thunderbird": "Thunderbird",
    "org.kde.kmail2": "KMail", "org.kde.kontact": "Kontact", "com.github.zocker_160.SyncThingy": "SyncThingy",
    # jogos, celular, sincronização
    "com.valvesoftware.Steam": "Steam", "steam": "Steam", "com.heroicgameslauncher.hgl": "Heroic",
    "net.lutris.Lutris": "Lutris", "org.kde.kdeconnect.daemon": "KDE Connect", "org.kde.kdeconnect.app":
    "KDE Connect", "org.kde.kdeconnect.nonplasma": "KDE Connect", "syncthing": "Syncthing",
    "syncthing-start": "Syncthing", "com.nextcloud.desktopclient.nextcloud": "Nextcloud",
    "nextcloud": "Nextcloud", "com.dropbox.Client": "Dropbox", "dropbox": "Dropbox", "megasync": "MEGA",
    "nz.mega.MEGAsync": "MEGA", "insync": "Insync", "io.github.martchus.syncthingtray": "Syncthing Tray",
    # música (só contam como "tocando" quando estão tocando; a sugestão fica)
    "com.spotify.Client": "Spotify", "spotify": "Spotify", "org.kde.elisa": "Elisa",
    "org.strawberrymusicplayer.strawberry": "Strawberry", "io.github.gurim.Player": "Gurim Player",
}
CATEGORIAS_NOTIFICA = {"InstantMessaging", "Chat", "Email", "Telephony", "VideoConference", "IRCClient",
                       "FileTransfer", "P2P"}
# fora de app.slice: o que o Rigoroso pode parar em background.slice (volta sozinho quando for preciso)
FUNDO_PLASMA_RIGOROSO = {"plasma-dolphin.service"}
FUNDO_PLASMA_BALOO = {"plasma-baloorunner.service"}


# ------------------------------------------------------------------ configuração e registro
def _xdg(var, padrao):
    return os.environ.get(var) or os.path.expanduser(padrao)


def arquivo_config():
    return os.path.join(_xdg("XDG_CONFIG_HOME", "~/.config"), "gurim", "otimizador.json")


def arquivo_registro():
    return os.path.join(_xdg("XDG_STATE_HOME", "~/.local/state"), "gurim", "otimizador.jsonl")


def ler_config(caminho=None):
    cfg = dict(CONFIG_PADRAO)
    cfg["excecoes"] = []
    try:
        with open(caminho or arquivo_config(), encoding="utf-8") as f:
            dados = json.load(f)
    except (OSError, ValueError):
        dados = {}
    if isinstance(dados, dict):
        for k, v in dados.items():
            if k in CONFIG_PADRAO and type(v) is type(CONFIG_PADRAO[k]):
                cfg[k] = v
    if cfg["perfil"] not in PERFIS:
        cfg["perfil"] = "recomendado"
    cfg["excecoes"] = sorted({str(x) for x in cfg["excecoes"] if isinstance(x, str) and x})
    for k in ("espera_fechar_s", "espera_term_s"):
        cfg[k] = max(1, min(120, int(cfg[k])))
    return cfg


def gravar_config(cfg, caminho=None):
    caminho = caminho or arquivo_config()
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    tmp = caminho + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({k: cfg.get(k, v) for k, v in CONFIG_PADRAO.items()}, f, ensure_ascii=False, indent=1)
    os.replace(tmp, caminho)


def registrar(entrada, caminho=None, limite=600):
    """Uma linha JSON por limpeza. Guarda as últimas `limite` linhas."""
    caminho = caminho or arquivo_registro()
    try:
        os.makedirs(os.path.dirname(caminho), exist_ok=True)
        with open(caminho, "a", encoding="utf-8") as f:
            f.write(json.dumps(entrada, ensure_ascii=False) + "\n")
        if os.path.getsize(caminho) > limite * 400:
            with open(caminho, encoding="utf-8") as f:
                linhas = f.readlines()[-limite:]
            with open(caminho + ".tmp", "w", encoding="utf-8") as f:
                f.writelines(linhas)
            os.replace(caminho + ".tmp", caminho)
    except OSError:
        pass


def ler_registro(caminho=None, n=200):
    try:
        with open(caminho or arquivo_registro(), encoding="utf-8") as f:
            linhas = f.readlines()[-n:]
    except OSError:
        return []
    saida = []
    for linha in linhas:
        try:
            saida.append(json.loads(linha))
        except ValueError:
            pass
    return saida


# ------------------------------------------------------------------ nomes de unidade → id do app
def desescapar(s):
    return re.sub(r"\\x([0-9a-fA-F]{2})", lambda m: chr(int(m.group(1), 16)), s)


def app_id_da_unidade(nome):
    """app-org.kde.konsole-629172.scope → org.kde.konsole; app-flatpak-com.google.Chrome-123.scope →
    com.google.Chrome; app-gurim\\x2dlayout@abc.service → gurim-layout; app-org.kde.spectacle.service →
    org.kde.spectacle; app-dbus\\x2d:1.2\\x2dorg.kde.foo@0.service → org.kde.foo. Os '-' do id vêm
    escapados (\\x2d), os separadores não: dá para separar antes de desescapar."""
    n = nome
    for suf in (".scope", ".service"):
        if n.endswith(suf):
            n = n[: -len(suf)]
    if n.startswith("app-"):
        n = n[4:]
    n = n.split("@", 1)[0]
    partes = n.split("-")
    if len(partes) > 1 and partes[-1].isdigit():
        partes = partes[:-1]
    if partes and partes[0] in ("flatpak", "gnome", "kde", "snap"):
        partes = partes[1:] or partes
    n = "-".join(partes)
    n = desescapar(n)
    m = re.match(r"^dbus-:[0-9.]+-(.+)$", n)
    if m:
        n = m.group(1)
    return n


def normalizar(s):
    s = (s or "").lower()
    if s.endswith(".desktop"):
        s = s[:-8]
    return s


# ------------------------------------------------------------------ .desktop
_cache_desktop = {}


def _pastas_apps():
    dados = [_xdg("XDG_DATA_HOME", "~/.local/share")]
    dados += (os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":")
    dados += [os.path.expanduser("~/.local/share/flatpak/exports/share"), "/var/lib/flatpak/exports/share"]
    pastas = [os.path.join(d, "applications") for d in dados if d]
    pastas += [os.path.join(_xdg("XDG_CONFIG_HOME", "~/.config"), "autostart"), "/etc/xdg/autostart"]
    return pastas


def ler_desktop(caminho):
    entrada, sec = {}, None
    try:
        with open(caminho, encoding="utf-8", errors="replace") as f:
            for linha in f:
                linha = linha.strip()
                if linha.startswith("["):
                    sec = linha
                elif sec == "[Desktop Entry]" and "=" in linha:
                    k, _, v = linha.partition("=")
                    entrada.setdefault(k.strip(), v.strip())
    except OSError:
        pass
    return entrada


def info_app(app_id):
    """{'nome', 'icone', 'categorias', 'notifica', 'arquivo'} do .desktop do app (cache)."""
    if app_id in _cache_desktop:
        return _cache_desktop[app_id]
    info = {"nome": app_id, "icone": "application-x-executable", "categorias": set(), "notifica": False,
            "arquivo": ""}
    candidatos = [app_id, app_id.lower()]
    if "." not in app_id:
        candidatos += [f"org.kde.{app_id}"]
    for pasta in _pastas_apps():
        achou = False
        for c in candidatos:
            caminho = os.path.join(pasta, c + ".desktop")
            if os.path.isfile(caminho):
                e = ler_desktop(caminho)
                lang = (os.environ.get("LANG") or "pt_BR").split(".")[0]
                info["nome"] = e.get(f"Name[{lang}]") or e.get(f"Name[{lang[:2]}]") or e.get("Name") or app_id
                info["icone"] = e.get("Icon") or info["icone"]
                info["categorias"] = {x for x in e.get("Categories", "").split(";") if x}
                info["notifica"] = bool(info["categorias"] & CATEGORIAS_NOTIFICA) or (
                    e.get("X-GNOME-UsesNotifications", "").lower() == "true"
                    and "Network" in info["categorias"])
                info["arquivo"] = caminho
                achou = True
                break
        if achou:
            break
    _cache_desktop[app_id] = info
    return info


def nome_amigavel(app_id):
    return FUNDO_CONHECIDOS.get(app_id) or info_app(app_id)["nome"]


# ------------------------------------------------------------------ /proc e cgroup
_HZ = os.sysconf("SC_CLK_TCK") if hasattr(os, "sysconf") else 100


def _boot(proc="/proc"):
    try:
        with open(os.path.join(proc, "stat")) as f:
            for linha in f:
                if linha.startswith("btime "):
                    return int(linha.split()[1])
    except OSError:
        pass
    return int(time.time() - time.monotonic())


class Processo:
    __slots__ = ("pid", "ppid", "nome", "cmd", "uid", "inicio", "estado", "cpu_ticks", "tty", "io")

    def __init__(self, pid, ppid=1, nome="", cmd="", uid=None, inicio=0.0, estado="S", cpu_ticks=0, tty=0, io=0):
        self.pid, self.ppid, self.nome, self.cmd = pid, ppid, nome, cmd
        self.uid = os.getuid() if uid is None else uid
        self.inicio, self.estado, self.cpu_ticks, self.tty, self.io = inicio, estado, cpu_ticks, tty, io

    @property
    def exe(self):
        """Nome do executável pela linha de comando (o comm corta em 15 caracteres)."""
        primeiro = self.cmd.split("\0")[0].split(" ")[0] if self.cmd else ""
        base = os.path.basename(primeiro)
        return base or self.nome

    def nomes(self):
        return {self.nome, self.exe}

    def __repr__(self):
        return f"<{self.pid} {self.exe}>"


def ler_processo(pid, proc="/proc", boot=None):
    base = os.path.join(proc, str(pid))
    try:
        with open(os.path.join(base, "stat"), encoding="utf-8", errors="replace") as f:
            stat = f.read()
        uid = os.stat(base).st_uid
    except OSError:
        return None
    i, j = stat.find("("), stat.rfind(")")
    nome = stat[i + 1:j]
    campos = stat[j + 2:].split()
    try:
        with open(os.path.join(base, "cmdline"), "rb") as f:
            cmd = f.read().rstrip(b"\0").replace(b"\0", b" ").decode("utf-8", "replace")
    except OSError:
        cmd = ""
    io = 0
    try:
        with open(os.path.join(base, "io")) as f:
            for linha in f:
                if linha.startswith(("rchar:", "wchar:")):
                    io += int(linha.split()[1])
    except (OSError, ValueError):
        pass
    boot = _boot(proc) if boot is None else boot
    return Processo(pid=int(pid), ppid=int(campos[1]), nome=nome, cmd=cmd, uid=uid,
                    inicio=boot + int(campos[19]) / _HZ, estado=campos[0],
                    cpu_ticks=int(campos[11]) + int(campos[12]), tty=int(campos[4]), io=io)


def _ler_int(caminho, padrao=0):
    try:
        with open(caminho) as f:
            return int(f.read().strip() or padrao)
    except (OSError, ValueError):
        return padrao


def base_cgroup_usuario():
    """/sys/fs/cgroup/user.slice/user-UID.slice/user@UID.service (GURIM_OTIMIZADOR_CGROUP troca, nos testes)."""
    if os.environ.get("GURIM_OTIMIZADOR_CGROUP"):
        return os.environ["GURIM_OTIMIZADOR_CGROUP"]
    uid = os.getuid()
    return f"/sys/fs/cgroup/user.slice/user-{uid}.slice/user@{uid}.service"


class Unidade:
    """Uma unidade systemd do usuário (um app)."""

    def __init__(self, nome, slice_="app.slice", caminho="", processos=None, memoria=0, anon=0,
                 cpu_usec=0, app_id=None):
        self.nome = nome
        self.slice = slice_
        self.caminho = caminho
        self.processos = processos or []
        self.memoria = memoria        # memory.current (bytes)
        self.anon = anon              # memory.stat anon
        self.cpu_usec = cpu_usec      # cpu.stat usage_usec
        self.app_id = app_id or app_id_da_unidade(nome)
        # preenchidos depois (sinais e amostras)
        self.janelas = 0
        self.tela_cheia = False
        self.bandeja = False
        self.audio = False
        self.mpris = False            # tocando (MPRIS Playing)
        self.inibe = False
        self.cpu_pct = 0.0            # na amostra
        self.io_bps = 0.0
        self.ancestral = False        # contém um ancestral deste processo (terminal, sessão de quem chamou)

    @property
    def autostart(self):
        return "@autostart" in self.nome

    @property
    def pids(self):
        return [p.pid for p in self.processos]

    @property
    def idade(self):
        if not self.processos:
            return 0.0
        return max(0.0, time.time() - min(p.inicio for p in self.processos))

    @property
    def nome_app(self):
        return nome_amigavel(self.app_id)

    def para_json(self):
        return {"unidade": self.nome, "app": self.app_id, "nome": self.nome_app, "slice": self.slice,
                "processos": len(self.processos), "memoria": self.memoria, "anon": self.anon,
                "janelas": self.janelas, "bandeja": self.bandeja, "audio": self.audio or self.mpris,
                "cpu": round(self.cpu_pct, 1), "idade": int(self.idade)}

    def __repr__(self):
        return f"<Unidade {self.nome} {self.processos}>"


def pids_do_cgroup(caminho):
    """Todos os pids do cgroup e dos filhos (o Konsole põe cada aba num sub-escopo: main.scope, tab(N).scope)."""
    pids = []
    for raiz, _dirs, arqs in os.walk(caminho):
        if "cgroup.procs" in arqs:
            try:
                with open(os.path.join(raiz, "cgroup.procs")) as f:
                    pids += [int(x) for x in f.read().split()]
            except (OSError, ValueError):
                pass
    return pids


def unidade_do_cgroup(linha):
    """'0::/user.slice/.../app.slice/app-x.scope/tab(1).scope' → 'app-x.scope' (o nível logo abaixo da fatia)."""
    partes = linha.strip().split("::", 1)[-1].split("/")
    for i, parte in enumerate(partes[:-1]):
        if parte in ("app.slice", "background.slice", "session.slice"):
            return partes[i + 1]
    return partes[-1] if partes else ""


def ler_unidade(caminho, slice_, proc="/proc", boot=None):
    nome = os.path.basename(caminho)
    pids = pids_do_cgroup(caminho)
    procs = [p for p in (ler_processo(pid, proc, boot) for pid in pids) if p is not None]
    anon = 0
    try:
        with open(os.path.join(caminho, "memory.stat")) as f:
            for linha in f:
                if linha.startswith("anon "):
                    anon = int(linha.split()[1])
                    break
    except (OSError, ValueError):
        pass
    cpu = 0
    try:
        with open(os.path.join(caminho, "cpu.stat")) as f:
            for linha in f:
                if linha.startswith("usage_usec"):
                    cpu = int(linha.split()[1])
                    break
    except (OSError, ValueError):
        pass
    return Unidade(nome, slice_, caminho, procs, _ler_int(os.path.join(caminho, "memory.current")), anon, cpu)


class Quadro:
    """Retrato do momento: unidades + sinais. Os sinais (janelas, bandeja...) são preenchidos por quem
    tem acesso a eles (serviço/CLI); os testes montam o quadro à mão."""

    def __init__(self, unidades=None):
        self.unidades = unidades or []
        self.agora = time.time()
        self.janelas = None           # lista de dicts {pid, app, classe, tela_cheia}; None = desconhecido
        self.bandeja = set()          # pids com ícone na bandeja
        self.audio = set()            # pids tocando/gravando áudio
        self.audio_nomes = set()      # binários/ids de app vindos do PipeWire
        self.mpris = set()            # pids de players tocando
        self.inibe = set()            # pids com inibição de suspensão (login1, modo block)
        self.inibe_nomes = set()      # nomes vindos do PowerDevil (ListInhibitions)
        self.ancestrais = set()

    def unidade_do_pid(self, pid):
        for u in self.unidades:
            if pid in u.pids:
                return u
        return None

    def aplicar_sinais(self):
        """Distribui os sinais nas unidades."""
        idx = {}
        for u in self.unidades:
            for p in u.processos:
                idx[p.pid] = u
        if self.janelas is not None:
            sem_dono = []
            for j in self.janelas:
                u = idx.get(int(j.get("pid") or 0))
                if u is not None:
                    u.janelas += 1
                    u.tela_cheia = u.tela_cheia or bool(j.get("tela_cheia"))
                else:
                    sem_dono.append(j)
            # janela cujo pid não está numa unidade (pid de dentro do sandbox, XWayland): casa pelo app
            for j in sem_dono:
                chaves = {normalizar(j.get("app")), normalizar(j.get("classe"))} - {""}
                for u in self.unidades:
                    if normalizar(u.app_id) in chaves or normalizar(u.app_id).rsplit(".", 1)[-1] in chaves:
                        u.janelas += 1
                        u.tela_cheia = u.tela_cheia or bool(j.get("tela_cheia"))
        for conj, attr in ((self.bandeja, "bandeja"), (self.audio, "audio"), (self.mpris, "mpris"),
                           (self.inibe, "inibe")):
            for pid in conj:
                u = idx.get(pid)
                if u is not None:
                    setattr(u, attr, True)
        for pid in self.ancestrais:
            u = idx.get(pid)
            if u is not None:
                u.ancestral = True
        nomes_audio = {normalizar(x) for x in self.audio_nomes if x}
        nomes_inibe = {normalizar(os.path.basename(x)) for x in self.inibe_nomes if x}
        for u in self.unidades:
            nomes = {normalizar(n) for p in u.processos for n in p.nomes()} | {normalizar(u.app_id)}
            if nomes & nomes_audio:
                u.audio = True
            if nomes & nomes_inibe:
                u.inibe = True

    def tela_cheia(self):
        return any(u.tela_cheia for u in self.unidades) or any(
            j.get("tela_cheia") for j in (self.janelas or []))


def ancestrais(pid=None, proc="/proc"):
    pid = pid or os.getpid()
    vistos = set()
    while pid and pid not in vistos and pid > 1:
        vistos.add(pid)
        p = ler_processo(pid, proc)
        if p is None:
            break
        pid = p.ppid
    return vistos


def ler_quadro(base=None, proc="/proc", fatias=("app.slice", "background.slice")):
    base = base or base_cgroup_usuario()
    boot = _boot(proc)
    unidades = []
    for fatia in fatias:
        pasta = os.path.join(base, fatia)
        try:
            nomes = sorted(os.listdir(pasta))
        except OSError:
            continue
        for n in nomes:
            if not (n.endswith(".scope") or n.endswith(".service")):
                continue
            if fatia == "app.slice" and not n.startswith("app-"):
                continue    # serviços do usuário (portais, dconf, agentes): nunca
            if fatia == "background.slice" and n not in FUNDO_PLASMA_RIGOROSO | FUNDO_PLASMA_BALOO:
                continue
            u = ler_unidade(os.path.join(pasta, n), fatia, proc, boot)
            if u.processos:
                unidades.append(u)
    q = Quadro(unidades)
    q.ancestrais = ancestrais(proc=proc)
    return q


def amostrar(unidades, segundos=3.0, proc="/proc"):
    """CPU (% de um núcleo, pelo cpu.stat do cgroup) e E/S (bytes/s, /proc/pid/io) numa janela curta."""
    antes = {u.nome: (u.cpu_usec, sum(p.io for p in u.processos)) for u in unidades}
    t0 = time.monotonic()
    time.sleep(segundos)
    dt = max(0.1, time.monotonic() - t0)
    for u in unidades:
        if not u.caminho:
            continue
        novo = ler_unidade(u.caminho, u.slice, proc)
        c0, io0 = antes[u.nome]
        u.cpu_pct = max(0.0, (novo.cpu_usec - c0) / 1e6 / dt * 100)
        io1 = sum(p.io for p in novo.processos if p.pid in u.pids)
        u.io_bps = max(0.0, (io1 - io0) / dt)


# ------------------------------------------------------------------ regras
class Decisao:
    __slots__ = ("unidade", "acao", "motivo")

    def __init__(self, unidade, acao, motivo):
        self.unidade, self.acao, self.motivo = unidade, acao, motivo

    def para_json(self):
        d = self.unidade.para_json()
        d.update({"acao": self.acao, "motivo": self.motivo})
        return d

    def __repr__(self):
        return f"<{self.acao} {self.unidade.nome}: {self.motivo}>"


def essencial(u, cfg):
    """Nome do processo essencial da unidade, ou ''."""
    for p in u.processos:
        for n in p.nomes():
            if n in ESSENCIAIS or n.startswith(ESSENCIAIS_PREFIXOS):
                return n
            if n in BALOO and not cfg.get("baloo_pode_encerrar"):
                return n
        if GURIM_FUNDO.search(p.cmd or ""):
            return p.exe
    if u.nome in FUNDO_PLASMA_BALOO and not cfg.get("baloo_pode_encerrar"):
        return "baloo"
    return ""


def trabalho(u):
    """Motivo de 'trabalho em andamento' ou ''."""
    for p in u.processos:
        for n in p.nomes():
            if n in TRABALHO:
                return f"trabalho em andamento ({n})"
    # terminal com processo rodando: filho de um shell com terminal (tty) que não é outro shell.
    # Shell sem tty é só script de partida (steam, discord...), não conta.
    shells = {p.pid for p in u.processos if p.tty and p.nomes() & SHELLS}
    for p in u.processos:
        if p.ppid in shells and not (p.nomes() & SHELLS):
            return f"terminal com processo rodando ({p.exe})"
    return ""


def residuo(u):
    """Só sobraram helpers (crash handler, sandbox, worker, processos de renderização sem o principal)."""
    if not u.processos:
        return False
    for p in u.processos:
        if p.nomes() & HELPERS:
            continue
        if "--type=" in (p.cmd or ""):     # Chromium/Electron: renderer, gpu, zygote, utility
            continue
        return False
    return True


def precisa_fundo(u):
    """Depende de notificação: bandeja, mensageiro/sincronização conhecido ou .desktop de comunicação."""
    if u.bandeja:
        return "ícone na bandeja"
    if u.app_id in FUNDO_CONHECIDOS or normalizar(u.app_id) in {normalizar(k) for k in FUNDO_CONHECIDOS}:
        return "mensageiro, jogo ou sincronização"
    if info_app(u.app_id)["notifica"]:
        return "mostra notificações"
    return ""


def excecao(u, cfg):
    ex = {normalizar(x) for x in cfg.get("excecoes", [])}
    return normalizar(u.app_id) in ex or normalizar(u.nome) in ex


def grupos(unidades):
    """Unidades do mesmo app juntas. O Flatpak (e o portal de sandbox do Chromium/Electron) abre escopos
    extras para os subprocessos: a janela fica num escopo e os renderers em outro. Decidir por unidade
    mataria as abas de um navegador aberto; por isso a decisão é do app inteiro."""
    g = {}
    for u in unidades:
        chave = ("app", normalizar(u.app_id)) if u.slice == "app.slice" else ("fundo", u.nome)
        g.setdefault(chave, []).append(u)
    return list(g.values())


def _juntar(membros):
    """Unidade 'virtual' do grupo para as regras (somas e 'algum membro tem')."""
    if len(membros) == 1:
        return membros[0]
    a = membros[0]
    m = Unidade(a.nome, a.slice, "", [p for u in membros for p in u.processos],
                sum(u.memoria for u in membros), sum(u.anon for u in membros), 0, a.app_id)
    for attr in ("tela_cheia", "bandeja", "audio", "mpris", "inibe", "ancestral"):
        setattr(m, attr, any(getattr(u, attr) for u in membros))
    m.janelas = sum(u.janelas for u in membros)
    m.cpu_pct = sum(u.cpu_pct for u in membros)
    m.io_bps = sum(u.io_bps for u in membros)
    m._idade = min(u.idade for u in membros)    # o escopo mais novo manda (aba nova, helper novo)
    return m


def _regras(u, cfg, perfil, fechado, desde, agora, janelas_conhecidas):
    meu_uid = os.getuid()
    if u.ancestral:
        return "manter", "contém quem chamou o otimizador (sessão/terminal atual)"
    if any(p.uid != meu_uid for p in u.processos):
        return "manter", "processo de outro usuário"
    e = essencial(u, cfg)
    if e:
        return "manter", f"essencial ({e})"
    if not janelas_conhecidas:
        return "manter", "sem informação de janelas (KWin não respondeu)"
    if u.janelas:
        return "manter", "tem janela aberta"
    if excecao(u, cfg):
        return "permitido", "exceção do usuário"
    if u.audio or u.mpris:
        return "manter", "tocando ou gravando áudio"
    if u.inibe:
        return "manter", "impede a suspensão (inibição ativa)"
    t = trabalho(u)
    if t:
        return "manter", t
    if u.io_bps >= IO_ATIVO:
        return "manter", f"transferindo dados ({u.io_bps / 1048576:.1f} MB/s)"
    if u.cpu_pct >= CPU_ATIVO[perfil]:
        return "manter", f"em atividade (CPU {u.cpu_pct:.0f}%)"
    idade = getattr(u, "_idade", None)
    idade = u.idade if idade is None else idade
    if idade < (15 if fechado else CARENCIA_INICIO_S):
        return "manter", "acabou de abrir"
    fundo = precisa_fundo(u)
    if u.slice == "background.slice":
        if perfil == "rigoroso" or (u.nome in FUNDO_PLASMA_BALOO and cfg.get("baloo_pode_encerrar")
                                    and perfil != "completo"):
            return "encerrar", "serviço do Plasma em segundo plano (volta quando for preciso)"
        return "manter", "serviço do Plasma (só o Rigoroso encerra)"
    if fechado:
        if perfil != "rigoroso" and fundo:
            return "permitido", f"app fechado ficou em segundo plano: {fundo} (exceção automática)"
        return "encerrar", "app fechado: limpar o que sobrou"
    # varredura: há quanto tempo está sem janela
    parado = (agora - desde) if desde else idade
    if parado < OCIOSIDADE_S[perfil]:
        return "manter", f"sem janela há pouco tempo ({int(parado)} s)"
    if residuo(u):
        return "encerrar", "resíduo: só sobraram helpers/subprocessos"
    if perfil == "completo":
        return "manter", "Completo: só limpa resíduos"
    if perfil == "recomendado" and fundo:
        return "permitido", f"depende de notificação: {fundo}"
    return "encerrar", "em segundo plano sem precisar" + (f" ({fundo})" if fundo else "")


def classificar(q, cfg, fechados=(), sem_janela_desde=None, perfil=None):
    """Decide o que fazer com cada unidade (todas as unidades de um app recebem a mesma decisão).
    fechados: unidades cuja última janela acabou de sumir (limpeza ao fechar); vale para o app inteiro,
    mesmo que a unidade principal já tenha saído. sem_janela_desde: {unidade: epoch} visto pelo serviço;
    sem isso vale a idade."""
    perfil = perfil or cfg.get("perfil", "recomendado")
    if perfil not in PERFIS:
        perfil = "recomendado"
    sem_janela_desde = sem_janela_desde or {}
    fechados = set(fechados)
    ids_fechados = {normalizar(app_id_da_unidade(n)) for n in fechados}
    saida = []
    for membros in grupos([u for u in q.unidades if u.processos]):
        m = _juntar(membros)
        fechado = any(u.nome in fechados for u in membros) or (
            m.slice == "app.slice" and normalizar(m.app_id) in ids_fechados)
        desdes = [sem_janela_desde.get(u.nome) for u in membros]
        desde = None if any(x is None for x in desdes) else max(desdes)
        acao, motivo = _regras(m, cfg, perfil, fechado, desde, q.agora, q.janelas is not None)
        for u in membros:
            saida.append(Decisao(u, acao, motivo))
    return saida


def sugestoes(q, cfg):
    """Apps sugeridos para a lista de exceções: os conhecidos + os que estão na bandeja/tocando agora."""
    s = {}
    for u in q.unidades:
        if u.slice != "app.slice" or essencial(u, cfg):
            continue
        motivo = ""
        if u.bandeja:
            motivo = "na bandeja agora"
        elif u.mpris or u.audio:
            motivo = "tocando agora"
        elif u.app_id in FUNDO_CONHECIDOS:
            motivo = "mensageiro, jogo ou sincronização"
        elif info_app(u.app_id)["notifica"]:
            motivo = "mostra notificações"
        if motivo:
            s[u.app_id] = {"app": u.app_id, "nome": u.nome_app, "motivo": motivo, "rodando": True}
    # conhecidos instalados mas fechados
    for app_id, nome in FUNDO_CONHECIDOS.items():
        if app_id not in s and info_app(app_id)["arquivo"]:
            s[app_id] = {"app": app_id, "nome": nome, "motivo": "costuma ficar em segundo plano",
                         "rodando": False}
    return sorted(s.values(), key=lambda x: (not x["rodando"], x["nome"].lower()))


# ------------------------------------------------------------------ ação
def _pidfd(pid):
    try:
        return os.pidfd_open(pid)
    except (OSError, AttributeError):
        return None


def _vivos(caminho):
    return pids_do_cgroup(caminho) if os.path.isdir(caminho) else []


def caminho_seguro(caminho, base=None):
    """Só unidades app-* de app.slice (e as de background.slice da lista) dentro do cgroup do usuário."""
    base = os.path.realpath(base or base_cgroup_usuario())
    real = os.path.realpath(caminho)
    pai, nome = os.path.split(real)
    if os.path.dirname(pai) != base:
        return False
    fatia = os.path.basename(pai)
    if fatia == "app.slice":
        return nome.startswith("app-") and (nome.endswith(".scope") or nome.endswith(".service"))
    if fatia == "background.slice":
        return nome in FUNDO_PLASMA_RIGOROSO | FUNDO_PLASMA_BALOO
    return False


def encerrar_unidade(u, espera=5.0, base=None, proteger=(), dormir=time.sleep):
    """SIGTERM em todos os processos da unidade (primeiro os de cima da árvore), espera até `espera` s e,
    se sobrar algo, SIGKILL em tudo pelo cgroup.kill da unidade. Devolve {'ok', 'sinal', 'liberado',
    'restantes'}. Nunca sai do cgroup da unidade; nunca toca pid de outro usuário nem os de `proteger`."""
    if not caminho_seguro(u.caminho, base):
        return {"ok": False, "erro": "unidade fora do lugar permitido", "sinal": "", "liberado": 0}
    memoria = _ler_int(os.path.join(u.caminho, "memory.current"), u.memoria)
    proteger = set(proteger) | ancestrais()
    meu_uid = os.getuid()
    pids = _vivos(u.caminho)
    if set(pids) & proteger:
        return {"ok": False, "erro": "unidade contém processo protegido", "sinal": "", "liberado": 0}
    fds = {}
    for pid in pids:
        try:
            if os.stat(f"/proc/{pid}").st_uid != meu_uid:
                return {"ok": False, "erro": "processo de outro usuário", "sinal": "", "liberado": 0}
        except OSError:
            continue
        fd = _pidfd(pid)
        if fd is not None:
            fds[pid] = fd
    # os de cima primeiro (o pai costuma fechar os filhos direito)
    ppids = {}
    for pid in pids:
        p = ler_processo(pid)
        if p:
            ppids[pid] = p.ppid
    topo = [p for p in pids if ppids.get(p) not in pids]
    resto = [p for p in pids if p not in topo]
    sinal_final = "SIGTERM"
    try:
        for grupo in (topo, resto):
            for pid in grupo:
                fd = fds.get(pid)
                try:
                    if fd is not None:
                        signal.pidfd_send_signal(fd, signal.SIGTERM)
                    else:
                        os.kill(pid, signal.SIGTERM)
                except (ProcessLookupError, PermissionError, OSError):
                    pass
            if grupo is topo and resto:
                dormir(0.5)
        fim = time.monotonic() + espera
        while time.monotonic() < fim and _vivos(u.caminho):
            dormir(0.2)
        restantes = _vivos(u.caminho)
        if restantes:
            if set(restantes) & proteger:
                return {"ok": False, "erro": "processo protegido apareceu na unidade", "sinal": "SIGTERM",
                        "liberado": 0}
            sinal_final = "SIGKILL"
            try:
                with open(os.path.join(u.caminho, "cgroup.kill"), "w") as f:
                    f.write("1")
            except OSError:
                for pid in restantes:
                    try:
                        os.kill(pid, signal.SIGKILL)
                    except OSError:
                        pass
            fim = time.monotonic() + 2
            while time.monotonic() < fim and _vivos(u.caminho):
                dormir(0.1)
    finally:
        for fd in fds.values():
            os.close(fd)
    restantes = _vivos(u.caminho)
    return {"ok": not restantes, "sinal": sinal_final, "liberado": memoria, "restantes": len(restantes)}


def recuperar_memoria(u, fracao=0.25, base=None):
    """memory.reclaim do cgroup v2: devolve ao sistema parte da memória do app sem fechá-lo
    (cache primeiro; o resto vai para a swap/zram). Devolve bytes pedidos, ou 0 se não deu."""
    if not caminho_seguro(u.caminho, base):
        return 0
    arq = os.path.join(u.caminho, "memory.reclaim")
    atual = _ler_int(os.path.join(u.caminho, "memory.current"), 0)
    alvo = int(atual * fracao)
    if alvo < 4 * 1024 * 1024 or not os.access(arq, os.W_OK):
        return 0
    try:
        with open(arq, "w") as f:
            f.write(str(alvo))
    except OSError:
        pass   # EAGAIN: não conseguiu tudo; o que deu, deu
    return max(0, atual - _ler_int(os.path.join(u.caminho, "memory.current"), atual))


def reclaim_disponivel(base=None):
    base = base or base_cgroup_usuario()
    return os.access(os.path.join(base, "app.slice", "memory.reclaim"), os.W_OK)


def tamanho(b):
    b = float(b)
    for un in ("B", "KB", "MB", "GB", "TB"):
        if abs(b) < 1024 or un == "TB":
            return f"{b:.0f} {un}" if un in ("B", "KB") else f"{b:.1f} {un}".replace(".", ",")
        b /= 1024
    return f"{b:.1f} TB"
