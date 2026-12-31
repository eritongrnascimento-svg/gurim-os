"""Configurações da Captura: foto, vídeo, som, webcam e pastas. Abre com Ctrl+, ou pelo botão Ajustes.

Cada mudança é gravada na hora, no mesmo lugar que a página e a linha de comando leem.
"""
from __future__ import annotations

import sys
import threading

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk, Pango  # noqa: E402

from . import ajustes, estilo, imagem, webcam  # noqa: E402

SECOES = (("foto", "tela", "Foto"), ("video", "gravar", "Vídeo"), ("som", "som", "Som"),
          ("webcam", "webcam", "Webcam"), ("pastas", "pasta", "Pastas"))


class Painel(Gtk.Box):
    def __init__(self, janela, abrir_em: str = "foto"):
        super().__init__()
        self.janela = janela
        self.pref = ajustes.ler()
        self.montando = True
        self.lista = Gtk.ListBox()
        self.lista.get_style_context().add_class("gc-lado")
        self.lista.set_size_request(180, -1)
        self.pilha = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=140)
        for codigo, icone, nome in SECOES:
            fila = Gtk.Box(spacing=11)
            fila.pack_start(self._icone(icone), False, False, 0)
            fila.pack_start(estilo.rotulo(nome), True, True, 0)
            linha = Gtk.ListBoxRow()
            linha.add(fila)
            linha.codigo = codigo
            self.lista.add(linha)
            rolar = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
            corpo = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=9, margin=22, margin_top=18)
            corpo.get_style_context().add_class("gc-corpo")
            corpo.pack_start(estilo.rotulo(nome, "gc-titulo"), False, False, 0)
            getattr(self, "_montar_" + codigo)(corpo)
            rolar.add(corpo)
            self.pilha.add_named(rolar, codigo)
        self.lista.connect("row-selected", lambda _l, r: r and self.pilha.set_visible_child_name(r.codigo))
        self.pack_start(self.lista, False, False, 0)
        self.pack_start(self.pilha, True, True, 0)
        self.montando = False
        self._acertar()
        self.show_all()
        codigos = [s[0] for s in SECOES]
        escolhida = self.lista.get_row_at_index(codigos.index(abrir_em) if abrir_em in codigos else 0)
        self.lista.select_row(escolhida)

    # ---------------------------------------------------------------- peças

    def _icone(self, nome: str):
        """Desenhado na cor do texto: acompanha o claro e o escuro."""
        from . import icones

        area = Gtk.DrawingArea(valign=Gtk.Align.CENTER)
        area.set_size_request(19, 19)

        def desenhar(widget, cr):
            cor = widget.get_style_context().get_color(widget.get_state_flags())
            icones.desenhar(cr, nome, 0, 0, 19, (cor.red, cor.green, cor.blue, cor.alpha))
        area.connect("draw", desenhar)
        return area

    def _cartao(self, corpo, titulo: str):
        corpo.pack_start(estilo.rotulo(titulo.upper(), "gc-rotulo", margin_top=7), False, False, 0)
        cartao = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        cartao.get_style_context().add_class("gc-cartao")
        corpo.pack_start(cartao, False, False, 0)
        return cartao

    def _linha(self, cartao, titulo: str, nota: str, widget):
        fila = Gtk.Box(spacing=16)
        fila.get_style_context().add_class("gc-linha")
        textos = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER, spacing=1)
        textos.pack_start(estilo.rotulo(titulo), False, False, 0)
        legenda = estilo.rotulo(nota, "gc-nota", wrap=True, max_width_chars=52)
        legenda.set_no_show_all(not nota)
        textos.pack_start(legenda, False, False, 0)
        widget.set_valign(Gtk.Align.CENTER)
        fila.pack_start(textos, True, True, 0)
        fila.pack_end(widget, False, False, 0)
        cartao.pack_start(fila, False, False, 0)
        fila.legenda = legenda
        return fila

    def _guardar(self, chave: str, valor) -> None:
        if self.montando or self.pref.get(chave) == valor:
            return
        self.pref = ajustes.gravar({chave: valor})
        self._acertar()

    def _chave(self, cartao, chave: str, titulo: str, nota: str = ""):
        botao = Gtk.Switch(active=self.pref[chave])
        botao.connect("notify::active", lambda b, _p: self._guardar(chave, b.get_active()))
        botao.get_accessible().set_name(titulo)
        return self._linha(cartao, titulo, nota, botao)

    def _escolha(self, cartao, chave: str, titulo: str, opcoes, nota: str = "", numero: bool = False):
        combo = Gtk.ComboBoxText()
        combo.set_size_request(230, -1)
        for opcao in opcoes:
            combo.append(str(opcao[0]), opcao[1])
        combo.set_active_id(str(self.pref[chave]))
        combo.connect("changed", lambda c: c.get_active_id() is not None and self._guardar(
            chave, int(c.get_active_id()) if numero else c.get_active_id()))
        combo.get_accessible().set_name(titulo)
        fila = self._linha(cartao, titulo, nota, combo)
        fila.combo = combo
        return fila

    def _regua(self, cartao, chave: str, titulo: str, sufixo: str, nota: str = "", passo: int = 1):
        menor, maior = ajustes._FAIXAS[chave]
        regua = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, menor, maior, passo)
        regua.set_size_request(230, -1)
        regua.set_value(self.pref[chave])
        regua.set_value_pos(Gtk.PositionType.RIGHT)
        regua.connect("format-value", lambda _r, v: f"{int(v)}{sufixo}")
        espera = {"id": 0}

        def gravar_depois() -> bool:
            espera["id"] = 0
            self._guardar(chave, int(regua.get_value()))
            return False

        def mudou(*_a) -> None:  # arrastar não grava a cada ponto
            if espera["id"]:
                GLib.source_remove(espera["id"])
            espera["id"] = GLib.timeout_add(250, gravar_depois)

        def sair(*_a) -> None:
            if espera["id"]:
                GLib.source_remove(espera["id"])
                gravar_depois()
        regua.connect("value-changed", mudou)
        regua.connect("unrealize", sair)
        regua.get_accessible().set_name(titulo)
        return self._linha(cartao, titulo, nota, regua)

    # ---------------------------------------------------------------- seções

    def _montar_foto(self, corpo):
        c = self._cartao(corpo, "Arquivo")
        self.foto_formato = self._escolha(c, "formato", "Formato", ajustes.FORMATOS_FOTO, " ")
        self.foto_qualidade = self._regua(c, "qualidade", "Qualidade", "%")
        c = self._cartao(corpo, "O que aparece")
        self._chave(c, "ponteiro", "Ponteiro do mouse", "Vale também para o vídeo.")
        self._chave(c, "decoracao", "Barra e bordas da janela")
        self._chave(c, "sombra", "Sombra da janela")
        c = self._cartao(corpo, "Tempo")
        self._regua(c, "atraso_s", "Esperar antes da foto", " s")

    def _montar_video(self, corpo):
        c = self._cartao(corpo, "Arquivo")
        self.video_formato = self._escolha(c, "video_formato", "Formato", ajustes.FORMATOS_VIDEO, " ")
        self.video_codec = self._escolha(c, "video_codec", "Codec", ajustes.CODECS,
                                         "Automático escolhe o que abre em mais lugares.")
        c = self._cartao(corpo, "Imagem")
        self._escolha(c, "video_resolucao", "Resolução", ajustes.RESOLUCOES,
                      "Reduz a gravação até esse tamanho. Nunca amplia.")
        self._escolha(c, "video_fps", "Quadros por segundo (FPS)",
                      [(t, f"{t} FPS") for t in ajustes.TAXAS], numero=True)
        self._escolha(c, "video_qualidade", "Qualidade", ajustes.QUALIDADES)
        c = self._cartao(corpo, "Desempenho")
        self._chave(c, "video_placa", "Usar a placa de vídeo",
                    "Deixa o processador livre. Se a placa não aceitar o formato, o processador assume.")

    def _montar_som(self, corpo):
        c = self._cartao(corpo, "O que gravar")
        self._chave(c, "aplicativos", "Som dos aplicativos", "Música, jogos, chamadas: tudo o que sai no alto-falante.")
        self._chave(c, "microfone", "Microfone", "Usa o microfone padrão do sistema.")
        self.som_nota = estilo.rotulo("O GIF animado não guarda som.", "gc-nota")
        self.som_nota.set_no_show_all(True)
        corpo.pack_start(self.som_nota, False, False, 0)
        corpo.pack_start(estilo.rotulo("Antes de cada gravação a Captura confirma o que vai entrar.", "gc-nota"),
                         False, False, 0)

    def _montar_webcam(self, corpo):
        c = self._cartao(corpo, "Câmera")
        self.camera = Gtk.ComboBoxText()
        self.camera.set_size_request(230, -1)
        self.camera.connect("changed", lambda x: x.get_active_id() is not None and self._guardar(
            "webcam_dispositivo", x.get_active_id()))
        self.camera_linha = self._linha(c, "Dispositivo", " ", self.camera)
        testar = Gtk.Box(spacing=8)
        self.procurar = Gtk.Button(label="Procurar de novo")
        self.procurar.connect("clicked", lambda *_: self._listar_cameras())
        self.testar = Gtk.Button(label="Testar")
        self.testar.connect("clicked", self._testar_camera)
        testar.pack_start(self.procurar, False, False, 0)
        testar.pack_start(self.testar, False, False, 0)
        self.teste_linha = self._linha(c, "Teste", "Liga a câmera só o tempo de uma foto.", testar)
        self.visor = Gtk.Image(halign=Gtk.Align.CENTER, margin=10)
        self.visor.set_no_show_all(True)
        c.pack_start(self.visor, False, False, 0)
        c = self._cartao(corpo, "Sobre a gravação da tela")
        self._chave(c, "webcam", "Mostrar a webcam no vídeo", "Você aparece num canto da tela gravada.")
        self.cam_opcoes = [
            self._escolha(c, "webcam_canto", "Canto", ajustes.CANTOS),
            self._escolha(c, "webcam_forma", "Forma", ajustes.FORMAS),
            self._regua(c, "webcam_tamanho", "Tamanho", "%", "Largura em relação ao vídeo."),
        ]
        c = self._cartao(corpo, "Imagem da câmera")
        self._chave(c, "webcam_espelhar", "Espelhar", "Como num espelho. Desligue para mostrar textos.")
        self._listar_cameras()

    def _montar_pastas(self, corpo):
        c = self._cartao(corpo, "Onde guardar")
        self.pastas = {}
        for chave, tipo, nome in (("pasta_imagens", "imagens", "Fotos"), ("pasta_videos", "videos", "Vídeos")):
            botoes = Gtk.Box(spacing=8)
            trocar = Gtk.Button(label="Trocar…")
            trocar.connect("clicked", self._trocar_pasta, chave, tipo)
            padrao = Gtk.Button(label="Padrão")
            padrao.connect("clicked", lambda _b, x=chave: self._guardar(x, ""))
            botoes.pack_start(padrao, False, False, 0)
            botoes.pack_start(trocar, False, False, 0)
            linha = self._linha(c, nome, " ", botoes)
            linha.legenda.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
            linha.legenda.set_line_wrap(False)
            self.pastas[chave] = (linha, tipo, padrao)
        corpo.pack_start(estilo.rotulo("Trocar a pasta não move o que já está guardado.", "gc-nota"),
                         False, False, 0)

    # ---------------------------------------------------------------- comportamento

    def _acertar(self) -> None:
        """Mostra só o que vale para a escolha atual."""
        p = self.pref
        notas = {f[0]: f[2] for f in ajustes.FORMATOS_FOTO}
        self.foto_formato.legenda.set_text(notas[p["formato"]])
        self.foto_qualidade.set_sensitive(p["formato"] in ajustes.COM_QUALIDADE)
        self.foto_qualidade.legenda.set_text("" if p["formato"] in ajustes.COM_QUALIDADE
                                             else "Este formato já guarda a imagem sem perda.")
        self.foto_qualidade.legenda.set_visible(p["formato"] not in ajustes.COM_QUALIDADE)
        self.video_formato.legenda.set_text({f[0]: f[2] for f in ajustes.FORMATOS_VIDEO}[p["video_formato"]])
        aceitos = ("auto",) + ajustes.CODECS_DO_FORMATO[p["video_formato"]]
        combo = self.video_codec.combo
        antes, self.montando = self.montando, True
        combo.remove_all()
        for codigo, nome in ajustes.CODECS:
            if codigo in aceitos:
                combo.append(codigo, nome)
        combo.set_active_id(p["video_codec"])
        self.montando = antes
        gif = p["video_formato"] == "gif"
        self.video_codec.set_sensitive(not gif)
        self.som_nota.set_visible(gif)
        for linha in self.cam_opcoes:
            linha.set_sensitive(p["webcam"])
        pastas = imagem.pastas_usuario()
        for chave, (linha, tipo, padrao) in self.pastas.items():
            fora = p[chave] and str(pastas[tipo]) != p[chave]
            linha.legenda.set_text(f"{p[chave]} não está disponível. Usando {pastas[tipo]}" if fora
                                   else str(pastas[tipo]))
            linha.legenda.set_tooltip_text(linha.legenda.get_text())
            padrao.set_sensitive(bool(p[chave]))

    def _listar_cameras(self) -> None:
        cameras = webcam.listar()
        antes, self.montando = self.montando, True
        self.camera.remove_all()
        for caminho, nome in cameras:
            self.camera.append(caminho, nome)
        self.camera.set_active_id(webcam.escolher(self.pref["webcam_dispositivo"]))
        self.montando = antes
        self.camera.set_sensitive(bool(cameras))
        self.testar.set_sensitive(bool(cameras))
        self.camera_linha.legenda.set_text(
            "A câmera abre só durante a gravação." if cameras else
            "Nenhuma webcam ligada. O celular também serve, pela Câmera do Gurim.")

    def _testar_camera(self, _botao) -> None:
        dispositivo = self.camera.get_active_id()
        if not dispositivo:
            return
        self.testar.set_sensitive(False)
        self.teste_linha.legenda.set_text("Abrindo a câmera…")

        def pronto(dados, erro) -> bool:
            if self.get_toplevel() is not self.janela:
                return False
            self.testar.set_sensitive(True)
            if erro:
                self.visor.hide()
                self.teste_linha.legenda.set_text(erro)
                return False
            leitor = GdkPixbuf.PixbufLoader.new_with_type("png")
            leitor.write(dados)
            leitor.close()
            foto = leitor.get_pixbuf()
            self.visor.set_from_pixbuf(foto.flip(True) if self.pref["webcam_espelhar"] else foto)
            self.visor.show()
            self.teste_linha.legenda.set_text("A câmera está funcionando.")
            return False

        def trabalho() -> None:
            try:
                dados, erro = webcam.fotografar(dispositivo), ""
            except Exception as exc:
                dados, erro = b"", str(exc)
            GLib.idle_add(pronto, dados, erro)

        threading.Thread(target=trabalho, daemon=True).start()

    def _trocar_pasta(self, _botao, chave: str, tipo: str) -> None:
        d = Gtk.FileChooserNative(title="Escolher pasta", transient_for=self.janela,
                                  action=Gtk.FileChooserAction.SELECT_FOLDER,
                                  accept_label="Escolher", cancel_label="Cancelar")
        d.set_current_folder(str(imagem.pastas_usuario()[tipo]))
        if d.run() == Gtk.ResponseType.ACCEPT and d.get_filename():
            self._guardar(chave, d.get_filename())
        d.destroy()


def _janela(pai=None, abrir_em: str = "foto"):
    janela = Gtk.Window()
    janela.set_default_size(900, 600)
    janela.set_position(Gtk.WindowPosition.CENTER)
    if pai is not None:
        janela.set_transient_for(pai)
        janela.set_modal(True)
    estilo.vestir(janela, "Configurações da Captura")
    estilo.adicionar(janela, Painel(janela, abrir_em))
    janela.connect("key-press-event", lambda j, ev: ev.keyval == Gdk.KEY_Escape and (j.close() or True))
    return janela


def mostrar(pai=None, abrir_em: str = "foto") -> None:
    """Abre e só volta quando a janela fecha (a tela de seleção espera por isso)."""
    janela = _janela(pai, abrir_em)
    laco = GLib.MainLoop()
    janela.connect("destroy", lambda *_: laco.quit())
    janela.show()
    janela.present()
    laco.run()


def main(argv: list[str] | None = None) -> int:
    from . import db

    args = sys.argv[1:] if argv is None else argv
    GLib.set_prgname("gurim-captura")
    db.migrar()
    mostrar(None, args[0] if args else "foto")
    return 0


if __name__ == "__main__":
    sys.exit(main())
