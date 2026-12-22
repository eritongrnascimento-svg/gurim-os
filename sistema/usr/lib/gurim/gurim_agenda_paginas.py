"""Gurim Agenda: páginas Alarmes, Relógio mundial, Cronômetro, Temporizador, Lembretes, Datas especiais,
Configurações e Busca."""
import json
import math
import os
import sys
import threading
import time
from datetime import date, datetime, timedelta

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gdk, GLib, Gtk, Pango, PangoCairo  # noqa: E402

import gurim_agenda_dados as D  # noqa: E402
import gurim_agenda_google as G  # noqa: E402
from gurim_agenda_ui import (CampoData, CampoHora, botao, cartao, chips, classe, combo, confirmar,  # noqa: E402
                             dialogo, dias_da_semana, limpar, linha, marcar_chip, rotulo)


class Pagina(Gtk.Box):
    titulo = ""

    def __init__(self, janela, espaco=12):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=espaco)
        self.janela = janela

    def atualizar(self):
        pass

    def tique(self):
        pass

    def novo(self):
        pass

    def tecla(self, nome, ctrl):
        return False

    def cabecalho(self, titulo, sub=None, acao=None, texto_acao=None):
        topo = Gtk.Box(spacing=10)
        caixa = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        caixa.pack_start(rotulo(titulo, "ga-titulo"), False, False, 0)
        self.sub = rotulo(sub or "", "ga-sub")
        caixa.pack_start(self.sub, False, False, 0)
        topo.pack_start(caixa, True, True, 0)
        if acao:
            b = classe(Gtk.Button(label=texto_acao), "ga-principal")
            b.set_valign(Gtk.Align.CENTER)
            b.set_can_focus(False)
            b.set_tooltip_text("Ctrl+N")
            b.connect("clicked", lambda *_: acao())
            topo.pack_end(b, False, False, 0)
        self.pack_start(topo, False, False, 0)
        return topo

    def rolavel(self):
        rol = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        caixa = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        rol.add(caixa)
        self.pack_start(rol, True, True, 0)
        return caixa


def vazio(texto, icone):
    caixa = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin=30)
    img = Gtk.Image.new_from_icon_name(icone, Gtk.IconSize.DIALOG)
    classe(img, "ga-fraco")
    caixa.pack_start(img, False, False, 0)
    caixa.pack_start(rotulo(texto, "ga-fraco", xalign=0.5, wrap=True), False, False, 0)
    return caixa


def _fmt_cron(seg, centesimos=True):
    seg = max(0.0, seg)
    h, r = divmod(int(seg), 3600)
    m, s = divmod(r, 60)
    cs = int((seg - int(seg)) * 100)
    base = f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"
    return base + (f".{cs:02d}" if centesimos else "")


def _fmt_restante(seg):
    seg = int(math.ceil(max(0.0, seg)))
    h, r = divmod(seg, 3600)
    m, s = divmod(r, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


# ====================================================================== alarmes
class Alarmes(Pagina):
    titulo = "Alarmes"

    def __init__(self, janela):
        super().__init__(janela)
        self.cabecalho("Alarmes", "", self.novo, "+  ALARME")
        self.tocando = classe(Gtk.Box(spacing=10), "ga-card", "destaque", "ga-tocando")
        self.tocando_rot = rotulo("", "ga-medio")
        self.tocando.pack_start(Gtk.Image.new_from_icon_name("alarm-symbolic", Gtk.IconSize.LARGE_TOOLBAR),
                                False, False, 0)
        self.tocando.pack_start(self.tocando_rot, True, True, 0)
        self.tocando.pack_end(botao("DESLIGAR", "ga-principal", acao=lambda: self.janela.servico.chamar("Parar")),
                              False, False, 0)
        self.tocando.pack_end(botao("SONECA", acao=lambda: self.janela.servico.chamar("Soneca")), False, False, 0)
        self.tocando.set_no_show_all(True)
        self.pack_start(self.tocando, False, False, 0)
        self.lista = self.rolavel()

    def atualizar(self):
        limpar(self.lista)
        d = self.janela.d
        h24 = d["config"].get("formato_24h", True)
        alarmes = sorted(d["alarmes"], key=lambda a: a.get("hora", ""))
        if not alarmes:
            self.lista.pack_start(vazio("Nenhum alarme. Os alarmes tocam mesmo com a janela fechada.",
                                        "alarm-symbolic"), False, False, 0)
        agora = datetime.now()
        for al in alarmes:
            linha_ = classe(Gtk.EventBox(), "ga-linha-card")
            if not al.get("ativo", True):
                classe(linha_, "desligado")
            caixa = Gtk.Box(spacing=14, margin_start=14, margin_end=14, margin_top=8, margin_bottom=8)
            linha_.add(caixa)
            try:
                h, m = D.ler_hora(al.get("hora", "07:00"))
            except ValueError:
                h, m = 7, 0
            caixa.pack_start(rotulo(D.hora_texto(datetime(2000, 1, 1, h, m), h24), "ga-hora-grande"), False, False, 0)
            textos = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            textos.set_valign(Gtk.Align.CENTER)
            textos.pack_start(rotulo(al.get("nome") or "Alarme", "ga-item-titulo"), False, False, 0)
            p = D.proximo_alarme(al, agora)
            sub = D.dias_alarme_texto(al.get("dias"))
            if al.get("soneca_ate") and p:
                sub += f" · soneca até {D.hora_texto(p, h24)}"
            elif p:
                sub += f" · toca {D.dia_relativo(p.date())}, em {D.duracao_texto((p - agora).total_seconds())}"
            textos.pack_start(rotulo(sub, "ga-item-sub"), False, False, 0)
            caixa.pack_start(textos, True, True, 0)
            chave = Gtk.Switch(active=bool(al.get("ativo", True)), valign=Gtk.Align.CENTER)
            chave.connect("notify::active", self._ligar, al["id"])
            caixa.pack_end(chave, False, False, 0)
            linha_.connect("button-press-event", lambda _w, e, al=al: e.button == 1 and self.editar(al))
            self.lista.pack_start(linha_, False, False, 0)
        self.lista.show_all()
        self.tique()

    def _ligar(self, chave, _p, ident):
        def f(d):
            al = D.achar(d["alarmes"], ident)
            if al:
                al["ativo"] = chave.get_active()
                al["soneca_ate"] = None
        self.janela.alterar(f)

    def tique(self):
        p, al = D.proximo_de_todos(self.janela.d)
        h24 = self.janela.d["config"].get("formato_24h", True)
        if p:
            self.sub.set_text(f"Próximo: {al.get('nome') or 'Alarme'} — {D.dia_relativo(p.date())} às "
                              f"{D.hora_texto(p, h24)} (em {D.duracao_texto((p - datetime.now()).total_seconds())})")
        else:
            self.sub.set_text("Nenhum alarme ligado")
        tocando = [t for t in self.janela.servico.tocando if t["tipo"] in ("alarme", "temporizador")]
        self.tocando.set_visible(bool(tocando))
        if tocando:
            self.tocando.show_all()
            self.tocando_rot.set_text("Tocando: " + ", ".join(t["titulo"] for t in tocando))

    def novo(self):
        self.editar(None)

    def editar(self, al):
        editar_alarme(self.janela, al)
        return True


def editar_alarme(janela, al=None):
    cfg = janela.d["config"]
    novo = al is None
    if novo:
        agora = datetime.now()
        al = {"nome": "", "descricao": "", "hora": "07:00" if agora.hour >= 7 else f"{agora.hour + 1:02d}:00",
              "dias": [0, 1, 2, 3, 4], "ativo": True, "toque": cfg.get("toque"), "volume": cfg.get("volume", 0.8),
              "gradual": cfg.get("gradual", True), "soneca": cfg.get("soneca", 5)}
    dlg, g = dialogo(janela, "Novo alarme" if novo else "Editar alarme", excluir=not novo)
    try:
        h, m = D.ler_hora(al.get("hora", "07:00"))
    except ValueError:
        h, m = 7, 0
    hora = CampoHora(h, m, 1, vertical=True)
    classe(hora, "ga-hora-campo")
    hora.set_halign(Gtk.Align.CENTER)
    g.attach(hora, 0, 0, 3, 1)
    nome = classe(Gtk.Entry(text=al.get("nome", ""), placeholder_text="Nome (ex.: Acordar)"), "ga-campo")
    nome.set_activates_default(True)
    linha(g, 1, "Nome", nome)
    dias_cx, dias_bt = dias_da_semana(al.get("dias"))
    atalhos = Gtk.Box(spacing=4)
    for texto, conj in (("Uma vez", []), ("Dias úteis", [0, 1, 2, 3, 4]), ("Fim de semana", [5, 6]),
                        ("Todo dia", list(range(7)))):
        b = classe(Gtk.Button(label=texto.upper()), "ga-chip")
        b.set_can_focus(False)
        b.connect("clicked", lambda _b, c=conj: [bt.set_active(i in c) for i, bt in enumerate(dias_bt)])
        atalhos.pack_start(b, False, False, 0)
    cx = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    cx.pack_start(dias_cx, False, False, 0)
    cx.pack_start(atalhos, False, False, 0)
    linha(g, 2, "Repetir", cx)
    toque = combo(D.TOQUES, al.get("toque") or cfg.get("toque"))
    testar = classe(Gtk.ToggleButton(label="TESTAR"), "ga-contorno")
    testar.set_can_focus(False)
    lt = Gtk.Box(spacing=6)
    lt.pack_start(toque, True, True, 0)
    lt.pack_start(testar, False, False, 0)
    linha(g, 3, "Toque", lt)
    vol = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 5, 100, 5)
    vol.set_value(round(float(al.get("volume", 0.8)) * 100))
    vol.set_value_pos(Gtk.PositionType.RIGHT)
    linha(g, 4, "Volume", vol)
    gradual = Gtk.CheckButton(label="Aumentar o volume aos poucos (30 s)")
    gradual.set_active(bool(al.get("gradual", True)))
    linha(g, 5, "", gradual)
    soneca = classe(Gtk.SpinButton.new_with_range(1, 60, 1), "ga-campo")
    soneca.set_value(int(al.get("soneca") or cfg.get("soneca", 5)))
    ls = Gtk.Box(spacing=6)
    ls.pack_start(soneca, False, False, 0)
    ls.pack_start(rotulo("minutos", "ga-sub"), False, False, 0)
    linha(g, 6, "Soneca", ls)
    desc = classe(Gtk.Entry(text=al.get("descricao", ""), placeholder_text="Aparece no aviso"), "ga-campo")
    linha(g, 7, "Descrição", desc)

    def teste(b):
        janela.servico.chamar("Testar", GLib.Variant("(sdb)", (toque.get_active_id(), vol.get_value() / 100,
                                                               b.get_active())))
    testar.connect("toggled", teste)
    dlg.show_all()
    r = dlg.run()
    if testar.get_active():
        testar.set_active(False)
    if r == 2 and confirmar(dlg, "Excluir este alarme?", al.get("nome", "")):
        janela.alterar(lambda d: D.apagar_item(d, "alarmes", al["id"]))
    elif r == Gtk.ResponseType.OK:
        hh, mm = hora.obter()
        item = dict(al)
        item.update({"nome": nome.get_text().strip(), "hora": f"{hh:02d}:{mm:02d}",
                     "dias": [i for i, b in enumerate(dias_bt) if b.get_active()], "ativo": True,
                     "toque": toque.get_active_id(), "volume": vol.get_value() / 100,
                     "gradual": gradual.get_active(), "soneca": int(soneca.get_value()),
                     "descricao": desc.get_text().strip(), "soneca_ate": None})
        if novo:
            item["id"] = D.novo_id()
        janela.alterar(lambda d: D.trocar_item(d, "alarmes", item))
        p = D.proximo_alarme(item, datetime.now())
        if p:
            janela.aviso(f"Alarme marcado para {D.dia_relativo(p.date())} às "
                         f"{D.hora_texto(p, cfg.get('formato_24h', True))} "
                         f"(daqui a {D.duracao_texto((p - datetime.now()).total_seconds())})")
    dlg.destroy()


