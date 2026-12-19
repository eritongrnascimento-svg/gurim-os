"""Gurim Calculadora: equações, matrizes, probabilidade, frações, geometria e cálculo (sem dependências).

Matrizes e sistemas lineares em Fraction (resultado exato: 1/3 continua 1/3). Equações de 2º e 3º grau
com raízes reais e complexas. "Qualquer equação" e cálculo (derivada, integral, limite) são numéricos,
pelo avaliador em float (mesmas funções e constantes da calculadora; ângulos em radianos).
"""
import cmath
import math
import re
from decimal import Decimal
from fractions import Fraction as F

import gurim_calculadora_avaliador as A


def _f(v):
    """Decimal/int/str -> Fraction."""
    if isinstance(v, F):
        return v
    if isinstance(v, float):
        return F(v).limit_denominator(10 ** 12)
    return F(Decimal(v))


def fmt_fracao(fr, mista=False):
    """Fraction -> '3/4', '−2', '1 1/2' (mista)."""
    fr = F(fr)
    sinal = "−" if fr < 0 else ""
    fr = abs(fr)
    if fr.denominator == 1:
        return sinal + A._agrupar(str(fr.numerator))
    if mista and fr.numerator > fr.denominator:
        return f"{sinal}{fr.numerator // fr.denominator} {fr.numerator % fr.denominator}/{fr.denominator}"
    return f"{sinal}{fr.numerator}/{fr.denominator}"


def fmt_num(v, digitos=None):
    """Fraction/float/Decimal -> texto pt-BR (fração vira decimal; dízima com 15 algarismos)."""
    if isinstance(v, F):
        if v.denominator == 1:
            return A.formatar(Decimal(v.numerator))
        d = Decimal(v.numerator) / Decimal(v.denominator)
        return A.formatar(d, F(d) != v, digitos=digitos)
    if isinstance(v, float):
        if math.isnan(v):
            return "—"
        if math.isinf(v):
            return "∞" if v > 0 else "−∞"
        if abs(v) < 1e-13:
            v = 0.0
        return A.formatar(Decimal(format(v, ".12g")), True, digitos=digitos or 12)
    return A.formatar(Decimal(v), True, digitos=digitos)


def fmt_complexo(z):
    if abs(z.imag) < 1e-12 * max(1, abs(z.real)):
        return fmt_num(z.real)
    re_ = "" if abs(z.real) < 1e-12 else fmt_num(z.real)
    im = fmt_num(abs(z.imag))
    im = "" if im == "1" else im
    sinal = ("−" if z.imag < 0 else ("+" if re_ else "")) if re_ else ("−" if z.imag < 0 else "")
    return f"{re_} {sinal} {im}i".strip().replace("  ", " ") if re_ else f"{sinal}{im}i"


# ------------------------------------------------------------------ equações
def primeiro_grau(a, b):
    """ax + b = 0."""
    a, b = _f(a), _f(b)
    if a == 0:
        raise A.ErroCalculo("Infinitas soluções" if b == 0 else "Sem solução (a = 0)")
    return -b / a


def segundo_grau(a, b, c):
    """ax² + bx + c = 0 -> dict com delta, raízes (exatas quando dá), vértice."""
    a, b, c = _f(a), _f(b), _f(c)
    if a == 0:
        return {"grau": 1, "raizes": [primeiro_grau(b, c)], "delta": None}
    delta = b * b - 4 * a * c
    xv, yv = -b / (2 * a), -delta / (4 * a)
    r = {"grau": 2, "delta": delta, "vertice": (xv, yv), "soma": -b / a, "produto": c / a}
    raiz = _raiz_exata(delta)
    if delta > 0:
        if raiz is not None:
            r["raizes"] = sorted([(-b - raiz) / (2 * a), (-b + raiz) / (2 * a)])
        else:
            s = math.sqrt(delta)
            r["raizes"] = sorted([(-float(b) - s) / (2 * float(a)), (-float(b) + s) / (2 * float(a))])
            r["forma"] = _forma_radical(a, b, delta)
    elif delta == 0:
        r["raizes"] = [-b / (2 * a)]
    else:
        s = cmath.sqrt(float(delta))
        r["raizes"] = [(-float(b) - s) / (2 * float(a)), (-float(b) + s) / (2 * float(a))]
        r["complexas"] = True
    return r


