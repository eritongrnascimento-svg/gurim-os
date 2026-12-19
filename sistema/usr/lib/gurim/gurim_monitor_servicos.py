"""Gurim Monitor: página Serviços — serviços do systemd (do usuário e do sistema) e início automático.

Serviços: lista com estado, ativo no boot/login, iniciar/parar/reiniciar, ativar/desativar, registro (journal) e
criar um serviço novo (do usuário em ~/.config/systemd/user, sem senha; do sistema em /etc/systemd/system, com
senha pelo pkexec). Início automático: os .desktop de ~/.config/autostart e /etc/xdg/autostart, ligar/desligar
(Hidden=true na cópia do usuário, como o Plasma faz), e adicionar um script ou comando.
Nada aqui roda sozinho: tudo é por botão, e o que precisa de root pede a senha.
"""
import json
import os
import re
import shlex
import shutil
import subprocess
import tempfile
import threading

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk, Pango  # noqa: E402

from gurim_monitor_ui import aviso, botao, card, chip, classe, confirmar, rotulo  # noqa: E402

NOME_VALIDO = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,62}$")
MARCA = "# criado pelo Gurim Monitor"
AUTOSTART_USUARIO = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "autostart")
AUTOSTART_SISTEMA = "/etc/xdg/autostart"
UNIDADES_USUARIO = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"),
                                "systemd/user")


# ------------------------------------------------------------------ dados: systemd
def _json(cmd):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=10, stdin=subprocess.DEVNULL)
        return json.loads(r.stdout or "[]")
    except (OSError, subprocess.SubprocessError, ValueError):
        return []


def _escondido(unidade):
    """Unidades que não são "serviços" para a pessoa: apps abertos (aba Aplicativos), modelos, instâncias."""
    return (unidade.startswith(("app-", "dbus-:", "run-", "session-", "user@", "user-runtime-dir@"))
            or unidade.endswith("@.service") or "@" in unidade and unidade.startswith("systemd-"))


def listar(usuario):
    """[{unidade, descricao, ativo, sub, habilitado, proprio}] de um dos lados (usuário ou sistema)."""
    base = ["systemctl", "--user"] if usuario else ["systemctl"]
    unidades = _json(base + ["list-units", "--type=service", "--all", "--no-pager", "--output=json"])
    arquivos = _json(base + ["list-unit-files", "--type=service", "--no-pager", "--output=json"])
    estado = {a.get("unit_file"): a.get("state", "") for a in arquivos}
    saida, vistos = [], set()
    for u in unidades:
        nome = u.get("unit", "")
        if not nome.endswith(".service") or _escondido(nome) or u.get("load") == "not-found":
            continue
        vistos.add(nome)
        saida.append({"unidade": nome, "descricao": u.get("description", ""), "ativo": u.get("active", ""),
                      "sub": u.get("sub", ""), "habilitado": estado.get(nome, "")})
    for nome, st in estado.items():
        if nome and nome not in vistos and not _escondido(nome):
            saida.append({"unidade": nome, "descricao": "", "ativo": "inactive", "sub": "dead", "habilitado": st})
    for s in saida:
        s["proprio"] = proprio(s["unidade"], usuario)
    saida.sort(key=lambda s: ({"failed": 0, "active": 1, "activating": 1}.get(s["ativo"], 2), s["unidade"].lower()))
    return saida


def proprio(unidade, usuario):
    pasta = UNIDADES_USUARIO if usuario else "/etc/systemd/system"
    try:
        with open(os.path.join(pasta, unidade), errors="replace") as f:
            return MARCA in f.read(400)
    except OSError:
        return False


def comando_systemctl(usuario, verbo, unidade):
    """Linha de comando para agir numa unidade (o do sistema passa pelo pkexec: pede a senha)."""
    if usuario:
        return ["systemctl", "--user", verbo, unidade]
    return ["pkexec", "systemctl", verbo, unidade]


