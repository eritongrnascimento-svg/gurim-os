"""Informações do sistema: leitura do computador, sem senha e sem mudar nada (sem GTK).

Cada seção devolve [(título, [(nome, valor)])]. O que a máquina não informa fica de fora, sem "Desconhecido"
espalhado. Números de série, endereços de rede e nome do usuário aparecem com PRIVADO e não vão no relatório.
"""
import glob
import json
import os
import platform
import re
import subprocess
import time


class Privado(str):
    """Valor que aparece na tela, mas não sai no relatório nem no Copiar."""


def comando(*args, espera=6):
    try:
        return subprocess.run(args, capture_output=True, text=True, errors="replace", timeout=espera,
                              stdin=subprocess.DEVNULL, env={**os.environ, "LC_ALL": "C.UTF-8"}).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def ler(caminho):
    try:
        with open(caminho, encoding="utf-8", errors="replace") as f:
            return f.read().strip()
    except OSError:
        return ""


def numero(caminho):
    try:
        return int(ler(caminho))
    except ValueError:
        return None


def tamanho(b, decimal=False):
    """decimal: como o fabricante do disco conta (GB); senão GiB, como a memória."""
    base, nomes = (1000, ["B", "kB", "MB", "GB", "TB"]) if decimal else (1024, ["B", "KiB", "MiB", "GiB", "TiB"])
    v = float(b)
    for n in nomes:
        if v < base or n == nomes[-1]:
            return (f"{v:.0f}" if v >= 100 or n == nomes[0] else f"{v:.1f}").replace(".", ",") + " " + n
        v /= base


def duracao(s):
    m = int(s) // 60
    d, h, m = m // 1440, m // 60 % 24, m % 60
    return " ".join(x for x in (f"{d} d" if d else "", f"{h} h" if h else "", f"{m} min") if x)


def limpar(itens):
    return [(k, v if isinstance(v, Privado) else str(v)) for k, v in itens if v not in (None, "", [])]


def blocos(*pares):
    return [(t, limpar(i)) for t, i in pares if limpar(i)]


def os_release():
    d = {}
    for ln in (ler("/etc/os-release") or ler("/usr/lib/os-release")).splitlines():
        if "=" in ln:
            k, v = ln.split("=", 1)
            d[k] = v.strip('"')
    return d


# ------------------------------------------------------------------ sistema
def _dmi(n):
    v = ler("/sys/class/dmi/id/" + n)
    ruins = ("to be filled", "default string", "system manufacturer", "system product", "system version", "o.e.m", "none",
             "not applicable", "not specified", "unknown")
    return "" if any(x in v.lower() for x in ruins) else v


def secure_boot():
    if not os.path.isdir("/sys/firmware/efi"):
        return None
    for f in glob.glob("/sys/firmware/efi/efivars/SecureBoot-*"):
        try:
            with open(f, "rb") as a:
                return a.read()[-1:] == b"\1"
        except OSError:
            pass
    return None


def desktop():
    v = comando("plasmashell", "--version").replace("plasmashell", "").strip()
    return ("KDE Plasma " + v).strip() if v else os.environ.get("XDG_CURRENT_DESKTOP", "")


def _base(o):
    c = o.get("UBUNTU_CODENAME", "")
    m = re.search(rf"^[^,]*,[^,]*,{re.escape(c)},", ler("/usr/share/distro-info/ubuntu.csv"), re.M) if c else None
    return f"Ubuntu {m[0].split(',')[0]} ({c.capitalize()})" if m else f"Ubuntu {c.capitalize()}" if c else ""


