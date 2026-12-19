"""Gurim Archive: visual (CSS do vidro fino), peças da interface e diálogos (senha, compactar,
extrair para, informações, confirmações)."""
import os

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
gi.require_version("Pango", "1.0")
from gi.repository import GdkPixbuf, Gtk, Pango  # noqa: E402

import gurim_archive_formatos as F  # noqa: E402
import gurim_archive_motor as A  # noqa: E402

CSS = """
.garq { background-color: @m_pagina; color: @m_texto; }
.garq.opaco { background-color: @m_opaco; }
.garq headerbar { background: transparent; border: none; box-shadow: none; min-height: 40px; padding: 0 6px; }
.garq.opaco headerbar { background-color: @m_opaco; background-image: none; }
.garq headerbar .title { color: @m_texto; font-weight: 700; }
.garq headerbar .subtitle { color: @m_fraco; font-family: "JetBrains Mono", monospace; font-size: 8pt;
    letter-spacing: 1px; }
.garq headerbar button, .garq headerbar label { color: @m_texto; }
.garq .mono { font-family: "IBM Plex Mono", "JetBrains Mono", monospace; font-size: 8pt; letter-spacing: 2px;
    color: @m_fraco; font-feature-settings: "tnum"; }
.garq .titulo-grande { font-family: "Inter Display", Inter, sans-serif; font-size: 22pt; font-weight: 800;
    letter-spacing: -0.3px; color: @m_texto; }
.garq .suave { color: @m_suave; }
.garq .perigo { color: @m_perigo; }
.garq .ok { color: @m_ok; }
.garq button { border-radius: 4px; }
.garq button.plano { background: none; border: 1px solid transparent; box-shadow: none; color: @m_texto;
    padding: 3px 5px; min-height: 22px; min-width: 22px; }
.garq button.plano:hover { background-color: @m_card2; border-color: @m_linha; }
.garq button.plano:checked { background-color: alpha(@m_destaque, 0.14); border-color: alpha(@m_destaque, 0.55); }
.garq button.plano:disabled { color: @m_fraco; }
.garq button.plano:disabled image { opacity: 0.45; }
.garq button:focus { outline: 2px solid alpha(@m_destaque, 0.8); outline-offset: 1px; }
.garq button.primario { background-image: none; background-color: @m_destaque; color: @m_sobre_destaque;
    border: none; font-weight: 700; padding: 6px 16px; box-shadow: none; }
.garq button.primario label { color: @m_sobre_destaque; }
.garq button.primario:disabled { opacity: 0.5; }
.garq button.secundario { background-image: none; background-color: @m_card2; border: 1px solid @m_linha2;
    color: @m_texto; padding: 6px 14px; box-shadow: none; }
.garq button.secundario label { color: @m_texto; }
.garq button.perigoso { background-image: none; background-color: @m_perigo; color: white; border: none;
    font-weight: 700; padding: 6px 16px; box-shadow: none; }
.garq button.perigoso label { color: white; }
/* barra grande de ferramentas, no jeito do WinRAR */
.garq .ferramentas { border-top: 1px solid @m_linha; border-bottom: 1px solid @m_linha; padding: 4px 8px;
    background-color: @m_card; }
.garq button.ferramenta { background: none; border: 1px solid transparent; box-shadow: none; border-radius: 4px;
    padding: 4px 6px 3px 6px; min-width: 74px; }
.garq button.ferramenta:hover { background-color: @m_card2; border-color: @m_linha; }
.garq button.ferramenta:active, .garq button.ferramenta:checked { background-color: alpha(@m_destaque, 0.14);
    border-color: alpha(@m_destaque, 0.55); }
.garq button.ferramenta label { font-family: "IBM Plex Mono", "JetBrains Mono", monospace; font-size: 7.5pt;
    letter-spacing: 1.5px; color: @m_suave; }
.garq button.ferramenta:hover label { color: @m_texto; }
.garq button.ferramenta:disabled image { opacity: 0.35; }
.garq button.ferramenta:disabled label { color: @m_fraco; }
.garq .separador { background-color: @m_linha; min-width: 1px; margin: 8px 6px; }
/* caminho dentro do arquivo */
.garq .caminho-barra { padding: 4px 8px; border-bottom: 1px solid @m_linha; }
.garq .migalhas button { background: none; border: 1px solid transparent; box-shadow: none; padding: 2px 6px;
    min-height: 20px; color: @m_suave; font-family: "JetBrains Mono", monospace; font-size: 9pt; }
.garq .migalhas button:hover { border-color: @m_linha2; background-color: @m_card2; color: @m_texto; }
.garq .migalhas button.atual { color: @m_texto; font-weight: 700; }
.garq .migalhas label.seta { color: @m_fraco; }
.garq entry, .garq spinbutton { background-image: none; background-color: @m_campo; color: @m_texto;
    border: 1px solid @m_linha2; border-radius: 4px; box-shadow: none; min-height: 26px; }
.garq entry:focus, .garq spinbutton:focus { border-color: @m_destaque; box-shadow: 0 0 0 2px alpha(@m_destaque, 0.25); }
.garq entry.caminho { font-family: "JetBrains Mono", monospace; font-size: 9pt; }
.garq textview, .garq textview text { background-color: @m_campo; color: @m_texto; }
.garq .quadro { border: 1px solid @m_linha2; border-radius: 4px; }
/* lista */
.garq treeview, .garq treeview.view { background-color: transparent; color: @m_texto; }
.garq treeview.view:selected, .garq treeview.view:selected:focus { background-color: alpha(@m_destaque, 0.20);
    color: @m_texto; }
.garq treeview.view header button { background-image: none; background-color: @m_card; border: none;
    border-bottom: 1px solid @m_linha; border-right: 1px solid @m_linha; box-shadow: none; padding: 3px 8px;
    color: @m_fraco; font-family: "IBM Plex Mono", "JetBrains Mono", monospace; font-size: 7.5pt; letter-spacing: 1.5px; }
.garq treeview.view header button:hover { color: @m_texto; background-color: @m_card2; }
.garq treeview.view header button label { color: inherit; }
.garq treeview.view.rubberband, .garq .rubberband { background-color: alpha(@m_destaque, 0.15);
    border: 1px solid @m_destaque; }
.garq scrolledwindow, .garq viewport { background: transparent; border: none; }
.garq .estado { border-top: 1px solid @m_linha; padding: 3px 10px; background-color: @m_card; }
.garq .estado label { font-family: "JetBrains Mono", monospace; font-size: 8pt; color: @m_fraco; }
.garq .aviso { background-color: @m_opaco; border: 1px solid @m_linha2; border-radius: 4px; padding: 8px 10px 8px 14px;
    box-shadow: 0 6px 22px alpha(black, 0.28); color: @m_texto; }
.garq .aviso.erro { border-color: alpha(@m_perigo, 0.7); }
.garq .aviso label { color: @m_texto; }
.garq .cartao { background-color: @m_card; border: 1px solid @m_linha; border-radius: 4px; padding: 12px 14px; }
.garq .cartao.destaque { border-top: 2px solid @m_destaque; }
.garq button.recente { background-image: none; background-color: @m_card; border: 1px solid @m_linha;
    border-radius: 4px; padding: 8px 12px; box-shadow: none; }
.garq button.recente:hover { border-color: alpha(@m_destaque, 0.55); background-color: @m_card2; }
.garq button.recente label { color: @m_texto; }
.garq .rotulo-caminho { font-family: "JetBrains Mono", monospace; font-size: 8pt; color: @m_fraco; }
.garq .soltar { border: 1px dashed @m_linha2; border-radius: 4px; padding: 18px; background-color: @m_card; }
.garq progressbar progress { background-color: @m_marca; background-image: none; border: none; border-radius: 4px;
    min-height: 4px; }
.garq progressbar trough { background-color: @m_linha; border: none; background-image: none; border-radius: 4px;
    min-height: 4px; }
.garq check, .garq radio { background-image: none; border: 1px solid @m_linha2; background-color: @m_campo; }
.garq check:checked, .garq radio:checked { background-color: @m_destaque; border-color: @m_destaque;
    color: @m_sobre_destaque; }
.garq scale trough { background-color: @m_linha; border: none; min-height: 4px; border-radius: 4px; }
.garq scale highlight { background-color: @m_destaque; border-radius: 4px; }
.garq scale slider { background-color: @m_opaco; border: 2px solid @m_destaque; min-width: 14px; min-height: 14px;
    border-radius: 10px; box-shadow: none; background-image: none; }
.garq scale marks, .garq scale mark { color: @m_fraco; font-family: "JetBrains Mono", monospace; font-size: 7.5pt; }
.garq .formatos button { font-family: "JetBrains Mono", monospace; font-size: 8.5pt; letter-spacing: 1px;
    background-image: none; background-color: @m_card; border: 1px solid @m_linha2; box-shadow: none;
    color: @m_suave; padding: 5px 10px; border-radius: 0; }
.garq .formatos button:first-child { border-radius: 4px 0 0 4px; }
.garq .formatos button:last-child { border-radius: 0 4px 4px 0; }
.garq .formatos button:checked { background-color: @m_destaque; border-color: @m_destaque; color: @m_sobre_destaque; }
.garq .formatos button:checked label { color: @m_sobre_destaque; }
.garq .formatos button label { color: inherit; }
.garq .dialog-action-area { margin: 0 18px 16px 18px; }
.garq dialog .dialog-action-area button { padding: 6px 16px; }
.garq .dialog-action-area button:not(.primario):not(.perigoso) { background-image: none;
    background-color: @m_card2; border: 1px solid @m_linha2; color: @m_texto; box-shadow: none; }
.garq .dialog-action-area button:not(.primario):not(.perigoso) label { color: @m_texto; }
.garq combobox button, .garq combobox button.combo { background-image: none; background-color: @m_campo;
    border: 1px solid @m_linha2; color: @m_texto; box-shadow: none; border-radius: 4px; min-height: 26px; }
.garq combobox button label, .garq combobox arrow { color: @m_texto; }
.garq combobox button:hover { border-color: alpha(@m_destaque, 0.55); }
.garq .progresso-janela { padding: 18px; }
"""


