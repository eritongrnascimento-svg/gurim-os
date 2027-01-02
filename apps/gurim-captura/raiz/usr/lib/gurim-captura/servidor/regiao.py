"""Véu em cima da tela para marcar um retângulo, esperar um clique ou escolher o modo.

Roda num processo à parte (`python -m servidor.regiao retangulo|clique|escolha [texto]`).
Imprime "x y largura altura", "copiar|texto|salvar|exportar ...", "gravar ...", "ok" ou "cancel".
Os botões são desenhados na própria janela: um widget filho deixava o véu invisível no Wayland.
"""
from __future__ import annotations

import fcntl
import sys

from . import desenho as D
from . import icones as ICONES
from . import marcas as MARCAS
from .atalhos import ajuste_selecao, canto_lupa, comando_interno, confirma, recorte_lupa

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GtkLayerShell", "0.1")
from gi.repository import Gdk, Gtk, GtkLayerShell  # noqa: E402

ALCA = 12

def caixa_de(rect: tuple) -> tuple[float, float, float, float]:
    x0, y0, x1, y1 = rect
    return min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)


def alca_sob(x: float, y: float, rect: tuple, raio: int = ALCA) -> str | None:
    xa, ya, xb, yb = caixa_de(rect)
    pontos = {"nw": (xa, ya), "ne": (xb, ya), "sw": (xa, yb), "se": (xb, yb)}
    for nome, (px, py) in pontos.items():
        if abs(x - px) <= raio and abs(y - py) <= raio:
            return nome
    meio_x, meio_y = (xa + xb) / 2, (ya + yb) / 2
    if abs(y - ya) <= raio and abs(x - meio_x) <= 18:
        return "n"
    if abs(y - yb) <= raio and abs(x - meio_x) <= 18:
        return "s"
    if abs(x - xa) <= raio and abs(y - meio_y) <= 18:
        return "w"
    if abs(x - xb) <= raio and abs(y - meio_y) <= 18:
        return "e"
    return None


def canto_oposto(nome: str, rect: tuple) -> tuple[float, float]:
    xa, ya, xb, yb = caixa_de(rect)
    return {"nw": (xb, yb), "ne": (xa, yb), "sw": (xb, ya), "se": (xa, ya)}[nome]


def deslocar(rect, dx, dy, largura, altura):
    """Desloca a seleção inteira sem redimensionar nem ultrapassar a tela."""
    xa, ya, xb, yb = caixa_de(rect)
    dx = max(-xa, min(round(dx), largura - xb))
    dy = max(-ya, min(round(dy), altura - yb))
    return xa + dx, ya + dy, xb + dx, yb + dy


def mover_canto(fixo: tuple[float, float], x: float, y: float, limite_w: int, limite_h: int) -> tuple[int, int, int, int]:
    """O canto oposto fica parado. O outro segue o ponteiro, com pelo menos 8 px."""
    fx, fy = fixo
    nx = min(max(x, 0), limite_w)
    ny = min(max(y, 0), limite_h)
    if abs(nx - fx) < 8:
        nx = min(max(fx + 8 if nx >= fx else fx - 8, 0), limite_w)
    if abs(ny - fy) < 8:
        ny = min(max(fy + 8 if ny >= fy else fy - 8, 0), limite_h)
    xa, xb = sorted((int(fx), int(nx)))
    ya, yb = sorted((int(fy), int(ny)))
    return xa, ya, xb, yb


def mover_lado(nome: str, caixa: tuple, x: float, y: float, limite_w: int, limite_h: int) -> tuple[int, int, int, int]:
    """Uma borda segue o ponteiro. As outras três ficam como estavam no clique."""
    xa, ya, xb, yb = (int(v) for v in caixa)
    nx = int(min(max(x, 0), limite_w))
    ny = int(min(max(y, 0), limite_h))
    if nome == "n":
        ya = min(ny, yb - 8)
    elif nome == "s":
        yb = max(ny, ya + 8)
    elif nome == "w":
        xa = min(nx, xb - 8)
    else:
        xb = max(nx, xa + 8)
    return xa, ya, xb, yb


MODOS = (
    ("modo", "retangulo", "Seleção"),
    ("modo", "texto", "Copiar texto"),
    ("modo", "tela", "Tela inteira"),
    ("modo", "janela", "Janela atual"),
    ("modo", "cursor", "Sob o cursor"),
    ("gravar", "area", "Gravar seleção"),
    ("gravar", "tela", "Gravar tela"),
    ("gravar", "janela", "Gravar janela"),
    ("gravar", "webcam", "Gravar webcam"),
    ("opcao", "atraso", "Atraso"),
    ("opcao", "ajustes", "Ajustes"),
    ("opcao", "sobre", "Sobre"),
    ("sair", "cancelar", "Cancelar"),
)
FERRAMENTAS_BARRA = (
    ("ferramenta", "selecao", "Mover"),
    ("ferramenta", "seta", "Seta"),
    ("ferramenta", "linha", "Linha"),
    ("ferramenta", "retangulo", "Caixa"),
    ("ferramenta", "circulo", "Elipse"),
    ("ferramenta", "caneta", "Caneta"),
    ("ferramenta", "marca", "Marca-texto"),
    ("ferramenta", "realce", "Realce"),
    ("ferramenta", "borrar", "Borrar"),
    ("ferramenta", "texto", "Escrever"),
    ("ferramenta", "numero", "Números"),
)
DESTINOS = (
    ("destino", "copiar", "Copiar"),
    ("destino", "texto", "Copiar texto"),
    ("destino", "salvar", "Salvar"),
    ("destino", "salvar_como", "Salvar como…"),
    ("destino", "editar", "Editar"),
    ("destino", "compartilhar", "Compartilhar"),
    ("destino", "imprimir", "Imprimir"),
    ("destino", "exportar", "Abrir com…"),
)
VERBOS_FOTO = ("copiar", "texto", "salvar", "salvar_como", "editar", "exportar", "compartilhar", "imprimir")
BOTOES = MODOS + DESTINOS
ATRASOS = (0, 3, 5, 10)
SEMPRE_COM_NOME = (("modo", "retangulo"), ("modo", "texto"))   # em tela pequena o resto fica só com o ícone
_ICONE_MODO = {("modo", "texto"): "ler", ("destino", "texto"): "ler", ("modo", "retangulo"): "retangulo_modo", ("modo", "tela"): "tela", ("modo", "janela"): "janela",
               ("modo", "cursor"): "cursor", ("gravar", "area"): "gravar", ("gravar", "tela"): "gravar",
               ("gravar", "janela"): "gravar", ("gravar", "webcam"): "webcam", ("opcao", "atraso"): "atraso", ("opcao", "ajustes"): "ajustes",
               ("opcao", "sobre"): "sobre", ("sair", "cancelar"): "cancelar"}


