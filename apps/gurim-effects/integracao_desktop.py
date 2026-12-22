"""Bandeja do Plasma e entrada de inicialização automática."""
import os
import re
import subprocess
import time
from pathlib import Path
from tempfile import NamedTemporaryFile

import gi
gi.require_version("Gtk","3.0")
gi.require_version("GdkPixbuf","2.0")
from gi.repository import GdkPixbuf, Gio, GLib, Gtk

from identidade import ICONE, ICONE_TEMA

VIGIA = "org.kde.StatusNotifierWatcher"
CAMINHO_VIGIA = "/StatusNotifierWatcher"
ITEM = "org.kde.StatusNotifierItem"
CAMINHO_ITEM = "/StatusNotifierItem"
MENU = "com.canonical.dbusmenu"
CAMINHO_MENU = "/MenuBar"
XML_MENU = f"""
<node><interface name="{MENU}">
  <method name="GetLayout"><arg type="i" direction="in"/><arg type="i" direction="in"/>
    <arg type="as" direction="in"/><arg type="u" direction="out"/><arg type="(ia{{sv}}av)" direction="out"/></method>
  <method name="GetGroupProperties"><arg type="ai" direction="in"/><arg type="as" direction="in"/>
    <arg type="a(ia{{sv}})" direction="out"/></method>
  <method name="GetProperty"><arg type="i" direction="in"/><arg type="s" direction="in"/>
    <arg type="v" direction="out"/></method>
  <method name="Event"><arg type="i" direction="in"/><arg type="s" direction="in"/>
    <arg type="v" direction="in"/><arg type="u" direction="in"/></method>
  <method name="EventGroup"><arg type="a(isvu)" direction="in"/><arg type="ai" direction="out"/></method>
  <method name="AboutToShow"><arg type="i" direction="in"/><arg type="b" direction="out"/></method>
  <method name="AboutToShowGroup"><arg type="ai" direction="in"/><arg type="ai" direction="out"/>
    <arg type="ai" direction="out"/></method>
  <signal name="ItemsPropertiesUpdated"><arg type="a(ia{{sv}})"/><arg type="a(ias)"/></signal>
  <signal name="LayoutUpdated"><arg type="u"/><arg type="i"/></signal>
  <property name="Version" type="u" access="read"/>
  <property name="TextDirection" type="s" access="read"/>
  <property name="Status" type="s" access="read"/>
  <property name="IconThemePath" type="as" access="read"/>
</interface></node>
"""
XML = f"""
<node><interface name="{ITEM}">
  <method name="Activate"><arg type="i" direction="in"/><arg type="i" direction="in"/></method>
  <method name="SecondaryActivate"><arg type="i" direction="in"/><arg type="i" direction="in"/></method>
  <method name="ContextMenu"><arg type="i" direction="in"/><arg type="i" direction="in"/></method>
  <method name="Scroll"><arg type="i" direction="in"/><arg type="s" direction="in"/></method>
  <property name="Category" type="s" access="read"/>
  <property name="Id" type="s" access="read"/>
  <property name="Title" type="s" access="read"/>
  <property name="Status" type="s" access="read"/>
  <property name="WindowId" type="u" access="read"/>
  <property name="IconName" type="s" access="read"/>
  <property name="IconPixmap" type="a(iiay)" access="read"/>
  <property name="ItemIsMenu" type="b" access="read"/>
  <property name="Menu" type="o" access="read"/>
</interface></node>
"""

def _pixmaps():
    resultado = []
    if not ICONE.is_file():
        return resultado
    for tamanho in (22, 32, 48):
        img = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(ICONE), tamanho, tamanho, False)
        if not img.get_has_alpha():
            img = img.add_alpha(False, 0, 0, 0)
        original = img.get_pixels()
        passo = img.get_rowstride()
        dados = bytearray()
        for y in range(tamanho):
            for x in range(tamanho):
                i = y*passo+x*4
                r,g,b,a = original[i:i+4]
                dados.extend((a,r,g,b))
        resultado.append((tamanho, tamanho, bytes(dados)))
    return resultado