def sistema():
    o = os_release()
    efi = os.path.isdir("/sys/firmware/efi")
    sb = secure_boot()
    raiz = comando("findmnt", "-no", "FSTYPE", "/")
    instalado = None
    try:
        instalado = time.strftime("%d/%m/%Y", time.localtime(os.stat("/etc/machine-id").st_mtime))
    except OSError:
        pass
    up = ler("/proc/uptime").split()
    qt = re.search(r"Qt:? ?(?:version )?([\d.]+)", comando("kf6-config", "--version"))
    pacotes = sum(1 for _ in glob.iglob("/var/lib/dpkg/info/*.list"))
    flat = comando("flatpak", "list", "--app", "--columns=application")
    temp = re.search(r"= ([\d.]+(?:min |s ?|ms)?[\d.]*s?)", comando("systemd-analyze", "time").replace("\n", " "))
    return blocos(
        ("Gurim OS", [("Versão", f"{o.get('NAME', 'Gurim OS')} {o.get('VERSION', '')}".strip()),
                      ("Base", _base(o)),
                      ("Kernel", platform.release()), ("Arquitetura", platform.machine()),
                      ("Configurado em", instalado), ("Ligado há", duracao(float(up[0])) if up else ""),
                      ("Tempo para iniciar", re.sub(r"\.\d+s", " s", temp[1]).strip() if temp else "")]),
        ("Área de trabalho", [("Ambiente", desktop()), ("Qt", qt[1] if qt else ""),
                              ("Sessão", {"wayland": "Wayland", "x11": "X11"}.get(os.environ.get("XDG_SESSION_TYPE", ""), "")),
                              ("Idioma", os.environ.get("LANG", "").split(".")[0])]),
        ("Programas", [("Pacotes do sistema", pacotes or ""), ("Apps Flatpak", len(flat.splitlines()) if flat else "")]),
        ("Computador", [("Fabricante", _dmi("sys_vendor")), ("Modelo", _dmi("product_name")),
                        ("Nome na rede", Privado(platform.node())),
                        ("Placa-mãe", f"{_dmi('board_vendor')} {_dmi('board_name')}".strip()),
                        ("BIOS", " · ".join(x for x in (_dmi("bios_vendor"), _dmi("bios_version"), _dmi("bios_date")) if x)),
                        ("Modo de inicialização", "UEFI" if efi else "BIOS (legado)"),
                        ("Secure Boot", "" if sb is None else "Ligado" if sb else "Desligado"),
                        ("Disco do sistema", {"btrfs": "Btrfs (com snapshots)", "ext4": "EXT4"}.get(raiz, raiz))]))


# ------------------------------------------------------------------ processador e memória
def _temperatura(*nomes):
    for h in sorted(glob.glob("/sys/class/hwmon/hwmon*")):
        if ler(h + "/name") in nomes:
            v = numero(h + "/temp1_input")
            if v:
                return f"{v / 1000:.0f} °C"
    return ""


def cpu_nome():
    m = re.search(r"^model name\s*: (.+)$", ler("/proc/cpuinfo"), re.M)
    return re.sub(r"\s+", " ", re.sub(r"\((R|TM)\)|CPU ", "", m[1])).strip() if m else platform.processor()


def cpu_nucleos():
    pares = set()
    for c in glob.glob("/sys/devices/system/cpu/cpu[0-9]*/topology"):
        pares.add((ler(c + "/physical_package_id"), ler(c + "/core_id")))
    return len(pares) or os.cpu_count()


def processador():
    b = "/sys/devices/system/cpu/cpu0/cpufreq/"
    freq = [n for n in (numero(f) for f in glob.glob("/sys/devices/system/cpu/cpu[0-9]*/cpufreq/scaling_cur_freq")) if n]
    minimo, maximo = numero(b + "cpuinfo_min_freq"), numero(b + "cpuinfo_max_freq")
    marcas = set((re.search(r"^flags\s*: (.+)$", ler("/proc/cpuinfo"), re.M) or [0, ""])[1].split())
    cache = {}
    for c in glob.glob("/sys/devices/system/cpu/cpu[0-9]*/cache/index*"):
        nivel, tipo, mapa = ler(c + "/level"), ler(c + "/type"), ler(c + "/shared_cpu_list")
        t = re.fullmatch(r"(\d+)K", ler(c + "/size"))
        if t:
            cache.setdefault("L" + nivel, {})[(tipo, mapa)] = int(t[1]) * 1024
    usos = [n for f, n in (("avx512f", "AVX-512"), ("avx2", "AVX2"), ("aes", "AES"), ("sha_ni", "SHA")) if f in marcas]
    falhas = {os.path.basename(f): ler(f) for f in glob.glob("/sys/devices/system/cpu/vulnerabilities/*")}
    abertas = sorted(n for n, v in falhas.items() if v.startswith("Vulnerable"))
    carga = ler("/proc/loadavg").split()[:3]
    return blocos(
        ("Processador", [("Modelo", cpu_nome()), ("Núcleos", f"{cpu_nucleos()} núcleos, {os.cpu_count()} threads"),
                         ("Frequência agora", f"{sum(freq) / len(freq) / 1e6:.2f} GHz".replace(".", ",") if freq else ""),
                         ("Faixa", f"{minimo / 1e6:.1f} a {maximo / 1e6:.1f} GHz".replace(".", ",") if minimo and maximo else ""),
                         ("Cache", " · ".join(f"{n} {tamanho(sum(v.values()))}" for n, v in sorted(cache.items()))),
                         ("Temperatura", _temperatura("coretemp", "k10temp", "zenpower", "cpu_thermal")),
                         ("Carga (1, 5 e 15 min)", "  ".join(carga).replace(".", ","))]),
        ("Recursos", [("Instruções", ", ".join(usos)),
                      ("Virtualização", "VT-x" if "vmx" in marcas else "AMD-V" if "svm" in marcas else "Não disponível ou desligada na BIOS"),
                      ("Falhas conhecidas", ("Protegido" if not abertas else "Sem proteção para " + ", ".join(abertas)) if falhas else "")]))


