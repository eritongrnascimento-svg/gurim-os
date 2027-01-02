"""Gurim Player: modo Comparar vídeos.

Dois vídeos na mesma janela, presos ao mesmo relógio: tocam, pausam e pulam juntos. Sobre cada um aparece o FPS
real (gurim_player_fps) e, embaixo, o gráfico dos dois. Serve para comparar gravações de jogos.
"""
import os
import time

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gst", "1.0")
from gi.repository import Gdk, Gio, GLib, Gst, Gtk  # noqa: E402

import gurim_player_fps as fps  # noqa: E402
import gurim_player_midia as midia  # noqa: E402
import gurim_player_servicos as sv  # noqa: E402

CORES = {"A": "#F6B800", "B": "#5AA9FF"}
SEM_TEXTO = ~0x4              # playbin sem legendas
ESPERA = 40 * Gst.MSECOND     # folga para os dois começarem no mesmo instante
CSS = f"""
.gp .cmp, .gp .cmp label {{ color: #EDEDF2; }}
.gp .cmp {{ background-color: #050608; }}
.gp .cmp .cmp-barra {{ padding: 6px 14px; background-color: #0B0D12; }}
.gp .cmp button, .gp .cmp spinbutton, .gp .cmp entry {{ background-image: none; background-color: transparent; color: #EDEDF2;
    border: 1px solid alpha(white, 0.16); box-shadow: none; text-shadow: none; }}
.gp .cmp button:hover {{ border-color: alpha(white, 0.40); }}
.gp .cmp button:checked {{ background-color: alpha(white, 0.14); border-color: alpha(white, 0.55); }}
.gp .cmp button:disabled, .gp .cmp button:disabled label {{ color: alpha(#EDEDF2, 0.35); }}
.gp .cmp button.plano {{ border: none; }}
.gp .cmp button.cheio, .gp .cmp button.cheio label {{ background-color: {CORES["A"]}; color: #0A1430; border: none; font-weight: 700; }}
.gp .cmp .cmp-video {{ background-color: black; }}
.gp .cmp .cmp-placar {{ background-color: alpha(#050608, 0.78); border-radius: 4px; padding: 8px 12px; margin: 10px; }}
.gp .cmp .cmp-fps {{ font-family: "Inter Display", Inter, sans-serif; font-size: 26pt; font-weight: 700;
    font-feature-settings: "tnum"; }}
.gp .cmp .cmp-a {{ color: {CORES["A"]}; }}
.gp .cmp .cmp-b {{ color: {CORES["B"]}; }}
.gp .cmp .cmp-letra {{ font-weight: 800; font-size: 12pt; }}
.gp .cmp .cmp-num {{ font-feature-settings: "tnum"; font-size: 9.5pt; }}
.gp .cmp .cmp-fraco {{ color: alpha(#EDEDF2, 0.72); font-size: 9.5pt; }}
"""


def _classe(w, *classes):
    for c in classes:
        w.get_style_context().add_class(c)
    return w


def _n(v, casas=0):
    return f"{v:.{casas}f}".replace(".", ",")


