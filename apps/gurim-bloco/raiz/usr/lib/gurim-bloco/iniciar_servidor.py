"""Inicia o servidor do site a partir de qualquer pasta:  python iniciar_servidor.py"""
import os
import runpy
import sys

PASTA = os.path.dirname(os.path.abspath(__file__))
os.chdir(PASTA)
sys.path.insert(0, PASTA)
runpy.run_module("servidor", run_name="__main__")