# ====================================================================== relógio mundial
class RelogioMundial(Pagina):
    titulo = "Relógio mundial"

    def __init__(self, janela):
        super().__init__(janela)
        topo = Gtk.Box(spacing=16)
        local = cartao(destaque=True)
        self.hora_local = rotulo("", "ga-relogio-grande")
        self.data_local = rotulo("", "ga-sub")
        local.pack_start(rotulo("AQUI", "ga-rotulo"), False, False, 0)
        local.pack_start(self.hora_local, False, False, 0)
        local.pack_start(self.data_local, False, False, 0)
        topo.pack_start(local, True, True, 0)
        busca = cartao("Adicionar cidade")
        self.busca = classe(Gtk.SearchEntry(placeholder_text="Cidade ou fuso (ex.: Tóquio)"), "ga-campo")
        self.busca.connect("search-changed", self._procurar)
        self.busca.connect("activate", lambda *_: self._escolher_primeira())
        busca.pack_start(self.busca, False, False, 0)
        self.resultados = Gtk.ListBox()
        classe(self.resultados, "ga-resultados")
        self.resultados.connect("row-activated", lambda _l, r: self._adicionar(r._cidade))
        busca.pack_start(self.resultados, False, False, 0)
        topo.pack_start(busca, True, True, 0)
        self.pack_start(topo, False, False, 0)
        comp = Gtk.Box(spacing=10)
        comp.pack_start(rotulo("COMPARAR HORÁRIOS", "ga-rotulo"), False, False, 0)
        self.desloc = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, -24, 24, 0.5)
        self.desloc.set_value(0)
        self.desloc.set_draw_value(False)
        self.desloc.add_mark(0, Gtk.PositionType.BOTTOM, None)
        self.desloc.connect("value-changed", lambda *_: self.tique())
        comp.pack_start(self.desloc, True, True, 0)
        self.desloc_rot = rotulo("agora", "ga-sub")
        self.desloc_rot.set_width_chars(16)
        comp.pack_start(self.desloc_rot, False, False, 0)
        comp.pack_start(botao("AGORA", acao=lambda: self.desloc.set_value(0)), False, False, 0)
        self.pack_start(comp, False, False, 0)
        rol = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.grade = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True, min_children_per_line=1,
                                 max_children_per_line=4, column_spacing=10, row_spacing=10)
        self.grade.set_valign(Gtk.Align.START)
        rol.add(self.grade)
        self.pack_start(rol, True, True, 0)
        self.cartoes = []

    def _procurar(self, *_):
        limpar(self.resultados)
        for nome, fuso in D.procurar_cidade(self.busca.get_text(), 6):
            r = Gtk.ListBoxRow()
            r._cidade = (nome, fuso)
            cx = Gtk.Box(spacing=8, margin=4)
            cx.pack_start(rotulo(nome), False, False, 0)
            dt = D.hora_em(fuso)
            cx.pack_end(rotulo(f"{D.hora_texto(dt)}  {D.utc_texto(dt)}", "ga-item-sub", "ga-mono"), False, False, 0)
            r.add(cx)
            self.resultados.add(r)
        self.resultados.show_all()

    def _escolher_primeira(self):
        r = self.resultados.get_row_at_index(0)
        if r:
            self._adicionar(r._cidade)

    def _adicionar(self, cidade):
        def f(d):
            if list(cidade) not in d["cidades"]:
                d["cidades"].append(list(cidade))
        self.busca.set_text("")
        self.janela.alterar(f)

    def _remover(self, cidade):
        self.janela.alterar(lambda d: d.__setitem__("cidades", [c for c in d["cidades"] if c != list(cidade)]))

    def atualizar(self):
        limpar(self.grade)
        self.cartoes = []
        for nome, fuso in self.janela.d["cidades"]:
            c = cartao()
            topo = Gtk.Box(spacing=6)
            topo.pack_start(rotulo(nome.upper(), "ga-rotulo"), True, True, 0)
            x = classe(Gtk.Button(image=Gtk.Image.new_from_icon_name("window-close-symbolic", Gtk.IconSize.MENU)),
                       "ga-plano")
            x.set_tooltip_text("Tirar esta cidade")
            x.set_can_focus(False)
            x.connect("clicked", lambda _b, cid=(nome, fuso): self._remover(cid))
            topo.pack_end(x, False, False, 0)
            c.pack_start(topo, False, False, 0)
            hora = rotulo("", "ga-relogio")
            dia = rotulo("", "ga-sub")
            info = rotulo("", "ga-item-sub", "ga-mono")
            c.pack_start(hora, False, False, 0)
            c.pack_start(dia, False, False, 0)
            c.pack_start(info, False, False, 0)
            self.grade.add(c)
            self.cartoes.append((fuso, hora, dia, info))
        if not self.cartoes:
            self.grade.add(vazio("Procure uma cidade acima para ver o horário dela aqui.", "globe-symbolic"))
        self.grade.show_all()
        self.tique()

    def tique(self):
        h24 = self.janela.d["config"].get("formato_24h", True)
        desloc = self.desloc.get_value()
        local = datetime.now().astimezone() + timedelta(hours=desloc)
        self.hora_local.set_text(local.strftime("%H:%M:%S") if h24 else D.hora_texto(local, False))
        self.data_local.set_text(f"{D.data_extensa(local.date())} · {local.tzname()} ({D.utc_texto(local)})")
        if desloc:
            self.desloc_rot.set_text(("daqui a " if desloc > 0 else "há ") + D.duracao_texto(abs(desloc) * 3600))
        else:
            self.desloc_rot.set_text("agora")
        for fuso, hora, dia, info in self.cartoes:
            dt = D.hora_em(fuso, local)
            hora.set_text(D.hora_texto(dt, h24))
            noite = dt.hour < 6 or dt.hour >= 19
            dia.set_text(("☾ " if noite else "☀ ") + D.dia_relativo(dt.date(), local.date()).capitalize()
                         + f", {dt.day:02d}/{dt.month:02d}")
            t = f"{D.diferenca_texto(dt, local)} · {D.utc_texto(dt)}"
            if D.em_horario_de_verao(dt):
                t += " · horário de verão"
            info.set_text(t)


