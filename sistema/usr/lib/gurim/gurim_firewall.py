"""Gurim Segurança: página "Firewall" (tudo o que o firewall do Plasma faz, sobre o ufw).

Ligar/desligar, política padrão de entrada e saída, nível de registro; regras no modo simples
(liberar um programa ou uma porta) e no avançado (ação, direção, protocolo, origem/destino com
IP/rede e porta, interface, perfil de programa, registro, comentário, posição); conexões ativas
(ss) e o registro do firewall (log UFW do kernel).

Lê pelo gurim-seguranca-firewall-ler (pkexec sem senha na sessão ativa) e muda pelo
gurim-seguranca-firewall (pkexec com senha), num lote só. Usa as classes de estilo do Gurim
Segurança (gs-card, gs-sub...)."""
import json
import os
import re
import subprocess
import tempfile
import threading

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk, Pango  # noqa: E402

import gurim_firewall_programas as PR  # noqa: E402

LER = "/usr/libexec/gurim-seguranca-firewall-ler"
MUDAR = "/usr/libexec/gurim-seguranca-firewall"
POLITICAS = [("deny", "Bloquear"), ("reject", "Recusar (avisa quem tentou)"), ("allow", "Liberar")]
ACOES = [("allow", "Liberar"), ("deny", "Bloquear"), ("reject", "Recusar"), ("limit", "Limitar (anti força bruta)")]
NIVEIS = [("off", "Desligado"), ("low", "Baixo"), ("medium", "Médio"), ("high", "Alto"), ("full", "Completo")]
TRADUZ = {"allow": "Liberar", "deny": "Bloquear", "reject": "Recusar", "limit": "Limitar", "in": "entrada",
          "out": "saída"}


def rotulo(texto, classe="", wrap=True, markup=False, xalign=0.0):
    l = Gtk.Label(xalign=xalign)
    (l.set_markup if markup else l.set_text)(texto)
    l.set_line_wrap(wrap)
    l.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
    for c in classe.split():
        l.get_style_context().add_class(c)
    return l


def botao(texto, classe, f):
    b = Gtk.Button(label=texto)
    b.get_style_context().add_class(classe)
    b.connect("clicked", lambda *_: f())
    return b


def card(*filhos):
    c = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
    c.get_style_context().add_class("gs-card")
    for f in filhos:
        c.pack_start(f, False, False, 0)
    return c


def combo(opcoes, ativo):
    c = Gtk.ComboBoxText()
    for k, t in opcoes:
        c.append(k, t)
    c.set_active_id(ativo)
    return c


def entrada(dica, largura=18):
    return Gtk.Entry(placeholder_text=dica, width_chars=largura)


def descrever(regra):
    """'allow in on lo from 192.168.1.0/24 to any port 22 proto tcp comment x' → texto curto em português."""
    t = regra
    m = re.match(r"^(allow|deny|reject|limit)\b", t)
    acao = TRADUZ.get(m.group(1), "") if m else ""
    sai = " out " in f" {t} "
    com = re.search(r"comment '([^']*)'|comment (\S+)", t)
    resto = re.sub(r"comment .*$", "", t[len(m.group(0)):] if m else t).strip()
    resto = re.sub(r"^(in|out)\s+", "", resto)
    for en, pt in (("log-all", "registra tudo ·"), ("log", "registra ·"), ("on", "na interface"), ("proto", ""),
                   ("from", "de"), ("to", "para"), ("port", "porta"), ("app", "programa"), ("any", "qualquer")):
        resto = re.sub(rf"(?<![\w./:-]){en}(?![\w./:-])", pt, resto)
    resto = re.sub(r"\s+", " ", resto).strip()
    return acao, ("saída" if sai else "entrada"), resto, (com.group(1) or com.group(2)) if com else ""


def interfaces():
    try:
        return sorted(i for i in os.listdir("/sys/class/net") if i != "lo") + ["lo"]
    except OSError:
        return []


