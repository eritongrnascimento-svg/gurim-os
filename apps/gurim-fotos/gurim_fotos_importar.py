"""Importar fotos e vídeos de câmera, celular (MTP/PTP pelo gvfs), cartão de memória ou pendrive para a pasta
Imagens, separados por data (Imagens/2026/2026-12-11). Nunca apaga nada do aparelho. Arquivo que já foi importado
(mesmo nome e tamanho no destino) é pulado; nome igual com tamanho diferente ganha "-1", "-2"…"""
import json
import os
import shutil
import subprocess
import threading
import time

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gio, GLib, Gtk, Pango  # noqa: E402

import gurim_fotos_nucleo as N  # noqa: E402

VIDEOS = {".mp4", ".mov", ".3gp", ".mkv", ".m4v", ".avi", ".mts", ".m2ts", ".webm"}
MIDIA = N.EXTENSOES | VIDEOS
PULAR = {"android", ".thumbnails", ".trashed", "cache", "$recycle.bin", "system volume information", "lost+found"}
REMOTOS = ("mtp", "gphoto2", "afc")
ATRIBUTOS = "standard::name,standard::type,standard::size,standard::is-hidden,time::modified"
DIAS = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]


def eh_midia(nome):
    return os.path.splitext(nome)[1].lower() in MIDIA


def eh_video(nome):
    return os.path.splitext(nome)[1].lower() in VIDEOS


# ====================================================================== de onde
def fontes():
    """Aparelhos que podem ter fotos: celulares e câmeras (montados ou não) e discos removíveis montados."""
    vm = Gio.VolumeMonitor.get()
    out, vistos = [], set()
    for m in vm.get_mounts():
        raiz = m.get_root()
        uri = raiz.get_uri()
        esquema = raiz.get_uri_scheme()
        d = m.get_drive()
        removivel = esquema in REMOTOS or bool(d and (d.is_removable() or d.is_media_removable())) or m.can_eject()
        if not removivel or m.is_shadowed():
            continue
        vistos.add(uri)
        out.append({"nome": m.get_name(), "uri": uri, "obj": m, "montado": True, "remoto": esquema in REMOTOS})
    for v in vm.get_volumes():
        if v.get_mount():
            continue
        ar = v.get_activation_root()
        d = v.get_drive()
        if ar and ar.get_uri_scheme() in REMOTOS:
            uri = ar.get_uri()
        elif d and (d.is_removable() or d.is_media_removable()) and v.can_mount():
            uri = None
        else:
            continue
        if uri in vistos:
            continue
        out.append({"nome": v.get_name(), "uri": uri, "obj": v, "montado": False, "remoto": bool(uri)})
    return out


# ====================================================================== o que tem lá
def _filhos(pasta, cancel=None):
    try:
        en = pasta.enumerate_children(ATRIBUTOS, Gio.FileQueryInfoFlags.NONE, cancel)
    except GLib.Error:
        return []
    out = []
    while True:
        try:
            info = en.next_file(cancel)
        except GLib.Error:
            break
        if info is None:
            break
        out.append(info)
    en.close(None)
    return out


def _dcims(raiz, cancel, prof=3):
    """Pastas DCIM até 3 níveis (celular: "Armazenamento interno/DCIM"). Também Pictures/Imagens do celular."""
    achadas = []
    for info in _filhos(raiz, cancel):
        if info.get_file_type() != Gio.FileType.DIRECTORY or info.get_is_hidden():
            continue
        nome = info.get_name()
        f = raiz.get_child(nome)
        if nome.upper() == "DCIM":
            achadas.append(f)
        elif prof > 1 and nome.lower() not in PULAR:
            achadas += _dcims(f, cancel, prof - 1)
    return achadas