# ====================================================================== cronômetro
class Mostrador(Gtk.DrawingArea):
    """Cronômetro comum: só os números grandes (minutos:segundos e centésimos menores)."""

    def __init__(self, pagina):
        super().__init__()
        self.pagina = pagina
        self.set_size_request(-1, 150)
        self.connect("draw", self._desenhar)

    def _desenhar(self, w, cr):
        larg, alt = w.get_allocated_width(), w.get_allocated_height()
        cor = w.get_style_context().get_color(Gtk.StateFlags.NORMAL)
        principal, _, cs = _fmt_cron(self.pagina.decorrido()).rpartition(".")
        grande = PangoCairo.create_layout(cr)
        grande.set_font_description(Pango.FontDescription.from_string(
            "JetBrains Mono Bold " + ("64" if len(principal) <= 5 else "52")))
        grande.set_text(principal, -1)
        tw, th = grande.get_pixel_size()
        peq = PangoCairo.create_layout(cr)
        peq.set_font_description(Pango.FontDescription.from_string("JetBrains Mono 32"))
        peq.set_text("." + cs, -1)
        tw2, th2 = peq.get_pixel_size()
        x, y = (larg - tw - tw2) / 2, (alt - th) / 2
        cr.set_source_rgba(cor.red, cor.green, cor.blue, 1)
        cr.move_to(x, y)
        PangoCairo.show_layout(cr, grande)
        cr.set_source_rgba(cor.red, cor.green, cor.blue, 0.55)
        cr.move_to(x + tw, y + th - th2 - 6)
        PangoCairo.show_layout(cr, peq)
        return False


class Cronometro(Pagina):
    titulo = "Cronômetro"

    def __init__(self, janela):
        super().__init__(janela)
        self.cabecalho("Cronômetro", "Espaço inicia e pausa · V marca volta · R zera")
        corpo = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        self.pack_start(corpo, True, True, 0)
        self.mostrador = Mostrador(self)
        corpo.pack_start(self.mostrador, False, False, 0)
        bts = Gtk.Box(spacing=10, halign=Gtk.Align.CENTER)
        # Botão da esquerda: VOLTA enquanto roda, ZERAR quando parado (como no relógio do celular)
        self.b_lado = botao("VOLTA", "ga-contorno", "ga-largo", acao=self._lado)
        self.b_iniciar = botao("INICIAR", "ga-principal", "ga-largo", acao=self.alternar)
        for b in (self.b_lado, self.b_iniciar):
            b.set_can_focus(False)   # Espaço não "clica" o botão focado além do atalho
            bts.pack_start(b, False, False, 0)
        corpo.pack_start(bts, False, False, 0)
        tab = cartao("Voltas")
        cab = Gtk.Grid(column_homogeneous=True)
        for i, t in enumerate(("Nº", "VOLTA", "TOTAL")):
            cab.attach(rotulo(t, "ga-rotulo", xalign=0 if i == 0 else 1), i, 0, 1, 1)
        tab.pack_start(cab, False, False, 0)
        rol = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        rol.set_size_request(-1, 200)
        self.voltas = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        rol.add(self.voltas)
        tab.pack_start(rol, True, True, 0)
        corpo.pack_start(tab, True, True, 0)

    def _lado(self):
        (self.volta if self.estado().get("rodando") else self.zerar)()

    def estado(self):
        return self.janela.d["config"].get("cron") or {"rodando": False, "inicio": 0, "acumulado": 0, "voltas": []}

    def decorrido(self):
        e = self.estado()
        return e.get("acumulado", 0) + ((time.time() - e["inicio"]) if e.get("rodando") else 0)

    def _gravar(self, novo):
        self.janela.alterar(lambda d: d["config"].__setitem__("cron", novo), recarregar=False)
        self.atualizar()
        self.janela._ligar_quadro()

    def alternar(self):
        e = dict(self.estado())
        if e.get("rodando"):
            e["acumulado"] = self.decorrido()
            e["rodando"] = False
        else:
            e["inicio"] = time.time()
            e["rodando"] = True
        self._gravar(e)

    def volta(self):
        e = dict(self.estado())
        if not e.get("rodando"):
            return
        total = self.decorrido()
        voltas = list(e.get("voltas", []))
        voltas.append(round(total - sum(voltas), 3))
        e["voltas"] = voltas
        self._gravar(e)

    def zerar(self):
        e = self.estado()
        total = self.decorrido()
        if total > 0.5:
            sessao = {"quando": datetime.now().isoformat(timespec="minutes"), "total": round(total, 2),
                      "voltas": e.get("voltas", [])}

            def f(d):
                d["cronometro"].append(sessao)
                del d["cronometro"][:-20]
            self.janela.alterar(f, recarregar=False)
        self._gravar({"rodando": False, "inicio": 0, "acumulado": 0, "voltas": []})

    def atualizar(self):
        e = self.estado()
        rodando = e.get("rodando")
        self.b_iniciar.set_label("PAUSAR" if rodando else ("CONTINUAR" if e.get("acumulado") else "INICIAR"))
        self.b_lado.set_label("VOLTA" if rodando else "ZERAR")
        self.b_lado.set_sensitive(bool(rodando or e.get("acumulado")))
        voltas = e.get("voltas", [])
        limpar(self.voltas)
        if voltas:
            melhor, pior = min(voltas), max(voltas)
            total = 0
            linhas = []
            for i, v in enumerate(voltas, 1):
                total += v
                linhas.append((i, v, total))
            for i, v, tot in reversed(linhas):
                g = classe(Gtk.Grid(column_homogeneous=True), "ga-volta")
                cls = "ga-ok" if v == melhor and len(voltas) > 2 else ("ga-erro" if v == pior and len(voltas) > 2 else "")
                g.attach(rotulo(f"{i:02d}", "ga-mono"), 0, 0, 1, 1)
                g.attach(rotulo(_fmt_cron(v), "ga-mono", *([cls] if cls else []), xalign=1), 1, 0, 1, 1)
                g.attach(rotulo(_fmt_cron(tot), "ga-mono", "ga-sub", xalign=1), 2, 0, 1, 1)
                self.voltas.pack_start(g, False, False, 0)
        else:
            self.voltas.pack_start(rotulo("Marque voltas com o botão VOLTA (ou a tecla V).", "ga-fraco"), False, False, 6)
        self.voltas.show_all()
        self.mostrador.queue_draw()

    def tique(self):
        pass

    def quadro(self):
        """Chamado ~30 vezes por segundo quando a página está à vista e rodando."""
        self.mostrador.queue_draw()

    def tecla(self, nome, ctrl):
        if ctrl or isinstance(self.janela.get_focus(), Gtk.Entry):
            return False
        if nome == "space":
            self.alternar()
        elif nome in ("v", "l"):
            self.volta()
        elif nome == "r":
            self.zerar()
        else:
            return False
        return True


