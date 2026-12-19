"""Perfil Gaming experimental: observação e pesos de cgroups v2 reversíveis.

Não sinaliza processos, não altera threads/afinidade e não executa comandos do usuário.
O serviço existente é o único escritor. O diário é gravado ANTES de cada alteração.
"""
import json
import logging
import os
import pwd
import subprocess
import re
import stat
import time
from pathlib import Path

LOG = logging.getLogger("gurim-gaming")
PADRAO = {"perfil_gaming": False, "gaming_automatico": False,
          "gaming_unidades_fundo": [], "gaming_excecoes": [],
          "gaming_energia": True, "gaming_preparar": 0, "gaming_limitar_fundo": True}
PROTEGIDOS = {"systemd", "dbus-daemon", "dbus-broker", "pipewire", "pipewire-pulse",
              "wireplumber", "pulseaudio", "ilha", "kwin_wayland", "kwin_x11", "plasmashell",
              "Xorg", "Xwayland", "sddm", "NetworkManager", "gnome-shell", "cinnamon",
              "easyeffects", "jamesdsp", "rtkit-daemon"}
IMPORTANTES = {"obs", "obs-ffmpeg-mux", "obs-browser-page", "discord", "Discord",
               "telegram-desktop", "signal-desktop", "Teams", "zoom", "steam",
               "steamwebhelper", "lutris", "heroic", "Heroic"}
AUXILIARES_JOGO = {"wine", "wine64", "wineserver", "wine-preloader", "wine64-preloader",
                   "proton", "python", "python3", "bash", "sh", "reaper", "gamescope",
                   "pressure-vessel-wrap", "pv-bwrap", "bwrap", "srt-bwrap", "pv-adverb", "dash", "zsh", "fish"}
WINDOWS_AUX = {"explorer.exe", "services.exe", "winedevice.exe", "plugplay.exe", "rpcss.exe",
               "conhost.exe", "rundll32.exe", "start.exe", "steam.exe", "steamservice.exe",
               "crashpad_handler.exe", "werfault.exe", "winedbg.exe", "svchost.exe", "tabtip.exe", "xalia.exe", "ctfmon.exe"}
UNIDADES_PROTEGIDAS = re.compile(r"audio|pipewire|wireplumber|pulse|network|dbus|portal|polkit|keyring|"
                                   r"security|ssh|gpg|input|bluetooth|session|gurim|update|monitor|"
                                   r"syncthing|insync|dropbox|capture|record|obs", re.I)
# Só papéis de indexação conhecidos podem entrar sem cadastro; ainda exigem executável
# instalado protegido, unidade confiável, grupo inteiro conhecido e dependências verificadas.
INDEXADORES = {"baloo_file", "baloo_file_extractor", "tracker-miner-fs-3", "localsearch-3"}


def indexador_instalado(exe):
    if os.path.basename(exe) not in INDEXADORES or not exe.startswith(("/usr/", "/bin/")):
        return False
    try:
        st = os.stat(exe)
        return st.st_uid == 0 and stat.S_ISREG(st.st_mode) and not st.st_mode & 0o022
    except OSError:
        return False


UNIDADE = re.compile(r"[A-Za-z0-9_.:@\\-]+\.service\Z")


def ler(p):
    try:
        return Path(p).read_text(errors="replace").strip()
    except OSError:
        return ""


def lista(v):
    return [x for x in v[:128] if isinstance(x, str) and len(x) <= 512] if isinstance(v, list) else []


def lease(uid, agora=None):
    if uid is None:
        return False
    try:
        fd = os.open(f"/run/user/{uid}/gurim-gaming-lease.json", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd) as f:
            s = os.fstat(f.fileno())
            if s.st_uid != uid or not stat.S_ISREG(s.st_mode) or s.st_size > 1024:
                return False
            t = json.load(f).get("atualizado")
            return isinstance(t, (float, int)) and 0 <= (agora or time.time()) - t < 8
    except (OSError, ValueError, TypeError):
        return False


