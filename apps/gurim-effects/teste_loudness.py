from array import array
from pathlib import Path
import math,os,subprocess,tempfile

fs=48000
lib=Path(__file__).resolve().with_name("libgurim.so")
def medir(hz,nivel,volume):
    with tempfile.NamedTemporaryFile() as controle:
        controle.write(bytes([volume]))
        controle.flush()
        x=array("f")
        for i in range(fs*2):
            v=nivel*math.sin(math.tau*hz*i/fs)
            x.extend((v,.75*v))
        cmd=["ffmpeg","-nostdin","-v","error","-f","f32le","-ar",str(fs),"-ac","2","-i","pipe:0",
             "-af",f"ladspa=file={lib}:plugin=gurim_loudness","-f","f32le","pipe:1"]
        y=array("f",subprocess.check_output(cmd,input=x.tobytes(),env=dict(os.environ,GURIM_VOLUME_SAIDA=controle.name)))
    assert len(y)==len(x)
    assert all(math.isfinite(a) for a in y)
    def amplitude(amostras):
        return math.sqrt(sum(v*v for v in amostras)/len(amostras))
    esquerda=y[-fs::2]
    direta=x[-fs::2]
    return round(20*math.log10(amplitude(esquerda)/amplitude(direta)),2),max(map(abs,y))
baixo,voz,agudo,forte=[medir(f,a,v) for f,a,v in ((65,.025,25),(2200,.025,25),(10000,.025,25),(1000,.96,90))]
assert baixo[0]>2.5 and voz[0]>2.0
assert agudo[0]<1.0
assert forte[0]<-3.0 and forte[1]<=.892
assert medir(65,.1,20)[0]>medir(65,.1,100)[0]+1
print("Graves, presença, agudos, compressão:", baixo,voz,agudo,forte)