# ------------------------------------------------------------------ peças
def rotulo(texto="", classe="", xalign=0.0, wrap=False, elipse=False, selecionavel=False):
    l = Gtk.Label(label=texto, xalign=xalign, selectable=selecionavel)
    if wrap:
        l.set_line_wrap(True)
        l.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
    if elipse:
        l.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
    for c in classe.split():
        l.get_style_context().add_class(c)
    if "mono" in classe.split():
        attrs = Pango.AttrList()
        attrs.insert(Pango.attr_text_transform_new(Pango.TextTransform.UPPERCASE))
        l.set_attributes(attrs)
    return l


def botao(icone, dica, funcao=None, classe="plano"):
    b = Gtk.Button()
    b.set_image(Gtk.Image.new_from_icon_name(icone, Gtk.IconSize.BUTTON))
    b.set_tooltip_text(dica)
    b.set_valign(Gtk.Align.CENTER)
    for c in classe.split():
        b.get_style_context().add_class(c)
    if funcao:
        b.connect("clicked", lambda *_: funcao())
    return b


def botao_texto(texto, classe, funcao=None):
    b = Gtk.Button(label=texto)
    b.get_style_context().add_class(classe)
    if funcao:
        b.connect("clicked", lambda *_: funcao())
    return b


def separador():
    s = Gtk.Separator(orientation=Gtk.Orientation.VERTICAL)
    s.get_style_context().add_class("separador")
    return s


