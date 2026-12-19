"""Gurim Calculadora: avaliador de expressões (sem eval).

Analisador próprio (léxico + descendente recursivo) que monta uma árvore pequena de tuplas e a
avalia em três modos:

    "decimal"   contas do dia a dia, em Decimal (0,1 + 0,2 = 0,3); funções transcendentes em float
                arredondadas a 15 algarismos
    "float"     gráfico de função (rápido; erro vira NaN)
    "inteiro"   modo programador: inteiros com tamanho de palavra (8/16/32/64 bits), com ou sem sinal

Escrita aceita (pt-BR primeiro):
    vírgula ou ponto decimal (1,5 = 1.5); com os dois, o último é o decimal (1.234,56)
    ; separa argumentos: raiz(27; 3), log(8; 2), nCr(5; 2)
    + - − × * · ÷ / ^ ** mod %  ! ² ³ ⁻¹ (expoentes sobrescritos)  √ ∛  π φ τ e
    multiplicação implícita: 2π, 3(1+2), 2x, (1+2)(3+4)
    porcentagem: 200 + 10% = 220, 200 − 10% = 180, 200 × 10% = 20, 50% = 0,5
    programador: & | ⊕ ~ << >> and or xor not shl shr, 0x.. 0b.. 0o..

Uso:
    import gurim_calculadora_avaliador as A
    av = A.Avaliador(angulo="graus")
    valor = av.calcular("2 + 3 × 4")         # Decimal('14')
    A.formatar(valor, av.inexato)             # '14'
"""
import math
from decimal import (Context, Decimal, DivisionByZero, Inexact, InvalidOperation, Overflow,
                     ROUND_HALF_EVEN, localcontext)

PRECISAO = 34
DIGITOS_EXIBIDOS = 15
LIMITE_FATORIAL = 3000
LIMITE_BITS = 4096        # modo programador: contas intermediárias até 4096 bits

PI = Decimal("3.141592653589793238462643383279502884")
E = Decimal("2.718281828459045235360287471352662498")
PHI = Decimal("1.618033988749894848204586834365638118")

# Constantes físicas (CODATA 2018, as do SI são exatas). Nome: (valor, descrição)
CONSTANTES_FISICAS = {
    "c": ("299792458", "velocidade da luz (m/s)"),
    "g": ("9.80665", "gravidade padrão (m/s²)"),
    "G": ("6.67430E-11", "constante gravitacional (m³/kg·s²)"),
    "h": ("6.62607015E-34", "constante de Planck (J·s)"),
    "NA": ("6.02214076E23", "número de Avogadro (1/mol)"),
    "kB": ("1.380649E-23", "constante de Boltzmann (J/K)"),
    "R": ("8.314462618", "constante dos gases (J/mol·K)"),
    "qe": ("1.602176634E-19", "carga do elétron (C)"),
    "me": ("9.1093837015E-31", "massa do elétron (kg)"),
    "atm": ("101325", "atmosfera padrão (Pa)"),
}
CONSTANTES = {"pi": PI, "π": PI, "e": E, "phi": PHI, "φ": PHI, "tau": 2 * PI, "τ": 2 * PI}
CONSTANTES.update({k: Decimal(v) for k, (v, _d) in CONSTANTES_FISICAS.items()})

# nome digitado -> nome interno (pt e en)
FUNCOES = {
    "sin": "sin", "sen": "sin", "cos": "cos", "tan": "tan", "tg": "tan",
    "asin": "asin", "asen": "asin", "arcsin": "asin", "arcsen": "asin",
    "acos": "acos", "arccos": "acos", "atan": "atan", "atg": "atan", "arctan": "atan", "arctg": "atan",
    "sinh": "sinh", "senh": "sinh", "cosh": "cosh", "tanh": "tanh", "tgh": "tanh",
    "asinh": "asinh", "asenh": "asinh", "acosh": "acosh", "atanh": "atanh",
    "sqrt": "sqrt", "raiz": "raiz", "root": "raiz", "√": "sqrt", "cbrt": "cbrt", "∛": "cbrt",
    "ln": "ln", "log": "log", "log10": "log10", "log2": "log2", "exp": "exp",
    "abs": "abs", "piso": "floor", "floor": "floor", "teto": "ceil", "ceil": "ceil",
    "arred": "round", "round": "round", "trunc": "trunc", "int": "trunc",
    "fat": "fact", "fact": "fact", "gama": "gamma", "gamma": "gamma",
    "ncr": "ncr", "comb": "ncr", "npr": "npr", "perm": "npr",
    "mdc": "gcd", "gcd": "gcd", "mmc": "lcm", "lcm": "lcm", "max": "max", "min": "min",
    "media": "mean", "média": "mean", "mean": "mean",
}
PALAVRAS_OPERADORES = {"mod": "mod", "and": "&", "or": "|", "xor": "⊕", "not": "~", "shl": "<<", "shr": ">>"}
VARIAVEIS_PADRAO = ("ans", "mem", "x")