class Coletor:
    def __init__(self, proc="/proc"):
        self.proc = Path(proc)
        self.antes = {}
        self.io_antes = {}
        self.uid_alvo = None
        self.t0 = None
        self.hz = os.sysconf("SC_CLK_TCK")
        self.threads_antes = {}
        self.threads_t0 = None

    def coletar(self):
        agora = time.monotonic()
        dt = agora - self.t0 if self.t0 else None
        saida, amostras, amostras_io = [], {}, {}
        for d in self.proc.iterdir():
            if not d.name.isdigit():
                continue
            try:
                raw = (d / "stat").read_text()
                c = raw[raw.rfind(")") + 2:].split()
                uid = (d / "status").read_text().split("Uid:", 1)[1].splitlines()[0].split()
                if self.uid_alvo is not None and int(uid[0]) != self.uid_alvo:
                    chave = (int(d.name), int(c[19]))
                    ticks = int(c[11]) + int(c[12])
                    ant = self.antes.get(chave)
                    cpu = max(0, 100 * (ticks-ant) / self.hz / dt) if ant is not None and dt else None
                    amostras[chave] = ticks
                    saida.append({"pid":chave[0],"inicio":chave[1],"ppid":int(c[1]),
                        "uid":int(uid[0]),"uids":[int(x) for x in uid],"nome":raw[raw.find("(")+1:raw.rfind(")")],
                        "exe":"","cgroup":"","cpu":cpu,"threads":int(c[17]),"nice":int(c[16]),"amb":{}})
                    continue
                exe = os.readlink(d / "exe")
                args = (d / "cmdline").read_text(errors="replace").split("\0")[:128]
                if c[0] in ("Z", "X"):
                    continue
                cg = next((x[3:] for x in (d / "cgroup").read_text().splitlines() if x.startswith("0::")), "")
                amb = dict(x.split("=", 1) for x in (d / "environ").read_text(errors="replace").split("\0") if "=" in x)
                chave = (int(d.name), int(c[19]))
                ticks = int(c[11]) + int(c[12])
                anterior = self.antes.get(chave)
                cpu = max(0, 100 * (ticks - anterior) / self.hz / dt) if anterior is not None and dt else None
                amostras[chave] = ticks
                io_dados = dict(x.split(":", 1) for x in ler(d / "io").splitlines() if ":" in x)
                io_total = sum(int(io_dados[k]) for k in ("read_bytes", "write_bytes")) if all(k in io_dados for k in ("read_bytes", "write_bytes")) else None
                anterior_io = self.io_antes.get(chave)
                io_taxa = max(0, (io_total - anterior_io) / dt) if io_total is not None and anterior_io is not None and dt else None
                if io_total is not None:
                    amostras_io[chave] = io_total
                # Confere identidade depois de ler metadados (PID reutilizado durante a coleta).
                fim = (d / "stat").read_text()
                if fim[fim.rfind(")") + 2:].split()[19] != c[19]:
                    continue
                saida.append({"pid": chave[0], "inicio": chave[1], "ppid": int(c[1]),
                              "uid": int(uid[0]), "uids": [int(x) for x in uid],
                              "nome": raw[raw.find("(") + 1:raw.rfind(")")], "exe": exe, "args": args,
                              "cgroup": cg, "cpu": cpu, "io_bytes_s": io_taxa, "nice": int(c[16]), "threads": int(c[17]),
                              "amb": {k: amb[k] for k in ("SteamAppId", "LUTRIS_GAME_UUID", "HEROIC_APP_NAME",
                                      "GURIM_JOGO", "PROGAMER_GAME") if k in amb}})
            except (OSError, ValueError, IndexError):
                # Sem identidade completa, o processo nunca é candidato a alterações.
                saida.append({"pid": int(d.name), "nome": "inacessível", "uid": None,
                              "ppid": 0, "cgroup": "", "cpu": None, "threads": None})
        self.antes, self.io_antes, self.t0 = amostras, amostras_io, agora
        return saida

    def threads(self, linhas):
        """Amostra limitada: jogos e até 4 tarefas de fundo; até 128 threads por processo."""
        agora, novos, saida = time.monotonic(), {}, []
        dt = agora - self.threads_t0 if self.threads_t0 else None
        alvos = [r for r in linhas if r["jogo"]][:8]
        alvos += sorted((r for r in linhas if r["categoria"] == "C"),
                        key=lambda r: r["cpu"] or 0, reverse=True)[:4]
        for r in alvos:
            try:
                tarefas = sorted((self.proc / str(r["pid"]) / "task").iterdir())[:128]
                for d in tarefas:
                    raw = (d / "stat").read_text()
                    c = raw[raw.rfind(")") + 2:].split()
                    chave = (r["pid"], r.get("inicio"), int(d.name), int(c[19]))
                    ticks = int(c[11]) + int(c[12])
                    anterior = self.threads_antes.get(chave)
                    cpu = max(0, 100 * (ticks - anterior) / self.hz / dt) if anterior is not None and dt else None
                    novos[chave] = ticks
                    saida.append({"pid": r["pid"], "tid": int(d.name), "cpu": cpu,
                                  "nome": raw[raw.find("(") + 1:raw.rfind(")")], "jogo": r["jogo"]})
            except (OSError, ValueError, IndexError):
                pass
        self.threads_antes, self.threads_t0 = novos, agora
        return saida