def menu_de(itens):
    """[(texto, funcao) | None (separador)] -> Gtk.Menu"""
    m = Gtk.Menu()
    for it in itens:
        if it is None:
            m.append(Gtk.SeparatorMenuItem())
            continue
        texto, alvo = it[0], it[1]
        mi = Gtk.MenuItem(label=texto, use_underline=False)
        if alvo is None:
            mi.set_sensitive(False)
        else:
            mi.connect("activate", lambda _m, f=alvo: f())
        m.append(mi)
    m.show_all()
    return m


def estilizar(janela):
    sc = janela.get_style_context()
    sc.add_class("garq")
    sc.add_class("opaco")


def pasta_dos_icones():
    aqui = os.path.dirname(os.path.realpath(__file__))
    for p in (os.path.join(aqui, "../../share/gurim/archive/icones"), "/usr/share/gurim/archive/icones"):
        if os.path.isdir(p):
            return os.path.abspath(p)
    return ""


_icones = {}


def imagem_ferramenta(nome, tamanho=32):
    """Ícones próprios da barra (coloridos, os mesmos no claro e no escuro)."""
    chave = (nome, tamanho)
    if chave not in _icones:
        caminho = os.path.join(pasta_dos_icones(), nome + ".svg")
        try:
            _icones[chave] = GdkPixbuf.Pixbuf.new_from_file_at_size(caminho, tamanho, tamanho)
        except Exception:  # noqa: BLE001
            _icones[chave] = None
    pb = _icones[chave]
    if pb is None:
        return Gtk.Image.new_from_icon_name("package-x-generic", Gtk.IconSize.DND)
    return Gtk.Image.new_from_pixbuf(pb)


def ferramenta(nome_icone, texto, dica, funcao):
    b = Gtk.Button()
    b.get_style_context().add_class("ferramenta")
    caixa = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
    caixa.pack_start(imagem_ferramenta(nome_icone), False, False, 0)
    caixa.pack_start(rotulo(texto, "mono", xalign=0.5), False, False, 0)
    b.add(caixa)
    b.set_tooltip_text(dica)
    b.connect("clicked", lambda *_: funcao())
    return b


