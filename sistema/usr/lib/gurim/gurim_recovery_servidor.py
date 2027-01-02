"""Gurim Recovery — recuperar ou atualizar o sistema pelo servidor do Gurim, sem pendrive.

Roda no ambiente de recuperação, com o sistema instalado parado. A lista de versões é conferida pela assinatura e cada
arquivo pelo SHA-256 (gurim_ota, a mesma peça do Gurim Update). Tudo é baixado e montado ao lado do sistema de hoje,
no disco do computador; só no fim os dois trocam de lugar. O de hoje fica guardado. Interrompeu antes da troca: nada
mudou e o download continua de onde parou. Interrompeu durante a troca: o Recovery abre e termina sozinho (pendente).
"""
import errno
import os
import re
import shutil
import subprocess
import time
from urllib.error import HTTPError

import gurim_recovery_disco as D
import gurim_recovery_reparo as R

DISCO = "/run/gurim-recovery/disco"
PASTA = ".gurim-recovery"                     # no disco do sistema: o que foi baixado
MARCA = ".gurim-troca"                        # no disco do sistema: a troca começou e ainda não terminou
MOTOR = os.environ.get("GURIM_RECOVERY_MOTOR") or "/usr/lib/gurim-recovery"
ETAPAS = ("Conferir se a versão é original", "Baixar do servidor", "Conferir os pacotes",
          "Montar o sistema novo ao lado do atual", "Trazer suas contas, programas e configurações",
          "Trocar e preparar a inicialização", "Conferindo se o Gurim OS vai iniciar")
GIB = 1024 ** 3


class Disco:
    """A partição do sistema montada por inteiro (no Btrfs, o topo, com todos os subvolumes)."""

    def __init__(self, ctx, escrita=False):
        raiz, self.esp = R._raiz_e_esp(ctx)
        if not raiz:
            raise R.ErroReparo("Não achei a partição do Gurim OS neste computador.")
        self.dev, self.fs, self.escrita = raiz["path"], raiz.get("fstype"), escrita
        if self.fs not in ("btrfs", "ext4"):
            raise R.ErroReparo(f"O sistema está em {self.fs or 'um formato desconhecido'}. Pela internet só dá para "
                               "recuperar em Btrfs e EXT4.")

    def __enter__(self):
        R.soltar(DISCO)
        os.makedirs(DISCO, exist_ok=True)
        opc = ("rw" if self.escrita else "ro") + (",subvolid=5" if self.fs == "btrfs" else "")
        r = subprocess.run(["mount", "-t", self.fs, "-o", opc, self.dev, DISCO], capture_output=True, text=True, timeout=180)
        if r.returncode:
            raise R.ErroReparo("Não deu para abrir o disco do sistema: " + r.stderr.strip()[-200:])
        subprocess.run(["mount", "--make-private", DISCO], capture_output=True, timeout=30)
        self.sistema = os.path.join(DISCO, "@") if self.fs == "btrfs" else DISCO
        return self

    def __exit__(self, *_):
        R.soltar(DISCO)

    def livre(self):
        s = os.statvfs(DISCO)
        return s.f_bavail * s.f_frsize


def chave_versao(v):
    import gurim_ota as O
    return O.chave_versao(v)


def ofertas():
    """{"estavel": {...}, "recente": {...}}, com "tamanho" do que se baixa. Só lê."""
    import gurim_ota as O
    if not O.configurado():
        raise R.ErroReparo("A chave das versões do Gurim não está neste Recovery.")
    canais = O.ler_canais(trabalho="/run/gurim-recovery/ota")
    saida = {}
    for canal in ("estavel", "recente"):
        e = dict(canais["canais"][canal])
        e["tamanho"] = O.tamanho_do_canal(e, None if "iso" in e else O.baixar_manifesto(e, "/run/gurim-recovery/ota"))
        saida[canal] = e
    return saida


def instalado(sistema, pacote):
    r = subprocess.run(["dpkg-query", f"--admindir={sistema}/var/lib/dpkg", "-W", "-f=${db:Status-Status}", pacote],
                       capture_output=True, text=True, timeout=30)
    return r.stdout == "installed"


