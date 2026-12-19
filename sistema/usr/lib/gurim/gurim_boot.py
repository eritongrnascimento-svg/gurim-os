"""Gurim Segurança: página "Boot" — entradas de boot gravadas na placa-mãe (UEFI).

Mostra todas as entradas (as do Gurim, de outros sistemas, pendrives, as da própria placa), diz quais
valem (partição e arquivo de boot conferidos), quais não levam a lugar nenhum (sistema apagado, disco
trocado, pendrive fora) e quais repetem outra, e deixa apagar só essas, nunca a entrada com que o PC
ligou agora. Cada limpeza guarda uma cópia e pode ser desfeita.

Lê pelo gurim-seguranca-boot-ler (pkexec sem senha na sessão ativa) e apaga/restaura pelo
gurim-seguranca-boot (pkexec com senha)."""
import json
import subprocess
import threading

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk, Pango  # noqa: E402

LER = "/usr/libexec/gurim-seguranca-boot-ler"
MUDAR = "/usr/libexec/gurim-seguranca-boot"
SELOS = {"atual": "EM USO", "valida": "VÁLIDA", "invalida": "INVÁLIDA", "duplicada": "REPETIDA",
         "firmware": "DA PLACA"}
TIPOS = {"disco": "Sistema no disco", "removivel": "Pendrive ou disco externo", "legado": "Modo legado (CSM)",
         "firmware": "Ferramenta da placa-mãe", "rede": "Boot pela rede", "orfa": "Sem disco",
         "desconhecido": "Entrada da placa-mãe"}
ORDEM = {"atual": 0, "valida": 1, "firmware": 2, "duplicada": 3, "invalida": 4}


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