def conexoes():
    """[(proto, estado, local, remoto, programa)] pelo ss (os programas de outros usuários aparecem sem nome)."""
    try:
        saida = subprocess.run(["ss", "-tunapH"], capture_output=True, text=True, timeout=10,
                               env={**os.environ, "LC_ALL": "C"}).stdout
    except (OSError, subprocess.TimeoutExpired):
        return []
    res = []
    for linha in saida.splitlines():
        p = linha.split()
        if len(p) < 6:
            continue
        prog = re.search(r'users:\(\("([^"]+)"', linha)
        estado = {"ESTAB": "conectada", "LISTEN": "escutando", "UNCONN": "aberta", "TIME-WAIT": "fechando",
                  "CLOSE-WAIT": "fechando", "SYN-SENT": "conectando"}.get(p[1], p[1].lower())
        res.append((p[0], estado, p[4], p[5], prog.group(1) if prog else ""))
    ordem = {"escutando": 0, "aberta": 1, "conectada": 2}
    return sorted(res, key=lambda r: (ordem.get(r[1], 3), r[4], r[2]))


class PaginaFirewall(Gtk.Box):
    def __init__(self, janela, dados=None, conexoes_=None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        self.janela = janela
        self.dados_fixos, self.conexoes_fixas = dados, conexoes_
        self.d = None
        self.rodando = False
        self.pack_start(rotulo("FIREWALL", "gs-rotulo"), False, False, 0)
        self.pack_start(rotulo("Firewall", "gs-titulo"), False, False, 0)
        self.pack_start(rotulo("Decide quem pode se conectar a este computador e para onde ele pode se conectar. "
                               "Ligar, mudar política ou regras pede a senha uma vez; cada mudança é conferida "
                               "pelo ufw antes de valer.", "gs-sub"), False, False, 0)
        self.corpo = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        self.pack_start(self.corpo, False, False, 0)
        self.corpo.pack_start(rotulo("Lendo o firewall…", "gs-sub"), False, False, 0)
        self.connect("map", lambda *_: self.d is None and self.ler())

    # ------------------------------------------------------------ leitura
    def ler(self):
        if self.dados_fixos is not None:
            GLib.idle_add(self.montar, self.dados_fixos)
            return

        def tarefa():
            try:
                r = subprocess.run(["pkexec", LER], capture_output=True, text=True, timeout=90)
                d = json.loads(r.stdout) if r.returncode == 0 else {"erro": r.stderr.strip() or str(r.returncode)}
            except (OSError, ValueError, subprocess.TimeoutExpired) as e:
                d = {"erro": str(e)}
            GLib.idle_add(self.montar, d)
        threading.Thread(target=tarefa, daemon=True).start()

    def _limpar(self):
        for f in self.corpo.get_children():
            self.corpo.remove(f)

    def montar(self, d):
        self.d = d
        self._limpar()
        if "erro" in d or not d.get("instalado"):
            self.corpo.pack_start(card(rotulo("Não deu para ler o firewall: " + d.get("erro", "o ufw não está "
                                                                                  "instalado"), "gs-sub"),
                                       botao("Ler de novo", "gs-secundario", self.ler)), False, False, 0)
            self.corpo.show_all()
            return False
        self.corpo.pack_start(self._card_estado(), False, False, 0)
        abas = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, vhomogeneous=False)
        troca = Gtk.StackSwitcher(stack=abas, halign=Gtk.Align.START)
        abas.add_titled(self._pagina_regras(), "regras", "Regras")
        abas.add_titled(self._pagina_conexoes(), "conexoes", "Conexões ativas")
        abas.add_titled(self._pagina_registro(), "registro", "Registro")
        self.corpo.pack_start(troca, False, False, 0)
        self.corpo.pack_start(abas, False, False, 0)
        self.corpo.show_all()
        return False

    def _card_estado(self):
        d = self.d
        topo = Gtk.Box(spacing=12)
        textos = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        textos.pack_start(rotulo("<b>Firewall " + ("ligado" if d["ativo"] else "desligado") + "</b>", markup=True),
                          False, False, 0)
        textos.pack_start(rotulo("Protegendo as conexões que chegam de outras máquinas." if d["ativo"] else
                                 "Qualquer máquina da rede pode tentar se conectar aos programas abertos.",
                                 "gs-sub"), False, False, 0)
        topo.pack_start(textos, True, True, 0)
        sw = Gtk.Switch(active=d["ativo"], valign=Gtk.Align.CENTER)
        sw.connect("state-set", lambda _s, v: self.aplicar([{"op": "ligar", "valor": v}],
                                                           "Firewall " + ("ligado." if v else "desligado.")) or True)
        topo.pack_end(sw, False, False, 0)
        grade = Gtk.Grid(column_spacing=12, row_spacing=8)
        self.pol_in, self.pol_out = combo(POLITICAS, d["entrada"]), combo(POLITICAS, d["saida"])
        self.nivel = combo(NIVEIS, d["log"])
        for n, (t, w) in enumerate((("Conexões que chegam (entrada)", self.pol_in),
                                    ("Conexões que saem (saída)", self.pol_out),
                                    ("Registro do firewall", self.nivel))):
            grade.attach(rotulo(t, "gs-sub", wrap=False), 0, n, 1, 1)
            grade.attach(w, 1, n, 1, 1)
        aplicar = botao("Aplicar", "gs-secundario", self.aplicar_politica)
        aplicar.set_halign(Gtk.Align.END)
        aplicar.set_hexpand(True)
        aplicar.set_valign(Gtk.Align.END)
        grade.attach(aplicar, 2, 0, 1, 3)
        dica = rotulo("Padrão do Gurim: bloquear o que chega e liberar o que sai (navegação, jogos e lives "
                      "seguem normais).", "gs-sub")
        return card(topo, grade, dica)

    def _pagina_regras(self):
        caixa = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        # modo simples / avançado
        modos = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, vhomogeneous=False)
        modos.add_titled(self._simples(), "simples", "Simples")
        modos.add_titled(self._avancado(), "avancado", "Avançado")
        cab = Gtk.Box(spacing=10)
        cab.pack_start(rotulo("<b>Nova regra</b>", markup=True, wrap=False), False, False, 0)
        cab.pack_end(Gtk.StackSwitcher(stack=modos), False, False, 0)
        caixa.pack_start(card(cab, modos), False, False, 0)
        # lista
        regras = self.d["regras"]
        lista = [rotulo(f"<b>Regras</b>  <small>{len(regras)}</small>", markup=True)]
        if not regras:
            lista.append(rotulo("Nenhuma regra: vale só a política acima.", "gs-sub"))
        for r in regras:
            acao, direcao, resto, com = descrever(r)
            linha = Gtk.Box(spacing=10)
            selo = rotulo(acao.upper(), "gs-selo", wrap=False)
            selo.set_valign(Gtk.Align.CENTER)
            selo.get_style_context().add_class("fw-" + (re.match(r"\w+", r).group(0)))
            linha.pack_start(selo, False, False, 0)
            t = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
            t.pack_start(rotulo(f"{direcao} · {resto}", "gs-mono"), False, False, 0)
            if com:
                t.pack_start(rotulo(com, "gs-sub"), False, False, 0)
            linha.pack_start(t, True, True, 0)
            b = Gtk.Button.new_from_icon_name("user-trash-symbolic", Gtk.IconSize.BUTTON)
            b.set_valign(Gtk.Align.CENTER)
            b.set_tooltip_text("Apagar esta regra")
            b.get_style_context().add_class("gs-secundario")
            b.connect("clicked", lambda *_, r=r: self.aplicar([{"op": "apagar", "regra": r}], "Regra apagada."))
            linha.pack_end(b, False, False, 0)
            lista.append(linha)
        caixa.pack_start(card(*lista), False, False, 0)
        return caixa

    def _simples(self):
        caixa = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        caixa.pack_start(rotulo("Para um programa que precisa receber conexões (servidor de jogo, KDE Connect, "
                                "compartilhar arquivos).", "gs-sub"), False, False, 0)
        l1 = Gtk.Box(spacing=8)
        self.s_prog = None
        self.s_escolher = Gtk.MenuButton(popover=self._popover_programas())
        self.s_escolher.get_style_context().add_class("gs-escolher")
        caixa_b = Gtk.Box(spacing=8)
        self.s_icone = Gtk.Image.new_from_icon_name("application-x-executable", Gtk.IconSize.MENU)
        self.s_nome = rotulo("Escolha um programa…", wrap=False)
        self.s_nome.set_ellipsize(Pango.EllipsizeMode.END)
        caixa_b.pack_start(self.s_icone, False, False, 0)
        caixa_b.pack_start(self.s_nome, True, True, 0)
        caixa_b.pack_end(Gtk.Image.new_from_icon_name("pan-down-symbolic", Gtk.IconSize.MENU), False, False, 0)
        self.s_escolher.add(caixa_b)
        l1.pack_start(rotulo("Programa", "gs-sub", wrap=False), False, False, 0)
        l1.pack_start(self.s_escolher, True, True, 0)
        self.s_liberar = botao("Liberar programa", "gs-secundario", self.liberar_programa)
        self.s_liberar.set_sensitive(False)
        l1.pack_start(self.s_liberar, False, False, 0)
        caixa.pack_start(l1, False, False, 0)
        l1b = Gtk.Box(spacing=8)
        self.s_portas = rotulo("Todos os programas instalados aparecem aqui. O firewall libera portas: o Gurim "
                               "mostra quais o programa usa antes de liberar.", "gs-sub")
        l1b.pack_start(self.s_portas, True, True, 0)
        self.s_procurar = botao("Procurar portas de novo", "gs-secundario", lambda: self.escolher_programa(self.s_prog))
        self.s_procurar.set_no_show_all(True)
        l1b.pack_start(self.s_procurar, False, False, 0)
        caixa.pack_start(l1b, False, False, 0)
        l2 = Gtk.Box(spacing=8)
        self.s_porta = entrada("Porta (ex.: 25565 ou 27015:27030)", 26)
        self.s_proto = combo([("ambos", "TCP e UDP"), ("tcp", "TCP"), ("udp", "UDP")], "ambos")
        l2.pack_start(rotulo("Porta", "gs-sub", wrap=False), False, False, 0)
        l2.pack_start(self.s_porta, True, True, 0)
        l2.pack_start(self.s_proto, False, False, 0)
        l2.pack_start(botao("Liberar", "gs-secundario", lambda: self.simples_porta("allow")), False, False, 0)
        l2.pack_start(botao("Bloquear", "gs-secundario", lambda: self.simples_porta("deny")), False, False, 0)
        caixa.pack_start(l2, False, False, 0)
        return caixa

    def _avancado(self):
        g = Gtk.Grid(column_spacing=10, row_spacing=8)
        self.a_acao = combo(ACOES, "allow")
        self.a_dir = combo([("in", "Entrada"), ("out", "Saída")], "in")
        self.a_proto = combo([("any", "Qualquer"), ("tcp", "TCP"), ("udp", "UDP")], "tcp")
        self.a_de, self.a_de_porta = entrada("any, 192.168.1.10 ou 192.168.1.0/24", 26), entrada("porta", 10)
        self.a_para, self.a_para_porta = entrada("any ou IP/rede deste PC", 26), entrada("porta", 10)
        self.a_iface = combo([("", "Todas")] + [(i, i) for i in interfaces()], "")
        self.a_app = combo([("", "Nenhum (usar portas)")] + [(a, a) for a in self.d["apps"]], "")
        self.a_com = entrada("Comentário (opcional)", 26)
        self.a_log = Gtk.CheckButton(label="Registrar as conexões desta regra")
        self.a_topo = Gtk.CheckButton(label="Pôr no topo (vale antes das outras)")
        linhas = [("Ação", self.a_acao, "Direção", self.a_dir),
                  ("Protocolo", self.a_proto, "Interface", self.a_iface),
                  ("Origem", self.a_de, "Porta de origem", self.a_de_porta),
                  ("Destino", self.a_para, "Porta de destino", self.a_para_porta),
                  ("Programa", self.a_app, "Comentário", self.a_com)]
        for n, (t1, w1, t2, w2) in enumerate(linhas):
            g.attach(rotulo(t1, "gs-sub", wrap=False), 0, n, 1, 1)
            w1.set_hexpand(True)
            g.attach(w1, 1, n, 1, 1)
            g.attach(rotulo(t2, "gs-sub", wrap=False), 2, n, 1, 1)
            g.attach(w2, 3, n, 1, 1)
        baixo = Gtk.Box(spacing=12)
        baixo.pack_start(self.a_log, False, False, 0)
        baixo.pack_start(self.a_topo, False, False, 0)
        baixo.pack_end(botao("Adicionar regra", "gs-primario", self.avancado_adicionar), False, False, 0)
        g.attach(baixo, 0, len(linhas), 4, 1)
        return g

    def _pagina_conexoes(self):
        caixa = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.con_lista = Gtk.Grid(column_spacing=16, row_spacing=4)
        topo = Gtk.Box(spacing=8)
        topo.pack_start(rotulo("Programas escutando ou conectados agora. Os de outros usuários e do sistema "
                               "aparecem sem nome.", "gs-sub"), True, True, 0)
        topo.pack_end(botao("Atualizar", "gs-secundario", self.ler_conexoes), False, False, 0)
        caixa.pack_start(topo, False, False, 0)
        rol = Gtk.ScrolledWindow(min_content_height=360, hscrollbar_policy=Gtk.PolicyType.NEVER)
        rol.add(self.con_lista)
        caixa.pack_start(rol, False, False, 0)
        self.ler_conexoes()
        return card(caixa)

    def ler_conexoes(self):
        def tarefa():
            c = self.conexoes_fixas if self.conexoes_fixas is not None else conexoes()
            GLib.idle_add(desenhar, c)

        def desenhar(lista):
            for f in self.con_lista.get_children():
                self.con_lista.remove(f)
            for col, t in enumerate(("PROTO", "ESTADO", "LOCAL", "REMOTO", "PROGRAMA")):
                self.con_lista.attach(rotulo(t, "gs-rotulo", wrap=False), col, 0, 1, 1)
            for n, linha in enumerate(lista[:200], 1):
                for col, t in enumerate(linha):
                    l = rotulo(t or "—", "gs-mono", wrap=False)
                    l.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
                    l.set_max_width_chars(30)
                    self.con_lista.attach(l, col, n, 1, 1)
            self.con_lista.show_all()
            return False
        threading.Thread(target=tarefa, daemon=True).start()

    def _pagina_registro(self):
        linhas = self.d.get("registro") or []
        txt = []
        for l in linhas[-200:]:
            m = re.search(r"\[UFW (\w+)\].*?(?:IN=(\S*)).*?(?:OUT=(\S*)).*?SRC=(\S+) DST=(\S+).*?PROTO=(\S+)"
                          r"(?:.*?SPT=(\d+))?(?:.*?DPT=(\d+))?", l)
            if m:
                acao, ent, sai, src, dst, proto, spt, dpt = m.groups()
                acao = {"BLOCK": "barrada", "AUDIT": "auditada", "ALLOW": "liberada", "LIMIT": "limitada"}.get(acao, acao.lower())
                proto = {"2": "IGMP", "1": "ICMP"}.get(proto, proto)
                txt.append(f"{l[:19].replace('T', ' ')}  {acao:9} {proto:4} {src}:{spt or '-'} → "
                           f"{dst}:{dpt or '-'}  {'entrada ' + ent if ent else 'saída ' + (sai or '')}")
            else:
                txt.append(l)
        vista = Gtk.TextView(editable=False, cursor_visible=False, monospace=True, wrap_mode=Gtk.WrapMode.NONE)
        vista.get_style_context().add_class("gs-mono")
        vista.get_buffer().set_text("\n".join(reversed(txt)) if txt else
                                    ("Nada registrado ainda." if self.d["log"] != "off" else
                                     "O registro está desligado: escolha um nível acima."))
        rol = Gtk.ScrolledWindow(min_content_height=260)
        rol.add(vista)
        topo = Gtk.Box(spacing=8)
        topo.pack_start(rotulo("Conexões barradas (as mais novas primeiro).", "gs-sub"), True, True, 0)
        topo.pack_end(botao("Atualizar", "gs-secundario", self.ler), False, False, 0)
        return card(topo, rol)

    # ------------------------------------------------------------ ações
    def aplicar_politica(self):
        ops = []
        if self.pol_in.get_active_id() != self.d["entrada"] or self.pol_out.get_active_id() != self.d["saida"]:
            ops.append({"op": "politica", "entrada": self.pol_in.get_active_id(),
                        "saida": self.pol_out.get_active_id()})
        if self.nivel.get_active_id() != self.d["log"]:
            ops.append({"op": "log", "nivel": self.nivel.get_active_id()})
        if not ops:
            self.janela.aviso("Nada mudou.")
            return
        if self.pol_out.get_active_id() != "allow" and not self.janela_confirmar(
                "Bloquear as saídas?", "Com a saída bloqueada, só passa o que tiver regra de saída liberando: "
                "navegador, loja e atualizações param até você criar as regras."):
            return
        self.aplicar(ops, "Política aplicada.")

    def janela_confirmar(self, titulo, texto):
        d = Gtk.MessageDialog(transient_for=self.get_toplevel(), modal=True, message_type=Gtk.MessageType.WARNING,
                              buttons=Gtk.ButtonsType.NONE, text=titulo)
        d.format_secondary_text(texto)
        d.add_buttons("Cancelar", Gtk.ResponseType.CANCEL, "Continuar", Gtk.ResponseType.OK)
        ok = d.run() == Gtk.ResponseType.OK
        d.destroy()
        return ok

    def _popover_programas(self):
        pop = Gtk.Popover()
        pop.get_style_context().add_class("gs-programas")
        caixa = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin=8)
        busca = Gtk.SearchEntry(placeholder_text="Procurar programa")
        lista = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        lista.set_placeholder(rotulo("Nenhum programa com esse nome.", "gs-sub", xalign=0.5))
        for prog in PR.programas():
            linha = Gtk.ListBoxRow()
            linha.prog = prog
            h = Gtk.Box(spacing=10, margin=6)
            img = Gtk.Image.new_from_gicon(prog["icone"], Gtk.IconSize.LARGE_TOOLBAR) if prog["icone"] \
                else Gtk.Image.new_from_icon_name("application-x-executable", Gtk.IconSize.LARGE_TOOLBAR)
            img.set_pixel_size(24)
            h.pack_start(img, False, False, 0)
            h.pack_start(rotulo(prog["nome"], wrap=False), True, True, 0)
            linha.add(h)
            lista.add(linha)
        texto = [""]
        lista.set_filter_func(lambda r: texto[0] in r.prog["nome"].lower() or texto[0] in r.prog["chave"])

        def filtrar(e):
            texto[0] = e.get_text().strip().lower()
            lista.invalidate_filter()
        busca.connect("search-changed", filtrar)

        def ativar(_l, r):
            pop.popdown()
            self.escolher_programa(r.prog)
        lista.connect("row-activated", ativar)
        rolar = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, min_content_height=360,
                                   max_content_height=360, min_content_width=360)
        rolar.add(lista)
        caixa.pack_start(busca, False, False, 0)
        caixa.pack_start(rolar, True, True, 0)
        caixa.show_all()
        pop.add(caixa)
        pop.connect("show", lambda *_: (busca.set_text(""), busca.grab_focus()))
        return pop

    def escolher_programa(self, prog):
        if not prog:
            return
        self.s_prog = prog
        self.s_nome.set_text(prog["nome"])
        if prog["icone"]:
            self.s_icone.set_from_gicon(prog["icone"], Gtk.IconSize.MENU)
        perfil, portas, origem, nota = PR.portas_do(prog, self.d.get("apps", []))
        self.s_regra = (perfil, portas)
        self.s_procurar.set_visible(origem in ("", "aberto"))
        self.s_liberar.set_sensitive(bool(perfil or portas))
        if origem == "perfil":
            msg = f"Usa o perfil “{perfil}” do firewall (as portas que o próprio programa declara)."
        elif origem == "conhecidas":
            msg = f"Portas que o {prog['nome']} usa{f' ({nota})' if nota else ''}: {PR.texto_portas(portas)}."
        elif origem == "aberto":
            msg = f"Portas que o {prog['nome']} está escutando agora: {PR.texto_portas(portas)}."
        else:
            msg = (f"O {prog['nome']} não está recebendo conexões agora. Abra o programa (e a função de rede "
                   "dele, como servidor ou compartilhamento) e clique em “Procurar portas de novo”. Programas "
                   "que só acessam a internet não precisam de regra: a saída já é liberada.")
        self.s_portas.set_text(msg)

    def liberar_programa(self):
        prog = self.s_prog
        if not prog:
            return
        perfil, portas = self.s_regra
        nome = re.sub(r"[^\w .+-]", "", prog["nome"])[:60] or "programa"
        if perfil:
            ops = [{"op": "regra", "acao": "allow", "direcao": "in", "app": perfil}]
        else:
            ops = [{"op": "regra", "acao": "allow", "direcao": "in", "proto": proto, "para_porta": porta,
                    "comentario": f"Programa: {nome}"} for porta, proto in portas]
        self.aplicar(ops, f"{prog['nome']} liberado.")

    def simples_porta(self, acao):
        porta = self.s_porta.get_text().strip()
        if not re.fullmatch(r"\d{1,5}(:\d{1,5})?", porta):
            self.janela.aviso("Digite uma porta (ex.: 25565) ou um intervalo (ex.: 27015:27030).")
            return
        protos = ["tcp", "udp"] if self.s_proto.get_active_id() == "ambos" else [self.s_proto.get_active_id()]
        self.aplicar([{"op": "regra", "acao": acao, "direcao": "in", "proto": p, "para_porta": porta,
                       "comentario": "Gurim Segurança"} for p in protos],
                     f"Porta {porta} {'liberada' if acao == 'allow' else 'bloqueada'}.")
        self.s_porta.set_text("")

    def avancado_adicionar(self):
        op = {"op": "regra", "acao": self.a_acao.get_active_id(), "direcao": self.a_dir.get_active_id(),
              "proto": self.a_proto.get_active_id(), "de": self.a_de.get_text().strip() or "any",
              "de_porta": self.a_de_porta.get_text().strip(), "para": self.a_para.get_text().strip() or "any",
              "para_porta": self.a_para_porta.get_text().strip(), "interface": self.a_iface.get_active_id() or "",
              "app": self.a_app.get_active_id() or "", "comentario": self.a_com.get_text().strip(),
              "registrar": self.a_log.get_active(), "topo": self.a_topo.get_active()}
        self.aplicar([op], "Regra adicionada.")

    def aplicar(self, ops, sucesso):
        if self.rodando:
            return
        self.rodando = True
        fd, caminho = tempfile.mkstemp(prefix="gurim-firewall-", suffix=".json")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(ops, f)

        def tarefa():
            r = subprocess.run(["pkexec", MUDAR, "lote", caminho], capture_output=True, text=True)
            os.unlink(caminho)
            GLib.idle_add(fim, r.returncode, r.stdout + r.stderr)

        def fim(codigo, saida):
            self.rodando = False
            if codigo in (126, 127):
                self.janela.aviso("A senha não foi confirmada.")
            elif codigo:
                erro = [l[6:] for l in saida.splitlines() if l.startswith("erro: ")]
                self.janela.aviso("Não deu certo: " + (erro[-1] if erro else saida.strip()[-400:]))
            else:
                self.janela.aviso(sucesso)
            self.ler()
            return False
        threading.Thread(target=tarefa, daemon=True).start()
