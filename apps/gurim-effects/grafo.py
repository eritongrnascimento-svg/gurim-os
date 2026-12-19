"""Cadeias de áudio do Gurim Effects, sem inicialização automática."""
import json
import os
from pathlib import Path

BANDAS = (31,63,125,250,500,1000,2000,4000,8000,16000)
CURVAS = {
    "Neutro": (0,)*10,
    "Graves suaves": (2,3,2,1,0,0,0,0,0,0),
    "Diálogos": (-3,-2,-1,0,0,1,3,2,0,-1),
    "Menos agudos": (0,0,0,0,0,0,-1,-2,-3,-4),
}
PLUGINS = {
    "RNNoise": ("librnnoise_ladspa", "noise_suppressor_mono", "Input", "Output",
                {"VAD Threshold (%)":0, "Retroactive VAD Grace (ms)":0}),
    "DeepFilterNet": ("libdeep_filter_ladspa","deep_filter_mono","Audio In","Audio Out",
                      {"Attenuation Limit (dB)":18, "Min Processing Buffer (frames)":2}),
}

MOTORES = {"Sem IA": (), "RNNoise": ("RNNoise",), "DeepFilterNet": ("DeepFilterNet",),
           "RNNoise + DeepFilterNet": ("RNNoise", "DeepFilterNet")}

def localizar(nome):
    pasta_local = Path(__file__).resolve().parent / "ladspa"
    if nome == "RNNoise":
        nativa = pasta_local / "librnnoise.so"
        if nativa.is_file() and pasta_local.parent.joinpath("libgurim.so").is_file():
            return str(nativa)
    pastas = [str(pasta_local), *os.environ.get("LADSPA_PATH", "").split(":")] + [
        "/usr/lib/ladspa","/usr/lib64/ladspa","/usr/lib/x86_64-linux-gnu/ladspa",
        "/usr/local/lib/ladspa"]
    for pasta in pastas:
        if pasta and Path(pasta).is_absolute():
            p = Path(pasta)/(PLUGINS[nome][0]+".so")
            if p.is_file():
                return str(p)
    raise ValueError(f"{nome} indisponível. Instale o plugin LADSPA ou escolha Sem IA.")