class Lado:
    """Um dos vídeos: reprodução, painel e análise."""

    def __init__(self, dono, letra):
        self.dono, self.letra = dono, letra
        self.caminho = None
        self.play = self.tela = self.analise = None
        self.pronto = self.acabou = False
        self.duracao = 0.0
        self.inicio = 0.0             # instante do vídeo que corresponde ao zero da comparação
        self._montar()

    def _montar(self):
        cor = "cmp-" + self.letra.lower()
        self.painel = _classe(Gtk.Overlay(), "cmp-video")
        self.painel.set_size_request(300, 150)
        self.caixa = _classe(Gtk.EventBox(), "cmp-video")
        self.caixa.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        self.caixa.connect("button-press-event", self.dono.clique)
        self.painel.add(self.caixa)
        self.caixa.drag_dest_set(Gtk.DestDefaults.ALL, [], Gdk.DragAction.COPY)
        self.caixa.drag_dest_add_uri_targets()
        self.caixa.connect("drag-data-received", self._soltaram)

        self.vazio = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        self.vazio.pack_start(_classe(Gtk.Label(label=f"Vídeo {self.letra}"), "titulo", cor), False, False, 0)
        self.aviso = _classe(Gtk.Label(label="Escolha um arquivo ou solte aqui", wrap=True, max_width_chars=40,
                                       justify=Gtk.Justification.CENTER), "cmp-fraco")
        self.vazio.pack_start(self.aviso, False, False, 0)
        b = _classe(Gtk.Button(label="Escolher vídeo…", halign=Gtk.Align.CENTER), "cheio")
        b.connect("clicked", lambda *_: self.dono.escolher(self))
        self.vazio.pack_start(b, False, False, 0)
        self.painel.add_overlay(self.vazio)

        self.placar = _classe(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, halign=Gtk.Align.START, valign=Gtk.Align.START), "cmp-placar")
        linha = Gtk.Box(spacing=8)
        linha.pack_start(_classe(Gtk.Label(label=self.letra), "cmp-letra", cor), False, False, 0)
        self.nome = _classe(Gtk.Label(xalign=0, ellipsize=3, max_width_chars=26), "cmp-num")
        linha.pack_start(self.nome, False, False, 0)
        self.placar.pack_start(linha, False, False, 0)
        linha = Gtk.Box(spacing=8)
        self.l_fps = _classe(Gtk.Label(label="—", xalign=0), "cmp-fps", cor)
        linha.pack_start(self.l_fps, False, False, 0)
        self.l_legenda = _classe(Gtk.Label(label="FPS real", xalign=0, valign=Gtk.Align.END, margin_bottom=7), "cmp-fraco")
        linha.pack_start(self.l_legenda, False, False, 0)
        self.placar.pack_start(linha, False, False, 0)
        self.l_contas = _classe(Gtk.Label(xalign=0), "cmp-num")
        self.l_arquivo = _classe(Gtk.Label(xalign=0), "cmp-fraco")
        self.placar.pack_start(self.l_contas, False, False, 0)
        self.placar.pack_start(self.l_arquivo, False, False, 0)
        self.painel.add_overlay(self.placar)
        self.painel.set_overlay_pass_through(self.placar, True)
        self.painel.show_all()
        self.vazio.set_no_show_all(True)
        self.placar.set_no_show_all(True)
        self.placar.hide()

    def _soltaram(self, _w, _ctx, _x, _y, dados, _info, _t):
        caminhos = [Gio.File.new_for_uri(u).get_path() for u in dados.get_uris()]
        self.dono.abrir_em(self, [c for c in caminhos if c])

    # ------------------------------------------------------------ reprodução
    def _criar(self):
        """Uma vez só por lado: desfazer e refazer a área de vídeo da placa derruba o programa em alguns drivers."""
        self.play = Gst.ElementFactory.make("playbin", None)
        self.play.set_property("flags", int(self.play.get_property("flags")) & SEM_TEXTO)
        self.play.use_clock(self.dono.relogio)
        self.play.set_start_time(Gst.CLOCK_TIME_NONE)      # o zero de cada vídeo é dado por Comparar._soltar
        bus = self.play.get_bus()
        bus.add_signal_watch()
        bus.connect("message", self._mensagem)
        self.trocar_saida()

    def trocar_saida(self):
        if self.tela:
            self.play.set_state(Gst.State.NULL)
            self.caixa.remove(self.tela)
        self.tela, saida, self.gl = self.dono.saida_video()
        self.play.set_property("video-sink", saida)
        self.caixa.add(self.tela)

    def abrir(self, caminho, analise=None):
        self.fechar(manter=analise)
        if not self.play:
            self._criar()
        self.caminho = caminho
        uri = Gio.File.new_for_path(caminho).get_uri()
        self.play.set_property("uri", uri)
        self.tela.show()
        self.nome.set_text(os.path.basename(caminho))
        self.nome.set_tooltip_text(caminho)
        self.vazio.hide()
        self.placar.show()
        self.analise = analise or fps.Analise(uri).iniciar()
        self.dono.ajustar_som()
        self.play.set_state(Gst.State.PAUSED)

    def fechar(self, manter=None):
        if self.analise and self.analise is not manter:
            self.analise.cancelar()
        self.analise = self.caminho = None
        if self.play:
            self.play.set_state(Gst.State.NULL)
            self.tela.hide()
        self.pronto = self.acabou = False
        self.duracao = 0.0
        self.placar.hide()
        self.vazio.show()

    def _falhou(self, texto):
        self.fechar()
        self.aviso.set_text(f"Não consegui abrir este vídeo: {texto}")
        self.dono.mudou_lado(self)

    def _mensagem(self, _bus, m):
        if not self.caminho:
            return                     # resto do vídeo que já foi fechado
        if m.type == Gst.MessageType.ASYNC_DONE and m.src == self.play:
            if self.pronto:
                self.dono.chegou(self)
                return
            self.pronto = True
            ok, d = self.play.query_duration(Gst.Format.TIME)
            self.duracao = d / Gst.SECOND if ok and d > 0 else 0.0
            self.dono.mudou_lado(self)
        elif m.type == Gst.MessageType.EOS:
            self.acabou = True
            self.dono.fim(self)
        elif m.type == Gst.MessageType.ERROR:
            erro, _d = m.parse_error()
            origem = m.src.get_name().lower() if m.src else ""
            if self.gl and ("gl" in origem or "sink" in origem):
                GLib.idle_add(self.dono.sem_gl)
                return
            GLib.idle_add(lambda: (self._falhou(erro.message), False)[1])


