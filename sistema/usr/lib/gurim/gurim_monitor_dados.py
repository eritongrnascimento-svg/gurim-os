"""Gurim Monitor: leitura dos números do sistema (sem GTK). Tudo vem de /proc e /sys, mais psutil para
processos e sensores e nvidia-smi para placas NVIDIA. Cada classe guarda a leitura anterior e devolve
taxas (%, bytes/s) desde a última chamada; o app chama a cada 2 s, só com a janela visível."""
import os
import subprocess
import time

try:
    import psutil
except ImportError:    # o app avisa; a visão geral funciona sem
    psutil = None


def _ler(caminho, padrao=""):
    try:
        with open(caminho, encoding="utf-8", errors="replace") as f:
            return f.read().strip()
    except OSError:
        return padrao


def _int(caminho, padrao=0):
    try:
        return int(_ler(caminho) or padrao)
    except ValueError:
        return padrao


# ------------------------------------------------------------------ processador
class Cpu:
    def __init__(self):
        self.antes = None
        self.nome = self._modelo()
        self.nucleos = os.cpu_count() or 1

    @staticmethod
    def _modelo():
        for linha in _ler("/proc/cpuinfo").splitlines():
            if linha.startswith("model name"):
                nome = linha.split(":", 1)[1].strip()
                for lixo in ("(R)", "(TM)", "(tm)", "CPU ", "Processor", "with Radeon Graphics"):
                    nome = nome.replace(lixo, "")
                return " ".join(nome.split())
        return "Processador"

    @staticmethod
    def _tempos():
        t = {}
        for linha in _ler("/proc/stat").splitlines():
            if not linha.startswith("cpu"):
                break
            c = linha.split()
            v = [int(x) for x in c[1:9]]
            ocioso = v[3] + v[4]
            t[c[0]] = (sum(v), ocioso)
        return t

    def ler(self):
        """{'total': %, 'nucleos': [%...], 'mhz': média, 'mhz_max'}"""
        agora = self._tempos()
        res = {"total": 0.0, "nucleos": []}
        if self.antes:
            for k in sorted(agora, key=lambda x: (x != "cpu", int(x[3:] or -1))):
                tot0, oc0 = self.antes.get(k, agora[k])
                tot1, oc1 = agora[k]
                dt = tot1 - tot0
                pct = 100.0 * (1 - (oc1 - oc0) / dt) if dt > 0 else 0.0
                if k == "cpu":
                    res["total"] = max(0.0, pct)
                else:
                    res["nucleos"].append(max(0.0, pct))
        else:
            res["nucleos"] = [0.0] * self.nucleos
        self.antes = agora
        freqs = []
        for i in range(self.nucleos):
            f = _int(f"/sys/devices/system/cpu/cpu{i}/cpufreq/scaling_cur_freq")
            if f:
                freqs.append(f / 1000)
        res["mhz"] = sum(freqs) / len(freqs) if freqs else 0
        res["mhz_max"] = _int("/sys/devices/system/cpu/cpu0/cpufreq/cpuinfo_max_freq") / 1000
        try:
            res["carga"] = os.getloadavg()
        except OSError:
            res["carga"] = (0, 0, 0)
        return res


# ------------------------------------------------------------------ memória
def memoria():
    m = {}
    for linha in _ler("/proc/meminfo").splitlines():
        k, _, v = linha.partition(":")
        partes = v.split()
        if partes:
            m[k] = int(partes[0]) * 1024
    total = m.get("MemTotal", 1)
    disp = m.get("MemAvailable", 0)
    cache = m.get("Cached", 0) + m.get("Buffers", 0) + m.get("SReclaimable", 0) - m.get("Shmem", 0)
    swap_t = m.get("SwapTotal", 0)
    swap_u = swap_t - m.get("SwapFree", 0)
    return {"total": total, "usado": total - disp, "disponivel": disp, "cache": max(0, cache),
            "swap_total": swap_t, "swap_usado": swap_u,
            "pct": 100.0 * (total - disp) / total, "swap_pct": 100.0 * swap_u / swap_t if swap_t else 0.0}