SOBRESCRITO = {"⁰": "0", "¹": "1", "²": "2", "³": "3", "⁴": "4", "⁵": "5", "⁶": "6", "⁷": "7",
               "⁸": "8", "⁹": "9", "⁻": "-"}
SUBSTITUI = {"×": "*", "·": "*", "∙": "*", "÷": "/", "−": "-", "–": "-", "∧": "&", "∨": "|", "¬": "~",
             " ": " ", " ": " ", " ": " "}

_DIG = frozenset("0123456789")
_ALFANUM = frozenset("0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ")

ANGULOS = {"graus": PI / 180, "rad": Decimal(1), "grad": PI / 200}


PRECISOES = {15: 34, 32: 50, 100: 110}     # algarismos exibidos -> precisão interna


def _pi(prec):
    """π com prec algarismos (Machin: 16·atan(1/5) − 4·atan(1/239))."""
    with localcontext(Context(prec=prec + 10)):
        def atan_inv(x):
            x = Decimal(x)
            soma, termo, x2, n, sinal = Decimal(0), 1 / x, x * x, 1, 1
            while True:
                t = termo / n
                if t == 0 or t.adjusted() < -(prec + 12):
                    return soma
                soma += sinal * t
                termo /= x2
                n += 2
                sinal = -sinal
        return +(16 * atan_inv(5) - 4 * atan_inv(239))


def definir_precisao(digitos):
    """15, 32 ou 100 algarismos exibidos. Contas exatas usam a precisão interna correspondente;
    funções transcendentes (sin, ln…) continuam com 15 algarismos corretos."""
    global PRECISAO, DIGITOS_EXIBIDOS, PI, E, PHI
    digitos = digitos if digitos in PRECISOES else 15
    DIGITOS_EXIBIDOS, PRECISAO = digitos, PRECISOES[digitos]
    if digitos == 15:
        PI = Decimal("3.141592653589793238462643383279502884")
        E = Decimal("2.718281828459045235360287471352662498")
        PHI = Decimal("1.618033988749894848204586834365638118")
    else:
        with localcontext(Context(prec=PRECISAO + 5)):
            PI = +_pi(PRECISAO + 5)
            E = Decimal(1).exp()
            PHI = (1 + Decimal(5).sqrt()) / 2
    CONSTANTES.update({"pi": PI, "π": PI, "e": E, "phi": PHI, "φ": PHI, "tau": 2 * PI, "τ": 2 * PI})
    ANGULOS.update({"graus": PI / 180, "grad": PI / 200})
    return digitos


class ErroCalculo(Exception):
    """Erro com mensagem pronta para mostrar ao usuário."""


def _contexto():
    return Context(prec=PRECISAO, rounding=ROUND_HALF_EVEN, Emax=999999, Emin=-999999,
                   traps=[InvalidOperation, DivisionByZero, Overflow])


# ------------------------------------------------------------------ léxico
def _numero_decimal(txt):
    """'1.234,56' -> '1234.56'. Com um só tipo de separador repetido, ele agrupa milhares."""
    v, p = txt.count(","), txt.count(".")
    if v and p:
        dec = "," if txt.rfind(",") > txt.rfind(".") else "."
        sep = "." if dec == "," else ","
        if txt.count(dec) > 1:
            raise ErroCalculo(f"Número inválido: {txt}")
        txt = txt.replace(sep, "").replace(dec, ".")
    elif v > 1 or p > 1:
        sep = "," if v else "."
        grupos = txt.split(sep)
        if not grupos[0] or len(grupos[0]) > 3 or any(len(g) != 3 for g in grupos[1:]):
            raise ErroCalculo(f"Número inválido: {txt}")
        txt = txt.replace(sep, "")
    else:
        txt = txt.replace(",", ".")
    if txt == ".":
        raise ErroCalculo("Número inválido")
    return txt


def _nomes_conhecidos(variaveis):
    return set(FUNCOES) | set(CONSTANTES) | set(PALAVRAS_OPERADORES) | set(variaveis)


def _quebrar_nome(nome, conhecidos):
    """'xsin' -> ['x', 'sin'], '2pix' -> já sem o 2: 'pix' -> ['pi', 'x']. None se não der."""
    partes, i = [], 0
    baixos = {k.lower(): k for k in conhecidos}
    while i < len(nome):
        for fim in range(len(nome), i, -1):
            pedaco = nome[i:fim]
            if pedaco in conhecidos or (pedaco.lower() in baixos and pedaco.lower() in FUNCOES):
                partes.append(pedaco)
                i = fim
                break
        else:
            return None
    return partes


