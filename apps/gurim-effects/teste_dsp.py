"""Entrada artificial, nenhum acesso a servidores de áudio."""
from array import array
from pathlib import Path
import math,subprocess
from grafo import PADRAO,validar
lib=Path(__file__).resolve().with_name("libgurim.so")
def filtrar(x,canal,op):
    fmt=["-ar","48000","-ac",str(canal),"-f","f32le"]
    y=subprocess.check_output(["ffmpeg","-v","error",*fmt,"-i","pipe:0","-af",f"ladspa=file={lib}:plugin=gurim_{op}",*fmt,"pipe:1"],input=x.tobytes())
    return array('f',y)
x=array('f',(2*math.sin(i*.05) for i in range(48000*20)))
y=filtrar(x,1,"dynamics:controls=0.006|1|1|1|0.89125|1")
assert len(x)==len(y) and all(math.isfinite(v) and abs(v)<=.892 for v in y)
assert max(y)>.2
z=filtrar(array('f',[1,0,0,1]*1024),2,"width")
assert abs(z[0]-.9)<.0001 and abs(z[1]+.1)<.0001
for invalido in (dict(ganho=float("nan")),dict(ganhos=[0]*9),dict(motor="outro"),dict(auto="sim")):
    try:
        validar(dict(PADRAO,**invalido))
    except ValueError:
        continue
    raise AssertionError(invalido)
print("Dinâmica, teto, matriz estéreo e validação OK")