def jogo(p, extras):
    exe = p.get("exe", "")
    nome = os.path.basename(exe)
    a = p.get("amb", {})
    marca = (a.get("SteamAppId", "0") not in ("", "0", "769") or a.get("LUTRIS_GAME_UUID")
             or a.get("HEROIC_APP_NAME") or a.get("GURIM_JOGO") == "1" or a.get("PROGAMER_GAME") == "1")
    if nome in {"wine", "wine64", "wine-preloader", "wine64-preloader"}:
        executaveis = [x.replace("\\", "/").rsplit("/", 1)[-1].lower() for x in p.get("args", [])
                       if x.lower().endswith(".exe")]
        return bool(marca and executaveis and executaveis[0] not in WINDOWS_AUX)
    if (nome in IMPORTANTES | PROTEGIDOS | AUXILIARES_JOGO or re.fullmatch(r"python(?:[23](?:\.\d+)*)?", nome) or nome.lower() in WINDOWS_AUX
            or nome.startswith(("gurim", "steam-runtime", "pressure-vessel", "crashpad", "crashhandler"))):
        return False
    return bool(marca or (exe.startswith("/") and exe in extras))


def classificar(processos, uid, pref):
    por_pid = {p["pid"]: p for p in processos}
    jogos = {p["pid"] for p in processos if uid is not None and p.get("uid") == uid
             and jogo(p, lista(pref.get("jogos_extras")))}
    protegidos = set(jogos)
    # Ancestrais e descendentes do jogo são dependências conservadoras.
    for pid in jogos:
        visto = set()
        while pid in por_pid and pid not in visto:
            visto.add(pid)
            protegidos.add(pid)
            pid = por_pid[pid].get("ppid", 0)
    descendentes = set(jogos)
    while True:
        novos = {p["pid"] for p in processos if p.get("ppid") in descendentes}
        if novos <= descendentes:
            break
        descendentes |= novos
    protegidos |= descendentes
    excecoes = set(lista(pref.get("gaming_excecoes")))
    permitidas = set(lista(pref.get("gaming_unidades_fundo")))
    saida = []
    for p in processos:
        r = {k: v for k, v in p.items() if k not in ("amb", "uids", "args")}
        unidade = p.get("cgroup", "").rsplit("/", 1)[-1]
        nome = os.path.basename(p.get("exe", ""))
        r.update(unidade=unidade, categoria="?", acao="ignorado por segurança", sugerida="nenhuma")
        if p.get("uid") is None:
            motivo = "Identidade ou metadados inacessíveis; dependências desconhecidas."
        elif p["uid"] != uid or p["uid"] < 1000 or p.get("uids") != [uid] * 4:
            r.update(categoria="A", acao="mantido")
            motivo = "Sistema, outro proprietário ou credenciais especiais."
        elif (p["pid"] in protegidos or nome in PROTEGIDOS or
              UNIDADES_PROTEGIDAS.search(unidade) or p.get("exe", "").startswith("/usr/lib/systemd/")):
            r.update(categoria="A", acao="mantido")
            motivo = "Jogo/dependência, sessão, áudio ou componente protegido."
        elif (nome in IMPORTANTES or nome.startswith("gurim") or "/gurim/" in p.get("exe", "")
              or p.get("exe") in excecoes or unidade in excecoes):
            r.update(categoria="B", acao="mantido")
            motivo = "Comunicação, captura, launcher, Gurim ou exceção do usuário."
        elif (unidade in permitidas or indexador_instalado(p.get("exe", ""))) and UNIDADE.fullmatch(unidade):
            r.update(categoria="C", sugerida="reduzir pesos de CPU e I/O da unidade")
            motivo = "Indexador instalado ou unidade de fundo autorizada; depende de validar grupo e dependências."
        elif unidade.endswith(".scope"):
            r.update(categoria="B", acao="mantido")
            motivo = "Aplicativo interativo; uso atual e dependências não comprovados."
        else:
            motivo = "Função não comprovada; autorize uma unidade de fundo após revisão."
        r["motivo"] = motivo
        r["jogo"] = p["pid"] in jogos
        saida.append(r)
    # Não permitir uma unidade que compartilhe processos protegidos ou desconhecidos.
    bloqueados = {r["cgroup"] for r in saida if r["categoria"] != "C"}
    for r in saida:
        if r["categoria"] == "C" and r["cgroup"] in bloqueados:
            r.update(sugerida="nenhuma", motivo="Grupo compartilhado com processo protegido ou desconhecido.")
    return saida