class Grafico(Gtk.DrawingArea):
    """FPS real dos dois vídeos ao longo do tempo; clicar leva os dois para aquele instante."""

    def __init__(self, dono):
        super().__init__()
        self.dono = dono
        self.set_size_request(-1, 104)
        self.series = {}
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON1_MOTION_MASK)
        self.connect("draw", self._desenhar)
        self.connect("button-press-event", self._ir)
        self.connect("motion-notify-event", self._ir)

    def _ir(self, _w, ev):
        larg = self.get_allocated_width() - 52
        self.dono.buscar(max(0.0, min(1.0, (ev.x - 40) / larg)) * self.dono.duracao)
        return True

    def atualizar(self):
        self.series = {la.letra: [(t - la.inicio, f) for t, f in la.analise.serie(la.duracao)] if la.analise and la.duracao else []
                       for la in self.dono.lados}
        self.queue_draw()

    def _desenhar(self, w, cr):
        larg, alt = w.get_allocated_width(), w.get_allocated_height()
        x0, y0, lg, ag = 40, 10, larg - 52, alt - 20
        dur = self.dono.duracao or 1.0
        maior = max([f for s in self.series.values() for _t, f in s] + [30])
        teto = next((t for t in (30, 60, 90, 120, 144, 165, 240, 360) if maior <= t + 2), maior)
        ini, fim = self.dono.trecho()
        if (ini, fim) != (0.0, self.dono.duracao):
            cr.set_source_rgba(1, 1, 1, 0.07)
            cr.rectangle(x0 + lg * ini / dur, y0, lg * (fim - ini) / dur, ag)
            cr.fill()
        cr.select_font_face("Inter")
        cr.set_font_size(11)
        for v in (0, teto / 2, teto):
            y = y0 + ag * (1 - v / teto)
            cr.set_source_rgba(1, 1, 1, 0.13)
            cr.set_line_width(1)
            cr.move_to(x0, round(y) + 0.5)
            cr.line_to(x0 + lg, round(y) + 0.5)
            cr.stroke()
            cr.set_source_rgba(0.93, 0.93, 0.95, 0.75)
            txt = str(int(v))
            cr.move_to(x0 - 8 - cr.text_extents(txt).x_advance, y + 4)
            cr.show_text(txt)
        for letra, serie in self.series.items():
            c = Gdk.RGBA()
            c.parse(CORES[letra])
            cr.set_source_rgba(c.red, c.green, c.blue, 0.95)
            cr.set_line_width(1.8)
            aberto = False
            for t, f in serie:
                if not 0 <= t <= dur:
                    continue
                (cr.line_to if aberto else cr.move_to)(x0 + lg * t / dur, y0 + ag * (1 - min(1, f / teto)))
                aberto = True
            cr.stroke()
        x = x0 + lg * min(1, self.dono.posicao() / dur)
        cr.set_source_rgba(1, 1, 1, 0.9)
        cr.set_line_width(1.5)
        cr.move_to(x, y0 - 4)
        cr.line_to(x, y0 + ag + 4)
        cr.stroke()