# ====================================================================== temporizador
class Temporizador(Pagina):
    titulo = "Temporizador"
    PRESETS = [(60, "1 min"), (300, "5 min"), (600, "10 min"), (900, "15 min"), (1800, "30 min"), (3600, "1 h")]

    def __init__(self, janela):
        super().__init__(janela)
        self.cabecalho("Temporizador", "Vários ao mesmo tempo; o aviso toca mesmo com a janela fechada")
        novo = cartao("Novo temporizador", destaque=True)
        pre = Gtk.Box(spacing=4)
        for seg, texto in self.PRESETS:
            b = classe(Gtk.Button(label=texto.upper()), "ga-chip")
            b.set_can_focus(False)
            b.set_tooltip_text(f"Começar já um temporizador de {texto}")
            b.connect("clicked", lambda _b, s=seg, t=texto: self.iniciar(s, t))
            pre.pack_start(b, False, False, 0)
        novo.pack_start(pre, False, False, 0)
        lin = Gtk.Box(spacing=8)
        self.h = self._spin(23, "h")
        self.m = self._spin(59, "min")
        self.s = self._spin(59, "s")
        for sp, un in (self.h, self.m, self.s):
            lin.pack_start(sp, False, False, 0)
            lin.pack_start(rotulo(un, "ga-sub"), False, False, 0)
        self.m[0].set_value(5)
        self.nome = classe(Gtk.Entry(placeholder_text="Nome (ex.: Macarrão)"), "ga-campo")
        self.nome.connect("activate", lambda *_: self._iniciar_campos())
        lin.pack_start(self.nome, True, True, 6)
        self.repetir = Gtk.CheckButton(label="Repetir")
        self.repetir.set_tooltip_text("Recomeça sozinho a cada vez que termina (ex.: pausa a cada 50 min)")
        lin.pack_start(self.repetir, False, False, 0)
        lin.pack_start(botao("INICIAR", "ga-principal", acao=self._iniciar_campos), False, False, 0)
        novo.pack_start(lin, False, False, 0)
        self.pack_start(novo, False, False, 0)
        rol = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.grade = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True, min_children_per_line=1,
                                 max_children_per_line=3, column_spacing=10, row_spacing=10)
        self.grade.set_valign(Gtk.Align.START)
        rol.add(self.grade)
        self.pack_start(rol, True, True, 0)
        self.vivos = []

    @staticmethod
    def _spin(maximo, _un):
        s = classe(Gtk.SpinButton.new_with_range(0, maximo, 1), "ga-campo", "ga-mono")
        s.set_width_chars(2)
        s.connect("output", lambda sp: sp.set_text(f"{int(sp.get_value()):02d}") or True)
        return (s, _un)

    def _iniciar_campos(self):
        seg = int(self.h[0].get_value()) * 3600 + int(self.m[0].get_value()) * 60 + int(self.s[0].get_value())
        if seg <= 0:
            self.janela.aviso("Escolha um tempo maior que zero.")
            return
        self.iniciar(seg, self.nome.get_text().strip(), self.repetir.get_active())
        self.nome.set_text("")

    def iniciar(self, seg, nome="", repetir=False):
        t = {"id": D.novo_id(), "nome": nome or D.duracao_texto(seg), "duracao": seg, "fim": time.time() + seg,
             "restante": seg, "repetir": repetir, "tocou": False,
             "toque": self.janela.d["config"].get("toque_temporizador")}
        self.janela.alterar(lambda d: d["temporizadores"].append(t))

    def novo(self):
        self._iniciar_campos()

    def _acao(self, ident, acao):
        def f(d):
            t = D.achar(d["temporizadores"], ident)
            if not t:
                return
            agora = time.time()
            if acao == "pausar" and t.get("fim"):
                t["restante"], t["fim"] = max(0, t["fim"] - agora), None
            elif acao == "continuar" and not t.get("fim") and t.get("restante", 0) > 0:
                t["fim"], t["tocou"] = agora + t["restante"], False
            elif acao == "reiniciar":
                t["fim"], t["restante"], t["tocou"] = agora + t["duracao"], t["duracao"], False
            elif acao == "remover":
                D.apagar_item(d, "temporizadores", ident)
            elif acao == "mais1":
                if t.get("fim"):
                    t["fim"] += 60
                else:
                    t["restante"] = t.get("restante", 0) + 60
                t["duracao"] += 60
        if acao in ("remover", "reiniciar"):
            self.janela.servico.chamar("Parar")
        self.janela.alterar(f)

    def atualizar(self):
        limpar(self.grade)
        self.vivos = []
        for t in self.janela.d["temporizadores"]:
            c = cartao()
            topo = Gtk.Box(spacing=6)
            topo.pack_start(rotulo((t.get("nome") or "Temporizador").upper(), "ga-rotulo", ellipsize=True), True, True, 0)
            if t.get("repetir"):
                topo.pack_start(rotulo("↻", "ga-sub"), False, False, 0)
            x = classe(Gtk.Button(image=Gtk.Image.new_from_icon_name("window-close-symbolic", Gtk.IconSize.MENU)),
                       "ga-plano")
            x.set_can_focus(False)
            x.set_tooltip_text("Remover")
            x.connect("clicked", lambda _b, i=t["id"]: self._acao(i, "remover"))
            topo.pack_end(x, False, False, 0)
            c.pack_start(topo, False, False, 0)
            tempo = rotulo("", "ga-relogio")
            c.pack_start(tempo, False, False, 0)
            barra = classe(Gtk.ProgressBar(), "ga-progresso")
            c.pack_start(barra, False, False, 0)
            bts = Gtk.Box(spacing=6)
            rodando = bool(t.get("fim"))
            terminou = t.get("tocou") or (not rodando and t.get("restante", 0) <= 0)
            if terminou:
                bts.pack_start(botao("DE NOVO", "ga-principal", acao=lambda i=t["id"]: self._acao(i, "reiniciar")),
                               False, False, 0)
            else:
                bts.pack_start(botao("PAUSAR" if rodando else "CONTINUAR", "ga-principal" if not rodando else "ga-contorno",
                                     acao=lambda i=t["id"], r=rodando: self._acao(i, "pausar" if r else "continuar")),
                               False, False, 0)
                bts.pack_start(botao("+1 MIN", acao=lambda i=t["id"]: self._acao(i, "mais1")), False, False, 0)
                bts.pack_start(botao("", icone="view-refresh-symbolic", dica="Recomeçar",
                                     acao=lambda i=t["id"]: self._acao(i, "reiniciar")), False, False, 0)
            c.pack_start(bts, False, False, 0)
            self.grade.add(c)
            self.vivos.append((t, tempo, barra))
        if not self.vivos:
            self.grade.add(vazio("Escolha um tempo acima ou clique num atalho (1, 5, 10, 15, 30 min, 1 h).",
                                 "alarm-symbolic"))
        self.grade.show_all()
        self.tique()

    def tique(self):
        agora = time.time()
        for t, tempo, barra in self.vivos:
            r = D.restante(t, agora)
            if t.get("tocou") or (not t.get("fim") and r <= 0):
                tempo.set_text("00:00")
                barra.set_fraction(0)
                classe(tempo, "ga-erro")
                continue
            tempo.set_text(_fmt_restante(r))
            barra.set_fraction(r / max(1, t["duracao"]))