def icone_de(grupo: str, codigo: str) -> str | None:
    """Nome do ícone de um botão da barra (ou None, para botão só de texto)."""
    if (grupo, codigo) in _ICONE_MODO:
        return _ICONE_MODO[(grupo, codigo)]
    if grupo in ("ferramenta", "destino", "historico"):
        return codigo
    if grupo in ("esp", "tam") and codigo in ("menos", "mais"):
        return codigo
    if grupo == "efeito":
        return "efeito"
    if grupo == "fonte":
        return "fonte"
    if grupo == "modo_borrar":
        return None
    return None


def linha_de_estilo(estado: dict) -> tuple:
    """Segunda linha da barra: cores, espessura, efeito e o que a ferramenta pede (fonte, borrar)."""
    itens = [("cor", str(i), "") for i in range(len(D.CORES))]
    f = estado.get("ferramenta")
    if f == "texto":
        itens += [("fonte", "fonte", ""), ("tam", "menos", ""), ("tam", "valor", ""), ("tam", "mais", "")]
    else:
        itens += [("esp", "menos", ""), ("esp", "valor", ""), ("esp", "mais", "")]
    if f == "borrar":
        itens += [("modo_borrar", m, r) for m, r in D.MODOS_BORRAR]
    elif f not in ("marca", "realce"):
        itens += [("efeito", "efeito", "")]
    itens += [("historico", "desfazer", "Desfazer"), ("historico", "refazer", "Refazer")]
    return tuple(itens)


def bate(r, x: float, y: float, w: float, h: float, folga: float = 10) -> bool:
    """O retângulo r = (xa, ya, xb, yb) encosta na caixa (x, y, w, h)?"""
    if not r:
        return False
    xa, ya, xb, yb = caixa_de(r)
    return not (xb < x - folga or xa > x + w + folga or yb < y - folga or ya > y + h + folga)


def lugar_da_barra(regiao, largura_tela: int, altura_tela: int, w: float, h: float, evitar=None,
                   margem: int = 14) -> tuple[float, float]:
    """Onde pôr a barra de marcação: embaixo da seleção, em cima, ou por dentro, sem cobrir a outra barra."""
    xa, ya, xb, yb = caixa_de(regiao)
    x = min(max((xa + xb) / 2 - w / 2, margem), max(margem, largura_tela - w - margem))
    for y in (yb + 12, ya - 12 - h, yb - 12 - h, ya + 12):
        if y < margem or y + h > altura_tela - margem:
            continue
        if evitar and bate((evitar[0], evitar[1], evitar[0] + evitar[2], evitar[1] + evitar[3]), x, y, w, h, 6):
            continue
        return x, y
    return x, max(margem, altura_tela - h - margem)