def _raiz_exata(fr):
    """√fr exata em Fraction, ou None."""
    if fr < 0:
        return None
    n, d = math.isqrt(fr.numerator), math.isqrt(fr.denominator)
    return F(n, d) if n * n == fr.numerator and d * d == fr.denominator else None


def _forma_radical(a, b, delta):
    """x = (−b ± √Δ) / 2a como texto, simplificando quadrados de Δ inteiro."""
    if delta.denominator != 1:
        return ""
    n = delta.numerator
    fora, dentro, k = 1, n, 2
    while k * k <= dentro:
        while dentro % (k * k) == 0:
            fora *= k
            dentro //= k * k
        k += 1
    p, q = -b / (2 * a), abs(F(fora) / (2 * a))
    coef = "" if q == 1 else (f"{q.numerator}" if q.denominator == 1 else f"({fmt_fracao(q)})")
    raiz = f"{coef}√{dentro}"
    return f"x = {fmt_fracao(p)} ± {raiz}" if p else f"x = ± {raiz}"


def polinomio(coefs):
    """Raízes (complexas) de um polinômio (coeficientes do maior grau para o menor), Durand-Kerner."""
    cs = [complex(float(c)) for c in coefs]
    while cs and abs(cs[0]) == 0:
        cs.pop(0)
    n = len(cs) - 1
    if n < 1:
        raise A.ErroCalculo("Precisa de pelo menos grau 1")
    cs = [c / cs[0] for c in cs]
    raizes = [(0.4 + 0.9j) ** k for k in range(n)]
    for _ in range(500):
        novas = []
        for i, r in enumerate(raizes):
            num = sum(c * r ** (n - k) for k, c in enumerate(cs))
            den = 1
            for j, s in enumerate(raizes):
                if j != i:
                    den *= (r - s)
            novas.append(r - num / den if den else r)
        pronto = max(abs(a - b) for a, b in zip(novas, raizes)) < 1e-14
        raizes = novas
        if pronto:
            break
    limpas = []
    for r in raizes:
        r = complex(round(r.real, 12), round(r.imag, 12))
        if abs(r.imag) < 1e-9:
            r = complex(r.real, 0)
        limpas.append(r)
    return sorted(limpas, key=lambda z: (abs(z.imag) > 0, z.real, z.imag))


def resolver_qualquer(texto, de=-1000.0, ate=1000.0, passos=20000):
    """'2x + 3 = 7', 'sin(x) = 0,5', 'x^3 − x' (= 0). Raízes reais no intervalo (numérico)."""
    if texto.count("=") > 1:
        raise A.ErroCalculo("Use um só sinal de =")
    esq, _s, dir_ = texto.partition("=")
    if not esq.strip():
        raise A.ErroCalculo("Digite a equação (use x como incógnita)")
    av = A.Avaliador("float", angulo="rad")
    e = av.analisar(esq)
    d = av.analisar(dir_) if dir_.strip() else ("num", "0")

    def g(x):
        return av.avaliar(e, x=x) - av.avaliar(d, x=x)
    raizes = []
    passo = (ate - de) / passos
    x0, g0 = de, g(de)
    for k in range(1, passos + 1):
        x1 = de + k * passo
        g1 = g(x1)
        if math.isfinite(g0) and abs(g0) < 1e-12:
            raizes.append(x0)
        elif math.isfinite(g0) and math.isfinite(g1) and g0 * g1 < 0:
            a, b, ga = x0, x1, g0
            for _ in range(200):
                m = (a + b) / 2
                gm = g(m)
                if not math.isfinite(gm):
                    break
                if ga * gm <= 0:
                    b = m
                else:
                    a, ga = m, gm
            m = (a + b) / 2
            gm = g(m)
            if math.isfinite(gm) and abs(gm) < 1e-6 * max(1.0, abs(g0), abs(g1)):   # descarta polos (1/x)
                raizes.append(m)
        x0, g0 = x1, g1
    unicas = []
    for r in raizes:
        if not unicas or abs(r - unicas[-1]) > 1e-9 * max(1, abs(r)):
            unicas.append(0.0 if abs(r) < 1e-12 else r)
    if not math.isfinite(g(0.0)) and not unicas and not math.isfinite(g(1.0)):
        raise A.ErroCalculo("Não deu para calcular essa expressão")
    return unicas[:50]