def memoria_total():
    m = re.search(r"MemTotal:\s+(\d+)", ler("/proc/meminfo"))
    return int(m[1]) * 1024 if m else 0


def memoria():
    m = {k: int(v) * 1024 for k, v in re.findall(r"^(\w+):\s+(\d+) kB", ler("/proc/meminfo"), re.M)}
    if not m:
        return []
    total, livre = m["MemTotal"], m.get("MemAvailable", m.get("MemFree", 0))
    zram = []
    for z in glob.glob("/sys/block/zram*"):
        st = ler(z + "/mm_stat").split()
        if len(st) >= 3 and int(st[0]):
            zram.append(f"{tamanho(int(st[0]))} guardados em {tamanho(int(st[2]))}")
    trocas = []
    for ln in ler("/proc/swaps").splitlines()[1:]:
        c = ln.split()
        trocas.append(f"{c[0]} ({tamanho(int(c[2]) * 1024)})")
    return blocos(
        ("Memória RAM", [("Total", tamanho(total)), ("Em uso", f"{tamanho(total - livre)} ({(total - livre) * 100 // total}%)"),
                         ("Disponível", tamanho(livre)), ("Cache de arquivos", tamanho(m.get("Cached", 0) + m.get("Buffers", 0)))]),
        ("Memória de troca", [("Total", tamanho(m["SwapTotal"]) if m.get("SwapTotal") else "Sem memória de troca"),
                              ("Em uso", tamanho(m["SwapTotal"] - m["SwapFree"]) if m.get("SwapTotal") else ""),
                              ("Onde", "\n".join(trocas)), ("Comprimida na RAM", "\n".join(zram))]))


# ------------------------------------------------------------------ vídeo
def _nome_pci(t):
    m = re.findall(r"\[([^\]]+)\]", re.sub(r"\[[0-9a-f]{4}(:[0-9a-f]{4})?\]|\(rev \w+\)", "", t))
    marca = next((n for k, n in (("nvidia", "NVIDIA"), ("amd", "AMD"), ("ati ", "AMD"), ("intel", "Intel")) if k in t.lower()), "")
    if m and marca != "AMD":
        return f"{marca} {m[-1]}".strip()
    if m:
        return f"{marca} {m[-1]}".replace("AMD AMD/ATI", "AMD")
    return re.sub(r"\s*\(rev \w+\)", "", t).replace("Corporation ", "").strip()


def placas_de_video():
    r, atual = [], None
    for ln in comando("lspci", "-k").splitlines():
        if re.search(r"VGA compatible controller|3D controller|Display controller", ln):
            atual = {"pci": ln.split()[0], "nome": _nome_pci(ln.split(": ", 1)[-1]), "driver": ""}
            r.append(atual)
        elif atual and "Kernel driver in use:" in ln:
            atual["driver"] = ln.split(":", 1)[1].strip()
        elif ln and not ln[0].isspace():
            atual = None
    return r


def telas():
    try:
        r = []
        for s in json.loads(comando("kscreen-doctor", "-j")).get("outputs", []):
            if not s.get("connected") or not s.get("enabled"):
                continue
            modo = next((m for m in s.get("modes", []) if m.get("id") == s.get("currentModeId")), None)
            if modo:
                r.append((s.get("name", "Tela"), f"{modo['size']['width']} × {modo['size']['height']} a {modo['refreshRate']:.0f} Hz"
                          + (f", escala de {s.get('scale', 1) * 100:.0f}%" if s.get("scale", 1) != 1 else "")))
        return r
    except (ValueError, KeyError, TypeError, AttributeError):
        return []


