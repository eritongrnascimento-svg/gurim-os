from collections import deque
import json, subprocess, os, math, array, time
from pathlib import Path
from gi.repository import Gtk, GLib, GdkPixbuf
from identidade import ICONE, ICONE_TEMA, VERSAO, DESENVOLVEDOR
from integracao_desktop import BandejaPlasma, atualizar_autostart, autostart_ativo, configurar_autostart, escrever_atomico
from grafo import PADRAO,VOZ,TERCOS,BANDAS,MOTORES,validar,projeto,grafo_saida,localizar
from saida_direta import SaidaDireta
from auto_mute import ler_auto_mute,configurar_auto_mute
from regras import Regras,chave,interno
from trava import TravaFisica,canais
from sessao import Sessao,dispositivos,listar,ajustar,executar,saida_padrao,definir_saida_padrao

def botao(p,nome,fn):
    b=Gtk.Button(label=nome)
    b.connect("clicked",fn)
    p.add(b)
    return b

def combo(p,nomes,fn=None):
    c=Gtk.ComboBoxText()
    for nome in nomes:
        c.append_text(nome)
    c.set_active(0)
    if fn:
        c.connect("changed",fn)
    p.add(c)
    return c

def linha(p):
    b=Gtk.Box(spacing=10)
    p.add(b)
    return b

def rotulo(p,s):
    l=Gtk.Label(label=s,xalign=0)
    l.get_style_context().add_class("nota")
    p.add(l)
    return l

def escala(p,a,b,v=0):
    s=Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL,a,b,1)
    s.set_hexpand(True)
    s.set_value(v)
    s.set_value_pos(Gtk.PositionType.RIGHT)
    p.add(s)
    return s

def magnitude_tom(amostras, frequencia, taxa):
    k=2*math.cos(math.tau*frequencia/taxa)
    x=y=0
    for z in amostras:
        x,y=z+k*x-y,x
    return 2*math.sqrt(max(0,x*x+y*y-k*x*y))/len(amostras)