def achar(raiz, cancel=None, progresso=None):
    """Lista de itens {uri, nome, tamanho, data (epoch), video} das fotos/vídeos do aparelho. Se houver DCIM,
    procura só nela (e na Pictures ao lado, onde ficam prints e fotos de apps); senão, no disco todo."""
    if isinstance(raiz, str):
        raiz = Gio.File.new_for_commandline_arg(raiz)
    alvos = _dcims(raiz, cancel)
    if alvos:
        extras = []
        for d in alvos:
            pai = d.get_parent()
            for n in ("Pictures", "Imagens"):
                p = pai.get_child(n) if pai else None
                if p and p.query_exists(cancel) and p.get_uri() not in [e.get_uri() for e in extras]:
                    extras.append(p)
        alvos += extras
    else:
        alvos = [raiz]
    itens = []

    def andar(pasta, prof):
        if prof > 10 or (cancel and cancel.is_cancelled()):
            return
        for info in _filhos(pasta, cancel):
            nome = info.get_name()
            if info.get_is_hidden() or nome.startswith(".") or nome.lower() in PULAR:
                continue
            f = pasta.get_child(nome)
            if info.get_file_type() == Gio.FileType.DIRECTORY:
                andar(f, prof + 1)
            elif eh_midia(nome):
                dt = info.get_modification_date_time()
                itens.append({"uri": f.get_uri(), "caminho": f.get_path(), "nome": nome, "tamanho": info.get_size(),
                              "data": dt.to_unix() if dt else 0, "video": eh_video(nome)})
                if progresso and len(itens) % 50 == 0:
                    progresso(len(itens))
    for a in alvos:
        andar(a, 0)
    _datas_exif(itens)
    itens.sort(key=lambda i: (i["data"], N.chave_natural(i["nome"])))
    return itens


def _datas_exif(itens):
    """Para arquivos locais (cartão, pendrive), a data de quando a foto foi tirada vale mais que a do arquivo."""
    locais = [i for i in itens if i["caminho"] and not i["video"]]
    if not locais or not shutil.which("exiftool"):
        return
    por_caminho = {i["caminho"]: i for i in locais}
    lista = list(por_caminho)
    for k in range(0, len(lista), 400):
        try:
            r = subprocess.run(["exiftool", "-j", "-q", "-fast2", "-d", "%s", "-DateTimeOriginal", "-CreateDate",
                                *lista[k:k + 400]], capture_output=True, text=True, timeout=120)
            dados = json.loads(r.stdout or "[]")
        except (OSError, ValueError, subprocess.TimeoutExpired):
            continue
        for d in dados:
            v = d.get("DateTimeOriginal") or d.get("CreateDate")
            i = por_caminho.get(d.get("SourceFile"))
            if i and isinstance(v, (int, str)) and str(v).isdigit() and int(v) > 0:
                i["data"] = int(v)


def pasta_de_imagens():
    return GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_PICTURES) or os.path.expanduser("~/Imagens")


def planejar(itens, base, por_data=True):
    """Para cada item: destino e se é novo. Já importado = mesmo nome e tamanho no destino."""
    usados = set()
    for i in itens:
        t = time.localtime(i["data"] or time.time())
        pasta = os.path.join(base, time.strftime("%Y", t), time.strftime("%Y-%m-%d", t)) if por_data else base
        destino = os.path.join(pasta, i["nome"])
        i["novo"] = True
        if os.path.exists(destino) and os.path.getsize(destino) == i["tamanho"]:
            i["novo"] = False
        else:
            raiz, ext = os.path.splitext(destino)
            k = 1
            while os.path.exists(destino) or destino in usados:
                if os.path.exists(destino) and os.path.getsize(destino) == i["tamanho"]:
                    i["novo"] = False
                    break
                destino = f"{raiz}-{k}{ext}"
                k += 1
        i["destino"] = destino
        usados.add(destino)
    return itens


def por_dia(itens):
    """[(“AAAA-MM-DD”, [itens])] do mais novo para o mais antigo."""
    dias = {}
    for i in itens:
        dias.setdefault(time.strftime("%Y-%m-%d", time.localtime(i["data"] or 0)), []).append(i)
    return sorted(dias.items(), reverse=True)


def dia_legivel(chave):
    t = time.strptime(chave, "%Y-%m-%d")
    return f"{DIAS[t.tm_wday]}, {time.strftime('%d/%m/%Y', t)}"


def copiar(itens, progresso=None, cancel=None):
    """Copia os itens novos. progresso(feitos, total, bytes_feitos, bytes_total, nome). Devolve (copiados, erros)."""
    novos = [i for i in itens if i.get("novo") and i.get("escolhido", True)]
    total_b = sum(i["tamanho"] for i in novos) or 1
    feitos_b, copiados, erros = 0, 0, []
    for n, i in enumerate(novos):
        if cancel and cancel.is_cancelled():
            break
        os.makedirs(os.path.dirname(i["destino"]), exist_ok=True)
        tmp = os.path.join(os.path.dirname(i["destino"]), f".gurim-importando-{os.getpid()}-{i['nome']}")
        origem, alvo = Gio.File.new_for_uri(i["uri"]), Gio.File.new_for_path(tmp)

        def cb(atual, _total, base=feitos_b, nome=i["nome"], n=n):
            if progresso:
                progresso(n, len(novos), base + atual, total_b, nome)
        try:
            origem.copy(alvo, Gio.FileCopyFlags.OVERWRITE, cancel, cb)
            if i["data"]:
                os.utime(tmp, (i["data"], i["data"]))
            os.replace(tmp, i["destino"])
            copiados += 1
        except (GLib.Error, OSError) as e:
            erros.append(f"{i['nome']}: {getattr(e, 'message', None) or e}")
            if os.path.exists(tmp):
                os.remove(tmp)
        feitos_b += i["tamanho"]
    if progresso:
        progresso(len(novos), len(novos), total_b, total_b, "")
    return copiados, erros