def main() -> int:
    modo = sys.argv[1] if len(sys.argv) > 1 else "retangulo"
    inicial = "texto" if modo == "escolha" and sys.argv[2:3] == ["texto"] else "retangulo"
    estilo = D.estilo_ler()
    estado: dict = {"texto": "cancel", "modo": inicial, "alvo": None, "ferramenta": "selecao",
                    "cor": list(estilo["cor"]), "esp": estilo["esp"], "efeito": estilo["efeito"],
                    "fonte": estilo["fonte"], "tam": estilo["tam"], "modo_borrar": estilo["modo"],
                    "atraso": 0, "marcas": [], "refazer": [], "traco": None, "editando": None}
    veus: list = []

    class Veu(Gtk.Window):
        def __init__(self, monitor):
            super().__init__(type=Gtk.WindowType.TOPLEVEL)
            self.set_decorated(False)
            self.set_app_paintable(True)
            self.set_accept_focus(True)
            self.set_can_focus(True)
            visual = self.get_screen().get_rgba_visual()
            if visual is not None:
                self.set_visual(visual)
            GtkLayerShell.init_for_window(self)
            GtkLayerShell.set_layer(self, GtkLayerShell.Layer.OVERLAY)
            GtkLayerShell.set_monitor(self, monitor)
            GtkLayerShell.set_namespace(self, "gurim-captura")
            for borda in (GtkLayerShell.Edge.TOP, GtkLayerShell.Edge.RIGHT,
                          GtkLayerShell.Edge.BOTTOM, GtkLayerShell.Edge.LEFT):
                GtkLayerShell.set_anchor(self, borda, True)
            GtkLayerShell.set_exclusive_zone(self, -1)
            GtkLayerShell.set_keyboard_mode(self, GtkLayerShell.KeyboardMode.ON_DEMAND)
            geo = monitor.get_geometry()
            self.ox, self.oy = geo.x, geo.y
            self.largura, self.altura = geo.width, geo.height
            self.set_size_request(self.largura, self.altura)
            self.deslocamento = None
            self.arrasta = False
            self.alca: str | None = None
            self.caixa = None
            self.lupa = False
            self.px = self.py = 0.0
            self.x0 = self.y0 = self.x1 = self.y1 = 0.0
            self.botoes: list[tuple] = []
            self.paineis: list[tuple] = []
            self._borroes: dict = {}
            self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK
                            | Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.KEY_PRESS_MASK
                            | Gdk.EventMask.KEY_RELEASE_MASK | Gdk.EventMask.SCROLL_MASK
                            | Gdk.EventMask.SMOOTH_SCROLL_MASK)
            self.connect("scroll-event", self.rolar)
            self.pintor = None
            self.connect("draw", self.desenhar)
            self.connect("button-press-event", self.pressiona)
            self.connect("motion-notify-event", self.move)
            self.connect("button-release-event", self.solta)
            self.connect("key-press-event", self.tecla)
            self.connect("key-release-event", self.solta_tecla)
            veus.append(self)

        def _propagar(self) -> None:
            for veu in veus:
                veu.queue_draw()

        def _fechar(self, texto: str) -> None:
            self._encerrar_texto()
            partes = texto.split()
            D.estilo_gravar({"cor": estado["cor"], "esp": estado["esp"], "efeito": estado["efeito"],
                             "fonte": estado["fonte"], "tam": estado["tam"], "modo": estado["modo_borrar"]})
            if partes and partes[0] in VERBOS_FOTO:
                if estado["marcas"] and partes[1:2] and partes[1] in ("area", "tela"):
                    MARCAS.gravar(estado["marcas"])
                    texto += " marcas=1"
            if partes and partes[0] != "cancel" and estado["atraso"]:
                texto += f" atraso={estado['atraso']}"
            estado["texto"] = texto
            Gtk.main_quit()

        def _encerrar_texto(self) -> None:
            ed = estado.get("editando")
            estado["editando"] = None
            if ed is not None and ed.get("texto", "").strip():
                estado["marcas"].append(ed)
                estado["refazer"].clear()

        def _regiao_marcavel(self):
            """A seleção (ou a tela inteira) em que dá para marcar; None em janela e sob o cursor."""
            alvo = self._alvo_pronto()
            if not (alvo.startswith("area ") or alvo.startswith("tela ")) or self.arrasta:
                return None
            return self._retangulo()

        def _sobre(self) -> None:
            for veu in veus:
                veu.hide()
            try:
                import gurim_janela_web as JW
                try:
                    from .janela import NOME, VERSAO
                except Exception:
                    NOME, VERSAO = "Gurim Captura", ""
                pai = Gtk.Window()
                JW.M.aplicar(pai, JW.CSS.format(c="gcaptura"))
                JW.sobre(pai, {
                    "nome": NOME, "icone": "gurim-captura", "versao": VERSAO, "classe": "gcaptura",
                    "resumo": "Foto e vídeo da tela em JPEG, PNG e MP4, com marcação ao vivo e cópia direta.",
                    "creditos": [("Desenvolvedor principal", "Aryeh Yilut (Marcelo)"),
                                 ("Cooperação e revisão", "Ériton Nascimento")],
                    "licenca": "Feito para o Gurim OS",
                })
                pai.destroy()
            except Exception:
                pass
            finally:
                for veu in veus:
                    veu.show_all()
            self._propagar()

        def _alvo_pronto(self) -> str:
            return estado["alvo"] or ""

        def _clique_botao(self, grupo: str, codigo: str) -> None:
            if grupo == "sair":
                self._fechar("cancel")
                return
            if grupo == "ferramenta":
                self._encerrar_texto()
                estado["ferramenta"] = codigo
                self._propagar()
                return
            if grupo in ("cor", "esp", "tam", "efeito", "fonte", "modo_borrar"):
                self._mudar_estilo(grupo, codigo)
                return
            if grupo == "historico":
                self._historico(codigo)
                return
            if grupo == "opcao":
                if codigo == "atraso":
                    i = ATRASOS.index(estado["atraso"]) if estado["atraso"] in ATRASOS else 0
                    estado["atraso"] = ATRASOS[(i + 1) % len(ATRASOS)]
                    self._propagar()
                elif codigo == "sobre":
                    self._sobre()
                else:
                    self._comando("ajustes")
                return
            if grupo == "modo" and codigo == "texto":
                self._encerrar_texto()
                if self._alvo_pronto():   # já há uma área: lê na hora
                    self._fechar(f"texto {self._alvo_pronto()}")
                    return
                estado["ferramenta"] = "selecao"
            if grupo == "modo":
                estado["modo"] = codigo
                if codigo == "janela":
                    estado["alvo"] = "janela"
                elif codigo == "cursor":
                    estado["alvo"] = "cursor"
                elif codigo == "tela":
                    estado["alvo"] = f"tela {self.ox} {self.oy} {self.largura} {self.altura}"
                else:
                    estado["alvo"] = None
                self._propagar()
                return
            if grupo == "destino":
                if not self._alvo_pronto():
                    return
                self._fechar(f"{codigo} {self._alvo_pronto()}")
                return
            if codigo == "area":
                alvo = self._alvo_pronto()
                if not alvo.startswith("area "):
                    return
                self._fechar("gravar " + alvo)
                return
            self._fechar(f"gravar {codigo}")

        def _mudar_estilo(self, grupo: str, codigo: str, passo: int = 0) -> None:
            if grupo == "cor":
                estado["cor"] = list(D.CORES[int(codigo)])
            elif grupo in ("esp", "tam"):
                passo = passo or (-1 if codigo == "menos" else 1 if codigo == "mais" else 0)
                if grupo == "esp":
                    estado["esp"] = min(D.ESPESSURA_MAX, max(D.ESPESSURA_MIN, estado["esp"] + passo))
                else:
                    salto = 2 if estado["tam"] < 40 else 4
                    estado["tam"] = min(D.TEXTO_MAX, max(D.TEXTO_MIN, estado["tam"] + passo * salto))
            elif grupo == "efeito":
                nomes = [e for e, _r in D.EFEITOS]
                estado["efeito"] = nomes[(nomes.index(estado["efeito"]) + 1) % len(nomes)] \
                    if estado["efeito"] in nomes else nomes[0]
            elif grupo == "fonte":
                fontes = D.fontes()
                estado["fonte"] = fontes[(fontes.index(estado["fonte"]) + 1) % len(fontes)] \
                    if estado["fonte"] in fontes else fontes[0]
            elif grupo == "modo_borrar":
                estado["modo_borrar"] = codigo
            ed = estado.get("editando")
            if ed is not None:   # o texto sendo digitado acompanha a escolha
                ed.update(cor=list(estado["cor"]), efeito=estado["efeito"], fonte=estado["fonte"], tam=estado["tam"])
            self._propagar()

        def rolar(self, _w, ev):
            """Rodinha sobre a espessura ou o tamanho: muda de 1 em 1."""
            direcao = {Gdk.ScrollDirection.UP: 1, Gdk.ScrollDirection.DOWN: -1}.get(ev.direction, 0)
            if not direcao:
                ok, _dx, dy = ev.get_scroll_deltas()
                direcao = -1 if ok and dy > 0 else 1 if ok and dy < 0 else 0
            for x, y, w, h, grupo, _codigo in self.botoes:
                if grupo in ("esp", "tam") and x - 30 <= ev.x <= x + w + 30 and y <= ev.y <= y + h and direcao:
                    self._mudar_estilo(grupo, "valor", direcao)
                    return True
            return False

        def _historico(self, codigo: str) -> None:
            self._encerrar_texto()
            de, para = ("marcas", "refazer") if codigo == "desfazer" else ("refazer", "marcas")
            if estado[de]:
                estado[para].append(estado[de].pop())
            self._propagar()

        def _botao_ligado(self, grupo: str, codigo: str) -> bool:
            alvo = self._alvo_pronto()
            if grupo == "sair":
                return True
            if grupo == "historico":
                return bool(estado["marcas"] if codigo == "desfazer" else estado["refazer"])
            if grupo == "destino":
                return bool(alvo)
            if grupo == "gravar" and codigo == "area":
                return alvo.startswith("area ")
            return True

        def _guardar_caixa(self, caixa) -> None:
            xa, ya, xb, yb = (int(v) for v in caixa)
            self.caixa = (xa, ya, xb, yb)
            self.arrasta = False
            estado["modo"] = "retangulo"
            estado["alvo"] = f"area {self.ox + xa} {self.oy + ya} {xb - xa} {yb - ya}"
            self._propagar()

        def _confirmar(self) -> None:
            if self.arrasta:
                xa, xb = sorted((int(self.x0), int(self.x1)))
                ya, yb = sorted((int(self.y0), int(self.y1)))
                if xb - xa >= 4 and yb - ya >= 4:
                    self._guardar_caixa((xa, ya, xb, yb))
            caixa = self.caixa or self._area_salva()
            if modo == "retangulo":
                if not caixa:
                    return
                xa, ya, xb, yb = (int(v) for v in caixa)
                self._fechar(f"{self.ox + xa} {self.oy + ya} {xb - xa} {yb - ya}")
                return
            alvo = self._alvo_pronto()
            if alvo:
                self._fechar(f"copiar {alvo}")

        def _marcou(self, caixa) -> None:
            """Fim do arrasto. No modo de texto, soltar o mouse já lê e copia."""
            lendo = estado["modo"] == "texto"
            self._guardar_caixa(caixa)
            if lendo:
                self._fechar(f"texto {estado['alvo']}")

        def _comando(self, nome: str) -> None:
            if nome == "sair":
                self._fechar("cancel")
                return
            if nome == "nova":
                estado["marcas"].clear()
                estado["refazer"].clear()
                estado["editando"] = None
                self.caixa = None
                self.arrasta = False
                self.alca = None
                estado["alvo"] = None
                estado["modo"] = "retangulo"
                self._propagar()
                return
            if nome == "ajustes":
                for veu in veus:
                    veu.hide()
                try:
                    from .ajustes_ui import mostrar
                    mostrar(None)
                finally:
                    for veu in veus:
                        veu.show_all()
                self._propagar()
                return
            if nome == "anotar":
                nome = "editar"
            if nome not in ("salvar", "copiar", "salvar_como", "editar"):
                return
            if self.arrasta:
                xa, xb = sorted((int(self.x0), int(self.x1)))
                ya, yb = sorted((int(self.y0), int(self.y1)))
                if xb - xa >= 4 and yb - ya >= 4:
                    self._guardar_caixa((xa, ya, xb, yb))
            if modo == "retangulo":
                self._confirmar()
                return
            if modo == "escolha" and self._alvo_pronto():
                self._fechar(f"{nome} {self._alvo_pronto()}")

        def pressiona(self, _w, ev):
            self.px, self.py = ev.x, ev.y
            if ev.button == 3:
                self._fechar("cancel")
                return True
            if getattr(ev, "type", None) == getattr(Gdk.EventType, "_2BUTTON_PRESS", 5) \
                    and estado["ferramenta"] == "selecao":
                caixa = self.caixa or self._area_salva()
                if caixa and self._dentro(ev.x, ev.y, caixa):
                    self._confirmar()
                    return True
            if modo == "escolha":
                for x, y, w, h, grupo, codigo in self.botoes:
                    if x <= ev.x <= x + w and y <= ev.y <= y + h:
                        if self._botao_ligado(grupo, codigo):
                            self._clique_botao(grupo, codigo)
                        return True
                for x, y, w, h in self.paineis:
                    if x <= ev.x <= x + w and y <= ev.y <= y + h:
                        return True
            if modo == "clique":
                self._fechar("ok")
                return True
            retangulo = self.caixa or self._area_salva()
            if modo in ("escolha", "retangulo") and retangulo is not None:
                nome = alca_sob(ev.x, ev.y, retangulo)
                if nome:
                    self.alca = nome
                    self.fixo = canto_oposto(nome, retangulo) if nome in ("nw", "ne", "sw", "se") else (0, 0)
                    self.fixo_caixa = caixa_de(retangulo)
                    self.queue_draw()
                    return True
            if modo == "escolha" and ev.button == 1 and estado["ferramenta"] != "selecao" \
                    and self._regiao_marcavel() is not None:
                self._encerrar_texto()
                ponto = [self.ox + ev.x, self.oy + ev.y]
                base = {"f": estado["ferramenta"], "pts": [ponto, list(ponto)], "cor": list(estado["cor"]),
                        "esp": estado["esp"], "efeito": estado["efeito"]}
                if base["f"] == "borrar":
                    base["modo"] = estado["modo_borrar"]
                if base["f"] == "texto":
                    base.update(pts=[ponto], texto="", fonte=estado["fonte"], tam=estado["tam"])
                    estado["editando"] = base
                elif base["f"] == "numero":
                    base.update(pts=[ponto], n=1 + sum(1 for m in estado["marcas"] if m["f"] == "numero"))
                    estado["marcas"].append(base)
                    estado["refazer"].clear()
                else:
                    estado["traco"] = base
                self._propagar()
                return True
            if ev.button == 1 and retangulo and estado["ferramenta"] == "selecao" \
                    and self._dentro(ev.x, ev.y, retangulo):
                self.deslocamento = (retangulo, ev.x, ev.y)
                self._cursor("mover")
                return True
            self.arrasta = True
            self.x0 = self.x1 = ev.x
            self.y0 = self.y1 = ev.y
            self.queue_draw()
            return True

        def move(self, _w, ev):
            self.px, self.py = ev.x, ev.y
            traco = estado.get("traco")
            if traco is not None:
                ponto = [self.ox + ev.x, self.oy + ev.y]
                if traco["f"] in ("caneta", "marca"):
                    ux, uy = traco["pts"][-1]
                    if abs(ponto[0] - ux) + abs(ponto[1] - uy) >= 2:
                        traco["pts"].append(ponto)
                else:
                    traco["pts"][-1] = ponto
                self._propagar()
                return True
            if self.deslocamento:
                base, x0, y0 = self.deslocamento
                self._guardar_caixa(deslocar(base, ev.x - x0, ev.y - y0, self.largura, self.altura))
                return True
            self.lupa = bool(ev.state & Gdk.ModifierType.SHIFT_MASK) and bool(self.arrasta or self.alca)
            if self.alca:
                if self.alca in ("n", "s", "e", "w"):
                    xa, ya, xb, yb = mover_lado(self.alca, self.fixo_caixa, ev.x, ev.y, self.largura, self.altura)
                else:
                    xa, ya, xb, yb = mover_canto(self.fixo, ev.x, ev.y, self.largura, self.altura)
                self.caixa = (xa, ya, xb, yb)
                estado["modo"] = "retangulo"
                estado["alvo"] = f"area {self.ox + xa} {self.oy + ya} {xb - xa} {yb - ya}"
                self._propagar()
                return True
            base = self.caixa or self._area_salva()
            cursor = alca_sob(ev.x, ev.y, base) if base else None
            if not cursor and base and self._dentro(ev.x, ev.y, base) and estado["ferramenta"] == "selecao":
                cursor = "mover"
            self._cursor(cursor)
            if not self.arrasta:
                return False
            self.x1, self.y1 = ev.x, ev.y
            self.queue_draw()
            return True

        def solta(self, _w, ev):
            if self.deslocamento and ev.button == 1:
                self.move(_w, ev)
                self.deslocamento = None
                return True
            traco = estado.get("traco")
            if traco is not None:
                estado["traco"] = None
                (xa, ya), (xb, yb) = traco["pts"][0], traco["pts"][-1]
                minimo = 8 if traco["f"] in ("seta", "linha") else 3   # clique sem arrastar não vira só a ponta
                if traco["f"] in ("caneta", "marca") or abs(xb - xa) >= minimo or abs(yb - ya) >= minimo:
                    estado["marcas"].append(traco)
                    estado["refazer"].clear()
                self._propagar()
                return True
            if self.alca:
                self.alca = None
                self._propagar()
                return True
            if not self.arrasta or ev.button != 1:
                return True
            self.arrasta = False
            xa, xb = sorted((int(self.x0), int(ev.x)))
            ya, yb = sorted((int(self.y0), int(ev.y)))
            if xb - xa < 4 or yb - ya < 4:
                self.queue_draw()
                return True
            self._marcou((xa, ya, xb, yb))
            return True

        def tecla(self, _w, ev):
            ed = estado.get("editando")
            if ed is not None:
                k = ev.keyval
                if k == Gdk.KEY_Escape:
                    estado["editando"] = None
                elif k in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
                    if ev.state & Gdk.ModifierType.SHIFT_MASK:
                        ed["texto"] += "\n"
                    else:
                        self._encerrar_texto()
                elif k == Gdk.KEY_BackSpace:
                    ed["texto"] = ed["texto"][:-1]
                elif not ev.state & Gdk.ModifierType.CONTROL_MASK:
                    codigo = Gdk.keyval_to_unicode(k)
                    if codigo >= 32:
                        ed["texto"] += D.limpar_texto(chr(codigo))
                self._propagar()
                return True
            if ev.state & Gdk.ModifierType.CONTROL_MASK and ev.keyval in (Gdk.KEY_z, Gdk.KEY_Z, Gdk.KEY_y, Gdk.KEY_Y):
                refaz = ev.keyval in (Gdk.KEY_y, Gdk.KEY_Y) or bool(ev.state & Gdk.ModifierType.SHIFT_MASK)
                self._historico("refazer" if refaz else "desfazer")
                return True
            if ev.keyval == Gdk.KEY_Escape and estado["ferramenta"] != "selecao":
                estado["ferramenta"] = "selecao"
                self._propagar()
                return True
            if ev.keyval == Gdk.KEY_Escape:
                self._fechar("cancel")
                return True
            if ev.keyval in (Gdk.KEY_Shift_L, Gdk.KEY_Shift_R):
                self.lupa = bool(self.arrasta or self.alca)
                self.queue_draw()
                return True
            if confirma(ev.keyval):
                self._confirmar()
                return True
            if modo == "escolha" and ev.keyval in (Gdk.KEY_t, Gdk.KEY_T) and not self.arrasta:
                self._clique_botao("modo", "texto")
                return True
            nome = comando_interno(ev.keyval, int(ev.state))
            if nome:
                self._comando(nome)
                return True
            caixa = self.caixa or self._area_salva()
            if self.arrasta:
                xa, xb = sorted((int(self.x0), int(self.x1)))
                ya, yb = sorted((int(self.y0), int(self.y1)))
                if xb - xa >= 4 and yb - ya >= 4:
                    caixa = (xa, ya, xb, yb)
            nova = ajuste_selecao(caixa, ev.keyval, int(ev.state), self.largura, self.altura)
            if nova is not None:
                self._guardar_caixa(nova)
            return True

        def solta_tecla(self, _w, ev):
            if ev.keyval in (Gdk.KEY_Shift_L, Gdk.KEY_Shift_R):
                self.lupa = False
                self.queue_draw()
            return True

        def _dentro(self, x, y, caixa) -> bool:
            xa, ya, xb, yb = caixa_de(caixa)
            return xa <= x <= xb and ya <= y <= yb

        def _cursor(self, nome: str | None) -> None:
            janela = self.get_window()
            if janela is None:
                return
            tipo = {
                "mover": Gdk.CursorType.FLEUR,
                "nw": Gdk.CursorType.TOP_LEFT_CORNER,
                "ne": Gdk.CursorType.TOP_RIGHT_CORNER,
                "sw": Gdk.CursorType.BOTTOM_LEFT_CORNER,
                "se": Gdk.CursorType.BOTTOM_RIGHT_CORNER,
                "n": Gdk.CursorType.TOP_SIDE,
                "s": Gdk.CursorType.BOTTOM_SIDE,
                "w": Gdk.CursorType.LEFT_SIDE,
                "e": Gdk.CursorType.RIGHT_SIDE,
            }.get(nome, Gdk.CursorType.CROSSHAIR)
            janela.set_cursor(Gdk.Cursor.new_for_display(self.get_display(), tipo))

        def _area_salva(self):
            alvo = self._alvo_pronto()
            if modo != "escolha" or not alvo.startswith("area "):
                return None
            _tipo, x, y, w, h = alvo.split()
            x, y, w, h = int(x) - self.ox, int(y) - self.oy, int(w), int(h)
            if w <= 0 or h <= 0:
                return None
            return (x, y, x + w, y + h)

        def _retangulo(self):
            if self.arrasta:
                return (self.x0, self.y0, self.x1, self.y1)
            if self.caixa is not None:
                return self.caixa
            salva = self._area_salva()
            if salva is not None:
                return salva
            if modo == "escolha" and self._alvo_pronto() == f"tela {self.ox} {self.oy} {self.largura} {self.altura}":
                return (8, 8, self.largura - 8, self.altura - 8)
            return None

        def _rotulo(self, grupo: str, codigo: str, rotulo: str) -> str:
            if grupo == "opcao" and codigo == "atraso":
                return f"Atraso {estado['atraso']} s" if estado["atraso"] else "Sem atraso"
            if grupo == "esp" and codigo == "valor":
                return f"{estado['esp']} px"
            if grupo == "tam" and codigo == "valor":
                return f"{estado['tam']} px"
            if grupo == "efeito":
                return dict(D.EFEITOS).get(estado["efeito"], "Sombra")
            if grupo == "fonte":
                return estado["fonte"]
            return rotulo

        def _largura(self, cr, grupo, codigo, rotulo, fonte: int, com_nome: bool) -> int:
            if grupo == "cor":
                return 24
            texto = self._rotulo(grupo, codigo, rotulo)
            icone = icone_de(grupo, codigo)
            if grupo in ("esp", "tam") and codigo in ("menos", "mais"):
                return 26
            com_nome = com_nome or (grupo, codigo) in SEMPRE_COM_NOME
            if icone and (not com_nome or not texto) and grupo not in ("efeito", "fonte"):
                return 34
            cr.set_font_size(fonte)
            return int(cr.text_extents(texto).width) + (16 + 22 if icone else 18)

        def _caber(self, cr, linhas, limite: float, fonte: int = 14, espaco: int = 4):
            """Fonte e larguras que cabem; se nem na menor fonte couber, os botões ficam só com o ícone."""
            com_nome = True
            while True:
                larguras = [[self._largura(cr, g, c, r, fonte, com_nome) for g, c, r in itens] for itens in linhas]
                totais = [sum(ls) + espaco * (len(ls) - 1) for ls in larguras]
                if max(totais) <= limite:
                    return fonte, larguras, totais, com_nome
                if fonte > 11:
                    fonte -= 1
                elif com_nome:
                    com_nome, fonte = False, 13
                else:
                    return fonte, larguras, totais, com_nome

        def _painel(self, cr, x: float, y: float, w: float, h: float) -> None:
            r = 8
            cr.new_sub_path()
            cr.arc(x + w - r, y + r, r, -1.5708, 0)
            cr.arc(x + w - r, y + h - r, r, 0, 1.5708)
            cr.arc(x + r, y + h - r, r, 1.5708, 3.1416)
            cr.arc(x + r, y + r, r, 3.1416, 4.7124)
            cr.close_path()
            cr.set_source_rgba(0.039, 0.078, 0.188, 0.94)
            cr.fill_preserve()
            cr.set_source_rgba(1, 1, 1, 0.12)
            cr.set_line_width(1)
            cr.stroke()
            self.paineis.append((x, y, w, h))

        def _linha_de_botoes(self, cr, itens, larguras, x: float, y: float, fonte: int, altura: int = 32,
                             com_nome: bool = True) -> None:
            cr.set_font_size(fonte)
            for (grupo, codigo, rotulo), largura in zip(itens, larguras):
                rotulo = self._rotulo(grupo, codigo, rotulo)
                ligado = self._botao_ligado(grupo, codigo)
                ativo = (grupo == "modo" and estado["modo"] == codigo) or \
                        (grupo == "ferramenta" and estado["ferramenta"] == codigo) or \
                        (grupo == "opcao" and codigo == "atraso" and estado["atraso"]) or \
                        (grupo == "modo_borrar" and estado["modo_borrar"] == codigo) or \
                        (grupo == "cor" and list(D.CORES[int(codigo)]) == list(estado["cor"]))
                primario = grupo == "destino" and codigo == "copiar" and ligado
                if grupo == "cor":
                    r, g, b = (c / 255 for c in D.CORES[int(codigo)])
                    cx, cy = x + largura / 2, y + altura / 2
                    if ativo:
                        cr.set_source_rgba(0.965, 0.722, 0, 1)
                        cr.arc(cx, cy, 10.5, 0, 6.2832)
                        cr.fill()
                    cr.set_source_rgba(0.04, 0.08, 0.19, 1)
                    cr.arc(cx, cy, 8.5, 0, 6.2832)
                    cr.fill()
                    cr.set_source_rgba(r, g, b, 1)
                    cr.arc(cx, cy, 7, 0, 6.2832)
                    cr.fill()
                    if (r, g, b) == (10 / 255, 20 / 255, 48 / 255):
                        cr.set_source_rgba(1, 1, 1, 0.5)
                        cr.set_line_width(1)
                        cr.arc(cx, cy, 7, 0, 6.2832)
                        cr.stroke()
                else:
                    if ativo or primario:
                        cr.set_source_rgba(0.965, 0.722, 0, 1)
                        self._redondo(cr, x, y, largura, altura, 6)
                        cr.fill()
                    elif grupo in ("esp", "tam") and codigo == "valor":
                        cr.set_source_rgba(1, 1, 1, 0.08)
                        self._redondo(cr, x, y + 4, largura, altura - 8, 4)
                        cr.fill()
                    tinta = (0.04, 0.08, 0.19, 1) if (ativo or primario) else (0.91, 0.93, 0.97, 1 if ligado else 0.35)
                    icone = icone_de(grupo, codigo)
                    so_icone = icone and largura <= 34 and grupo not in ("efeito", "fonte")
                    if icone and so_icone:
                        ICONES.desenhar(cr, icone, x + (largura - 18) / 2, y + (altura - 18) / 2, 18, tinta)
                    else:
                        tx = x + 9
                        if icone:
                            ICONES.desenhar(cr, icone, x + 9, y + (altura - 17) / 2, 17, tinta)
                            tx = x + 9 + 22
                        cr.set_source_rgba(*tinta)
                        ext = cr.text_extents(rotulo)
                        if not icone:
                            tx = x + (largura - ext.width) / 2 - ext.x_bearing
                        cr.move_to(tx, y + altura / 2 + fonte / 2 - 2)
                        cr.show_text(rotulo)
                self.botoes.append((x, y, largura, altura, grupo, codigo))
                x += largura + 4

        def _redondo(self, cr, x, y, w, h, r) -> None:
            cr.new_sub_path()
            cr.arc(x + w - r, y + r, r, -1.5708, 0)
            cr.arc(x + w - r, y + h - r, r, 0, 1.5708)
            cr.arc(x + r, y + h - r, r, 1.5708, 3.1416)
            cr.arc(x + r, y + r, r, 3.1416, 4.7124)
            cr.close_path()

        def _desenha_botoes(self, cr) -> None:
            self.botoes = []
            self.paineis = []
            if modo != "escolha" or self.arrasta or self.alca or estado.get("traco") is not None:
                return  # enquanto arrasta, nada na frente
            cr.set_operator(2)  # OVER
            cr.select_font_face("Inter")
            margem, altura = 14, 32
            # barra dos modos: em cima; vai para baixo se a seleção estiver lá em cima
            fonte, (larg,), (total,), nomes = self._caber(cr, [MODOS], self.largura - margem * 2 - 12)
            x = (self.largura - total) / 2
            regiao = self._retangulo() if self._alvo_pronto().startswith("area ") else None
            y = margem + 6
            if bate(regiao, x - 6, y - 6, total + 12, altura + 12):
                baixo = self.altura - margem - 6 - altura
                if not bate(regiao, x - 6, baixo - 6, total + 12, altura + 12):
                    y = baixo
            self._painel(cr, x - 6, y - 6, total + 12, altura + 12)
            self._linha_de_botoes(cr, MODOS, larg, x, y, fonte, altura, nomes)
            modos = (x - 6, y - 6, total + 12, altura + 12)
            marcavel = self._regiao_marcavel()
            if marcavel is not None:
                linhas = [FERRAMENTAS_BARRA, linha_de_estilo(estado), DESTINOS]
                fonte, largs, totais, nomes = self._caber(cr, linhas, self.largura - margem * 2 - 12, 13)
                w, h = max(totais) + 16, altura * 3 + 26
                bx, by = lugar_da_barra(marcavel, self.largura, self.altura, w, h, modos)
                self._painel(cr, bx, by, w, h)
                for i, itens in enumerate(linhas):
                    yy = by + 7 + i * (altura + 6)
                    if i:
                        cr.set_source_rgba(1, 1, 1, 0.08)
                        cr.rectangle(bx + 10, yy - 3.5, w - 20, 1)
                        cr.fill()
                    self._linha_de_botoes(cr, itens, largs[i], bx + (w - totais[i]) / 2, yy, fonte, altura, nomes)
            elif self._alvo_pronto():
                fonte, (larg,), (total,), nomes = self._caber(cr, [DESTINOS], self.largura - margem * 2 - 12, 14)
                x, y = (self.largura - total) / 2, self.altura / 2 - altura / 2
                self._painel(cr, x - 6, y - 6, total + 12, altura + 12)
                self._linha_de_botoes(cr, DESTINOS, larg, x, y, fonte, altura, nomes)
            else:
                texto = ("Arraste sobre o texto que quer copiar" if estado["modo"] == "texto"
                         else "Arraste para marcar uma área, ou escolha um modo na barra")
                cr.set_font_size(15)
                ext = cr.text_extents(texto)
                px, py = (self.largura - ext.width) / 2, y + altura + 44   # junto da barra: no meio cobriria o texto
                self._painel(cr, px - 18, py - 26, ext.width + 36, 40)
                self.paineis.pop()  # o aviso não segura o clique
                cr.set_source_rgba(0.91, 0.93, 0.97, 1)
                cr.move_to(px - ext.x_bearing, py)
                cr.show_text(texto)

        def _desenha_marcas(self, cr) -> None:
            regiao = self._regiao_marcavel()
            todas = list(estado["marcas"])
            for extra in (estado.get("traco"), estado.get("editando")):
                if extra is not None:
                    todas.append(extra)
            if not todas or regiao is None:
                return
            if self.pintor is None:
                self.pintor = D.Pintor(estado.get("fundo"), (estado.get("fundo_x", 0), estado.get("fundo_y", 0)),
                                       estado.get("fundo_escala", 1.0))
            xa, ya, xb, yb = caixa_de(regiao)
            cr.save()
            cr.set_operator(2)
            cr.rectangle(xa, ya, xb - xa, yb - ya)
            cr.clip()
            cr.translate(-self.ox, -self.oy)    # as marcas estão em coordenadas globais da tela
            for m in todas:
                if m is estado.get("traco") and m["f"] == "borrar":
                    # arrastando: só a moldura (pixelar a cada movimento pesaria)
                    (ax, ay), (bx2, by2) = m["pts"][0], m["pts"][-1]
                    cr.set_source_rgba(0.04, 0.08, 0.19, 0.55)
                    cr.rectangle(min(ax, bx2), min(ay, by2), abs(bx2 - ax), abs(by2 - ay))
                    cr.fill_preserve()
                    cr.set_source_rgba(0.965, 0.722, 0, 1)
                    cr.set_line_width(1.5)
                    cr.set_dash([5, 4])
                    cr.stroke()
                    cr.set_dash([])
                    continue
                self.pintor.desenhar(cr, m, cursor=m is estado.get("editando"))
            cr.restore()

        def desenhar(self, _w, cr):
            cr.set_operator(1)  # SOURCE
            cr.set_source_rgba(0, 0, 0, 0.45)
            cr.paint()
            if modo != "escolha":
                cr.set_operator(2)
                cr.set_source_rgba(1, 1, 1, 0.95)
                cr.select_font_face("sans-serif")
                cr.set_font_size(18)
                texto = "Clique para capturar. Esc cancela." if modo == "clique" else "Arraste a área. Arraste pelo interior para mover. Enter ou duplo clique captura. Esc cancela. Setas movem. Shift, enquanto arrasta, mostra a lupa."
                cr.move_to(24, 36)
                cr.show_text(texto)
            retangulo = self._retangulo()
            if retangulo and modo in ("retangulo", "escolha"):
                xa, xb = sorted((retangulo[0], retangulo[2]))
                ya, yb = sorted((retangulo[1], retangulo[3]))
                cr.set_operator(1)
                cr.set_source_rgba(0, 0, 0, 0)
                cr.rectangle(xa, ya, xb - xa, yb - ya)
                cr.fill()
                cr.set_source_rgba(0.965, 0.722, 0, 1)
                cr.set_line_width(3)
                cr.rectangle(xa + 1, ya + 1, max(0, xb - xa - 2), max(0, yb - ya - 2))
                cr.stroke()
                if modo in ("escolha", "retangulo") and not self.arrasta and (self.caixa or self._area_salva()):
                    cr.set_operator(2)
                    for px, py in ((xa, ya), (xb, ya), (xa, yb), (xb, yb)):
                        cr.set_source_rgba(0.965, 0.722, 0, 1)
                        cr.rectangle(px - 6, py - 6, 12, 12)
                        cr.fill()
                        cr.set_source_rgba(0.04, 0.08, 0.19, 1)
                        cr.rectangle(px - 2, py - 2, 4, 4)
                        cr.fill()
                    mx, my = (xa + xb) / 2, (ya + yb) / 2
                    cr.set_source_rgba(0.965, 0.722, 0, 1)
                    cr.rectangle(mx - 10, ya - 2, 20, 4)
                    cr.rectangle(mx - 10, yb - 2, 20, 4)
                    cr.rectangle(xa - 2, my - 10, 4, 20)
                    cr.rectangle(xb - 2, my - 10, 4, 20)
                    cr.fill()
            self._desenha_marcas(cr)
            cr.select_font_face("sans-serif")
            cr.set_font_size(16)
            self._desenha_botoes(cr)
            self._desenha_lupa(cr)
            return True

        def _desenha_lupa(self, cr) -> None:
            fundo = estado.get("fundo")
            if fundo is None or not self.lupa or not (self.arrasta or self.alca):
                return
            try:
                from PIL import Image
                from gi.repository import GLib, GdkPixbuf
            except Exception:
                return
            cx, cy = int(self.ox + self.px), int(self.oy + self.py)
            x, y, w, h = recorte_lupa(cx, cy, fundo.width, fundo.height, 41)
            zoom = fundo.crop((x, y, x + w, y + h)).convert("RGBA").resize((w * 4, h * 4), Image.Resampling.NEAREST)
            cru = zoom.tobytes()
            self._lupa_bytes = GLib.Bytes.new(cru)
            pix = GdkPixbuf.Pixbuf.new_from_bytes(
                self._lupa_bytes, GdkPixbuf.Colorspace.RGB, True, 8, zoom.width, zoom.height, zoom.width * 4
            )
            px, py = canto_lupa(self.px, self.py, self.largura, self.altura, zoom.width)
            cr.set_operator(2)
            cr.set_source_rgba(0.04, 0.08, 0.19, 0.95)
            cr.rectangle(px - 3, py - 3, zoom.width + 6, zoom.height + 6)
            cr.fill()
            Gdk.cairo_set_source_pixbuf(cr, pix, px, py)
            cr.paint()
            cr.set_source_rgba(0.965, 0.722, 0, 1)
            cr.set_line_width(1)
            meio_x, meio_y = px + zoom.width / 2, py + zoom.height / 2
            cr.move_to(meio_x, py)
            cr.line_to(meio_x, py + zoom.height)
            cr.move_to(px, meio_y)
            cr.line_to(px + zoom.width, meio_y)
            cr.stroke()

    trava = open("/tmp/gurim-captura-veu.lock", "w")
    try:
        fcntl.flock(trava, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print("cancel")
        return 0
    estado["fundo"] = None
    try:
        MARCAS.limpar()
    except OSError:
        pass
    if modo in ("retangulo", "escolha"):
        try:
            from .nucleo import capturar_kwin
            estado["fundo"] = capturar_kwin("workspace", False, True, True)
            tela = Gdk.Display.get_default()
            if estado["fundo"] is not None and tela is not None and tela.get_n_monitors():
                geos = [tela.get_monitor(i).get_geometry() for i in range(tela.get_n_monitors())]
                x0 = min(g.x for g in geos)
                y0 = min(g.y for g in geos)
                largura = max(g.x + g.width for g in geos) - x0
                estado["fundo_x"], estado["fundo_y"] = x0, y0
                estado["fundo_escala"] = estado["fundo"].width / max(1, largura)
        except Exception:
            estado["fundo"] = None
    disp = Gdk.Display.get_default()
    if disp is None:
        print("cancel")
        return 1
    janelas = []
    for i in range(disp.get_n_monitors()):
        janela = Veu(disp.get_monitor(i))
        janela.show_all()
        janelas.append(janela)
    if janelas:
        janelas[0].present()
        janelas[0].grab_focus()
    Gtk.main()
    print(estado["texto"])
    return 0 if estado["texto"] != "cancel" else 2


if __name__ == "__main__":
    sys.exit(main())