class Comparar(Gtk.Box):
    """A tela inteira do modo. `janela` é a do Player; `saida_video()` devolve (widget, sink, usa GL)."""

    def __init__(self, janela, saida_video, ao_fechar):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        _classe(self, "cmp")
        self.janela, self.saida_video, self.ao_fechar = janela, saida_video, ao_fechar
        self.relogio = Gst.SystemClock.obtain()
        self.tocando = self.quer_tocar = False
        self.t0 = self.corrido = 0.0       # instante do último pulo e quanto andou desde ele
        self.base = 0
        self.esperando, self.proximo, self._pulo_em = set(), None, 0.0
        self.duracao = 0.0
        self.marca_ini = self.marca_fim = None
        self.som = "A"
        self.ocultar_id = 0
        self._montar()
        self.connect("map", lambda *_: self._ligar_relogio())
        self._tique_id = 0

    # ------------------------------------------------------------ tela
    def _botao(self, icone, dica, acao, texto=None):
        b = Gtk.Button(label=texto) if texto else _classe(Gtk.Button.new_from_icon_name(icone, Gtk.IconSize.BUTTON), "plano")
        b.set_tooltip_text(dica)
        b.set_valign(Gtk.Align.CENTER)
        b.connect("clicked", lambda *_: acao())
        return b

    def _opcoes(self, itens, acao):
        """Botões de escolha única. itens: [(chave, texto, dica)]"""
        caixa, grupo, botoes = Gtk.Box(spacing=4, valign=Gtk.Align.CENTER), None, {}
        for chave, texto, dica in itens:
            b = Gtk.RadioButton.new_with_label_from_widget(grupo, texto)
            b.set_mode(False)
            b.set_tooltip_text(dica)
            grupo = grupo or b
            b.connect("toggled", lambda w, k=chave: w.get_active() and acao(k))
            caixa.pack_start(b, False, False, 0)
            botoes[chave] = b
        return caixa, botoes

    def _montar(self):
        self.cima = _classe(Gtk.Box(spacing=8), "cmp-barra")
        caixa, _b = self._opcoes([("lado", "Lado a lado", "Um vídeo ao lado do outro"), ("pilha", "Empilhados", "Um vídeo em cima do outro")],
                                 self._arrumar)
        self.cima.pack_start(caixa, False, False, 0)
        self.b_trocar = self._botao(None, "A passa a ser B, e B passa a ser A", self.trocar, "Trocar A e B")
        self.cima.pack_start(self.b_trocar, False, False, 0)
        self.cima.pack_start(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL), False, False, 2)
        self.b_ini = self._botao(None, "O trecho medido começa no instante atual", lambda: self.marcar("ini"), "Medir daqui")
        self.b_fim = self._botao(None, "O trecho medido termina no instante atual", lambda: self.marcar("fim"), "Até aqui")
        self.b_tudo = self._botao(None, "Volta a medir o vídeo inteiro", lambda: self.marcar(None), "Tudo")
        for b in (self.b_ini, self.b_fim, self.b_tudo):
            self.cima.pack_start(b, False, False, 0)
        self.cima.pack_end(self._botao("window-close-symbolic", "Sair da comparação", self.ao_fechar), False, False, 0)
        self.b_copiar = self._botao(None, "Copia os números dos dois vídeos", self.copiar, "Copiar resultado")
        self.cima.pack_end(self.b_copiar, False, False, 0)
        self.pack_start(self.cima, False, False, 0)

        self.paineis = Gtk.Box(homogeneous=True, spacing=2)
        self.a, self.b = self.lados = [Lado(self, "A"), Lado(self, "B")]
        for la in self.lados:
            self.paineis.pack_start(la.painel, True, True, 0)
        self.pack_start(self.paineis, True, True, 0)

        self.baixo = _classe(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4), "cmp-barra")
        self.grafico = Grafico(self)
        self.grafico.set_tooltip_text("FPS real ao longo do tempo. Clique para ir até o instante")
        self.baixo.pack_start(self.grafico, False, False, 0)
        linha = Gtk.Box(spacing=6)
        linha.pack_start(self._botao("media-skip-backward-symbolic", "Voltar ao início (Home)", lambda: self.buscar(0)), False, False, 0)
        linha.pack_start(self._botao("go-previous-symbolic", "Quadro anterior (,)", lambda: self.passo(-1)), False, False, 0)
        self.b_tocar = self._botao("media-playback-start-symbolic", "Tocar ou pausar os dois (Espaço)", self.alternar)
        linha.pack_start(self.b_tocar, False, False, 0)
        linha.pack_start(self._botao("go-next-symbolic", "Próximo quadro (.)", lambda: self.passo(1)), False, False, 0)
        self.l_tempo = _classe(Gtk.Label(label="0:00 / 0:00"), "cmp-num")
        linha.pack_start(self.l_tempo, False, False, 6)
        linha.pack_end(self._botao("view-fullscreen-symbolic", "Tela cheia (F)", self.janela.alternar_tela_cheia), False, False, 0)
        self.volume = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 1, 0.02)
        self.volume.set_draw_value(False)
        self.volume.set_size_request(70, -1)
        self.volume.set_tooltip_text("Volume")
        self.volume.set_value(self.janela.cfg.get("volume", 0.8))
        self.volume.connect("value-changed", lambda *_: self.ajustar_som())
        linha.pack_end(self.volume, False, False, 0)
        caixa, _b = self._opcoes([("A", "A", "Ouvir o vídeo A"), ("B", "B", "Ouvir o vídeo B"), ("", "Mudo", "Sem som")], self._trocar_som)
        linha.pack_end(caixa, False, False, 0)
        linha.pack_end(_classe(Gtk.Label(label="Som"), "cmp-fraco"), False, False, 0)
        self.atraso = Gtk.SpinButton.new_with_range(-3600, 3600, 0.05)
        self.atraso.set_digits(2)
        self.atraso.set_value(0)           # sem isto o campo nasce no mínimo
        self.atraso.set_width_chars(6)
        self.atraso.set_valign(Gtk.Align.CENTER)
        self.atraso.set_tooltip_text("Adianta (+) ou atrasa (−) o vídeo B, em segundos, para os dois mostrarem o mesmo momento")
        self.atraso.connect("value-changed", self._mudou_atraso)
        linha.pack_end(self.atraso, False, False, 0)
        linha.pack_end(_classe(Gtk.Label(label="Ajuste de B"), "cmp-fraco"), False, False, 0)
        self.baixo.pack_start(linha, False, False, 0)
        self.pack_start(self.baixo, False, False, 0)
        self._conferir_botoes()

    def _arrumar(self, modo):
        self.paineis.set_orientation(Gtk.Orientation.VERTICAL if modo == "pilha" else Gtk.Orientation.HORIZONTAL)

    def _conferir_botoes(self):
        tem = any(la.pronto for la in self.lados)
        for b in (self.b_tocar, self.b_ini, self.b_fim):
            b.set_sensitive(tem)
        self.b_tudo.set_sensitive(self.marca_ini is not None or self.marca_fim is not None)
        self.b_trocar.set_sensitive(all(la.caminho for la in self.lados))
        self.atraso.set_sensitive(all(la.pronto for la in self.lados))
        self.b_copiar.set_sensitive(tem)

    def clique(self, _w, ev):
        if ev.type == Gdk.EventType._2BUTTON_PRESS:
            self.janela.alternar_tela_cheia()
        elif ev.type == Gdk.EventType.BUTTON_PRESS and ev.button == 1:
            self.alternar()
        return True

    def mostrar_barras(self):
        """Em tela cheia, as barras somem depois de 2,5 s sem mexer o mouse; os placares ficam."""
        self.cima.show()
        self.baixo.show()
        if self.ocultar_id:
            GLib.source_remove(self.ocultar_id)
            self.ocultar_id = 0
        if self.janela.cheia:
            self.ocultar_id = GLib.timeout_add(2500, self._ocultar)

    def _ocultar(self):
        self.ocultar_id = 0
        if self.janela.cheia and self.tocando:
            self.cima.hide()
            self.baixo.hide()
        return False

    def tecla(self, ev):
        k = ev.keyval
        if ev.state & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.MOD1_MASK):
            return False
        acoes = {Gdk.KEY_space: self.alternar, Gdk.KEY_Home: lambda: self.buscar(0), Gdk.KEY_comma: lambda: self.passo(-1),
                 Gdk.KEY_period: lambda: self.passo(1), Gdk.KEY_Left: lambda: self.buscar(self.alvo() - 5),
                 Gdk.KEY_Right: lambda: self.buscar(self.alvo() + 5), Gdk.KEY_f: self.janela.alternar_tela_cheia,
                 Gdk.KEY_F: self.janela.alternar_tela_cheia, Gdk.KEY_F11: self.janela.alternar_tela_cheia}
        if k == Gdk.KEY_Escape and self.janela.cheia:
            self.janela.unfullscreen()
        elif k in acoes:
            acoes[k]()
        else:
            return False
        self.mostrar_barras()
        return True

    # ------------------------------------------------------------ arquivos
    def escolher(self, lado):
        d = Gtk.FileChooserNative(title="Escolher vídeo (dois de uma vez também vale)", transient_for=self.janela,
                                  action=Gtk.FileChooserAction.OPEN, select_multiple=True)
        filtro = Gtk.FileFilter()
        filtro.set_name("Vídeos")
        filtro.add_mime_type("video/*")
        for ext in sorted(sv.VIDEO_EXT):
            filtro.add_pattern("*" + ext)
            filtro.add_pattern("*" + ext.upper())
        d.add_filter(filtro)
        outro = self.b if lado is self.a else self.a
        pasta = os.path.dirname(outro.caminho) if outro.caminho else GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_VIDEOS)
        if pasta and os.path.isdir(pasta):
            d.set_current_folder(pasta)
        if d.run() == Gtk.ResponseType.ACCEPT:
            self.abrir_em(lado, d.get_filenames())

    def abrir_em(self, lado, caminhos):
        """Um arquivo vai para o lado pedido; dois ocupam os dois lados."""
        self.pausar()
        if len(caminhos) > 1:
            pares = zip(self.lados, caminhos)
        else:
            pares = [(lado, c) for c in caminhos]
        for la, c in list(pares):
            self.marca_ini = self.marca_fim = None
            la.abrir(c)
        self._conferir_botoes()

    def trocar(self):
        self.pausar()
        (ca, aa), (cb, ab) = ((la.caminho, la.analise) for la in self.lados)
        atraso = self.atraso.get_value()
        for la, outra in zip(self.lados, (ab, aa)):
            la.fechar(manter=la.analise)
        self.a.abrir(cb, ab)
        self.b.abrir(ca, aa)
        self.atraso.set_value(-atraso)

    def sem_gl(self):
        """A placa não desenhou (driver ou sessão sem suporte): reabre os dois pela CPU."""
        if os.environ.get("GURIM_PLAYER_SINK") != "gtk":
            os.environ["GURIM_PLAYER_SINK"] = "gtk"
            for la in self.lados:
                if la.caminho:
                    c, a = la.caminho, la.analise
                    la.fechar(manter=a)
                    la.trocar_saida()
                    la.abrir(c, a)
                elif la.play:
                    la.trocar_saida()
        return False

    def mudou_lado(self, _lado):
        """Um vídeo ficou pronto (ou falhou): refaz a duração e alinha os dois no começo."""
        self._conferir_botoes()
        if any(la.caminho and not la.pronto for la in self.lados):
            return
        self._alinhar()
        self.buscar(0)

    def _alinhar(self):
        d = self.atraso.get_value() if all(la.caminho for la in self.lados) else 0.0
        self.a.inicio, self.b.inicio = max(0.0, -d), max(0.0, d)
        self.duracao = max([la.duracao - la.inicio for la in self.lados if la.pronto] + [0.0])

    def _mudou_atraso(self, *_):
        t = self.alvo()
        self._alinhar()
        self.buscar(t)

    # ------------------------------------------------------------ os dois juntos
    def posicao(self):
        t = self.t0 + self.corrido
        if self.tocando:
            t = self.t0 + max(0.0, (self.relogio.get_time() - self.base) / Gst.SECOND)
        return min(t, self.duracao) if self.duracao else 0.0

    def alvo(self):
        return self.proximo if self.proximo is not None else self.posicao()

    def _prontos(self):
        return [la for la in self.lados if la.pronto]

    def alternar(self):
        if self.quer_tocar:
            self.pausar()
            if len(self._prontos()) == 2:
                self.buscar(self.alvo())       # cada um parou num quadro: acerta os dois no mesmo instante
        elif self._prontos():
            self.quer_tocar = True
            if all(la.acabou for la in self._prontos()) or self.posicao() >= self.duracao - 0.05:
                self.buscar(0)
            elif not self.esperando:
                self._soltar()
        self._atualizar_tocar()

    def pausar(self):
        self.quer_tocar = False
        self._parar()
        self._atualizar_tocar()

    def _parar(self):
        if self.tocando:
            self.corrido = max(0.0, (self.relogio.get_time() - self.base) / Gst.SECOND)
            self.tocando = False
            for la in self._prontos():
                la.play.set_state(Gst.State.PAUSED)

    def _soltar(self):
        """Solta os dois com o mesmo zero no mesmo relógio: é isto que os mantém juntos."""
        self.base = self.relogio.get_time() + ESPERA - int(self.corrido * Gst.SECOND)
        self.tocando = True
        for la in self._prontos():
            la.play.set_base_time(self.base)
            la.play.set_state(Gst.State.PLAYING)

    def buscar(self, t):
        t = max(0.0, min(t, self.duracao))
        if self.esperando and time.monotonic() - self._pulo_em < 5:
            self.proximo = t           # arrastando: só o último pedido interessa
            return
        self._parar()
        self.t0, self.corrido, self.proximo = t, 0.0, None
        self._pulo_em = time.monotonic()
        self.esperando = set(self._prontos())
        for la in list(self.esperando):
            la.acabou = False
            alvo = min(t + la.inicio, max(0.0, la.duracao - 0.1))
            if not la.play.seek_simple(Gst.Format.TIME, Gst.SeekFlags.FLUSH | Gst.SeekFlags.ACCURATE, int(alvo * Gst.SECOND)):
                self.esperando.discard(la)
        self._atualizar(True)

    def chegou(self, lado):
        self.esperando.discard(lado)
        if self.esperando:
            return
        if self.proximo is not None:
            self.buscar(self.proximo)
        elif self.quer_tocar and not self.tocando:
            self._soltar()

    def fim(self, _lado):
        if all(la.acabou for la in self._prontos()):
            self.pausar()

    def passo(self, sentido):
        self.pausar()
        taxas = [la.analise.fps_arquivo() for la in self._prontos() if la.analise]
        self.buscar(self.alvo() + sentido / (max(taxas + [0]) or 60))

    def _trocar_som(self, qual):
        self.som = qual
        self.ajustar_som()

    def ajustar_som(self):
        for la in self.lados:
            if la.play:
                la.play.set_property("volume", self.volume.get_value() ** 2)
                la.play.set_property("mute", la.letra != self.som)

    # ------------------------------------------------------------ números
    def trecho(self):
        ini, fim = self.marca_ini or 0.0, self.marca_fim if self.marca_fim is not None else self.duracao
        return (ini, fim) if fim > ini else (0.0, self.duracao)

    def marcar(self, qual):
        t = self.posicao()
        if qual is None:
            self.marca_ini = self.marca_fim = None
        elif qual == "ini":
            self.marca_ini = t
            if self.marca_fim is not None and self.marca_fim <= t:
                self.marca_fim = None
        else:
            self.marca_fim = t
            if self.marca_ini is not None and self.marca_ini >= t:
                self.marca_ini = None
        self._conferir_botoes()
        self._atualizar(True)

    def contas(self, la):
        if not la.analise:
            return None
        ini, fim = self.trecho()
        return la.analise.resumo(ini + la.inicio, min(fim + la.inicio, la.duracao or fim + la.inicio))

    def _ligar_relogio(self):
        if not self._tique_id:
            self._tique_id = GLib.timeout_add(100, self._tique)

    def _tique(self):
        if not self.get_mapped():
            self._tique_id = 0
            return False
        self._vez = (getattr(self, "_vez", 0) + 1) % 5
        self._atualizar(self._vez == 0)
        return True

    def _atualizar(self, tudo=False):
        t = self.alvo()
        self.l_tempo.set_text(f"{sv.tempo(t)} / {sv.tempo(self.duracao)}")
        for la in self.lados:
            if la.analise:
                self._placar(la, t, tudo)
        if tudo:
            self.grafico.atualizar()
        elif self.tocando:
            self.grafico.queue_draw()

    def _placar(self, la, t, tudo):
        an = la.analise
        pos = t + la.inicio
        if la.duracao and pos > la.duracao + 0.05:
            la.l_fps.set_text("—")
            la.l_legenda.set_text("terminou")
        else:
            f = an.fps_em(pos)
            la.l_fps.set_text("—" if f is None else str(round(f)))
            la.l_legenda.set_text("FPS real" if f else "medindo…" if f is None else "imagem parada")
        if not tudo:
            return
        r = self.contas(la)
        if r:
            la.l_contas.set_text(f"média {_n(r['media'], 1)}  ·  1% pior {_n(r['baixo'], 1)}  ·  maior travada {_n(r['maior'])} ms")
        else:
            la.l_contas.set_text("")
        partes = [f"arquivo a {_n(an.fps_arquivo(), 1).replace(',0', '')} FPS"] if an.quadros > 1 else []
        if r:
            partes.append(f"{_n(r['repetidos'])}% repetidos")
            if r["parado"] >= 1:
                partes.append(f"{_n(r['parado'])} s parado")
        if an.erro:
            partes = ["não deu para medir este vídeo"]
        elif not an.fim and la.duracao:
            partes.append(f"medindo {min(99, int(100 * an.ate / la.duracao))}%")
        la.l_arquivo.set_text("  ·  ".join(partes))

    def resultado(self):
        ini, fim = self.trecho()
        linhas = [f"Comparação do Gurim Player ({midia.tempo(ini)} a {midia.tempo(fim)})"]
        for la in self.lados:
            r = self.contas(la)
            if r:
                linhas.append(f"{la.letra}: {os.path.basename(la.caminho)}\n   FPS real médio {_n(r['media'], 1)} | 1% pior {_n(r['baixo'], 1)}"
                              f" | maior travada {_n(r['maior'])} ms | quadros repetidos {_n(r['repetidos'])}%"
                              f" | arquivo a {_n(la.analise.fps_arquivo(), 1)} FPS" + ("" if la.analise.fim else " | medição ainda em andamento"))
        return "\n".join(linhas)

    def copiar(self):
        Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(self.resultado(), -1)
        self.b_copiar.set_label("Copiado")
        GLib.timeout_add(1500, lambda: (self.b_copiar.set_label("Copiar resultado"), False)[1])

    def _atualizar_tocar(self):
        self.b_tocar.set_image(Gtk.Image.new_from_icon_name(
            "media-playback-pause-symbolic" if self.quer_tocar else "media-playback-start-symbolic", Gtk.IconSize.BUTTON))

    def encerrar(self):
        self.pausar()
        if self.ocultar_id:
            GLib.source_remove(self.ocultar_id)
            self.ocultar_id = 0
        self.marca_ini = self.marca_fim = None
        self.duracao = self.t0 = self.corrido = 0.0
        self.esperando, self.proximo = set(), None
        self.atraso.set_value(0)
        for la in self.lados:
            la.aviso.set_text("Escolha um arquivo ou solte aqui")
            la.fechar()
        self._conferir_botoes()
