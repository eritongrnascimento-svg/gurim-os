"""Confere se a ISO escolhida no computador é a original do Gurim OS (usado pelo gurim-iso-conferir).

A lista SHA256SUMS de cada versão é assinada com a mesma chave das atualizações. Só vale lista com assinatura
conferida pela chave guardada no sistema. Ela vem do servidor ou, sem internet, de arquivos ao lado da ISO.
Conferir e trocar o arquivo depois não adianta: o que se confere é uma cópia numa pasta só do root, e é essa
cópia que o atualizador abre.
"""
import fcntl
import hashlib
import json
import os
import re
import stat
import subprocess
import tempfile
from pathlib import Path

import gurim_ota as O
import gurim_recovery_ota as V

VERSAO = re.compile(r"[0-9][0-9A-Za-z.+-]{0,30}")
LINHA = re.compile(r"([0-9a-f]{64}) [ *](gurim-os-(" + VERSAO.pattern + r")-amd64\.iso)")
LIMITE = 64 * 1024
BLOCO = 4 * 1024 * 1024
FICLONE = 0x40049409


class NaoConfere(Exception):
    """A ISO não pode ser usada. A mensagem vai para a janela."""


def versao_do_nome(caminho):
    m = re.match(r"gurim-os-(" + VERSAO.pattern + r")-amd64\b", os.path.basename(caminho))
    return m.group(1) if m else None


def ler_assinada(dados, assinatura, chave=None):
    """{sha256: versão} da lista, ou None se a assinatura não for da chave do Gurim."""
    with tempfile.TemporaryDirectory(prefix="iso-verificar-") as pasta:
        a, s = Path(pasta, "lista"), Path(pasta, "lista.asc")
        a.write_bytes(dados)
        s.write_bytes(assinatura)
        try:
            r = subprocess.run(["gpgv", "--homedir", pasta, "--keyring", os.path.realpath(chave or O.CHAVE), str(s), str(a)],
                               capture_output=True, timeout=20)
        except (OSError, subprocess.TimeoutExpired):
            return None
    if r.returncode:
        return None
    lista = {}
    for ln in dados.decode("utf-8", "replace").splitlines():
        m = LINHA.fullmatch(ln.strip())
        if m:
            lista[m.group(1)] = m.group(3)
    return lista