# ====================================================================== lembretes
class Lembretes(Pagina):
    titulo = "Lembretes"
    FILTROS = [("pendentes", "Pendentes"), ("hoje", "Hoje"), ("atrasados", "Atrasados"), ("concluidos", "Concluídos"),
               ("todos", "Todos")]

    def __init__(self, janela):
        super().__init__(janela)
        self.cabecalho("Lembretes", "", self.novo, "+  LEMBRETE")
        rapido = classe(Gtk.Box(spacing=8), "ga-card")
        self.r_titulo = classe(Gtk.Entry(placeholder_text="Lembrar de… (Enter adiciona)"), "ga-campo")
        self.r_titulo.connect("activate", lambda *_: self._rapido())
        self.r_data = CampoData(date.today())
        agora = datetime.now() + timedelta(hours=1)
        self.r_hora = CampoHora(agora.hour, 0)
        self.r_prio = combo([(i, t) for i, t in enumerate(D.PRIORIDADES)], 1)
        rapido.pack_start(self.r_titulo, True, True, 0)
        rapido.pack_start(self.r_data, False, False, 0)
        rapido.pack_start(self.r_hora, False, False, 0)
        rapido.pack_start(self.r_prio, False, False, 0)
        rapido.pack_start(botao("ADICIONAR", "ga-principal", acao=self._rapido), False, False, 0)
        self.pack_start(rapido, False, False, 0)
        self.filtro = "pendentes"
        cx, self.chips_f = chips(self.FILTROS, self.filtro, self._filtrar)
        self.pack_start(cx, False, False, 0)
        self.lista = self.rolavel()

    def _filtrar(self, f):
        self.filtro = f
        self.atualizar()

    def _rapido(self):
        t = self.r_titulo.get_text().strip()
        if not t:
            self.r_titulo.grab_focus()
            return
        try:
            d = self.r_data.obter()
        except ValueError as e:
            self.janela.aviso(str(e))
            return
        h, m = self.r_hora.obter()
        lb = {"id": D.novo_id(), "titulo": t, "quando": datetime(d.year, d.month, d.day, h, m).isoformat(timespec="minutes"),
              "rec": "", "prioridade": int(self.r_prio.get_active_id()), "categoria": "", "concluido": False,
              "avisado": "", "notas": ""}
        self.r_titulo.set_text("")
        self.janela.alterar(lambda dd: dd["lembretes"].append(lb))

    def novo(self):
        editar_lembrete(self.janela, None)

    def atualizar(self):
        limpar(self.lista)
        agora = datetime.now()
        h24 = self.janela.d["config"].get("formato_24h", True)
        lbs = self.janela.d["lembretes"]
        pend = [x for x in lbs if not x.get("concluido")]
        atras = [x for x in pend if (D.ler_dt(x.get("quando")) or agora) < agora]
        self.sub.set_text(f"{len(pend)} pendente{'s' if len(pend) != 1 else ''}"
                          + (f" · {len(atras)} atrasado{'s' if len(atras) != 1 else ''}" if atras else ""))
        f = self.filtro
        if f == "pendentes":
            itens = pend
        elif f == "hoje":
            itens = [x for x in pend if (D.ler_dt(x.get("quando")) or agora).date() == agora.date()]
        elif f == "atrasados":
            itens = atras
        elif f == "concluidos":
            itens = [x for x in lbs if x.get("concluido")]
        else:
            itens = list(lbs)
        itens.sort(key=lambda x: (bool(x.get("concluido")), D.ler_dt(x.get("quando")) or agora,
                                  -int(x.get("prioridade", 1))))
        if not itens:
            self.lista.pack_start(vazio("Nada por aqui.", "checkbox-checked-symbolic"), False, False, 0)
        cats = {c["id"]: c["nome"] for c in self.janela.d["config"]["categorias"]}
        for lb in itens:
            self.lista.pack_start(self._linha(lb, agora, h24, cats), False, False, 0)
        self.lista.show_all()

    def _linha(self, lb, agora, h24, cats):
        caixa = classe(Gtk.Box(spacing=10), "ga-linha-card")
        prio = int(lb.get("prioridade", 1))
        classe(caixa, ["prio-baixa", "prio-media", "prio-alta"][max(0, min(2, prio))])
        ch = Gtk.CheckButton()
        ch.set_active(bool(lb.get("concluido")))
        ch.set_valign(Gtk.Align.CENTER)
        ch.set_tooltip_text("Concluir" if not lb.get("concluido") else "Voltar para pendente")
        ch.connect("toggled", self._concluir, lb["id"])
        caixa.pack_start(ch, False, False, 0)
        textos = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        t = rotulo(lb.get("titulo", ""), "ga-item-titulo", ellipsize=True)
        if lb.get("concluido"):
            classe(t, "riscado")
        textos.pack_start(t, False, False, 0)
        q = D.ler_dt(lb.get("quando"))
        partes = []
        if q:
            partes.append(f"{D.dia_relativo(q.date())} {D.hora_texto(q, h24)}")
        if lb.get("rec"):
            partes.append(dict(D.FREQS).get(lb["rec"], "").lower())
        if lb.get("categoria") in cats:
            partes.append(cats[lb["categoria"]])
        sub = rotulo(" · ".join(partes), "ga-item-sub")
        if q and q < agora and not lb.get("concluido"):
            classe(sub, "ga-erro")
        textos.pack_start(sub, False, False, 0)
        caixa.pack_start(textos, True, True, 0)
        caixa.pack_start(classe(rotulo(D.PRIORIDADES[max(0, min(2, prio))].upper(), "ga-selo"), f"prio{prio}"),
                         False, False, 0)
        menu = Gtk.Menu()
        for texto, acao in (("Adiar 10 minutos", lambda: self._adiar(lb, timedelta(minutes=10))),
                            ("Adiar 1 hora", lambda: self._adiar(lb, timedelta(hours=1))),
                            ("Amanhã às 9h", lambda: self._adiar(lb, None)), (None, None),
                            ("Editar…", lambda: editar_lembrete(self.janela, lb)),
                            ("Excluir", lambda: self.janela.alterar(lambda d: D.apagar_item(d, "lembretes", lb["id"])))):
            if texto is None:
                menu.append(Gtk.SeparatorMenuItem())
                continue
            it = Gtk.MenuItem(label=texto)
            it.connect("activate", lambda _i, a=acao: a())
            menu.append(it)
        menu.show_all()
        mb = classe(Gtk.MenuButton(popup=menu, image=Gtk.Image.new_from_icon_name("view-more-symbolic",
                                                                                  Gtk.IconSize.MENU)), "ga-plano")
        mb.set_valign(Gtk.Align.CENTER)
        mb.set_can_focus(False)
        caixa.pack_start(mb, False, False, 0)
        ev = Gtk.EventBox()
        ev.add(caixa)
        ev.connect("button-press-event", lambda _w, e: e.type == Gdk.EventType._2BUTTON_PRESS
                   and editar_lembrete(self.janela, lb))
        return ev

    def _concluir(self, ch, ident):
        def f(d):
            lb = D.achar(d["lembretes"], ident)
            if not lb:
                return
            if ch.get_active():
                D.concluir_lembrete(lb)
            else:
                lb["concluido"] = False
        GLib.idle_add(lambda: self.janela.alterar(f) and False)

    def _adiar(self, lb, delta):
        def f(d):
            x = D.achar(d["lembretes"], lb["id"])
            if x:
                q = datetime.now() + delta if delta else datetime.combine(date.today() + timedelta(days=1),
                                                                          datetime.min.time()).replace(hour=9)
                x["quando"] = q.isoformat(timespec="minutes")
                x["avisado"], x["concluido"] = "", False
        self.janela.alterar(f)


def editar_lembrete(janela, lb=None):
    cfg = janela.d["config"]
    novo = lb is None
    if novo:
        q = (datetime.now() + timedelta(hours=1)).replace(minute=0, second=0, microsecond=0)
        lb = {"titulo": "", "quando": q.isoformat(timespec="minutes"), "rec": "", "prioridade": 1, "categoria": "",
              "concluido": False, "avisado": "", "notas": ""}
    q = D.ler_dt(lb.get("quando")) or datetime.now()
    dlg, g = dialogo(janela, "Novo lembrete" if novo else "Editar lembrete", excluir=not novo)
    titulo = classe(Gtk.Entry(text=lb.get("titulo", ""), placeholder_text="Lembrar de…"), "ga-campo", "ga-grande")
    titulo.set_activates_default(True)
    g.attach(titulo, 0, 0, 3, 1)
    data, hora = CampoData(q.date()), CampoHora(q.hour, q.minute)
    lq = Gtk.Box(spacing=8)
    lq.pack_start(data, False, False, 0)
    lq.pack_start(hora, False, False, 0)
    linha(g, 1, "Quando", lq)
    rec = combo(D.FREQS, lb.get("rec") or "")
    linha(g, 2, "Repetir", rec)
    prio = combo([(i, t) for i, t in enumerate(D.PRIORIDADES)], int(lb.get("prioridade", 1)))
    linha(g, 3, "Prioridade", prio)
    cat = combo([("", "Sem categoria")] + [(c["id"], c["nome"]) for c in cfg["categorias"]], lb.get("categoria") or "")
    linha(g, 4, "Categoria", cat)
    notas = classe(Gtk.Entry(text=lb.get("notas", "")), "ga-campo")
    linha(g, 5, "Notas", notas)
    erro = rotulo("", "ga-erro")
    g.attach(erro, 0, 6, 3, 1)
    dlg.show_all()
    titulo.grab_focus()
    while True:
        r = dlg.run()
        if r == 2:
            if confirmar(dlg, "Excluir este lembrete?", lb.get("titulo", "")):
                janela.alterar(lambda d: D.apagar_item(d, "lembretes", lb["id"]))
                break
            continue
        if r != Gtk.ResponseType.OK:
            break
        try:
            dd = data.obter()
        except ValueError as e:
            erro.set_text(str(e))
            continue
        h, m = hora.obter()
        item = dict(lb)
        nova = datetime(dd.year, dd.month, dd.day, h, m).isoformat(timespec="minutes")
        if nova != lb.get("quando"):
            item["avisado"] = ""
        item.update({"titulo": titulo.get_text().strip() or "Lembrete", "quando": nova, "rec": rec.get_active_id(),
                     "prioridade": int(prio.get_active_id()), "categoria": cat.get_active_id(),
                     "notas": notas.get_text().strip()})
        if novo:
            item["id"] = D.novo_id()
        janela.alterar(lambda d: D.trocar_item(d, "lembretes", item))
        break
    dlg.destroy()
    return True


