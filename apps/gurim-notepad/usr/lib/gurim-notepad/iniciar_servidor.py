"""Inicia o servidor do Gurim NotePad a partir de qualquer pasta (sem entrar na do programa, que muda na atualização)."""
import os
import runpy
import sys

PASTA = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, PASTA)
runpy.run_module("servidor", run_name="__main__")