# ====================================================================== janela
def _classe(w, *nomes):
    for n in nomes:
        w.get_style_context().add_class(n)
    return w


def _rot(texto, *classes, **kw):
    return _classe(Gtk.Label(label=texto, xalign=kw.pop("xalign", 0), **kw), *classes)


class JanelaImportar(Gtk.ApplicationWindow):
    def __init__(self, app, css, caminho=None, abrir_pasta=None, destino=None):
        super().__init__(application=app, title="Importar fotos — Gurim Fotos")
        import gurim_aparencia as AP
        import gurim_motor as M
        self.set_default_size(900, 620)
        self.set_icon_name("gurim-fotos")
        _classe(self, "gf")
        M.aplicar(self, css)
        self.abrir_pasta = abrir_pasta
        self.itens = []
        self.cancel = None
        self.lista_fontes = []
        self.pedido = caminho

        barra = Gtk.HeaderBar(show_close_button=True, title="Importar fotos")
        barra.show_all()
        AP.preparar(self, barra, "gf", menus="motor")
        c = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin=18)
        AP.adicionar(self, c)

        c.pack_start(_rot("DE ONDE", "mono"), False, False, 0)
        linha = Gtk.Box(spacing=6)
        self.c_fonte = Gtk.ComboBoxText(hexpand=True)
        self.c_fonte.connect("changed", lambda *_: self._fonte_escolhida())
        b_atual = _classe(Gtk.Button(image=Gtk.Image.new_from_icon_name("view-refresh-symbolic", Gtk.IconSize.BUTTON),
                                     tooltip_text="Procurar aparelhos de novo"), "normal")
        b_atual.connect("clicked", lambda *_: self._listar_fontes())
        b_pasta = _classe(Gtk.Button(label="Outra pasta…"), "normal")
        b_pasta.connect("clicked", lambda *_: self._escolher_pasta())
        linha.pack_start(self.c_fonte, True, True, 0)
        linha.pack_start(b_atual, False, False, 0)
        linha.pack_start(b_pasta, False, False, 0)
        c.pack_start(linha, False, False, 0)
        st = Gtk.Box(spacing=8, margin_top=4)
        self.giro = Gtk.Spinner(no_show_all=True)
        self.l_estado = _rot("", "suave", wrap=True, max_width_chars=60)
        st.pack_start(self.giro, False, False, 0)
        st.pack_start(self.l_estado, True, True, 0)
        c.pack_start(st, False, False, 0)

        c.pack_start(_rot("O QUE IMPORTAR", "mono", margin_top=12), False, False, 0)
        rol = _classe(Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True), "tabela-caixa")
        self.dias = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        rol.add(self.dias)
        c.pack_start(rol, True, True, 0)

        c.pack_start(_rot("PARA ONDE", "mono", margin_top=12), False, False, 0)
        linha = Gtk.Box(spacing=8)
        self.b_destino = Gtk.FileChooserButton(title="Importar para", action=Gtk.FileChooserAction.SELECT_FOLDER)
        try:
            os.makedirs(destino or pasta_de_imagens(), exist_ok=True)
        except OSError:
            pass
        self.b_destino.set_filename(destino or pasta_de_imagens())
        self._destino = destino or pasta_de_imagens()
        self.b_destino.connect("file-set", lambda b: setattr(self, "_destino", b.get_filename() or self._destino))
        self.b_destino.connect("file-set", lambda *_: self._replanejar())
        linha.pack_start(self.b_destino, True, True, 0)
        c.pack_start(linha, False, False, 0)
        linha = Gtk.Box(spacing=8)
        self.k_data = Gtk.Switch(active=True, valign=Gtk.Align.CENTER)
        self.k_data.connect("notify::active", lambda *_: self._replanejar())
        linha.pack_start(self.k_data, False, False, 0)
        linha.pack_start(_rot("Separar em pastas por data (2026/2026-12-11)"), False, False, 0)
        c.pack_start(linha, False, False, 0)

        self.barra_prog = Gtk.ProgressBar(margin_top=10, show_text=False)
        self.barra_prog.set_no_show_all(True)
        c.pack_start(self.barra_prog, False, False, 0)
        rod = Gtk.Box(spacing=8, margin_top=10)
        self.l_fim = _rot("", "suave", ellipsize=Pango.EllipsizeMode.END)
        rod.pack_start(self.l_fim, True, True, 0)
        self.b_ver = _classe(Gtk.Button(label="Ver as fotos"), "normal")
        self.b_ver.connect("clicked", lambda *_: self._ver())
        self.b_ver.set_no_show_all(True)
        rod.pack_end(self.b_ver, False, False, 0)
        self.b_importar = _classe(Gtk.Button(label="Importar"), "primario")
        self.b_importar.connect("clicked", lambda *_: self._importar_ou_parar())
        rod.pack_end(self.b_importar, False, False, 0)
        c.pack_start(rod, False, False, 0)
        c.show_all()
        self.b_importar.set_sensitive(False)

        vm = Gio.VolumeMonitor.get()
        self._sinais = [vm.connect(s, lambda *_: GLib.timeout_add(600, self._listar_fontes_uma_vez))
                        for s in ("mount-added", "mount-removed", "volume-added", "volume-removed")]
        self.connect("destroy", lambda *_: [vm.disconnect(s) for s in self._sinais] and None)
        self._listar_fontes()

    # ---------------------------------------------------------------- fontes
    def _listar_fontes_uma_vez(self):
        if not (self.cancel and not self.cancel.is_cancelled() and self._copiando):
            self._listar_fontes()
        return False

    _copiando = False

    def _listar_fontes(self):
        atual = self.lista_fontes[self.c_fonte.get_active()]["uri"] if 0 <= self.c_fonte.get_active() < len(
            self.lista_fontes) else None
        self.lista_fontes = fontes()
        if self.pedido:   # veio pelo aviso de aparelho conectado (caminho do cartão/pendrive)
            uri = Gio.File.new_for_commandline_arg(self.pedido).get_uri()
            if not any(f["uri"] == uri for f in self.lista_fontes):
                self.lista_fontes.insert(0, {"nome": os.path.basename(self.pedido.rstrip("/")) or self.pedido,
                                             "uri": uri, "obj": None, "montado": True, "remoto": False})
            atual, self.pedido = uri, None
        self.c_fonte.remove_all()
        for f in self.lista_fontes:
            self.c_fonte.append_text(f["nome"] + ("" if f["montado"] else "  (conectar)"))
        if not self.lista_fontes:
            self._limpar_dias()
            self.l_estado.set_text("Nenhuma câmera, celular ou cartão encontrado. Conecte o aparelho e, no celular, "
                                   "escolha “Transferir arquivos” ou “PTP”.")
            return
        k = next((n for n, f in enumerate(self.lista_fontes) if f["uri"] == atual), 0)
        self.c_fonte.set_active(k)

    def _escolher_pasta(self):
        d = Gtk.FileChooserNative.new("Importar de", self, Gtk.FileChooserAction.SELECT_FOLDER, "Escolher", "Cancelar")
        if d.run() == Gtk.ResponseType.ACCEPT and d.get_filename():
            self.pedido = d.get_filename()
            self._listar_fontes()
        d.destroy()

    def _fonte_escolhida(self):
        k = self.c_fonte.get_active()
        if not (0 <= k < len(self.lista_fontes)):
            return
        f = self.lista_fontes[k]
        if f["montado"]:
            self._procurar(f["uri"])
            return
        self.l_estado.set_text(f"Conectando a {f['nome']}… (no celular, autorize o acesso se ele pedir)")
        self.giro.show(); self.giro.start()
        f["obj"].mount(Gio.MountMountFlags.NONE, Gtk.MountOperation(parent=self), None, self._montou, f)

    def _montou(self, vol, res, f):
        self.giro.stop(); self.giro.hide()
        try:
            vol.mount_finish(res)
        except GLib.Error as e:
            self.l_estado.set_text(f"Não deu para conectar: {e.message}")
            return
        m = vol.get_mount()
        if m:
            f.update(montado=True, uri=m.get_root().get_uri())
            self._procurar(f["uri"])

    # ---------------------------------------------------------------- procurar
    def _procurar(self, uri):
        if self.cancel:
            self.cancel.cancel()
        self.cancel = cancel = Gio.Cancellable()
        self._limpar_dias()
        self.giro.show(); self.giro.start()
        self.l_estado.set_text("Procurando fotos e vídeos…")
        self.b_importar.set_sensitive(False)

        def prog(n):
            GLib.idle_add(lambda: (self.l_estado.set_text(f"Procurando… {n} encontrados"), False)[1])

        def tarefa():
            itens = achar(uri, cancel, prog)
            if not cancel.is_cancelled():
                GLib.idle_add(lambda: (self._achou(itens), False)[1])
        threading.Thread(target=tarefa, daemon=True).start()

    def _achou(self, itens):
        self.giro.stop(); self.giro.hide()
        self.itens = itens
        self._replanejar()

    def _limpar_dias(self):
        for f in self.dias.get_children():
            f.destroy()

    def _replanejar(self):
        if not self.itens:
            self._limpar_dias()
            if self.itens is not None and not self.giro.get_property("active"):
                self.l_estado.set_text("Nenhuma foto ou vídeo neste aparelho.")
            self._atualizar_botao()
            return
        planejar(self.itens, self._destino, self.k_data.get_active())
        fotos = sum(1 for i in self.itens if not i["video"])
        videos = len(self.itens) - fotos
        novos = sum(1 for i in self.itens if i["novo"])
        self.l_estado.set_text(f"{fotos} foto(s) e {videos} vídeo(s); {novos} ainda não importado(s).")
        self._limpar_dias()
        for dia, lista in por_dia(self.itens):
            n_novos = sum(1 for i in lista if i["novo"])
            n_vid = sum(1 for i in lista if i["video"])
            partes = [f"{len(lista) - n_vid} foto(s)"] + ([f"{n_vid} vídeo(s)"] if n_vid else [])
            extra = "" if n_novos == len(lista) else (" · já importadas" if not n_novos else
                                                     f" · {len(lista) - n_novos} já importada(s)")
            k = Gtk.CheckButton(active=n_novos > 0, sensitive=n_novos > 0, margin=6)
            caixa = Gtk.Box(spacing=10)
            caixa.pack_start(_rot(dia_legivel(dia), "titulo"), False, False, 0)
            caixa.pack_start(_rot(", ".join(partes) + extra, "suave"), False, False, 0)
            k.add(caixa)
            for i in lista:
                i["escolhido"] = n_novos > 0
            k.connect("toggled", self._dia_marcado, lista)
            self.dias.add(k)
        self.dias.show_all()
        self._atualizar_botao()

    def _dia_marcado(self, k, lista):
        for i in lista:
            i["escolhido"] = k.get_active()
        self._atualizar_botao()

    def _atualizar_botao(self):
        n = sum(1 for i in self.itens if i.get("novo") and i.get("escolhido"))
        self.b_importar.set_label(f"Importar {n}" if n else "Importar")
        self.b_importar.set_sensitive(n > 0)

    # ---------------------------------------------------------------- copiar
    def _importar_ou_parar(self):
        if self._copiando:
            self.cancel.cancel()
            return
        self._copiando = True
        self.cancel = cancel = Gio.Cancellable()
        self.b_importar.set_label("Parar")
        self.barra_prog.show()
        self.b_ver.hide()
        self.dias.set_sensitive(False)

        def prog(feitos, total, b, bt, nome):
            GLib.idle_add(lambda: (self.barra_prog.set_fraction(min(1, b / bt)),
                                   self.l_fim.set_text(f"{feitos} de {total}  ·  {nome}" if nome else ""), False)[-1])

        def tarefa():
            copiados, erros = copiar(self.itens, prog, cancel)
            GLib.idle_add(lambda: (self._copiou(copiados, erros, cancel.is_cancelled()), False)[1])
        threading.Thread(target=tarefa, daemon=True).start()

    def _copiou(self, copiados, erros, parou):
        self._copiando = False
        self.dias.set_sensitive(True)
        self.barra_prog.hide()
        texto = f"{copiados} importado(s)" + (" (parado no meio)" if parou else "")
        if erros:
            texto += f"; {len(erros)} com erro: {erros[0]}"
        self.l_fim.set_text(texto + ". Nada foi apagado do aparelho.")
        self._ultima = max((i["destino"] for i in self.itens if i.get("novo") and i.get("escolhido")
                            and os.path.exists(i["destino"])), key=lambda c: os.path.getmtime(c), default=None)
        self.b_ver.set_visible(bool(self._ultima and self.abrir_pasta))
        self._replanejar()

    def _ver(self):
        if self._ultima and self.abrir_pasta:
            self.abrir_pasta(self._ultima)