class MenuBandeja:
    """Menu do botão direito pela especificação com.canonical.dbusmenu (o Plasma desenha).
    itens() devolve dicionários: texto, acao, separador, radio, marcado, ativo, filhos."""

    def __init__(self, conexao, itens):
        self.conexao = conexao
        self.itens = itens
        self.revisao = 1
        self.acoes = {}
        self.props = {}
        self.arvore = None
        self.info = Gio.DBusNodeInfo.new_for_xml(XML_MENU)
        self.montar()
        self.objeto = conexao.register_object(
            CAMINHO_MENU, self.info.interfaces[0], self.metodo, self.propriedade, None)

    def montar(self):
        self.acoes = {}
        self.props = {0: {"children-display": GLib.Variant("s", "submenu")}}
        proximo = [1]
        def item(dados):
            ident = proximo[0]
            proximo[0] += 1
            props = {}
            if dados.get("separador"):
                props["type"] = GLib.Variant("s", "separator")
            else:
                props["label"] = GLib.Variant("s", dados.get("texto", ""))
                props["enabled"] = GLib.Variant("b", dados.get("ativo", True))
                if dados.get("radio") is not None:
                    props["toggle-type"] = GLib.Variant("s", "radio" if dados["radio"] else "checkmark")
                    props["toggle-state"] = GLib.Variant("i", 1 if dados.get("marcado") else 0)
                if dados.get("icone"):
                    props["icon-name"] = GLib.Variant("s", dados["icone"])
            filhos = [item(f) for f in dados.get("filhos", ())]
            if filhos:
                props["children-display"] = GLib.Variant("s", "submenu")
            if dados.get("acao"):
                self.acoes[ident] = dados["acao"]
            self.props[ident] = props
            return (ident, filhos)
        try:
            lista = self.itens()
        except Exception as erro:   # o menu nunca deve derrubar o app
            lista = [{"texto": f"Menu indisponível: {erro}"[:80], "ativo": False}]
        self.arvore = (0, [item(d) for d in lista])
        self.revisao += 1

    def layout(self, no):
        ident, filhos = no
        return GLib.Variant("(ia{sv}av)", (ident, self.props.get(ident, {}),
                                            [self.layout(f) for f in filhos]))

    def achar(self, no, ident):
        if no[0] == ident:
            return no
        for filho in no[1]:
            achado = self.achar(filho, ident)
            if achado:
                return achado
        return None

    def metodo(self, _conexao, _remetente, _caminho, _interface, nome, parametros, resposta):
        if nome == "GetLayout":
            pai, _profundidade, _nomes = parametros.unpack()
            no = self.achar(self.arvore, pai) or self.arvore
            resposta.return_value(GLib.Variant.new_tuple(GLib.Variant("u", self.revisao), self.layout(no)))
        elif nome == "GetGroupProperties":
            ids, _nomes = parametros.unpack()
            ids = ids or list(self.props)
            resposta.return_value(GLib.Variant("(a(ia{sv}))", ([(i, self.props[i]) for i in ids if i in self.props],)))
        elif nome == "GetProperty":
            ident, chave = parametros.unpack()
            valor = self.props.get(ident, {}).get(chave, GLib.Variant("s", ""))
            resposta.return_value(GLib.Variant("(v)", (valor,)))
        elif nome == "Event":
            ident, evento, _dados, _tempo = parametros.unpack()
            resposta.return_value(None)
            if evento == "clicked" and ident in self.acoes:
                GLib.idle_add(self.executar, self.acoes[ident])
        elif nome == "EventGroup":
            eventos, = parametros.unpack()
            erros = []
            for ident, evento, _dados, _tempo in eventos:
                if ident not in self.props:
                    erros.append(ident)
                elif evento == "clicked" and ident in self.acoes:
                    GLib.idle_add(self.executar, self.acoes[ident])
            resposta.return_value(GLib.Variant("(ai)", (erros,)))
        elif nome == "AboutToShow":
            ident, = parametros.unpack()
            if ident == 0:
                self.montar()
            resposta.return_value(GLib.Variant("(b)", (ident == 0,)))
        elif nome == "AboutToShowGroup":
            ids, = parametros.unpack()
            if 0 in ids:
                self.montar()
            resposta.return_value(GLib.Variant("(aiai)", ([0] if 0 in ids else [], [])))
        else:
            resposta.return_value(None)

    def executar(self, acao):
        try:
            acao()
        finally:
            self.montar()
            self.conexao.emit_signal(None, CAMINHO_MENU, MENU, "LayoutUpdated",
                                     GLib.Variant("(ui)", (self.revisao, 0)))
        return False

    def propriedade(self, _conexao, _remetente, _caminho, _interface, nome):
        return {"Version": GLib.Variant("u", 3), "TextDirection": GLib.Variant("s", "ltr"),
                "Status": GLib.Variant("s", "normal"), "IconThemePath": GLib.Variant("as", [])}.get(nome)

    def fechar(self):
        self.conexao.unregister_object(self.objeto)

