"""Janela do texto lido: a foto de um lado, o texto corrigido do outro e a tradução quando pedida."""
from __future__ import annotations

import subprocess
import sys
import threading

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
import cairo  # noqa: E402
from gi.repository import Gdk, GLib, Gtk, Pango  # noqa: E402

from . import estilo as V  # noqa: E402
from . import ocr  # noqa: E402


class Foto(Gtk.DrawingArea):
    """A captura inteira, sempre cabendo no espaço, sem ampliar além do tamanho real."""

    def __init__(self, im) -> None:
        super().__init__()
        rgba = im.convert("RGBA")
        self._dados = bytearray(rgba.tobytes("raw", "BGRa"))
        self._sup = cairo.ImageSurface.create_for_data(self._dados, cairo.FORMAT_ARGB32, rgba.width, rgba.height)
        self._tam = rgba.size
        self.connect("draw", self._desenhar)

    def _desenhar(self, _w, cr) -> bool:
        a = self.get_allocation()
        w, h = self._tam
        e = min((a.width - 16) / w, (a.height - 16) / h, 1.5)
        if e <= 0:
            return False
        cr.translate((a.width - w * e) / 2, (a.height - h * e) / 2)
        cr.scale(e, e)
        cr.set_source_surface(self._sup, 0, 0)
        cr.get_source().set_filter(cairo.FILTER_GOOD)
        cr.paint()
        return False


def mostrar_idiomas(pai, ao_fechar) -> None:
    from .traducao import baixar_idioma, idiomas, remover_idioma

    dialogo = Gtk.Dialog(parent=pai, flags=Gtk.DialogFlags.MODAL)
    V.vestir_dialogo(dialogo, "Idiomas da tradução")
    dialogo.set_default_size(700, 440)
    caixa = dialogo.get_content_area()
    caixa.set_spacing(8)
    caixa.set_margin_top(12)
    caixa.set_margin_bottom(12)
    caixa.set_margin_start(12)
    caixa.set_margin_end(12)
    nota = Gtk.Label(label="Cada idioma fica neste computador. A rede só é usada enquanto Baixar trabalha.")
    nota.set_halign(Gtk.Align.START)
    nota.set_line_wrap(True)
    nota.set_max_width_chars(48)
    store = Gtk.ListStore(str, str, str, str)
    cursor = {"linha": 0}

    def recarregar() -> None:
        store.clear()
        for indice, item in enumerate(idiomas()):
            estado_idioma = "Pronto" if item["pronto"] else "Não baixado"
            store.append([item["codigo"], item["nome"], f"{item['bytes'] / 1_000_000:.0f} MB", estado_idioma])
            if item["codigo"] == "pt":
                cursor["linha"] = indice

    recarregar()
    vista = Gtk.TreeView(model=store)
    for indice, titulo in enumerate(("Idioma", "Tamanho", "Estado"), start=1):
        vista.append_column(Gtk.TreeViewColumn(titulo, Gtk.CellRendererText(), text=indice))
    if len(store):
        vista.set_cursor(str(cursor["linha"]))
    rolar = Gtk.ScrolledWindow()
    rolar.set_vexpand(True)
    rolar.add(vista)
    vivo = {"ok": True}
    baixando = {"ativo": False}
    fechou = {"ok": False}

    def selecionado():
        _modelo, it = vista.get_selection().get_selected()
        if it is None:
            return None
        return store[it][0], it

    def baixar(_b) -> None:
        if baixando["ativo"]:
            return
        alvo = selecionado()
        if alvo is None:
            nota.set_text("Escolha um idioma na lista.")
            return
        codigo, it = alvo
        baixando["ativo"] = True

        def progresso(_fracao, mensagem: str) -> None:
            def aplicar(mensagem=mensagem) -> bool:
                if vivo["ok"]:
                    store.set_value(it, 3, mensagem)
                return False

            GLib.idle_add(aplicar)

        def fim(erro: str | None) -> bool:
            baixando["ativo"] = False
            if vivo["ok"]:
                recarregar()
                nota.set_text(erro or "Idioma pronto. Já pode traduzir sem rede.")
            return False

        def trabalho() -> None:
            try:
                baixar_idioma(codigo, progresso)
                GLib.idle_add(fim, None)
            except Exception as exc:
                GLib.idle_add(fim, str(exc))

        threading.Thread(target=trabalho, daemon=True).start()

    def remover(_b) -> None:
        if baixando["ativo"]:
            nota.set_text("Espere o download terminar.")
            return
        alvo = selecionado()
        if alvo is None:
            return
        try:
            remover_idioma(alvo[0])
            recarregar()
            nota.set_text("Idioma removido deste computador.")
        except Exception as exc:
            nota.set_text(str(exc))

    def ao_destruir(*_a) -> None:
        vivo["ok"] = False
        if not fechou["ok"]:
            fechou["ok"] = True
            ao_fechar()

    baixar_btn = Gtk.Button(label="Baixar")
    remover_btn = Gtk.Button(label="Remover")
    fechar_btn = Gtk.Button(label="Fechar")
    baixar_btn.connect("clicked", baixar)
    remover_btn.connect("clicked", remover)
    fechar_btn.connect("clicked", lambda *_: dialogo.destroy())
    dialogo.connect("destroy", ao_destruir)
    comandos = Gtk.Box(spacing=8)
    comandos.set_halign(Gtk.Align.END)
    comandos.pack_start(baixar_btn, False, False, 0)
    comandos.pack_start(remover_btn, False, False, 0)
    comandos.pack_start(fechar_btn, False, False, 0)
    caixa.pack_start(nota, False, False, 0)
    caixa.pack_start(rolar, True, True, 0)
    caixa.pack_start(comandos, False, False, 0)
    dialogo.show_all()