def registro(usuario, unidade, linhas=80):
    cmd = ["journalctl", "--no-pager", "-o", "short-iso", "-n", str(linhas)]
    cmd += ["--user-unit", unidade] if usuario else ["-u", unidade]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=10, stdin=subprocess.DEVNULL)
        return (r.stdout or r.stderr or "").strip() or "(sem registro)"
    except (OSError, subprocess.SubprocessError) as e:
        return f"(não deu para ler o registro: {e})"


def texto_unidade(descricao, comando, reiniciar, usuario, esperar_rede=False):
    """Conteúdo do .service. O comando vira ExecStart (primeira palavra resolvida para caminho absoluto)."""
    partes = shlex.split(comando)
    if not partes:
        raise ValueError("Escreva o comando ou escolha um script.")
    exe = partes[0] if os.path.isabs(partes[0]) else shutil.which(partes[0])
    if not exe or not os.path.exists(exe):
        raise ValueError(f"Programa não encontrado: {partes[0]}")
    partes[0] = exe
    if not os.access(exe, os.X_OK):
        partes = ["/bin/bash", exe] + partes[1:] if exe.endswith(".sh") else partes
    linhas = [MARCA, "[Unit]", f"Description={descricao or os.path.basename(exe)}"]
    if esperar_rede:
        linhas += ["Wants=network-online.target", "After=network-online.target"]
    linhas += ["", "[Service]", "Type=simple", "ExecStart=" + " ".join(shlex.quote(p) for p in partes)]
    if reiniciar:
        linhas += ["Restart=on-failure", "RestartSec=5"]
    linhas += ["", "[Install]", f"WantedBy={'default.target' if usuario else 'multi-user.target'}", ""]
    return "\n".join(linhas)


def criar_servico(nome, texto, usuario, ligar):
    """Grava e (opcional) ativa+inicia. Devolve (ok, mensagem)."""
    if not NOME_VALIDO.match(nome):
        return False, "Nome: letras, números, ponto, traço ou sublinhado (sem espaço)."
    unidade = nome if nome.endswith(".service") else nome + ".service"
    if usuario:
        os.makedirs(UNIDADES_USUARIO, exist_ok=True)
        destino = os.path.join(UNIDADES_USUARIO, unidade)
        if os.path.exists(destino) and not proprio(unidade, True):
            return False, f"Já existe um {unidade} que não foi criado aqui."
        with open(destino, "w") as f:
            f.write(texto)
        cmds = [["systemctl", "--user", "daemon-reload"]]
        if ligar:
            cmds.append(["systemctl", "--user", "enable", "--now", unidade])
        for c in cmds:
            r = subprocess.run(c, capture_output=True, text=True, stdin=subprocess.DEVNULL)
            if r.returncode:
                return False, r.stderr.strip() or "systemctl falhou"
        return True, f"{unidade} criado em {UNIDADES_USUARIO}"
    destino = os.path.join("/etc/systemd/system", unidade)
    if os.path.exists(destino) and not proprio(unidade, False):
        return False, f"Já existe um {unidade} no sistema que não foi criado aqui."
    pasta = os.environ.get("XDG_RUNTIME_DIR") or tempfile.gettempdir()
    with tempfile.NamedTemporaryFile("w", dir=pasta, suffix=".service", delete=False) as f:
        f.write(texto)
        tmp = f.name
    script = f"install -m 644 {shlex.quote(tmp)} {shlex.quote(destino)} && systemctl daemon-reload"
    if ligar:
        script += f" && systemctl enable --now {shlex.quote(unidade)}"
    try:
        r = subprocess.run(["pkexec", "/bin/sh", "-c", script], capture_output=True, text=True,
                           stdin=subprocess.DEVNULL)
    finally:
        os.unlink(tmp)
    if r.returncode in (126, 127):
        return False, "Senha cancelada."
    if r.returncode:
        return False, r.stderr.strip() or "não foi possível gravar"
    return True, f"{unidade} criado em /etc/systemd/system"