class BandejaPlasma:
    def __init__(self, abrir_janela, atualizar_estado, itens_menu=None):
        self.abrir_janela = abrir_janela
        self.atualizar_estado = atualizar_estado
        self.registrada = False
        self.fechada = False
        self.nova_consulta = 0
        self.conexao = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self.info = Gio.DBusNodeInfo.new_for_xml(XML)
        pixmaps = _pixmaps()
        icon_theme = Gtk.IconTheme.get_default()
        themed = bool(icon_theme and icon_theme.has_icon(ICONE_TEMA))
        self.propriedades = {
            "Category": GLib.Variant("s","ApplicationStatus"),
            "Id": GLib.Variant("s","gurim-effects"),
            "Title": GLib.Variant("s","Gurim Effects"),
            "Status": GLib.Variant("s","Active"),
            "WindowId": GLib.Variant("u",0),
            "IconName": GLib.Variant("s",ICONE_TEMA if themed else ("" if pixmaps else "audio-input-microphone")),
            "IconPixmap": GLib.Variant("a(iiay)",[] if themed else pixmaps),
            "ItemIsMenu": GLib.Variant("b",False),
            "Menu": GLib.Variant("o",CAMINHO_MENU if itens_menu else "/"),
        }
        self.menu = MenuBandeja(self.conexao, itens_menu) if itens_menu else None
        self.objeto = self.conexao.register_object(
            CAMINHO_ITEM, self.info.interfaces[0], self.metodo, self.propriedade, None)
        self.vigia = Gio.bus_watch_name_on_connection(
            self.conexao, VIGIA, Gio.BusNameWatcherFlags.NONE, self.registrar, self.sumiu)

    def propriedade(self, _conexao, _remetente, _caminho, _interface, nome):
        return self.propriedades.get(nome)

    def metodo(self, _conexao, _remetente, _caminho, _interface, nome, _parametros, resposta):
        if nome in ("Activate", "SecondaryActivate") or (nome == "ContextMenu" and not self.menu):
            self.abrir_janela()
        resposta.return_value(None)

    def registrar(self, conexao, _nome, dono):
        conexao.call(dono, CAMINHO_VIGIA, VIGIA, "RegisterStatusNotifierItem",
                     GLib.Variant("(s)",(CAMINHO_ITEM,)), None,
                     Gio.DBusCallFlags.NONE, 2000, None, self.registro_concluido)

    def consultar_host(self, conexao):
        conexao.call(VIGIA,CAMINHO_VIGIA,"org.freedesktop.DBus.Properties","Get",
                     GLib.Variant("(ss)",(VIGIA,"IsStatusNotifierHostRegistered")), None,
                     Gio.DBusCallFlags.NONE,2000,None,self.host_consultado)

    def reconsultar(self, conexao):
        self.nova_consulta=0
        if not self.fechada:
            self.consultar_host(conexao)
        return False

    def registro_concluido(self, conexao, resultado):
        try:
            conexao.call_finish(resultado)
        except GLib.Error:
            self.sumiu(conexao,VIGIA)
            return
        if not self.fechada:
            self.consultar_host(conexao)

    def host_consultado(self, conexao, resultado):
        try:
            ativo=bool(conexao.call_finish(resultado).unpack()[0])
        except GLib.Error:
            ativo=False
        if not self.fechada:
            if not ativo and not self.nova_consulta:
                # no login a barra com a bandeja pode aparecer depois do app
                self.nova_consulta=GLib.timeout_add_seconds(2,self.reconsultar,conexao)
            if ativo!=self.registrada or not ativo:
                self.registrada=ativo
                self.atualizar_estado(ativo)

    def sumiu(self, _conexao, _nome):
        if not self.fechada:
            self.registrada=False
            self.atualizar_estado(False)

    def fechar(self):
        self.fechada=True
        self.registrada=False
        if self.nova_consulta:
            GLib.source_remove(self.nova_consulta)
            self.nova_consulta=0
        Gio.bus_unwatch_name(self.vigia)
        self.conexao.unregister_object(self.objeto)
        if self.menu:
            self.menu.fechar()

