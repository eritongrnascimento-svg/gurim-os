import array, math, random, subprocess, tempfile, wave
from pathlib import Path
from motor import PERFIS, arquivo, cadeia

rng = random.Random(5)
def rms(a):
    return 10*math.log10(max(1e-15,sum(x*x for x in a)/len(a)))
with tempfile.TemporaryDirectory() as pasta:
    for canais in (1,2):
        sinal = array.array("f")
        for i in range(96000):
            v = rng.uniform(-.01,.01)
            if i >= 48000:
                v += .94*math.sin(2*math.pi*220*i/48000)
            sinal.extend([v]*canais)
        origem = Path(pasta)/"origem.wav"
        with wave.open(str(origem),"wb") as w:
            w.setparams((canais,2,48000,0,"NONE","NONE"))
            w.writeframes(array.array("h",(int(x*32767) for x in sinal)).tobytes())
        for nome,dados in PERFIS.items():
            destino = Path(pasta)/"saida.wav"
            subprocess.run(arquivo(origem,destino,cadeia(nome,*dados[1:])),check=True)
            assert destino.stat().st_size > 95000*canais*3
            raw = subprocess.check_output(["/usr/bin/python3","motor.py",nome,"--canais",str(canais)],input=sinal.tobytes())
            saida = array.array("f",raw)
            assert len(saida)==len(sinal),len(saida)
            pico = max(map(abs,saida))
            assert .1 < pico <= .892
            faixa = slice(20000*canais,44000*canais)
            delta = rms(saida[faixa])-rms(sinal[faixa])
            print(nome,canais,round(20*math.log10(pico),2),"dBFS",round(delta,1),"dB de variação no fundo")
            if nome == "Gurim Live":
                assert delta < -3