def abrir_comum(caminho):
    """Abre só arquivo comum (nada de fila ou dispositivo que prenda o programa)."""
    fd = os.open(caminho, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        os.close(fd)
        raise OSError("não é um arquivo comum")
    return os.fdopen(fd, "rb", buffering=0)


def ler_pequeno(caminho):
    with abrir_comum(caminho) as f:
        dados = f.read(LIMITE + 1)
    if len(dados) > LIMITE:
        raise OSError("arquivo grande demais")
    return dados


def listas_ao_lado(iso, versao):
    """Os arquivos que acompanham a ISO na página de downloads."""
    pasta = os.path.dirname(iso)
    nomes = [os.path.basename(iso) + ".sha256", "SHA256SUMS"] + ([f"SHA256SUMS-{versao}"] if versao else [])
    for n in nomes:
        p = os.path.join(pasta, n)
        try:
            yield ler_pequeno(p), ler_pequeno(p + ".asc")
        except OSError:
            continue


def listas_do_servidor(versao):
    """A lista da versão que o nome do arquivo diz e as das versões dos canais (ISO renomeada)."""
    versoes = [versao] if versao else []
    try:
        canais = O.ler_canais()["canais"]
        versoes += [canais[c]["versao"] for c in ("recente", "estavel")]
    except (O.ErroOta, OSError, KeyError, TypeError):
        pass
    for v in dict.fromkeys(versoes):
        if not VERSAO.fullmatch(v) or ".." in v:
            continue
        for b in O.servidores():
            url = f"{b}/versoes/{v}/SHA256SUMS-{v}"
            try:
                yield V.baixar(url, LIMITE), V.baixar(url + ".asc", LIMITE)
                break
            except (OSError, ValueError):
                continue


def reunir_listas(iso, chave=None):
    versao, todas = versao_do_nome(iso), {}
    for origem in (listas_ao_lado, lambda i, v: listas_do_servidor(v)):
        for dados, assinatura in origem(iso, versao):
            todas.update(ler_assinada(dados, assinatura, chave) or {})
        if versao in todas.values():
            break
    return todas


def copiar_e_somar(origem, destino, andamento=lambda f: None):
    """Copia para o destino (pasta só do root) e devolve o SHA-256 do que ficou lá."""
    with abrir_comum(origem) as de:
        total = os.fstat(de.fileno()).st_size
        fd = os.open(destino, os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
        with os.fdopen(fd, "r+b", buffering=0) as para:
            clonado = False
            try:
                fcntl.ioctl(para.fileno(), FICLONE, de.fileno())     # Btrfs: na hora e sem gastar espaço
                clonado = True
            except OSError:
                fs = os.statvfs(os.path.dirname(destino))
                livre = fs.f_bavail * fs.f_frsize
                if livre < total + 512 * 1024 * 1024:
                    raise NaoConfere(f"falta espaço para conferir a ISO: preciso de {(total / 2**30 + 0.5):.1f} GB livres, "
                                     f"há {livre / 2**30:.1f} GB".replace(".", ","))
            soma, feito = hashlib.sha256(), 0
            fonte = para if clonado else de
            while bloco := fonte.read(BLOCO):
                if not clonado:
                    resto = memoryview(bloco)
                    while resto:
                        resto = resto[para.write(resto):]
                soma.update(bloco)
                feito += len(bloco)
                andamento(min(1.0, feito / total) if total else 1.0)
            if not clonado:
                os.fsync(para.fileno())
    return soma.hexdigest()


def so_somar(origem, andamento=lambda f: None):
    with abrir_comum(origem) as de:
        total, soma, feito = os.fstat(de.fileno()).st_size, hashlib.sha256(), 0
        while bloco := de.read(BLOCO):
            soma.update(bloco)
            feito += len(bloco)
            andamento(min(1.0, feito / total) if total else 1.0)
    return soma.hexdigest()


def conferir(iso, destino=None, andamento=lambda f: None, chave=None):
    """Devolve (caminho conferido, versão) ou levanta NaoConfere. Sem destino, confere no lugar (sessão do pendrive)."""
    if not O.configurado() and not chave:
        raise NaoConfere("falta a chave do Gurim OS neste computador; reinstale o gurim-update")
    listas = reunir_listas(iso, chave)
    if not listas:
        raise NaoConfere("não consegui conferir se esta ISO é original. Ligue a internet e tente de novo, ou coloque na mesma "
                         "pasta os arquivos .sha256 e .sha256.asc da página de downloads. Nada foi alterado.")
    try:
        soma = copiar_e_somar(iso, destino, andamento) if destino else so_somar(iso, andamento)
        if soma in listas:
            return destino or iso, listas[soma]
    except OSError as e:
        soma = None
        falha = NaoConfere(f"não consegui ler a ISO: {e.strerror or e}. Nada foi alterado.")
    except NaoConfere as e:
        soma, falha = None, e
    if destino:
        try:
            os.unlink(destino)
        except OSError:
            pass
    if soma is None:
        raise falha
    v = versao_do_nome(iso)
    if v in listas.values():
        raise NaoConfere(f"esta ISO não é a original do Gurim OS {v}: o arquivo foi alterado ou o download veio com defeito. "
                         "Baixe de novo em gurimos.cloud. Nada foi alterado.")
    raise NaoConfere("esta ISO não está entre as versões assinadas do Gurim OS. Baixe a original em gurimos.cloud. "
                     "Nada foi alterado.")


# ------------------------------------------------------------- pacotes de dentro da ISO
LIMITE_LISTA = 8 * 1024 * 1024


def lista_de_pacotes(versao, pasta=None, chave=None):
    """A lista de pacotes da versão, se houver, com o SHA-256 conferido pela SHA256SUMS assinada.
    Devolve (lista, existe): lista None com existe=True quer dizer que a versão tem lista, mas não deu para obtê-la."""
    nome, existe = f"PACOTES-{versao}.json", False
    fontes = []
    if pasta:
        try:
            soma = os.path.join(pasta, f"SHA256SUMS-{versao}")
            fontes.append((ler_pequeno(soma), ler_pequeno(soma + ".asc"), lambda: Path(pasta, nome).read_bytes()))
        except OSError:
            pass
    for b in O.servidores():
        url = f"{b}/versoes/{versao}/"
        try:
            fontes.append((V.baixar(url + f"SHA256SUMS-{versao}", LIMITE), V.baixar(url + f"SHA256SUMS-{versao}.asc", LIMITE),
                           lambda u=url: V.baixar(u + nome, LIMITE_LISTA)))
        except (OSError, ValueError):
            continue
    for dados, assinatura, ler in fontes:
        if ler_assinada(dados, assinatura, chave) is None:
            continue
        m = re.search(r"(?m)^([0-9a-f]{64}) [ *]" + re.escape(nome) + "$", dados.decode("utf-8", "replace"))
        if not m:
            continue
        existe = True
        try:
            lista = ler()
        except (OSError, ValueError):
            continue
        if hashlib.sha256(lista).hexdigest() == m.group(1):
            return json.loads(lista)["pacotes"], True
    return None, existe