# ------------------------------------------------------------------ matrizes (Fraction)
def _checar(m):
    if not m or not m[0]:
        raise A.ErroCalculo("Matriz vazia")
    return len(m), len(m[0])


def mat_soma(a, b, sinal=1):
    if _checar(a) != _checar(b):
        raise A.ErroCalculo("A e B precisam ter o mesmo tamanho")
    return [[x + sinal * y for x, y in zip(la, lb)] for la, lb in zip(a, b)]


def mat_mult(a, b):
    la, ca = _checar(a)
    lb, cb = _checar(b)
    if ca != lb:
        raise A.ErroCalculo(f"Colunas de A ({ca}) precisam ser iguais às linhas de B ({lb})")
    return [[sum((a[i][k] * b[k][j] for k in range(ca)), F(0)) for j in range(cb)] for i in range(la)]


def mat_escalar(a, k):
    return [[x * k for x in linha] for linha in a]


def transposta(a):
    return [list(c) for c in zip(*a)]


def determinante(a):
    n, c = _checar(a)
    if n != c:
        raise A.ErroCalculo("Determinante só de matriz quadrada")
    m = [linha[:] for linha in a]
    det = F(1)
    for i in range(n):
        p = next((r for r in range(i, n) if m[r][i] != 0), None)
        if p is None:
            return F(0)
        if p != i:
            m[i], m[p] = m[p], m[i]
            det = -det
        det *= m[i][i]
        for r in range(i + 1, n):
            f = m[r][i] / m[i][i]
            for k in range(i, n):
                m[r][k] -= f * m[i][k]
    return det


def inversa(a):
    n, c = _checar(a)
    if n != c:
        raise A.ErroCalculo("Inversa só de matriz quadrada")
    m = [linha[:] + [F(int(i == j)) for j in range(n)] for i, linha in enumerate(a)]
    for i in range(n):
        p = next((r for r in range(i, n) if m[r][i] != 0), None)
        if p is None:
            raise A.ErroCalculo("Matriz sem inversa (determinante 0)")
        m[i], m[p] = m[p], m[i]
        piv = m[i][i]
        m[i] = [x / piv for x in m[i]]
        for r in range(n):
            if r != i and m[r][i] != 0:
                f = m[r][i]
                m[r] = [x - f * y for x, y in zip(m[r], m[i])]
    return [linha[n:] for linha in m]


def potencia_matriz(a, k):
    n, c = _checar(a)
    if n != c:
        raise A.ErroCalculo("Potência só de matriz quadrada")
    if k < 0:
        a, k = inversa(a), -k
    r = [[F(int(i == j)) for j in range(n)] for i in range(n)]
    while k:
        if k & 1:
            r = mat_mult(r, a)
        a = mat_mult(a, a)
        k >>= 1
    return r


def posto(a):
    m = [linha[:] for linha in a]
    linhas, cols = _checar(m)
    r = 0
    for c in range(cols):
        p = next((i for i in range(r, linhas) if m[i][c] != 0), None)
        if p is None:
            continue
        m[r], m[p] = m[p], m[r]
        for i in range(linhas):
            if i != r and m[i][c] != 0:
                f = m[i][c] / m[r][c]
                m[i] = [x - f * y for x, y in zip(m[i], m[r])]
        r += 1
    return r


def sistema(coefs, termos):
    """Sistema linear quadrado (Cramer/Gauss exato). coefs n×n, termos n. Devolve lista de Fraction."""
    n = len(coefs)
    aum = [list(map(_f, linha)) + [_f(t)] for linha, t in zip(coefs, termos)]
    if determinante([l[:n] for l in aum]) == 0:
        p_a, p_aum = posto([l[:n] for l in aum]), posto(aum)
        raise A.ErroCalculo("Infinitas soluções (sistema indeterminado)" if p_a == p_aum
                            else "Sem solução (sistema impossível)")
    inv = inversa([l[:n] for l in aum])
    return [sum((inv[i][k] * aum[k][n] for k in range(n)), F(0)) for i in range(n)]