def dialogo_base(pai, titulo, ok=None, ok_classe="primario", cancelar="Cancelar"):
    d = Gtk.Dialog(title=titulo, transient_for=pai, modal=True, use_header_bar=False)
    estilizar(d)
    if cancelar:
        d.add_button(cancelar, Gtk.ResponseType.CANCEL)
    if ok:
        b = d.add_button(ok, Gtk.ResponseType.OK)
        b.get_style_context().add_class(ok_classe)
        d.set_default_response(Gtk.ResponseType.OK)
        d.botao_ok = b
    caixa = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin=18)
    d.get_content_area().add(caixa)
    d.caixa = caixa
    return d


def confirmar(pai, titulo, texto, ok="Confirmar", perigoso=False):
    d = dialogo_base(pai, titulo, ok, "perigoso" if perigoso else "primario")
    d.caixa.pack_start(rotulo(titulo, "titulo-grande"), False, False, 0)
    d.caixa.pack_start(rotulo(texto, "suave", wrap=True), False, False, 4)
    d.set_default_size(440, -1)
    d.show_all()
    r = d.run()
    d.destroy()
    return r == Gtk.ResponseType.OK


def mensagem(pai, titulo, texto, linhas=None, erro=False):
    d = dialogo_base(pai, titulo, ok=None, cancelar=None)
    d.add_button("Fechar", Gtk.ResponseType.CLOSE)
    d.caixa.pack_start(rotulo(titulo, "titulo-grande"), False, False, 0)
    d.caixa.pack_start(rotulo(texto, "perigo" if erro else "suave", wrap=True), False, False, 4)
    if linhas:
        tv = Gtk.TextView(editable=False, monospace=True, wrap_mode=Gtk.WrapMode.WORD_CHAR, left_margin=8,
                          top_margin=6, bottom_margin=6)
        tv.get_buffer().set_text("\n".join(linhas[:500]))
        sw = Gtk.ScrolledWindow(min_content_height=140, max_content_height=300, propagate_natural_height=True)
        sw.get_style_context().add_class("quadro")
        sw.add(tv)
        d.caixa.pack_start(sw, True, True, 4)
    d.set_default_size(520, -1)
    d.show_all()
    d.run()
    d.destroy()


# ------------------------------------------------------------------ senha
def pedir_senha(pai, nome_arquivo, errada=False, mostrar=False):
    """Senha (str) ou None se cancelou."""
    d = dialogo_base(pai, "Senha", "Abrir")
    d.set_default_size(420, -1)
    d.caixa.pack_start(rotulo("Arquivo protegido", "titulo-grande"), False, False, 0)
    d.caixa.pack_start(rotulo(nome_arquivo, "rotulo-caminho", elipse=True), False, False, 0)
    if errada:
        d.caixa.pack_start(rotulo("A senha não confere. Tente de novo.", "perigo"), False, False, 6)
    else:
        d.caixa.pack_start(rotulo("Digite a senha para continuar.", "suave"), False, False, 6)
    d.caixa.pack_start(rotulo("Senha", "mono"), False, False, 2)
    e = Gtk.Entry(visibility=mostrar, activates_default=True, input_purpose=Gtk.InputPurpose.PASSWORD)
    e.set_name("senha")
    d.caixa.pack_start(e, False, False, 0)
    ver = Gtk.CheckButton(label="Mostrar a senha", active=mostrar)
    ver.connect("toggled", lambda c: e.set_visibility(c.get_active()))
    d.caixa.pack_start(ver, False, False, 2)
    d.show_all()
    e.grab_focus()
    r = d.run()
    senha = e.get_text()
    d.destroy()
    return senha if r == Gtk.ResponseType.OK and senha else None


# ------------------------------------------------------------------ compactar
VOLUMES = [("", "Não dividir"), ("10m", "10 MB"), ("100m", "100 MB"), ("700m", "700 MB (CD)"),
           ("4000m", "4 GB (FAT32)"), ("outro", "Outro tamanho…")]