class PaginaBoot(Gtk.Box):
    def __init__(self, janela, dados=None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        self.janela = janela
        self.dados_fixos = dados
        self.d = None
        self.rodando = False
        self.marcadas = set()
        self.pack_start(rotulo("BOOT", "gs-rotulo"), False, False, 0)
        self.pack_start(rotulo("Entradas de boot", "gs-titulo"), False, False, 0)
        self.pack_start(rotulo("Cada sistema instalado deixa uma entrada gravada na placa-mãe (o menu de boot da "
                               "BIOS). Quando o sistema é apagado ou o disco é trocado, a entrada fica para trás. "
                               "Aqui você vê quais ainda levam a algum lugar e limpa as que não levam.", "gs-sub"),
                       False, False, 0)
        self.corpo = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        self.pack_start(self.corpo, False, False, 0)
        self.corpo.pack_start(rotulo("Lendo as entradas de boot…", "gs-sub"), False, False, 0)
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
        if "erro" in d:
            self.corpo.pack_start(card(rotulo("Não deu para ler as entradas de boot: " + d["erro"], "gs-sub"),
                                       botao("Ler de novo", "gs-secundario", self.ler)), False, False, 0)
        elif not d.get("uefi"):
            self.corpo.pack_start(card(rotulo("<b>Modo legado (BIOS)</b>", markup=True),
                                       rotulo("Este computador ligou no modo antigo da BIOS: não há entradas UEFI "
                                              "gravadas na placa-mãe para conferir.", "gs-sub")), False, False, 0)
        else:
            entradas = d["entradas"]
            self.marcadas = {e["num"] for e in entradas if e["pode_apagar"]} & (self.marcadas or
                                                                               {e["num"] for e in entradas})
            self.corpo.pack_start(self._card_resumo(), False, False, 0)
            self.corpo.pack_start(self._card_lista(), False, False, 0)
        self.corpo.show_all()
        return False

    def _card_resumo(self):
        e = self.d["entradas"]
        validas = sum(x["situacao"] in ("atual", "valida") for x in e)
        lixo = [x for x in e if x["pode_apagar"]]
        topo = Gtk.Box(spacing=12)
        textos = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        if lixo:
            titulo = f"<b>{len(lixo)} entrada{'s' if len(lixo) > 1 else ''} para limpar</b>"
            sub = (f"{len(e)} entradas gravadas: {validas} válida{'s' if validas != 1 else ''}, "
                   f"{len(lixo)} que não leva{'m' if len(lixo) > 1 else ''} a lugar nenhum ou repete{'m' if len(lixo) > 1 else ''} outra.")
        else:
            titulo = "<b>Tudo limpo</b>"
            sub = f"{len(e)} entradas gravadas, nenhuma sobrando."
        textos.pack_start(rotulo(titulo, markup=True), False, False, 0)
        textos.pack_start(rotulo(sub, "gs-sub"), False, False, 0)
        topo.pack_start(textos, True, True, 0)
        botoes = Gtk.Box(spacing=8, valign=Gtk.Align.CENTER)
        botoes.pack_start(botao("Ler de novo", "gs-secundario", self.ler), False, False, 0)
        if lixo:
            self.b_apagar = botao("", "gs-primario", self.apagar_marcadas)
            self._texto_apagar()
            botoes.pack_start(self.b_apagar, False, False, 0)
        topo.pack_end(botoes, False, False, 0)
        extras = [topo]
        atual = next((x for x in e if x["situacao"] == "atual"), None)
        if atual:
            extras.append(rotulo(f"Ligou agora por: <b>{GLib.markup_escape_text(atual['nome'])}</b> "
                                 f"(Boot{atual['num']}). Esta nunca é apagada.", "gs-sub", markup=True))
        if self.d.get("ordem_orfa"):
            n = len(self.d["ordem_orfa"])
            extras.append(rotulo(f"A ordem de boot ainda cita {n} número{'s' if n > 1 else ''} sem entrada "
                                 f"({', '.join(self.d['ordem_orfa'])}): sai{'em' if n > 1 else ''} na próxima limpeza.",
                                 "gs-sub"))
        rodape = Gtk.Box(spacing=8)
        rodape.pack_start(rotulo("Antes de apagar, o Gurim guarda uma cópia das entradas. Pendrives e a própria "
                                 "placa recriam as suas quando precisam.", "gs-sub"), True, True, 0)
        desfazer = botao("Desfazer última limpeza", "gs-secundario", self.restaurar)
        desfazer.set_valign(Gtk.Align.CENTER)
        rodape.pack_end(desfazer, False, False, 0)
        extras.append(rodape)
        return card(*extras)

    def _texto_apagar(self):
        n = len(self.marcadas)
        self.b_apagar.set_label(f"Apagar {n} selecionada{'s' if n != 1 else ''}" if n else "Nada selecionado")
        self.b_apagar.set_sensitive(n > 0 and not self.rodando)

    def _card_lista(self):
        e = sorted(self.d["entradas"], key=lambda x: (ORDEM.get(x["situacao"], 9), self._posicao(x["num"]), x["num"]))
        filhos = [rotulo(f"<b>Entradas</b>  <small>{len(e)}</small>", markup=True)]
        for x in e:
            filhos.append(self._linha(x))
        return card(*filhos)

    def _posicao(self, num):
        try:
            return self.d["ordem"].index(num)
        except ValueError:
            return 999

    def _linha(self, x):
        linha = Gtk.Box(spacing=12)
        linha.get_style_context().add_class("gs-boot-linha")
        if x["pode_apagar"]:
            marca = Gtk.CheckButton(active=x["num"] in self.marcadas, valign=Gtk.Align.CENTER)
            marca.set_tooltip_text("Marcar para apagar")
            marca.connect("toggled", self._marcar, x["num"])
            linha.pack_start(marca, False, False, 0)
        else:
            vaga = Gtk.CheckButton(valign=Gtk.Align.CENTER, sensitive=False, opacity=0)   # alinha os selos
            linha.pack_start(vaga, False, False, 0)
        selo = rotulo(SELOS.get(x["situacao"], x["situacao"].upper()), "gs-selo boot-" + x["situacao"], wrap=False,
                      xalign=0.5)
        selo.set_valign(Gtk.Align.START)
        selo.set_size_request(86, -1)
        linha.pack_start(selo, False, False, 0)
        t = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        pos = self._posicao(x["num"])
        info = [f"Boot{x['num']}", TIPOS.get(x["tipo"], "")]
        info.append(f"{pos + 1}º na ordem" if pos < 999 else "fora da ordem")
        if not x["ativa"]:
            info.append("desativada")
        t.pack_start(rotulo(f"<b>{GLib.markup_escape_text(x['nome'] or '(sem nome)')}</b>  "
                            f"<small>{GLib.markup_escape_text(' · '.join(i for i in info if i))}</small>",
                            markup=True), False, False, 0)
        t.pack_start(rotulo(x["motivo"], "gs-sub"), False, False, 0)
        onde = " · ".join(i for i in (x.get("disco", ""), x.get("arquivo", "")) if i)
        if onde:
            t.pack_start(rotulo(onde, "gs-mono"), False, False, 0)
        linha.pack_start(t, True, True, 0)
        if x["pode_apagar"]:
            b = Gtk.Button.new_from_icon_name("user-trash-symbolic", Gtk.IconSize.BUTTON)
            b.set_valign(Gtk.Align.CENTER)
            b.set_tooltip_text("Apagar só esta entrada")
            b.get_style_context().add_class("gs-secundario")
            b.connect("clicked", lambda *_, n=x["num"]: self.confirmar_apagar([n]))
            linha.pack_end(b, False, False, 0)
        return linha

    def _marcar(self, chk, num):
        (self.marcadas.add if chk.get_active() else self.marcadas.discard)(num)
        self._texto_apagar()

    # ------------------------------------------------------------ mudanças
    def apagar_marcadas(self):
        self.confirmar_apagar(sorted(self.marcadas))

    def confirmar_apagar(self, nums):
        por_num = {x["num"]: x for x in self.d["entradas"]}
        nomes = "\n".join(f"• {por_num[n]['nome'] or '(sem nome)'} (Boot{n})" for n in nums if n in por_num)
        d = Gtk.MessageDialog(transient_for=self.get_toplevel(), modal=True, message_type=Gtk.MessageType.WARNING,
                              buttons=Gtk.ButtonsType.NONE,
                              text=f"Apagar {len(nums)} entrada{'s' if len(nums) > 1 else ''} de boot?")
        d.format_secondary_text(f"{nomes}\n\nSaem do menu de boot da placa-mãe. Nenhum arquivo do disco é "
                                "apagado, e uma cópia fica guardada para desfazer.")
        d.add_buttons("Cancelar", Gtk.ResponseType.CANCEL, "Apagar", Gtk.ResponseType.OK)
        ok = d.run() == Gtk.ResponseType.OK
        d.destroy()
        if ok:
            self.mudar(["apagar", *nums], lambda r: f"{len(r.get('apagadas', []))} entrada(s) apagada(s). "
                                                    f"Cópia em {r.get('copia', '')}.")

    def restaurar(self):
        self.mudar(["restaurar"], lambda r: (f"{len(r['restauradas'])} entrada(s) de volta." if r.get("restauradas")
                                             else "As entradas da última limpeza já estão de volta."))

    def mudar(self, args, sucesso):
        if self.rodando:
            return
        self.rodando = True
        if hasattr(self, "b_apagar"):
            self._texto_apagar()

        def tarefa():
            try:
                r = subprocess.run(["pkexec", MUDAR, *args], capture_output=True, text=True, timeout=120)
                c, out, err = r.returncode, r.stdout, r.stderr
            except (OSError, subprocess.TimeoutExpired) as e:
                c, out, err = 1, "", str(e)
            GLib.idle_add(fim, c, out, err)

        def fim(c, out, err):
            self.rodando = False
            if c in (126, 127):
                self.janela.aviso("A senha não foi confirmada.")
            elif c:
                self.janela.aviso("Não deu certo:\n" + (err.strip().removeprefix("erro: ") or out)[-800:])
            else:
                try:
                    self.janela.aviso(sucesso(json.loads(out)))
                except ValueError:
                    self.janela.aviso("Pronto.")
            self.marcadas = set()
            self.ler()
            return False
        threading.Thread(target=tarefa, daemon=True).start()
