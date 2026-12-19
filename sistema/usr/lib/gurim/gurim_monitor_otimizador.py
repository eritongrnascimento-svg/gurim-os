"""Gurim Monitor: página do Otimizador de memória — perfil, opções, apps que podem ficar em segundo plano
(exceções, com sugestões), simulação, "Limpar agora" e o registro do que foi limpo.

A página só mexe na configuração (~/.config/gurim/otimizador.json, o serviço relê na hora) e chama o
gurim-otimizador (--simular / --limpar-agora) como subprocesso, sem travar a janela."""
import json
import os
import sys
import threading
import time

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gio, GLib, Gtk  # noqa: E402

import gurim_otimizador as O  # noqa: E402
from gurim_monitor_ui import (aviso, botao, card, chip, classe, confirmar, linha_chave,  # noqa: E402
                              rotulo)

ICONE_PERFIL = {"rigoroso": "speedometer", "recomendado": "emblem-default", "completo": "security-high"}


def binario():
    """O gurim-otimizador ao lado da biblioteca (instalado: /usr/lib/gurim; no projeto: sistema/...)."""
    return os.environ.get("GURIM_OTIMIZADOR_BIN") or os.path.join(os.path.dirname(os.path.abspath(O.__file__)),
                                                                   "gurim-otimizador")