def escrever_atomico(caminho, conteudo):
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w", encoding="utf-8", dir=caminho.parent, delete=False) as arquivo:
        temporario=Path(arquivo.name)
        arquivo.write(conteudo)
    try:
        temporario.replace(caminho)
    finally:
        temporario.unlink(missing_ok=True)

def inicio_com_a_sessao(argumentos, cgroup=Path("/proc/self/cgroup")):
    """True se foi o login que abriu o app. Os atalhos novos passam --bandeja; nos antigos, o systemd
    do Plasma entrega: a unidade de quem está no autostart é app-<nome>@autostart.service."""
    if "--janela" in argumentos:
        return False
    if "--bandeja" in argumentos:
        return True
    try:
        unidade=cgroup.read_text().strip().rsplit("/",1)[-1].lower()
    except OSError:
        return False
    return "effects" in unidade and unidade.endswith("@autostart.service")

def sessao_abrindo(segundos=40):
    """True logo depois do login. O Plasma reabre os programas da sessão anterior, e essa segunda cópia
    fazia a janela da primeira, que já estava na bandeja, saltar na tela."""
    try:
        valor=subprocess.run(["systemctl","--user","show","graphical-session.target","-P",
                              "ActiveEnterTimestampMonotonic"],capture_output=True,text=True,timeout=2).stdout
        return 0 <= time.monotonic()-int(valor)/1e6 < segundos if int(valor) else False
    except (OSError,ValueError,subprocess.TimeoutExpired):
        return False

def atualizar_autostart(caminho):
    """Atalhos feitos por versões antigas não pediam para abrir na bandeja."""
    try:
        texto=Path(caminho).read_text(encoding="utf-8")
        novo=re.sub(r"(?m)^(Exec=.*gurim-effects\S*)[ \t]*$",r"\1 --bandeja",texto,count=1)
        if novo!=texto and autostart_ativo(caminho):
            escrever_atomico(Path(caminho),novo)
    except (OSError,ValueError):
        pass

def autostart_ativo(caminho):
    try:
        arquivo=GLib.KeyFile()
        arquivo.load_from_file(str(caminho),GLib.KeyFileFlags.NONE)
        grupo="Desktop Entry"
        return arquivo.has_group(grupo) and (
            "Hidden" not in arquivo.get_keys(grupo)[0] or not arquivo.get_boolean(grupo,"Hidden"))
    except GLib.Error:
        return False

def configurar_autostart(caminho, ativo):
    if not ativo:
        caminho.unlink(missing_ok=True)
        return
    lancador=Path(__file__).resolve().with_name("gurim-effects.sh")
    instalado=Path(GLib.get_home_dir())/".local"/"bin"/"gurim-effects"
    sistema=Path("/usr/bin/gurim-effects")
    if str(Path(__file__).resolve()).startswith("/usr/") and os.access(sistema,os.X_OK):
        lancador=sistema
    elif os.access(instalado,os.X_OK) and instalado.resolve().name=="gurim-effects.sh":
        lancador=instalado
    if not os.access(lancador,os.X_OK):
        raise ValueError("O lançador do Gurim Effects não está disponível.")
    exec_arg=str(lancador).replace("\\","\\\\").replace('"','\\"').replace("$","\\$").replace("`","\\`").replace("%","%%")
    arquivo=GLib.KeyFile()
    grupo="Desktop Entry"
    for chave,valor in {"Type":"Application","Name":"Gurim Effects","Comment":"Restaura o último estado dos efeitos",
                        "Exec":f'"{exec_arg}" --bandeja',"TryExec":str(lancador),"Icon":"io.github.gurim.Effects"}.items():
        arquivo.set_string(grupo,chave,valor)
    arquivo.set_boolean(grupo,"Terminal",False)
    arquivo.set_boolean(grupo,"StartupNotify",False)
    escrever_atomico(caminho,arquivo.to_data()[0])
