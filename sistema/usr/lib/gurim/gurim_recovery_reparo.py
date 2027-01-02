"""Gurim Recovery — diagnóstico e consertos do boot (modo recuperação, como root).

O diagnóstico compara o disco de agora com o manifesto guardado na partição de recuperação e devolve uma
lista de problemas, cada um com o conserto que resolve. O registro de tudo o que é feito vai para a tela e
para /run/gurim-recovery/registro.txt (a partição de recuperação nunca é gravada no modo recuperação).

Consertos:
  recriar_raiz      a entrada da partição do sistema sumiu da tabela, mas os arquivos continuam no disco (a
                    assinatura do sistema de arquivos confere com o espelho): recria a entrada no mesmo lugar,
                    com o mesmo PARTUUID, SEM formatar; depois os outros consertos refazem EFI, GRUB e /boot
  recriar_esp       a partição EFI sumiu: cria de novo no mesmo lugar (mesmo PARTUUID, mesmo UUID do FAT,
                    assim o fstab e as entradas da placa continuam valendo) e devolve os arquivos da cópia
  restaurar_esp     a partição EFI existe mas faltam carregadores ou estão danificados: devolve da cópia,
                    conferindo o SHA-256; o que estava lá e era diferente fica como .gurim-anterior
  entradas_uefi     registra de novo "Gurim OS" e "Gurim Recovery" na placa-mãe (sem tirar as outras)
  fstab_esp         o fstab aponta para uma partição EFI que não existe mais: troca pelo UUID da atual
  kernel            falta kernel/initrd em /boot: devolve, nesta ordem, da cópia na partição de recuperação, do
                    servidor OTA do Gurim (quando configurado) ou do repositório oficial (precisa de internet)
  reinstalar_kernel o mesmo, à força (kernel ou initrd corrompidos): reinstala pelo repositório e gera o initrd
  grub              reinstala o GRUB pelo sistema instalado (chroot: grub-install + update-grub)
"""
import os
import re
import select
import shutil
import signal
import subprocess
import tempfile
import time

import gurim_recovery_boot as B
import gurim_recovery_disco as D
import gurim_recovery_fat as F

REGISTRO = "/run/gurim-recovery/registro.txt"
CARREGADORES = ("EFI/ubuntu/shimx64.efi", "EFI/ubuntu/grubx64.efi")


class ErroReparo(Exception):
    pass


class Medidor:
    """progresso(feito, total) → barra, quanto falta e velocidade média dos últimos segundos."""

    def __init__(self, saida):
        self.saida, self.pontos = saida, []

    def __call__(self, feito, total):
        if not isinstance(self.saida, Relato):
            return
        agora = time.monotonic()
        self.pontos = [p for p in self.pontos if agora - p[0] < 15] + [(agora, feito)]
        t0, f0 = self.pontos[0]
        txt = f"{feito / 1e9:.1f} de {total / 1e9:.1f} GB".replace(".", ",")
        vel = (feito - f0) / (agora - t0) if agora - t0 > 1 else 0
        if vel > 0:
            falta = (total - feito) / vel
            txt += f" · {vel / 1e6:.1f} MB/s · ".replace(".", ",") + (
                f"falta {falta / 60:.0f} min" if falta >= 90 else "falta cerca de 1 min" if falta > 30 else "quase lá")
        self.saida.parte(feito / total if total else 0, txt)


class Relato:
    """O que a tela mostra de um trabalho. Chamar o objeto grava uma linha nos detalhes técnicos; etapa() troca a
    frase principal (com "etapa i de n"); parte() move a barra (0 a 1; None = sem medida, só mostra que está vivo)."""

    def __init__(self, log=None, etapa=None, parte=None):
        self._log, self._etapa, self._parte = log, etapa, parte
        self.i, self.n = 0, 0

    def __call__(self, texto):
        if self._log:
            self._log(texto)

    def etapa(self, texto, i=None, n=None):
        self.i, self.n = i or self.i, n or self.n
        if self._etapa:
            self._etapa(texto, self.i, self.n)

    def parte(self, fracao, texto=""):
        if self._parte:
            self._parte(fracao, texto)


def etapa(saida, texto, i=None, n=None):
    registrar("— " + texto, saida)
    if isinstance(saida, Relato):
        saida.etapa(texto, i, n)
        saida.parte(None)


def registrar(texto, saida=None):
    linha = time.strftime("%H:%M:%S ") + texto
    try:
        os.makedirs(os.path.dirname(REGISTRO), exist_ok=True)
        with open(REGISTRO, "a", encoding="utf-8") as f:
            f.write(linha + "\n")
    except OSError:
        pass
    if saida:
        saida(texto)


def encerrar_grupo(pid):
    """Encerra um comando e tudo o que ele abriu (cada comando roda no grupo dele)."""
    for sinal, espera in ((signal.SIGTERM, 3), (signal.SIGKILL, 1)):
        try:
            os.killpg(pid, signal.SIGCONT)
            os.killpg(pid, sinal)
        except (ProcessLookupError, PermissionError):
            return
        time.sleep(espera)


def linhas_de(args, timeout=900, entrada=None, parar=None, env=None):
    """Roda args e devolve as linhas conforme saem; no fim, o código (StopIteration.value).

    Sessão própria e sem teclado: ligado ao terminal do ambiente, o apt era pausado pelo Linux ao mexer nele
    (SIGTTOU) e nunca terminava. Um programa que o comando deixe aberto com a saída na mão também não segura a
    tela: depois que o comando acaba, só se espera o que já estava escrito."""
    proc = subprocess.Popen(args, stdin=subprocess.PIPE if entrada is not None else subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True,
                            env={**os.environ, "LC_ALL": "C", "MTOOLS_SKIP_CHECK": "1", **(env or {})})
    if entrada is not None:
        proc.stdin.write(entrada.encode())
        proc.stdin.close()
    fd, resto, limite, acabou = proc.stdout.fileno(), b"", time.monotonic() + timeout, None
    try:
        while True:
            pronto = select.select([fd], [], [], 0.3)[0]
            if pronto:
                dados = os.read(fd, 65536)
                if not dados:
                    break
                *inteiras, resto = re.split(rb"[\r\n]+", resto + dados)
                for ln in inteiras:
                    if ln.strip():
                        yield ln.decode(errors="replace").rstrip()
            elif acabou and time.monotonic() - acabou > 1:
                break
            if acabou is None and proc.poll() is not None:
                acabou = time.monotonic()
            if parar is not None and parar.is_set():
                encerrar_grupo(proc.pid)
                raise Parado("Parado a pedido.")
            if time.monotonic() > limite:
                encerrar_grupo(proc.pid)
                raise ErroReparo(f"{os.path.basename(args[0])} passou de {timeout // 60} minutos sem terminar.")
        if resto.strip():
            yield resto.decode(errors="replace").rstrip()
        return proc.wait(timeout=30)
    finally:
        proc.stdout.close()
        if proc.poll() is None:
            encerrar_grupo(proc.pid)
            proc.wait()


class Parado(ErroReparo):
    """A pessoa mandou parar."""