# ====================================================================== datas especiais
class Especiais(Pagina):
    titulo = "Datas especiais"
    ICONES = {"aniversario": "🎂", "casamento": "💍", "comemorativa": "🎉", "memoria": "🕯", "personalizada": "★"}

    def __init__(self, janela):
        super().__init__(janela)
        self.cabecalho("Datas especiais", "Aniversários, casamentos e o que você quiser lembrar todo ano", self.novo,
                       "+  DATA")
        corpo = Gtk.Box(spacing=14)
        self.pack_start(corpo, True, True, 0)
        rol = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.lista = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        rol.add(self.lista)
        corpo.pack_start(rol, True, True, 0)
        rol2 = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        rol2.set_size_request(270, -1)
        self.feriados = cartao("Próximos feriados")
        rol2.add(self.feriados)
        corpo.pack_start(rol2, False, False, 0)

    def novo(self):
        editar_especial(self.janela, None)

    def atualizar(self):
        limpar(self.lista)
        hoje = date.today()
        itens = sorted(self.janela.d["especiais"], key=lambda e: (D.proxima_especial(e, hoje) or date.max))
        if not itens:
            self.lista.pack_start(vazio("Nenhuma data ainda. Aniversários e datas daqui aparecem também no calendário "
                                        "e avisam no dia.", "starred-symbolic"), False, False, 0)
        for es in itens:
            prox = D.proxima_especial(es, hoje)
            falta, anos = D.texto_especial(es, hoje)
            linha_ = classe(Gtk.EventBox(), "ga-linha-card")
            cx = Gtk.Box(spacing=14, margin_start=14, margin_end=14, margin_top=8, margin_bottom=8)
            linha_.add(cx)
            cx.pack_start(rotulo(self.ICONES.get(es.get("tipo"), "★"), "ga-icone-grande"), False, False, 0)
            textos = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            textos.set_valign(Gtk.Align.CENTER)
            textos.pack_start(rotulo(es.get("nome", ""), "ga-item-titulo"), False, False, 0)
            tipo = dict(D.TIPOS_ESPECIAIS).get(es.get("tipo"), "")
            sub = f"{tipo} · {int(es['dia'])} de {D.MESES[int(es['mes']) - 1]}"
            if prox:
                sub += f" ({D.DIAS_LONGOS[prox.weekday()]})"
            if anos:
                sub += f" · {anos}"
            textos.pack_start(rotulo(sub, "ga-item-sub"), False, False, 0)
            cx.pack_start(textos, True, True, 0)
            n = (prox - hoje).days if prox else None
            cont = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            cont.set_valign(Gtk.Align.CENTER)
            if n == 0:
                cont.pack_start(rotulo("HOJE", "ga-contagem", "hoje", xalign=1), False, False, 0)
            elif n is not None:
                cont.pack_start(rotulo(str(n), "ga-contagem", xalign=1), False, False, 0)
                cont.pack_start(rotulo("DIA" if n == 1 else "DIAS", "ga-rotulo", xalign=1), False, False, 0)
            cx.pack_end(cont, False, False, 0)
            linha_.connect("button-press-event", lambda _w, e, es=es: e.button == 1 and editar_especial(self.janela, es))
            linha_.set_tooltip_text(falta)
            self.lista.pack_start(linha_, False, False, 0)
        self.lista.show_all()
        # feriados
        for c in self.feriados.get_children()[1:]:
            self.feriados.remove(c)
            c.destroy()
        cfg = self.janela.d["config"]
        fer = D.feriados_entre(hoje, hoje + timedelta(days=400), cfg)
        n = 0
        for d in sorted(fer):
            for nome, tipo in fer[d]:
                if n >= 12:
                    break
                cx = Gtk.Box(spacing=8)
                cx.pack_start(classe(Gtk.Box(), "ga-barrinha", "cat-" + ("feriado" if tipo != "comemorativa"
                                                                         else "comemorativa")), False, False, 0)
                t = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
                t.pack_start(rotulo(nome, "ga-item-titulo", ellipsize=True), False, False, 0)
                rot_tipo = {"nacional": "feriado nacional", "ponto": "ponto facultativo", "estadual": "feriado estadual",
                            "comemorativa": "data comemorativa"}[tipo]
                t.pack_start(rotulo(f"{D.DIAS_CURTOS[d.weekday()]}, {d.day:02d}/{d.month:02d} · {rot_tipo} · "
                                    f"{'hoje' if d == hoje else str((d - hoje).days) + ' dias'}", "ga-item-sub"),
                             False, False, 0)
                cx.pack_start(t, True, True, 0)
                self.feriados.pack_start(cx, False, False, 0)
                n += 1
        if not cfg.get("feriados", True):
            self.feriados.pack_start(rotulo("Feriados desligados nas Configurações.", "ga-fraco", wrap=True),
                                     False, False, 0)
        self.feriados.show_all()


def editar_especial(janela, es=None):
    novo = es is None
    hoje = date.today()
    if novo:
        es = {"nome": "", "tipo": "aniversario", "dia": hoje.day, "mes": hoje.month, "ano": None, "aviso_dias": 1}
    dlg, g = dialogo(janela, "Nova data especial" if novo else "Editar data especial", excluir=not novo)
    nome = classe(Gtk.Entry(text=es.get("nome", ""), placeholder_text="Ex.: Aniversário da Ana"), "ga-campo", "ga-grande")
    nome.set_activates_default(True)
    g.attach(nome, 0, 0, 3, 1)
    tipo = combo(D.TIPOS_ESPECIAIS, es.get("tipo"))
    linha(g, 1, "Tipo", tipo)
    ld = Gtk.Box(spacing=6)
    dia = classe(Gtk.SpinButton.new_with_range(1, 31, 1), "ga-campo")
    dia.set_value(int(es.get("dia", 1)))
    mes = combo([(i + 1, m.capitalize()) for i, m in enumerate(D.MESES)], int(es.get("mes", 1)))
    ld.pack_start(dia, False, False, 0)
    ld.pack_start(mes, False, False, 0)
    linha(g, 2, "Data", ld)
    ano = classe(Gtk.Entry(text=str(es.get("ano") or ""), placeholder_text="opcional: mostra quantos anos faz"),
                 "ga-campo")
    linha(g, 3, "Ano", ano)
    aviso = combo([(0, "Só no dia"), (1, "1 dia antes e no dia"), (3, "3 dias antes e no dia"),
                   (7, "1 semana antes e no dia"), (30, "1 mês antes e no dia")], int(es.get("aviso_dias") or 0))
    linha(g, 4, "Avisar", aviso)
    erro = rotulo("", "ga-erro")
    g.attach(erro, 0, 5, 3, 1)
    dlg.show_all()
    nome.grab_focus()
    while True:
        r = dlg.run()
        if r == 2:
            if confirmar(dlg, "Excluir esta data?", es.get("nome", "")):
                janela.alterar(lambda d: D.apagar_item(d, "especiais", es["id"]))
                break
            continue
        if r != Gtk.ResponseType.OK:
            break
        a = ano.get_text().strip()
        if a and not (a.isdigit() and 1800 <= int(a) <= hoje.year + 5):
            erro.set_text("Ano inválido.")
            continue
        m, dd = int(mes.get_active_id()), int(dia.get_value())
        if dd > (29 if m == 2 else [31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][m - 1]):
            erro.set_text("Esse mês não tem esse dia.")
            continue
        item = dict(es)
        item.update({"nome": nome.get_text().strip() or "Data especial", "tipo": tipo.get_active_id(), "dia": dd,
                     "mes": m, "ano": int(a) if a else None, "aviso_dias": int(aviso.get_active_id())})
        if novo:
            item["id"] = D.novo_id()
        janela.alterar(lambda d: D.trocar_item(d, "especiais", item))
        break
    dlg.destroy()
    return True


