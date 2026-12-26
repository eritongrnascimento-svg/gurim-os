#!/usr/bin/python3 -I
"""Função ou classe definida duas vezes no mesmo lugar: a segunda esconde a primeira e quebra quem a usava
(foi assim que a troca de layout parou no gurim-comum 1.0.0). Uso: conferir-nomes-repetidos.py ARQUIVO_OU_PASTA..."""
import ast
import os
import sys


def arquivos(alvos):
    for a in alvos:
        if os.path.isfile(a):
            yield a
        for raiz, _d, nomes in os.walk(a):
            yield from (os.path.join(raiz, n) for n in sorted(nomes) if not {"__pycache__", ".venv", "site-packages"} & set(raiz.split(os.sep)))


def repetidos(arvore):
    for no in ast.walk(arvore):
        if not isinstance(no, (ast.Module, ast.ClassDef, ast.FunctionDef)):
            continue
        vistos = {}
        for f in no.body:
            if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                if f.decorator_list:   # property/setter e overload repetem o nome de propósito
                    continue
                if f.name in vistos:
                    yield f.name, vistos[f.name], f.lineno
                vistos[f.name] = f.lineno


ruins = lidos = 0
for c in arquivos(sys.argv[1:]):
    with open(c, "rb") as f:
        dados = f.read()
    if not (c.endswith(".py") or dados.startswith(b"#!") and b"python" in dados.split(b"\n", 1)[0]):
        continue
    lidos += 1
    for nome, a, b in repetidos(ast.parse(dados)):
        ruins += 1
        print(f"{c}: {nome} na linha {a} e de novo na {b}")
print(f"{lidos} programas, {ruins} nomes repetidos")
sys.exit(bool(ruins or not lidos))
