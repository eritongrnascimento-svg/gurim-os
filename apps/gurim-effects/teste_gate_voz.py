from array import array
from pathlib import Path
import math
import subprocess
from grafo import PADRAO,projeto,validar

LADSPA=f"ladspa=file={Path(__file__).resolve().with_name('libgurim.so')}:plugin="
FFMPEG=["ffmpeg","-nostdin","-v","error"]
PCM=["-f","f32le","-ar","48000","-ac","1"]
GATE=LADSPA+"gurim_noise_gate:controls=-50|30"
DEESSER=LADSPA+"gurim_deesser_voz"

def filtrar(a,filtros):
    return array("f",subprocess.check_output(FFMPEG+[*PCM,"-i","pipe:0","-af",filtros,*PCM,"pipe:1"],input=a.tobytes()))

def db(a):
    return 10*math.log10(max(1e-20,sum(v*v for v in a)/len(a)))

hz=48000
sinal=array("f",(.0009*math.sin(math.tau*500*i/hz)+(.015*math.sin(math.tau*310*i/hz) if hz<=i<hz*1.6 else 0) for i in range(hz*3)))
y=filtrar(sinal,GATE)
assert len(y)==len(sinal)
a,b=hz//2,3*hz//4
pausas=db(y[a:b])-db(sinal[a:b])
a,b=hz+480,int(hz*1.5)
fala=db(y[a+192:b+192])-db(sinal[a:b])
a,b=hz,hz+480
inicio=db(y[a+192:b+192])-db(sinal[a:b])
assert pausas<=-28 and abs(fala)<.25 and abs(inicio)<1.5
agudo=array("f",(.06*math.sin(math.tau*7500*i/hz) for i in range(hz)))
grave=array("f",(.06*math.sin(math.tau*400*i/hz) for i in range(hz)))
reducao_agudo=db(filtrar(agudo,DEESSER)[hz//2:])-db(agudo[hz//2:])
alteracao_grave=db(filtrar(grave,DEESSER)[hz//2:])-db(grave[hz//2:])
assert reducao_agudo < -4 and abs(alteracao_grave)<.1
cfg=projeto(dict(PADRAO,gate=True,sibilo=True,motor="Sem IA"))
assert "gurim_noise_gate" in cfg and "gurim_deesser_voz" in cfg and "rnnoise" not in cfg
antigo={k:v for k,v in PADRAO.items() if k not in ("gate_limiar","gate_reducao","chiado_forte")}
assert validar(antigo)==PADRAO
silencio=filtrar(sinal,GATE.replace("-50|30","-50|80"))
assert all(v==0 for v in silencio[hz//2:hz*3//4])
assert all(v==0 for v in silencio[hz*5//2:])
print(f"Pausas {pausas:.1f} dB | voz fraca {fala:+.2f} dB | início {inicio:+.2f} dB | agudos {reducao_agudo:.1f} dB")

zumbido=LADSPA+"gurim_zumbido:controls=60"
# rede com frequência um pouco fora, como a real, e múltiplos altos
rede=array("f",(.08*math.sin(math.tau*60.02*i/hz)+.01*math.sin(math.tau*120.04*i/hz+1)+.004*math.sin(math.tau*1140.38*i/hz) for i in range(hz*6)))
limpo=filtrar(rede,zumbido)
rejeicao=db(limpo[hz*3:])-db(rede[hz*3:])
# uma palavra de 120 Hz no meio: a voz passa inteira e o filtro não fica apitando depois dela
palavra=array("f",(.1*math.sin(math.tau*120*i/hz) if hz*4<=i<hz*4.5 else 0 for i in range(hz*6)))
tudo=filtrar(array("f",(a+b for a,b in zip(rede,palavra))),zumbido)
fala=db(tudo[int(hz*4.05):int(hz*4.45)])-db(palavra[int(hz*4.05):int(hz*4.45)])
cauda=db(tudo[int(hz*4.52):int(hz*4.7)])-db(palavra[int(hz*4.05):int(hz*4.45)])
assert rejeicao<-35 and abs(fala)<1 and cauda<-35
print(f"Zumbido: {rejeicao:.1f} dB; palavra em 120 Hz: {fala:+.2f} dB; depois dela: {cauda:.1f} dB.")