class DialogoCompactar(Gtk.Dialog):
    """Nome, pasta, formato, nível, senha, volumes e comentário. rodar() -> dict ou None."""

    def __init__(self, pai, arquivos, padrao=None):
        super().__init__(title="Compactar", transient_for=pai, modal=True, use_header_bar=False)
        estilizar(self)
        padrao = padrao or {}
        self.arquivos = arquivos
        self.set_default_size(560, -1)
        self.add_button("Cancelar", Gtk.ResponseType.CANCEL)
        self.ok = self.add_button("Compactar", Gtk.ResponseType.OK)
        self.ok.get_style_context().add_class("primario")
        self.set_default_response(Gtk.ResponseType.OK)
        c = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin=18)
        self.get_content_area().add(c)
        c.pack_start(rotulo("Compactar", "titulo-grande"), False, False, 0)
        resumo = arquivos[0] if len(arquivos) == 1 else f"{len(arquivos)} itens de {os.path.dirname(arquivos[0])}"
        c.pack_start(rotulo(resumo.replace(os.path.expanduser("~"), "~", 1), "rotulo-caminho", elipse=True),
                     False, False, 0)
        # nome e pasta
        c.pack_start(rotulo("Nome do arquivo", "mono"), False, False, 8)
        self.nome = Gtk.Entry(activates_default=True)
        self.nome.set_name("nome")
        c.pack_start(self.nome, False, False, 0)
        c.pack_start(rotulo("Salvar em", "mono"), False, False, 6)
        linha = Gtk.Box(spacing=6)
        self.pasta = Gtk.Entry()
        self.pasta.get_style_context().add_class("caminho")
        self.pasta.set_text(padrao.get("pasta") or os.path.dirname(arquivos[0]))
        linha.pack_start(self.pasta, True, True, 0)
        linha.pack_start(botao_texto("Escolher…", "secundario", self._escolher_pasta), False, False, 0)
        c.pack_start(linha, False, False, 0)
        # formato
        c.pack_start(rotulo("Formato", "mono"), False, False, 8)
        caixa_f = Gtk.Box(spacing=0)
        caixa_f.get_style_context().add_class("formatos")
        self.botoes_formato = {}
        grupo = None
        for fmt in F.CRIAR:
            b = Gtk.RadioButton.new_with_label_from_widget(grupo, F.FORMATOS[fmt]["nome"])
            b.set_mode(False)
            grupo = grupo or b
            b.connect("toggled", self._formato_mudou)
            self.botoes_formato[fmt] = b
            caixa_f.pack_start(b, False, False, 0)
        c.pack_start(caixa_f, False, False, 0)
        self.nota_formato = rotulo("", "suave", wrap=True)
        c.pack_start(self.nota_formato, False, False, 2)
        # nível
        c.pack_start(rotulo("Compressão", "mono"), False, False, 8)
        self.nivel = Gtk.ComboBoxText()
        for n, t in A.NIVEIS:
            self.nivel.append(str(n), t)
        self.nivel.set_active_id(str(padrao.get("nivel", 5)))
        c.pack_start(self.nivel, False, False, 0)
        # senha
        self.caixa_senha = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.caixa_senha.pack_start(rotulo("Senha (opcional)", "mono"), False, False, 8)
        g = Gtk.Box(spacing=6, homogeneous=True)
        self.senha = Gtk.Entry(visibility=False, placeholder_text="Senha", input_purpose=Gtk.InputPurpose.PASSWORD)
        self.senha2 = Gtk.Entry(visibility=False, placeholder_text="Repita a senha",
                                input_purpose=Gtk.InputPurpose.PASSWORD)
        self.senha.set_name("senha")
        self.senha2.set_name("senha2")
        for e in (self.senha, self.senha2):
            e.connect("changed", lambda *_: self._validar())
            g.pack_start(e, True, True, 0)
        self.caixa_senha.pack_start(g, False, False, 0)
        opcoes = Gtk.Box(spacing=14)
        self.ver_senha = Gtk.CheckButton(label="Mostrar a senha")
        self.ver_senha.connect("toggled", lambda b: (self.senha.set_visibility(b.get_active()),
                                                     self.senha2.set_visibility(b.get_active())))
        self.cifrar_nomes = Gtk.CheckButton(label="Cifrar também os nomes dos arquivos", active=True)
        opcoes.pack_start(self.ver_senha, False, False, 0)
        opcoes.pack_start(self.cifrar_nomes, False, False, 0)
        self.caixa_senha.pack_start(opcoes, False, False, 0)
        self.aviso_senha = rotulo("", "perigo")
        self.aviso_senha.set_no_show_all(True)
        self.caixa_senha.pack_start(self.aviso_senha, False, False, 0)
        c.pack_start(self.caixa_senha, False, False, 0)
        # volumes
        self.caixa_volume = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.caixa_volume.pack_start(rotulo("Dividir em volumes", "mono"), False, False, 8)
        lv = Gtk.Box(spacing=6)
        self.volume = Gtk.ComboBoxText()
        for v, t in VOLUMES:
            self.volume.append(v or "nao", t)
        self.volume.set_active_id("nao")
        self.volume.connect("changed", lambda *_: (self.volume_outro.set_visible(self.volume.get_active_id() == "outro"),
                                                   self._validar()))
        self.volume_outro = Gtk.Entry(placeholder_text="ex.: 250 MB", no_show_all=True, width_chars=12)
        self.volume_outro.connect("changed", lambda *_: self._validar())
        lv.pack_start(self.volume, False, False, 0)
        lv.pack_start(self.volume_outro, False, False, 0)
        self.caixa_volume.pack_start(lv, False, False, 0)
        c.pack_start(self.caixa_volume, False, False, 0)
        # comentário (zip)
        self.caixa_coment = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.caixa_coment.pack_start(rotulo("Comentário (ZIP)", "mono"), False, False, 8)
        self.comentario = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR, left_margin=8, right_margin=8,
                                       top_margin=6, bottom_margin=6)
        sw = Gtk.ScrolledWindow(min_content_height=54)
        sw.get_style_context().add_class("quadro")
        sw.add(self.comentario)
        self.caixa_coment.pack_start(sw, False, False, 0)
        c.pack_start(self.caixa_coment, False, False, 0)
        fmt = padrao.get("formato") if padrao.get("formato") in F.CRIAR else "zip"
        self.botoes_formato[fmt].set_active(True)
        self.nome.set_text(self._nome_sugerido(fmt))
        self.show_all()
        self._formato_mudou()
        self.volume_outro.set_visible(False)
        self.nome.grab_focus()
        self.nome.select_region(0, len(self._base_sugerida()))

    def _base_sugerida(self):
        if len(self.arquivos) == 1:
            return os.path.basename(self.arquivos[0].rstrip("/")) or "arquivo"
        return os.path.basename(os.path.dirname(self.arquivos[0])) or "arquivo"

    def _nome_sugerido(self, fmt):
        return self._base_sugerida() + F.FORMATOS[fmt]["ext"]

    def formato(self):
        for f, b in self.botoes_formato.items():
            if b.get_active():
                return f
        return "zip"

    def _formato_mudou(self, *_):
        fmt = self.formato()
        # troca a extensão do nome digitado
        nome = self.nome.get_text()
        for f in F.CRIAR:
            ext = F.FORMATOS[f]["ext"]
            if nome.lower().endswith(ext):
                nome = nome[:-len(ext)]
                break
        self.nome.set_text(nome + F.FORMATOS[fmt]["ext"])
        notas = {"zip": "Abre em qualquer sistema. Com senha, usa AES-256.",
                 "7z": "Comprime mais. Com senha, AES-256 e nomes cifrados.",
                 "tar.gz": "O padrão do Linux: rápido e compatível. Guarda permissões e links.",
                 "tar.xz": "Compressão alta, mais lenta. Guarda permissões e links.",
                 "tar.zst": "Muito rápido para compactar e extrair, boa compressão."}
        self.nota_formato.set_text(notas.get(fmt, ""))
        senha = F.FORMATOS[fmt]["senha"]
        self.caixa_senha.set_sensitive(senha)
        self.cifrar_nomes.set_visible(fmt == "7z")
        self.caixa_volume.set_sensitive(fmt in ("zip", "7z"))
        self.caixa_coment.set_visible(fmt == "zip")
        self.resize(self.get_size()[0], 1)          # encolhe quando o comentário some
        self._validar()

    def _escolher_pasta(self):
        d = Gtk.FileChooserNative.new("Salvar em", self, Gtk.FileChooserAction.SELECT_FOLDER, "Escolher", "Cancelar")
        d.set_current_folder(self.pasta.get_text() or os.path.expanduser("~"))
        if d.run() == Gtk.ResponseType.ACCEPT:
            self.pasta.set_text(d.get_filename())
        d.destroy()

    def _volume_bytes(self):
        v = self.volume.get_active_id()
        if not self.caixa_volume.get_sensitive() or v in (None, "nao"):
            return 0
        return A.tamanho_volume(self.volume_outro.get_text() if v == "outro" else v)

    def _validar(self):
        ok = True
        msg = ""
        if self.caixa_senha.get_sensitive() and (self.senha.get_text() or self.senha2.get_text()):
            if self.senha.get_text() != self.senha2.get_text():
                ok, msg = False, "As senhas não conferem."
        try:
            self._volume_bytes()
        except A.ErroArquivo:
            ok = False
        self.aviso_senha.set_text(msg)
        self.aviso_senha.set_visible(bool(msg))
        self.ok.set_sensitive(ok and bool(self.nome.get_text().strip()))

    def valores(self):
        fmt = self.formato()
        b = self.comentario.get_buffer()
        nome = self.nome.get_text().strip()
        if "/" in nome:
            nome = os.path.basename(nome)
        return {
            "saida": os.path.join(os.path.expanduser(self.pasta.get_text().strip() or "."), nome),
            "formato": fmt,
            "nivel": int(self.nivel.get_active_id() or 5),
            "senha": self.senha.get_text() if self.caixa_senha.get_sensitive() else "",
            "cifrar_nomes": fmt == "7z" and self.cifrar_nomes.get_active(),
            "volume": self._volume_bytes(),
            "comentario": b.get_text(b.get_start_iter(), b.get_end_iter(), False) if fmt == "zip" else "",
        }

    def rodar(self):
        while True:
            r = self.run()
            if r != Gtk.ResponseType.OK:
                self.destroy()
                return None
            v = self.valores()
            if os.path.lexists(v["saida"]):
                if not confirmar(self, "Substituir?", f"Já existe {os.path.basename(v['saida'])} nessa pasta. "
                                 "Substituir pelo novo?", "Substituir", perigoso=True):
                    continue
                v["substituir"] = True
            self.destroy()
            return v