def lexico(texto, base=10, programador=False, variaveis=VARIAVEIS_PADRAO):
    """Lista de (tipo, valor): num, nome, op, (, ), ;"""
    t = "".join(SUBSTITUI.get(ch, ch) for ch in texto)
    conhecidos = _nomes_conhecidos(variaveis)
    toks, i, n = [], 0, len(t)
    digitos = "0123456789abcdefABCDEF"[: base if base <= 10 else 10 + (base - 10) * 2] if programador else ""
    while i < n:
        ch = t[i]
        if ch.isspace():
            i += 1
            continue
        if ch in SOBRESCRITO:                      # x² x⁻¹: potência
            j = i
            while j < n and t[j] in SOBRESCRITO:
                j += 1
            exp = "".join(SOBRESCRITO[c] for c in t[i:j])
            if exp.lstrip("-") == "":
                raise ErroCalculo("Expoente incompleto")
            toks.append(("op", "^"))
            toks.append(("(", "("))
            if exp.startswith("-"):
                toks.append(("op", "-"))
                exp = exp.lstrip("-")
            toks.append(("num", exp if not programador else int(exp)))
            toks.append((")", ")"))
            i = j
            continue
        # prefixos 0x 0b 0o (inteiros, em qualquer modo)
        if ch == "0" and i + 1 < n and t[i + 1] in "xXbBoO" and i + 2 < n and t[i + 2] in _ALFANUM:
            b = {"x": 16, "b": 2, "o": 8}[t[i + 1].lower()]
            j = i + 2
            while j < n and (t[j] in _ALFANUM or t[j] == "_"):
                j += 1
            try:
                v = int(t[i + 2:j].replace("_", ""), b)
            except ValueError:
                raise ErroCalculo(f"Número inválido: {t[i:j]}") from None
            toks.append(("num", v if programador else str(v)))
            i = j
            continue
        if programador:
            if ch in _ALFANUM or ch == "_":
                j = i
                while j < n and (t[j] in _ALFANUM or t[j] == "_"):
                    j += 1
                palavra = t[i:j]
                baixo = palavra.lower()
                if baixo in PALAVRAS_OPERADORES:
                    toks.append(("op", PALAVRAS_OPERADORES[baixo]))
                elif all(c in digitos for c in palavra):
                    toks.append(("num", int(palavra, base)))
                elif baixo in FUNCOES or palavra in variaveis:
                    toks.append(("nome", baixo if baixo in FUNCOES else palavra))
                elif all(c in "0123456789abcdefABCDEF" for c in palavra):
                    raise ErroCalculo(f"“{palavra}” não é um número na base {base}")
                else:
                    raise ErroCalculo(f"Nome desconhecido: {palavra}")
                i = j
                continue
            if ch in ",.":
                raise ErroCalculo("O modo programador só usa números inteiros")
        else:
            if ch in _DIG or (ch in ",." and i + 1 < n and t[i + 1] in _DIG):
                j = i
                while j < n and (t[j] in _DIG or t[j] in ",."):
                    j += 1
                txt = t[i:j]
                if txt.count(",") + txt.count(".") == 1:
                    txt = txt.rstrip(",.")          # "1," = 1 (vírgula digitada, número ainda sem casas)
                num = _numero_decimal(txt)
                # notação científica só com E maiúsculo (e minúsculo é o número de Euler)
                if j < n and t[j] == "E" and (j + 1 < n and (t[j + 1] in _DIG or
                                                              (t[j + 1] in "+-" and j + 2 < n and t[j + 2] in _DIG))):
                    k = j + 1
                    if t[k] in "+-":
                        k += 1
                    while k < n and t[k] in _DIG:
                        k += 1
                    num += t[j:k]
                    j = k
                toks.append(("num", num))
                i = j
                continue
            if ch.isalpha() or ch in "πφτ_":
                j = i
                while j < n and (t[j].isalpha() or t[j] in "πφτ_"):
                    j += 1
                palavra = t[i:j]
                # log2, log10, atan2...: nome conhecido com dígitos no fim
                k = j
                while k < n and t[k] in _DIG:
                    k += 1
                if k > j and t[i:k].lower() in FUNCOES:
                    palavra, j = t[i:k], k
                partes = [palavra] if palavra in conhecidos or palavra.lower() in FUNCOES \
                    or palavra.lower() in PALAVRAS_OPERADORES else _quebrar_nome(palavra, conhecidos)
                if partes is None:
                    raise ErroCalculo(f"Nome desconhecido: {palavra}")
                for p in partes:
                    if p.lower() in PALAVRAS_OPERADORES and p not in variaveis:
                        toks.append(("op", PALAVRAS_OPERADORES[p.lower()]))
                    elif p in CONSTANTES or p in variaveis:
                        toks.append(("nome", p))
                    else:
                        toks.append(("nome", p.lower()))
                i = j
                continue
        if ch in "√∛":
            toks.append(("nome", ch))
            i += 1
            continue
        dois = t[i:i + 2]
        if dois in ("**", "<<", ">>"):
            toks.append(("op", {"**": "^", "<<": "<<", ">>": ">>"}[dois]))
            i += 2
            continue
        if ch in "+-*/^%!&|~⊕":
            toks.append(("op", ch))
        elif ch in "([{":
            toks.append(("(", "("))
        elif ch in ")]}":
            toks.append((")", ")"))
        elif ch == ";":
            toks.append((";", ";"))
        elif ch in ",.":
            raise ErroCalculo("Use ; para separar os argumentos")
        else:
            raise ErroCalculo(f"Símbolo desconhecido: {ch}")
        i += 1
    return toks


