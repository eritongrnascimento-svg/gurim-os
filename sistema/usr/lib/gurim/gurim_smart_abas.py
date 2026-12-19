"""Abas GTK do Gurim Smart. Consultas e operações lentas fora da thread gráfica."""
import subprocess
import threading
from gi.repository import Gtk, GLib, Pango
import gurim_smart_dispositivos as D

PACOTES = {
    "ipp-usb": "Impressoras e multifuncionais USB com IPP",
    "sane-airscan": "Scanners de rede eSCL e WSD",
    "hplip": "Impressoras e multifuncionais HP",
    "printer-driver-gutenprint": "Modelos Epson, Canon e outros",
    "printer-driver-brlaser": "Brother laser compatíveis",
    "printer-driver-escpr": "Epson ESC/P-R",
    "printer-driver-splix": "Samsung e Xerox SPL",
    "printer-driver-all": "Coleção de drivers de impressão do Ubuntu",
    "bluez": "Bluetooth",
    "libinput-tools": "Diagnóstico de mouse, teclado e touchpad",
}


class Seletor(Gtk.Button):
    """Lista renovada ao abrir. A seleção só é aplicada pelo botão Aplicar."""
    def __init__(self, janela, tipo, titulo, tarefa, rotulo):
        super().__init__(hexpand=True)
        self.janela, self.tipo, self.titulo = janela, tipo, titulo
        self.tarefa, self.rotulo = tarefa, rotulo
        self.escolha = ""
        self.itens = {}
        self.get_style_context().add_class("seletor")
        caixa = Gtk.Box(spacing=10)
        self.texto = rotulo("Escolha um dispositivo")
        self.texto.set_ellipsize(Pango.EllipsizeMode.END)
        caixa.pack_start(self.texto, True, True, 0)
        caixa.pack_end(Gtk.Image.new_from_icon_name("pan-down-symbolic", Gtk.IconSize.BUTTON), False, False, 0)
        self.add(caixa)
        self.connect("clicked", self.abrir)

    def definir(self, itens, escolha):
        self.itens = itens
        self.escolha = escolha if escolha in itens else ""
        texto = itens.get(self.escolha, "Escolha um dispositivo" if itens else "Nenhum dispositivo disponível")
        self.texto.set_text(texto)
        self.set_tooltip_text(texto)

    def get_active_id(self):
        return self.escolha

    def abrir(self, *_):
        self.tarefa(lambda: consultar(self.tipo), self.exibir)

    def exibir(self, itens):
        self.definir(itens, self.escolha)
        d = Gtk.Dialog(transient_for=self.janela, modal=True, destroy_with_parent=True,
                       title=self.titulo, use_header_bar=True, resizable=False)
        d.get_style_context().add_class("gsm")
        d.set_default_size(min(620, max(320, self.janela.get_size()[0]-48)), -1)
        lista = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin=14)
        rolagem = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER,
                                    propagate_natural_height=True, max_content_height=420)
        rolagem.add(lista)
        d.get_content_area().add(rolagem)
        def escolher(_, nome):
            self.definir(itens, nome)
            d.response(Gtk.ResponseType.OK)
        if not itens:
            lista.add(self.rotulo("Nenhum dispositivo disponível.", "sub"))
        for nome, titulo in itens.items():
            b = Gtk.Button()
            b.get_style_context().add_class("seletor")
            caixa = Gtk.Box(spacing=10)
            indicador = self.rotulo("✓" if nome == self.escolha else "  ", "ok")
            indicador.set_width_chars(2)
            caixa.pack_start(indicador, False, False, 0)
            texto = self.rotulo(titulo.replace("  ·  Padrão atual", "\nPadrão atual"), wrap=True)
            texto.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
            texto.set_max_width_chars(60)
            caixa.pack_start(texto, True, True, 0)
            b.add(caixa)
            b.connect("clicked", escolher, nome)
            lista.add(b)
        lista.show_all()
        altura = lista.get_preferred_height_for_width(540)[1]
        rolagem.set_min_content_height(min(420, max(84, altura + 32)))
        d.show_all()
        d.run()
        d.destroy()


def consultar(tipo):
    itens = D.listar(tipo)
    try:
        padrao = D.atual(tipo)
    except (OSError, RuntimeError, subprocess.SubprocessError):
        padrao = None
    if padrao in itens:
        itens[padrao] += "  ·  Padrão atual"
    return itens


