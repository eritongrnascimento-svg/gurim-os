"""Mantém os níveis escolhidos no dispositivo físico durante a sessão."""
import json
import os
import re
import subprocess
import time
from gi.repository import GLib
from sessao import Sessao, executar, listar

ERROS = (OSError, ValueError, subprocess.TimeoutExpired)
MUDOU_FONTE = re.compile(rb" on source #(\d+)")

def canais(obj):
    return tuple(c["value"] for c in (obj.get("volume") or {}).values())

def definir(nome, niveis):
    executar("pactl", "set-source-volume", nome, *(str(v) for v in niveis))

class TravaFisica:
    def __init__(self, pasta, avisar):
        self.arquivo = pasta / "volume-fisico.json"
        self.avisar = avisar
        self.guardados = {}
        self.proc = None
        self.timer = None
        self.proxima = 0
        self.resto = b""
        try:
            dados = json.loads(self.arquivo.read_text())
            self.guardados = {
                nome: tuple(v) for nome, v in dados.items()
                if isinstance(v,list) and v and all(type(n) is int and 0 <= n <= 65536 for n in v)
                and not nome.startswith("gurim.effects.") and not nome.endswith(".monitor")
            }
        except (OSError, ValueError, AttributeError):
            pass

    def gravar(self):
        self.arquivo.parent.mkdir(parents=True, exist_ok=True)
        temporario = self.arquivo.with_suffix(".tmp")
        temporario.write_text(json.dumps(self.guardados))
        temporario.replace(self.arquivo)

    def travar(self, nome, percentual):
        obj = next((o for o in listar("sources") if o["name"] == nome), None)
        if not obj or nome.startswith("gurim.effects.") or nome.endswith(".monitor"):
            raise ValueError("Selecione um microfone físico conectado.")
        atuais = canais(obj)
        if not atuais:
            raise ValueError("O dispositivo não oferece controle de volume.")
        valores = (round(percentual * 65536 / 100),) * len(atuais)
        definir(nome, valores)
        self.guardados[nome] = valores
        self.gravar()
        self.iniciar()

    def liberar(self, nome):
        self.guardados.pop(nome, None)
        self.gravar()
        if not self.guardados:
            self.parar()

    def iniciar(self):
        if self.guardados and self.timer is None:
            self.timer = GLib.timeout_add(120, self.verificar)

    def verificar(self):
        agora = time.monotonic()
        try:
            if (not self.proc or self.proc.poll() is not None) and agora >= self.proxima:
                self.fechar_processo()
                self.proc = subprocess.Popen(["pactl", "subscribe"], stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL, env=dict(os.environ, LC_ALL="C"))
                os.set_blocking(self.proc.stdout.fileno(), False)
            bruto = self.proc.stdout.read(65536) if self.proc else None
            partes = (self.resto + (bruto or b"")).split(b"\n")
            self.resto = partes.pop()
            ids = {int(m.group(1)) for linha in partes if (m := MUDOU_FONTE.search(linha))}
            rever_todos = agora >= self.proxima
            if rever_todos or ids:
                if rever_todos:
                    self.proxima = agora + 4
                for obj in listar("sources"):
                    niveis = self.guardados.get(obj["name"])
                    if niveis is None or (not rever_todos and obj["index"] not in ids):
                        continue
                    atuais = canais(obj)
                    if atuais and niveis != atuais and len(niveis) == len(atuais):
                        definir(obj["name"], niveis)
        except ERROS:
            if agora >= self.proxima:
                self.proxima = agora + 4
        return True

    def fechar_processo(self):
        if self.proc:
            Sessao.encerrar(self.proc)
            self.proc.stdout.close()
            self.proc = None
        self.resto = b""

    def parar(self):
        if self.timer is not None:
            GLib.source_remove(self.timer)
            self.timer = None
        self.fechar_processo()