# ------------------------------------------------------------------ probabilidade
def _int(v, nome):
    v = _f(v)
    if v.denominator != 1 or v < 0:
        raise A.ErroCalculo(f"{nome}: número inteiro e não negativo")
    if v > 100000:
        raise A.ErroCalculo(f"{nome}: no máximo 100.000")
    return int(v)


def combinatoria(n, k):
    n, k = _int(n, "n"), _int(k, "k")
    r = {"permutacoes": math.factorial(n) if n <= 3000 else None,
         "arranjos_rep": n ** k if k * max(1, n).bit_length() < 40000 else None,
         "combinacoes_rep": math.comb(n + k - 1, k) if n + k > 0 else 1}
    r["combinacoes"] = math.comb(n, k) if k <= n else 0
    r["arranjos"] = math.perm(n, k) if k <= n else 0
    return r


def binomial(n, p, k):
    n, k = _int(n, "n"), _int(k, "k")
    p = _f(p)
    if not 0 <= p <= 1:
        raise A.ErroCalculo("p entre 0 e 1 (ou use %: 30% = 0,3)")
    if n > 2000:
        raise A.ErroCalculo("n: no máximo 2000")
    pf = float(p)

    def pmf(i):
        return math.comb(n, i) * pf ** i * (1 - pf) ** (n - i)
    igual = pmf(k) if k <= n else 0.0
    ate = sum(pmf(i) for i in range(0, min(k, n) + 1))
    return {"igual": igual, "ate": min(ate, 1.0), "pelo_menos": min(1.0, max(0.0, 1 - ate + igual)),
            "media": n * pf, "desvio": math.sqrt(n * pf * (1 - pf))}


def normal(media, desvio, x, x2=None):
    mu, s, x = float(media), float(desvio), float(x)
    if s <= 0:
        raise A.ErroCalculo("Desvio padrão maior que zero")

    def cdf(v):
        return 0.5 * (1 + math.erf((v - mu) / (s * math.sqrt(2))))
    r = {"ate": cdf(x), "acima": 1 - cdf(x), "z": (x - mu) / s}
    if x2 is not None:
        x2 = float(x2)
        r["entre"] = abs(cdf(x2) - cdf(x))
    return r


def eventos(pa, pb):
    pa, pb = _f(pa), _f(pb)
    for nome, v in (("P(A)", pa), ("P(B)", pb)):
        if not 0 <= v <= 1:
            raise A.ErroCalculo(f"{nome} entre 0 e 1 (ou em %)")
    e = pa * pb
    return {"e": e, "ou": pa + pb - e, "nenhum": (1 - pa) * (1 - pb), "so_um": pa + pb - 2 * e,
            "nao_a": 1 - pa}


# ------------------------------------------------------------------ frações
_MISTA = re.compile(r"^\s*([-−]?)\s*(\d+)\s+(\d+)\s*/\s*(\d+)\s*$")
_PERIODICA = re.compile(r"^\s*([-−]?)(\d*)[,.](\d*)\((\d+)\)\s*$")


def ler_fracao(texto, av=None):
    """'3/4', '1 1/2', '−2', '0,75', '0,(3)' (dízima periódica), '2/3 + 1' -> Fraction exata."""
    t = (texto or "").strip()
    if not t:
        raise A.ErroCalculo("Preencha a fração")
    m = _MISTA.match(t)
    if m:
        s = -1 if m.group(1) else 1
        if int(m.group(4)) == 0:
            raise A.ErroCalculo("Denominador zero")
        return s * (int(m.group(2)) + F(int(m.group(3)), int(m.group(4))))
    m = _PERIODICA.match(t)
    if m:
        return dizima(m.group(2) or "0", m.group(3), m.group(4), negativo=bool(m.group(1)))
    av = av or A.Avaliador()
    arv = av.analisar(t)
    return _avaliar_fracao(arv, av)


