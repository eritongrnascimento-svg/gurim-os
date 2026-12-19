"""Controle ALSA Auto-Mute da placa associada à saída do PipeWire."""
from dataclasses import dataclass
import os
import re
import subprocess

from sessao import listar

CONTROLE = "Auto-Mute Mode"
DESLIGADO = "Disabled"
CARTAO_ALSA = ("api.alsa.pcm.card", "api.alsa.card", "alsa.card")

@dataclass(frozen=True)
class AutoMute:
    placa: str
    atual: str
    modos: tuple[str, ...]

    @property
    def ativo(self):
        return self.atual != DESLIGADO

def amixer(placa,acao,*valores):
    processo=subprocess.run(["amixer","-c",placa,acao,CONTROLE,*valores],
                            capture_output=True,text=True,timeout=2,env=dict(os.environ,LC_ALL="C"))
    if processo.returncode:
        erro=processo.stderr.strip()
        if acao=="sget" and "Unable to find simple control" in erro:
            return ""
        raise ValueError(erro or "O mixer ALSA não aceitou o ajuste.")
    return processo.stdout

def placa_da_saida(nome):
    if not nome:
        return None
    for saida in listar("sinks"):
        if saida["name"]!=nome:
            continue
        propriedades=saida.get("properties") or {}
        api=propriedades.get("device.api")
        if api!="alsa" and not (api is None and propriedades.get("api.alsa.path")):
            return None
        for chave in CARTAO_ALSA:
            valor=str(propriedades.get(chave,""))
            if re.fullmatch(r"[0-9]+",valor):
                return valor
    return None

def ler_auto_mute(nome):
    placa=placa_da_saida(nome)
    if placa is None:
        return None
    texto=amixer(placa,"sget")
    itens=re.search(r"^\s*Items:\s*(.*)$",texto,re.MULTILINE)
    atuais=re.findall(r"^\s*Item[0-9]+:\s*'([^']+)'",texto,re.MULTILINE)
    modos=tuple(re.findall(r"'([^']+)'",itens.group(1))) if itens else ()
    if (len(set(atuais))!=1 or DESLIGADO not in modos or len(modos)<2
            or atuais[0] not in modos):
        return None
    return AutoMute(placa,atuais[0],modos)

def configurar_auto_mute(nome,ativo,preferido=None):
    anterior=ler_auto_mute(nome)
    if anterior is None:
        raise ValueError("A saída selecionada não expõe Auto-Mute.")
    if anterior.ativo==ativo:
        return anterior
    habilitados=[m for m in anterior.modos if m!=DESLIGADO]
    destino=DESLIGADO
    if ativo:
        destino=next(m for m in (preferido,"Enabled",*habilitados) if m in habilitados)
    amixer(anterior.placa,"sset",destino)
    atual=ler_auto_mute(nome)
    if atual is None or atual.placa!=anterior.placa or atual.atual!=destino:
        raise ValueError("Não foi possível confirmar o Auto-Mute no mixer.")
    return atual