# ====================================================================== busca
class Busca(Pagina):
    titulo = "Busca"

    def __init__(self, janela):
        super().__init__(janela)
        self.cabecalho("Busca", "")
        self.lista = self.rolavel()
        self.texto = ""

    def procurar(self, texto):
        self.texto = texto
        self.atualizar()

    def atualizar(self):
        limpar(self.lista)
        h24 = self.janela.d["config"].get("formato_24h", True)
        res = D.buscar(self.janela.d, self.texto)
        self.sub.set_text(f"{len(res)} resultado{'s' if len(res) != 1 else ''} para “{self.texto}”")
        nomes = {"evento": "EVENTO", "lembrete": "LEMBRETE", "alarme": "ALARME", "especial": "DATA ESPECIAL"}
        for quando, tipo, item, extra in res[:80]:
            b = classe(Gtk.Button(), "ga-linha-card")
            b.set_can_focus(False)
            cx = Gtk.Box(spacing=12)
            cx.pack_start(rotulo(nomes[tipo], "ga-rotulo"), False, False, 0)
            t = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            t.pack_start(rotulo(item.get("titulo") or item.get("nome") or "(sem título)", "ga-item-titulo"),
                         False, False, 0)
            sub = D.data_extensa(quando.date(), com_semana=False) + ("" if tipo == "especial" else
                                                                     " · " + D.hora_texto(quando, h24))
            if extra:
                sub += " · " + extra
            t.pack_start(rotulo(sub, "ga-item-sub"), False, False, 0)
            cx.pack_start(t, True, True, 0)
            b.add(cx)
            b.connect("clicked", lambda _b, tp=tipo, it=item, q=quando: self.janela.abrir_item(tp, it, q))
            self.lista.pack_start(b, False, False, 0)
        if not res:
            self.lista.pack_start(vazio("Nada encontrado.", "edit-find-symbolic"), False, False, 0)
        self.lista.show_all()


