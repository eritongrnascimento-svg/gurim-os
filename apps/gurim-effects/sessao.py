"""Cliente privado para os filtros. Não altera dispositivos padrão."""
import json, os, subprocess, tempfile, time
from pathlib import Path
from collections import Counter

def executar(*args):
    r=subprocess.run(args,capture_output=True,text=True,timeout=3)
    if r.returncode:
        raise ValueError(r.stderr.strip()[:180] or "Serviço de áudio indisponível.")
    return r.stdout

def listar(tipo):
    return json.loads(executar("pactl","--format=json","list",tipo))

PORTAS = {
    "analog-input-front-mic": "Microfone frontal",
    "analog-input-rear-mic": "Microfone traseiro",
    "analog-input-mic": "Microfone",
    "analog-input-linein": "Entrada de linha",
    "analog-output-lineout": "Saída de linha",
    "analog-output-headphones": "Fones de ouvido",
    "analog-output-speaker": "Alto-falantes",
}

def texto_valido(*valores):
    for valor in valores:
        if isinstance(valor, str) and valor.strip().casefold() not in ("", "(null)", "null", "(none)", "n/a"):
            return valor.strip()
    return ""

def rotulo_dispositivo(dispositivo):
    props = dispositivo.get("properties") or {}
    nome = dispositivo["name"]
    ativo = dispositivo.get("active_port")
    portas = dispositivo.get("ports") or []
    porta = next((p for p in portas if p.get("name") == ativo), {})
    conexao = texto_valido(porta.get("description"), PORTAS.get(ativo))
    if not conexao and isinstance(ativo, str) and ativo.startswith("hdmi-output-"):
        conexao = "HDMI / DisplayPort"
    rotulo = texto_valido(dispositivo.get("description"), props.get("node.description"),
                         props.get("device.description"), props.get("alsa.mixer_name"),
                         props.get("node.nick"), props.get("device.product.name"),
                         props.get("alsa.card_name"))
    if conexao and (not rotulo or rotulo.casefold() == conexao.casefold()):
        return conexao
    if conexao and conexao.casefold() not in rotulo.casefold():
        return f"{rotulo} · {conexao}"
    return rotulo or nome

def dispositivos(tipo):
    itens = {}
    for dispositivo in listar(tipo):
        nome = texto_valido(dispositivo.get("name"))
        if nome and not nome.startswith("gurim.effects.") and not nome.endswith(".monitor") and nome != "jamesdsp_sink":
            itens[nome] = rotulo_dispositivo(dispositivo)
    contagem = Counter(itens.values())
    return [(nome, f"{rotulo} ({nome})" if contagem[rotulo] > 1 else rotulo)
            for nome, rotulo in itens.items()]

def saida_padrao():
    return executar("pactl","get-default-sink").strip()

def definir_saida_padrao(nome):
    if nome not in dict(dispositivos("sinks")):
        raise ValueError("A saída selecionada não está mais disponível.")
    executar("pactl","set-default-sink",nome)

def ajustar(tipo,indice,valor,volume=False):
    cmd="set-"+tipo+"-volume" if volume else "move-"+tipo
    if tipo not in ("sink-input","source-output") or not str(indice).isdigit():
        raise ValueError("Fluxo inválido")
    executar("pactl",cmd,str(indice),str(valor))

class Sessao:
    def __init__(self):
        self.proc=None
        self.tmp=None
        self.ultimo=None
        self.escuta=None

    def iniciar(self,dados,volume_mic=100):
        self.parar()
        self.tmp=tempfile.TemporaryDirectory(prefix="gurim-")
        pasta=Path(self.tmp.name)
        (pasta/"gurim.conf").write_text(dados)
        self.log=pasta/"log"
        self.controle_mic=pasta/"volume-mic"
        self.controle_mic.write_bytes(bytes((volume_mic,)))
        env=dict(os.environ,PIPEWIRE_CONFIG_DIR=str(pasta),GURIM_VOLUME_MIC=str(self.controle_mic))
        cliente=Path(__file__).resolve().with_name("gurim-pipewire")
        try:
            with self.log.open("w") as f:
                self.proc=subprocess.Popen([str(cliente),"gurim.conf"],env=env,stderr=f,stdout=f)
        except OSError:
            self.parar()
            raise

    def volume_mic(self,volume):
        if self.proc and self.proc.poll() is None:
            with self.controle_mic.open("r+b",buffering=0) as arquivo:
                arquivo.write(bytes((volume,)))

    def ouvir(self,destino):
        if self.escuta:
            self.encerrar(self.escuta)
            self.escuta=None
        elif self.proc and self.proc.poll() is None:
            self.escuta=subprocess.Popen(["pw-loopback", "-C", "gurim.effects.mic", "-P", destino,
                "-i", "{ node.name = gurim.effects.escuta.in node.dont-fallback = true node.dont-move = true }",
                "-o", "{ node.name = gurim.effects.escuta.out node.dont-fallback = true node.dont-move = true }"])

    @staticmethod
    def encerrar(p):
        if p and p.poll() is None:
            p.terminate()
            try:
                p.wait(timeout=2)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()

    def parar(self):
        self.encerrar(self.escuta)
        self.encerrar(self.proc)
        self.escuta=self.proc=self.ultimo=None
        if self.tmp:
            self.tmp.cleanup()
            self.tmp=None

    def cpu(self):
        if not self.proc or self.proc.poll() is not None:
            return 0
        campos=Path(f"/proc/{self.proc.pid}/stat").read_text().split()
        t=time.monotonic()
        carga=(int(campos[13])+int(campos[14]))/os.sysconf("SC_CLK_TCK")
        antigo=self.ultimo
        self.ultimo=(t,carga)
        return 100*(carga-antigo[1])/(t-antigo[0]) if antigo else 0
