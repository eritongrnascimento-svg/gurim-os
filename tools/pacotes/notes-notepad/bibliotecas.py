"""Copia do ambiente do Bloco 0.2.6 publicado só as bibliotecas que o NotePad usa (fastapi e uvicorn[standard])."""
import re, shutil, sys
from importlib.metadata import distributions
from pathlib import Path
origem, destino = map(Path, sys.argv[1:])
sys.path.insert(0, str(origem))
from packaging.requirements import Requirement
canon = lambda n: re.sub(r"[-_.]+", "-", n).lower()
d = {canon(x.metadata["Name"]): x for x in distributions(path=[str(origem)])}
quer, fila = set(), [("fastapi", ()), ("uvicorn", ("standard",))]
while fila:
    n, extras = fila.pop()
    n = canon(n)
    if (n, extras) in quer: continue
    if n not in d: raise SystemExit(f"falta a biblioteca {n}")
    quer.add((n, extras))
    for r in map(Requirement, d[n].requires or []):
        if r.marker is None or any(r.marker.evaluate({"extra": e}) for e in (*extras, "")):
            fila.append((r.name, tuple(sorted(r.extras))))
nomes = {n for n, _ in quer}
for n in sorted(nomes):
    for f in d[n].files:
        a = origem / f
        if ".." in f.parts or "__pycache__" in f.parts or not a.is_file(): continue
        (destino / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(a, destino / f)
print("ficam:", *(f"{n} {d[n].version}" for n in sorted(nomes)))
print("saem:", *sorted(set(d) - nomes))