def _avaliar_fracao(no, av):
    """Avalia em Fraction as operações racionais; o resto passa pelo avaliador decimal."""
    k = no[0]
    try:
        if k == "num":
            return F(Decimal(no[1]))
        if k == "neg":
            return -_avaliar_fracao(no[1], av)
        if k == "bin" and no[1] in "+-*/":
            a, b = _avaliar_fracao(no[2], av), _avaliar_fracao(no[3], av)
            if no[1] == "/" and b == 0:
                raise A.ErroCalculo("Divisão por zero")
            return {"+": a + b, "-": a - b, "*": a * b, "/": a / b if b else F(0)}[no[1]]
        if k == "bin" and no[1] == "^":
            a, b = _avaliar_fracao(no[2], av), _avaliar_fracao(no[3], av)
            if b.denominator == 1 and abs(b.numerator) <= 1000 and (a != 0 or b >= 0):
                return a ** b.numerator
    except (TypeError, IndexError):
        pass
    v = av.avaliar(no)
    return F(v).limit_denominator(10 ** 15) if av.inexato else F(v)


def dizima(inteiro, antes, periodo, negativo=False):
    """0,1(6) = 1/6: parte inteira, dígitos antes do período e o período."""
    n_ant, n_per = len(antes), len(periodo)
    base = int((inteiro or "0") + antes + periodo) - int((inteiro or "0") + antes or "0")
    fr = F(base, (10 ** n_per - 1) * 10 ** n_ant)
    return -fr if negativo else fr