def rodar(args, saida=None, timeout=900, entrada=None):
    registrar("$ " + " ".join(args), saida)
    linhas = []
    fluxo = linhas_de(args, timeout, entrada)
    while True:
        try:
            ln = next(fluxo)
        except StopIteration as fim:
            codigo = fim.value
            break
        m = re.match(r"(dl|pm)status:[^:]*:([0-9.]+):(.*)", ln)     # andamento do apt (APT::Status-Fd)
        if m:
            if isinstance(saida, Relato):
                saida.parte(float(m.group(2)) / 100, "baixando" if m.group(1) == "dl" else "instalando")
            continue
        linhas.append(ln)
        registrar(ln, saida)
    if codigo:
        nome = args[2] if args[0] == "chroot" and len(args) > 2 else args[0]
        raise ErroReparo(f"{nome} falhou ({codigo}): " + " ".join(linhas)[-300:])
    return "\n".join(linhas)


# ------------------------------------------------------------------ diagnóstico
# conserto: (o que a tela diz enquanto faz, o que diz depois de feito)
FRASES = {
    "recriar_raiz": ("Devolvendo a partição do sistema", "Partição do sistema de volta no lugar"),
    "recriar_esp": ("Refazendo a partição EFI", "Partição EFI refeita"),
    "esp_nova": ("Criando a partição EFI", "Partição EFI criada"),
    "reformatar_esp": ("Refazendo a partição EFI", "Partição EFI refeita"),
    "restaurar_esp": ("Devolvendo os arquivos de boot", "Arquivos de boot devolvidos"),
    "esp_da_copia": ("Devolvendo os arquivos de boot", "Arquivos de boot devolvidos"),
    "tipo_esp": ("Marcando a partição EFI", "Partição EFI marcada do jeito certo"),
    "fstab_esp": ("Ligando o sistema à partição EFI", "Sistema ligado à partição EFI certa"),
    "kernel": ("Devolvendo o kernel", "Kernel e arquivo de inicialização devolvidos"),
    "reinstalar_kernel": ("Reinstalando o kernel", "Kernel reinstalado"),
    "grub": ("Reinstalando o GRUB", "GRUB e menu de inicialização refeitos"),
    "entradas_uefi": ("Registrando o Gurim OS na placa-mãe", "Gurim OS registrado na placa-mãe"),
}


def problema(pid, titulo, texto, conserto, grave=True, **extra):
    return {"id": pid, "titulo": titulo, "texto": texto, "conserto": conserto, "grave": grave, **extra}


def achar_por(discos, chave, valor):
    if not valor:
        return None, None
    for d in discos:
        for p in d["particoes"]:
            if (p.get(chave) or "").lower() == valor.lower():
                return d, p
    return None, None


def volume_de(p):
    return F.Volume(p["path"])


def _uuid_bytes(b):
    h = b.hex()
    return f"{h[:8]}-{h[8:12]}-{h[12:16]}-{h[16:20]}-{h[20:32]}"


def ler_assinatura(disco_path, start_setor):
    """(fstype, uuid) do sistema de arquivos que está no disco a partir do setor dado, lendo direto o
    superbloco (funciona mesmo sem a partição existir na tabela). None se não reconhecer ou não der para ler."""
    try:
        with open(disco_path, "rb") as f:
            base = int(start_setor) * D.SETOR
            f.seek(base + 0x10000)                 # btrfs: superbloco em 64 KiB
            sb = f.read(0x60)
            if sb[0x40:0x48] == b"_BHRfS_M":
                return "btrfs", _uuid_bytes(sb[0x20:0x30])
            f.seek(base + 1024)                    # ext2/3/4: superbloco em 1 KiB
            sb = f.read(0x80)
            if sb[0x38:0x3A] == b"\x53\xef":
                return "ext4", _uuid_bytes(sb[0x68:0x78])
            f.seek(base)                           # xfs: superbloco no começo
            sb = f.read(0x30)
            if sb[:4] == b"XFSB":
                return "xfs", _uuid_bytes(sb[0x20:0x30])
    except (OSError, ValueError, TypeError):
        pass
    return None


def lugar_livre(disco, ini, fim):
    """None se os setores ini..fim estão livres no disco; senão o caminho da partição que ocupa."""
    for p in disco.get("particoes") or []:
        a = p.get("start") or 0
        b = a + p["size"] // D.SETOR - 1
        if not (fim < a or ini > b):
            return p["path"]
    return None


def problema_sem_raiz(raiz_m, d_sis, ler_sig):
    titulo = "A partição do sistema sumiu"
    if not raiz_m.get("start") or not raiz_m.get("size"):
        return problema("sem_raiz", titulo, "A partição onde o Gurim OS está instalado não aparece, e a cópia é antiga "
                        "(não guardou a posição dela no disco). Confira se o disco está ligado.", None)
    if d_sis is None:
        return problema("sem_raiz", titulo, "O disco do Gurim OS não aparece. Confira se ele está ligado e se é o "
                        "mesmo disco de antes.", None)
    ini = int(raiz_m["start"])
    fim = ini + int(raiz_m["size"]) // D.SETOR - 1
    ocupado = lugar_livre(d_sis, ini, fim)
    if ocupado:
        return problema("sem_raiz", titulo, f"O lugar onde o sistema ficava agora é ocupado por {ocupado}. O Recovery "
                        "não mexe em outra partição.", None)
    sig = ler_sig(d_sis["path"], ini) if ler_sig else None
    if sig and (sig[1] or "").lower() == (raiz_m.get("uuid") or "").lower():
        return problema("sem_raiz", titulo,
                        "A partição do Gurim OS foi apagada da tabela, mas os arquivos continuam no disco. O Recovery "
                        "recria a partição no mesmo lugar (sem formatar, seus arquivos ficam), refaz a partição EFI, o "
                        "GRUB e os arquivos de boot pelo espelho e deixa o Gurim OS pronto para a próxima "
                        "inicialização.", "recriar_raiz", disco=d_sis)
    return problema("sem_raiz", titulo,
                    "A partição do Gurim OS foi apagada e o lugar dela foi formatado ou sobrescrito: os arquivos do "
                    "sistema não estão mais lá. Para voltar a iniciar é preciso reinstalar o sistema (pelo pendrive "
                    "ou, quando existir, pelo servidor do Gurim).", None)


def esp_no_lugar(manifesto, discos):
    """(disco, partição) EFI que está exatamente onde a da cópia estava, mesmo recriada por outro programa."""
    esp, disco_m = manifesto.get("esp") or {}, manifesto.get("disco") or {}
    for d in discos:
        if not esp.get("start") or d.get("ptuuid") != disco_m.get("ptuuid"):
            continue
        for p in d["particoes"]:
            if p.get("start") == esp["start"] and (p.get("parttype") or "").lower() == D.TIPO_ESP:
                return d, p
    return None, None