def situacao(ctx, oferta):
    """O que a tela de confirmação mostra. Só lê."""
    import gurim_ota as O
    with Disco(ctx) as d:
        hoje = O.versao_instalada(d.sistema + "/usr/lib/os-release")
        desktops = [n for p, n in (("gurim-desktop", "Gurim Desktop"), ("plasma-desktop", "Plasma")) if instalado(d.sistema, p)]
        ja = 0
        for raiz, _p, arqs in os.walk(os.path.join(DISCO, PASTA, "ota", oferta["versao"])):
            ja += sum(os.path.getsize(os.path.join(raiz, a)) for a in arqs)
        livre = d.livre()
        guardados = [n for n in os.listdir(DISCO) if re.match(r"@(antes|desfeito)-|\.gurim-anterior-", n)]
    disco = next((x for x in ctx["discos"] if any(p["path"] == d.dev for p in x["particoes"])), {})
    # baixado + sistema aberto (a imagem rende perto de 2,7 vezes) + folga para os programas
    precisa = max(0, oferta["tamanho"] - ja) + int(oferta["tamanho"] * 2.7) + 2 * GIB
    return {"hoje": hoje, "nova": oferta["versao"], "desktops": desktops, "livre": livre, "precisa": precisa,
            "baixar": max(0, oferta["tamanho"] - ja), "guardados": len(guardados),
            "disco": f"{(disco.get('model') or 'Disco').strip()} · {D.tamanho_texto(disco.get('size'))}",
            "antiga": bool(hoje) and chave_versao(oferta["versao"]) < chave_versao(hoje),
            "igual": hoje == oferta["versao"]}


def _motor(args, saida, parar=None):
    """Roda o motor de troca de versão e passa o andamento dele para a tela."""
    fluxo = R.linhas_de(["bash", os.path.join(MOTOR, "sbin/gurim-atualizar-sistema"), *args], 4 * 3600, parar=parar,
                        env={"GURIM_RECOVERY": "1", "PATH": "/usr/sbin:/usr/bin:/sbin:/bin"})
    erro = ""
    while True:
        try:
            ln = next(fluxo)
        except StopIteration as fim:
            codigo = fim.value
            break
        ln = re.sub(r"\x1b\[[0-9;]*m", "", ln)
        m = re.match(r"@@(ETAPA|COPIANDO|PACOTES|SEMVOLTA)\s*(\d*)", ln)
        if m:
            tipo, n = m.group(1), m.group(2)
            if not isinstance(saida, R.Relato):
                continue
            if tipo == "ETAPA":
                R.etapa(saida, ETAPAS[int(n)])
            elif tipo == "SEMVOLTA":
                getattr(saida, "sem_parar", lambda: None)()
            elif n:
                saida.parte(int(n) / 100)
            continue
        if ln.startswith("@@"):
            continue
        R.registrar(ln, saida)
        if isinstance(saida, R.Relato) and ln.startswith("==> "):
            saida.parte(None, ln[4:])
        if " ✗ " in ln[:4]:
            erro = ln.split("✗", 1)[1].strip()
    if codigo:
        raise R.ErroReparo((erro or f"A troca parou (código {codigo}).")[:600])


def caiu_a_rede(e):
    """Falha de rede (vale esperar), e não arquivo recusado, disco cheio ou recusa do servidor."""
    c = e.__cause__ or e.__context__ or e
    if isinstance(c, HTTPError):
        return c.code >= 500
    return "incompleto" in str(e) or (isinstance(c, OSError) and c.errno not in (errno.ENOSPC, errno.EIO, errno.EROFS, errno.ENOENT,
                                                                                         errno.EACCES))


def esperando_a_rede(baixar, saida=None, parar=None, limite=15 * 60):
    """Roda baixar(); se a internet cair, espera e continua de onde parou. Desiste depois de limite segundos parado."""
    import gurim_ota as O
    feito = {"b": -1, "desde": time.monotonic()}

    def andou(b):
        if b > feito["b"]:
            feito.update(b=b, desde=time.monotonic())
    while True:
        try:
            return baixar(andou)
        except O.ErroOta as e:
            R.registrar(f"download: {e}", saida)
            if not caiu_a_rede(e):
                raise R.ErroReparo(str(e))
            if time.monotonic() - feito["desde"] > limite:
                raise R.ErroReparo("A internet caiu e não voltou. Confira o cabo ou o Wi-Fi e tente de novo.\n\n"
                                   "O que já foi baixado fica guardado e continua depois.")
        for _ in range(10):
            if parar is not None and parar.is_set():
                raise R.Parado("Parado a pedido. O que já foi baixado fica guardado e continua depois.")
            if isinstance(saida, R.Relato):
                saida.parte(None, "A internet caiu. Esperando voltar para continuar…")
            time.sleep(1)


