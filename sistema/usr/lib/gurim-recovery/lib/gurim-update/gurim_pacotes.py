"""Confere os pacotes de dentro de uma imagem do Gurim OS contra a lista assinada da versão.

A lista PACOTES-<versão>.json é feita na publicação (tools/iso/listar-pacotes.py): cada pacote é baixado de novo do
repositório de origem, com a assinatura dele conferida, e comparado com o que está na imagem. O SHA-256 dela fica na
SHA256SUMS da versão, assinada com a chave do Gurim. Aqui a imagem inteira é lida e comparada com a lista.
"""
import hashlib
import os
import re
import subprocess

SEM_DONO = "(arquivos do Gurim OS)"
UNIDOS = ("/bin/", "/sbin/", "/lib/", "/lib64/", "/lib32/")


def caminho_real(p):
    return "/usr" + p if p.startswith(UNIDOS) else p


def pacotes_da_imagem(raiz):
    """{(nome, arquitetura): versão} dos instalados."""
    r = {}
    with open(os.path.join(raiz, "var/lib/dpkg/status"), encoding="utf-8", errors="replace") as f:
        for bloco in f.read().split("\n\n"):
            c = dict(re.findall(r"(?m)^(Package|Version|Architecture|Status): (.+)$", bloco))
            if c.get("Status", "").endswith(" installed"):
                r[(c["Package"], c["Architecture"])] = c["Version"]
    return r


def donos(raiz, pacotes):
    """{caminho: "nome:arquitetura"} pelas listas do dpkg da imagem."""
    info, r = os.path.join(raiz, "var/lib/dpkg/info"), {}
    for nome, arq in pacotes:
        for lista in (f"{nome}:{arq}.list", f"{nome}.list"):
            try:
                with open(os.path.join(info, lista), encoding="utf-8", errors="surrogateescape") as f:
                    for p in f.read().split("\n"):
                        r.setdefault(caminho_real(p), f"{nome}:{arq}")
                break
            except FileNotFoundError:
                continue
    return r


LINHA = re.compile(rb"((?:\\.|[^\\ ])+) ([A-Za-z]) (.*)\n", re.S)
FIM_DA_LISTA = b"# START OF DATA - DO NOT MODIFY\n"


class NaoLida(Exception):
    pass


def ler_imagem(squashfs, andamento=lambda f: None):
    """{caminho: descrição} da imagem toda: tipo, permissão, dono, privilégios e o SHA-256 do conteúdo.

    O unsquashfs entrega tudo em ordem, com todos os núcleos e sem gravar no disco (-pf -). Ler a imagem montada,
    arquivo por arquivo, descomprime os mesmos blocos muitas vezes: 34 min contra menos de 1.
    O que não for entendido derruba a conferência: nada passa em silêncio."""
    p = subprocess.Popen(["unsquashfs", "-pf", "-", squashfs], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL, bufsize=1 << 20)
    itens, conteudo, extras, elos, total = {}, [], {}, {}, 0
    try:
        while (ln := p.stdout.readline()) != FIM_DA_LISTA:
            if not ln:
                raise NaoLida("a lista de arquivos da imagem veio incompleta")
            if ln.startswith(b"#"):
                continue
            m = LINHA.fullmatch(ln)
            if not m:
                raise NaoLida("nome de arquivo que não sei ler na imagem")
            nome = "/" + re.sub(rb"\\(.)", rb"\1", m[1], flags=re.S).decode("utf-8", "surrogateescape").lstrip("/")
            tipo, resto = m[2].decode(), m[3].decode("utf-8", "surrogateescape")
            if tipo == "x":
                extras.setdefault(nome, []).append(resto)
            elif tipo == "L":
                elos[nome] = "/" + re.sub(r"\\(.)", r"\1", resto).lstrip("/")
            elif nome in itens:
                raise NaoLida(f"{nome} aparece duas vezes")
            elif tipo == "R":
                _, modo, uid, gid, tamanho, posicao, _ = resto.split(" ")
                if int(posicao) != total:
                    raise NaoLida("conteúdo da imagem fora de ordem")
                itens[nome] = f"R {modo} {uid} {gid}"
                conteudo.append((nome, int(tamanho))); total += int(tamanho)
            elif tipo in "DSCBI":
                itens[nome] = f"{tipo} {resto.split(' ', 1)[1]}"        # sem a data
            else:
                raise NaoLida(f"tipo de arquivo que não conheço: {tipo}")
        if p.stdout.readline() != b"#\n":
            raise NaoLida("começo do conteúdo não encontrado")
        feito = 0
        for nome, falta in conteudo:
            h = hashlib.sha256()
            while falta:
                d = p.stdout.read(min(falta, 1 << 20))
                if not d:
                    raise NaoLida("o conteúdo da imagem veio incompleto")
                h.update(d); falta -= len(d); feito += len(d)
                andamento(feito / total)
            itens[nome] += " " + h.hexdigest()
        if p.stdout.read(1) or p.wait() != 0:
            raise NaoLida("o unsquashfs não terminou bem")
    finally:
        p.stdout.close(); p.kill(); p.wait()
    for nome, x in extras.items():
        itens[nome] += " " + " ".join(sorted(x))
    for nome, alvo in elos.items():
        if nome in itens or alvo not in itens:
            raise NaoLida(f"ligação sem destino: {nome}")
        itens[nome] = itens[alvo]
    return itens


def retrato(raiz, squashfs, andamento=lambda f: None):
    """{"nome:arq": {"versao", "resumo"}} da imagem toda; os arquivos sem pacote formam um grupo só."""
    pacotes = pacotes_da_imagem(raiz)
    dono, grupos = donos(raiz, pacotes), {}
    for c, d in ler_imagem(squashfs, andamento).items():
        grupos.setdefault(SEM_DONO if d[0] == "D" else dono.get(c, SEM_DONO), []).append(f"{c}\0{d}\n")
    saida = {}
    for chave in {f"{n}:{a}" for n, a in pacotes} | {SEM_DONO}:
        h = hashlib.sha256()
        for ln in sorted(grupos.get(chave, ())):
            h.update(ln.encode("utf-8", "surrogateescape"))
        nome, _, arq = chave.partition(":")
        saida[chave] = {"versao": pacotes.get((nome, arq), ""), "resumo": h.hexdigest()}
    andamento(1.0)
    return saida


def comparar(lista, imagem):
    """Diferenças, em frases curtas. Vazio = a imagem é exatamente a da lista."""
    d = []
    for k in sorted(set(lista) | set(imagem)):
        a, b = lista.get(k), imagem.get(k)
        nome = k.split(":")[0]
        if a is None:
            d.append(f"{nome}: não está na lista assinada")
        elif b is None:
            d.append(f"{nome}: falta na imagem")
        elif a["versao"] != b["versao"]:
            d.append(f"{nome}: versão {b['versao']}, a lista diz {a['versao']}")
        elif a["resumo"] != b["resumo"]:
            d.append(f"{nome}: arquivos diferentes")
    return d