def construir(microfone=True, motor="Sem IA", rede=0, graves=True, presenca=2, ganhos=CURVAS["Neutro"],op=None):
    nodes, links = [], []
    anterior = None
    primeira = []
    def adicionar(nome, label, controle, plugin=None, entrada="In", saida="Out"):
        nonlocal anterior
        if not primeira:
            primeira.append(nome+":"+entrada)
        no = dict(name=nome,label=label,type="builtin",control=controle)
        if plugin:
            no.update(type="ladspa",plugin=plugin)
        nodes.append(no)
        if anterior:
            links.append({"output":anterior,"input":nome+":"+entrada})
        anterior = nome+":"+saida

    def banda(nome,tipo,hz,q,db=0):
        adicionar(nome,"bq_"+tipo,{"Freq":hz,"Q":q,"Gain":db})
    if microfone:
        if rede not in (0,50,60) or not 0 <= presenca <= 6:
            raise ValueError("Ajuste de voz inválido.")
        if graves:
            banda("rumor","highpass",75,0.707)
        if rede:
            lib_notch=Path(__file__).resolve().with_name("libgurim.so")
            for i in range(1,6):
                adicionar(f"rede{i}","gurim_notch_rede",{"Freq":rede*i,"Width":3},str(lib_notch))
        folga = 1.0
        if MOTORES[motor]:
            # 6 dB de folga para o RNNoise/DeepFilterNet: em fala forte a saída do DeepFilterNet
            # passava de 1,0 ("Possible clipping detected") e estalava antes do limitador (13/12).
            # O nó "nivel" devolve os 6 dB depois dos filtros de IA.
            folga = 0.5
            adicionar("folga","linear",{"Mult":folga,"Add":0})
        for indice, filtro in enumerate(MOTORES[motor]):
            plugin = localizar(filtro)
            _,label,entrada,saida,controle = PLUGINS[filtro]
            if filtro == "RNNoise":
                lib = Path(__file__).resolve().with_name("libgurim.so")
                if Path(plugin).parent == lib.parent / "ladspa" and lib.is_file():
                    plugin, label, entrada, saida, controle = str(lib), "gurim_rnnoise", "In", "Out", {}
            forte = bool(op and op["chiado_forte"])
            if filtro == "DeepFilterNet" and forte:
                # Os mesmos valores do Easy Effects (sem chiado no PC do usuário, 13/12): limite de 100 dB,
                # limiares −10/30/20 dB, sem buffer extra e pós-filtro 0,02 (limpa o resto do chiado
                # durante a fala); vale sozinho ou depois do RNNoise.
                controle={"Attenuation Limit (dB)":100, "Min processing threshold (dB)":-10,
                          "Max ERB processing threshold (dB)":30, "Max DF processing threshold (dB)":20,
                          "Min Processing Buffer (frames)":2, "Post Filter Beta":0.02}
            elif filtro == "DeepFilterNet" and motor == "DeepFilterNet":
                lib = Path(__file__).resolve().with_name("libgurim.so")
                if Path(plugin).parent == lib.parent / "ladspa" and lib.is_file():
                    plugin, label, entrada, saida, controle = str(lib),"gurim_deep_adaptativo","In","Out",{}
            if filtro == "DeepFilterNet" and len(MOTORES[motor]) == 2 and not forte:
                controle = dict(controle, **{"Attenuation Limit (dB)": 10})
            if label == "deep_filter_mono":
                # Mesmo plugin, com o vigia da libgurim: a fila do DeepFilterNet cresce a cada
                # underrun e o atraso só voltava a cair ao reaplicar (670 ms depois de 2 h, 13/12).
                lib = Path(__file__).resolve().with_name("libgurim.so")
                if Path(plugin).parent == lib.parent / "ladspa" and lib.is_file():
                    plugin, label = str(lib), "gurim_deep_vigiado"
            adicionar(f"voz{indice}",label,controle,plugin,entrada,saida)
        if presenca:
            banda("clareza","peaking",3000,1,presenca)
        if op:
            for hz,g in zip((150,650,6500),op["voz"]):
                if g:
                    banda("voz"+str(hz),"peaking",hz,1,g)
        margem = presenca
    else:
        folga = 1.0
        if len(ganhos) not in (10,31) or any(not -9 <= g <= 9 for g in ganhos):
            raise ValueError("Curva inválida.")
        margem = max(0,max(ganhos))*1.6
        for hz,g in zip(BANDAS if len(ganhos)==10 else TERCOS,ganhos):
            if g:
                banda("eq"+str(hz),"peaking",hz,1.41 if len(ganhos)==10 else 4.32,g)
    adicionar("nivel","linear",{"Mult":10**(-margem/20)/folga,"Add":0})
    if op:
        lib=Path(__file__).resolve().with_name("libgurim.so")
        if not lib.exists():
            raise ValueError("Compile o módulo de dinâmica com make.")
        if microfone and op["gate"]:
            adicionar("gate","gurim_noise_gate",{"Threshold (dB)":op["gate_limiar"],
                                               "Reduction (dB)":op["gate_reducao"]},str(lib))
        if microfone and op["sibilo"]:
            adicionar("deesser","gurim_deesser_voz",{},str(lib))
        ctrl={"Gate":0,
              "Comp":int(op["compressor" if microfone else "comprimir"]),
              "DeEsser":0,
              "AGC":int(not microfone and op["normalizar"]),
              "Ceiling":.89125 if op["limite" if microfone else "proteger"] else 0,
              "Gain":10**(min(0,op["ganho"])/20) if microfone else 1}
        adicionar("dinamica","gurim_dynamics",ctrl,str(lib))

    nome = "gurim.effects."+("mic" if microfone else "eq")
    virtual = {"node.name":nome,"media.class":"Audio/Source" if microfone else "Audio/Sink",
               "priority.session":1,"node.virtual":True}
    ponte = {"node.name":nome+".stream","node.passive":True,"node.dont-reconnect":False}
    if microfone:   # estéreo → mono: média dos canais (a soma pura passava de 0 dBFS e virava aspereza)
        ponte["channelmix.normalize"] = True
        # A cadeia processa em mono; o microfone virtual sai em estéreo (FL/FR) com o mesmo sinal
        # nos dois lados (antes saía MONO: OBS e Discord mostravam uma barra só).
        ponte["audio.position"] = ["MONO"]
        virtual["audio.position"] = ["FL","FR"]
    return {"node.description":"Gurim Effects · "+("Microfone" if microfone else "Saída"),
            "audio.rate":48000,
            **({} if microfone else {"audio.position":["FL","FR"]}),
            "filter.graph":{"nodes":nodes,"links":links},
            "entrada_grafo":primeira[0],
            "capture.props":ponte if microfone else virtual,
            "playback.props":virtual if microfone else ponte}

def configuracao(*grafos,extra=()):
    modulos = [{"name":"libpipewire-module-rt","flags":["ifexists","nofail"]}]
    modulos.extend({"name":"libpipewire-module-"+m} for m in ("protocol-native","client-node","adapter"))
    modulos.extend(extra)
    modulos.extend({"name":"libpipewire-module-filter-chain","args":g} for g in grafos)
    return "context.spa-libs = { audio.convert.* = audioconvert/libspa-audioconvert support.* = support/libspa-support }\ncontext.modules = "+json.dumps(modulos,ensure_ascii=False,indent=2)+"\n"

TERCOS=(20,25,31,40,50,63,80,100,125,160,200,250,315,400,500,630,800,1000,1250,1600,2000,2500,3150,4000,5000,6300,8000,10000,12500,16000,20000)
CURVAS.update({"Jogos":(-2,-1,0,0,1,2,3,2,1,0),"Fones":(1,2,1,0,0,0,1,0,-1,-2)})
PADRAO=dict(motor="Sem IA",rede=0,graves=True,presenca=2,ganhos=[0]*10,
            gate=False,gate_limiar=-50,gate_reducao=30,chiado_forte=False,compressor=False,sibilo=False,auto=False,limite=True,
            normalizar=False,comprimir=False,proteger=True,voz=[0]*3,
            ganho=0,espacial=False,eco=False,economia=False,loudness=False)
