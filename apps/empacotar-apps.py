#!/usr/bin/env python3
"""Gera os .deb do Bloco de Notas, da Captura e da Câmera só com o que está publicado aqui.

As bibliotecas Python vêm do PyPI, na versão e com o SHA-256 de bibliotecas.lock. Sem root.
Rodar duas vezes gera arquivos idênticos.   Uso: empacotar-apps.py SAIDA [gurim-bloco gurim-captura gurim-camera]
"""
import email.utils, gzip, hashlib, io, json, os, re, shutil, subprocess, sys, tempfile, urllib.request, zipfile
from pathlib import Path
AQUI = Path(__file__).resolve().parent


def epoca(app):
    """A data do pacote é a da primeira entrada do changelog."""
    quando = re.search(r"(?m)^ -- .+>  (.+)$", (app / "changelog").read_text())[1]
    return str(int(email.utils.parsedate_to_datetime(quando).timestamp()))
PY = "python3.14"


def biblioteca(linha):
    """Devolve (nome, conteúdo do .whl) do arquivo do PyPI que tem o SHA-256 pedido."""
    nome, versao, sha = re.fullmatch(r"([\w.-]+)==([\w.]+) --hash=sha256:([0-9a-f]{64})", linha).groups()
    with urllib.request.urlopen(f"https://pypi.org/pypi/{nome}/{versao}/json", timeout=30) as r:
        url = next(u["url"] for u in json.load(r)["urls"] if u["digests"]["sha256"] == sha)
    with urllib.request.urlopen(url, timeout=120) as r:
        dados = r.read()
    if hashlib.sha256(dados).hexdigest() != sha:
        raise SystemExit(f"{nome}: SHA-256 não confere")
    return nome, dados


def ambiente(app, lib):
    venv = lib / ".venv"
    pacotes = venv / "lib" / PY / "site-packages"
    pacotes.mkdir(parents=True)
    (venv / "bin").mkdir()
    for nome, alvo in (("python", f"/usr/bin/{PY}"), ("python3", "python"), (PY, "python")):
        (venv / "bin" / nome).symlink_to(alvo)
    shutil.copyfile(app / "pyvenv.cfg", venv / "pyvenv.cfg")
    for linha in (app / "bibliotecas.lock").read_text().split("\n"):
        if not linha.strip():
            continue
        nome, dados = biblioteca(linha.strip())
        with zipfile.ZipFile(io.BytesIO(dados)) as z:
            for i in z.infolist():
                if ".data/" in i.filename:
                    continue                    # só scripts de linha de comando, que os apps não usam
                if i.filename.startswith("/") or ".." in Path(i.filename).parts:
                    raise SystemExit(f"{nome}: caminho inválido {i.filename}")
                z.extract(i, pacotes)
        print("  ", linha.split(" ")[0])
    for so in pacotes.rglob("*.so"):            # sem os dados de depuração, que não são usados
        subprocess.run(["strip", "--strip-unneeded", str(so)], check=True)


def empacotar(nome, saida):
    app = AQUI / nome
    data = epoca(app)
    with tempfile.TemporaryDirectory() as t:
        r = Path(t) / "r"
        shutil.copytree(app / "raiz", r, symlinks=True)
        shutil.copytree(app / "DEBIAN", r / "DEBIAN")
        if (app / "bibliotecas.lock").exists():
            ambiente(app, r / "usr/lib" / nome)
        if (app / "motor/compilar.sh").exists():   # programa compilado do código fixado no próprio roteiro
            subprocess.run(["bash", str(app / "motor/compilar.sh"), str(r / "usr/lib" / nome / "motor")], check=True)
        doc = r / "usr/share/doc" / nome
        (doc / "changelog.gz").write_bytes(gzip.compress((app / "changelog").read_bytes(), 9, mtime=0))
        control = r / "DEBIAN/control"
        campos = dict(re.findall(r"(?m)^(Version|Architecture): (.+)$", control.read_text()))
        for p in r.rglob("*"):
            if p.is_symlink():
                continue
            controle = p.parent == r / "DEBIAN"
            executa = p.is_dir() or (p.name in ("postinst", "prerm", "postrm", "preinst") if controle
                                     else p.suffix != ".so" and p.stat().st_mode & 0o100)      # como na fonte
            p.chmod(0o755 if executa else 0o644)
        r.chmod(0o755)
        arqs = sorted(p for p in r.rglob("*") if p.is_file() and not p.is_symlink() and r / "DEBIAN" not in p.parents)
        fora = set((r / "DEBIAN/conffiles").read_text().split()) if (r / "DEBIAN/conffiles").exists() else set()
        (r / "DEBIAN/md5sums").write_text("".join(
            f"{hashlib.md5(p.read_bytes()).hexdigest()}  {p.relative_to(r)}\n" for p in arqs if f"/{p.relative_to(r)}" not in fora))
        (r / "DEBIAN/md5sums").chmod(0o644)
        tamanho = sum(-(-p.stat().st_size // 1024) for p in arqs)
        control.write_text(control.read_text().replace(
            f"Architecture: {campos['Architecture']}\n", f"Architecture: {campos['Architecture']}\nInstalled-Size: {tamanho}\n"))
        for p in [r, *r.rglob("*")]:             # datas fixas: a hora do clone não muda o pacote
            os.utime(p, (int(data), int(data)), follow_symlinks=False)
        deb = Path(saida) / f"{nome}_{campos['Version']}_{campos['Architecture']}.deb"
        subprocess.run(["dpkg-deb", "--root-owner-group", "-Zxz", "--build", str(r), str(deb)], check=True,
                       stdout=subprocess.DEVNULL, env={**os.environ, "SOURCE_DATE_EPOCH": data})
        print(deb.name, hashlib.sha256(deb.read_bytes()).hexdigest())


if __name__ == "__main__":
    os.umask(0o022)
    os.makedirs(sys.argv[1], exist_ok=True)
    for app in sys.argv[2:] or ["gurim-bloco", "gurim-captura", "gurim-camera"]:
        empacotar(app, sys.argv[1])
