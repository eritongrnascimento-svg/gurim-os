"""Compara o DeepFilterNet direto (18 dB) e o gurim_deep_voz com fala gerada e ruído conhecido."""
from array import array
import ctypes as c
from pathlib import Path
import math
import random
import subprocess
import time

HZ = 48000
RAIZ = Path(__file__).resolve().parent
FFMPEG = ["ffmpeg", "-nostdin", "-v", "error"]
PCM = ["-f", "f32le", "-ar", str(HZ), "-ac", "1"]

def voz(texto, sintetizador):
    dados = subprocess.check_output(FFMPEG + ["-f","lavfi","-i",f"flite=text={texto}:voice={sintetizador}",
                                              *PCM,"pipe:1"],timeout=8)
    return array("f",dados)

def db(p):
    return 10*math.log10(max(1e-16,p))

def potencia(amostras):
    return sum(x*x for x in amostras)/len(amostras)

def gravacao(nivel_ruido, teclado):
    partes=[(voz("Please listen to the quiet first and last words.", "slt"),.25),
            (voz("Testing softer speech with a fan in the room.", "awb"),.095)]
    limpa=array("f",[0.])*HZ
    intervalos=[]
    pausas=[(0,HZ)]
    for amostras,pico in partes:
        normalizar=pico/max(map(abs,amostras))
        inicio=len(limpa)
        limpa.extend(v*normalizar for v in amostras)
        intervalos.append((inicio,len(limpa)))
        pausas.append((len(limpa),len(limpa)+HZ))
        limpa.extend([0.]*HZ)
    r=random.Random(622)
    ventilador=0.
    ruido=array("f")
    for i in range(len(limpa)):
        branco=r.uniform(-1,1)
        ventilador=.94*ventilador+.06*branco
        delta=i%(HZ//3)
        tecla=.04*math.exp(-delta/180)*branco if teclado else 0
        ruido.append(nivel_ruido*(.52*branco+2.8*ventilador+.16*math.sin(math.tau*125*i/HZ))+tecla)
    entrada=array("f",(x+y for x,y in zip(limpa,ruido)))
    return limpa,entrada,intervalos,pausas

class Descriptor(c.Structure):
    pass

FloatPtr=c.POINTER(c.c_float)
Instanciar=c.CFUNCTYPE(c.c_void_p,c.POINTER(Descriptor),c.c_ulong)
Conectar=c.CFUNCTYPE(None,c.c_void_p,c.c_ulong,FloatPtr)
Ciclo=c.CFUNCTYPE(None,c.c_void_p)
Rodar=c.CFUNCTYPE(None,c.c_void_p,c.c_ulong)
Descriptor._fields_=[
    ("id",c.c_ulong),("rotulo",c.c_char_p),("flags",c.c_int),
    ("nome",c.c_char_p),("autor",c.c_char_p),("licenca",c.c_char_p),
    ("total",c.c_ulong),("tipos",c.c_void_p),("nomes",c.c_void_p),("limites",c.c_void_p),("dados",c.c_void_p),
    ("novo",Instanciar),("conectar",Conectar),("ativar",Ciclo),("rodar",Rodar),
    ("somar",c.c_void_p),("ganho",c.c_void_p),("parar",Ciclo),("liberar",Ciclo)
]

def processar(x, adaptativo):
    biblioteca=c.CDLL(str(RAIZ/"libgurim.so" if adaptativo else RAIZ/"ladspa"/"libdeep_filter_ladspa.so"))
    obter=biblioteca.ladspa_descriptor
    obter.argtypes=[c.c_ulong]
    obter.restype=c.POINTER(Descriptor)
    rotulo=b"gurim_deep_voz" if adaptativo else b"deep_filter_mono"
    ptr=next(p for i in range(16) if (p:=obter(i)) and p.contents.rotulo==rotulo)
    d=ptr.contents
    instancia=d.novo(ptr,HZ)
    assert instancia
    tamanho=480
    entrada=(c.c_float*tamanho)()
    saida=(c.c_float*tamanho)()
    d.conectar(instancia,0,entrada)
    d.conectar(instancia,1,saida)
    controles=[c.c_float(v) for v in ((100,-10,30,20,2,0,1) if adaptativo else (18,-15,35,35,0,0))]
    for i,ctrl in enumerate(controles,2):
        d.conectar(instancia,i,c.pointer(ctrl))
    if d.ativar:
        d.ativar(instancia)
    y=array("f")
    t=time.monotonic()
    try:
        for i in range(0,len(x),tamanho):
            bloco=x[i:i+tamanho]
            q=len(bloco)
            entrada[:q]=bloco
            d.rodar(instancia,q)
            y.extend(saida[:q])
            # Submissão regular por quadro, com folga contra a rajada criada por pipes.
            time.sleep(.003)
    finally:
        if d.parar:
            d.parar(instancia)
        d.liberar(instancia)
    assert len(x)==len(y) and all(math.isfinite(v) for v in y)
    return y,time.monotonic()-t

def atraso(limpa,tratada,trecho):
    a,b=trecho
    ativos=range(a,b,83)
    return max(range(0,7201,4),key=lambda d:sum(limpa[i]*tratada[i+d] for i in ativos
                                                  if i+d<len(tratada)))

def indices(inicio,fim,atraso):
    return slice(inicio+atraso,fim+atraso)

def metricas(limpa,entrada,tratada,partes,pausas,latencia):
    ruido_entrada=[]
    ruido_saida=[]
    respeito=[]
    for inicio,fim in pausas:
        a,b=inicio+HZ//3,min(fim-HZ//5,len(limpa)-latencia)
        ruido_entrada.extend(entrada[a:b])
        ruido_saida.extend(tratada[indices(a,b,latencia)])
    for inicio,fim in partes:
        objetivo=limpa[inicio:fim]
        atraso_local=atraso(limpa,tratada,(inicio,fim))
        obtido=tratada[indices(inicio,fim,atraso_local)]
        referencia=sum(v*v for v in objetivo)
        proj=sum(x*y for x,y in zip(objetivo,obtido))/referencia
        erro=sum((y-proj*x)**2 for x,y in zip(objetivo,obtido))
        respeito.append((round(db(proj*proj),2),round(db((proj*proj*referencia)/max(1e-16,erro)),2)))
    return round(db(potencia(ruido_saida)/potencia(ruido_entrada)),2),respeito

for nome,nivel,teclado in (("Ventilador",.025,False),("Ventilador e teclado",.043,True)):
    limpa,entrada,partes,pausas=gravacao(nivel,teclado)
    print(nome,flush=True)
    medidas=[]
    for adaptativo in (False,True):
        y,t=processar(entrada,adaptativo)
        d=atraso(limpa,y,partes[0])
        ruido,fala=metricas(limpa,entrada,y,partes,pausas,d)
        medidas.append((ruido,fala,d))
        print("Gurim Voz" if adaptativo else "Anterior","ruído",ruido,"voz normal/baixa (ganho e SI-SDR)",fala,
              "atraso",round(1000*d/HZ,2),"ms","tempo",round(t,2),"s",flush=True)
    base,adaptado=medidas
    assert adaptado[0] < -7
    assert adaptado[1][0][0]>-10 and adaptado[1][1][0]>-12
