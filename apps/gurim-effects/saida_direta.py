"""DSP no adaptador do dispositivo de saída do PipeWire."""
import json
from pathlib import Path
from gi.repository import GLib
from sessao import executar, listar

CHAVE = "audioconvert.filter-graph.71432"

def dados_saida(nome):
    return next((obj for obj in listar("sinks") if obj["name"] == nome),None)

def localizar_saida(nome):
    for obj in json.loads(executar("pw-dump")):
        props=obj.get("info",{}).get("props",{})
        if (obj.get("type")=="PipeWire:Interface:Node" and props.get("node.name")==nome
                and props.get("media.class")=="Audio/Sink" and props.get("device.id") is not None):
            return obj["id"]
    return None

def escrever(no, grafo):
    valor=json.dumps(grafo,ensure_ascii=True,separators=(",",":")) if grafo else ""
    resposta=executar("pw-cli","set-param",str(no),"Props",json.dumps({"params":[CHAVE,valor]}))
    if "Error:" in resposta or "unknown global" in resposta:
        raise ValueError("O dispositivo recusou o processamento de saída.")

class SaidaDireta:
    def __init__(self):
        self.no=None
        self.nome=None
        self.loudness=False
        self.volume=Path(GLib.get_user_runtime_dir())/"gurim-effects-volume-saida"

    def ligar(self,nome,grafo,loudness):
        no=localizar_saida(nome)
        if no is None:
            raise ValueError("A saída selecionada não é um dispositivo físico do PipeWire.")
        dados=dados_saida(nome)
        if not dados or len(dados.get("volume") or {})!=2:
            raise ValueError("O processamento de saída exige um dispositivo estéreo.")
        if "audioconvert.filter-graph.N" not in executar("pw-cli","enum-params",str(no),"PropInfo"):
            raise ValueError("O adaptador desta saída não oferece DSP interno.")
        self.nome,self.no,self.loudness=nome,no,loudness
        if loudness:
            self.volume.touch(mode=0o600,exist_ok=True)
            self.atualizar_volume(dados)
        try:
            escrever(no,grafo)
        except Exception:
            self.parar()
            raise

    def atualizar_volume(self,dados=None):
        if not self.loudness or not self.nome:
            return
        dados=dados or dados_saida(self.nome)
        volumes=(dados or {}).get("volume") or {}
        if volumes:
            nivel=round(100*min(1,max(v["value"] for v in volumes.values())/65536))
            with self.volume.open("r+b",buffering=0) as arquivo:
                arquivo.write(bytes((nivel,)))

    def parar(self):
        no,nome=self.no,self.nome
        self.no=self.nome=None
        self.loudness=False
        if no is not None and localizar_saida(nome)==no:
            escrever(no,None)
