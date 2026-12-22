"""Atalhos de teclado da janela e do modo de seleção.

Não registra nada no KDE. Quem chama é a janela que está aberta.
"""
from __future__ import annotations

PASSO = 1
PASSO_MAIOR = 10

# Gdk.KEY_Left, Up, Right, Down
_SETAS = {65361: (-1, 0), 65362: (0, -1), 65363: (1, 0), 65364: (0, 1)}
_CONFIRMA = {65293, 65421}  # Return, KP_Enter
_SHIFT = 1
_CONTROL = 4


def comando_interno(keyval: int, estado: int) -> str | None:
    """Ctrl+letra da janela aberta. Devolve o nome da ação, ou None."""
    if not estado & _CONTROL:
        return None
    if keyval == 44:  # vírgula
        return "ajustes"
    letra = keyval + 32 if 65 <= keyval <= 90 else keyval
    shift = bool(estado & _SHIFT)
    if letra == 110 and not shift:  # n
        return "nova"
    if letra == 115 and shift:  # s
        return "salvar_como"
    if letra == 115:
        return "salvar"
    if letra == 99:  # c
        return "copiar"
    if letra == 101:  # e
        return "anotar"
    if letra == 112:  # p
        return "imprimir"
    if letra == 113:  # q
        return "sair"
    return None


def confirma(keyval: int) -> bool:
    return keyval in _CONFIRMA


def transladar(caixa, dx: int, dy: int, limite_w: int, limite_h: int):
    """Desloca a caixa sem mudar o tamanho e sem sair da tela."""
    xa, ya, xb, yb = (int(v) for v in caixa)
    largura, altura = xb - xa, yb - ya
    if largura < 1 or altura < 1:
        return xa, ya, xb, yb
    xa = min(max(xa + dx, 0), max(0, limite_w - largura))
    ya = min(max(ya + dy, 0), max(0, limite_h - altura))
    return xa, ya, xa + largura, ya + altura


def redimensionar(caixa, dx: int, dy: int, limite_w: int, limite_h: int, minimo: int = 8):
    """O canto superior esquerdo fica. As setas mudam a largura e a altura."""
    xa, ya, xb, yb = (int(v) for v in caixa)
    xb = min(max(xb + dx, xa + minimo), limite_w)
    yb = min(max(yb + dy, ya + minimo), limite_h)
    return xa, ya, xb, yb


def ajuste_selecao(caixa, keyval: int, estado: int, limite_w: int, limite_h: int):
    """Setas movem. Alt+setas redimensionam. Shift aumenta o passo para 10 px."""
    par = _SETAS.get(keyval)
    if par is None or caixa is None:
        return None
    passo = PASSO_MAIOR if estado & _SHIFT else PASSO
    dx, dy = par[0] * passo, par[1] * passo
    if estado & 8:  # Alt / Mod1
        return redimensionar(caixa, dx, dy, limite_w, limite_h)
    return transladar(caixa, dx, dy, limite_w, limite_h)


def recorte_lupa(cx: int, cy: int, largura: int, altura: int, lado: int = 41):
    """Caixa do pedaço da tela que a lupa amplia, presa dentro da foto."""
    lado = max(1, min(lado, largura, altura))
    x = min(max(int(cx) - lado // 2, 0), max(0, largura - lado))
    y = min(max(int(cy) - lado // 2, 0), max(0, altura - lado))
    return x, y, lado, lado


def canto_lupa(cx: int, cy: int, limite_w: int, limite_h: int, tamanho: int, margem: int = 18):
    """Onde desenhar a lupa para ela não cobrir o ponto que está sendo arrastado."""
    x = int(cx) + margem
    y = int(cy) + margem
    if x + tamanho > limite_w:
        x = int(cx) - tamanho - margem
    if y + tamanho > limite_h:
        y = int(cy) - tamanho - margem
    return max(0, x), max(0, y)