# ------------------------------------------------------------------ extrair para
class DialogoExtrair(Gtk.Dialog):
    """Pasta de destino e o que fazer com os arquivos que já existem. rodar() -> dict ou None."""

    def __init__(self, pai, destino, nome_pasta, n_itens, politica="renomear", abrir=True):
        super().__init__(title="Extrair para", transient_for=pai, modal=True, use_header_bar=False)
        estilizar(self)
        self.set_default_size(520, -1)
        self.add_button("Cancelar", Gtk.ResponseType.CANCEL)
        ok = self.add_button("Extrair", Gtk.ResponseType.OK)
        ok.get_style_context().add_class("primario")
        self.set_default_response(Gtk.ResponseType.OK)
        self.base = destino
        self.nome_pasta = nome_pasta
        c = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin=18)
        self.get_content_area().add(c)
        c.pack_start(rotulo("Extrair para", "titulo-grande"), False, False, 0)
        c.pack_start(rotulo("Tudo" if n_itens is None else
                            f"{n_itens} {'item selecionado' if n_itens == 1 else 'itens selecionados'}",
                            "suave"), False, False, 0)
        c.pack_start(rotulo("Pasta de destino", "mono"), False, False, 8)
        linha = Gtk.Box(spacing=6)
        self.destino = Gtk.Entry(activates_default=True)
        self.destino.get_style_context().add_class("caminho")
        self.destino.set_name("destino")
        linha.pack_start(self.destino, True, True, 0)
        linha.pack_start(botao_texto("Escolher…", "secundario", self._escolher), False, False, 0)
        c.pack_start(linha, False, False, 0)
        self.criar_pasta = Gtk.CheckButton(label=f"Criar a pasta “{nome_pasta}”", active=True)
        self.criar_pasta.connect("toggled", lambda *_: self._montar())
        c.pack_start(self.criar_pasta, False, False, 2)
        c.pack_start(rotulo("Se o arquivo já existir", "mono"), False, False, 8)
        self.politicas = {}
        grupo = None
        for chave, texto in (("renomear", "Manter os dois (o novo ganha “(2)” no nome)"),
                             ("substituir", "Substituir pelo do arquivo compactado"),
                             ("pular", "Pular (fica o que já está na pasta)")):
            b = Gtk.RadioButton.new_with_label_from_widget(grupo, texto)
            grupo = grupo or b
            self.politicas[chave] = b
            c.pack_start(b, False, False, 0)
        self.politicas.get(politica, grupo).set_active(True)
        self.abrir = Gtk.CheckButton(label="Abrir a pasta ao terminar", active=abrir)
        c.pack_start(self.abrir, False, False, 8)
        self._montar()
        self.show_all()

    def _montar(self):
        self.destino.set_text(os.path.join(self.base, self.nome_pasta) if self.criar_pasta.get_active() else self.base)

    def _escolher(self):
        d = Gtk.FileChooserNative.new("Extrair para", self, Gtk.FileChooserAction.SELECT_FOLDER, "Escolher",
                                      "Cancelar")
        d.set_current_folder(self.base if os.path.isdir(self.base) else os.path.expanduser("~"))
        if d.run() == Gtk.ResponseType.ACCEPT:
            self.base = d.get_filename()
            self._montar()
        d.destroy()

    def rodar(self):
        r = self.run()
        if r != Gtk.ResponseType.OK:
            self.destroy()
            return None
        pol = next(k for k, b in self.politicas.items() if b.get_active())
        v = {"destino": os.path.expanduser(self.destino.get_text().strip()), "politica": pol,
             "abrir": self.abrir.get_active(), "base": self.base}
        self.destroy()
        return v