def diagnosticar(manifesto, discos, boot, ler_fstab=None, ler_boot_dir=None, ler_sig=ler_assinatura):
    """Lista de problemas (vazia = boot em ordem). ler_fstab()/ler_boot_dir(): funções que leem o sistema
    instalado (montado só leitura pelo chamador); None = não deu para montar."""
    if not manifesto or not (manifesto.get("raiz") or {}).get("uuid"):
        return [problema("sem_copia", "Não há Gurim OS neste computador",
                         "Não achei o sistema instalado nem a cópia do boot. "
                         + ("Volte ao Início e escolha Instalar." if pelo_pendrive() else
                            "Para instalar, use um pendrive do Gurim."), None)]
    sem_copia = bool(manifesto.get("sem_copia"))
    probs = []
    esp_m = manifesto.get("esp") or {}
    d_esp, p_esp = achar_por(discos, "partuuid", esp_m.get("partuuid"))
    if p_esp is None:
        d_esp, p_esp = achar_por(discos, "uuid", esp_m.get("serial") or esp_m.get("uuid"))
    if p_esp is None:
        d_esp, p_esp = esp_no_lugar(manifesto, discos)
    disco_m = manifesto.get("disco") or {}
    d_sis, _ = achar_por(discos, "ptuuid", disco_m.get("ptuuid"))
    if d_sis is None:
        d_sis = next((d for d in discos if d.get("path") == disco_m.get("path")), None)
    if p_esp is None and not esp_m and not D.eh_uefi():
        pass                                    # BIOS antigo: não existe partição EFI
    elif p_esp is None:
        probs.append(problema("sem_esp", "A partição EFI sumiu",
                              "A partição de boot (EFI) do Gurim OS não está mais no disco. Sem ela a placa-mãe "
                              "não acha o sistema.", "recriar_esp", disco=d_sis))
    else:
        try:
            presentes = {x.lower() for x in volume_de(p_esp).listar()}
            faltam = [c for c in CARREGADORES if c.lower() not in presentes]
        except F.ErroFat:
            faltam, presentes = list(CARREGADORES), set()
            probs.append(problema("esp_ilegivel", "A partição EFI está danificada",
                                  "Não dá para ler a partição EFI (formatação perdida).", "recriar_esp",
                                  disco=d_esp, particao=p_esp))
        if faltam and not any(p["id"] == "esp_ilegivel" for p in probs):
            probs.append(problema("esp_sem_arquivos", "Faltam arquivos de boot",
                                  "Faltam na partição EFI: " + ", ".join(faltam) + ".", "restaurar_esp",
                                  particao=p_esp))
        if (p_esp.get("parttype") or "").lower() != D.TIPO_ESP:
            probs.append(problema("esp_tipo", "Tipo da partição EFI trocado",
                                  "A partição EFI não está marcada como \"EFI System\"; a placa-mãe ignora.",
                                  "tipo_esp", disco=d_esp, particao=p_esp))
    # entradas da placa-mãe
    if boot is not None and D.eh_uefi() and (esp_m or p_esp):
        alvo = ((p_esp or {}).get("partuuid") or esp_m.get("partuuid") or "").lower()
        tem = any(e["partuuid"] == alvo and "ubuntu" in e["caminho"].lower() for e in boot["entradas"])
        if not tem:
            probs.append(problema("sem_entrada", "A placa-mãe esqueceu o Gurim OS",
                                  "Não há entrada de boot do Gurim OS na placa-mãe (UEFI).", "entradas_uefi",
                                  grave=False))
    # sistema instalado
    raiz_m = manifesto.get("raiz") or {}
    _d, p_raiz = achar_por(discos, "uuid", raiz_m.get("uuid"))
    if p_raiz is None:
        probs.append(problema_sem_raiz(raiz_m, d_sis, ler_sig))
    else:
        if ler_fstab:
            fstab = ler_fstab()
            if fstab is not None and esp_m:
                m = re.search(r"^UUID=(\S+)\s+/boot/efi\s", fstab, re.M)
                atual = (p_esp or {}).get("uuid") if p_esp else None
                if m and atual and m.group(1).upper() != atual.upper():
                    probs.append(problema("fstab_esp", "O sistema procura a partição EFI antiga",
                                          f"O fstab aponta para UUID={m.group(1)}, mas a partição EFI agora é "
                                          f"{atual}.", "fstab_esp", grave=False, uuid_novo=atual))
        if ler_boot_dir:
            nomes = ler_boot_dir()
            if nomes is not None:
                if not any(n.startswith("vmlinuz-") for n in nomes) or not any(n.startswith("initrd.img-") for n in nomes):
                    probs.append(problema("sem_kernel", "O kernel do sistema sumiu",
                                          "Não há kernel ou initrd em /boot do sistema instalado.", "kernel"))
                if "grub" not in nomes:
                    probs.append(problema("sem_grub", "A configuração do GRUB sumiu",
                                          "Falta o menu de inicialização (/boot/grub/grub.cfg) no sistema instalado.", "grub"))
    return probs


# ------------------------------------------------------------------ consertos
def plano_recriar_esp(manifesto, disco):
    """(argumentos do sgdisk, texto) para recriar a ESP exatamente onde estava. Recusa se o lugar estiver
    ocupado por outra partição."""
    esp = manifesto["esp"]
    ini, tam = int(esp["start"]), int(esp["size"]) // D.SETOR
    fim = ini + tam - 1
    for p in disco["particoes"]:
        a = p.get("start") or 0
        b = a + p["size"] // D.SETOR - 1
        if not (fim < a or ini > b):
            raise ErroReparo(f"O lugar da partição EFI antiga agora é ocupado por {p['path']}. "
                             "Libere o espaço ou escolha outro lugar.")
    n = int(esp.get("partn") or 1)
    if any(int(p.get("partn") or 0) == n for p in disco["particoes"]):
        n = next(i for i in range(1, 129) if all(int(p.get("partn") or 0) != i for p in disco["particoes"]))
    args = ["sgdisk", f"-n{n}:{ini}:{fim}", f"-t{n}:ef00", f"-c{n}:{esp.get('partlabel') or 'EFI'}"]
    if esp.get("partuuid"):
        args.append(f"-u{n}:{esp['partuuid']}")
    texto = (f"Criar a partição {n} em {disco['path']} (setores {ini}–{fim}, {tam * D.SETOR // 1024 ** 2} MiB, "
             f"tipo EFI), formatar em FAT32 com o UUID {esp.get('serial') or 'novo'} e devolver os arquivos da cópia.")
    return args + [disco["path"]], texto, n