def video():
    r = []
    nv = [x.split(", ") for x in comando("nvidia-smi", "--query-gpu=pci.bus_id,name,driver_version,memory.total,memory.used,temperature.gpu",
                                         "--format=csv,noheader,nounits").splitlines()] if os.path.exists("/proc/driver/nvidia/version") else []
    for i, p in enumerate(placas_de_video()):
        itens = [("Modelo", p["nome"]), ("Driver", p["driver"] or "Nenhum driver em uso")]
        n = next((x for x in nv if len(x) == 6 and x[0].lower().endswith(p["pci"].lower())), None)
        if n:
            itens = [("Modelo", n[1]), ("Driver", "NVIDIA " + n[2])]
            if n[3].isdigit() and n[4].isdigit():
                itens.append(("Memória de vídeo", f"{tamanho(int(n[3]) << 20)}, {tamanho(int(n[4]) << 20)} em uso"))
            itens.append(("Temperatura", f"{float(n[5]):.0f} °C" if re.fullmatch(r"\d+(\.\d+)?", n[5]) else ""))
        else:
            for c in glob.glob("/sys/class/drm/card[0-9]"):
                if os.path.realpath(c + "/device").endswith(p["pci"]):
                    v = numero(c + "/device/mem_info_vram_total")
                    itens.append(("Memória de vídeo", tamanho(v) if v else ""))
                    itens.append(("Temperatura", _temperatura("amdgpu") if p["driver"] == "amdgpu" else ""))
        r.append(("Placa de vídeo" + (f" {i + 1}" if i else ""), itens))
    gl = comando("glxinfo", "-B")
    vk = comando("vulkaninfo", "--summary")

    def acha(t, exp):
        m = re.search(exp, t, re.M)
        return m[1].strip() if m else ""
    r.append(("Programas gráficos", [("OpenGL", acha(gl, r"^OpenGL core profile version string: ([\d.]+)")),
                                     ("OpenGL usa", acha(gl, r"^OpenGL renderer string: (.+)")),
                                     ("Vulkan", acha(vk, r"apiVersion\s+= (?:\d+ \()?([\d.]+)")),
                                     ("Vulkan usa", acha(vk, r"deviceName\s+= (.+)"))]))
    r.append(("Telas", telas()))
    return blocos(*r)


# ------------------------------------------------------------------ discos
def discos():
    try:
        d = json.loads(comando("lsblk", "-Jbo", "NAME,TYPE,SIZE,MODEL,ROTA,TRAN,FSTYPE,MOUNTPOINTS,FSAVAIL,FSSIZE,LABEL,RM"))["blockdevices"]
    except (ValueError, KeyError, TypeError):
        return []
    r = []
    for x in d:
        if x["type"] != "disk" or not x["size"] or x["name"].startswith("zram"):
            continue
        tipo = "NVMe" if x["tran"] == "nvme" else "USB" if x["tran"] == "usb" else "HD" if x["rota"] else "SSD"
        itens = [("Aparelho", f"/dev/{x['name']} · {tipo}"), ("Tamanho", tamanho(x["size"], True))]
        fila = list(x.get("children") or [])
        while fila:
            p = fila.pop(0)
            fila = list(p.get("children") or []) + fila
            onde = [m for m in p.get("mountpoints") or [] if m]
            txt = [tamanho(p["size"], True), {"vfat": "FAT32", "ext4": "EXT4", "btrfs": "Btrfs", "ntfs": "NTFS", "exfat": "exFAT",
                                              "xfs": "XFS", "swap": "troca"}.get(p.get("fstype"), p.get("fstype") or "sem formato")]
            if p.get("fsavail") is not None:
                txt.append(tamanho(p["fsavail"], True) + " livres")
            if onde:
                txt.append("em " + ", ".join("sistema (/)" if m == "/" else "troca" if m == "[SWAP]" else m for m in sorted(onde, key=len)[:3]))
            itens.append((p.get("label") or p["name"], " · ".join(txt)))
        r.append((x.get("model") or ("Pendrive ou cartão" if x["rm"] else "Disco"), itens))
    return blocos(*r)


def disco_do_sistema():
    st = os.statvfs("/")
    return f"{tamanho(st.f_bavail * st.f_frsize, True)} livres de {tamanho(st.f_blocks * st.f_frsize, True)}"


