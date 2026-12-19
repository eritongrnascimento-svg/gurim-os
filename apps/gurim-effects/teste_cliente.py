import os
if os.environ.get("GURIM_TESTE_PRIVADO")!="1" or not os.getenv("PIPEWIRE_RUNTIME_DIR"):
    raise SystemExit("Use somente o servidor de teste privado.")
from sessao import Sessao,executar
from grafo import *
import time
s=Sessao()
try:
    for m in ("Sem IA","RNNoise","DeepFilterNet","Eco"):
        if m in PLUGINS:
            try: localizar(m)
            except ValueError: print(m,"ausente"); continue
        d=dict(PADRAO,espacial=True,motor=m if m!="Eco" else "Sem IA",eco=m=="Eco",ganhos=[1]*31,rede=60)
        s.iniciar(projeto(d,"teste.entrada","teste.saida"))
        time.sleep(.6)
        print(m,s.log.read_text()[:600])
        assert s.proc.poll() is None
        dump=executar("pw-dump")
        assert '"node.name": "gurim.effects.mic"' in dump and '"node.name": "gurim.effects.eq"' in dump
        s.parar()
        time.sleep(.1)
        assert 'gurim.effects.mic' not in executar("pw-dump")
finally:
    s.parar()