class Recursos:
    def iniciar_recursos(self,mic,eq,topo,rodape,base):
        self.base=base
        self.estado_sessao=base/"estado-efeitos.json"
        self.restauracao=None
        self.regras=Regras(base,self.estado)
        self.loudness_ativo=False
        self.saida_direta=SaidaDireta()
        self.trava=TravaFisica(base,self.estado.set_text)
        self.trava.iniciar()
        self.sessao=Sessao()
        self.quedas=[]
        self.leitor=None
        self.amostras_rede=deque(maxlen=12000)
        self.chaves={}
        self.disps=[]
        self.sincronizando_saida=False
        self.sincronizando_auto_mute=False
        self.leitura_auto_mute=None
        self.auto_mute_preferido={}
        self.tempo=None
        self.icone=None
        self.preferencia_bandeja=base/"bandeja"
        self.silenciar_autostart=False
        self.modo=combo(topo,["Simples","Avançado"],self.mudar)
        self.perfil=combo(topo,["Perfil de voz",*VOZ],self.voz_preset)
        def pagina(nome, titulo=None):
            p=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=14,margin=24)
            sc=Gtk.ScrolledWindow()
            sc.set_policy(Gtk.PolicyType.NEVER,Gtk.PolicyType.AUTOMATIC)
            sc.add(p)
            self.paginas.add_titled(sc,nome,titulo or nome)
            return p
        def check(p,k,nome):
            w=Gtk.CheckButton(label=nome)
            self.chaves[k]=w
            p.add(w)
            w.set_active(PADRAO[k])
        nivel_mic=linha(mic)
        nivel_mic.set_margin_start(28)
        nivel_mic.set_margin_end(28)
        rotulo(nivel_mic,"Volume global do microfone")
        self.volume_mic=escala(nivel_mic,0,100,70)
        self.volume_mic.connect("format-value",lambda _w, v: f"{v:.0f}%")
        self.pendente_mic=None
        self.arq_volume=base/"volume-mic"
        try:
            self.volume_mic.set_value(int(self.arq_volume.read_text()))
        except (ValueError,OSError):
            pass
        self.volume_mic.connect("value-changed",self.volume_mic_mudou)
        faixa_gate=linha(mic)
        faixa_gate.set_margin_start(28)
        faixa_gate.set_margin_end(28)
        check(faixa_gate,"gate","Noise Gate")
        self.chaves["gate"].set_tooltip_text("Reduz o ruído nas pausas com um filtro independente do RNNoise.")
        self.extra=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=10,margin_start=28,margin_end=28)
        mic.add(self.extra)
        r=linha(self.extra)
        for k,t in [("compressor","Compressor"),("sibilo","De-esser"),("auto","Ganho automático")]:
            check(r,k,t)
        self.chaves["auto"].set_no_show_all(True)
        self.chaves["auto"].hide()
        r=linha(self.extra)
        rotulo(r,"Limiar do Gate (dBFS)")
        self.gate_limiar=escala(r,-65,-30,PADRAO["gate_limiar"])
        rotulo(r,"Redução nas pausas (dB)")
        self.gate_reducao=escala(r,12,80,PADRAO["gate_reducao"])
        self.gate_reducao.connect("format-value",lambda _w,v:"Silêncio" if v>=80 else f"{v:.0f}")
        reducao=linha(self.extra)
        check(reducao,"chiado_forte","DeepFilterNet · limpar chiado durante a fala")
        self.chaves["chiado_forte"].set_tooltip_text("Pós-filtro do DeepFilterNet: tira o resto de chiado entre as sílabas. A voz pode ficar um pouco mais seca.")
        r=linha(self.extra)
        check(r,"limite","Limitador")
        check(r,"eco","Cancelar eco · experimental")
        self.chaves["eco"].set_no_show_all(True)
        self.chaves["eco"].hide()
        rotulo(r,"Atenuação (dB)")
        self.ganho=escala(r,-12,0)
        r=linha(self.extra)
        self.vocal=[]
        for n in ("Graves","Médios","Agudos"):
            rotulo(r,n)
            self.vocal.append(escala(r,-9,9))
        self.barra_eq=linha(eq)
        self.barra_eq.set_margin_start(28)
        self.barra_eq.set_margin_bottom(12)
        self.resolucao=combo(self.barra_eq,["10 bandas","31 bandas"],self.trocar_bandas)
        for k,t in [("espacial","Ampliar estéreo"),("normalizar","Normalizar"),("comprimir","Compressor"),("proteger","Limitador")]:
            check(self.barra_eq,k,t)
        apps=pagina("Aplicativos","Dispositivos")
        rotulo(apps,"A saída selecionada aqui também se torna a saída padrão do sistema.")
        for titulo in ("Microfone","Saída"):
            r=linha(apps)
            rotulo(r,titulo)
            c=combo(r,["Não selecionado"])
            c.set_hexpand(True)
            self.disps.append(c)
        r=linha(apps)
        botao(r,"Atualizar dispositivos",self.atualizar)
        self.ouvir=botao(r,"Ouvir minha voz com fones",self.escutar)
        fisico=linha(apps)
        rotulo(fisico,"Volume do microfone físico")
        self.volume_fisico=escala(fisico,0,100,0)
        self.volume_fisico.connect("format-value",lambda _w,v:f"{v:.0f}%")
        botao(fisico,"Fixar volume",self.fixar_volume)
        botao(fisico,"Liberar",self.liberar_volume)
        self.estado_fisico=rotulo(apps,"Selecione um microfone físico.")
        self.disps[0].connect("changed",self.atualizar_trava)
        self.auto_mute=Gtk.CheckButton(label="Silenciar saída traseira ao conectar fones (Auto-Mute)")
        self.auto_mute.set_sensitive(False)
        self.auto_mute.set_tooltip_text("O controle fica disponível quando a placa ALSA selecionada oferece Auto-Mute.")
        apps.add(self.auto_mute)
        self.auto_mute.connect("toggled",self.alternar_auto_mute)
        self.disps[1].connect("changed",self.trocar_saida_padrao)
        rotulo(apps,"Dispositivos do Gurim Effects")
        self.virtual_mic=rotulo(apps,"Microfone tratado · desligado")
        self.virtual_eq=rotulo(apps,"Processamento na saída física · desligado")
        monitor=pagina("Monitor")
        self.info=rotulo(monitor,"Processamento desligado")
        r=linha(monitor)
        self.fonte=combo(r,["Microfone tratado","Saída do sistema","Microfone físico"])
        self.medidor=botao(r,"Iniciar medição",self.medir)
        self.nivel=Gtk.LevelBar()
        monitor.add(self.nivel)
        self.pico=rotulo(monitor,"Nível de pico  ·  sem medição")
        self.tom_rede=rotulo(monitor,"Tom de rede  ·  sem medição")
        self.espectro=linha(monitor)
        self.barras=[]
        for hz in (60,125,250,500,1000,2000,4000,8000,16000):
            col=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=8,hexpand=True)
            self.espectro.add(col)
            b=Gtk.LevelBar(orientation=Gtk.Orientation.VERTICAL,inverted=True)
            b.set_size_request(18,150)
            col.add(b)
            rotulo(col,str(hz)+" Hz")
            self.barras.append((hz,b))
        rotulo(monitor,"A medição analisa o sinal localmente e não salva gravações.")
        ajustes=pagina("Ajustes")
        self.apps_exp=Gtk.Expander(label="Volume e rotas por aplicativo")
        self.lista=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=10,margin_top=10)
        self.apps_exp.add(self.lista)
        ajustes.add(self.apps_exp)
        self.apps_exp.connect("notify::expanded",self.ao_expandir_apps)
        rotulo(ajustes,"Perfis de áudio  ·  entrada e saída")
        r=linha(ajustes)
        botao(r,"Importar",lambda *_:self.arquivo(False))
        botao(r,"Exportar",lambda *_:self.arquivo(True))
        botao(r,"Restaurar ajustes",lambda *_:self.carregar(PADRAO))
        botao(r,"Exportar PipeWire",self.salvar)
        check(ajustes,"economia","Economizar CPU com blocos maiores")
        self.bandeja=Gtk.CheckButton(label="Manter na bandeja ao fechar a janela")
        ajustes.add(self.bandeja)
        self.bandeja.connect("toggled",self.tray)
        self.autostart=Gtk.CheckButton(label="Iniciar com a sessão, minimizado na bandeja, e restaurar os efeitos")
        ajustes.add(self.autostart)
        self.desktop=base.parent/"autostart"/"gurim-effects.desktop"
        self.autostart.set_active(autostart_ativo(self.desktop))
        self.autostart.connect("toggled",self.inicio)
        atualizar_autostart(self.desktop)
        rotulo(ajustes,"Aplique as mudanças para recriar os dispositivos virtuais. Uma breve pausa pode ocorrer.")
        botao(ajustes,"Encerrar Gurim Effects",lambda *_:self.get_toplevel().destroy())
        self.montar_sobre(pagina("Sobre"))
        self.parar_btn=botao(rodape,"Desligar",self.desligar)
        self.parar_btn.set_sensitive(False)
        self.ativar=botao(rodape,"Ativar efeitos",self.ligar)
        self.ativar.get_style_context().add_class("principal")
        self.chaves["loudness"]=self.loudness
        self.loudness.connect("toggled",self.aplicar_loudness)
        self.extra.set_no_show_all(True)
        self.barra_eq.set_no_show_all(True)
        self.mudar(self.modo)
        try:
            if (base/"ultimo.json").exists():
                self.carregar(json.loads((base/"ultimo.json").read_text()))
        except (ValueError,OSError,TypeError):
            self.estado.set_text("Não foi possível recuperar o último perfil.")
        self.paginas.connect("notify::visible-child-name", self.ao_mudar_pagina)
        GLib.timeout_add(900,self.tick)

    def montar_sobre(self,pagina):
        cartao=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=12,halign=Gtk.Align.CENTER,
                      valign=Gtk.Align.CENTER,margin_top=52,margin_bottom=36)
        pagina.pack_start(cartao,True,True,0)
        tema=Gtk.IconTheme.get_default()
        try:
            cartao.add(Gtk.Image.new_from_pixbuf(tema.load_icon(ICONE_TEMA,96,0)))
        except GLib.Error:
            if ICONE.is_file():
                imagem=GdkPixbuf.Pixbuf.new_from_file_at_scale(str(ICONE),96,96,True)
                cartao.add(Gtk.Image.new_from_pixbuf(imagem))
        titulo=Gtk.Label(label="Gurim Effects")
        titulo.get_style_context().add_class("titulo")
        cartao.add(titulo)
        versao=Gtk.Label(label=f"Versão {VERSAO}")
        versao.get_style_context().add_class("nota")
        cartao.add(versao)
        autoria=Gtk.Label(label=f"Desenvolvido por {DESENVOLVEDOR}",selectable=True)
        cartao.add(autoria)

    def ao_mudar_pagina(self, paginas, _):
        if paginas.get_visible_child_name() == "Aplicativos":
            GLib.idle_add(self.atualizar)

    def mudar(self,w):
        for b in (self.extra,self.barra_eq):
            if w.get_active():
                b.set_no_show_all(False)
                b.show_all()
            else:
                b.hide()
                b.set_no_show_all(True)

    def aplicar_loudness(self,botao):
        ativo=botao.get_active()
        for controle in (self.presets_eq,self.faixas,self.barra_eq):
            controle.set_sensitive(not ativo)
        if ativo:
            self.rotulo.set_text("LOUDNESS   /   FLAT DINÂMICO")
        else:
            curva="PERSONALIZADO" if any(self.valores_eq()) else "NEUTRO"
            self.rotulo.set_text("EQUALIZADOR   /   "+curva)
        if self.sessao.proc and ativo != self.loudness_ativo:
            self.estado.set_text("Clique em Reaplicar para trocar o modo de saída.")

    def trocar_bandas(self,w):
        antigos=self.valores_eq()
        antigo=TERCOS if len(antigos)==31 else BANDAS
        novo=TERCOS if w.get_active() else BANDAS
        for c in self.faixas.get_children():
            self.faixas.remove(c)
        self.ganhos=[]
        for f in novo:
            col=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=4,hexpand=True)
            self.faixas.add(col)
            s=Gtk.Scale.new_with_range(Gtk.Orientation.VERTICAL,-9,9,1)
            s.set_inverted(True)
            s.set_vexpand(True)
            s.set_value(antigos[min(range(len(antigo)),key=lambda i:abs(math.log(antigo[i]/f)))])
            s.add_mark(0,Gtk.PositionType.LEFT,None)
            s.connect("value-changed",lambda *_:self.rotulo.set_text("EQUALIZADOR   /   PERSONALIZADO"))
            self.ganhos.append(s)
            col.add(s)
            col.add(Gtk.Label(label=str(f)))
        self.faixas.show_all()

    def valores_eq(self):
        return [s.get_value() for s in self.ganhos]

    def dados(self):
        return dict(motor=self.motor,rede=self.rede,graves=self.graves.get_active(),
            presenca=self.presenca.get_value(),ganhos=self.valores_eq(),voz=[s.get_value() for s in self.vocal],
            ganho=self.ganho.get_value(),gate_limiar=self.gate_limiar.get_value(),
            gate_reducao=self.gate_reducao.get_value(),**{k:w.get_active() for k,w in self.chaves.items()})

    def carregar(self,d):
        d=validar(d)
        self.resolucao.set_active(int(len(d["ganhos"])==31))
        for w in self.motores:
            w.set_active(w.get_label()==d["motor"])
        self.redes[(0,60,50).index(d["rede"])].set_active(True)
        for k,w in self.chaves.items():
            w.set_active(d[k])
        self.graves.set_active(d["graves"])
        self.ganho.set_value(d["ganho"])
        self.presenca.set_value(d["presenca"])
        self.gate_limiar.set_value(d["gate_limiar"])
        self.gate_reducao.set_value(d["gate_reducao"])
        for w,v in zip(self.ganhos+self.vocal,d["ganhos"]+d["voz"]):
            w.set_value(v)
        self.perfil.set_active(0)
        self.aplicar_loudness(self.loudness)

    def voz_preset(self,w):
        nome=w.get_active_text()
        if nome in VOZ:
            d=self.dados()
            for k in ("graves","gate","compressor","sibilo","auto","presenca","voz","ganho","limite","gate_limiar","gate_reducao","chiado_forte"):
                d[k]=VOZ[nome].get(k,PADRAO[k])
            if nome in ("Voz limpa","Chiado mínimo"):
                motor=VOZ[nome]["motor"]
                try:
                    for f in MOTORES[motor]:
                        localizar(f)
                except ValueError:
                    try:
                        localizar("DeepFilterNet"); motor="DeepFilterNet"
                    except ValueError:
                        motor="Sem IA"
                d["motor"]=motor
                d["rede"]=VOZ[nome]["rede"]
            self.carregar(d)
            self.estado.set_text("Perfil de voz aplicado aos controles · "+nome)

    def arquivo(self,exportar):
        a=Gtk.FileChooserAction.SAVE if exportar else Gtk.FileChooserAction.OPEN
        d=Gtk.FileChooserDialog(title="Perfil de áudio",transient_for=self.get_toplevel(),action=a)
        d.add_buttons("Cancelar",Gtk.ResponseType.CANCEL,"Salvar" if exportar else "Abrir",Gtk.ResponseType.OK)
        if exportar:
            d.set_current_name("Gurim Effects.json")
        ok=d.run()==Gtk.ResponseType.OK
        nome=d.get_filename()
        d.destroy()
        if not ok or not nome:
            return
        try:
            if exportar:
                with open(nome,"x") as f:
                    json.dump(self.dados(),f,indent=2)
            else:
                with open(nome) as f:
                    self.carregar(json.loads(f.read(65536)))
            self.estado.set_text("Perfil exportado." if exportar else "Perfil carregado. Confira antes de ativar.")
        except (ValueError,OSError,TypeError,RecursionError) as e:
            self.estado.set_text(str(e)[:130])

    def atualizar_trava(self,*_):
        nome=self.disps[0].get_active_id()
        if not nome:
            self.estado_fisico.set_text("Selecione um microfone físico.")
            return
        guardado=self.trava.guardados.get(nome)
        try:
            if not guardado:
                guardado=next((canais(o) for o in listar("sources") if o["name"]==nome),())
            if guardado:
                self.volume_fisico.set_value(100*max(guardado)/65536)
        except (OSError,ValueError,subprocess.TimeoutExpired):
            pass
        self.estado_fisico.set_text("Volume físico fixado." if nome in self.trava.guardados else "Volume físico livre.")

    def fixar_volume(self,*_):
        nome=self.disps[0].get_active_id()
        try:
            self.trava.travar(nome,int(self.volume_fisico.get_value()))
            self.atualizar_trava()
        except (OSError,ValueError,subprocess.TimeoutExpired) as erro:
            self.estado_fisico.set_text(str(erro)[:150])

    def liberar_volume(self,*_):
        try:
            self.trava.liberar(self.disps[0].get_active_id())
            self.atualizar_trava()
        except OSError as erro:
            self.estado_fisico.set_text(str(erro)[:150])

    def ao_expandir_apps(self,expansor,_):
        if expansor.get_expanded():
            self.atualizar()

    def estado_virtuais(self,ativo):
        self.virtual_mic.set_text("Microfone tratado · "+("ativo" if ativo else "desligado"))
        self.virtual_eq.set_text("Processamento na saída física · "+("ativo" if self.saida_direta.no is not None else "desligado"))

    def refletir_auto_mute(self,leitura,erro=None):
        self.sincronizando_auto_mute=True
        try:
            self.leitura_auto_mute=leitura
            self.auto_mute.set_sensitive(leitura is not None)
            self.auto_mute.set_active(bool(leitura and leitura.ativo))
            if leitura and leitura.ativo:
                self.auto_mute_preferido[leitura.placa]=leitura.atual
            dica=erro or "Desmarque para manter a saída traseira ativa com fones conectados."
            if leitura is None and erro is None:
                dica="A placa da saída selecionada não oferece este controle."
            self.auto_mute.set_tooltip_text(dica)
        finally:
            self.sincronizando_auto_mute=False

    def atualizar_auto_mute(self):
        try:
            self.refletir_auto_mute(ler_auto_mute(self.disps[1].get_active_id()))
        except (OSError,ValueError,subprocess.TimeoutExpired) as erro:
            self.refletir_auto_mute(None,str(erro))

    def alternar_auto_mute(self,botao):
        if self.sincronizando_auto_mute or not self.leitura_auto_mute:
            return
        nome=self.disps[1].get_active_id()
        placa=self.leitura_auto_mute.placa
        try:
            atual=configurar_auto_mute(nome,botao.get_active(),self.auto_mute_preferido.get(placa))
            self.refletir_auto_mute(atual)
            self.estado.set_text("Auto-Mute ativado." if atual.ativo else "Auto-Mute desativado.")
        except (OSError,ValueError,subprocess.TimeoutExpired) as erro:
            self.atualizar_auto_mute()
            self.estado.set_text(f"Auto-Mute: {erro}"[:180])

    def selecionar_saida_sem_aplicar(self,nome):
        self.sincronizando_saida=True
        try:
            self.disps[1].set_active_id(nome)
        finally:
            self.sincronizando_saida=False

    def trocar_saida_padrao(self,seletor):
        nome=seletor.get_active_id()
        if self.sincronizando_saida or not nome:
            return
        anterior=None
        try:
            anterior=saida_padrao()
            if nome!=anterior:
                definir_saida_padrao(nome)
        except (OSError,ValueError,subprocess.TimeoutExpired) as erro:
            if anterior:
                self.selecionar_saida_sem_aplicar(anterior)
            self.atualizar_auto_mute()
            self.estado.set_text(f"Não foi possível trocar a saída padrão. {erro}"[:180])
            return
        self.atualizar_auto_mute()
        self.migrar_saida_ativa(nome,mensagem=True)

    def migrar_saida_ativa(self,nome,mensagem=False):
        if not self.sessao.proc or nome==self.ativos[1]:
            if mensagem:
                self.estado.set_text("Saída padrão do sistema atualizada.")
            return
        self.ativos[1]=nome
        if self.tempo:
            return
        ouvia=bool(self.sessao.escuta)
        if ouvia:
            self.sessao.encerrar(self.sessao.escuta)
            self.sessao.escuta=None
            self.ouvir.set_label("Ouvir minha voz com fones")
        monitorava=self.leitor and self.fonte.get_active()==1
        if monitorava:
            self.fim_medicao()
        try:
            self.saida_direta.parar()
            self.saida_direta.ligar(nome,self.dsp_saida,self.loudness_ativo)
            nota=" Escuta do microfone pausada." if ouvia else ""
            self.estado.set_text("Saída padrão atualizada e efeitos transferidos."+nota)
        except (OSError,ValueError,subprocess.TimeoutExpired) as erro:
            self.estado.set_text(f"Saída padrão atualizada. DSP de saída: {erro}"[:190])
        self.estado_virtuais(True)
        self.salvar_estado_efeitos(True)
        if monitorava:
            self.medir()

    def atualizar(self,*_):
        try:
            try:
                atual=saida_padrao()
            except (OSError,ValueError,subprocess.TimeoutExpired):
                atual=None
            self.sincronizando_saida=True
            try:
                for c,tipo in zip(self.disps,("sources","sinks")):
                    itens=dispositivos(tipo)
                    anterior=c.get_active_id()
                    c.remove_all()
                    if not itens:
                        c.append_text("Nenhum dispositivo encontrado")
                    for nome,desc in itens:
                        c.append(nome,desc)
                    preferido=atual if tipo=="sinks" and atual in dict(itens) else anterior
                    if not preferido or not c.set_active_id(preferido):
                        c.set_active(0)
            finally:
                self.sincronizando_saida=False
            self.atualizar_auto_mute()
            if atual and self.disps[1].get_active_id()==atual:
                mudou_saida=self.sessao.proc and atual!=self.ativos[1]
                self.migrar_saida_ativa(atual)
            else:
                mudou_saida=False
            if not self.apps_exp.get_expanded():
                if not mudou_saida:
                    self.estado.set_text("Dispositivos atualizados.")
                return False
            monitores={d["index"] for d in listar("sources") if d["name"].endswith(".monitor")}
            for w in self.lista.get_children():
                self.lista.remove(w)
            for tipo,idx in (("sink-input",1),("source-output",0)):
                for obj in listar(tipo+"s"):
                    props=obj.get("properties",{})
                    if interno(obj) or (not idx and obj.get("source") in monitores):
                        continue
                    r=linha(self.lista)
                    nome=props.get("application.name",props.get("media.name","Aplicativo"))
                    rotulo(r,("Saída · " if idx else "Entrada · ")+nome[:22])
                    vol=next(iter(obj.get("volume",{}).values()),{}).get("value_percent","100%")
                    s=escala(r,0,100,int(vol.strip("%")))
                    i=obj["index"]
                    k=chave(tipo,obj)
                    if idx:
                        s.connect("value-changed",lambda w,t=tipo,n=i:self.volume(w,t,n))
                    elif k:
                        s.set_value(self.regras.volumes.get(k,100))
                        s.set_tooltip_text("Percentual do volume global do microfone para este aplicativo.")
                        s.connect("value-changed",self.volume_app,k,i)
                    else:
                        s.set_sensitive(False)
                    if not idx:
                        for label,dest in [("Direto",False),("Efeitos",True)]:
                            botao(r,label,lambda w,t=tipo,n=i,j=idx,d=dest:self.mover(t,n,j,d))
                    k=chave(tipo,obj)
                    if k and not idx:
                        regra=combo(r,["Padrão global","Sempre direto","Sempre efeitos"])
                        regra.set_active(0 if k not in self.regras.rotas else 2 if self.regras.rotas[k] else 1)
                        regra.connect("changed",self.regras.salvar,k)
                        if not idx:
                            botao(r,"Usar global",lambda _,app=k,n=i,controle=s:self.limpar_volume_app(app,n,controle))
            self.lista.show_all()
            if not mudou_saida:
                self.estado.set_text("Lista atualizada. Abra um aplicativo com áudio para controlar seu fluxo.")
        except (OSError,ValueError,subprocess.TimeoutExpired) as e:
            self.estado.set_text(str(e)[:140])

    def volume_app(self,controle,chave_app,indice):
        if self.regras.padroes:
            self.regras.volume_app(chave_app,indice,int(controle.get_value()))
        else:
            self.regras.gravar_volume(chave_app,int(controle.get_value()))

    def limpar_volume_app(self,chave_app,indice,controle):
        controle.handler_block_by_func(self.volume_app)
        controle.set_value(100)
        controle.handler_unblock_by_func(self.volume_app)
        if self.regras.padroes:
            self.regras.volume_app(chave_app,indice,None)
        else:
            self.regras.gravar_volume(chave_app,None)

    def volume(self,w,t,n):
        if hasattr(w,"pendente") and w.pendente:
            GLib.source_remove(w.pendente)
        def enviar():
            w.pendente=None
            self.acao(t,n,str(int(w.get_value()))+"%",True)
            return False
        w.pendente=GLib.timeout_add(180,enviar)

    def acao(self,*args):
        try:
            ajustar(*args)
            self.estado.set_text("Fluxo atualizado.")
        except (OSError,ValueError,subprocess.TimeoutExpired) as e:
            self.estado.set_text(str(e)[:130])

    def volume_mic_mudou(self, _):
        if self.pendente_mic is not None:
            GLib.source_remove(self.pendente_mic)
        self.pendente_mic=GLib.timeout_add(100,self.aplicar_volume_mic)

    def aplicar_volume_mic(self):
        self.pendente_mic=None
        volume=int(self.volume_mic.get_value())
        try:
            self.base.mkdir(parents=True,exist_ok=True)
            self.arq_volume.write_text(str(volume))
            if self.sessao.proc:
                self.sessao.volume_mic(volume)
        except (OSError,ValueError,subprocess.TimeoutExpired) as erro:
            self.estado.set_text(f"Volume do microfone: {erro}"[:150])
        return False

    def mover(self,t,n,j,d):
        alvo="gurim.effects.mic" if d else self.disps[0].get_active_id()
        if not alvo or (d and (not self.sessao.proc or self.tempo)):
            return self.estado.set_text("Selecione os dispositivos e ative os efeitos primeiro.")
        self.acao(t,n,alvo)

    def salvar_estado_efeitos(self,ativo):
        dados={"ativo":ativo}
        if ativo:
            dados.update(entrada=self.ativos[0],saida=self.ativos[1])
        try:
            escrever_atomico(self.estado_sessao,json.dumps(dados))
        except OSError as erro:
            self.estado.set_text(f"Não foi possível salvar o estado dos efeitos. {erro}"[:180])

    def restaurar_efeitos(self):
        try:
            dados=json.loads(self.estado_sessao.read_text())
            if not isinstance(dados,dict) or dados.get("ativo") is not True:
                return
            entrada,saida=dados.get("entrada"),dados.get("saida")
            if not isinstance(entrada,str) or not isinstance(saida,str) or not entrada or not saida:
                return
            validar(json.loads((self.base/"ultimo.json").read_text()))
        except (OSError,ValueError,TypeError):
            return
        self.estado.set_text("Aguardando os dispositivos do último perfil…")
        self.parar_btn.set_sensitive(True)
        self.restauracao=GLib.timeout_add(750,self.tentar_restaurar,entrada,saida,time.monotonic()+30)

    def tentar_restaurar(self,entrada,saida,limite):
        try:
            disponiveis=[dispositivos(t) for t in ("sources","sinks")]
        except (OSError,ValueError,subprocess.TimeoutExpired):
            disponiveis=[]
        nomes=(entrada,saida)
        if len(disponiveis)==2 and all(nome in dict(lista) for nome,lista in zip(nomes,disponiveis)):
            try:
                if saida_padrao()!=saida:
                    definir_saida_padrao(saida)
            except (OSError,ValueError,subprocess.TimeoutExpired):
                if time.monotonic()<limite:
                    return True
                self.restauracao=None
                self.parar_btn.set_sensitive(False)
                self.estado.set_text("Não foi possível restaurar a saída padrão do perfil.")
                return False
            self.sincronizando_saida=True
            try:
                for controle,lista,nome in zip(self.disps,disponiveis,nomes):
                    controle.remove_all()
                    for dispositivo,descricao in lista:
                        controle.append(dispositivo,descricao)
                    controle.set_active_id(nome)
            finally:
                self.sincronizando_saida=False
            self.atualizar_auto_mute()
            self.restauracao=None
            self.ligar()
            return False
        if time.monotonic()>=limite:
            self.restauracao=None
            self.parar_btn.set_sensitive(False)
            self.estado.set_text("O microfone ou a saída do último perfil ainda não está disponível.")
            return False
        return True

    def cancelar_restauracao(self):
        if self.restauracao is not None:
            GLib.source_remove(self.restauracao)
            self.restauracao=None

    def ligar(self,*_):
        self.cancelar_restauracao()
        ends=[w.get_active_id() for w in self.disps]
        if not all(ends):
            self.paginas.set_visible_child_name("Aplicativos")
            self.atualizar()
            if all(w.get_active_id() for w in self.disps):
                self.estado.set_text("Confira os dispositivos e clique em Ativar efeitos novamente.")
            return
        try:
            dados=self.dados()
            conf=projeto(dados,ends[0])
            dsp=grafo_saida(dados)
            self.base.mkdir(parents=True,exist_ok=True)
            if not self.sessao.proc:
                for tipo, nome in (("sources", "gurim.effects.mic"), ("sinks", "gurim.effects.eq")):
                    if any(d["name"] == nome for d in listar(tipo)):
                        raise ValueError("Já existe uma instância do Gurim Effects ativa.")
            self.desligar(guardar=False)
            self.sessao.iniciar(conf,int(self.volume_mic.get_value()))
            self.ativos=ends
            self.perfil_ativo=dados
            self.dsp_saida=dsp
            self.loudness_ativo=dados["loudness"]
            self.bloco=1024 if dados["economia"] else 256
            self.tempo=time.monotonic()
            self.parar_btn.set_sensitive(True)
            self.ativar.set_label("Reaplicar")
            self.estado.set_text("Iniciando dispositivos virtuais…")
        except (OSError,ValueError,subprocess.TimeoutExpired) as e:
            self.estado.set_text(str(e)[:130])

    def recuperar_motor(self,log,codigo):
        """O motor caiu: guarda o log e religa, até 3 vezes por minuto."""
        try:
            texto=log.read_text(errors="replace")
        except OSError:
            texto=""
        try:
            self.base.mkdir(parents=True,exist_ok=True)
            escrever_atomico(self.base/"ultima-falha.log",f"{time.strftime('%F %T')} código {codigo}\n"+texto[-20000:])
        except OSError:
            pass
        self.desligar(guardar=False)
        agora=time.monotonic()
        self.quedas=[q for q in self.quedas if agora-q<60]
        if len(self.quedas)>=3:
            self.estado.set_text("O motor de áudio caiu várias vezes. Efeitos desligados. "+texto[-120:])
            return
        self.quedas.append(agora)
        self.ligar()

    def tick(self):
        s=self.sessao
        if s.proc:
            if s.proc.poll() is not None:
                self.recuperar_motor(s.log,s.proc.returncode)
            else:
                if self.tempo:
                    try:
                        if self.regras.iniciar(self.ativos):
                            self.tempo=None
                            try:
                                self.saida_direta.ligar(self.ativos[1],self.dsp_saida,self.loudness_ativo)
                                self.estado.set_text("Microfone global ativo. DSP aplicado na saída física.")
                            except (OSError,ValueError,subprocess.TimeoutExpired) as erro:
                                self.estado.set_text(f"Microfone ativo. Saída física: {erro}"[:180])
                            self.estado_virtuais(True)
                            try:
                                escrever_atomico(self.base/"ultimo.json",json.dumps(self.perfil_ativo))
                            except OSError as erro:
                                self.estado.set_text(f"Efeitos ativos. Não foi possível salvar o perfil. {erro}"[:180])
                            else:
                                self.salvar_estado_efeitos(True)
                        elif time.monotonic()-self.tempo > 6:
                            raise ValueError("Os dispositivos virtuais não apareceram a tempo.")
                    except (OSError, ValueError, subprocess.TimeoutExpired) as erro:
                        self.desligar(guardar=False)
                        self.estado.set_text(f"Ativação interrompida. {erro}"[:180])
                        return True
                try:
                    if self.loudness_ativo and not self.tempo:
                        self.saida_direta.atualizar_volume()
                    self.info.set_text(f"CPU do cliente  {s.cpu():.1f}% de um núcleo   ·   48 kHz   ·   Bloco solicitado {self.bloco/48:.1f} ms")
                except (OSError,ValueError,subprocess.TimeoutExpired):
                    pass
        if s.escuta and s.escuta.poll() is not None:
            s.escuta=None
            self.ouvir.set_label("Ouvir minha voz com fones")
        return True

    def desligar(self,*_,guardar=True):
        self.cancelar_restauracao()
        if guardar:
            self.salvar_estado_efeitos(False)
        self.fim_medicao()
        self.tempo=None
        self.sessao.encerrar(self.sessao.escuta)
        self.sessao.escuta=None
        ok=self.regras.parar()
        self.sessao.parar()
        try:
            self.saida_direta.parar()
        except (OSError,ValueError,subprocess.TimeoutExpired):
            ok=False
        self.estado_virtuais(False)
        self.estado.set_text("Efeitos desligados." if ok else "Efeitos desligados. Confira a rota de áudio do sistema.")
        self.info.set_text("Processamento desligado")
        self.ativar.set_label("Ativar efeitos")
        self.parar_btn.set_sensitive(False)
        self.ouvir.set_label("Ouvir minha voz com fones")

    def escutar(self,*_):
        if not self.sessao.proc or not self.disps[1].get_active_id():
            return self.estado.set_text("Ative os efeitos antes de monitorar.")
        if self.tempo:
            return self.estado.set_text("Aguarde a ativação dos dispositivos virtuais.")
        if not self.sessao.escuta:
            d=Gtk.MessageDialog(transient_for=self.get_toplevel(),modal=True,
                message_type=Gtk.MessageType.QUESTION,buttons=Gtk.ButtonsType.OK_CANCEL,
                text="A saída selecionada está conectada a fones de ouvido?")
            d.format_secondary_text("Escutar o microfone pelos alto-falantes pode causar retorno. Use fones e volume baixo.")
            resposta=d.run()
            d.destroy()
            if resposta != Gtk.ResponseType.OK:
                return
        try:
            self.sessao.ouvir(self.ativos[1])
            self.ouvir.set_label("Parar escuta" if self.sessao.escuta else "Ouvir minha voz com fones")
        except OSError as e:
            self.estado.set_text(str(e))

    def medir(self,*_):
        if self.leitor:
            return self.fim_medicao()
        if not self.sessao.proc:
            return self.estado.set_text("Ative os efeitos antes de medir.")
        alvo=["gurim.effects.mic",self.ativos[1]+".monitor",self.ativos[0]][self.fonte.get_active()]
        try:
            self.leitor=subprocess.Popen(["parec","--client-name=Gurim Effects","--property=node.name=gurim.effects.medidor","-d",alvo,"--format=float32le","--rate=48000","--channels=1","--latency-msec=50"],stdout=subprocess.PIPE)
            os.set_blocking(self.leitor.stdout.fileno(),False)
            self.medidor.set_label("Parar medição")
            self.fonte.set_sensitive(False)
            GLib.timeout_add(100,self.ler,self.leitor)
        except OSError as e:
            self.estado.set_text(str(e))

    def ler(self,p):
        if p is not self.leitor:
            return False
        if p.poll() is not None:
            self.fim_medicao()
            self.estado.set_text("Medição indisponível.")
            return False
        raw=p.stdout.read(65536)
        if raw:
            novas=array.array("f",raw[:len(raw)//4*4])
            self.amostras_rede.extend(novas)
            a=novas[-2048:]
            if not a:
                return True
            pico=max(map(abs,a))
            db=20*math.log10(max(1e-6,pico))
            self.nivel.set_value(min(1,pico))
            alerta=""
            if pico>=.999:
                alerta="  ·  Saturação na entrada física" if self.fonte.get_active()==2 else "  ·  Sobrecarga"
            self.pico.set_text(f"Pico  {db:.1f} dBFS"+alerta)
            if len(self.amostras_rede)==self.amostras_rede.maxlen:
                trecho=list(self.amostras_rede)[::4]
                hz=self.rede or 60
                valor=magnitude_tom(trecho,hz,12000)
                self.tom_rede.set_text(f"Tom de rede  ·  {hz} Hz  ·  {20*math.log10(max(1e-6,valor)):.1f} dBFS")
            for hz,b in self.barras:
                v=magnitude_tom(a,hz,48000)
                b.set_value(max(0,min(1,1+math.log10(max(v,1e-6))/3)))
        return True

    def fim_medicao(self):
        if self.leitor:
            Sessao.encerrar(self.leitor)
            self.leitor.stdout.close()
            self.leitor=None
        self.medidor.set_label("Iniciar medição")
        self.fonte.set_sensitive(True)
        self.nivel.set_value(0)
        self.pico.set_text("Sem medição")
        self.amostras_rede.clear()
        self.tom_rede.set_text("Tom de rede  ·  sem medição")
        for _,b in self.barras:
            b.set_value(0)

    def carregar_bandeja(self):
        try:
            guardar=self.preferencia_bandeja.read_text().strip()=="1"
        except OSError:
            guardar=False
        self.bandeja.set_active(guardar)

    ESPERA_BANDEJA=45
    espera_bandeja=0

    def fechar_bandeja(self):
        if self.espera_bandeja:
            GLib.source_remove(self.espera_bandeja)
            self.espera_bandeja=0
        if self.icone:
            self.icone.fechar()
            self.icone=None

    def mostrar_sem_bandeja(self):
        """Sem bandeja nenhuma, a janela escondida ficaria sem acesso: aparece minimizada na barra."""
        self.espera_bandeja=0
        janela=self.get_toplevel()
        if self.icone and not self.icone.registrada and not janela.get_visible():
            janela.set_focus_on_map(False)
            janela.iconify()
            janela.show()
            janela.iconify()   # no Wayland só vale depois de mapeada
        return False

    def iniciar_na_bandeja(self):
        """Login: só o ícone, mesmo que a pessoa não use "Manter na bandeja ao fechar"."""
        if not self.icone:
            self.criar_icone()

    def criar_icone(self):
        self.fechar_bandeja()
        self.icone=BandejaPlasma(lambda:self.get_toplevel().present(),self.estado_bandeja,
                                 self.itens_bandeja)

    def estado_bandeja(self,registrada):
        janela=self.get_toplevel()
        if registrada and self.espera_bandeja:
            GLib.source_remove(self.espera_bandeja)
            self.espera_bandeja=0
        if not registrada and not janela.get_visible():
            # a barra pode estar abrindo (login) ou reiniciando: não salta na tela por isso
            if not self.espera_bandeja:
                self.espera_bandeja=GLib.timeout_add_seconds(self.ESPERA_BANDEJA,self.mostrar_sem_bandeja)
            return
        if not registrada:
            self.estado.set_text("Bandeja indisponível. A janela ficará acessível na área de trabalho.")

    def tray(self,w):
        ativo=w.get_active()
        try:
            escrever_atomico(self.preferencia_bandeja,"1" if ativo else "0")
            if ativo:
                self.criar_icone()
            else:
                self.fechar_bandeja()
        except (OSError,GLib.Error) as erro:
            self.estado.set_text(f"Bandeja: {erro}"[:170])

    def itens_bandeja(self):
        """Menu do botão direito na bandeja."""
        janela=self.get_toplevel()
        ativo=bool(self.sessao.proc)
        itens=[{"texto":"Abrir Gurim Effects","icone":"window-new","acao":janela.present},
               {"separador":True},
               {"texto":"Reaplicar efeitos" if ativo else "Ativar efeitos","icone":"media-playback-start",
                "acao":self.ligar},
               {"texto":"Desligar efeitos","icone":"media-playback-stop","ativo":ativo,"acao":self.desligar},
               {"separador":True}]
        try:
            atual=saida_padrao()
        except (OSError,ValueError,subprocess.TimeoutExpired):
            atual=None
        for titulo,tipo,seletor in (("Saída de áudio","sinks",self.disps[1]),
                                    ("Microfone físico","sources",self.disps[0])):
            try:
                lista=dispositivos(tipo)
            except (OSError,ValueError,subprocess.TimeoutExpired):
                lista=[]
            escolhido=atual if tipo=="sinks" else seletor.get_active_id()
            filhos=[{"texto":desc,"radio":True,"marcado":nome==escolhido,
                     "acao":lambda n=nome,s=seletor,t=tipo:self.escolher_pela_bandeja(s,t,n)}
                    for nome,desc in lista]
            itens.append({"texto":titulo,"filhos":filhos or [{"texto":"Nenhum dispositivo","ativo":False}]})
        itens+=[{"separador":True},
                {"texto":"Reiniciar Gurim Effects","icone":"view-refresh","acao":self.reiniciar_app},
                {"texto":"Encerrar Gurim Effects","icone":"application-exit","acao":janela.destroy}]
        return itens

    def escolher_pela_bandeja(self,seletor,tipo,nome):
        if not seletor.set_active_id(nome):
            self.atualizar()
            if not seletor.set_active_id(nome):
                return
        # A saída troca sozinha (trocar_saida_padrao); o microfone só vale ao reaplicar.
        if tipo=="sources" and self.sessao.proc and nome!=self.ativos[0]:
            self.ligar()

    def reiniciar_app(self):
        self.reiniciar=True
        self.get_toplevel().destroy()

    def inicio(self,w):
        if self.silenciar_autostart:
            return
        try:
            configurar_autostart(self.desktop,w.get_active())
            mensagem="Gurim Effects iniciará na bandeja no próximo login." if w.get_active() else "Inicialização automática desativada."
            self.estado.set_text(mensagem)
        except (OSError,ValueError,GLib.Error) as erro:
            self.silenciar_autostart=True
            try:
                w.set_active(autostart_ativo(self.desktop))
            finally:
                self.silenciar_autostart=False
            self.estado.set_text(f"Inicialização automática: {erro}"[:180])