# ====================================================================== configurações
class Configuracoes(Pagina):
    titulo = "Configurações"

    def __init__(self, janela):
        super().__init__(janela)
        self.cabecalho("Configurações", "Tudo fica guardado só neste computador (~/.local/share/gurim-agenda)")
        rol = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.pack_start(rol, True, True, 0)
        self.grade = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=False, min_children_per_line=2,
                                 max_children_per_line=2, column_spacing=12, row_spacing=12)
        self.grade.set_valign(Gtk.Align.START)
        rol.add(self.grade)
        self._montando = False

    def _set(self, chave, valor):
        if self._montando:
            return
        self.janela.alterar(lambda d: d["config"].__setitem__(chave, valor))

    def _bloco(self, titulo):
        c = cartao(titulo)
        g = Gtk.Grid(row_spacing=8, column_spacing=12)
        c.pack_start(g, False, False, 0)
        self.grade.add(c)
        return c, g

    def atualizar(self):
        self._montando = True
        limpar(self.grade)
        cfg = self.janela.d["config"]
        # aparência
        _c, g = self._bloco("Aparência")
        tema = combo([("sistema", "Igual ao sistema"), ("claro", "Claro"), ("escuro", "Escuro")], cfg.get("tema"))
        tema.connect("changed", lambda c: (self._set("tema", c.get_active_id()), self.janela.aplicar_tema()))
        linha(g, 0, "Tema", tema)
        b = botao("APARÊNCIA DA JANELA…", acao=self.janela.aparencia)
        linha(g, 1, "", b)
        # data e hora
        _c, g = self._bloco("Data e hora")
        h24 = Gtk.Switch(active=cfg.get("formato_24h", True), halign=Gtk.Align.START)
        h24.connect("notify::active", lambda s, _p: self._set("formato_24h", s.get_active()))
        linha(g, 0, "Relógio de 24 horas", h24)
        pd = combo([(6, "Domingo"), (0, "Segunda-feira")], cfg.get("primeiro_dia", 6))
        pd.connect("changed", lambda c: self._set("primeiro_dia", int(c.get_active_id())))
        linha(g, 1, "Semana começa no", pd)
        local = datetime.now().astimezone()
        linha(g, 2, "Fuso do sistema", rotulo(f"{local.tzname()} ({D.utc_texto(local)})", "ga-mono"))
        # feriados
        _c, g = self._bloco("Feriados")
        fe = Gtk.Switch(active=cfg.get("feriados", True), halign=Gtk.Align.START)
        fe.connect("notify::active", lambda s, _p: self._set("feriados", s.get_active()))
        linha(g, 0, "Mostrar feriados", fe)
        co = Gtk.Switch(active=cfg.get("comemorativas", True), halign=Gtk.Align.START)
        co.connect("notify::active", lambda s, _p: self._set("comemorativas", s.get_active()))
        linha(g, 1, "Datas comemorativas", co)
        uf = combo([(u, u or "Só nacionais") for u in D.UFS], cfg.get("uf", ""))
        uf.connect("changed", lambda c: self._set("uf", c.get_active_id()))
        linha(g, 2, "Estado (feriados estaduais)", uf)
        # alarmes
        _c, g = self._bloco("Alarmes e temporizadores")
        toque = combo(D.TOQUES, cfg.get("toque"))
        toque.connect("changed", lambda c: self._set("toque", c.get_active_id()))
        linha(g, 0, "Toque dos alarmes novos", toque)
        tt = combo(D.TOQUES, cfg.get("toque_temporizador"))
        tt.connect("changed", lambda c: self._set("toque_temporizador", c.get_active_id()))
        linha(g, 1, "Toque do temporizador", tt)
        vol = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 5, 100, 5)
        vol.set_value(round(cfg.get("volume", 0.8) * 100))
        vol.set_size_request(160, -1)
        vol.connect("value-changed", lambda s: self._set("volume", s.get_value() / 100))
        linha(g, 2, "Volume", vol)
        so = classe(Gtk.SpinButton.new_with_range(1, 60, 1), "ga-campo")
        so.set_value(cfg.get("soneca", 5))
        so.connect("value-changed", lambda s: self._set("soneca", int(s.get_value())))
        linha(g, 3, "Soneca padrão (min)", so)
        # avisos
        _c, g = self._bloco("Avisos")
        av = combo(D.AVISOS, cfg.get("aviso_evento", 15))
        av.connect("changed", lambda c: self._set("aviso_evento", int(c.get_active_id())))
        linha(g, 0, "Aviso padrão dos eventos", av)
        try:
            hh, mm = D.ler_hora(cfg.get("hora_especiais", "09:00"))
        except ValueError:
            hh, mm = 9, 0
        he = CampoHora(hh, mm)
        for sp in (he.h, he.m):
            sp.connect("value-changed", lambda *_: self._set("hora_especiais", "%02d:%02d" % he.obter()))
        linha(g, 1, "Hora dos avisos de dia inteiro", he)
        ok = self.janela.servico.ativo()
        st = rotulo("● Ativo: alarmes e avisos funcionam com a janela fechada" if ok else
                    "● Parado: alarmes só tocam com a janela aberta", "ga-ok" if ok else "ga-erro", wrap=True)
        linha(g, 2, "Serviço", st)
        if not ok:
            linha(g, 3, "", botao("LIGAR O SERVIÇO", "ga-principal", acao=lambda: (self.janela.servico.ligar(),
                                                                                  GLib.timeout_add(1500, lambda: self.atualizar() and False))))
        self._bloco_google(cfg)
        # categorias
        c, g = self._bloco("Categorias")
        for i, cat in enumerate(cfg.get("categorias", [])):
            cor = Gtk.ColorButton.new_with_rgba(_rgba(cat["cor"]))
            cor.connect("color-set", self._cor_cat, cat["id"])
            nome = classe(Gtk.Entry(text=cat["nome"]), "ga-campo")
            nome.connect("focus-out-event", lambda e, _ev, ci=cat["id"]: self._nome_cat(ci, e.get_text()) or False)
            nome.connect("activate", lambda e, ci=cat["id"]: self._nome_cat(ci, e.get_text()))
            x = classe(Gtk.Button(image=Gtk.Image.new_from_icon_name("user-trash-symbolic", Gtk.IconSize.MENU)),
                       "ga-plano")
            x.set_tooltip_text("Remover categoria (os eventos dela vão para Outros)")
            x.set_sensitive(len(cfg["categorias"]) > 1)
            x.connect("clicked", lambda _b, ci=cat["id"]: self._remover_cat(ci))
            g.attach(cor, 0, i, 1, 1)
            g.attach(nome, 1, i, 1, 1)
            g.attach(x, 2, i, 1, 1)
        c.pack_start(botao("+ CATEGORIA", acao=self._nova_cat), False, False, 0)
        # backup
        c, g = self._bloco("Backup, importar e exportar")
        bts = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=2, column_spacing=6,
                          row_spacing=6, homogeneous=True)
        for texto, acao in (("EXPORTAR BACKUP", self.janela.exportar_backup),
                            ("RESTAURAR BACKUP", self.janela.restaurar_backup),
                            ("EXPORTAR .ICS", self.janela.exportar_ics), ("IMPORTAR .ICS", self.janela.importar_ics)):
            bts.add(botao(texto, acao=acao))
        c.pack_start(bts, False, False, 0)
        c.pack_start(rotulo("O .ics abre no Google Agenda, Outlook, Thunderbird e no celular.", "ga-fraco", wrap=True),
                     False, False, 0)
        # histórico
        c, g = self._bloco("Histórico de avisos")
        hist = list(reversed(self.janela.d["historico"][-12:]))
        nomes = {"alarme": "Alarme", "temporizador": "Temporizador", "lembrete": "Lembrete", "evento": "Evento",
                 "especial": "Data especial"}
        if not hist:
            c.pack_start(rotulo("Nenhum aviso ainda.", "ga-fraco"), False, False, 0)
        for h in hist:
            q = D.ler_dt(h["quando"])
            cx = Gtk.Box(spacing=8)
            cx.pack_start(rotulo(f"{D.dia_relativo(q.date())} {D.hora_texto(q, cfg.get('formato_24h', True))}",
                                 "ga-item-sub", "ga-mono"), False, False, 0)
            cx.pack_start(rotulo(f"{nomes.get(h['tipo'], h['tipo'])}: {h['titulo']}", ellipsize=True), True, True, 0)
            c.pack_start(cx, False, False, 0)
        if hist:
            c.pack_start(botao("LIMPAR HISTÓRICO", acao=lambda: self.janela.alterar(
                lambda d: d.__setitem__("historico", []))), False, False, 0)
        self.grade.show_all()
        self._montando = False

    # ---------------------------------------------------------------- Google Agenda
    def _bloco_google(self, cfg):
        c, g = self._bloco("Google Agenda")
        d = G.ler()
        itens = [(x["id"], x["nome"], x.get("erro")) for x in d["fontes"]]
        if d["conta"]:
            itens.insert(0, ("conta", d["conta"].get("nome") or "Conta do Google", d["conta"].get("erro")))
        if itens:
            for i, (ident, nome, erro) in enumerate(itens):
                cx = Gtk.Box(spacing=8)
                cx.pack_start(classe(Gtk.Box(valign=Gtk.Align.CENTER), "ga-ponto", "cat-" + G.CATEGORIA), False, False, 0)
                cx.pack_start(rotulo(nome, ellipsize=True), True, True, 0)
                cx.pack_end(botao("DESCONECTAR", acao=lambda i=ident, n=nome: self._desligar_google(i, n)), False, False, 0)
                cx.set_hexpand(True)
                g.attach(cx, 0, 2 * i, 2, 1)
                if erro:
                    g.attach(rotulo(erro[0].upper() + erro[1:] + ".", "ga-erro", wrap=True), 0, 2 * i + 1, 2, 1)
            if d["quando"]:
                q = datetime.fromtimestamp(d["quando"])
                c.pack_start(rotulo(f"Última busca: {D.dia_relativo(q.date())} às "
                                    f"{D.hora_texto(q, cfg.get('formato_24h', True))}. Busca de novo a cada 15 minutos.",
                                    "ga-fraco", wrap=True), False, False, 0)
            b = botao("BUSCAR AGORA")
            b.connect("clicked", lambda w: self._google_em_segundo_plano(w, lambda: G.sincronizar(True), "Google Agenda atualizado."))
            c.pack_start(b, False, False, 0)
        else:
            c.pack_start(rotulo("Veja aqui os compromissos do Google Agenda e receba os avisos deles. É só para leitura: "
                                "nada da sua agenda daqui vai para o Google.", "ga-sub", wrap=True), False, False, 0)
        if G.cliente() and not d["conta"]:
            b = botao("ENTRAR COM O GOOGLE", "ga-principal")
            b.connect("clicked", self._entrar_google)
            c.pack_start(b, False, False, 0)
        ex = Gtk.Expander(label="Conectar outra agenda" if itens else "Conectar pelo endereço da agenda", expanded=not itens and not G.cliente())
        cx = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin_top=6)
        cx.pack_start(rotulo("1. Abra o Google Agenda no navegador e entre na sua conta.\n"
                             "2. Em Minhas agendas, à esquerda, abra o menu ⋮ da agenda e escolha Configurações e compartilhamento.\n"
                             "3. No fim da página, copie o Endereço secreto no formato iCal.\n"
                             "4. Cole abaixo e clique em Conectar.", "ga-sub", wrap=True), False, False, 0)
        cx.pack_start(botao("ABRIR O GOOGLE AGENDA", acao=lambda: Gtk.show_uri_on_window(
            self.janela, G.SITE + "/r/settings", Gdk.CURRENT_TIME)), False, False, 0)
        campo = classe(Gtk.Entry(placeholder_text="https://calendar.google.com/calendar/ical/…/basic.ics", visibility=False), "ga-campo")
        campo.set_input_purpose(Gtk.InputPurpose.PASSWORD)
        lin = Gtk.Box(spacing=6)
        lin.pack_start(campo, True, True, 0)
        b = botao("CONECTAR", "ga-principal")
        erro = rotulo("", "ga-erro", wrap=True)

        def conectar(*_):
            try:
                url = G.conferir_endereco(campo.get_text())
            except G.Erro as e:
                erro.set_text(str(e))
                return
            erro.set_text("")
            self._google_em_segundo_plano(b, lambda: G.ligar_endereco(url), "Agenda conectada.", erro)
        b.connect("clicked", conectar)
        campo.connect("activate", conectar)
        lin.pack_start(b, False, False, 0)
        cx.pack_start(lin, False, False, 0)
        cx.pack_start(erro, False, False, 0)
        cx.pack_start(rotulo("O endereço secreto vale como senha: quem tiver ele vê a agenda. Fica guardado só neste "
                             "computador e não entra no backup.", "ga-fraco", wrap=True), False, False, 0)
        ex.add(cx)
        c.pack_start(ex, False, False, 0)

    def _google_em_segundo_plano(self, b, funcao, certo, erro=None):
        b.set_sensitive(False)
        antes = b.get_label()
        b.set_label("AGUARDE…")

        def fim(texto, ruim):
            b.set_sensitive(True)
            b.set_label(antes)
            if ruim and erro is not None and erro.get_parent():
                erro.set_text(texto[0].upper() + texto[1:])
            else:
                self.janela.aviso(texto[0].upper() + texto[1:] if texto else certo)
            if not ruim or erro is None:
                self.janela.google_mudou()
            return False

        def f():
            try:
                r = funcao()
                falha = r if funcao_devolve_erro else ""
                GLib.idle_add(fim, falha or certo, bool(falha))
            except G.Erro as e:
                GLib.idle_add(fim, str(e), True)
            except Exception as e:
                print("gurim-agenda: Google Agenda:", e, file=sys.stderr)
                GLib.idle_add(fim, "não consegui falar com o Google", True)
        funcao_devolve_erro = erro is None
        threading.Thread(target=f, daemon=True).start()

    def _entrar_google(self, b):
        try:
            login = G.Login()
        except (G.Erro, OSError) as e:
            self.janela.aviso(str(e))
            return
        Gtk.show_uri_on_window(self.janela, login.endereco, Gdk.CURRENT_TIME)

        def f():
            login.esperar()
            return G.sincronizar(True)
        self._google_em_segundo_plano(b, f, "Conta conectada.")

    def _desligar_google(self, ident, nome):
        if confirmar(self.janela, f"Desconectar {nome}?", "Os eventos dela somem daqui. No Google nada muda.", "Desconectar"):
            def f():
                G.desligar(ident)
                GLib.idle_add(self.janela.google_mudou)
            threading.Thread(target=f, daemon=True).start()

    def _cor_cat(self, b, ident):
        c = b.get_rgba()
        cor = "#%02X%02X%02X" % (int(c.red * 255), int(c.green * 255), int(c.blue * 255))

        def f(d):
            for x in d["config"]["categorias"]:
                if x["id"] == ident:
                    x["cor"] = cor
        self.janela.alterar(f)

    def _nome_cat(self, ident, nome):
        nome = nome.strip()
        if not nome:
            return

        def f(d):
            for x in d["config"]["categorias"]:
                if x["id"] == ident and x["nome"] != nome:
                    x["nome"] = nome
        self.janela.alterar(f, recarregar=False)

    def _nova_cat(self):
        self.janela.alterar(lambda d: d["config"]["categorias"].append(
            {"id": "c" + D.novo_id()[:8], "nome": "Nova categoria", "cor": "#14B8A6"}))

    def _remover_cat(self, ident):
        def f(d):
            d["config"]["categorias"] = [x for x in d["config"]["categorias"] if x["id"] != ident]
            destino = d["config"]["categorias"][-1]["id"]
            for ev in d["eventos"]:
                if ev.get("categoria") == ident:
                    ev["categoria"] = destino
        self.janela.alterar(f)


def _rgba(cor):
    c = Gdk.RGBA()
    c.parse(cor)
    return c


def ler_json(caminho):
    with open(caminho, encoding="utf-8") as f:
        return json.load(f)


def existe(caminho):
    return os.path.exists(caminho)
