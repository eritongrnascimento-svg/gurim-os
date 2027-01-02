import gi
gi.require_version("Gtk","3.0")
from gi.repository import Gtk, GdkPixbuf, Gio
from grafo import BANDAS,CURVAS,PLUGINS,construir,configuracao,localizar
from pathlib import Path
from identidade import ICONE, ICONE_TEMA
from integracao_desktop import inicio_com_a_sessao, sessao_abrindo
import os, sys
sys.path.append("/usr/lib/gurim")
try:
    import gurim_aparencia as AP
except ModuleNotFoundError:
    AP=None
try:
    import gurim_motor as MOTOR
except ModuleNotFoundError:
    MOTOR=None

from gi.repository import GLib
TEMAS={
 "Gaturamo":("#0A1430","#1F3F8F","#E8ECF6","#F6B800"),
 "Ametista":("#160D2A","#4B2A86","#EEE8FA","#F6B800"),
 "Céu":("#0B2350","#2E6BD6","#EAF3FF","#7FD4FF"),
 "Noite":("#070709","#1A1A22","#EDEDF2","#F6B800"),
 "Mata":("#081C16","#17573F","#E6F5EE","#F6B800"),
 "Claro":("#F3F4F8","#DCE3F5","#0C1A42","#1F3F8F")}
PREF=Path(GLib.get_user_config_dir())/"gurim-effects"/"tema"
SECUNDARIA=dict(zip(TEMAS,("#3B6FE0","#B98CFF","#F6B800","#FF7A3D","#4FD18B","#E0A300")))
def estilo(nome,menta=False):
    fundo,final,cor,destaque=TEMAS[nome]
    segunda=SECUNDARIA[nome]
    if menta:
        destaque="#08765d" if nome=="Claro" else "#68f1c3"
    suave,vidro=("#465774","rgba(255,255,255,.55)") if nome=="Claro" else ("#d2def2","rgba(0,0,0,.13)")
    return f"""
    @define-color gurim_fundo {fundo};
    .efeitos headerbar {{background:{fundo};color:{cor};border:0;box-shadow:none;min-height:42px;}}
    .efeitos headerbar stackswitcher button,.efeitos headerbar .menu-app {{background:none;border:0;border-radius:0;border-bottom:2px solid transparent;box-shadow:none;color:{cor};padding:6px 14px;}}
    .efeitos headerbar stackswitcher button:checked {{border-color:{destaque};color:{cor};}}
    .efeitos headerbar label,.efeitos headerbar image {{text-shadow:none;}}
    .efeitos headerbar button.titlebutton {{background:none;border:none;box-shadow:none;color:{cor};}}
    .efeitos headerbar button.titlebutton.close image {{color:#ff605c;}}
    .efeitos headerbar button.titlebutton.minimize image {{color:#e8ad00;}}
    .efeitos headerbar button.titlebutton.maximize image {{color:#28ba63;}}
    .efeitos headerbar button.titlebutton image {{opacity:0;}}
    .efeitos headerbar button.titlebutton:hover image {{opacity:1;color:#202030;}}
    .efeitos headerbar button.titlebutton {{min-width:20px;padding:0;}}
    .efeitos headerbar button.titlebutton.close {{background:radial-gradient(circle closest-side,#f05448 65%,transparent 72%);}}
    .efeitos headerbar button.titlebutton.minimize {{background:radial-gradient(circle closest-side,#f6b800 65%,transparent 72%);}}
    .efeitos headerbar button.titlebutton.maximize {{background:radial-gradient(circle closest-side,#57cc36 65%,transparent 72%);}}
    .efeitos headerbar .marca {{color:{destaque};}}
    .gurim {{background:linear-gradient(160deg,{fundo},{final});}}
    .gurim * {{color:{cor}; text-shadow:none; font-family: "Inter",sans-serif; font-size:14px;}}
    .gurim .titulo {{font-family:"Inter Display",Inter,sans-serif;font-weight:700;font-size:25px;}}
    .gurim .mono {{font-family:"JetBrains Mono",monospace;font-size:11px;letter-spacing:1px;color:{destaque};font-weight:bold;}}
    .gurim .nota {{color:{suave};font-size:13px;}}
    .gurim .vidro,.gurim button {{background:{vidro};border:1px solid alpha({suave},.26);border-radius:4px;box-shadow:none;padding:9px 14px;}}
    .gurim .vidro {{background:transparent;border:none;padding:8px 28px;}}
    .gurim .topo {{padding:22px 28px 0;}}
    .gurim .rodape {{padding:16px 28px;background:mix(alpha({fundo},.62),alpha({destaque},.62),.05);border-top:1px solid alpha({cor},.13);}}
    .gurim button {{background:none;padding:6px 12px;}}
    .gurim button:checked {{background:alpha({destaque},.1);border-color:alpha({destaque},.45);box-shadow:inset 0 -2px {destaque};}}
    .gurim button:hover {{border-color:{destaque};}}
    .gurim button:focus {{outline:2px solid {destaque};outline-offset:1px;}}
    .gurim .principal {{background:{destaque};}}
    .gurim .principal label {{color:{fundo};font-weight:bold;}}
    .gurim .aba {{background:none;border:0;border-bottom:2px solid transparent;border-radius:0;}}
    .gurim button.aba:checked {{background:transparent;border-color:{destaque};}}
    .gurim .aba:checked label {{color:{destaque};}}
    .gurim scale trough {{background:alpha({suave},.3);border:0;}}
    .gurim scale highlight,.gurim scale slider {{background:{destaque};border:none;box-shadow:none;}}
    .gurim scale highlight {{background:linear-gradient(90deg,{segunda},{destaque});}}
    .gurim scale.vertical highlight {{background:linear-gradient(0deg,{segunda},{destaque});}}
    .gurim scale slider {{min-width:12px;min-height:12px;border-radius:99px;}}
    .gurim check:not(:checked) {{border:1px solid alpha({suave},.6);background:{vidro};}}
    .gurim viewport,.gurim scrolledwindow {{background:transparent;}}
    .gurim combobox window * {{color:{cor};background:{fundo};}}
    .gurim levelbar trough,.gurim levelbar block.empty {{background:alpha({fundo},.55);border:1px solid alpha({cor},.1);}}
    .gurim levelbar block.filled {{background:{destaque};}}
    .gurim scale value {{font-family:monospace;font-size:12px;}}
    """