class JanelaTexto(Gtk.Dialog):
    def __init__(self, pai, im, abrir_idiomas=None, copiar=False) -> None:
        super().__init__(modal=True)
        self._copiar_ao_ler = copiar
        if pai is not None:
            self.set_transient_for(pai)
        V.vestir_dialogo(self, "Texto da captura")
        self.set_default_size(1080, 560)
        self._im, self._abrir_idiomas = im, abrir_idiomas
        self._vez = self._vez_tr = 0
        self._vivo, self._mexendo = True, False
        self._marcas: list[tuple] = []
        self._espera = 0
        self.leitura = None
        self.connect("destroy", self._fechou)

        fora = self.get_content_area()
        fora.set_border_width(0)
        caixa = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, margin=12)
        caixa.get_style_context().add_class("gc-corpo")

        for filho in fora.get_children():      # a área de botões do Gtk.Dialog não é usada
            filho.set_no_show_all(True)
            filho.hide()

        fora.pack_start(caixa, True, True, 0)
        topo = Gtk.Box(spacing=8)
        self.idioma = Gtk.ComboBoxText()
        self.idioma.append("auto", "Automático")
        for c in ocr.idiomas():
            self.idioma.append(c, ocr.nome(c))
        self.idioma.set_active_id("auto")
        self.corrigir = Gtk.CheckButton(label="Corrigir sozinho", active=True)
        self.limpar = Gtk.CheckButton(label="Limpar", active=True, tooltip_text="Ignora os ícones e reconhece os emojis do texto")
        self.traduzir = Gtk.CheckButton(label="Traduzir para")
        self.para = Gtk.ComboBoxText(no_show_all=True)
        self.b_idiomas = Gtk.Button(label="Idiomas…", no_show_all=True)
        topo.pack_start(V.rotulo("Ler em"), False, False, 0)
        topo.pack_start(self.idioma, False, False, 0)
        topo.pack_start(self.corrigir, False, False, 12)
        topo.pack_start(self.limpar, False, False, 0)
        topo.pack_end(self.b_idiomas, False, False, 0)
        topo.pack_end(self.para, False, False, 0)
        topo.pack_end(self.traduzir, False, False, 0)
        caixa.pack_start(topo, False, False, 0)

        lados = Gtk.Box(spacing=12, homogeneous=True)
        visor = Foto(im)
        moldura = Gtk.EventBox()
        moldura.get_style_context().add_class("gc-visor")
        moldura.add(visor)
        self.buf, self.vista, rolar = self._editor()
        self.buf_tr, self.vista_tr, rolar_tr = self._editor()
        self.nota = V.rotulo("", "gc-nota", ellipsize=Pango.EllipsizeMode.END)
        self.nota_tr = V.rotulo("", "gc-nota", ellipsize=Pango.EllipsizeMode.END)
        self.b_baixar = Gtk.Button(no_show_all=True)
        self.b_baixar.get_style_context().add_class("suggested-action")
        self.b_baixar.connect("clicked", self._baixar)
        self._baixando = False
        self.col_tr = self._coluna("TRADUÇÃO", rolar_tr, self.nota_tr)
        self.col_tr.pack_start(self.b_baixar, False, False, 0)
        self.col_tr.reorder_child(self.b_baixar, 1)
        lados.pack_start(self._coluna("FOTO", moldura, V.rotulo(f"{im.width} × {im.height}", "gc-nota")), True, True, 0)
        lados.pack_start(self._coluna("TEXTO", rolar, self.nota), True, True, 0)
        lados.pack_start(self.col_tr, True, True, 0)
        self.col_tr.show_all()
        self.col_tr.hide()
        self.col_tr.set_no_show_all(True)
        caixa.pack_start(lados, True, True, 0)

        pe = Gtk.Box(spacing=8)
        pe.pack_start(V.rotulo("Clique numa palavra sublinhada para ver as opções. O texto não sai deste computador.",
                               "gc-nota", ellipsize=Pango.EllipsizeMode.END), True, True, 0)
        self.b_copiar_tr = Gtk.Button(label="Copiar tradução", no_show_all=True)
        self.b_copiar = Gtk.Button(label="Copiar texto")
        self.b_copiar.get_style_context().add_class("suggested-action")
        b_fechar = Gtk.Button(label="Fechar")
        b_fechar.connect("clicked", lambda *_: self.destroy())
        pe.pack_end(b_fechar, False, False, 0)
        pe.pack_end(self.b_copiar, False, False, 0)
        pe.pack_end(self.b_copiar_tr, False, False, 0)
        caixa.pack_start(pe, False, False, 0)

        cor = Gdk.RGBA(0.95, 0.66, 0.15, 1)
        self._duvida = self.buf.create_tag("duvida", underline=Pango.Underline.ERROR, underline_rgba=cor)
        verde = Gdk.RGBA(0.25, 0.72, 0.48, 1)
        self._trocada = self.buf.create_tag("trocada", underline=Pango.Underline.SINGLE, underline_rgba=verde)

        self.idioma.connect("changed", lambda *_: self.reler())
        self.corrigir.connect("toggled", lambda *_: self.reler())
        self.limpar.connect("toggled", lambda *_: self.reler())
        self.traduzir.connect("toggled", self._mostrar_traducao)
        self._sinal_para = self.para.connect("changed", lambda *_: self._agendar(50))
        self.b_idiomas.connect("clicked", lambda *_: self._abrir_idiomas(self, self._preencher_para))
        self.b_idiomas.set_sensitive(abrir_idiomas is not None)
        self.buf.connect("changed", self._mudou)
        self.vista.connect("button-release-event", self._clicou)
        self.b_copiar.connect("clicked", lambda *_: self._copiar(self.buf, self.nota, "Texto copiado."))
        self.b_copiar_tr.connect("clicked", lambda *_: self._copiar(self.buf_tr, self.nota_tr, "Tradução copiada."))
        self.show_all()
        self.reler()

    # ---------------------------------------------------------------- montagem
    @staticmethod
    def _editor():
        buf = Gtk.TextBuffer()
        vista = Gtk.TextView(buffer=buf, wrap_mode=Gtk.WrapMode.WORD_CHAR, left_margin=10, right_margin=10,
                             top_margin=8, bottom_margin=8, pixels_below_lines=3)
        rolar = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        rolar.add(vista)
        return buf, vista, rolar

    @staticmethod
    def _coluna(titulo, corpo, nota):
        c = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        c.pack_start(V.rotulo(titulo, "gc-rotulo"), False, False, 0)
        c.pack_start(corpo, True, True, 0)
        c.pack_start(nota, False, False, 0)
        return c

    def _fechou(self, *_a) -> None:
        self._vivo = False
        self._vez += 1
        self._vez_tr += 1
        if self._espera:
            GLib.source_remove(self._espera)
            self._espera = 0
        ocr.encerrar()
        from . import traducao

        traducao.encerrar()

    def texto(self) -> str:
        return self.buf.get_text(self.buf.get_start_iter(), self.buf.get_end_iter(), True)

    def _copiar(self, buf, nota, aviso) -> None:
        conteudo = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), True)
        try:
            subprocess.run(["wl-copy"], input=conteudo.encode(), check=True, timeout=5)
            nota.set_text(aviso)
        except (OSError, subprocess.SubprocessError):
            nota.set_text("Não consegui copiar.")

    # ---------------------------------------------------------------- leitura
    def reler(self) -> None:
        self._vez += 1
        vez, idioma = self._vez, self.idioma.get_active_id()
        corrigir, limpar = self.corrigir.get_active(), self.limpar.get_active()
        self.nota.set_text("Lendo…")
        ocr.encerrar()

        def trabalho() -> None:
            try:
                r = ocr.ler(self._im, idioma, corrigir, limpar)
                GLib.idle_add(self._leu, vez, r, None)
            except Exception as exc:
                GLib.idle_add(self._leu, vez, None, str(exc))

        threading.Thread(target=trabalho, daemon=True).start()

    def _leu(self, vez, r, erro) -> bool:
        if not self._vivo or vez != self._vez:
            return False
        if erro:
            self.nota.set_text(erro)
            return False
        self.leitura = r
        self._mexendo = True
        for ini, fim, _p in self._marcas:
            self.buf.delete_mark(ini)
            self.buf.delete_mark(fim)
        self._marcas = []
        self.buf.set_text(r.texto)
        for p in r.palavras:
            if not (p.duvida or p.lido):
                continue
            a, b = self.buf.get_iter_at_offset(p.inicio), self.buf.get_iter_at_offset(p.inicio + len(p.texto))
            self.buf.apply_tag(self._duvida if p.duvida else self._trocada, a, b)
            self._marcas.append((self.buf.create_mark(None, a, False), self.buf.create_mark(None, b, True), p))
        self._mexendo = False
        self._resumo()
        if self._copiar_ao_ler and r.palavras:
            resumo = self.nota.get_text()
            self._copiar(self.buf, self.nota, f"Texto copiado · {resumo}")
        self._agendar(50)
        return False

    def _resumo(self) -> None:
        r = self.leitura
        if not r.palavras:
            self.nota.set_text("Nenhum texto encontrado nesta foto.")
            return
        d = sum(p.duvida for *_x, p in self._marcas)
        t = sum(bool(p.lido) for *_x, p in self._marcas)
        partes = [ocr.nome(r.idioma), f"certeza {r.confianca}%"]
        partes.append(f"{t} corrigida" + "s" * (t != 1) if t else "nada corrigido")
        partes.append(f"{d} para conferir" if d else "nada para conferir")
        e = sum(p.figura and p.texto != "•" for p in r.palavras)
        if e:
            partes.append(f"{e} emoji" + "s" * (e != 1))
        self.nota.set_text(" · ".join(partes))

    # ---------------------------------------------------------------- palavras marcadas
    def _clicou(self, vista, ev) -> bool:
        if ev.button != 1 or self.buf.get_has_selection():
            return False
        x, y = vista.window_to_buffer_coords(Gtk.TextWindowType.WIDGET, int(ev.x), int(ev.y))
        achou, onde = vista.get_iter_at_location(x, y)
        if achou:
            self.opcoes(onde.get_offset())
        return False

    def opcoes(self, posicao: int):
        for marca in self._marcas:
            a, b = (self.buf.get_iter_at_mark(m) for m in marca[:2])
            if a.get_offset() <= posicao < b.get_offset():
                break
        else:
            return None
        p = marca[2]
        menu = Gtk.Menu(attach_widget=self.vista)
        escolhas = [p.lido] if p.lido else []
        escolhas += [s for s in p.sugestoes if s != p.texto]
        for s in escolhas:
            item = Gtk.MenuItem(label=f"Voltar para “{s}”" if s == p.lido else s)
            item.connect("activate", lambda _i, s=s: self.trocar(marca, s))
            menu.append(item)
        if escolhas:
            menu.append(Gtk.SeparatorMenuItem())
        fica = Gtk.MenuItem(label="Está certo assim")
        fica.connect("activate", lambda *_: self.trocar(marca, None))
        menu.append(fica)
        menu.show_all()
        ret = self.vista.get_iter_location(a)
        ret.x, ret.y = self.vista.buffer_to_window_coords(Gtk.TextWindowType.WIDGET, ret.x, ret.y)
        menu.popup_at_rect(self.vista.get_window(Gtk.TextWindowType.WIDGET), ret, Gdk.Gravity.SOUTH_WEST,
                           Gdk.Gravity.NORTH_WEST, None)
        return menu

    def trocar(self, marca, nova: str | None) -> None:
        if marca not in self._marcas:
            return
        self._marcas.remove(marca)
        a, b = (self.buf.get_iter_at_mark(m) for m in marca[:2])
        self.buf.remove_all_tags(a, b)
        if nova is not None:
            self.buf.begin_user_action()
            self.buf.delete(a, b)
            self.buf.insert(a, nova)
            self.buf.end_user_action()
        self.buf.delete_mark(marca[0])
        self.buf.delete_mark(marca[1])
        self._resumo()

    # ---------------------------------------------------------------- tradução
    def _mudou(self, *_a) -> None:
        if not self._mexendo:
            self._agendar(700)

    def _mostrar_traducao(self, *_a) -> None:
        ligada = self.traduzir.get_active()
        for w in (self.col_tr, self.para, self.b_idiomas, self.b_copiar_tr):
            w.set_visible(ligada)
        if ligada:
            self._preencher_para()

    def _origem(self) -> str:
        return ocr.CURTO.get(self.leitura.idioma, "") if self.leitura else ""

    def _preencher_para(self) -> None:
        from .traducao import idiomas, nome

        atual = self.para.get_active_id()
        self.para.handler_block(self._sinal_para)
        self.para.remove_all()
        codigos = ["en"]
        self.para.append("en", nome("en"))
        for i in idiomas():
            codigos.append(i["codigo"])
            self.para.append(i["codigo"], i["nome"] if i["pronto"] else f"{i['nome']} (baixar)")
        querido = atual or ("en" if self._origem() == "pt" else "pt")
        self.para.set_active_id(querido if querido in codigos else codigos[0])
        self.para.handler_unblock(self._sinal_para)
        self._agendar(50)

    def _faltam(self) -> list[dict]:
        """Os idiomas deste par que ainda não estão no computador. O inglês vem junto com os outros."""
        from .traducao import idiomas

        par = {self._origem(), self.para.get_active_id()}
        return [i for i in idiomas() if i["codigo"] in par and not i["pronto"]]

    def _baixar(self, *_a) -> None:
        from .traducao import baixar_idioma

        falta = self._faltam()
        if self._baixando or not falta:
            return
        self._baixando = True
        self.b_baixar.set_sensitive(False)

        def avisar(texto) -> bool:
            if self._vivo:
                self.b_baixar.set_label(texto)
            return False

        def fim(erro) -> bool:
            self._baixando = False
            if self._vivo:
                self.b_baixar.set_sensitive(True)
                self._preencher_para()
                if erro:
                    self._vez_tr += 1
                    self._agendar(0)
                    GLib.timeout_add(80, lambda: self._vivo and self.nota_tr.set_text(erro) and False)
            return False

        def trabalho() -> None:
            try:
                for i in falta:
                    baixar_idioma(i["codigo"], lambda _f, m, n=i["nome"]: GLib.idle_add(avisar, f"{n}: {m}"))
                GLib.idle_add(fim, None)
            except Exception as exc:
                GLib.idle_add(fim, str(exc))

        threading.Thread(target=trabalho, daemon=True).start()

    def _agendar(self, ms: int) -> None:
        if self._espera:
            GLib.source_remove(self._espera)
            self._espera = 0
        if self.traduzir.get_active():
            self._espera = GLib.timeout_add(ms, self._traduzir)

    def _traduzir(self) -> bool:
        self._espera = 0
        self._vez_tr += 1
        vez, texto, de, para = self._vez_tr, self.texto(), self._origem(), self.para.get_active_id()
        if not self.leitura or not para:
            return False
        self.b_baixar.set_visible(False)
        if not de:
            self.nota_tr.set_text("Não há tradução a partir deste idioma.")
            return False
        if de == para or not texto.strip():
            self.buf_tr.set_text("")
            self.nota_tr.set_text("O texto já está neste idioma." if texto.strip() else "")
            return False
        falta = self._faltam()
        self.b_baixar.set_visible(bool(falta))
        if falta:
            if not self._baixando:
                self.b_baixar.set_label("Baixar " + " e ".join(i["nome"] for i in falta) + f" ({sum(i['bytes'] for i in falta) / 1e6:.0f} MB)")
            self.buf_tr.set_text("")
            self.nota_tr.set_text("Só na primeira vez. Depois a tradução funciona sem internet.")
            return False
        self.nota_tr.set_text("Traduzindo…")

        def trabalho() -> None:
            from . import traducao

            try:
                GLib.idle_add(self._traduziu, vez, traducao.traduzir(texto, de, para), None)
            except Exception as exc:
                GLib.idle_add(self._traduziu, vez, "", str(exc))

        threading.Thread(target=trabalho, daemon=True).start()
        return False

    def _traduziu(self, vez, saida, erro) -> bool:
        if self._vivo and vez == self._vez_tr:
            self.buf_tr.set_text(saida)
            self.nota_tr.set_text(erro or "Tradução automática: confira antes de usar.")
        return False


def main() -> int:
    """`python -m servidor.texto_ui FOTO`: lê, copia e mostra o texto de uma captura."""
    from PIL import Image

    with Image.open(sys.argv[1]) as foto:
        im = foto.convert("RGBA")
    janela = JanelaTexto(None, im, mostrar_idiomas, copiar=True)
    janela.set_icon_name("gurim-captura")
    janela.connect("destroy", Gtk.main_quit)
    janela.present()
    Gtk.main()
    return 0


if __name__ == "__main__":
    sys.exit(main())