# ------------------------------------------------------------------ informações
def dialogo_info(pai, arq, arvore, selecionado=None):
    d = dialogo_base(pai, "Informações", ok=None, cancelar=None)
    d.add_button("Fechar", Gtk.ResponseType.CLOSE)
    d.set_default_size(520, -1)
    c = d.caixa
    titulo = rotulo(os.path.basename(arq.caminho), "titulo-grande", elipse=True)
    titulo.set_max_width_chars(30)
    c.pack_start(titulo, False, False, 0)
    c.pack_start(rotulo(arq.caminho.replace(os.path.expanduser("~"), "~", 1), "rotulo-caminho", elipse=True,
                        selecionavel=True), False, False, 0)
    g = Gtk.Grid(row_spacing=6, column_spacing=18, margin_top=12)
    linhas = []
    try:
        tam_disco = os.path.getsize(arq.caminho)
        if arq.formato == "partes":
            tam_disco = sum(os.path.getsize(p) for p in A._volumes_de(arq.caminho[:-4]) or [arq.caminho])
    except OSError:
        tam_disco = -1
    linhas.append(("Formato", arq.info["nome"] + ("  (só leitura)" if not arq.pode_editar else "")))
    linhas.append(("Itens", f"{arvore.n_arquivos} arquivos, {arvore.n_pastas} pastas"))
    linhas.append(("Tamanho original", F.tamanho_humano(arvore.total)))
    linhas.append(("No disco", F.tamanho_humano(tam_disco)))
    if arvore.total > 0 and tam_disco > 0:
        linhas.append(("Taxa", f"{min(tam_disco / arvore.total, 9.99) * 100:.0f}% do original".replace(".", ",")))
    prot = "não"
    if arq.cabecalho_cifrado:
        prot = "sim, inclusive os nomes"
    elif arq.tem_cifrados:
        prot = "sim (os nomes ficam visíveis)"
    linhas.append(("Senha", prot))
    metodos = sorted({it.metodo for it in arq.itens if it.metodo})[:4]
    if metodos:
        linhas.append(("Método", ", ".join(metodos)))
    if arq.dados_pacote:
        p = arq.dados_pacote
        if p.get("Package"):
            linhas.append(("Pacote", f"{p.get('Package')} {p.get('Version', '')}".strip()))
        if p.get("Description"):
            linhas.append(("Descrição", p["Description"]))
        if p.get("Depends"):
            linhas.append(("Depende de", p["Depends"]))
    perig = sum(1 for it in arq.itens if it.perigoso)
    if perig:
        linhas.append(("Atenção", f"{perig} itens com caminho perigoso (../ ou absoluto): ficam de fora "
                                  "ao extrair"))
    if selecionado is not None and not selecionado.pasta:
        linhas.append(("", ""))
        linhas.append(("Item", selecionado.caminho))
        linhas.append(("Tamanho", F.tamanho_humano(selecionado.tamanho)))
        if selecionado.compactado >= 0:
            linhas.append(("Compactado", F.tamanho_humano(selecionado.compactado)))
        if selecionado.crc:
            linhas.append(("CRC32", selecionado.crc))
        if selecionado.mtime:
            linhas.append(("Modificado", selecionado.mtime))
        if selecionado.link and selecionado.link != "→":
            linhas.append(("Link para", selecionado.link))
    for i, (k, v) in enumerate(linhas):
        g.attach(rotulo(k, "mono"), 0, i, 1, 1)
        valor = rotulo(v, selecionavel=True, wrap=len(v) > 46)
        if len(v) > 46:          # quebra só os longos, com largura fixa (senão o diálogo fica altíssimo)
            valor.set_width_chars(46)
            valor.set_max_width_chars(46)
        g.attach(valor, 1, i, 1, 1)
    c.pack_start(g, False, False, 0)
    coment = arq.comentario()
    if coment:
        c.pack_start(rotulo("Comentário", "mono"), False, False, 10)
        tv = Gtk.TextView(editable=False, wrap_mode=Gtk.WrapMode.WORD_CHAR, left_margin=8, top_margin=6,
                          bottom_margin=6)
        tv.get_buffer().set_text(coment)
        sw = Gtk.ScrolledWindow(min_content_height=60, max_content_height=200, propagate_natural_height=True)
        sw.get_style_context().add_class("quadro")
        sw.add(tv)
        c.pack_start(sw, False, False, 0)
    d.show_all()
    d.run()
    d.destroy()


def perguntar_nome(pai, titulo, atual, ok="Renomear"):
    d = dialogo_base(pai, titulo, ok)
    d.set_default_size(420, -1)
    d.caixa.pack_start(rotulo(titulo, "titulo-grande"), False, False, 0)
    d.caixa.pack_start(rotulo("Novo nome", "mono"), False, False, 8)
    e = Gtk.Entry(text=atual, activates_default=True)
    d.caixa.pack_start(e, False, False, 0)
    d.show_all()
    base, ext = os.path.splitext(atual)
    e.grab_focus()
    e.select_region(0, len(base) if base else len(atual))
    r = d.run()
    novo = e.get_text().strip()
    d.destroy()
    if r != Gtk.ResponseType.OK or not novo or novo == atual or "/" in novo or novo in (".", ".."):
        return None
    return novo