# ------------------------------------------------------------------ análise
class _Analisador:
    def __init__(self, toks):
        self.toks, self.i = toks, 0

    def ver(self, k=0):
        j = self.i + k
        return self.toks[j] if j < len(self.toks) else (None, None)

    def pegar(self):
        tk = self.ver()
        self.i += 1
        return tk

    def eh_op(self, *ops):
        tipo, val = self.ver()
        return tipo == "op" and val in ops

    def tudo(self):
        if not self.toks:
            raise ErroCalculo("Expressão vazia")
        no = self.expr()
        if self.i < len(self.toks):
            tipo, val = self.ver()
            if tipo == ")":
                raise ErroCalculo("Parêntese fechado sem abrir")
            if tipo == ";":
                raise ErroCalculo("“;” fora de uma função")
            raise ErroCalculo(f"Não esperava “{val}” aqui")
        return no

    def _binario(self, ops, prox):
        no = prox()
        while self.eh_op(*ops):
            op = self.pegar()[1]
            no = ("bin", op, no, prox())
        return no

    def expr(self):
        return self._binario(("|",), self.xor)

    def xor(self):
        return self._binario(("⊕",), self.e_bit)

    def e_bit(self):
        return self._binario(("&",), self.desloc)

    def desloc(self):
        return self._binario(("<<", ">>"), self.soma)

    def soma(self):
        no = self.termo()
        while self.eh_op("+", "-"):
            op = self.pegar()[1]
            dir_ = self.termo()
            if dir_[0] == "pct":               # 200 + 10% = 220
                no = ("pctsoma", op, no, dir_[1])
            else:
                no = ("bin", op, no, dir_)
        return no

    def _comeca_primario(self):
        tipo, _v = self.ver()
        return tipo in ("nome", "(", "num")

    def termo(self):
        no = self.unario()
        while True:
            if self.eh_op("*", "/", "mod"):
                op = self.pegar()[1]
                no = ("bin", op, no, self.unario())
            elif self.ver()[0] in ("nome", "("):        # multiplicação implícita
                no = ("bin", "*", no, self.unario())
            elif self.ver()[0] == "num" and self.toks[self.i - 1][0] == ")":
                no = ("bin", "*", no, self.unario())
            else:
                return no

    def unario(self):
        if self.eh_op("-"):
            self.pegar()
            return ("neg", self.unario())
        if self.eh_op("+"):
            self.pegar()
            return self.unario()
        if self.eh_op("~"):
            self.pegar()
            return ("not", self.unario())
        return self.potencia()

    def potencia(self):
        base = self.posfixo()
        if self.eh_op("^"):
            self.pegar()
            if self.ver()[0] is None:
                raise ErroCalculo("Expoente incompleto")
            return ("bin", "^", base, self.unario())      # à direita: 2^3^2 = 2^9
        return base

    def posfixo(self):
        no = self.primario()
        while self.eh_op("!", "%"):
            op = self.pegar()[1]
            no = ("fact", no) if op == "!" else ("pct", no)
        return no

    def primario(self):
        tipo, val = self.pegar()
        if tipo == "num":
            return ("num", val)
        if tipo == "(":
            if self.ver()[0] == ")":
                raise ErroCalculo("Parênteses vazios")
            no = self.expr()
            if self.ver()[0] == ")":
                self.pegar()
            elif self.ver()[0] is not None:
                raise ErroCalculo("Falta fechar um parêntese")
            # parêntese aberto no fim: fecha sozinho (como nas calculadoras de mão)
            return no
        if tipo == "nome":
            if val in FUNCOES:
                nome = FUNCOES[val]
                if self.ver()[0] == "(":
                    self.pegar()
                    args = []
                    if self.ver()[0] == ")":
                        raise ErroCalculo(f"{val}() precisa de um valor")
                    while True:
                        args.append(self.expr())
                        if self.ver()[0] == ";":
                            self.pegar()
                            continue
                        break
                    if self.ver()[0] == ")":
                        self.pegar()
                    elif self.ver()[0] == "num":
                        raise ErroCalculo("Use ; para separar os argumentos")
                    elif self.ver()[0] is not None:
                        raise ErroCalculo("Falta fechar um parêntese")
                    return ("call", nome, args)
                if self.ver()[0] is None:
                    raise ErroCalculo(f"Falta o valor de {val}")
                return ("call", nome, [self.unario()])       # sin 30, √9, ∛−8
            return ("var", val)
        if tipo is None:
            raise ErroCalculo("Expressão incompleta")
        if tipo == ")":
            raise ErroCalculo("Parêntese fechado sem abrir")
        if tipo == ";":
            raise ErroCalculo("“;” fora de lugar")
        raise ErroCalculo(f"Não esperava “{val}” aqui")


def analisar(texto, base=10, programador=False, variaveis=VARIAVEIS_PADRAO):
    return _Analisador(lexico(texto, base, programador, variaveis)).tudo()