def validar_unidade(cg, uid):
    unidade = cg.rsplit("/", 1)[-1]
    if not UNIDADE.fullmatch(unidade):
        return False, "Nome de unidade inválido."
    try:
        dono = pwd.getpwuid(uid).pw_name
        cmd = ["/usr/sbin/runuser", "-u", dono, "--", "/usr/bin/systemctl", "--user", "show",
               "--property=Id,ActiveState,ControlGroup,FragmentPath,RequiredBy,RequisiteOf,BoundBy,ConsistsOf",
               "--", unidade]
        env = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C", "XDG_RUNTIME_DIR": f"/run/user/{uid}",
               "DBUS_SESSION_BUS_ADDRESS": f"unix:path=/run/user/{uid}/bus"}
        r = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=3, stdin=subprocess.DEVNULL)
        if r.returncode:
            return False, "Não foi possível verificar a unidade e suas dependências."
        dados = dict(x.split("=", 1) for x in r.stdout.splitlines() if "=" in x)
        if dados.get("ControlGroup") != cg or dados.get("ActiveState") != "active" or dados.get("Id") != unidade:
            return False, "Unidade inativa, alias ou cgroup divergente."
        for chave in ("RequiredBy", "RequisiteOf", "BoundBy", "ConsistsOf"):
            if chave not in dados or dados[chave]:
                return False, "Outra unidade depende deste serviço, ou dependências não verificadas."
        fragmento = Path(dados.get("FragmentPath", ""))
        if not str(fragmento).startswith(("/usr/lib/systemd/user/", "/lib/systemd/user/", "/etc/systemd/user/")):
            return False, "Função da unidade sem definição instalada e confiável."
        st = fragmento.stat()
        if st.st_uid != 0 or st.st_mode & 0o022:
            return False, "Definição da unidade editável por usuário; revisão necessária."
        return True, "Unidade instalada, identidade e dependências verificadas."
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as e:
        return False, f"Verificação indisponível: {e}"