# ------------------------------------------------------------------ rede, som, aparelhos e energia
def rede():
    try:
        enderecos = {x["ifname"]: [e["local"] for e in x.get("addr_info", []) if e.get("scope") == "global"]
                     for x in json.loads(comando("ip", "-j", "addr"))}
    except (ValueError, KeyError):
        enderecos = {}
    r = []
    for i in sorted(glob.glob("/sys/class/net/*")):
        n = os.path.basename(i)
        if not os.path.exists(i + "/device"):        # pontes, VPN e a volta local ficam de fora
            continue
        sem_fio = os.path.isdir(i + "/wireless")
        ligada = ler(i + "/operstate") == "up"
        vel = numero(i + "/speed") if ligada and not sem_fio else None
        drv = os.path.basename(os.path.realpath(i + "/device/driver"))
        pci = os.path.basename(os.path.realpath(i + "/device"))
        modelo = comando("lspci", "-s", pci).split(": ", 1)[-1] if re.fullmatch(r"[0-9a-f:.]+", pci) else ""
        r.append((("Wi-Fi" if sem_fio else "Rede a cabo") + f" ({n})",
                  [("Aparelho", re.sub(r"\s*\(rev \w+\)", "", modelo)), ("Driver", drv if drv != "driver" else ""),
                   ("Situação", "Conectada" if ligada else "Desconectada"),
                   ("Velocidade", (f"{vel / 1000:g} Gb/s" if vel >= 1000 else f"{vel} Mb/s").replace(".", ",") if vel and vel > 0 else ""),
                   ("Endereço IP", Privado("\n".join(enderecos.get(n, [])))), ("Endereço MAC", Privado(ler(i + "/address")))]))
    bt = [os.path.basename(x) for x in glob.glob("/sys/class/bluetooth/hci*") if ":" not in x]
    r.append(("Bluetooth", [("Adaptador", ", ".join(bt) or "Nenhum encontrado")]))
    return blocos(*r)


def som():
    def lista(tipo):
        # texto, não JSON: no JSON o pactl troca por "(null)" todo nome com acento
        r = []
        for b in re.split(r"\n(?=\S)", comando("pactl", "list", tipo)):
            d = dict(re.findall(r'^\s+(node\.name|device\.class|device\.description|node\.description|node\.nick) = "(.*)"$', b, re.M))
            nome = d.get("node.description") or d.get("device.description") or d.get("node.nick") or d.get("node.name")
            if nome and d.get("device.class") != "monitor":
                r.append(nome)
        return r
    info = comando("pactl", "info")
    servidor = re.search(r"^Server Name: (.+)$", info, re.M)
    placas = re.findall(r"^\s*\d+ \[.*?\]: (.+)$", ler("/proc/asound/cards"), re.M)
    return blocos(("Som", [("Servidor", servidor[1] if servidor else ""), ("Placas", "\n".join(placas))]),
                  ("Saídas", [(str(i), n) for i, n in enumerate(lista("sinks"), 1)]),
                  ("Entradas", [(str(i), n) for i, n in enumerate(lista("sources"), 1)]))


def aparelhos():
    usb = []
    for ln in comando("lsusb").splitlines():
        m = re.match(r"Bus (\d+) Device (\d+): ID ([0-9a-f:]+) ?(.*)", ln)
        if m and "root hub" not in m[4]:
            usb.append((f"USB {int(m[1])}.{int(m[2])}", m[4] or m[3]))
    pci = []
    for ln in comando("lspci").splitlines():
        m = re.match(r"(\S+) ([^:]+): (.+)", ln)
        if m and not re.search(r"bridge|signal processing|serial bus|communication controller|memory controller|smbus", m[2], re.I):
            pci.append((_CLASSES.get(m[2], m[2]), re.sub(r"\s*\(rev \w+\)", "", m[3])))
    return blocos(("USB", usb), ("Placas e controladores", pci))


_CLASSES = {"VGA compatible controller": "Vídeo", "3D controller": "Vídeo", "Display controller": "Vídeo", "Audio device": "Som",
            "Ethernet controller": "Rede a cabo", "Network controller": "Rede sem fio", "SATA controller": "Discos SATA",
            "Non-Volatile memory controller": "Disco NVMe", "USB controller": "USB", "USB Type-C UCSI controller": "USB-C",
            "System peripheral": "Sistema", "RAM memory": "Memória", "Multimedia audio controller": "Som", "IDE interface": "Discos",
            "RAID bus controller": "Discos (RAID)", "Encryption controller": "Criptografia", "Multimedia controller": "Multimídia"}