# ------------------------------------------------------------------ avaliação
_ARGS = {"raiz": (2, 2), "log": (1, 2), "ncr": (2, 2), "npr": (2, 2), "gcd": (2, 99), "lcm": (2, 99),
         "max": (1, 99), "min": (1, 99), "mean": (1, 99), "round": (1, 2)}


def _de_float(x, trig=False):
    if math.isnan(x):
        raise ErroCalculo("Fora do domínio da função")
    if math.isinf(x):
        raise ErroCalculo("Número grande demais")
    if trig and abs(x) < 1e-14:
        return Decimal(0)
    return Decimal(format(x, ".15g"))


def _inteiro(v, nome):
    if v != v.to_integral_value():
        raise ErroCalculo(f"{nome} só aceita números inteiros")
    return int(v)


class Avaliador:
    """modo "decimal" | "float" | "inteiro"; angulo "graus" | "rad" | "grad" (decimal e float)."""

    def __init__(self, modo="decimal", angulo="graus", base=10, bits=64, sinal=True):
        self.modo, self.angulo, self.base, self.bits, self.sinal = modo, angulo, base, bits, sinal
        self.variaveis = {"ans": Decimal(0) if modo == "decimal" else 0, "mem": Decimal(0) if modo == "decimal" else 0}
        self.inexato = False

    # -- público
    def analisar(self, texto):
        return analisar(texto, self.base, self.modo == "inteiro", tuple(self.variaveis) + ("x",))

    def calcular(self, texto):
        return self.avaliar(self.analisar(texto))

    def avaliar(self, arvore, **vars_extra):
        self.inexato = False
        if self.modo == "float":
            return self._f(arvore, vars_extra)
        if self.modo == "inteiro":
            v = self._i(arvore, vars_extra)
            return self.ajustar_palavra(v)
        with localcontext(_contexto()) as ctx:
            try:
                v = self._d(arvore, vars_extra)
                v = +v
            except DivisionByZero:
                raise ErroCalculo("Divisão por zero") from None
            except Overflow:
                raise ErroCalculo("Número grande demais") from None
            except InvalidOperation:
                raise ErroCalculo("Conta impossível (fora do domínio)") from None
            except (OverflowError, MemoryError):
                raise ErroCalculo("Número grande demais") from None
            if ctx.flags[Inexact]:
                self.inexato = True
        if v.is_zero():
            v = Decimal(0)        # sem -0
        return v

    def ajustar_palavra(self, v):
        mascara = (1 << self.bits) - 1
        v &= mascara
        if self.sinal and v >> (self.bits - 1):
            v -= 1 << self.bits
        return v

    # -- decimal
    def _d(self, no, ext):
        k = no[0]
        if k == "num":
            return Decimal(no[1])
        if k == "var":
            nome = no[1]
            if nome in ext:
                return Decimal(ext[nome])
            if nome in self.variaveis:
                return Decimal(self.variaveis[nome])
            if nome in CONSTANTES:
                return CONSTANTES[nome]
            raise ErroCalculo(f"“{nome}” não tem valor aqui")
        if k == "neg":
            return -self._d(no[1], ext)
        if k == "pct":
            return self._d(no[1], ext) / 100
        if k == "pctsoma":
            a, p = self._d(no[2], ext), self._d(no[3], ext) / 100
            return a * (1 + p) if no[1] == "+" else a * (1 - p)
        if k == "fact":
            return self._fatorial(self._d(no[1], ext))
        if k == "not":
            raise ErroCalculo("Operação de bits: use o modo Programador")
        if k == "bin":
            op = no[1]
            if op in ("&", "|", "⊕", "<<", ">>"):
                raise ErroCalculo("Operação de bits: use o modo Programador")
            a, b = self._d(no[2], ext), self._d(no[3], ext)
            if op == "+":
                return a + b
            if op == "-":
                return a - b
            if op == "*":
                return a * b
            if op == "/":
                if b.is_zero():
                    raise ErroCalculo("Divisão por zero")
                return a / b
            if op == "mod":
                if b.is_zero():
                    raise ErroCalculo("Divisão por zero")
                r = a % b
                return r + b if r and (r < 0) != (b < 0) else r     # resto com o sinal do divisor
            if op == "^":
                return self._potencia(a, b)
        if k == "call":
            return self._funcao_d(no[1], [self._d(x, ext) for x in no[2]])
        raise ErroCalculo("Expressão inválida")

    def _potencia(self, a, b):
        if a.is_zero() and b < 0:
            raise ErroCalculo("Divisão por zero")
        if b == b.to_integral_value():
            if abs(b) > 100000 and abs(a) != 1 and not a.is_zero():
                # 2^1000000: o resultado não cabe; Decimal resolve pelo expoente
                if abs(a) > 1 and b > 0 and b * abs(a).log10() > 999999:
                    raise ErroCalculo("Número grande demais")
            return a ** int(b)
        if a < 0:
            # raiz ímpar de negativo: (-8)^(1/3)
            inv = 1 / b
            if inv == inv.to_integral_value() and int(inv) % 2:
                return -((-a) ** b)
            raise ErroCalculo("Resultado complexo (base negativa)")
        return a ** b

    def _fatorial(self, v):
        if v == v.to_integral_value():
            if v < 0:
                raise ErroCalculo("Fatorial de negativo não existe")
            if v > LIMITE_FATORIAL:
                raise ErroCalculo(f"Fatorial grande demais (até {LIMITE_FATORIAL})")
            return Decimal(math.factorial(int(v)))
        if v > 170:
            raise ErroCalculo("Número grande demais")
        self.inexato = True
        return _de_float(math.gamma(float(v) + 1))

    def _para_rad(self, v):
        if self.angulo == "graus":
            v = v % 360
        elif self.angulo == "grad":
            v = v % 400
        return float(v * ANGULOS[self.angulo])

    def _de_rad(self, x):
        fator = {"graus": 180 / math.pi, "grad": 200 / math.pi}.get(self.angulo, 1.0)
        return _de_float(x * fator)

    def _funcao_d(self, f, args):
        mn, mx = _ARGS.get(f, (1, 1))
        if not mn <= len(args) <= mx:
            raise ErroCalculo(f"{f}() pede {mn} valor(es)" if mn == mx else f"{f}() pede de {mn} a {mx} valores")
        x = args[0]
        if f in ("sin", "cos", "tan"):
            if self.angulo != "rad":
                volta = 360 if self.angulo == "graus" else 400
                r = x % volta
                quarto = volta // 4
                if r % quarto == 0:                         # 0, 90, 180, 270: exatos
                    q = int(r // quarto)
                    tab = {"sin": (0, 1, 0, -1), "cos": (1, 0, -1, 0), "tan": (0, None, 0, None)}[f][q]
                    if tab is None:
                        raise ErroCalculo("Tangente indefinida neste ângulo")
                    return Decimal(tab)
            rad = self._para_rad(x)
            self.inexato = True
            if f == "tan" and abs(math.cos(rad)) < 1e-15:
                raise ErroCalculo("Tangente indefinida neste ângulo")
            return _de_float(getattr(math, f)(rad), trig=True)
        if f in ("asin", "acos", "atan"):
            if f != "atan" and not -1 <= x <= 1:
                raise ErroCalculo(f"{f}() só aceita valores de −1 a 1")
            self.inexato = True
            return self._de_rad(getattr(math, f)(float(x)))
        if f in ("sinh", "cosh", "tanh", "asinh", "acosh", "atanh", "gamma"):
            self.inexato = True
            try:
                return _de_float(getattr(math, f)(float(x)), trig=f in ("sinh", "tanh", "asinh", "atanh"))
            except (ValueError, OverflowError):
                raise ErroCalculo("Fora do domínio da função") from None
        if f == "sqrt":
            if x < 0:
                raise ErroCalculo("Raiz de negativo: resultado complexo")
            return x.sqrt()
        if f == "cbrt":
            return self._raiz(x, Decimal(3))
        if f == "raiz":
            return self._raiz(x, args[1])
        if f in ("ln", "log", "log10", "log2"):
            if x <= 0:
                raise ErroCalculo("Logaritmo só de números positivos")
            if f == "ln":
                return x.ln()
            if f == "log2":
                return self._log_exato(x, Decimal(2))
            if f == "log" and len(args) == 2:
                b = args[1]
                if b <= 0 or b == 1:
                    raise ErroCalculo("Base de logaritmo inválida")
                return self._log_exato(x, b)
            return x.log10()
        if f == "exp":
            return x.exp()
        if f == "abs":
            return abs(x)
        if f == "floor":
            return x.to_integral_value(rounding="ROUND_FLOOR")
        if f == "ceil":
            return x.to_integral_value(rounding="ROUND_CEILING")
        if f == "trunc":
            return x.to_integral_value(rounding="ROUND_DOWN")
        if f == "round":
            casas = _inteiro(args[1], "arred") if len(args) == 2 else 0
            return x.quantize(Decimal(1).scaleb(-casas), rounding="ROUND_HALF_UP")
        if f == "fact":
            return self._fatorial(x)
        if f in ("ncr", "npr"):
            n, r = _inteiro(x, f), _inteiro(args[1], f)
            if n < 0 or r < 0 or r > n:
                raise ErroCalculo(f"{f}(n; r) pede 0 ≤ r ≤ n")
            if n > 100000:
                raise ErroCalculo("Número grande demais")
            return Decimal(math.comb(n, r) if f == "ncr" else math.perm(n, r))
        if f in ("gcd", "lcm"):
            ns = [_inteiro(a, "mdc" if f == "gcd" else "mmc") for a in args]
            return Decimal(math.gcd(*ns) if f == "gcd" else math.lcm(*ns))
        if f == "max":
            return max(args)
        if f == "min":
            return min(args)
        if f == "mean":
            return sum(args, Decimal(0)) / len(args)
        raise ErroCalculo(f"Função desconhecida: {f}")

    def _raiz(self, x, n):
        if n.is_zero():
            raise ErroCalculo("Raiz de índice zero")
        neg = x < 0
        if neg:
            if n != n.to_integral_value() or int(n) % 2 == 0:
                raise ErroCalculo("Raiz par de negativo: resultado complexo")
        a = abs(x)
        r = a ** (1 / n)
        # raiz exata quando existir (∛27 = 3, não 3,000…01)
        if n == n.to_integral_value():
            inteiro = r.to_integral_value()
            if inteiro ** int(n) == a:
                r = inteiro
        return -r if neg else r

    def _log_exato(self, x, b):
        r = x.ln() / b.ln()
        perto = r.to_integral_value()
        if abs(r - perto) < Decimal("1E-30") and b ** int(perto) == x:
            return perto
        return r

    # -- float (gráfico)
    def _f(self, no, ext):
        try:
            return self._f2(no, ext)
        except (ErroCalculo, ArithmeticError, ValueError, OverflowError, TypeError):
            return math.nan

    def _f2(self, no, ext):
        k = no[0]
        if k == "num":
            return float(no[1])
        if k == "var":
            nome = no[1]
            if nome in ext:
                return ext[nome]
            if nome in self.variaveis:
                return float(self.variaveis[nome])
            if nome in CONSTANTES:
                return float(CONSTANTES[nome])
            raise ErroCalculo(nome)
        if k == "neg":
            return -self._f2(no[1], ext)
        if k == "pct":
            return self._f2(no[1], ext) / 100
        if k == "pctsoma":
            a, p = self._f2(no[2], ext), self._f2(no[3], ext) / 100
            return a * (1 + p) if no[1] == "+" else a * (1 - p)
        if k == "fact":
            return math.gamma(self._f2(no[1], ext) + 1)
        if k == "bin":
            a, b = self._f2(no[2], ext), self._f2(no[3], ext)
            op = no[1]
            if op == "+":
                return a + b
            if op == "-":
                return a - b
            if op == "*":
                return a * b
            if op == "/":
                return a / b
            if op == "mod":
                return a % b
            if op == "^":
                if a < 0 and b != int(b):
                    inv = 1 / b
                    if abs(inv - round(inv)) < 1e-12 and int(round(inv)) % 2:
                        return -((-a) ** b)
                    return math.nan
                r = a ** b
                return r if isinstance(r, float) else math.nan
            raise ErroCalculo(op)
        if k == "call":
            f, args = no[1], [self._f2(x, ext) for x in no[2]]
            x = args[0]
            if f in ("sin", "cos", "tan"):
                return getattr(math, f)(x * float(ANGULOS[self.angulo]))
            if f in ("asin", "acos", "atan"):
                return getattr(math, f)(x) / float(ANGULOS[self.angulo])
            if f in ("sinh", "cosh", "tanh", "asinh", "acosh", "atanh", "gamma", "exp", "floor", "ceil", "trunc"):
                return float(getattr(math, f)(x))
            if f == "sqrt":
                return math.sqrt(x)
            if f == "cbrt":
                return math.copysign(abs(x) ** (1 / 3), x)
            if f == "raiz":
                n = args[1]
                if x < 0 and int(n) == n and int(n) % 2:
                    return -((-x) ** (1 / n))
                return x ** (1 / n)
            if f == "ln":
                return math.log(x)
            if f == "log":
                return math.log(x, args[1]) if len(args) == 2 else math.log10(x)
            if f == "log10":
                return math.log10(x)
            if f == "log2":
                return math.log2(x)
            if f == "abs":
                return abs(x)
            if f == "round":
                return float(round(x, int(args[1]) if len(args) == 2 else 0))
            if f == "fact":
                return math.gamma(x + 1)
            if f == "max":
                return max(args)
            if f == "min":
                return min(args)
            if f == "mean":
                return sum(args) / len(args)
            if f in ("ncr", "npr", "gcd", "lcm"):
                return float(self._funcao_d(f, [Decimal(repr(a)) for a in args]))
        raise ErroCalculo("?")

    # -- inteiro (programador)
    def _i(self, no, ext):
        k = no[0]
        if k == "num":
            v = no[1]
            if not isinstance(v, int):
                d = Decimal(v)
                if d != d.to_integral_value():
                    raise ErroCalculo("O modo programador só usa números inteiros")
                v = int(d)
            return v
        if k == "var":
            nome = no[1]
            v = ext.get(nome, self.variaveis.get(nome))
            if v is None:
                raise ErroCalculo(f"“{nome}” não vale no modo programador")
            return int(v)
        if k == "neg":
            return -self._i(no[1], ext)
        if k == "not":
            return ~self._i(no[1], ext)
        if k in ("pct", "pctsoma"):
            raise ErroCalculo("Porcentagem não vale no modo programador")
        if k == "fact":
            v = self._i(no[1], ext)
            if v < 0:
                raise ErroCalculo("Fatorial de negativo não existe")
            if v > 1000:
                raise ErroCalculo("Número grande demais")
            return math.factorial(v)
        if k == "bin":
            op, a, b = no[1], self._i(no[2], ext), self._i(no[3], ext)
            if op == "+":
                r = a + b
            elif op == "-":
                r = a - b
            elif op == "*":
                r = a * b
            elif op in ("/", "mod"):
                if b == 0:
                    raise ErroCalculo("Divisão por zero")
                q = abs(a) // abs(b) * (1 if (a < 0) == (b < 0) else -1)   # trunca para zero (como em C)
                r = q if op == "/" else a - b * q
            elif op == "^":
                if b < 0:
                    raise ErroCalculo("Expoente negativo não vale no modo programador")
                if a not in (0, 1, -1) and b * max(abs(a).bit_length(), 1) > LIMITE_BITS:
                    raise ErroCalculo("Número grande demais")
                r = a ** b
            elif op == "&":
                r = a & b
            elif op == "|":
                r = a | b
            elif op == "⊕":
                r = a ^ b
            elif op in ("<<", ">>"):
                if b < 0:
                    raise ErroCalculo("Deslocamento negativo")
                if b > LIMITE_BITS:
                    raise ErroCalculo("Deslocamento grande demais")
                if op == "<<":
                    r = a << b
                else:
                    # deslocamento lógico sem sinal, aritmético com sinal
                    r = (a if self.sinal else a & ((1 << self.bits) - 1)) >> b
            else:
                raise ErroCalculo(f"Operador inválido: {op}")
            if r.bit_length() > LIMITE_BITS:
                raise ErroCalculo("Número grande demais")
            return r
        if k == "call":
            f, args = no[1], [self._i(x, ext) for x in no[2]]
            if f == "abs":
                return abs(args[0])
            if f == "gcd":
                return math.gcd(*args)
            if f == "lcm":
                return math.lcm(*args)
            if f == "max":
                return max(args)
            if f == "min":
                return min(args)
            if f == "fact":
                return self._i(("fact", ("num", args[0])), ext)
            raise ErroCalculo(f"{f}() não vale no modo programador")
        raise ErroCalculo("Expressão inválida")


# ------------------------------------------------------------------ formatação
def arredondar(v, digitos=DIGITOS_EXIBIDOS):
    with localcontext(Context(prec=digitos, rounding=ROUND_HALF_EVEN, Emax=999999, Emin=-999999)):
        return +v


def _agrupar(inteiro, sep="."):
    s = []
    while len(inteiro) > 3:
        s.insert(0, inteiro[-3:])
        inteiro = inteiro[:-3]
    s.insert(0, inteiro)
    return sep.join(s)


_SUP = str.maketrans("0123456789-", "⁰¹²³⁴⁵⁶⁷⁸⁹⁻")


def formatar(v, inexato=False, agrupar=True, digitos=None):
    """Decimal -> texto pt-BR: '1.234,5' (agrupar) ou '1234,5'. Muito grande/pequeno: '1,5×10²⁰'.
    Com inexato (dízima, raiz, trigonometria) mostra até 15 algarismos significativos."""
    if not isinstance(v, Decimal):
        v = Decimal(v)
    if not v.is_finite():
        return "—"
    if v.is_zero():
        return "0"
    if inexato or digitos:
        v = arredondar(v, digitos or DIGITOS_EXIBIDOS)
    v = v.normalize(_contexto())
    exp = v.adjusted()
    if -10 < exp < 21:
        txt = format(v, "f")
        sinal = "−" if txt.startswith("-") else ""
        txt = txt.lstrip("-")
        inteiro, _p, frac = txt.partition(".")
        if agrupar:
            inteiro = _agrupar(inteiro)
        return sinal + inteiro + ("," + frac if frac else "")
    mant = v.scaleb(-exp, _contexto()).normalize(_contexto())
    m = format(mant, "f").replace("-", "−").replace(".", ",")
    return f"{m}×10{str(exp).translate(_SUP)}"


def para_expressao(v, inexato=False):
    """Texto para voltar à expressão (sem agrupar milhares; com 15 algarismos se inexato)."""
    return formatar(v, inexato, agrupar=False)


def formatar_base(v, base, bits=64, agrupar=True):
    """Inteiro na base pedida; negativo em complemento de dois no tamanho da palavra (exceto decimal)."""
    if base == 10:
        txt = str(abs(v))
        return ("−" if v < 0 else "") + (_agrupar(txt) if agrupar else txt)
    if v < 0:
        v &= (1 << bits) - 1
    txt = {16: f"{v:X}", 8: f"{v:o}", 2: f"{v:b}"}[base]
    if not agrupar:
        return txt
    passo = 4 if base in (2, 16) else 3
    if base == 2:
        txt = txt.zfill(-(-len(txt) // 4) * 4)
    grupos = []
    while txt:
        grupos.insert(0, txt[-passo:])
        txt = txt[:-passo]
    return " ".join(grupos)