def recuperar(ctx, canal, versao, saida=None, parar=None):
    """Baixa a versão do canal e troca o sistema, mantendo o que é da pessoa."""
    import gurim_ota as O
    R.etapa(saida, ETAPAS[0])
    with Disco(ctx, escrita=True) as d:
        if os.path.exists(os.path.join(DISCO, MARCA)):
            raise R.ErroReparo("Há uma troca começada e não terminada. Abra o Recovery de novo para concluir.")
        base = os.path.join(DISCO, PASTA)
        if os.path.islink(base):
            raise R.ErroReparo("Pasta de trabalho inesperada no disco.")
        os.makedirs(os.path.join(base, "ota"), mode=0o700, exist_ok=True)
        os.chmod(base, 0o700)
        # a lista aceita fica no sistema instalado: uma lista mais velha que a já vista é recusada
        estado = os.path.join(d.sistema, "var/lib/gurim-ota")
        if not os.path.isdir(os.path.join(d.sistema, "var/lib")):
            estado = os.path.join(base, "estado")
        lista = esperando_a_rede(lambda _a: O.ler_canais(estado=estado, trabalho=os.path.join(base, "trabalho")), saida, parar)
        entrada = lista["canais"][canal]
        v = entrada["versao"]
        if v != versao or not O.caminho_seguro(v) or "/" in v:
            raise R.ErroReparo(f"O servidor mudou de {versao} para {v}. Volte e confira de novo.")
        for velho in os.listdir(os.path.join(base, "ota")):       # só o que este programa baixou, de outra versão
            if velho != v:
                shutil.rmtree(os.path.join(base, "ota", velho), ignore_errors=True)
        R.etapa(saida, ETAPAS[1])
        medidor = R.Medidor(saida)

        def baixar(andou):
            def progresso(feito, total, _texto):
                if parar is not None and parar.is_set():
                    raise R.Parado("Parado a pedido. O que já foi baixado fica guardado e continua depois.")
                andou(feito)
                medidor(feito, total)
            return O.baixar_versao(entrada, os.path.join(base, "ota", v), os.path.join(base, "trabalho"), progresso)
        tipo, caminho = esperando_a_rede(baixar, saida, parar)
        R.registrar(f"baixado e conferido: {v}", saida)
        try:
            R.etapa(saida, ETAPAS[2])
            _motor(["--sim", "--forcar", "--interface", "--alvo", d.dev, "--baixado" if tipo == "midia" else "--iso-baixada",
                    caminho], saida, parar)
        finally:
            R.soltar("/run/gurim-atualizar")
        shutil.rmtree(base, ignore_errors=True)
    return v


def pendente(ctx):
    """True se uma troca começou e não terminou (faltou energia)."""
    try:
        with Disco(ctx):
            return os.path.exists(os.path.join(DISCO, MARCA))
    except (R.ErroReparo, subprocess.SubprocessError, OSError):
        return False


def concluir(ctx, saida=None):
    """Termina a troca interrompida."""
    raiz, _e = R._raiz_e_esp(ctx)
    R.etapa(saida, ETAPAS[5])
    try:
        _motor(["--sim", "--interface", "--alvo", raiz["path"], "--concluir-troca"], saida)
    finally:
        R.soltar("/run/gurim-atualizar")
    try:                                        # terminou: o que foi baixado não serve mais (são uns 5 GB)
        with Disco(ctx, escrita=True):
            if not os.path.exists(os.path.join(DISCO, MARCA)):
                shutil.rmtree(os.path.join(DISCO, PASTA), ignore_errors=True)
    except (R.ErroReparo, subprocess.SubprocessError, OSError) as e:
        R.registrar(f"o que foi baixado ficou no disco: {e}", saida)