class Pesos:
    """Backend restrito a cgroups de serviços do usuário; diário root e identidade por inode."""
    def __init__(self, estado="/run/gurim-nucleos/gaming", raiz="/sys/fs/cgroup"):
        self.estado = Path(estado)
        self.raiz = Path(raiz)
        self.pendentes = {}
        self.eventos = []
        self.boot = ler("/proc/sys/kernel/random/boot_id")
        self.carregar()

    def registrar(self, acao, motivo, **dados):
        e = dict(atualizado=time.time(), acao=acao, motivo=motivo, **dados)
        self.eventos = (self.eventos + [e])[-100:]
        LOG.warning("%s", json.dumps(e, ensure_ascii=False))

    def carregar(self):
        try:
            self.pendentes = json.loads((self.estado / "diario.json").read_text())
        except FileNotFoundError:
            pass
        except (OSError, ValueError):
            raise RuntimeError("Diário Gaming ilegível; novas alterações bloqueadas")

    def salvar(self):
        self.estado.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(self.estado, 0o700)
        tmp = self.estado / "diario.tmp"
        with open(tmp, "w") as f:
            json.dump(self.pendentes, f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.estado / "diario.json")

    def caminho(self, cg, uid, restaurando=False, priorizar=False):
        # Apenas serviço folha de app/background slice do dono da sessão. Sem scopes de sessão,
        # serviços do sistema, slice pai, caminhos relativos ou unidades aninhadas.
        tipo = r"(?:service|scope)" if (priorizar or restaurando) else "service"
        pat = rf"/user.slice/user-{uid}\.slice/user@{uid}\.service/(app|background)\.slice/[^/]+\.{tipo}"
        if uid is None or uid < 1000 or not re.fullmatch(pat, cg) or ".." in cg:
            raise ValueError("cgroup fora do escopo permitido")
        p = self.raiz / cg.lstrip("/")
        if p.resolve() != p or (not restaurando and any(x.is_dir() for x in p.iterdir())):
            raise ValueError("cgroup compartilhado, aninhado ou com caminho indireto")
        return p

    @staticmethod
    def membros(p):
        return {int(x) for x in (p / "cgroup.procs").read_text().split()}

    def aplicar(self, cg, uid, pids, recursos=("cpu.weight",), priorizar=False, papel="jogo"):
        try:
            p = self.caminho(cg, uid, priorizar=priorizar)
            if self.membros(p) != set(pids) or not pids:
                raise ValueError("membros mudaram ou não foram classificados")
            if cg in self.pendentes:
                r = self.pendentes[cg]
                st = p.stat()
                if r["boot"] != self.boot or (st.st_ino, st.st_dev) != (r["inode"], r["dev"]):
                    raise ValueError("unidade recriada durante a sessão")
                if any(ler(p / nome) != v["aplicado"] for nome, v in r["valores"].items()):
                    raise ValueError("peso alterado externamente durante a sessão")
                return True
            valores = {}
            for nome in recursos:
                raw = ler(p / nome)
                if nome == "cpu.max":
                    if priorizar:
                        raise ValueError("Nunca impor cota ao jogo ou ao OBS")
                    mmax = re.fullmatch(r"(max|\d+) (\d+)", raw)
                    if not mmax:
                        continue
                    cpus = len(os.sched_getaffinity(0))
                    quota = max(1000, cpus * 1000)  # 1% da capacidade total, período de 100 ms
                    anterior = float("inf") if mmax[1] == "max" else int(mmax[1]) / int(mmax[2])
                    if anterior > quota / 100000:
                        valores[nome] = {"antes": raw, "aplicado": f"{quota} 100000"}
                    continue
                # io.weight usa 'default N'; não tocar em pesos específicos por dispositivo.
                m = re.fullmatch(r"(?:default )?(\d+)", raw)
                alvo = 200 if priorizar else 25
                mudar = m and 1 <= int(m[1]) <= 10000 and (int(m[1]) < alvo if priorizar else int(m[1]) > alvo)
                if mudar:
                    valores[nome] = {"antes": raw, "aplicado": ("default " if nome == "io.weight" else "") + str(alvo)}
            if not valores:
                raise ValueError("controladores indisponíveis ou pesos já reduzidos")
            st = p.stat()
            self.pendentes[cg] = dict(uid=uid, inode=st.st_ino, dev=st.st_dev,
                                     boot=self.boot, valores=valores, recursos=list(recursos), jogo=priorizar and papel == "jogo", papel=papel if priorizar else "fundo")
            self.salvar()  # write-ahead: também cobre aplicação parcial e queda do serviço
            for nome, v in valores.items():
                if p.stat().st_ino != st.st_ino or self.membros(p) != set(pids):
                    raise ValueError("identidade/membros alterados antes da escrita")
                (p / nome).write_text(v["aplicado"])
                if ler(p / nome) != v["aplicado"]:
                    raise OSError("controlador não confirmou o peso")
            self.registrar("priorizado" if priorizar else "rebaixado em prioridade",
                           "Pesos do jogo elevados; todos os núcleos preservados." if priorizar else
                           "Recursos de fundo reduzidos; cota de 1% total quando disponível, sem restringir núcleos.", cgroup=cg)
            return True
        except (OSError, ValueError) as e:
            self.registrar("ignorado por segurança", str(e), cgroup=cg)
            if cg in self.pendentes:
                self.restaurar({cg})
            return False

    def restaurar(self, grupos=None):
        for cg in list(self.pendentes):
            if grupos is not None and cg not in grupos:
                continue
            r = self.pendentes[cg]
            try:
                p = self.caminho(cg, r["uid"], restaurando=True)
                s = p.stat()
                if r["boot"] != self.boot or (s.st_ino, s.st_dev) != (r["inode"], r["dev"]):
                    self.registrar("ignorado por segurança", "Unidade recriada; estado antigo não será aplicado.", cgroup=cg)
                else:
                    for nome, v in list(r["valores"].items()):
                        atual = ler(p / nome)
                        if atual == v["aplicado"]:
                            (p / nome).write_text(v["antes"])
                            if ler(p / nome) != v["antes"]:
                                raise OSError("restauração não confirmada")
                        elif atual != v["antes"]:
                            self.registrar("ignorado por segurança", "Peso alterado externamente; preservado.", cgroup=cg, recurso=nome)
                        del r["valores"][nome]
                    self.registrar("restaurado", "Pesos originais restaurados.", cgroup=cg)
                del self.pendentes[cg]
                self.salvar()
            except FileNotFoundError:
                if (self.raiz / cg.lstrip("/")).exists():
                    self.registrar("falha na restauração", "Controlador indisponível; diário retido para nova tentativa.", cgroup=cg)
                else:
                    self.registrar("finalizado", "Unidade já não existe; não há ajuste residual.", cgroup=cg)
                    del self.pendentes[cg]
                self.salvar()
            except (OSError, ValueError) as e:
                self.registrar("falha na restauração", str(e), cgroup=cg)
                self.salvar()  # reter e tentar novamente no próximo ciclo/reinício


