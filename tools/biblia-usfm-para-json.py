#!/usr/bin/python3
"""Converte uma Bíblia em USFM (zip do eBible.org ou pasta com .usfm/.SFM) no JSON do Gurim Leitor.
Uso: python3 tools/biblia-usfm-para-json.py <zip|pasta> <saida.json> --nome "Bíblia Livre" --sigla BLIVRE --licenca "..."
Só os 66 livros (apócrifos ficam de fora); a ordem é a da Bíblia protestante."""
import argparse, json, os, sys, zipfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "apps", "gurim-leitor"))
import gurim_leitor_nucleo as N

ap = argparse.ArgumentParser()
ap.add_argument("origem"); ap.add_argument("saida")
ap.add_argument("--nome", required=True); ap.add_argument("--sigla", required=True); ap.add_argument("--licenca", required=True)
a = ap.parse_args()
textos = []
if zipfile.is_zipfile(a.origem):
    with zipfile.ZipFile(a.origem) as z:
        for n in z.namelist():
            if n.lower().endswith((".usfm", ".sfm")) and z.getinfo(n).file_size < 20_000_000:
                textos.append(z.read(n).decode("utf-8-sig", "replace"))
else:
    for n in sorted(os.listdir(a.origem)):
        if n.lower().endswith((".usfm", ".sfm")):
            textos.append(open(os.path.join(a.origem, n), encoding="utf-8-sig", errors="replace").read())
b = N.usfm_para_biblia(textos, a.nome, a.sigla, a.licenca)
if len(b["livros"]) < 66:
    print(f"aviso: só {len(b['livros'])} livros", file=sys.stderr)
os.makedirs(os.path.dirname(os.path.abspath(a.saida)), exist_ok=True)
with open(a.saida, "w", encoding="utf-8") as f:
    json.dump(b, f, ensure_ascii=False, separators=(",", ":"))
print(a.saida, len(b["livros"]), "livros", sum(len(c) for l in b["livros"] for c in l["capitulos"]), "versículos")