# ------------------------------------------------------------------ discos
class Discos:
    def __init__(self):
        self.antes, self.t0 = None, None

    @staticmethod
    def _fisicos():
        """Discos inteiros (sem partições, loop, ram, zram)."""
        saida = []
        for n in sorted(os.listdir("/sys/block")) if os.path.isdir("/sys/block") else []:
            if n.startswith(("loop", "ram", "zram", "dm-", "sr", "md")):
                continue
            saida.append(n)
        return saida

    def ler(self):
        agora, t = {}, time.monotonic()
        fis = set(self._fisicos())
        for linha in _ler("/proc/diskstats").splitlines():
            c = linha.split()
            if len(c) > 9 and c[2] in fis:
                agora[c[2]] = (int(c[5]) * 512, int(c[9]) * 512)
        taxas = {}
        if self.antes:
            dt = max(0.1, t - self.t0)
            for n, (l1, e1) in agora.items():
                l0, e0 = self.antes.get(n, (l1, e1))
                taxas[n] = ((l1 - l0) / dt, (e1 - e0) / dt)
        self.antes, self.t0 = agora, t
        modelos = {n: (_ler(f"/sys/block/{n}/device/model") or n).strip() for n in agora}
        tamanhos = {n: _int(f"/sys/block/{n}/size") * 512 for n in agora}
        leitura = sum(v[0] for v in taxas.values())
        escrita = sum(v[1] for v in taxas.values())
        return {"taxas": taxas, "modelos": modelos, "tamanhos": tamanhos, "leitura": leitura, "escrita": escrita,
                "particoes": self.particoes()}

    @staticmethod
    def particoes():
        if psutil is None:
            return []
        vistos, saida = set(), []
        for p in psutil.disk_partitions(all=False):
            if p.fstype in ("squashfs", "tmpfs", "devtmpfs", "overlay") or p.device in vistos:
                continue
            if p.mountpoint.startswith(("/snap", "/boot/efi", "/var/lib/flatpak")) and p.mountpoint != "/":
                continue
            vistos.add(p.device)
            try:
                u = psutil.disk_usage(p.mountpoint)
            except OSError:
                continue
            saida.append({"ponto": p.mountpoint, "dispositivo": p.device, "tipo": p.fstype, "total": u.total,
                          "usado": u.used, "pct": u.percent})
        return saida


# ------------------------------------------------------------------ rede
class Rede:
    def __init__(self):
        self.antes, self.t0 = None, None

    def ler(self):
        agora, t = {}, time.monotonic()
        for linha in _ler("/proc/net/dev").splitlines()[2:]:
            nome, _, resto = linha.partition(":")
            nome = nome.strip()
            if nome == "lo" or nome.startswith(("veth", "docker", "virbr", "br-")):
                continue
            c = resto.split()
            agora[nome] = (int(c[0]), int(c[8]))
        baixa = sobe = 0.0
        if self.antes:
            dt = max(0.1, t - self.t0)
            for n, (r1, s1) in agora.items():
                r0, s0 = self.antes.get(n, (r1, s1))
                baixa += (r1 - r0) / dt
                sobe += (s1 - s0) / dt
        self.antes, self.t0 = agora, t
        ativas = [n for n in agora if _ler(f"/sys/class/net/{n}/operstate") == "up"]
        return {"baixa": max(0.0, baixa), "sobe": max(0.0, sobe), "interfaces": ativas,
                "total_baixado": sum(v[0] for v in agora.values()), "total_enviado": sum(v[1] for v in agora.values())}


# ------------------------------------------------------------------ placa de vídeo
VENDOR = {"0x10de": "NVIDIA", "0x1002": "AMD", "0x8086": "Intel"}


def placas():
    """Placas pelo /sys/class/drm (card0, card1...): fabricante e caminho do dispositivo."""
    saida = []
    base = "/sys/class/drm"
    for n in sorted(os.listdir(base)) if os.path.isdir(base) else []:
        if not n.startswith("card") or "-" in n:
            continue
        dev = os.path.join(base, n, "device")
        v = _ler(os.path.join(dev, "vendor"))
        if v in VENDOR:
            saida.append({"card": n, "fabricante": VENDOR[v], "dev": dev})
    return saida


class Gpu:
    def __init__(self):
        self.placas = placas()
        self.nvidia_smi = None
        for p in ("/usr/bin/nvidia-smi", "/bin/nvidia-smi"):
            if os.path.exists(p):
                self.nvidia_smi = p

    def ler(self):
        """Lista de {'nome', 'uso', 'vram_usada', 'vram_total', 'temp', 'watts'} (None = não disponível)."""
        saida = []
        if any(p["fabricante"] == "NVIDIA" for p in self.placas) and self.nvidia_smi:
            try:
                r = subprocess.run([self.nvidia_smi, "--query-gpu=name,utilization.gpu,memory.used,memory.total,"
                                    "temperature.gpu,power.draw", "--format=csv,noheader,nounits"],
                                   capture_output=True, text=True, timeout=3, stdin=subprocess.DEVNULL)
                for linha in r.stdout.strip().splitlines():
                    c = [x.strip() for x in linha.split(",")]

                    def num(x):
                        try:
                            return float(x)
                        except ValueError:
                            return None
                    saida.append({"nome": c[0], "fabricante": "NVIDIA", "uso": num(c[1]),
                                  "vram_usada": (num(c[2]) or 0) * 1048576, "vram_total": (num(c[3]) or 0) * 1048576,
                                  "temp": num(c[4]), "watts": num(c[5])})
            except (OSError, subprocess.SubprocessError, IndexError):
                pass
        for p in self.placas:
            if p["fabricante"] == "NVIDIA":
                continue
            dev = p["dev"]
            uso = _ler(os.path.join(dev, "gpu_busy_percent"))
            temp = None
            hw = os.path.join(dev, "hwmon")
            if os.path.isdir(hw):
                for h in os.listdir(hw):
                    t = _int(os.path.join(hw, h, "temp1_input"))
                    if t:
                        temp = t / 1000
            nome = {"AMD": "Placa AMD Radeon", "Intel": "Vídeo Intel"}[p["fabricante"]]
            info = {"nome": nome, "fabricante": p["fabricante"], "uso": float(uso) if uso.isdigit() else None,
                    "vram_usada": _int(os.path.join(dev, "mem_info_vram_used")) or None,
                    "vram_total": _int(os.path.join(dev, "mem_info_vram_total")) or None, "temp": temp,
                    "watts": None}
            if p["fabricante"] == "Intel" and info["uso"] is None:
                cur = _int(f"/sys/class/drm/{p['card']}/gt_cur_freq_mhz")
                mx = _int(f"/sys/class/drm/{p['card']}/gt_max_freq_mhz")
                if cur and mx:
                    info["uso"] = None
                    info["mhz"] = cur
            saida.append(info)
        return saida