def recriar_raiz(manifesto, disco, saida=None):
    """Recria a ENTRADA da partição do sistema no mesmo lugar (mesmo PARTUUID e tipo). Não formata nada."""
    r = manifesto["raiz"]
    ini = int(r["start"])
    fim = ini + int(r["size"]) // D.SETOR - 1
    ocupado = lugar_livre(disco, ini, fim)
    if ocupado:
        raise ErroReparo(f"O lugar da partição do sistema agora é ocupado por {ocupado}.")
    sig = ler_assinatura(disco["path"], ini)
    if not sig or sig[1].lower() != (r.get("uuid") or "").lower():
        raise ErroReparo("Os arquivos do sistema não estão mais no lugar de antes; recriar a partição não adiantaria.")
    n = int(r.get("partn") or 2)
    if any(int(p.get("partn") or 0) == n for p in disco["particoes"]):
        n = next(i for i in range(1, 129) if all(int(p.get("partn") or 0) != i for p in disco["particoes"]))
    args = ["sgdisk", f"-n{n}:{ini}:{fim}", f"-t{n}:{r.get('parttype') or '8300'}"]
    if r.get("partlabel"):
        args.append(f"-c{n}:{r['partlabel']}")
    if r.get("partuuid"):
        args.append(f"-u{n}:{r['partuuid']}")
    rodar(args + [disco["path"]], saida)
    if shutil.which("partx"):
        subprocess.run(["partx", "-u", disco["path"]], capture_output=True)
    dev = caminho_particao(disco["path"], n)
    for _ in range(20):
        if os.path.exists(dev):
            break
        time.sleep(0.5)
    if not os.path.exists(dev):
        rodar(["partx", "-a", "--nr", str(n), disco["path"]], saida)
    registrar(f"partição do sistema recriada em {dev} (sem formatar; {sig[0]} {sig[1]} conferido)", saida)
    return dev


def caminho_particao(disco_path, n):
    return f"{disco_path}p{n}" if re.search(r"\d$", disco_path) else f"{disco_path}{n}"


def recriar_esp(manifesto, disco, rec_vol, saida=None):
    args, _txt, n = plano_recriar_esp(manifesto, disco)
    rodar(args, saida)
    rodar(["partx", "-u", disco["path"]], saida) if shutil.which("partx") else None
    dev = caminho_particao(disco["path"], n)
    for _ in range(20):
        if os.path.exists(dev):
            break
        time.sleep(0.5)
    if not os.path.exists(dev):
        rodar(["partx", "-a", "--nr", str(n), disco["path"]], saida)
    F.formatar(dev, 0, 0, manifesto["esp"].get("rotulo") or "EFI", serial=manifesto["esp"].get("serial") or None)
    registrar(f"partição EFI recriada em {dev}", saida)
    return restaurar_esp(F.Volume(dev), rec_vol, saida, tudo=True)


def restaurar_esp(esp_vol, rec_vol, saida=None, tudo=False):
    """Devolve os arquivos da cópia. tudo=False: só os que faltam ou que não são carregadores válidos."""
    manifesto = B.ler_manifesto(rec_vol)
    if not manifesto:
        raise ErroReparo("Sem cópia de segurança do boot na partição de recuperação.")
    with tempfile.TemporaryDirectory(prefix="gurim-esp-", dir="/run" if os.access("/run", os.W_OK) else None) as tmp:
        rec_vol._m("mcopy", "-n", "-s", "-m", f"::/{B.PASTA}/esp/EFI", tmp)
        base = os.path.join(tmp, "EFI")
        ruins = []
        for rel, h in manifesto["arquivos"].items():
            if rel.startswith("esp/"):
                c = os.path.join(tmp, rel[4:])
                if not os.path.isfile(c) or F.sha256_arquivo(c) != h:
                    ruins.append(rel)
        if ruins:
            raise ErroReparo("A cópia de segurança está danificada (" + ", ".join(ruins[:5]) + "). Nada foi gravado.")
        presentes = {x.lower(): x for x in esp_vol.listar()}
        gravados = 0
        for raiz_d, _dirs, arqs in os.walk(base):
            for a in arqs:
                c = os.path.join(raiz_d, a)
                rel = "EFI/" + os.path.relpath(c, base).replace(os.sep, "/")
                atual = presentes.get(rel.lower())
                if atual and not tudo:
                    try:
                        dados = esp_vol.ler(atual)
                    except F.ErroFat:
                        dados = b""
                    if dados == open(c, "rb").read():
                        continue
                    if rel.lower().endswith(".efi") and dados[:2] == b"MZ":
                        continue        # carregador válido (talvez mais novo que a cópia): fica
                    esp_vol.gravar_bytes(dados, atual + ".gurim-anterior")
                esp_vol.gravar_arquivo(c, rel)
                gravados += 1
        registrar(f"{gravados} arquivo(s) devolvidos à partição EFI", saida)
        return gravados


def entradas_uefi(disco_path, partn, rec_disco=None, rec_partn=None, saida=None, partuuid=None):
    boot = D.ler_efibootmgr()
    nomes = {e["nome"] for e in boot["entradas"]}
    if partuuid and not any(e["partuuid"] == partuuid.lower() and "ubuntu" in e["caminho"].lower()
                            for e in boot["entradas"]):
        nomes.discard("Gurim OS")           # a que existe aponta para uma partição que não é mais esta
    if "Gurim OS" not in nomes:
        rodar(["efibootmgr", "-q", "-c", "-d", disco_path, "-p", str(partn), "-L", "Gurim OS",
               "-l", r"\EFI\ubuntu\shimx64.efi"], saida)
    if rec_disco and rec_partn and D.NOME_ENTRADA not in nomes:
        # a da recuperação vai para o fim da ordem (não muda o que inicia primeiro)
        ordem = boot["ordem"][:]
        rodar(["efibootmgr", "-q", "-c", "-d", rec_disco, "-p", str(rec_partn), "-L", D.NOME_ENTRADA,
               "-l", D.CAMINHO_EFI], saida)
        novo = D.ler_efibootmgr()
        rec = next((e["num"] for e in novo["entradas"] if e["nome"] == D.NOME_ENTRADA), None)
        gurim = next((e["num"] for e in novo["entradas"] if e["nome"] == "Gurim OS"), None)
        nova_ordem = ([gurim] if gurim else []) + [x for x in ordem if x not in (gurim, rec)] + ([rec] if rec else [])
        rodar(["efibootmgr", "-q", "-o", ",".join(nova_ordem)], saida)


def tipo_esp(disco_path, partn, saida=None):
    rodar(["sgdisk", f"-t{partn}:ef00", disco_path], saida)


def trocar_fstab_esp(texto, uuid_novo):
    return re.sub(r"^UUID=\S+(\s+/boot/efi\s)", rf"UUID={uuid_novo}\1", texto, flags=re.M)


# ------------------------------------------------------------------ sistema instalado (montagem)
def soltar(alvo, montados=None):
    """Desmonta alvo e o que estiver dentro, do mais fundo para o mais raso. Programa esquecido lá dentro é encerrado."""
    if montados is None:
        try:
            with open("/proc/self/mounts", encoding="utf-8") as f:
                pontos = [ln.split()[1].encode().decode("unicode_escape") for ln in f]
        except OSError:
            return
        montados = [p for p in pontos if p == alvo or p.startswith(alvo + "/")]
    for ponto in reversed(montados):
        for tentativa in range(4):
            if subprocess.run(["umount", ponto], capture_output=True).returncode == 0 or not os.path.ismount(ponto):
                break
            if tentativa == 1:
                _encerrar_dentro(alvo)
            time.sleep(0.5)
        else:
            subprocess.run(["umount", "-l", ponto], capture_output=True)


def _encerrar_dentro(alvo):
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            if int(pid) != os.getpid() and os.readlink(f"/proc/{pid}/root").startswith(alvo):
                os.kill(int(pid), signal.SIGKILL)
        except OSError:
            continue