VOZ={
 "Natural":{},
 "Voz limpa":dict(motor="DeepFilterNet",rede=60,gate=True,sibilo=True,presenca=0),
 # Igual à cadeia do Easy Effects que ficou limpa no PC do usuário: RNNoise → DeepFilterNet forte →
 # compressor; sem gate, sem corta-zumbido, sem de-esser e sem realce de agudos (que subiam o chiado).
 "Chiado mínimo":dict(motor="RNNoise + DeepFilterNet",rede=0,graves=False,gate=False,sibilo=False,
                       presenca=0,voz=[0,0,0],compressor=True,chiado_forte=True),
 "Chamadas":dict(gate=True,auto=True,compressor=True,presenca=3),
 "Streaming":dict(compressor=True,sibilo=True,voz=[1,-1,1]),
 "Podcast":dict(gate=True,compressor=True,sibilo=True,voz=[2,-2,1],ganho=2),
 "Gravação":dict(graves=False,presenca=0),
}

def validar(d):
    if isinstance(d,dict):
        d={"loudness":PADRAO["loudness"],"gate_limiar":PADRAO["gate_limiar"],
           "gate_reducao":PADRAO["gate_reducao"],"chiado_forte":False,**d}
    if not isinstance(d,dict) or set(d)!=set(PADRAO):
        raise ValueError("Perfil incompleto ou incompatível.")
    for k,v in PADRAO.items():
        if type(v) is bool and type(d[k]) is not bool:
            raise ValueError("Opção inválida.")
    if d["motor"] not in MOTORES or d["rede"] not in (0,50,60):
        raise ValueError("Redução de ruído inválida.")
    for chave,n,lo,hi in [("ganhos",(10,31),-9,9),("voz",(3,),-9,9),("ganho",(1,),-12,12),("presenca",(1,),0,6),("gate_limiar",(1,),-65,-30),("gate_reducao",(1,),12,80)]:
        a=d[chave] if chave in ("ganhos","voz") else [d[chave]]
        if not isinstance(a,list) or len(a) not in n or any(type(x) not in (int,float) or not lo<=x<=hi for x in a):
            raise ValueError("Valor inválido em "+chave)
    return d

def projeto(d,entrada=None,saida=None):
    d=validar(d)
    mic=construir(True,d["motor"],d["rede"],d["graves"],d["presenca"],op=d)
    entrada_props=mic["capture.props"]
    entrada_props["media.category"]="Filter"
    if entrada:
        entrada_props.update({"target.object":entrada,"node.dont-fallback":True,
                               "node.dont-move":True,"node.linger":True})
    # 512 é o menor bloco que o Gurim OS aceita (default.clock.min-quantum); pedir 256 não mudava nada.
    mic["node.latency"]=("1024" if d["economia"] else "512")+"/48000"
    grafo=mic["filter.graph"]
    ultimo=grafo["nodes"][-1]["name"]
    grafo["nodes"].append({"type":"ladspa","name":"volume","label":"gurim_mic_volume",
                           "plugin":str(Path(__file__).resolve().with_name("libgurim.so"))})
    grafo["links"].append({"output":ultimo+":Out","input":"volume:In"})
    # Saída estéreo: o mesmo sinal tratado nos dois canais.
    for lado in ("esquerda","direita"):
        grafo["nodes"].append({"type":"builtin","name":lado,"label":"copy"})
        grafo["links"].append({"output":"volume:Out","input":lado+":In"})
    grafo["inputs"]=[mic["entrada_grafo"]]
    grafo["outputs"]=["esquerda:Out","direita:Out"]
    del mic["entrada_grafo"]
    return configuracao(mic)

def grafo_saida(d):
    d=validar(d)
    if d["loudness"]:
        return grafo_loudness()
    eq=construir(False,ganhos=d["ganhos"],op=d)
    if d["espacial"]:
        ampliar(eq)
    return eq["filter.graph"]

def grafo_loudness():
    lib = str(Path(__file__).resolve().with_name("libgurim.so"))
    return {
        "nodes": [{"type": "ladspa", "name": "loudness", "label": "gurim_loudness", "plugin": lib}],
        "inputs": ["loudness:L", "loudness:R"],
        "outputs": ["loudness:Left", "loudness:Right"],
    }

def ampliar(g):
    original=g["filter.graph"]
    primeiro=original["nodes"][0]["name"]
    nodes=[dict(name="largura",type="ladspa",plugin=str(Path(__file__).resolve().with_name("libgurim.so")),label="gurim_width")]
    links=[]
    for lado in ("Left","Right"):
        for no in original["nodes"]:
            nodes.append(dict(no,name=lado+no["name"]))
        links.append({"output":"largura:"+lado,"input":lado+primeiro+":In"})
        for link in original["links"]:
            links.append({k:lado+v for k,v in link.items()})
    g["filter.graph"]=dict(nodes=nodes,links=links,inputs=["largura:L","largura:R"],
                           outputs=["Leftdinamica:Out","Rightdinamica:Out"])