def apagar_servico(unidade, usuario):
    """Só os criados aqui (marca na primeira linha)."""
    if not proprio(unidade, usuario):
        return False, "Só dá para apagar serviços criados pelo Gurim Monitor."
    if usuario:
        subprocess.run(["systemctl", "--user", "disable", "--now", unidade], capture_output=True,
                       stdin=subprocess.DEVNULL)
        os.unlink(os.path.join(UNIDADES_USUARIO, unidade))
        subprocess.run(["systemctl", "--user", "daemon-reload"], capture_output=True, stdin=subprocess.DEVNULL)
        return True, f"{unidade} apagado"
    q = shlex.quote(unidade)
    r = subprocess.run(["pkexec", "/bin/sh", "-c", f"systemctl disable --now {q}; rm -f /etc/systemd/system/{q} && "
                        "systemctl daemon-reload"], capture_output=True, text=True, stdin=subprocess.DEVNULL)
    return (r.returncode == 0), (f"{unidade} apagado" if r.returncode == 0 else (r.stderr.strip() or "falhou"))


# ------------------------------------------------------------------ dados: início automático
def _ler_desktop(caminho):
    d = {}
    try:
        with open(caminho, errors="replace") as f:
            grupo = None
            for linha in f:
                linha = linha.strip()
                if linha.startswith("["):
                    grupo = linha
                    continue
                if grupo == "[Desktop Entry]" and "=" in linha and not linha.startswith("#"):
                    k, v = linha.split("=", 1)
                    d.setdefault(k.strip(), v.strip())
    except OSError:
        pass
    return d


def _mostra_no_kde(d):
    so = [x for x in d.get("OnlyShowIn", "").split(";") if x]
    nao = [x for x in d.get("NotShowIn", "").split(";") if x]
    return (not so or "KDE" in so) and "KDE" not in nao


def autostart():
    """[{arquivo, nome, comando, ligado, origem ('usuário'|'sistema'), proprio}] como o Plasma enxerga."""
    itens = {}
    for pasta, origem in ((AUTOSTART_SISTEMA, "sistema"), (AUTOSTART_USUARIO, "usuário")):
        if not os.path.isdir(pasta):
            continue
        for n in sorted(os.listdir(pasta)):
            if not n.endswith(".desktop"):
                continue
            d = _ler_desktop(os.path.join(pasta, n))
            if not _mostra_no_kde(d):
                if origem == "usuário":
                    itens.pop(n, None)
                continue
            ligado = d.get("Hidden", "false").lower() != "true" and \
                d.get("X-KDE-autostart-enabled", d.get("X-GNOME-Autostart-enabled", "true")).lower() != "false"
            base = itens.get(n, {})
            itens[n] = {"arquivo": n, "nome": d.get("Name") or base.get("nome") or n[:-8],
                        "comando": d.get("Exec") or base.get("comando", ""), "ligado": ligado,
                        "origem": base.get("origem", origem), "proprio": d.get("X-Gurim-Monitor") == "true",
                        "nodisplay": d.get("NoDisplay", "false").lower() == "true"}
    return sorted(itens.values(), key=lambda i: (not i["ligado"], i["nome"].lower()))


def ligar_autostart(arquivo, ligado):
    """Liga/desliga pela cópia do usuário (o do sistema nunca é editado)."""
    os.makedirs(AUTOSTART_USUARIO, exist_ok=True)
    meu = os.path.join(AUTOSTART_USUARIO, arquivo)
    if not os.path.exists(meu):
        shutil.copy(os.path.join(AUTOSTART_SISTEMA, arquivo), meu)
    with open(meu, errors="replace") as f:
        linhas = f.read().splitlines()
    linhas = [ln for ln in linhas if not ln.startswith(("Hidden=", "X-KDE-autostart-enabled="))]
    i = next((k for k, ln in enumerate(linhas) if ln.strip() == "[Desktop Entry]"), 0)
    linhas.insert(i + 1, f"Hidden={'false' if ligado else 'true'}")
    with open(meu, "w") as f:
        f.write("\n".join(linhas) + "\n")