def montar(janela, celular, rotulo, botao, card):
    abas = Gtk.Notebook(scrollable=True, show_border=False)
    janela.add(abas)
    abas.append_page(celular, Gtk.Label(label="Celular"))
    janela.abas = abas

    def linha(*itens):
        caixa = Gtk.Box(spacing=10)
        for w in itens:
            caixa.pack_start(w, w.get_hexpand(), True, 0)
        return caixa

    def confirmar(titulo, detalhe):
        d = Gtk.MessageDialog(transient_for=janela, modal=True, text=titulo,
                              message_type=Gtk.MessageType.QUESTION, buttons=Gtk.ButtonsType.OK_CANCEL)
        d.format_secondary_text(detalhe)
        d.set_default_response(Gtk.ResponseType.CANCEL)
        ok = d.run() == Gtk.ResponseType.OK
        d.destroy()
        return ok

    def pagina(aba, titulo, descricao, tipos=()):
        rolagem = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        corpo = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin=20)
        rolagem.add(corpo)
        abas.append_page(rolagem, Gtk.Label(label=aba))
        def incluir(w):
            corpo.pack_start(w, False, False, 0)
        incluir(rotulo(titulo, "titulo", wrap=True))
        incluir(rotulo(descricao, "sub", wrap=True))
        estado = rotulo("", "sub", wrap=True, selecionavel=True)
        estado.set_hexpand(True)
        seletores = {}
        chaves = {}
        def tarefa(funcao, fim=None):
            corpo.set_sensitive(False)
            estado.set_text("Aguarde…")
            def concluir(valor, erro):
                corpo.set_sensitive(True)
                estado.set_text(erro or "")
                if not erro:
                    if fim:
                        fim(valor)
                    else:
                        estado.set_text(valor or "Concluído.")
                return False
            def rodar():
                try:
                    GLib.idle_add(concluir, funcao(), None)
                except Exception as e:
                    GLib.idle_add(concluir, None, str(e))
            threading.Thread(target=rodar, daemon=False).start()

        def abrir(*args):
            try:
                subprocess.Popen(args)
            except OSError as e:
                estado.set_text(str(e))

        def buscar():
            dados = D.ler()
            opcoes, avisos = {}, []
            for tipo in tipos:
                try:
                    opcoes[tipo] = consultar(tipo)
                except Exception as e:
                    avisos.append(str(e))
                    opcoes[tipo] = {}
            return dados, opcoes, avisos

        def preencher(resultado):
            dados, opcoes, avisos = resultado
            for tipo, itens in opcoes.items():
                c = seletores[tipo]
                salvo = dados.get(tipo, {})
                if salvo.get("id") and salvo["id"] not in itens:
                    avisos.append("Indisponível: " + salvo["id"])
                atual = next((k for k, v in itens.items() if v.endswith((" ·  Principal", " ·  Padrão atual"))), "")
                c.definir(itens, salvo["id"] if salvo.get("id") in itens else atual)
                for k, w in chaves[tipo].items():
                    w.set_active(salvo.get(k, k != "servidor"))
            estado.set_text("\n".join(avisos))

        def atualizar():
            tarefa(buscar, preencher)

        def aplicar(tipo):
            nome = seletores[tipo].get_active_id()
            if not nome:
                estado.set_text("Selecione um dispositivo disponível.")
                return
            escolha = {k: w.get_active() for k, w in chaves[tipo].items()}
            escolha["id"] = nome
            if tipo == "impressora":
                if not escolha["global"]:
                    escolha["servidor"] = True
                if escolha["servidor"] and not confirmar("Alterar o padrão do servidor CUPS?",
                        "A mudança pode afetar outras contas e exigir autorização. Preferências próprias dos aplicativos têm prioridade."):
                    return
            def salvar():
                with trava:
                    dados = D.ler()
                    D.aplicar(tipo, escolha)
                    dados[tipo] = escolha
                    D.salvar(dados)
                return "Padrão aplicado" + (" e salvo para o login." if escolha["login"] else " sem reaplicar no login.")
            tarefa(salvar)

        if tipos:
            incluir(linha(estado, botao("ATUALIZAR", "contorno", ao_clicar=atualizar)))
        else:
            incluir(estado)
        for tipo in tipos:
            titulo_tipo = {"tela": "Monitor ou TV principal", "sink": "Saída de som",
                           "source": "Microfone ou entrada", "impressora": "Impressora padrão"}[tipo]
            c = Seletor(janela, tipo, titulo_tipo, tarefa, rotulo)
            seletores[tipo] = c
            c.get_accessible().set_name(titulo_tipo)
            global_ = Gtk.CheckButton(label="Global · incluir aplicativos", active=True)
            login = Gtk.CheckButton(label="Restaurar no login", active=True)
            chaves[tipo] = {"global": global_, "login": login}
            extras = []
            if tipo == "impressora":
                servidor = Gtk.CheckButton(label="Também alterar o padrão do servidor CUPS")
                chaves[tipo]["servidor"] = servidor
                global_.connect("toggled", lambda w: servidor.set_visible(w.get_active()))
                extras.append(servidor)
            incluir(card(titulo_tipo, linha(c, botao("APLICAR", "primario",
                        ao_clicar=lambda t=tipo: aplicar(t))), linha(global_, login), *extras, destaque=True))

        if aba == "Telas":
            incluir(card("Configurações do Plasma",
                rotulo("Ajuste resolução, escala, orientação, posição e frequência. Depois, atualize a lista de telas.", "sub", wrap=True),
                linha(botao("CONFIGURAR TELAS", "contorno", ao_clicar=lambda: abrir("kcmshell6", "kcm_kscreen")))))
        elif aba == "Áudio":
            def corrigir():
                if confirmar("Reiniciar o áudio e restaurar a configuração de fábrica?",
                        "Chamadas e gravações serão interrompidas. As pastas pessoais de PipeWire, Pulse e WirePlumber serão guardadas em backup."):
                    def reparar():
                        with trava:
                            return D.reparar()
                    tarefa(reparar)
            incluir(card("Manutenção",
                rotulo("Se o áudio parou após uma atualização, restaure as configurações pessoais. O reparo preserva os arquivos do sistema.", "sub", wrap=True),
                linha(botao("VOLUME E PERFIS", "contorno", ao_clicar=lambda: abrir("kcmshell6", "kcm_pulseaudio")),
                      botao("REPARAR ÁUDIO", "contorno", ao_clicar=corrigir))))
        elif aba == "Impressão":
            def teste():
                nome = seletores["impressora"].get_active_id()
                if not nome:
                    estado.set_text("Escolha a impressora para o teste.")
                elif confirmar("Imprimir uma página em "+nome+"?", "Uma folha com cores, tons de cinza e a marca Gurim OS."):
                    tarefa(lambda: D.imprimir(nome))
            incluir(card("Impressoras e scanners",
                linha(botao("ADICIONAR OU CONFIGURAR", "contorno", ao_clicar=lambda: abrir("system-config-printer")),
                      botao("DIGITALIZAR", "contorno", ao_clicar=lambda: abrir("skanpage"))),
                linha(botao("DIAGNÓSTICO", "contorno", ao_clicar=lambda: tarefa(D.diagnostico)),
                      botao("PÁGINA DE TESTE", "contorno", ao_clicar=teste))))
        else:
            botoes = {}
            def instalados():
                linhas = D.executar("dpkg-query", "-W", "-f=" + "${Package} ${db:Status-Abbrev}\n")
                return {l.split()[0] for l in linhas.splitlines() if l.strip().endswith(" ii")}
            def marcar(nomes):
                for nome, b in botoes.items():
                    b.set_label("INSTALADO" if nome in nomes else "INSTALAR")
                    b.set_sensitive(nome not in nomes)
            def instalar(pacote):
                if confirmar("Instalar "+pacote+"?", "O APT usará as fontes configuradas no sistema e poderá instalar dependências. É necessária autorização."):
                    def instalar_apt():
                        D.executar("pkexec", "/usr/bin/apt-get", "install", "-y", "--no-remove",
                                   "--install-recommends", pacote, limite=900)
                        return instalados()
                    def pronto(nomes):
                        marcar(nomes)
                        estado.set_text(pacote+" instalado. Reconecte o dispositivo.")
                    tarefa(instalar_apt, pronto)
            for pacote, descricao in PACOTES.items():
                texto = rotulo(descricao, "sub", wrap=True)
                texto.set_hexpand(True)
                botoes[pacote] = botao("INSTALAR", "contorno", ao_clicar=lambda p=pacote: instalar(p))
                incluir(card(pacote, linha(texto, botoes[pacote])))
            abas.connect("switch-page", lambda _, pagina, i: tarefa(instalados, marcar)
                         if pagina == rolagem and corpo.get_sensitive() else None)
        if tipos:
            abas.connect("switch-page", lambda _, pagina, i: atualizar()
                         if pagina == rolagem and corpo.get_sensitive() else None)

    trava = threading.Lock()
    pagina("Telas", "Monitores e telas",
           "Escolha a tela principal. No modo global, a dock e a ilha do Plasma acompanham a escolha. Aplicativos podem lembrar outra tela.", ("tela",))
    pagina("Áudio", "Dispositivos de áudio",
           "O modo global também redireciona o áudio dos aplicativos abertos. Desative para mudar só o padrão do sistema. Aplicativos com saída própria podem ignorá-lo.", ("sink", "source"))
    pagina("Impressão", "Impressoras e scanners",
           "Global define a fila pessoal usada pelos aplicativos CUPS. Desative para mudar só o padrão do servidor, que pode afetar outras contas.", ("impressora",))
    pagina("Drivers", "Drivers de periféricos",
           "Tente configurar a impressora com IPP primeiro. Se precisar de um driver, escolha o pacote compatível. Nenhum repositório será adicionado.")
    for pagina_gtk in abas.get_children():
        abas.child_set_property(pagina_gtk, "tab-expand", True)