def decimal_para_periodica(fr, max_digitos=60):
    """Fraction -> '0,(3)', '0,1(6)', '0,75' (texto da expansão decimal com o período entre parênteses)."""
    sinal = "−" if fr < 0 else ""
    fr = abs(F(fr))
    inteiro, resto = divmod(fr.numerator, fr.denominator)
    digitos, vistos = [], {}
    while resto and resto not in vistos and len(digitos) < max_digitos:
        vistos[resto] = len(digitos)
        resto *= 10
        digitos.append(str(resto // fr.denominator))
        resto %= fr.denominator
    txt = sinal + A._agrupar(str(inteiro))
    if not digitos:
        return txt
    if resto and resto in vistos:
        i = vistos[resto]
        return f"{txt},{''.join(digitos[:i])}({''.join(digitos[i:])})"
    return f"{txt},{''.join(digitos)}" + ("…" if resto else "")


# ------------------------------------------------------------------ geometria
FORMAS = {
    # id: (nome, plana?, [(campo, rótulo)])
    "quadrado": ("Quadrado", True, [("l", "Lado")]),
    "retangulo": ("Retângulo", True, [("b", "Base"), ("h", "Altura")]),
    "triangulo": ("Triângulo (base e altura)", True, [("b", "Base"), ("h", "Altura")]),
    "triangulo3": ("Triângulo (3 lados)", True, [("a", "Lado a"), ("b", "Lado b"), ("c", "Lado c")]),
    "circulo": ("Círculo", True, [("r", "Raio")]),
    "trapezio": ("Trapézio", True, [("B", "Base maior"), ("b", "Base menor"), ("h", "Altura")]),
    "losango": ("Losango", True, [("D", "Diagonal maior"), ("d", "Diagonal menor")]),
    "poligono": ("Polígono regular", True, [("n", "Número de lados"), ("l", "Lado")]),
    "cubo": ("Cubo", False, [("a", "Aresta")]),
    "paralelepipedo": ("Paralelepípedo", False, [("a", "Comprimento"), ("b", "Largura"), ("c", "Altura")]),
    "esfera": ("Esfera", False, [("r", "Raio")]),
    "cilindro": ("Cilindro", False, [("r", "Raio"), ("h", "Altura")]),
    "cone": ("Cone", False, [("r", "Raio"), ("h", "Altura")]),
    "piramide": ("Pirâmide de base quadrada", False, [("l", "Lado da base"), ("h", "Altura")]),
}


def geometria(forma, v):
    """v: {campo: float}. Devolve lista de (nome, valor float)."""
    for k, x in v.items():
        if not x > 0:
            raise A.ErroCalculo("Medidas precisam ser maiores que zero")
    pi = math.pi
    g = v.get
    if forma == "quadrado":
        l = g("l")
        return [("Área", l * l), ("Perímetro", 4 * l), ("Diagonal", l * math.sqrt(2))]
    if forma == "retangulo":
        b, h = g("b"), g("h")
        return [("Área", b * h), ("Perímetro", 2 * (b + h)), ("Diagonal", math.hypot(b, h))]
    if forma == "triangulo":
        b, h = g("b"), g("h")
        return [("Área", b * h / 2)]
    if forma == "triangulo3":
        a, b, c = g("a"), g("b"), g("c")
        if a + b <= c or a + c <= b or b + c <= a:
            raise A.ErroCalculo("Esses lados não fecham um triângulo")
        s = (a + b + c) / 2
        area = math.sqrt(s * (s - a) * (s - b) * (s - c))
        ang = [math.degrees(math.acos(max(-1, min(1, (y * y + z * z - x * x) / (2 * y * z)))))
               for x, y, z in ((a, b, c), (b, a, c), (c, a, b))]
        tipo = "equilátero" if a == b == c else "isósceles" if len({a, b, c}) == 2 else "escaleno"
        return [("Área", area), ("Perímetro", 2 * s), ("Ângulo oposto a a (°)", ang[0]),
                ("Ângulo oposto a b (°)", ang[1]), ("Ângulo oposto a c (°)", ang[2]), ("Tipo", tipo)]
    if forma == "circulo":
        r = g("r")
        return [("Área", pi * r * r), ("Circunferência", 2 * pi * r), ("Diâmetro", 2 * r)]
    if forma == "trapezio":
        B, b, h = g("B"), g("b"), g("h")
        return [("Área", (B + b) * h / 2), ("Base média", (B + b) / 2)]
    if forma == "losango":
        D, d = g("D"), g("d")
        lado = math.hypot(D / 2, d / 2)
        return [("Área", D * d / 2), ("Lado", lado), ("Perímetro", 4 * lado)]
    if forma == "poligono":
        n, l = g("n"), g("l")
        if n != int(n) or n < 3:
            raise A.ErroCalculo("Número de lados: inteiro, 3 ou mais")
        n = int(n)
        ap = l / (2 * math.tan(pi / n))
        return [("Área", n * l * ap / 2), ("Perímetro", n * l), ("Apótema", ap),
                ("Ângulo interno (°)", (n - 2) * 180 / n), ("Diagonais", n * (n - 3) / 2)]
    if forma == "cubo":
        a = g("a")
        return [("Volume", a ** 3), ("Área total", 6 * a * a), ("Diagonal", a * math.sqrt(3))]
    if forma == "paralelepipedo":
        a, b, c = g("a"), g("b"), g("c")
        return [("Volume", a * b * c), ("Área total", 2 * (a * b + a * c + b * c)),
                ("Diagonal", math.sqrt(a * a + b * b + c * c))]
    if forma == "esfera":
        r = g("r")
        return [("Volume", 4 / 3 * pi * r ** 3), ("Área da superfície", 4 * pi * r * r)]
    if forma == "cilindro":
        r, h = g("r"), g("h")
        return [("Volume", pi * r * r * h), ("Área lateral", 2 * pi * r * h), ("Área total", 2 * pi * r * (r + h))]
    if forma == "cone":
        r, h = g("r"), g("h")
        gt = math.hypot(r, h)
        return [("Volume", pi * r * r * h / 3), ("Geratriz", gt), ("Área lateral", pi * r * gt),
                ("Área total", pi * r * (r + gt))]
    if forma == "piramide":
        l, h = g("l"), g("h")
        ap = math.hypot(h, l / 2)
        return [("Volume", l * l * h / 3), ("Apótema da face", ap), ("Área lateral", 2 * l * ap),
                ("Área total", l * l + 2 * l * ap)]
    raise A.ErroCalculo("Forma desconhecida")


# ------------------------------------------------------------------ cálculo (numérico)
class Funcao:
    """f(x) a partir do texto, em float (ângulos em radianos)."""

    def __init__(self, texto):
        t = (texto or "").strip()
        if t.lower().startswith(("f(x)=", "f(x) =", "y=", "y =")):
            t = t.split("=", 1)[1]
        if not t:
            raise A.ErroCalculo("Digite f(x)")
        self.av = A.Avaliador("float", angulo="rad")
        self.arv = self.av.analisar(t)

    def __call__(self, x):
        return self.av.avaliar(self.arv, x=float(x))


def derivada(f, a, ordem=1):
    """Diferenças centrais com extrapolação de Richardson."""
    def d(h):
        if ordem == 1:
            return (f(a + h) - f(a - h)) / (2 * h)
        return (f(a + h) - 2 * f(a) + f(a - h)) / (h * h)
    h = (1e-2 if ordem == 1 else 1e-2) * max(1.0, abs(a))
    tab = [d(h), d(h / 2), d(h / 4), d(h / 8)]
    for n in range(1, 4):
        tab = [(4 ** n * tab[i + 1] - tab[i]) / (4 ** n - 1) for i in range(len(tab) - 1)]
    return tab[0]


def integral(f, a, b, tol=1e-12):
    """Simpson adaptativo. Limites trocados dão o valor com sinal trocado."""
    if a == b:
        return 0.0
    sinal = 1.0
    if a > b:
        a, b, sinal = b, a, -1.0

    def simpson(x0, x2, f0, f1, f2):
        return (x2 - x0) / 6 * (f0 + 4 * f1 + f2)

    def passo(x0, x2, f0, f1, f2, inteiro, tol, prof):
        x1 = (x0 + x2) / 2
        fa, fb = f((x0 + x1) / 2), f((x1 + x2) / 2)
        esq, dir_ = simpson(x0, x1, f0, fa, f1), simpson(x1, x2, f1, fb, f2)
        if prof <= 0 or abs(esq + dir_ - inteiro) <= 15 * tol:
            return esq + dir_ + (esq + dir_ - inteiro) / 15
        return passo(x0, x1, f0, fa, f1, esq, tol / 2, prof - 1) + passo(x1, x2, f1, fb, f2, dir_, tol / 2, prof - 1)
    total = 0.0
    partes = 64
    largura = (b - a) / partes
    for k in range(partes):
        x0, x2 = a + k * largura, a + (k + 1) * largura
        f0, f1, f2 = f(x0), f((x0 + x2) / 2), f(x2)
        if not all(math.isfinite(v) for v in (f0, f1, f2)):
            raise A.ErroCalculo("A função não é finita no intervalo (integral imprópria)")
        total += passo(x0, x2, f0, f1, f2, simpson(x0, x2, f0, f1, f2), tol / partes, 40)
    if not math.isfinite(total):
        raise A.ErroCalculo("A integral não converge")
    return sinal * total


def limite(f, a):
    """lim x→a pela esquerda e pela direita (a pode ser ±inf). Devolve (esq, dir, valor ou None)."""
    def seq(lado):
        vals = []
        for k in range(3, 12):
            if math.isinf(a):
                x = math.copysign(10.0 ** (k - 3), a)
            else:
                x = a + lado * 10.0 ** (-k) * max(1.0, abs(a))
            v = f(x)
            vals.append(v)
        return vals

    def estimar(vals):
        fin = [v for v in vals if math.isfinite(v)]
        if len(fin) < 3:
            ult = vals[-1]
            return ult if math.isinf(ult) else math.nan
        if abs(fin[-1]) > 1e9 and abs(fin[-1]) > 10 * abs(fin[-3]):
            return math.copysign(math.inf, fin[-1])
        if abs(fin[-1] - fin[-2]) <= 1e-6 * max(1.0, abs(fin[-1])):
            v = fin[-1]
            if abs(v) < 1e-7:
                return 0.0
            r = round(v, 9)
            return r if abs(r - v) < 1e-8 else v
        return math.nan
    if math.isinf(a):
        v = estimar(seq(1))
        return v, v, (None if math.isnan(v) else v)
    e, d = estimar(seq(-1)), estimar(seq(1))
    igual = (not math.isnan(e) and not math.isnan(d) and
             (e == d or (math.isfinite(e) and abs(e - d) <= 1e-6 * max(1.0, abs(e)))))
    return e, d, (e if igual else None)