# ------------------------------------------------------------------ temperaturas
def temperaturas():
    """[(rótulo, °C, crítico)] dos sensores mais úteis: processador, NVMe, placa, bateria."""
    if psutil is None or not hasattr(psutil, "sensors_temperatures"):
        return []
    try:
        s = psutil.sensors_temperatures()
    except Exception:
        return []
    nomes = {"coretemp": "Processador", "k10temp": "Processador", "zenpower": "Processador", "nvme": "SSD NVMe",
             "amdgpu": "Placa AMD", "acpitz": "Placa-mãe", "iwlwifi_1": "Wi-Fi", "BAT0": "Bateria",
             "drivetemp": "Disco", "spd5118": "Memória"}
    saida = []
    for chip, lista in s.items():
        rot = nomes.get(chip, chip)
        for t in lista:
            if chip in ("coretemp",) and t.label and not t.label.startswith("Package"):
                continue
            if chip in ("k10temp", "zenpower") and t.label not in ("Tctl", "Tdie", ""):
                continue
            if chip == "nvme" and t.label not in ("Composite", ""):
                continue
            nome = rot
            if chip == "nvme" and sum(1 for c in saida if c[0].startswith("SSD NVMe")) > 0:
                nome = f"SSD NVMe {sum(1 for c in saida if c[0].startswith('SSD NVMe')) + 1}"
            if t.current and 0 < t.current < 150:
                saida.append((nome, t.current, t.critical or t.high))
    contagem, uni = {}, []
    for n, c, cr in saida:
        contagem[n] = contagem.get(n, 0) + 1
        uni.append((n if contagem[n] == 1 else f"{n} {contagem[n]}", c, cr))
    return uni[:10]


# ------------------------------------------------------------------ processos
class Processos:
    """Lista de processos com CPU% entre leituras (psutil guarda o estado por objeto)."""

    def __init__(self):
        self.cache = {}
        self.uid = os.getuid()

    def ler(self, todos=True):
        if psutil is None:
            return []
        saida, vivos = [], set()
        for p in psutil.process_iter(["pid", "ppid", "name", "username", "nice", "status", "cmdline", "uids"]):
            pid = p.info["pid"]
            vivos.add(pid)
            obj = self.cache.get(pid)
            if obj is None or obj.create_time() != _criado(p):
                self.cache[pid] = obj = p
                try:
                    obj.cpu_percent(None)
                except (psutil.Error, OSError):
                    pass
                cpu = 0.0
            else:
                try:
                    cpu = obj.cpu_percent(None)
                except (psutil.Error, OSError):
                    cpu = 0.0
            try:
                mi = p.memory_info()
                mem = max(0, mi.rss - getattr(mi, "shared", 0))
            except (psutil.Error, OSError):
                mem = 0
            uids = p.info.get("uids")
            meu = bool(uids and uids.real == self.uid)
            if not todos and not meu:
                continue
            cmd = " ".join(p.info.get("cmdline") or [])
            saida.append({"pid": pid, "ppid": p.info.get("ppid") or 0, "nome": p.info.get("name") or "?",
                          "usuario": p.info.get("username") or "", "nice": p.info.get("nice") or 0,
                          "estado": p.info.get("status") or "", "cmd": cmd, "cpu": cpu / max(1, os.cpu_count() or 1),
                          "mem": mem, "meu": meu})
        for pid in list(self.cache):
            if pid not in vivos:
                del self.cache[pid]
        return saida


def _criado(p):
    try:
        return p.create_time()
    except Exception:
        return 0


ESTADOS = {"running": "rodando", "sleeping": "dormindo", "disk-sleep": "esperando disco", "stopped": "parado",
           "tracing-stop": "parado (depuração)", "zombie": "zumbi", "dead": "morto", "idle": "ocioso",
           "parked": "estacionado", "waking": "acordando"}


def taxa(b):
    """Bytes/s legível."""
    return tamanho(b) + "/s"


def tamanho(b):
    if b is None:
        return "—"
    b = float(b)
    for un in ("B", "KB", "MB", "GB", "TB"):
        if abs(b) < 1024 or un == "TB":
            if un in ("B", "KB"):
                return f"{b:.0f} {un}"
            return f"{b:.1f} {un}".replace(".", ",")
        b /= 1024
    return f"{b:.1f} TB"