def energia():
    r = []
    for b in sorted(glob.glob("/sys/class/power_supply/*")):
        if ler(b + "/type") != "Battery" or ler(b + "/scope") == "Device":
            continue
        cheia = numero(b + "/energy_full") or numero(b + "/charge_full")
        nova = numero(b + "/energy_full_design") or numero(b + "/charge_full_design")
        r.append(("Bateria", [("Carga", f"{numero(b + '/capacity')}%" if numero(b + "/capacity") is not None else ""),
                              ("Situação", {"Charging": "Carregando", "Discharging": "Em uso", "Full": "Cheia",
                                            "Not charging": "Na tomada, sem carregar"}.get(ler(b + "/status"), "")),
                              ("Saúde", f"{min(100, cheia * 100 // nova)}% da capacidade de fábrica" if cheia and nova else ""),
                              ("Ciclos", numero(b + "/cycle_count") or ""),
                              ("Modelo", f"{ler(b + '/manufacturer')} {ler(b + '/model_name')}".strip())]))
    perfil = comando("powerprofilesctl", "get")
    r.append(("Energia", [("Perfil", {"performance": "Desempenho", "balanced": "Equilibrado", "power-saver": "Economia"}.get(perfil, perfil)),
                          ("Suspensão", {"deep": "Profunda (S3)", "s2idle": "Leve (s2idle)"}.get(
                              (re.search(r"\[(\w+)\]", ler("/sys/power/mem_sleep")) or [0, ""])[1], ""))]))
    sensores = []
    for h in sorted(glob.glob("/sys/class/hwmon/hwmon*")):
        nome = {"coretemp": "Processador", "k10temp": "Processador", "nvme": "Disco NVMe", "amdgpu": "Placa de vídeo",
                "drivetemp": "Disco", "iwlwifi_1": "Wi-Fi", "acpitz": "Placa-mãe"}.get(ler(h + "/name"), ler(h + "/name"))
        for f in sorted(glob.glob(h + "/temp*_input"))[:1] + sorted(glob.glob(h + "/fan*_input")):
            v = numero(f)
            if v:
                sensores.append((nome if "temp" in f else "Ventoinha", f"{v / 1000:.0f} °C" if "temp" in f else f"{v} rpm"))
    r.append(("Sensores", sensores))
    return blocos(*r)


def resumo():
    o = os_release()
    r = [("Sistema", f"{o.get('NAME', 'Gurim OS')} {o.get('VERSION', '')}".strip()), ("Kernel", platform.release()),
         ("Ambiente", " · ".join(x for x in (desktop(), {"wayland": "Wayland", "x11": "X11"}.get(os.environ.get("XDG_SESSION_TYPE", ""), "")) if x)),
         ("Computador", f"{_dmi('sys_vendor')} {_dmi('product_name')}".strip() or f"{_dmi('board_vendor')} {_dmi('board_name')}".strip()),
         ("Processador", f"{cpu_nome()} ({cpu_nucleos()} núcleos, {os.cpu_count()} threads)"), ("Memória", tamanho(memoria_total()))]
    nv = re.search(r"Kernel Module(?: for x86_64)?\s+([\d.]+)", ler("/proc/driver/nvidia/version"))
    for i, p in enumerate(placas_de_video()):
        r.append(("Placa de vídeo" + (f" {i + 1}" if i else ""), p["nome"] + "\nDriver: " + (
            f"NVIDIA {nv[1]}" if p["driver"] == "nvidia" and nv else p["driver"] or "nenhum em uso")))
    r.append(("Disco do sistema", disco_do_sistema()))
    return limpar(r)


SECOES = [("sistema", "Sistema", sistema), ("processador", "Processador", processador), ("memoria", "Memória", memoria),
          ("video", "Vídeo e telas", video), ("discos", "Discos", discos), ("rede", "Rede", rede), ("som", "Som", som),
          ("aparelhos", "Aparelhos", aparelhos), ("energia", "Energia e sensores", energia)]


def relatorio():
    """Texto para pedir ajuda: sem nome do computador, endereços de rede nem pontos de montagem do usuário."""
    linhas = ["Informações do sistema · Gurim OS", time.strftime("%d/%m/%Y %H:%M"), ""]
    for _c, nome, f in SECOES:
        linhas += [nome.upper(), "=" * len(nome)]
        for titulo, itens in f():
            itens = [(k, v) for k, v in itens if not isinstance(v, Privado)]
            if itens:
                linhas += [titulo] + [f"  {k}: " + str(v).replace("\n", "; ") for k, v in itens] + [""]
    texto = "\n".join(linhas)
    casa = os.path.expanduser("~")
    texto = texto.replace(casa, "~")
    usuario = os.path.basename(casa)
    return re.sub(r"(/(?:run/)?(?:media|home)/)" + re.escape(usuario) + r"\b", r"\1usuário", texto) if usuario else texto