def caixa(vertical=False,espaco=12):
    return Gtk.Box(orientation=Gtk.Orientation.VERTICAL if vertical else Gtk.Orientation.HORIZONTAL,spacing=espaco)
def por(pai,w,classe=None,expandir=False):
    if classe:
        w.get_style_context().add_class(classe)
    pai.pack_start(w,expandir,True,0)
    return w
def texto(pai,s,classe=None,expandir=False):
    return por(pai,Gtk.Label(label=s,xalign=0),classe,expandir)
def opcoes(pai,nomes,acao,classe=None):
    linha=por(pai,caixa(False,6))
    grupo=[]
    for nome in nomes:
        b=por(linha,Gtk.RadioButton.new_with_label_from_widget(grupo[0] if grupo else None,nome),classe,True)
        b.set_mode(False)
        b.connect("toggled",lambda w: acao(w.get_label()) if w.get_active() else None)
        grupo.append(b)
    return grupo

from painel import Recursos
from grafo import MOTORES, projeto
class Painel(Gtk.Box,Recursos):
    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL,spacing=16)
        self.get_style_context().add_class("gurim")
        self.get_style_context().add_class("gurim-fundo")   # some quando a janela é translúcida ou de vidro

        self.css=Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_screen(self.get_screen(),self.css,600)
        barra=por(self,caixa(),"topo")
        texto(barra,"Gurim Effects","titulo",True)
        topo=barra
        self.menu=Gtk.MenuButton(image=Gtk.Image.new_from_icon_name("open-menu-symbolic",Gtk.IconSize.BUTTON))
        self.menu.get_style_context().add_class("menu-app")
        self.menu.set_tooltip_text("Temas, aparência e informações do aplicativo")
        pop=Gtk.Popover.new(self.menu)
        op=caixa(True,6)
        op.set_border_width(12)
        pop.add(op)
        op.add(Gtk.Label(label="Tema do aplicativo"))
        self.botoes={}
        try:
            inicial=PREF.read_text().strip()
        except (OSError,UnicodeError):
            inicial="Gaturamo"
        grupo=None
        for nome in TEMAS:
            b=Gtk.RadioButton.new_with_label_from_widget(grupo,nome)
            grupo=b
            op.add(b)
            self.botoes[nome]=b
            b.set_active(nome==inicial)
        if inicial not in TEMAS:
            inicial="Gaturamo"
            self.botoes[inicial].set_active(True)
        for b in self.botoes.values():
            b.connect("toggled",self.tema)
        self.seguir=Gtk.CheckButton(label="Claro e escuro como o sistema")
        self.seguir.set_tooltip_text("No tema claro do sistema, usa o tema Claro. No escuro, o tema escolhido acima.")
        try:
            segue=PREF.with_name("seguir").read_text().strip()!="0"
        except (OSError,UnicodeError):
            segue=inicial!="Claro"   # quem já tinha escolhido o Claro continua nele
        self.seguir.set_active(segue and MOTOR is not None)
        self.seguir.set_no_show_all(MOTOR is None)
        op.add(self.seguir)
        self.seguir.connect("toggled",self.alternar_seguir)
        if MOTOR:
            MOTOR.ao_mudar(lambda _escuro:self.aparencia(self.nome_tema))
        self.menta=Gtk.CheckButton(label="Destaque verde-menta")
        op.add(self.menta)
        try:
            self.menta.set_active(PREF.with_name("menta").read_text().strip()=="1")
        except (OSError,UnicodeError):
            pass
        self.menta.connect("toggled",self.alternar_menta)
        if AP:
            op.add(Gtk.Separator())
            aparencia=Gtk.ModelButton(text="Aparência da janela…")
            aparencia.connect("clicked",lambda *_:AP.dialogo(self.get_toplevel()))
            op.add(aparencia)
        op.add(Gtk.Separator())
        self.menu_sobre=Gtk.ModelButton(text="Sobre o Gurim Effects")
        self.menu_sobre.connect("clicked",self.abrir_sobre)
        op.add(self.menu_sobre)
        self.menu.set_popover(pop)
        op.show_all()
        self.aparencia(inicial)
        self.paginas=Gtk.Stack()
        self.paginas.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.paginas.set_transition_duration(160)
        por(self,self.paginas,None,True)
        mic=caixa(True,14)
        eq=caixa(True,14)
        self.paginas.add_titled(mic,"Microfone","Microfone")
        self.paginas.add_titled(eq,"Saída do sistema","Saída do sistema")
        self.motor="Sem IA"
        self.rede=0
        card=por(mic,caixa(True),"vidro")
        texto(card,"01   /   REDUÇÃO DE RUÍDO","mono")
        self.motores=opcoes(card,MOTORES,self.escolher)
        self.dica=texto(card,"Somente filtros leves. Ideal para começar com pouco processamento.","nota")
        card=por(mic,caixa(True),"vidro")
        texto(card,"02   /   ZUMBIDO ELÉTRICO","mono")
        self.redes=opcoes(card,["Desligado","60 Hz","50 Hz"],lambda s:setattr(self,"rede",0 if s=="Desligado" else int(s[:2])))
        texto(card,"Use 60 Hz para a rede brasileira. O filtro aprende o zumbido nas pausas da fala e tira também os múltiplos, até 4 kHz.","nota")
        card=por(mic,caixa(True),"vidro")
        texto(card,"03   /   VOZ","mono")
        linha=por(card,caixa())
        self.graves=por(linha,Gtk.CheckButton(label="Reduzir vibrações graves"),None,True)
        self.graves.set_active(True)
        texto(linha,"Clareza (dB)")
        self.presenca=por(linha,Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL,0,6,1),None,True)
        self.presenca.set_value(2)
        self.presenca.set_value_pos(Gtk.PositionType.RIGHT)
        card=por(eq,caixa(True),"vidro",True)
        faixa=por(card,caixa())
        self.rotulo=texto(faixa,"EQUALIZADOR   /   NEUTRO","mono",True)
        self.loudness=por(faixa,Gtk.ToggleButton(label="Loudness"))
        self.loudness.set_tooltip_text("Compensação de graves e voz em volume baixo e compressão em volume alto.")
        linha=self.presets_eq=por(card,caixa())
        for nome in CURVAS:
            por(linha,Gtk.Button(label=nome),None,True).connect("clicked",self.curva)
        scroll=por(card,Gtk.ScrolledWindow(),None,True)
        scroll.set_policy(Gtk.PolicyType.AUTOMATIC,Gtk.PolicyType.NEVER)
        scroll.set_min_content_height(185)
        faixas=self.faixas=caixa(False,6)
        scroll.add(faixas)
        self.ganhos=[]
        for hz in BANDAS:
            coluna=por(faixas,caixa(True,6),None,True)
            s=por(coluna,Gtk.Scale.new_with_range(Gtk.Orientation.VERTICAL,-9,9,1),None,True)
            s.set_inverted(True)
            s.set_value(0)
            s.add_mark(0,Gtk.PositionType.LEFT,None)
            s.connect("value-changed",lambda w:self.rotulo.set_text("EQUALIZADOR   /   PERSONALIZADO"))
            self.ganhos.append(s)
            texto(coluna,str(hz) if hz<1000 else str(hz//1000)+"k","mono").set_xalign(.5)
        texto(card,"Frequências em Hz  ·  Ajustes em dB  ·  Margem automática para reforços","nota")
        rodape=por(self,caixa(),"rodape")
        self.estado=texto(rodape,"Nenhum dispositivo conectado. O áudio do sistema permanece intacto.","nota",True)
        self.estado.set_line_wrap(True)
        self.estado.set_max_width_chars(58)
        self.iniciar_recursos(mic,eq,topo,rodape,PREF.parent)

    def alternar_seguir(self,b):
        self.aparencia(self.nome_tema)
        try:
            PREF.parent.mkdir(parents=True,exist_ok=True)
            PREF.with_name("seguir").write_text(str(int(b.get_active())))
        except OSError:
            self.estado.set_text("Escolha aplicada apenas nesta sessão.")

    def em_uso(self,nome):
        """O tema que vale agora: com o sistema claro, o Claro; com o escuro, o escolhido."""
        if not MOTOR or not self.seguir.get_active():
            return nome
        if not MOTOR.escuro():
            return "Claro"
        return "Gaturamo" if nome=="Claro" else nome

    def alternar_menta(self,b):
        self.aparencia(self.nome_tema)
        try:
            PREF.parent.mkdir(parents=True,exist_ok=True)
            PREF.with_name("menta").write_text(str(int(b.get_active())))
        except OSError:
            self.estado.set_text("Destaque aplicado apenas nesta sessão.")

    def aparencia(self,nome):
        self.nome_tema=nome
        usado=self.em_uso(nome)
        self.css.load_from_data(estilo(usado,self.menta.get_active()).encode())
        self.menu.set_tooltip_text("Tema: "+usado+"  ·  Aparência da janela")

    def tema(self,b):
        if b.get_active():
            # tema escolhido à mão que não combina com o sistema: vale a escolha
            if MOTOR and self.seguir.get_active() and (b.get_label()=="Claro")==MOTOR.escuro():
                self.seguir.set_active(False)
            self.aparencia(b.get_label())
            if self.menu.get_popover().get_mapped():
                self.menu.get_popover().popdown()
            try:
                PREF.parent.mkdir(parents=True,exist_ok=True)
                PREF.write_text(b.get_label())
            except OSError:
                self.estado.set_text("Tema aplicado apenas nesta sessão.")

    def abrir_sobre(self, _):
        self.paginas.set_visible_child_name("Sobre")
        popover=self.menu.get_popover()
        if popover.get_mapped():
            popover.popdown()

    def escolher(self,nome):
        self.motor=nome
        msg={"Sem IA":"Somente filtros leves. Ideal para começar com pouco processamento.",
             "RNNoise":"Redução contínua sem fechar o microfone entre palavras.",
             "DeepFilterNet":"Limpeza adaptativa. Protege a fala e intensifica a redução de ruído nas pausas.",
             "RNNoise + DeepFilterNet":"Trata chiado e ruído ambiente. Escolha 50 ou 60 Hz se houver zumbido elétrico."}[nome]
        try:
            for filtro in MOTORES[nome]:
                localizar(filtro)
        except ValueError as e:
            msg=str(e)
        self.dica.set_text(msg)

    def gerar(self):
        return projeto(self.dados())

    def curva(self,b):
        self.resolucao.set_active(0)
        for s,g in zip(self.ganhos,CURVAS[b.get_label()]):
            s.set_value(g)
        self.rotulo.set_text("EQUALIZADOR   /   "+b.get_label().upper())

    def salvar(self,b):
        try:
            dados=self.gerar()
            d=Gtk.FileChooserDialog(title="Salvar os dois ajustes",transient_for=self.get_toplevel(),action=Gtk.FileChooserAction.SAVE)
            d.add_buttons("Cancelar",Gtk.ResponseType.CANCEL,"Salvar",Gtk.ResponseType.OK)
            d.set_current_name("gurim-effects.conf")
            ok=d.run()==Gtk.ResponseType.OK
            nome=d.get_filename()
            d.destroy()
            if ok and nome:
                with Path(nome).open("x",encoding="utf8") as f:
                    f.write(dados)
                self.estado.set_text("Configuração salva. Nenhum efeito foi ativado.")
        except FileExistsError:
            self.estado.set_text("Arquivo existente. Escolha outro nome.")
        except (ValueError,OSError) as e:
            self.estado.set_text(str(e))

def janela():
    w=Gtk.Window(title="Gurim Effects")
    w.get_style_context().add_class("efeitos")
    w.set_default_size(960,660)
    painel=Painel()
    barra=Gtk.HeaderBar(show_close_button=True)
    barra.set_decoration_layout(":minimize,maximize,close")
    barra.set_custom_title(Gtk.StackSwitcher(stack=painel.paginas))
    barra.pack_end(painel.menu)
    tema=Gtk.IconTheme.get_default()
    try:
        imagem=tema.load_icon(ICONE_TEMA,96,0)
        w.set_icon(imagem)
        marca=Gtk.Image.new_from_pixbuf(tema.load_icon(ICONE_TEMA,24,0))
    except GLib.Error:
        if ICONE.is_file():
            w.set_icon_from_file(str(ICONE))
            marca=Gtk.Image.new_from_pixbuf(GdkPixbuf.Pixbuf.new_from_file_at_size(str(ICONE),24,24))
        else:
            marca=Gtk.Image.new_from_icon_name("audio-input-microphone-symbolic",Gtk.IconSize.LARGE_TOOLBAR)
            marca.get_style_context().add_class("marca")
    barra.pack_start(marca)
    if MOTOR:
        MOTOR.aplicar(w)   # passa a escutar a troca de claro e escuro do sistema
    if AP:
        AP.preparar(w,barra,"efeitos",cores=False)
        AP.adicionar(w,painel)
    else:
        w.set_titlebar(barra)
        w.add(painel)
    return w,painel

def abrir():
    argumentos=sys.argv[1:]
    na_bandeja=inicio_com_a_sessao(argumentos)
    instancia=Gio.Application(application_id="io.github.gurim.Effects")
    try:
        instancia.register(None)
    except GLib.Error:
        instancia=None
    if instancia and instancia.get_is_remote():
        if not na_bandeja and ("--janela" in argumentos or not sessao_abrindo()):
            instancia.activate()
        return
    w,painel=janela()
    if instancia:
        instancia.connect("activate",lambda _:w.present())
    def fechar(*_):
        if painel.bandeja.get_active() and painel.icone and painel.icone.registrada:
            w.hide()
            return True
        return False
    def fim(*_):
        painel.fechar_bandeja()
        painel.trava.parar()
        painel.desligar(guardar=False)
        Gtk.main_quit()
    w.connect("delete-event",fechar)
    w.connect("destroy",fim)
    if na_bandeja:
        # tudo pronto por dentro; a janela só aparece pelo ícone da bandeja
        w.forall(lambda filho:filho.show_all())
    else:
        w.show_all()
    painel.carregar_bandeja()
    if na_bandeja:
        try:
            painel.iniciar_na_bandeja()
        except GLib.Error:
            w.show_all()
    painel.restaurar_efeitos()
    Gtk.main()
    if getattr(painel,"reiniciar",False):
        # Depois de liberar o nome D-Bus e os dispositivos virtuais, abre de novo.
        if instancia:
            instancia.quit()
        script=str(Path(__file__).resolve().with_name("gurim-effects"))
        os.execv(sys.executable,[sys.executable,"-B",script,"--janela"])