def criar_autostart(nome, comando, atraso=0):
    partes = shlex.split(comando)
    if not partes:
        raise ValueError("Escreva o comando ou escolha um script.")
    exe = partes[0] if os.path.isabs(partes[0]) else shutil.which(partes[0])
    if not exe or not os.path.exists(exe):
        raise ValueError(f"Programa não encontrado: {partes[0]}")
    partes[0] = exe
    if not os.access(exe, os.X_OK) and exe.endswith(".sh"):
        partes = ["/bin/bash"] + partes
    linha = " ".join(shlex.quote(p) for p in partes)
    if atraso:
        linha = f"/bin/sh -c {shlex.quote(f'sleep {int(atraso)}; exec {linha}')}"
    os.makedirs(AUTOSTART_USUARIO, exist_ok=True)
    arq = re.sub(r"[^a-z0-9]+", "-", nome.lower()).strip("-") or "script"
    caminho = os.path.join(AUTOSTART_USUARIO, f"gurim-monitor-{arq}.desktop")
    with open(caminho, "w") as f:
        f.write(f"[Desktop Entry]\nType=Application\nName={nome}\nExec={linha}\nTerminal=false\n"
                f"X-Gurim-Monitor=true\nX-KDE-autostart-phase=2\n")
    return caminho


def apagar_autostart(arquivo):
    meu = os.path.join(AUTOSTART_USUARIO, arquivo)
    if os.path.exists(meu) and "X-Gurim-Monitor=true" in open(meu, errors="replace").read():
        os.unlink(meu)
        return True
    return False


# ------------------------------------------------------------------ interface
ESTADOS = {"active": ("RODANDO", "janela"), "activating": ("INICIANDO", "permitido"), "failed": ("FALHOU", "encerrar"),
           "inactive": ("PARADO", "essencial"), "deactivating": ("PARANDO", "fundo")}
BOOT = {"enabled": "ativo no boot", "enabled-runtime": "ativo nesta sessão", "static": "dependência",
        "disabled": "manual", "masked": "bloqueado", "indirect": "indireto", "generated": "gerado", "alias": "apelido",
        "linked": "ligado"}