class Energia:
    """HoldProfile do daemon existente. O hold desaparece se o processo/conexão morrer."""
    def __init__(self):
        self.hold = None
        self.proxima_tentativa = 0
        self.motivo = "Aguardando jogo ou aplicação manual."
        self.original = None

    @staticmethod
    def comando(*args):
        return subprocess.run(["/usr/bin/powerprofilesctl", *args], capture_output=True, text=True,
                              timeout=3, stdin=subprocess.DEVNULL)

    def atualizar(self, ligar):
        if not ligar:
            self.desligar()
            return {"ativo": False, "solicitado": False, "motivo": self.motivo}
        try:
            if self.hold is not None and self.hold.poll() is not None:
                self.hold = None
                self.motivo = "O serviço de energia recusou ou encerrou a solicitação."
            if self.hold is None and time.monotonic() >= self.proxima_tentativa:
                self.proxima_tentativa = time.monotonic() + 15
                capacidades = self.comando("list")
                if capacidades.returncode or not re.search(r"^\s*\*?\s*performance:", capacidades.stdout, re.M):
                    self.motivo = "Perfil Desempenho indisponível neste sistema."
                    return {"ativo": False, "solicitado": False, "motivo": self.motivo}
                self.original = self.comando("get").stdout.strip()
                self.hold = subprocess.Popen(["/usr/bin/powerprofilesctl", "launch", "-p", "performance",
                    "-r", "Perfil Gaming (Gurim Jogos)", "-i", "io.github.gurim.Jogos", "--", "/usr/bin/sleep", "infinity"],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
            atual = self.comando("get").stdout.strip() if self.hold else ""
            ativo = bool(self.hold and self.hold.poll() is None and atual == "performance")
            self.motivo = "Perfil Desempenho aplicado temporariamente." if ativo else "Solicitação de Desempenho aguardando confirmação; outro hold pode prevalecer."
            return {"ativo": ativo, "solicitado": self.hold is not None, "perfil": atual,
                    "original": self.original, "motivo": self.motivo}
        except (OSError, subprocess.SubprocessError) as e:
            self.motivo = f"Energia indisponível: {e}"
            return {"ativo": False, "solicitado": self.hold is not None, "motivo": self.motivo}

    def desligar(self):
        if self.hold is not None:
            if self.hold.poll() is None:
                self.hold.terminate()
                try:
                    self.hold.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    self.motivo = "Aguardando liberação do hold de energia."
                    return
            self.hold = None
            self.motivo = "Solicitação temporária liberada; perfil anterior preservado."
        self.proxima_tentativa = 0


class Perfil:
    def __init__(self, backend=None, coletor=None, energia=None):
        self.energia = energia or Energia()
        self.iniciado = time.time()
        self.pedido_consumido = 0
        self.jogava = False
        self.backend = backend or Pesos()
        self.coletor = coletor or Coletor()
        self.backend.restaurar()
        self.ultimos = {}

    def parar(self):
        self.energia.desligar()
        self.backend.restaurar()

    def ciclo(self, uid, pref, autorizado=False):
        self.coletor.uid_alvo = uid
        linhas = classificar(self.coletor.coletar(), uid, pref)
        jogando = any(r["jogo"] for r in linhas)
        # A autorização persistida vale na sessão gráfica ativa. A janela serve apenas
        # para a preparação manual; fechar a interface não pode anular um jogo detectado.
        sessao_ativa = isinstance(uid, int) and not isinstance(uid, bool) and uid >= 1000
        habilitado = pref.get("gaming_automatico") is True and sessao_ativa
        automatico = habilitado and jogando
        pedido = pref.get("gaming_preparar", 0)
        if not isinstance(pedido, (int, float)):
            pedido = 0
        if self.jogava and not jogando:
            self.pedido_consumido = max(self.pedido_consumido, pedido)
        preparando = (habilitado and autorizado and not jogando and pedido > max(self.iniciado, self.pedido_consumido)
                      and 0 <= time.time() - pedido < 300)
        self.jogava = jogando
        energia = self.energia.atualizar((automatico or preparando) and pref.get("gaming_energia", True) is True)
        grupos_jogo = {}
        papeis = {}
        if automatico:
            for r in linhas:
                if r["jogo"] or (pref.get("prioridade_obs", True) is True and r.get("uid") == uid
                                  and os.path.basename(r.get("exe", "")) in {"obs", "obs-ffmpeg-mux", "obs-browser-page"}):
                    cg = r["cgroup"]
                    membros = [m for m in linhas if m["cgroup"] == cg]
                    if membros and all(m.get("uid") == uid and m.get("inicio") is not None for m in membros):
                        grupos_jogo[cg] = membros
                        if r["jogo"] or cg not in papeis:
                            papeis[cg] = "jogo" if r["jogo"] else "OBS"
        grupos = {}
        for r in linhas:
            if r["categoria"] == "C" and r["sugerida"] != "nenhuma":
                grupos.setdefault(r["cgroup"], []).append(r)
        # CPU primeiro. I/O somente quando há tráfego e pressão real; nunca reduzir ambos
        # indiscriminadamente. PSI ausente significa que não há evidência suficiente.
        psi = re.search(r"^some avg10=([0-9.]+)", ler("/proc/pressure/io"), re.M)
        pressao_io = float(psi[1]) if psi else 0
        alvos = {}
        for cg, rs in grupos.items():
            limitar = pref.get("gaming_limitar_fundo", True) is True
            limitado = "cpu.max" in self.backend.pendentes.get(cg, {}).get("valores", {})
            cpu = sum(r["cpu"] or 0 for r in rs)
            if limitar and (cpu >= len(os.sched_getaffinity(0)) or limitado):
                alvos[cg] = ("cpu.weight", "cpu.max")
            elif cpu >= 50:
                alvos[cg] = ("cpu.weight",)
            elif pressao_io >= 1 and sum(r.get("io_bytes_s") or 0 for r in rs) >= 8 * 1024**2:
                alvos[cg] = ("io.weight",)
            if cg in alvos:
                for r in rs:
                    r["sugerida"] = "reduzir peso de " + ("CPU (cota 1% total)" if "cpu.max" in alvos[cg] else "CPU" if alvos[cg] == ("cpu.weight",) else "I/O")
        manter = (set(alvos) | set(grupos_jogo)) if automatico else set()
        trocar = {cg for cg in set(alvos) & set(self.backend.pendentes)
                  if set(self.backend.pendentes[cg].get("recursos", self.backend.pendentes[cg]["valores"])) != set(alvos[cg])}
        self.backend.restaurar((set(self.backend.pendentes) - manter) | trocar)
        for cg, membros in grupos_jogo.items():
            aplicou = self.backend.aplicar(cg, uid, [m["pid"] for m in membros],
                                          ("cpu.weight", "io.weight"), priorizar=True, papel=papeis[cg])
            for r in membros:
                r["acao"] = "priorizado" if aplicou else "ignorado por segurança"
                r["motivo"] += (" Pesos do grupo do jogo elevados de forma temporária." if aplicou else
                                " Não foi possível priorizar este cgroup; consulte os registros.")
        for cg, rs in grupos.items():
            if cg not in alvos:
                for r in rs:
                    r["motivo"] += " Sem contenção de CPU ou I/O comprovada nesta amostra."
            elif automatico:
                segura, motivo = validar_unidade(cg, uid)
                aplicou = segura and self.backend.aplicar(cg, uid, [r["pid"] for r in rs], alvos[cg])
                if not aplicou:
                    self.backend.restaurar({cg})
                for r in rs:
                    r["acao"] = "rebaixado em prioridade" if aplicou else "ignorado por segurança"
                    r["motivo"] += " " + motivo
            else:
                for r in rs:
                    r["acao"] = "observado" if not automatico else "ignorado por segurança"
        # Registro de transições, sem repetir todos os processos a cada ciclo.
        atuais = {}
        for r in linhas:
            chave = (r["pid"], r.get("inicio"))
            assinatura = (r["acao"], r["sugerida"], r["motivo"])
            if self.ultimos.get(chave) != assinatura:
                self.backend.registrar(r["acao"], r["motivo"], pid=r["pid"], inicio=r.get("inicio"), sugerida=r["sugerida"])
            atuais[chave] = assinatura
        self.ultimos = atuais
        return {"experimental": True, "modo": ("automático — jogo em execução" if automatico else
                "preparado antes do jogo" if preparando else "automático — aguardando jogo" if habilitado else "observação"),
                "automatico_habilitado": pref.get("gaming_automatico") is True,
                "autorizado": sessao_ativa, "interface_ativa": autorizado, "preparando": preparando, "energia": energia,
                "ajustes_ativos": [{"cgroup": cg, "jogo": r.get("jogo", False), "papel": r.get("papel", "fundo"), "recursos": r["valores"]}
                                   for cg, r in self.backend.pendentes.items()],
                "jogando": jogando, "jogos": [r["nome"] for r in linhas if r["jogo"]],
                "processos": linhas, "threads": self.coletor.threads(linhas), "eventos": self.backend.eventos,
                "pendentes_restauracao": len(self.backend.pendentes),
                "aviso": "Suspensão, encerramento, adiamento e afinidade bloqueados nesta etapa. "
                         "Threads são contabilizadas, sem ajustes individuais. GPU: use o monitor existente."}


if __name__ == "__main__":
    import sys
    if sys.argv[1:] == ["--restaurar"]:
        b = Pesos()
        b.restaurar()
        sys.exit(bool(b.pendentes))
    sys.exit("Use pelo serviço gurim-nucleos; única operação avulsa: --restaurar")