class PaginaOtimizador(Gtk.ScrolledWindow):
    def __init__(self, janela):
        super().__init__(hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.janela = janela
        self.cfg = O.ler_config()
        self.ocupado = False
        self.sugestoes_prontas = False
        caixa = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin=2, margin_end=10)
        self.add(caixa)

        # --- topo: estado do serviço e chave geral
        topo = card(destaque=True)
        linha = Gtk.Box(spacing=12)
        textos = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        textos.pack_start(rotulo("OTIMIZADOR DE MEMÓRIA", "gm-rotulo"), False, False, 0)
        textos.pack_start(rotulo("Nenhum app fica em segundo plano sem precisar", "gm-titulo"), False, False, 0)
        self.lb_estado = rotulo("Verificando o serviço…", "gm-sub")
        textos.pack_start(self.lb_estado, False, False, 0)
        linha.pack_start(textos, True, True, 0)
        self.sw_ativo = Gtk.Switch(active=self.cfg["ativo"], valign=Gtk.Align.CENTER)
        self.sw_ativo.connect("notify::active", lambda s, _p: self._mudar("ativo", s.get_active()))
        linha.pack_end(self.sw_ativo, False, False, 0)
        topo.pack_start(linha, False, False, 0)
        caixa.pack_start(topo, False, False, 0)

        # --- perfis
        caixa.pack_start(rotulo("PERFIL", "gm-rotulo"), False, False, 0)
        perfis = Gtk.Box(spacing=10, homogeneous=True)
        self.btn_perfis = {}
        for p in O.PERFIS:
            b = classe(Gtk.ToggleButton(), "gm-perfil")
            b.set_can_focus(False)
            dentro = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            cab = Gtk.Box(spacing=6)
            cab.pack_start(rotulo(O.NOMES_PERFIS[p], "gm-medio"), False, False, 0)
            if p == "recomendado":
                cab.pack_start(chip("padrão", "permitido"), False, False, 0)
            dentro.pack_start(cab, False, False, 0)
            dentro.pack_start(rotulo(O.DESCR_PERFIS[p], "gm-sub", wrap=True), False, False, 0)
            extra = {"rigoroso": "Varredura a cada 2 min · age depois de 1 min sem janela",
                     "recomendado": "Varredura a cada 5 min · age depois de 5 min sem janela",
                     "completo": "Varredura a cada 10 min · só resíduos"}[p]
            dentro.pack_start(rotulo(extra, "gm-fraco", "gm-mono", wrap=True), False, False, 0)
            b.add(dentro)
            b.set_active(self.cfg["perfil"] == p)
            b.connect("toggled", self._perfil, p)
            perfis.pack_start(b, True, True, 0)
            self.btn_perfis[p] = b
        caixa.pack_start(perfis, False, False, 0)

        # --- opções + ações lado a lado
        meio = Gtk.Box(spacing=12, homogeneous=True)
        opcoes = card("Opções")
        for chave, titulo, descr in (
                ("limpar_ao_fechar", "Limpar ao fechar um app",
                 "Quando a última janela some, o que sobrou do app (subprocessos, helpers) é encerrado, "
                 "se ele não estiver nas exceções."),
                ("recuperar_memoria", "Recuperar memória dos apps permitidos",
                 "Devolve ao sistema parte da memória dos apps em segundo plano permitidos, sem fechá-los "
                 "(memory.reclaim)."),
                ("pausar_em_tela_cheia", "Esperar o jogo em tela cheia",
                 "Com um jogo em tela cheia o otimizador fica parado e deixa as limpezas para depois."),
                ("baloo_pode_encerrar", "Permitir parar a indexação de arquivos",
                 "O Baloo (busca de arquivos) é tratado como essencial, a menos que você libere aqui.")):
            ln, sw = linha_chave(titulo, descr, self.cfg[chave], lambda v, k=chave: self._mudar(k, v))
            if chave == "recuperar_memoria" and not O.reclaim_disponivel():
                sw.set_sensitive(False)
                sw.set_tooltip_text("O cgroup do usuário não oferece memory.reclaim neste sistema")
            opcoes.pack_start(ln, False, False, 2)
        esp = Gtk.Box(spacing=8)
        esp.pack_start(rotulo("Espera antes de forçar (SIGKILL)", "gm-sub"), True, True, 0)
        sp = Gtk.SpinButton.new_with_range(1, 60, 1)
        sp.set_value(self.cfg["espera_term_s"])
        sp.connect("value-changed", lambda s: self._mudar("espera_term_s", int(s.get_value())))
        esp.pack_end(rotulo("s", "gm-fraco"), False, False, 0)
        esp.pack_end(sp, False, False, 0)
        opcoes.pack_start(esp, False, False, 2)
        meio.pack_start(opcoes, True, True, 0)

        acoes = card("Agora")
        acoes.pack_start(rotulo("Veja o que o perfil escolhido faria neste momento, sem fechar nada, ou "
                                "faça uma limpeza já.", "gm-sub", wrap=True), False, False, 0)
        bts = Gtk.Box(spacing=8)
        self.b_simular = botao("Simular", "gm-contorno", "Lista o que seria encerrado, sem encerrar")
        self.b_simular.connect("clicked", lambda *_: self.simular())
        self.b_limpar = botao("Limpar agora", "gm-primario", "Encerra agora o que o perfil encerraria")
        self.b_limpar.connect("clicked", lambda *_: self.limpar_agora())
        bts.pack_start(self.b_simular, False, False, 0)
        bts.pack_start(self.b_limpar, False, False, 0)
        acoes.pack_start(bts, False, False, 0)
        self.lb_sim = rotulo("", "gm-medio", wrap=True)
        acoes.pack_start(self.lb_sim, False, False, 0)
        self.lista_sim = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        acoes.pack_start(self.lista_sim, False, False, 0)
        meio.pack_start(acoes, True, True, 0)
        caixa.pack_start(meio, False, False, 0)

        # --- exceções e registro
        baixo = Gtk.Box(spacing=12, homogeneous=True)
        exc = card("Podem ficar em segundo plano")
        exc.pack_start(rotulo("Marcados aqui nunca são encerrados pelo otimizador. Sugestões: mensageiros, "
                              "Steam, KDE Connect, sincronização e o que está na bandeja ou tocando.",
                              "gm-sub", wrap=True), False, False, 0)
        self.lista_exc = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        exc.pack_start(self.lista_exc, False, False, 0)
        add = Gtk.Box(spacing=6)
        self.e_app = classe(Gtk.Entry(placeholder_text="id do app (ex.: org.telegram.desktop)"), "gm-campo")
        self.e_app.connect("activate", lambda *_: self._adicionar_manual())
        b = botao("Adicionar", "gm-contorno")
        b.connect("clicked", lambda *_: self._adicionar_manual())
        add.pack_start(self.e_app, True, True, 0)
        add.pack_start(b, False, False, 0)
        exc.pack_start(add, False, False, 0)
        baixo.pack_start(exc, True, True, 0)

        reg = card("Registro")
        self.lb_total = rotulo("", "gm-medio")
        reg.pack_start(self.lb_total, False, False, 0)
        self.lista_reg = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        reg.pack_start(self.lista_reg, False, False, 0)
        baixo.pack_start(reg, True, True, 0)
        caixa.pack_start(baixo, False, False, 0)

        self.mostrar_exc([])
        self.atualizar_registro()

    # ------------------------------------------------------------------ configuração
    def _mudar(self, chave, valor):
        self.cfg[chave] = valor
        try:
            O.gravar_config(self.cfg)
        except OSError as e:
            aviso(self.janela, "Não consegui salvar a configuração", str(e))
        self._avisar_servico()

    def _avisar_servico(self):
        try:
            bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
            bus.call("org.gurim.Otimizador", "/org/gurim/Otimizador", "org.gurim.Otimizador", "Recarregar",
                     None, None, Gio.DBusCallFlags.NO_AUTO_START, 1000, None, None, None)
        except GLib.Error:
            pass

    def _perfil(self, b, perfil):
        if getattr(self, "_travado", False):
            return
        self._travado = True
        for p, bt in self.btn_perfis.items():
            bt.set_active(p == perfil)
        self._travado = False
        if self.cfg["perfil"] != perfil:
            self._mudar("perfil", perfil)
            self.lb_sim.set_text("")
            self._limpar_lista(self.lista_sim)

    # ------------------------------------------------------------------ estado do serviço
    def atualizar_estado(self):
        try:
            bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        except GLib.Error:
            self.lb_estado.set_text("Sem sessão D-Bus")
            return

        def pronto(b, res):
            try:
                st = json.loads(b.call_finish(res).unpack()[0])
                txt = f"Serviço rodando · perfil {O.NOMES_PERFIS.get(st.get('perfil'), '?')}"
                if st.get("pausado"):
                    txt += " · pausado (tela cheia)"
                if st.get("liberado_sessao"):
                    txt += f" · {O.tamanho(st['liberado_sessao'])} liberados nesta sessão"
                if not st.get("janelas_ok"):
                    txt += " · esperando a lista de janelas do KWin"
                self.lb_estado.set_text(txt)
            except (GLib.Error, ValueError):
                self.lb_estado.set_text("O serviço não está rodando (gurim-otimizador.service). "
                                        "A simulação e a limpeza manual funcionam mesmo assim.")
        bus.call("org.gurim.Otimizador", "/org/gurim/Otimizador", "org.gurim.Otimizador", "Estado", None,
                 GLib.VariantType("(s)"), Gio.DBusCallFlags.NO_AUTO_START, 1500, None, pronto)

    # ------------------------------------------------------------------ exceções
    def carregar_sugestoes(self):
        """Lê as unidades e os sinais leves (bandeja, MPRIS) numa thread e monta a lista."""
        if self.sugestoes_prontas:
            return
        self.sugestoes_prontas = True

        def rodar():
            try:
                import gurim_otimizador_sinais as S
                q = O.ler_quadro()
                S.preencher(q, consultar_janelas=False)
                sug = O.sugestoes(q, self.cfg)
                rodando = []
                for membros in O.grupos([u for u in q.unidades if u.slice == "app.slice"]):
                    u = membros[0]
                    if not O.essencial(u, self.cfg) and not any(s["app"] == u.app_id for s in sug):
                        rodando.append({"app": u.app_id, "nome": u.nome_app, "motivo": "aberto agora",
                                        "rodando": True})
            except Exception:
                sug, rodando = [], []
            GLib.idle_add(self.mostrar_exc, sug + sorted(rodando, key=lambda x: x["nome"].lower()))
        threading.Thread(target=rodar, daemon=True).start()

    def _limpar_lista(self, lista):
        for f in lista.get_children():
            lista.remove(f)

    def mostrar_exc(self, sugestoes):
        self._limpar_lista(self.lista_exc)
        vistos = set()
        itens = [{"app": a, "nome": O.nome_amigavel(a), "motivo": "exceção sua", "rodando": False}
                 for a in self.cfg["excecoes"]] + list(sugestoes)
        for it in itens:
            if it["app"] in vistos:
                continue
            vistos.add(it["app"])
            linha = Gtk.Box(spacing=8, margin=4)
            ck = Gtk.CheckButton(active=it["app"] in self.cfg["excecoes"])
            ck.connect("toggled", self._marcar, it["app"])
            linha.pack_start(ck, False, False, 0)
            linha.pack_start(Gtk.Image.new_from_icon_name(O.info_app(it["app"])["icone"], Gtk.IconSize.LARGE_TOOLBAR),
                             False, False, 0)
            t = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            t.pack_start(rotulo(it["nome"], elipse=True), False, False, 0)
            t.pack_start(rotulo(it["app"], "gm-fraco", "gm-mono", elipse=True), False, False, 0)
            linha.pack_start(t, True, True, 0)
            linha.pack_end(chip(it["motivo"], "permitido" if it["app"] in self.cfg["excecoes"] else ""),
                           False, False, 0)
            self.lista_exc.add(linha)
        if not vistos:
            vazio = rotulo("Carregando sugestões…", "gm-fraco")
            vazio.set_margin_top(6)
            vazio.set_margin_bottom(6)
            self.lista_exc.add(vazio)
        self.lista_exc.show_all()
        return False

    def _marcar(self, ck, app):
        ex = set(self.cfg["excecoes"])
        (ex.add if ck.get_active() else ex.discard)(app)
        self._mudar("excecoes", sorted(ex))

    def _adicionar_manual(self):
        app = self.e_app.get_text().strip()
        if app.endswith(".desktop"):
            app = app[:-8]
        if not app:
            return
        self._mudar("excecoes", sorted(set(self.cfg["excecoes"]) | {app}))
        self.e_app.set_text("")
        self.sugestoes_prontas = False
        self.mostrar_exc([])
        self.carregar_sugestoes()

    def permitir(self, app, sim=True):
        """Chamado pela aba Aplicativos."""
        ex = set(self.cfg["excecoes"])
        (ex.add if sim else ex.discard)(app)
        self._mudar("excecoes", sorted(ex))
        self.sugestoes_prontas = False

    # ------------------------------------------------------------------ simulação e limpeza
    def _rodar(self, args, pronto):
        try:
            p = Gio.Subprocess.new([sys.executable, binario()] + args,
                                   Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE)
        except GLib.Error as e:
            pronto(None, str(e))
            return

        def fim(proc, res):
            try:
                _ok, saida, _err = proc.communicate_utf8_finish(res)
                pronto(json.loads(saida or "{}"), None)
            except (GLib.Error, ValueError) as e:
                pronto(None, str(e))
        p.communicate_utf8_async(None, None, fim)

    def _ocupar(self, sim, texto=""):
        self.ocupado = sim
        self.b_simular.set_sensitive(not sim)
        self.b_limpar.set_sensitive(not sim)
        if texto:
            self.lb_sim.set_text(texto)

    def simular(self, depois=None):
        if self.ocupado:
            return
        self._ocupar(True, "Simulando… (amostra de 3 s de atividade)")
        perfil = self.cfg["perfil"]

        def pronto(dados, erro):
            self._ocupar(False)
            if erro or not dados:
                self.lb_sim.set_text(f"A simulação falhou: {erro or 'sem resposta'}")
                return
            self.mostrar_simulacao(dados, perfil)
            if depois:
                depois(dados)
        self._rodar(["--simular", "--json", "--perfil", perfil], pronto)

    def mostrar_simulacao(self, dados, perfil=None):
        perfil = perfil or self.cfg["perfil"]
        lista = dados.get("perfis", {}).get(perfil, [])
        enc = [d for d in lista if d["acao"] == "encerrar"]
        per = [d for d in lista if d["acao"] == "permitido"]
        total = sum(d["memoria"] for d in enc)
        if not dados.get("janelas_conhecidas", True):
            self.lb_sim.set_text("O KWin não respondeu: sem saber as janelas, nada seria encerrado.")
        elif enc:
            self.lb_sim.set_text(f"{O.NOMES_PERFIS[perfil]}: encerraria {len(enc)} unidade(s), "
                                 f"cerca de {O.tamanho(total)}")
        else:
            self.lb_sim.set_text(f"{O.NOMES_PERFIS[perfil]}: nada para encerrar agora")
        self._limpar_lista(self.lista_sim)
        for d in sorted(enc, key=lambda d: -d["memoria"]) + sorted(per, key=lambda d: -d["memoria"])[:6]:
            ln = Gtk.Box(spacing=8, margin=4)
            ln.pack_start(chip("encerraria" if d["acao"] == "encerrar" else "fica",
                               "encerrar" if d["acao"] == "encerrar" else "permitido"), False, False, 0)
            t = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            t.pack_start(rotulo(d["nome"], elipse=True), False, False, 0)
            t.pack_start(rotulo(d["motivo"], "gm-fraco", wrap=True), False, False, 0)
            ln.pack_start(t, True, True, 0)
            ln.pack_end(rotulo(O.tamanho(d["memoria"]), "gm-mono"), False, False, 0)
            self.lista_sim.add(ln)
        self.lista_sim.show_all()

    def limpar_agora(self):
        if self.ocupado:
            return

        def confirmar_e_limpar(dados):
            enc = [d for d in dados.get("perfis", {}).get(self.cfg["perfil"], []) if d["acao"] == "encerrar"]
            if not enc:
                return
            nomes = ", ".join(sorted({d["nome"] for d in enc}))
            if not confirmar(self.janela, f"Encerrar {len(enc)} unidade(s) agora?",
                             f"{nomes}.\n\nCada uma recebe SIGTERM e, se não sair em "
                             f"{self.cfg['espera_term_s']} s, SIGKILL. Trabalho não salvo nesses apps se perde.",
                             "Encerrar"):
                return
            self._ocupar(True, "Limpando…")

            def pronto(res, erro):
                self._ocupar(False)
                feitos = (res or {}).get("feitos", [])
                liberado = sum(f.get("liberado", 0) for f in feitos)
                self.lb_sim.set_text(f"Pronto: {len(feitos)} encerrado(s), {O.tamanho(liberado)} liberados"
                                     if not erro else f"A limpeza falhou: {erro}")
                self._limpar_lista(self.lista_sim)
                self.atualizar_registro()
            self._rodar(["--limpar-agora", "--json"], pronto)
        self.simular(depois=confirmar_e_limpar)

    # ------------------------------------------------------------------ registro
    def atualizar_registro(self, entradas=None):
        entradas = O.ler_registro(n=300) if entradas is None else entradas
        self._limpar_lista(self.lista_reg)
        hoje = time.strftime("%Y-%m-%d")
        total_hoje = sum(e.get("liberado", 0) for e in entradas
                         if time.strftime("%Y-%m-%d", time.localtime(e.get("quando", 0))) == hoje)
        total = sum(e.get("liberado", 0) for e in entradas)
        self.lb_total.set_text(f"{O.tamanho(total_hoje)} hoje · {O.tamanho(total)} no total" if entradas
                               else "Nada foi limpo ainda")
        rot = {"fechado": "app fechado", "varredura": "varredura", "manual": "limpar agora",
               "recuperar": "memória recuperada"}
        for e in list(reversed(entradas))[:30]:
            ln = Gtk.Box(spacing=8, margin=4)
            ln.pack_start(rotulo(time.strftime("%d/%m %H:%M", time.localtime(e.get("quando", 0))), "gm-fraco",
                                 "gm-mono"), False, False, 0)
            t = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            t.pack_start(rotulo(e.get("nome", "?"), elipse=True), False, False, 0)
            detalhe = f"{rot.get(e.get('motivo'), e.get('motivo', ''))} · {e.get('processos', 0)} proc"
            if e.get("sinal"):
                detalhe += f" · {e['sinal']}"
            if not e.get("ok", True):
                detalhe += " · não saiu tudo"
            t.pack_start(rotulo(detalhe, "gm-fraco", elipse=True), False, False, 0)
            ln.pack_start(t, True, True, 0)
            ln.pack_end(rotulo(O.tamanho(e.get("liberado", 0)), "gm-mono"), False, False, 0)
            self.lista_reg.add(ln)
        self.lista_reg.show_all()

    def ao_mostrar(self):
        self.atualizar_estado()
        self.carregar_sugestoes()
        self.atualizar_registro()