class PaginaServicos(Gtk.Box):
    def __init__(self, janela):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10, margin_end=10)
        self.janela = janela
        self.usuario = True
        self.dados = []
        self.ocupado = False

        topo = Gtk.Box(spacing=8)
        self.modo = {}
        grupo = None
        for chave, texto in (("servicos", "Serviços"), ("auto", "Início automático")):
            b = Gtk.RadioButton.new_with_label_from_widget(grupo, texto.upper())
            b.set_mode(False)
            grupo = grupo or b
            classe(b, "gm-perfil", "gm-seg")
            b.connect("toggled", lambda w, k=chave: w.get_active() and self._modo(k))
            topo.pack_start(b, False, False, 0)
            self.modo[chave] = b
        self.sep = Gtk.Separator(orientation=Gtk.Orientation.VERTICAL)
        topo.pack_start(self.sep, False, False, 6)
        self.lado = {}
        grupo = None
        for chave, texto in (("usuario", "Do usuário"), ("sistema", "Do sistema")):
            b = Gtk.RadioButton.new_with_label_from_widget(grupo, texto)
            grupo = grupo or b
            b.connect("toggled", lambda w, k=chave: w.get_active() and self._lado(k))
            topo.pack_start(b, False, False, 0)
            self.lado[chave] = b
        self.busca = classe(Gtk.SearchEntry(placeholder_text="Buscar"), "gm-campo")
        self.busca.connect("search-changed", lambda *_: self.lista.invalidate_filter())
        self.btn_novo = botao("Novo serviço", "gm-primario")
        self.btn_novo.connect("clicked", lambda *_: self._novo())
        self.btn_atual = botao("", "gm-plano", "Atualizar", "view-refresh-symbolic")
        self.btn_atual.connect("clicked", lambda *_: self.recarregar())
        topo.pack_end(self.btn_novo, False, False, 0)
        topo.pack_end(self.btn_atual, False, False, 0)
        topo.pack_end(self.busca, False, False, 0)
        self.pack_start(topo, False, False, 0)

        self.lb_resumo = rotulo("", "gm-fraco", "gm-mono")
        self.pack_start(self.lb_resumo, False, False, 0)
        rolagem = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True)
        self.lista = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        self.lista.set_filter_func(self._visivel)
        rolagem.add(self.lista)
        self.pack_start(rolagem, True, True, 0)
        self.modo_atual = "servicos"

    # ---- topo
    def _modo(self, k):
        self.modo_atual = k
        for b in self.lado.values():
            b.set_visible(k == "servicos")
        self.sep.set_visible(k == "servicos")
        self.btn_novo.set_label(("Novo serviço" if k == "servicos" else "Adicionar script").upper())
        self.recarregar()

    def _lado(self, k):
        self.usuario = k == "usuario"
        self.recarregar()

    def _visivel(self, row):
        t = self.busca.get_text().strip().lower()
        return not t or t in getattr(row, "busca", "")

    def ao_mostrar(self):
        if not self.dados:
            self.recarregar()

    # ---- carregar
    def recarregar(self):
        if self.ocupado:
            return
        self.ocupado = True
        self.lb_resumo.set_text("Lendo…")
        modo, usuario = self.modo_atual, self.usuario

        def ler():
            try:
                d = listar(usuario) if modo == "servicos" else autostart()
            except Exception as e:  # noqa: BLE001
                d = e
            GLib.idle_add(self._pronto, modo, usuario, d)
        threading.Thread(target=ler, daemon=True).start()

    def _pronto(self, modo, usuario, d):
        self.ocupado = False
        if modo != self.modo_atual or (modo == "servicos" and usuario != self.usuario):
            self.recarregar()
            return False
        for r in self.lista.get_children():
            self.lista.remove(r)
        if isinstance(d, Exception):
            self.lb_resumo.set_text(f"Não deu para ler: {d}")
            return False
        self.dados = d
        if modo == "servicos":
            rodando = sum(1 for s in d if s["ativo"] == "active")
            falhas = sum(1 for s in d if s["ativo"] == "failed")
            self.lb_resumo.set_text(f"{len(d)} serviços {'do usuário' if usuario else 'do sistema'} · {rodando} rodando"
                                    + (f" · {falhas} com falha" if falhas else "")
                                    + ("" if usuario else " · agir no sistema pede a senha"))
            for s in d:
                self.lista.add(self._linha_servico(s))
        else:
            self.lb_resumo.set_text(f"{len(d)} itens abrem com a sessão · {sum(1 for i in d if i['ligado'])} ligados")
            for i in d:
                self.lista.add(self._linha_auto(i))
        self.lista.show_all()
        return False

    # ---- linhas
    def _linha_servico(self, s):
        row = Gtk.ListBoxRow()
        row.busca = f"{s['unidade']} {s['descricao']}".lower()
        caixa = Gtk.Box(spacing=10, margin=6)
        txt, tipo = ESTADOS.get(s["ativo"], (s["ativo"].upper(), ""))
        c = chip(txt, tipo)
        c.set_size_request(86, -1)
        c.set_valign(Gtk.Align.CENTER)
        c.set_xalign(0.5)
        caixa.pack_start(c, False, False, 0)
        textos = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        nome = rotulo(s["unidade"][:-8], "gm-mono", elipse=True)
        textos.pack_start(nome, False, False, 0)
        desc = s["descricao"] or "—"
        textos.pack_start(rotulo(desc, "gm-sub", elipse=True), False, False, 0)
        caixa.pack_start(textos, True, True, 0)
        boot = BOOT.get(s["habilitado"], s["habilitado"] or "")
        if self.usuario:
            boot = boot.replace("no boot", "no login")
        if s["proprio"]:
            ch = chip("criado aqui", "permitido")
            ch.set_valign(Gtk.Align.CENTER)
            caixa.pack_start(ch, False, False, 0)
        caixa.pack_start(rotulo(boot, "gm-fraco", "gm-mono", largura=18), False, False, 0)
        # cinco lugares fixos: as colunas de botões ficam alinhadas em todas as linhas
        acoes = Gtk.Box(spacing=2)
        u = s["unidade"]
        quando = "no login" if self.usuario else "com o sistema"
        if s["ativo"] in ("active", "activating"):
            self._acao(acoes, "media-playback-stop-symbolic", "Parar", lambda: self._systemctl("stop", u))
            self._acao(acoes, "view-refresh-symbolic", "Reiniciar", lambda: self._systemctl("restart", u))
        else:
            self._acao(acoes, "media-playback-start-symbolic", "Iniciar", lambda: self._systemctl("start", u))
            self._vazio(acoes)
        if s["habilitado"] in ("enabled", "enabled-runtime"):
            self._acao(acoes, "object-select-symbolic", f"Ativo {quando}: clique para não iniciar mais sozinho",
                       lambda: self._systemctl("disable", u))
        elif s["habilitado"] == "disabled":
            self._acao(acoes, "list-add-symbolic", f"Iniciar sozinho {quando}", lambda: self._systemctl("enable", u))
        else:
            self._vazio(acoes)
        self._acao(acoes, "text-x-generic-symbolic", "Ver o registro", lambda: self._registro(u))
        if s["proprio"]:
            self._acao(acoes, "user-trash-symbolic", "Apagar este serviço", lambda: self._apagar(u))
        else:
            self._vazio(acoes)
        caixa.pack_end(acoes, False, False, 0)
        row.add(caixa)
        return row

    def _linha_auto(self, i):
        row = Gtk.ListBoxRow()
        row.busca = f"{i['nome']} {i['comando']} {i['arquivo']}".lower()
        caixa = Gtk.Box(spacing=10, margin=6)
        sw = Gtk.Switch(active=i["ligado"], valign=Gtk.Align.CENTER)
        sw.connect("notify::active", lambda w, _p, a=i["arquivo"]: self._ligar_auto(a, w.get_active()))
        caixa.pack_start(sw, False, False, 0)
        textos = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        textos.pack_start(rotulo(i["nome"], elipse=True), False, False, 0)
        textos.pack_start(rotulo(i["comando"] or "—", "gm-sub", "gm-mono", elipse=True), False, False, 0)
        caixa.pack_start(textos, True, True, 0)
        if i["proprio"]:
            ch = chip("criado aqui", "permitido")
            ch.set_valign(Gtk.Align.CENTER)
            caixa.pack_start(ch, False, False, 0)
        origem = chip("do sistema" if i["origem"] == "sistema" else "do usuário", "essencial")
        origem.set_valign(Gtk.Align.CENTER)
        caixa.pack_start(origem, False, False, 0)
        acoes = Gtk.Box()
        if i["proprio"]:
            self._acao(acoes, "user-trash-symbolic", "Apagar", lambda a=i["arquivo"]: self._apagar_auto(a))
        else:
            self._vazio(acoes)
        caixa.pack_end(acoes, False, False, 0)
        row.add(caixa)
        return row

    @staticmethod
    def _acao(caixa, icone, dica, fn):
        b = botao("", "gm-plano", dica, icone)
        b.set_size_request(32, 30)
        b.set_valign(Gtk.Align.CENTER)
        b.connect("clicked", lambda *_: fn())
        caixa.pack_start(b, False, False, 0)

    @staticmethod
    def _vazio(caixa):
        lugar = Gtk.Box()
        lugar.set_size_request(32, 30)
        caixa.pack_start(lugar, False, False, 0)

    # ---- ações
    def _rodar(self, cmd, depois=None):
        def ir():
            try:
                r = subprocess.run(cmd, capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
                erro = None if r.returncode == 0 else (
                    "Senha cancelada." if r.returncode in (126, 127) and cmd[0] == "pkexec" else
                    (r.stderr.strip() or f"código {r.returncode}"))
            except (OSError, subprocess.SubprocessError) as e:
                erro = str(e)
            GLib.idle_add(self._feito, erro, depois)
        threading.Thread(target=ir, daemon=True).start()

    def _feito(self, erro, depois):
        if erro:
            aviso(self.janela, "Não deu certo", erro)
        if depois:
            depois()
        self.recarregar()
        return False

    def _systemctl(self, verbo, unidade):
        if not self.usuario and verbo in ("stop", "disable") and not confirmar(
                self.janela, f"{'Parar' if verbo == 'stop' else 'Desativar'} {unidade}?",
                "É um serviço do sistema: pode afetar rede, som, login ou outros programas. Pede a senha.",
                sim="Parar" if verbo == "stop" else "Desativar"):
            return
        self._rodar(comando_systemctl(self.usuario, verbo, unidade))

    def _registro(self, unidade):
        d = Gtk.Dialog(title=f"Registro de {unidade}", transient_for=self.janela, modal=True)
        d.set_default_size(820, 480)
        d.add_button("Fechar", Gtk.ResponseType.CLOSE)
        tv = Gtk.TextView(editable=False, monospace=True, wrap_mode=Gtk.WrapMode.WORD_CHAR, left_margin=8,
                          top_margin=8)
        tv.get_buffer().set_text(registro(self.usuario, unidade))
        sc = Gtk.ScrolledWindow(vexpand=True)
        sc.add(tv)
        d.get_content_area().pack_start(sc, True, True, 0)
        d.show_all()
        GLib.idle_add(lambda: tv.scroll_to_iter(tv.get_buffer().get_end_iter(), 0, False, 0, 1) and False)
        d.run()
        d.destroy()

    def _apagar(self, unidade):
        if not confirmar(self.janela, f"Apagar {unidade}?", "O serviço é parado, desativado e o arquivo é removido.",
                         sim="Apagar"):
            return
        ok, msg = apagar_servico(unidade, self.usuario)
        if not ok:
            aviso(self.janela, "Não deu certo", msg)
        self.recarregar()

    def _ligar_auto(self, arquivo, ligado):
        try:
            ligar_autostart(arquivo, ligado)
        except OSError as e:
            aviso(self.janela, "Não deu certo", str(e))

    def _apagar_auto(self, arquivo):
        if confirmar(self.janela, "Apagar do início automático?", arquivo, sim="Apagar"):
            apagar_autostart(arquivo)
            self.recarregar()

    def _novo(self):
        (self._novo_servico if self.modo_atual == "servicos" else self._novo_auto)()

    # ---- diálogos
    def _dialogo(self, titulo):
        d = Gtk.Dialog(title=titulo, transient_for=self.janela, modal=True)
        d.add_button("Cancelar", Gtk.ResponseType.CANCEL)
        d.add_button("Criar", Gtk.ResponseType.OK).get_style_context().add_class("suggested-action")
        grade = Gtk.Grid(column_spacing=10, row_spacing=8, margin=14)
        d.get_content_area().pack_start(grade, True, True, 0)
        return d, grade

    def _campo_comando(self, grade, linha):
        caixa = Gtk.Box(spacing=6)
        e = Gtk.Entry(hexpand=True, placeholder_text="/caminho/do/script.sh ou comando com argumentos")
        e.set_width_chars(46)
        b = Gtk.Button(label="Escolher…")

        def escolher(*_):
            fc = Gtk.FileChooserNative(title="Escolher o script ou programa", transient_for=self.janela,
                                       action=Gtk.FileChooserAction.OPEN)
            if fc.run() == Gtk.ResponseType.ACCEPT:
                e.set_text(shlex.quote(fc.get_filename()))
            fc.destroy()
        b.connect("clicked", escolher)
        caixa.pack_start(e, True, True, 0)
        caixa.pack_start(b, False, False, 0)
        grade.attach(Gtk.Label(label="Comando", xalign=1), 0, linha, 1, 1)
        grade.attach(caixa, 1, linha, 1, 1)
        return e

    def _novo_servico(self):
        d, g = self._dialogo("Novo serviço")
        nome = Gtk.Entry(placeholder_text="meu-servico")
        desc = Gtk.Entry(placeholder_text="O que ele faz")
        g.attach(Gtk.Label(label="Nome", xalign=1), 0, 0, 1, 1)
        g.attach(nome, 1, 0, 1, 1)
        g.attach(Gtk.Label(label="Descrição", xalign=1), 0, 1, 1, 1)
        g.attach(desc, 1, 1, 1, 1)
        cmd = self._campo_comando(g, 2)
        onde = Gtk.ComboBoxText()
        onde.append("usuario", "Do usuário — roda quando você entra, sem senha")
        onde.append("sistema", "Do sistema — roda no boot como root (pede a senha)")
        onde.set_active_id("usuario" if self.usuario else "sistema")
        g.attach(Gtk.Label(label="Tipo", xalign=1), 0, 3, 1, 1)
        g.attach(onde, 1, 3, 1, 1)
        ck_rein = Gtk.CheckButton(label="Reiniciar sozinho se falhar", active=True)
        ck_rede = Gtk.CheckButton(label="Esperar a internet antes de iniciar")
        ck_ligar = Gtk.CheckButton(label="Ativar e iniciar agora", active=True)
        for k, w in enumerate((ck_rein, ck_rede, ck_ligar)):
            g.attach(w, 1, 4 + k, 1, 1)
        d.show_all()
        while d.run() == Gtk.ResponseType.OK:
            usuario = onde.get_active_id() == "usuario"
            try:
                texto = texto_unidade(desc.get_text().strip(), cmd.get_text().strip(), ck_rein.get_active(),
                                      usuario, ck_rede.get_active())
                ok, msg = criar_servico(nome.get_text().strip(), texto, usuario, ck_ligar.get_active())
            except ValueError as e:
                ok, msg = False, str(e)
            if ok:
                self.lado["usuario" if usuario else "sistema"].set_active(True)
                break
            aviso(self.janela, "Não deu para criar", msg)
        d.destroy()
        self.recarregar()

    def _novo_auto(self):
        d, g = self._dialogo("Adicionar ao início automático")
        nome = Gtk.Entry(placeholder_text="Nome")
        g.attach(Gtk.Label(label="Nome", xalign=1), 0, 0, 1, 1)
        g.attach(nome, 1, 0, 1, 1)
        cmd = self._campo_comando(g, 1)
        atraso = Gtk.SpinButton.new_with_range(0, 600, 5)
        cx = Gtk.Box(spacing=6)
        cx.pack_start(atraso, False, False, 0)
        cx.pack_start(Gtk.Label(label="segundos depois de entrar"), False, False, 0)
        g.attach(Gtk.Label(label="Esperar", xalign=1), 0, 2, 1, 1)
        g.attach(cx, 1, 2, 1, 1)
        nota = Gtk.Label(label="Roda quando você entra na sessão, com o seu usuário (sem senha).", xalign=0)
        nota.set_ellipsize(Pango.EllipsizeMode.END)
        g.attach(nota, 1, 3, 1, 1)
        d.show_all()
        while d.run() == Gtk.ResponseType.OK:
            try:
                n = nome.get_text().strip() or os.path.basename(shlex.split(cmd.get_text() or "x")[0])
                criar_autostart(n, cmd.get_text().strip(), atraso.get_value_as_int())
                break
            except ValueError as e:
                aviso(self.janela, "Não deu para adicionar", str(e))
        d.destroy()
        self.recarregar()
