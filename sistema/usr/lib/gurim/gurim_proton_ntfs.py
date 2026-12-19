"""Gurim OS — jogos da Steam em partições NTFS (Proton) sem gambiarra.

Diagnostica cada biblioteca da Steam e cada jogo Proton instalado nela e corrige só o que
precisa. Link simbólico só quando o teste real mostra que a partição não aguenta o prefixo.

Uso pela linha de comando:
  gurim-proton-ntfs              diagnóstico (texto)
  gurim-proton-ntfs --json       diagnóstico (JSON, para o Gurim Jogos)
  gurim-proton-ntfs --corrigir   aplica as correções seguras
"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import uuid

CASA = os.path.expanduser("~")
RAIZES_STEAM = [os.path.join(CASA, p) for p in (".steam/steam", ".local/share/Steam", ".steam/debian-installation",
                                                ".var/app/com.valvesoftware.Steam/data/Steam")]
PREFIXOS_LOCAIS = os.path.join(CASA, ".local/share/gurim-jogos/compatdata")


# ------------------------------------------------------------------ leitura
def vdf_caminhos(arquivo):
    try:
        texto = open(arquivo, encoding="utf-8", errors="replace").read()
    except OSError:
        return []
    return [p.replace("\\\\", "/") for p in re.findall(r'"path"\s+"([^"]+)"', texto)]


def bibliotecas():
    vistas, saida = set(), []
    for raiz in RAIZES_STEAM:
        vdf = os.path.join(raiz, "steamapps/libraryfolders.vdf")
        for p in [raiz] + vdf_caminhos(vdf):
            apps = os.path.join(p, "steamapps")
            real = os.path.realpath(apps)
            if os.path.isdir(apps) and real not in vistas:
                vistas.add(real)
                saida.append(p)
    return saida


def montagem(caminho):
    """(fstype, opções, dispositivo, ponto) da partição que contém o caminho."""
    try:
        s = subprocess.run(["findmnt", "-n", "-o", "FSTYPE,OPTIONS,SOURCE,TARGET", "-T", caminho],
                           capture_output=True, text=True, timeout=5).stdout.split()
        return (s + ["", "", "", ""])[:4]
    except (OSError, subprocess.SubprocessError):
        return ["", "", "", ""]


def eh_ntfs(fstype):
    return fstype in ("ntfs", "ntfs3", "fuseblk")


def jogos(biblioteca):
    for acf in glob.glob(os.path.join(biblioteca, "steamapps/appmanifest_*.acf")):
        texto = open(acf, encoding="utf-8", errors="replace").read()
        appid = re.search(r'"appid"\s+"(\d+)"', texto)
        nome = re.search(r'"name"\s+"([^"]+)"', texto)
        pasta = re.search(r'"installdir"\s+"([^"]+)"', texto)
        if appid:
            yield appid.group(1), (nome.group(1) if nome else appid.group(1)), (pasta.group(1) if pasta else "")


FERRAMENTAS = re.compile(r"^(Proton|Steam Linux Runtime|SteamLinuxRuntime|Steamworks Common|Steam\.dll)", re.I)


def usa_proton(biblioteca, appid, pasta):
    if FERRAMENTAS.match(pasta or ""):
        return False
    if os.path.lexists(os.path.join(biblioteca, "steamapps/compatdata", appid)):
        return True
    alvo = os.path.join(biblioteca, "steamapps/common", pasta)
    return bool(pasta) and bool(glob.glob(os.path.join(alvo, "*.exe")) or glob.glob(os.path.join(alvo, "*/*.exe")))


# ------------------------------------------------------------------ teste real da partição
def aguenta_prefixo(pasta):
    """A partição aceita o que um prefixo do Wine precisa? (link simbólico, ':' no nome,
    maiúsculas/minúsculas distintas). Testa de verdade numa pasta temporária."""
    try:
        d = tempfile.mkdtemp(prefix=".gurim-teste-", dir=pasta)
    except OSError:
        return False, "sem permissão de escrita"
    motivo = ""
    try:
        alvo = os.path.join(d, "alvo")
        open(alvo, "w").close()
        try:
            os.symlink("alvo", os.path.join(d, "link"))
            if not os.path.islink(os.path.join(d, "link")):
                motivo = "não guarda links simbólicos"
        except OSError:
            motivo = "não cria links simbólicos"
        if not motivo:
            try:
                open(os.path.join(d, "a:b"), "w").close()
            except OSError:
                motivo = "não aceita ':' em nomes (opção windows_names)"
        if not motivo:
            open(os.path.join(d, "Caso"), "w").close()
            if os.path.exists(os.path.join(d, "caso")):
                motivo = "não diferencia maiúsculas de minúsculas"
    finally:
        shutil.rmtree(d, ignore_errors=True)
    return (not motivo), motivo


def suja(dispositivo):
    """Partição marcada como suja/hibernada pelo Windows (Inicialização Rápida)."""
    if not dispositivo.startswith("/dev/") or not shutil.which("ntfsinfo"):
        return False
    s = subprocess.run(["ntfsinfo", "-m", "-F", "/", dispositivo], capture_output=True, text=True)
    return "Volume is dirty" in s.stdout or "hibernat" in (s.stdout + s.stderr).lower()


# ------------------------------------------------------------------ diagnóstico
def diagnosticar():
    rel = {"bibliotecas": [], "problemas": 0}
    for bib in bibliotecas():
        fs, opcoes, dev, ponto = montagem(bib)
        info = {"caminho": bib, "fs": fs, "dispositivo": dev, "ponto": ponto, "avisos": [], "jogos": []}
        if eh_ntfs(fs):
            if fs == "fuseblk":
                info["avisos"].append({"id": "fuse", "texto": "Montada pelo ntfs-3g (FUSE): gasta CPU em cada "
                                       "leitura e causa travadas. Remontar com o driver do kernel (ntfs3).",
                                       "corrigivel": True})
            if "ro" in opcoes.split(","):
                info["avisos"].append({"id": "somente-leitura", "texto": "Montada só para leitura. Provável "
                                       "Inicialização Rápida do Windows: desligue-a no Windows ou use "
                                       "'Corrigir partição' (ntfsfix).", "corrigivel": True})
            elif suja(dev):
                info["avisos"].append({"id": "suja", "texto": "Partição marcada como suja pelo Windows.",
                                       "corrigivel": True})
            if not os.access(os.path.join(bib, "steamapps"), os.W_OK):
                info["avisos"].append({"id": "permissao", "texto": "Sem permissão de escrita para o seu "
                                       "usuário (montagem sem uid). Remontar resolve.", "corrigivel": True})
            ok, motivo = aguenta_prefixo(os.path.join(bib, "steamapps"))
            info["aguenta_prefixo"] = ok
            info["motivo_prefixo"] = motivo
        compat = os.path.join(bib, "steamapps/compatdata")
        for appid, nome, pasta in jogos(bib):
            if not usa_proton(bib, appid, pasta):
                continue
            p = os.path.join(compat, appid)
            j = {"appid": appid, "nome": nome, "prefixo": p, "estado": "ok", "acao": None, "texto": ""}
            if os.path.islink(p):
                destino = os.path.realpath(p)
                j["link_para"] = destino
                if not os.path.exists(destino):
                    j.update(estado="erro", acao="recriar", texto="O link do prefixo aponta para uma pasta que não existe mais.")
                elif eh_ntfs(fs) and info.get("aguenta_prefixo"):
                    j.update(estado="info", acao="desfazer-link",
                             texto="Prefixo fora do NTFS por link, mas esta partição já aguenta o prefixo: dá para trazer de volta.")
                else:
                    j.update(texto="Prefixo na home por link (necessário nesta partição).")
            elif eh_ntfs(fs) and not info.get("aguenta_prefixo", True):
                j.update(estado="erro", acao="mover",
                         texto=f"A partição {info.get('motivo_prefixo')}: o prefixo do Proton precisa ir para a home (com link).")
            info["jogos"].append(j)
        rel["problemas"] += len(info["avisos"]) + sum(1 for j in info["jogos"] if j["estado"] == "erro")
        rel["bibliotecas"].append(info)
    return rel


# ------------------------------------------------------------------ correções
def remontar(dispositivo, ponto):
    """Desmonta e monta de novo pelo udisks (que usa ntfs3 e uid do usuário no Gurim OS)."""
    if not dispositivo.startswith("/dev/"):
        return False, "dispositivo desconhecido"
    if subprocess.run(["pgrep", "-x", "steam"], capture_output=True).returncode == 0:
        return False, "feche a Steam antes de remontar"
    r = subprocess.run(["udisksctl", "unmount", "-b", dispositivo], capture_output=True, text=True)
    if r.returncode:
        return False, r.stderr.strip() or "não consegui desmontar (algum programa usa a partição?)"
    r = subprocess.run(["udisksctl", "mount", "-b", dispositivo], capture_output=True, text=True)
    return r.returncode == 0, (r.stdout or r.stderr).strip()


def ntfsfix(dispositivo):
    subprocess.run(["udisksctl", "unmount", "-b", dispositivo], capture_output=True)
    r = subprocess.run(["pkexec", "ntfsfix", "-d", dispositivo], capture_output=True, text=True)
    subprocess.run(["udisksctl", "mount", "-b", dispositivo], capture_output=True)
    return r.returncode == 0, (r.stdout + r.stderr).strip()[-300:]


def mover_prefixo(prefixo, appid):
    destino = os.path.join(PREFIXOS_LOCAIS, appid)
    os.makedirs(PREFIXOS_LOCAIS, exist_ok=True)
    if os.path.isdir(prefixo) and not os.path.islink(prefixo):
        if os.path.exists(destino):
            shutil.move(destino, destino + f".antigo-{uuid.uuid4().hex[:6]}")
        shutil.move(prefixo, destino)
    else:
        os.makedirs(destino, exist_ok=True)
        if os.path.lexists(prefixo):
            os.remove(prefixo)
    os.symlink(destino, prefixo)
    return True, f"prefixo em {destino}"


def desfazer_link(prefixo):
    destino = os.path.realpath(prefixo)
    os.remove(prefixo)
    shutil.move(destino, prefixo)
    return True, "prefixo de volta na biblioteca (sem link)"


def corrigir(rel=None):
    rel = rel or diagnosticar()
    feitos = []
    for bib in rel["bibliotecas"]:
        ids = {a["id"] for a in bib["avisos"]}
        if ids & {"somente-leitura", "suja"}:
            feitos.append(("ntfsfix", bib["dispositivo"], *ntfsfix(bib["dispositivo"])))
        if ids & {"fuse", "permissao"}:
            feitos.append(("remontar", bib["dispositivo"], *remontar(bib["dispositivo"], bib["ponto"])))
    if feitos:   # partições mudaram: refaz o diagnóstico dos prefixos
        rel = diagnosticar()
    for bib in rel["bibliotecas"]:
        for j in bib["jogos"]:
            try:
                if j["acao"] in ("mover", "recriar"):
                    feitos.append((j["acao"], j["nome"], *mover_prefixo(j["prefixo"], j["appid"])))
                elif j["acao"] == "desfazer-link":
                    feitos.append((j["acao"], j["nome"], *desfazer_link(j["prefixo"])))
            except OSError as e:
                feitos.append((j["acao"], j["nome"], False, str(e)))
    return feitos


def main(argv):
    if "--corrigir" in argv:
        for acao, alvo, ok, texto in corrigir():
            print(f"{'OK ' if ok else 'ERRO'} {acao}: {alvo} — {texto}")
        return 0
    rel = diagnosticar()
    if "--json" in argv:
        print(json.dumps(rel, ensure_ascii=False))
        return 0
    for b in rel["bibliotecas"]:
        print(f"\n{b['caminho']}  [{b['fs']} {b['dispositivo']}]")
        if eh_ntfs(b["fs"]):
            print(f"  prefixo do Proton nesta partição: {'funciona' if b.get('aguenta_prefixo') else 'não — ' + b.get('motivo_prefixo', '')}")
        for a in b["avisos"]:
            print(f"  ! {a['texto']}")
        for j in b["jogos"]:
            marca = {"ok": "✓", "info": "i", "erro": "✗"}[j["estado"]]
            print(f"  {marca} {j['nome']} ({j['appid']}){': ' + j['texto'] if j['texto'] else ''}")
    print(f"\n{rel['problemas']} problema(s). Para corrigir: gurim-proton-ntfs --corrigir")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