class SistemaMontado:
    """Monta o sistema instalado em /run/gurim-recovery/sistema (Btrfs: subvolume @). escrita=False só lê."""

    def __init__(self, raiz_dev, fstype, esp_dev=None, escrita=False, alvo="/run/gurim-recovery/sistema"):
        self.raiz_dev, self.fstype, self.esp_dev, self.escrita, self.alvo = raiz_dev, fstype, esp_dev, escrita, alvo
        self.montados = []

    def __enter__(self):
        soltar(self.alvo)           # sobra de uma tentativa interrompida
        os.makedirs(self.alvo, exist_ok=True)
        try:
            self._montar_tudo()
        except BaseException:
            self.__exit__()
            raise
        return self

    def _montar_tudo(self):
        opc = "rw" if self.escrita else "ro"
        if self.fstype == "btrfs":
            opc += ",subvol=@"
        self._mount("-t", self.fstype, "-o", opc, self.raiz_dev, self.alvo)
        if not self.escrita:
            return
        if self.esp_dev:
            self._mount("-t", "vfat", self.esp_dev, os.path.join(self.alvo, "boot/efi"))
        # O gatilho do Gurim Recovery instalado gravaria na partição de recuperação, que está em uso agora.
        for rel in ("etc/apt/apt.conf.d/99gurim-recovery",):
            if os.path.isfile(os.path.join(self.alvo, rel)):
                self._mount("--bind", "/dev/null", os.path.join(self.alvo, rel))
        for p in ("dev", "dev/pts", "proc", "sys", "sys/firmware/efi/efivars", "run", "run/udev"):
            origem, destino = "/" + p, os.path.join(self.alvo, p)
            if p == "run":
                self._mount("-t", "tmpfs", "-o", "mode=0755", "tmpfs", destino)
            elif os.path.isdir(origem) and (p in ("dev", "proc", "sys", "run/udev") or os.path.ismount(origem)):
                os.makedirs(destino, exist_ok=True)
                self._mount("--bind", origem, destino)

    def _mount(self, *args):
        os.makedirs(os.path.dirname(args[-1]), exist_ok=True)
        if not os.path.exists(args[-1]):
            os.makedirs(args[-1])
        r = subprocess.run(["mount", *args], capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
        if r.returncode:
            raise ErroReparo(f"Não deu para montar {args[-1]}: {r.stderr.strip()[-200:]}")
        self.montados.append(args[-1])
        # Cada montagem separada do ambiente: compartilhada, a desmontagem levava junto o /dev/pts, os cgroups e as
        # variáveis da placa-mãe do próprio ambiente de recuperação.
        subprocess.run(["mount", "--make-private", args[-1]], capture_output=True, timeout=30)

    def __exit__(self, *_):
        subprocess.run(["sync"], timeout=300)
        soltar(self.alvo, self.montados)
        self.montados = []

    def ler(self, rel):
        try:
            with open(os.path.join(self.alvo, rel.lstrip("/")), encoding="utf-8") as f:
                return f.read()
        except OSError:
            return None

    def listar(self, rel):
        try:
            return os.listdir(os.path.join(self.alvo, rel.lstrip("/")))
        except OSError:
            return None

    def chroot(self, args, saida=None):
        return rodar(["chroot", self.alvo, *args], saida, timeout=1800)


def disco_de(dev):
    """/dev/sda2 → /dev/sda (atravessa LUKS e LVM)."""
    while True:
        r = subprocess.run(["lsblk", "-rno", "PKNAME", dev], capture_output=True, text=True, timeout=20)
        pai = (r.stdout.split() or [""])[0]
        if not pai:
            return dev
        dev = "/dev/" + pai


def reinstalar_grub(sis, saida=None):
    etapa(saida, "Instalando o GRUB")
    if D.eh_uefi():
        sis.chroot(["grub-install", "--target=x86_64-efi", "--efi-directory=/boot/efi", "--bootloader-id=ubuntu",
                    "--uefi-secure-boot", "--recheck"], saida)
    else:
        sis.chroot(["grub-install", "--target=i386-pc", "--recheck", disco_de(sis.raiz_dev)], saida)
    menu_do_grub(sis, saida)


def menu_do_grub(sis, saida=None):
    etapa(saida, "Refazendo o menu de inicialização")
    sis.chroot(["update-grub"], saida)
    titulo = "/usr/share/ubuntu-system-adjustments/systemd/adjust-grub-title"
    if os.path.isfile(sis.alvo + titulo):       # sem isto o menu mostra "Ubuntu" até o primeiro início
        rodar(["chroot", sis.alvo, titulo], saida, timeout=60)
    agendar_copia(sis, saida)


def agendar_copia(sis, saida=None):
    """No próximo início do Gurim OS, a cópia do boot guardada na partição de recuperação é refeita."""
    if not os.path.isfile(sis.alvo + "/usr/libexec/gurim-recovery-auxiliar"):
        return
    pasta = os.path.join(sis.alvo, "etc/systemd/system")
    nome = "gurim-recovery-copia.service"
    quer = os.path.join(pasta, "graphical.target.wants")
    os.makedirs(quer, exist_ok=True)
    with open(os.path.join(pasta, nome), "w") as f:
        f.write("[Unit]\nDescription=Gurim Recovery: refaz a cópia do boot depois de um reparo\nAfter=multi-user.target\n\n"
                "[Service]\nType=oneshot\nNice=15\nExecStart=-/usr/libexec/gurim-recovery-auxiliar atualizar\n"
                f"ExecStartPost=/bin/rm -f /etc/systemd/system/{nome} /etc/systemd/system/graphical.target.wants/{nome}\n\n"
                "[Install]\nWantedBy=graphical.target\n")
    if not os.path.lexists(os.path.join(quer, nome)):
        os.symlink("../" + nome, os.path.join(quer, nome))
    registrar("a cópia do boot será refeita no próximo início do Gurim OS", saida)


def kernels_do_sistema(sis):
    """Versões de kernel que o sistema instalado tem módulos (/lib/modules), da mais nova para a mais velha."""
    vs = [v for v in (sis.listar("/lib/modules") or []) if re.match(r"^\d+\.\d+", v)]
    return sorted(vs, key=lambda v: [int(x) if x.isdigit() else x for x in re.split(r"[.-]", v)], reverse=True)


def _kernel_da_particao(sis, rec_vol, saida):
    manifesto = B.ler_manifesto(rec_vol) if rec_vol else None
    if not manifesto or not manifesto.get("kernels"):
        registrar("a cópia na partição de recuperação não tem kernel guardado", saida)
        return False
    destino = os.path.join(sis.alvo, "boot")
    for v in manifesto["kernels"]:
        for nome in (f"vmlinuz-{v}", f"initrd.img-{v}"):
            if not os.path.exists(os.path.join(destino, nome)):
                with open(os.path.join(destino, nome), "wb") as f:
                    f.write(rec_vol.ler(f"{B.PASTA}/kernel/{nome}"))
                registrar(f"devolvido /boot/{nome} (da partição de recuperação)", saida)
    return True


def _kernel_do_servidor_ota(sis, saida):
    """Servidor OTA do Gurim (Parte II do plano). Enquanto /etc/gurim/ota.conf não existir no sistema, pula."""
    if not sis.ler("/etc/gurim/ota.conf"):
        registrar("servidor de atualização do Gurim ainda não configurado neste sistema; pulando", saida)
        return False
    registrar("servidor de atualização do Gurim: download de kernel ainda não disponível; pulando", saida)
    return False


class _RedeNoSistema:
    """O resolv.conf do sistema instalado aponta para o systemd-resolved, que não roda aqui: usa o do
    ambiente de recuperação (NetworkManager) enquanto o apt baixa, e devolve o original no fim."""

    def __init__(self, sis):
        self.c = os.path.join(sis.alvo, "etc/resolv.conf")
        self.guardado = None

    def __enter__(self):
        fonte = next((f for f in ("/run/NetworkManager/resolv.conf", "/etc/resolv.conf") if os.path.isfile(f)), None)
        if fonte:
            self.guardado = os.readlink(self.c) if os.path.islink(self.c) else (
                open(self.c, "rb").read() if os.path.exists(self.c) else None)
            if os.path.lexists(self.c):
                os.unlink(self.c)
            shutil.copyfile(fonte, self.c)
        return self

    def __exit__(self, *_):
        if self.guardado is None:
            return
        os.unlink(self.c)
        if isinstance(self.guardado, str):
            os.symlink(self.guardado, self.c)
        else:
            with open(self.c, "wb") as f:
                f.write(self.guardado)


def tem_internet(timeout=5):
    r = subprocess.run(["curl", "-sS", "-o", "/dev/null", "-m", str(timeout), "-I", "https://archive.ubuntu.com/"],
                       capture_output=True)
    return r.returncode == 0


def _kernel_do_repositorio(sis, saida, versoes=None):
    if not tem_internet():
        registrar("sem internet: não dá para baixar o kernel do repositório", saida)
        return False
    versoes = versoes or kernels_do_sistema(sis)[:1]
    if not versoes:
        registrar("o sistema não tem nenhum kernel em /lib/modules; instalando o kernel padrão", saida)
    pacotes = [f"{pre}-{v}" for v in versoes for pre in ("linux-image", "linux-modules")] or ["linux-generic"]
    inicio = time.time()
    with _RedeNoSistema(sis):
        etapa(saida, "Atualizando a lista de pacotes")
        sis.chroot(["apt-get", "update", "-q", "-o", "Acquire::Retries=3"], saida)
        etapa(saida, "Baixando e reinstalando o kernel")
        sis.chroot(["env", "DEBIAN_FRONTEND=noninteractive", "apt-get", "install", "--reinstall", "-y", "-q",
                    "-o", "APT::Status-Fd=1", "-o", "Dpkg::Use-Pty=0", "-o", "Acquire::Retries=3",
                    "-o", "Dpkg::Options::=--force-confold", *pacotes], saida)
    etapa(saida, "Gerando os arquivos de inicialização do kernel")
    for v in versoes:
        try:        # a instalação do pacote já gera o initrd; repetir só custaria mais um minuto
            if os.path.getmtime(os.path.join(sis.alvo, f"boot/initrd.img-{v}")) > inicio:
                continue
        except OSError:
            pass
        sis.chroot(["update-initramfs", "-c" if not os.path.exists(os.path.join(sis.alvo, f"boot/initrd.img-{v}"))
                    else "-u", "-k", v], saida)
    registrar("kernel reinstalado pelo repositório: " + " ".join(pacotes), saida)
    return True


def repor_kernel(sis, rec_vol, saida=None, forcar=False):
    """Devolve o kernel e o initrd. forcar=True (kernel corrompido): pula a cópia e reinstala pela internet."""
    origens = [] if forcar else [lambda: _kernel_da_particao(sis, rec_vol, saida)]
    origens += [lambda: _kernel_do_servidor_ota(sis, saida), lambda: _kernel_do_repositorio(sis, saida)]
    for origem in origens:
        if origem():
            return
    raise ErroReparo("Não deu para devolver o kernel: a partição de recuperação não tem cópia e não há internet. "
                     "Conecte o cabo de rede ou o Wi-Fi e tente de novo.")


def reformatar_esp(p, manifesto, rec_vol, saida=None):
    """A partição EFI existe mas não dá para ler: formata de novo (mesmo UUID) e devolve tudo da cópia."""
    esp = manifesto.get("esp") or {}
    F.formatar(p["path"], 0, 0, esp.get("rotulo") or "EFI", serial=esp.get("serial") or None)
    registrar(f"partição EFI {p['path']} formatada de novo", saida)
    if manifesto.get("sem_copia"):
        return 0                    # o passo seguinte (GRUB) põe os arquivos
    return restaurar_esp(F.Volume(p["path"]), rec_vol, saida, tudo=True)


def esp_nova(manifesto, disco, saida=None):
    """A partição EFI sumiu e não há cópia: cria outra num espaço livre do mesmo disco, com o UUID que o fstab espera."""
    livres = [x for x in D.espacos_livres(disco) if x[1] - x[0] >= 100 * 1024 ** 2]
    if disco.get("pttype") != "gpt" or not livres:
        raise ErroReparo("Não há espaço livre no disco para recriar a partição EFI.")
    ini, fim = min(livres)
    fim = min(fim, ini + 512 * 1024 ** 2)
    n = next(i for i in range(1, 129) if all(int(p.get("partn") or 0) != i for p in disco["particoes"]))
    rodar(["sgdisk", f"-n{n}:{ini // D.SETOR}:{fim // D.SETOR - 1}", f"-t{n}:ef00", f"-c{n}:EFI", disco["path"]], saida)
    subprocess.run(["partx", "-a", "--nr", str(n), disco["path"]], capture_output=True, timeout=60)
    dev = caminho_particao(disco["path"], n)
    for _ in range(20):
        if os.path.exists(dev):
            break
        time.sleep(0.5)
    serial = (manifesto.get("esp") or {}).get("serial") or ""
    F.formatar(dev, 0, 0, "EFI", serial=serial if re.fullmatch(r"[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}", serial) else None)
    subprocess.run(["udevadm", "settle", "--timeout=20"], capture_output=True)
    registrar(f"partição EFI nova em {dev}", saida)


# ------------------------------------------------------------------ modo recuperação: contexto e orquestração
ORDEM = ("recriar_raiz", "recriar_esp", "esp_nova", "reformatar_esp", "tipo_esp", "restaurar_esp", "fstab_esp", "kernel", "grub", "entradas_uefi")


def contexto(rec_dev=None):
    """Tudo o que o diagnóstico precisa, lido agora (como root, no ambiente de recuperação)."""
    if rec_dev is None:
        try:
            with open("/etc/gurim-recovery-particao") as f:
                rec_dev = f.read().strip()
        except OSError:
            rec_dev = None
    if os.geteuid() == 0:
        # logo depois de mexer na tabela, as partições somem e voltam: espera o sistema reconhecer todas
        subprocess.run(["udevadm", "settle", "--timeout=15"], capture_output=True)
    discos = D.ler_lsblk()
    if not rec_dev or pelo_pendrive():
        # pelo pendrive: a cópia do boot, se existir, está na partição de recuperação do computador
        _d, p = D.achar_recovery(discos)
        rec_dev = p["path"] if p else None
    rec_vol = F.Volume(rec_dev) if rec_dev else None
    manifesto = B.ler_manifesto(rec_vol) if rec_vol else None
    _d, achada = achar_por(discos, "uuid", ((manifesto or {}).get("raiz") or {}).get("uuid"))
    if (not manifesto or (pelo_pendrive() and not achada)) and os.geteuid() == 0:
        manifesto = manifesto_do_disco(discos) or manifesto
    if manifesto and not manifesto.get("esp") and D.eh_uefi() and os.geteuid() == 0:
        # cópia feita sem a partição EFI à vista (gatilho antigo rodando numa troca de versão): vale a que está no disco
        pelo_disco = manifesto_do_disco(discos)
        if pelo_disco and (pelo_disco["raiz"]["uuid"] == (manifesto.get("raiz") or {}).get("uuid")) and pelo_disco["esp"]:
            manifesto = {**manifesto, "esp": pelo_disco["esp"], "sem_copia": not (manifesto.get("arquivos") and any(
                a.startswith("esp/") for a in manifesto["arquivos"]))}
    boot = D.ler_efibootmgr() if D.eh_uefi() else None
    return {"rec_dev": rec_dev, "rec_vol": rec_vol, "manifesto": manifesto, "discos": discos, "boot": boot}


def pelo_pendrive():
    """O ambiente iniciou por um pendrive criado pelo Gurim Recovery."""
    try:
        with open("/proc/cmdline", encoding="utf-8") as f:
            return "gurim.pendrive" in f.read().split()
    except OSError:
        return False


def instalacoes(discos):
    """Os Gurim OS instalados: [{"disco", "particao", "versao", "fstab"}]. Só lê."""
    achados = []
    for d in discos:
        for p in d["particoes"]:
            if p.get("fstype") not in ("btrfs", "ext4", "xfs") or (p.get("partlabel") or "").startswith("GURIM-PENDRIVE"):
                continue
            try:
                with SistemaMontado(p["path"], p["fstype"], alvo="/run/gurim-recovery/sonda") as sis:
                    txt = sis.ler("/usr/lib/os-release") or ""
                    if re.search(r"^ID=\"?gurim", txt, re.M) or os.path.isdir(os.path.join(sis.alvo, "etc/gurim")):
                        v = re.search(r'^VERSION="?([^" ]+)', txt, re.M)
                        achados.append({"disco": d, "particao": p, "versao": v.group(1) if v else "?",
                                        "fstab": sis.ler("/etc/fstab") or ""})
            except (ErroReparo, OSError, subprocess.SubprocessError):
                continue
    return achados


def manifesto_do_disco(discos):
    """Sem a cópia do boot: descreve o computador pelo próprio disco. Os consertos usam o sistema instalado."""
    achados = instalacoes(discos)
    if len(achados) != 1:
        return None
    d, p = achados[0]["disco"], achados[0]["particao"]
    m = re.search(r"^\s*UUID=(\S+)\s+/boot/efi\s", achados[0]["fstab"], re.M)
    serial = m.group(1) if m else ""
    _x, esp = achar_por(discos, "uuid", serial)
    if esp is None:
        esp = next((q for q in d["particoes"] if D.eh_esp(q) and q.get("partlabel") != D.ROTULO_GPT), None)
    return {"sem_copia": True, "kernels": [], "arquivos": {},
            "disco": {k: d.get(k) for k in ("path", "size", "model", "ptuuid", "pttype")},
            "raiz": {k: p.get(k) for k in ("path", "partn", "start", "size", "uuid", "partuuid", "fstype", "parttype")},
            "esp": {**{k: (esp or {}).get(k) for k in ("path", "partn", "start", "size", "partuuid", "uuid")},
                    "serial": serial} if esp or serial else None}


def _raiz_e_esp(ctx):
    m = ctx["manifesto"] or {}
    _d, raiz = achar_por(ctx["discos"], "uuid", (m.get("raiz") or {}).get("uuid"))
    esp_m = m.get("esp") or {}
    _d2, esp = achar_por(ctx["discos"], "partuuid", esp_m.get("partuuid"))
    if esp is None:
        _d2, esp = achar_por(ctx["discos"], "uuid", esp_m.get("serial") or esp_m.get("uuid"))
    if esp is None:
        _d2, esp = esp_no_lugar(m, ctx["discos"])
    return raiz, esp


def diagnosticar_contexto(ctx):
    raiz, _esp = _raiz_e_esp(ctx)
    leituras = {"fstab": None, "boot": None}
    if raiz and os.geteuid() == 0:
        try:
            with SistemaMontado(raiz["path"], raiz.get("fstype") or "auto") as sis:
                leituras["fstab"] = sis.ler("/etc/fstab")
                leituras["boot"] = sis.listar("/boot")
                if leituras["boot"] is not None and "menuentry" not in (sis.ler("/boot/grub/grub.cfg") or ""):
                    leituras["boot"] = [n for n in leituras["boot"] if n != "grub"]       # pasta sem o menu não inicia
        except (ErroReparo, subprocess.SubprocessError, OSError) as e:
            registrar(f"não deu para abrir o sistema instalado: {e}")
    probs = diagnosticar(ctx["manifesto"], ctx["discos"], ctx["boot"],
                         ler_fstab=lambda: leituras["fstab"], ler_boot_dir=lambda: leituras["boot"])
    if raiz and os.geteuid() == 0 and leituras["boot"] is None and not any(p["id"] == "ilegivel" for p in probs):
        probs.append(problema("ilegivel", "Não deu para abrir o sistema instalado",
                              "A partição do Gurim OS existe, mas não abriu. Pode ser defeito no disco ou uma instalação "
                              "incompleta. Recuperar a versão estável refaz o sistema e mantém as suas pastas.", None))
    for p in probs:          # partição ilegível: reformatar no lugar (recriar recusaria, o lugar está ocupado)
        if p["id"] == "esp_ilegivel":
            p["conserto"] = "reformatar_esp"
        if (ctx["manifesto"] or {}).get("sem_copia"):        # sem a cópia, quem devolve os arquivos é o próprio GRUB
            p["conserto"] = {"restaurar_esp": "grub", "recriar_esp": "esp_nova"}.get(p["conserto"], p["conserto"])
    return probs


def consertar(prob, ctx, saida=None):
    c = prob.get("conserto")
    m, rv = ctx["manifesto"], ctx["rec_vol"]
    etapa(saida, FRASES.get(c, (prob["titulo"],))[0])
    if c == "recriar_raiz":
        recriar_raiz(m, prob["disco"], saida)
    elif c == "recriar_esp":
        if not prob.get("disco"):
            raise ErroReparo("Não achei o disco do sistema (o disco foi trocado?).")
        recriar_esp(m, prob["disco"], rv, saida)
    elif c == "esp_nova":
        esp_nova(m, prob["disco"], saida)
    elif c == "esp_da_copia":
        _raiz, esp = _raiz_e_esp(ctx)
        if not esp or m.get("sem_copia"):
            raise ErroReparo("Não há cópia da partição EFI. Use o reparo do GRUB.")
        restaurar_esp(F.Volume(esp["path"]), rv, saida, tudo=True)
    elif c == "reformatar_esp":
        reformatar_esp(prob["particao"], m, rv, saida)
    elif c == "restaurar_esp":
        restaurar_esp(F.Volume(prob["particao"]["path"]), rv, saida)
    elif c == "tipo_esp":
        tipo_esp(prob["disco"]["path"], prob["particao"]["partn"], saida)
    elif c in ("fstab_esp", "kernel", "reinstalar_kernel", "grub"):
        raiz, esp = _raiz_e_esp(ctx)
        if not raiz:
            raise ErroReparo("A partição do sistema não foi encontrada.")
        with SistemaMontado(raiz["path"], raiz.get("fstype") or "auto", esp["path"] if esp else None,
                            escrita=True) as sis:
            if c == "fstab_esp":
                c_fstab = os.path.join(sis.alvo, "etc/fstab")
                texto = sis.ler("/etc/fstab") or ""
                shutil.copy2(c_fstab, c_fstab + ".gurim-anterior")
                with open(c_fstab, "w", encoding="utf-8") as f:
                    f.write(trocar_fstab_esp(texto, prob["uuid_novo"]))
                registrar("fstab corrigido (o antigo ficou em /etc/fstab.gurim-anterior)", saida)
            elif c in ("kernel", "reinstalar_kernel"):
                repor_kernel(sis, rv, saida, forcar=c == "reinstalar_kernel")
                menu_do_grub(sis, saida)
            else:
                reinstalar_grub(sis, saida)
    elif c == "entradas_uefi":
        ctx2 = contexto(ctx["rec_dev"])
        _raiz, esp = _raiz_e_esp(ctx2)
        if not esp:
            raise ErroReparo("A partição EFI ainda não existe; conserte ela antes.")
        d_esp = next(d for d in ctx2["discos"] if esp in d["particoes"])
        d_rec, p_rec = D.achar_recovery(ctx2["discos"])
        entradas_uefi(d_esp["path"], esp["partn"], d_rec["path"] if d_rec else None,
                      p_rec["partn"] if p_rec else None, saida, esp["partuuid"])
    else:
        raise ErroReparo("Este problema não tem conserto automático.")
    registrar("ok", saida)


def consertar_tudo(ctx, saida=None):
    """(o que foi consertado, erros, o que sobrou). Conserta em ordem e diagnostica de novo depois de cada passo (um conserto pode resolver outros)."""
    feitos, erros, prontos = [], [], []
    for _ in range(len(ORDEM) + 1):
        probs = [p for p in diagnosticar_contexto(ctx) if p.get("conserto") and p["id"] not in feitos]
        if not probs:
            break
        p = min(probs, key=lambda x: ORDEM.index(x["conserto"]) if x["conserto"] in ORDEM else 99)
        if isinstance(saida, Relato):
            saida.i, saida.n = len(feitos) + 1, len(feitos) + len(probs)
        feitos.append(p["id"])
        try:
            consertar(p, ctx, saida)
            prontos.append(FRASES[p["conserto"]][1])
        except (ErroReparo, F.ErroFat, subprocess.CalledProcessError, OSError) as e:
            erros.append((p["titulo"], str(e)))
            registrar(f"ERRO: {e}", saida)
        ctx = contexto(ctx["rec_dev"])
    return list(dict.fromkeys(prontos)), erros, diagnosticar_contexto(ctx)


def consertar_e_conferir(tarefa, saida=None):
    """Roda os consertos e só diz "pronto" depois de conferir que o Gurim OS vai iniciar."""
    resultado = tarefa()
    etapa(saida, "Conferindo se o Gurim OS vai iniciar")
    return resultado, conferir_boot(saida)


def conferir_boot(saida=None, versao=None):
    """(True, "") se o sistema instalado tem tudo para iniciar; senão (False, motivo). Não muda nada."""
    try:
        subprocess.run(["sync"], timeout=300)
        ctx = contexto()
        probs = [p["titulo"] for p in diagnosticar_contexto(ctx) if p.get("grave") or p["id"] == "fstab_esp"]
        if probs:
            return False, " · ".join(probs)
        raiz, esp = _raiz_e_esp(ctx)
        if not raiz or (D.eh_uefi() and not esp):
            return False, "Não achei as partições de inicialização."
        with SistemaMontado(raiz["path"], raiz.get("fstype") or "auto") as sis:
            cfg = sis.ler("/boot/grub/grub.cfg") or ""
            rodar(["grub-script-check", os.path.join(sis.alvo, "boot/grub/grub.cfg")], timeout=60)
            if versao and not re.search(r'^VERSION="?' + re.escape(versao) + r'(?=[" ]|$)',
                                        sis.ler("/usr/lib/os-release") or "", re.M):
                return False, "A versão instalada não é a escolhida."
            pendente = rodar(["dpkg", "--admindir=" + sis.alvo + "/var/lib/dpkg", "--audit"], timeout=120)
            if pendente.strip():
                registrar("pacotes com instalação pendente: " + pendente[:300], saida)
            for v in kernels_do_sistema(sis):
                if all(n in cfg and os.path.isfile(os.path.join(sis.alvo, "boot", n))
                       and os.path.getsize(os.path.join(sis.alvo, "boot", n)) > 1 << 20
                       for n in ("vmlinuz-" + v, "initrd.img-" + v)):
                    registrar(f"conferido: kernel {v}, initrd e menu do GRUB", saida)
                    return True, ""
        return False, "O menu do GRUB não tem um kernel completo para iniciar."
    except (ErroReparo, F.ErroFat, subprocess.SubprocessError, OSError) as e:
        return False, str(e)


def ativar_proximo_boot(saida=None):
    """Deixa o Gurim OS como o próximo boot (BootNext): reiniciou, o sistema volta a iniciar."""
    if not D.eh_uefi():
        return True
    _raiz, esp = _raiz_e_esp(contexto())
    alvo = ((esp or {}).get("partuuid") or "").lower()
    b = D.ler_efibootmgr()
    g = next((e for e in b["entradas"] if e["ativa"] and e["partuuid"] == alvo and "ubuntu" in e["caminho"].lower()), None)
    if not g:
        registrar("não achei a entrada do Gurim OS na placa-mãe para a próxima inicialização", saida)
        return False
    subprocess.run(["efibootmgr", "-q", "-n", g["num"]], capture_output=True, timeout=30)
    registrar("o Gurim OS inicia na próxima reinicialização", saida)
    return True


def reiniciar(acao="reboot"):
    """Reinicia ou desliga de verdade. Se algum serviço segurar, força depois de um tempo: o disco já foi gravado."""
    subprocess.run(["sync"], timeout=300)
    soltar("/run/gurim-recovery/sistema")
    subprocess.Popen(["setsid", "sh", "-c",
                      f"systemctl --no-block {acao}; sleep 25; sync; systemctl --force {acao}; sleep 10; "
                      f"systemctl --force --force {acao}; sleep 5; echo {'b' if acao == 'reboot' else 'o'} > /proc/sysrq-trigger"],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
