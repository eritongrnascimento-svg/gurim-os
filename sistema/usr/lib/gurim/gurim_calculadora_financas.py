"""Gurim Calculadora: contas financeiras simples, em Decimal.

Taxas entram em porcentagem (1,5 = 1,5 %). Períodos: "mes" ou "ano".
"""
from decimal import Decimal, ROUND_HALF_UP, localcontext

import gurim_calculadora_avaliador as A

CENTAVO = Decimal("0.01")
UM = Decimal(1)


def taxa_no_periodo(taxa_pct, unidade_taxa, unidade_periodo, composta=True):
    """Taxa (fração) na unidade do período. Composta: equivalente ((1+i)^12 − 1); simples: proporcional."""
    i = Decimal(taxa_pct) / 100
    if unidade_taxa == unidade_periodo:
        return i
    with localcontext() as c:
        c.prec = A.PRECISAO
        if unidade_taxa == "ano" and unidade_periodo == "mes":
            return (UM + i) ** (UM / 12) - 1 if composta else i / 12
        return (UM + i) ** 12 - 1 if composta else i * 12


def juros_simples(capital, taxa_pct, periodos, unidade_taxa="mes", unidade_periodo="mes"):
    i = taxa_no_periodo(taxa_pct, unidade_taxa, unidade_periodo, composta=False)
    with localcontext() as c:
        c.prec = A.PRECISAO
        juros = capital * i * periodos
        return {"montante": capital + juros, "juros": juros}


def juros_compostos(capital, taxa_pct, periodos, aporte=Decimal(0), unidade_taxa="mes", unidade_periodo="mes"):
    """Montante com aporte no fim de cada período."""
    i = taxa_no_periodo(taxa_pct, unidade_taxa, unidade_periodo)
    with localcontext() as c:
        c.prec = A.PRECISAO
        fator = (UM + i) ** periodos
        if i.is_zero():
            serie = aporte * periodos
        else:
            serie = aporte * (fator - 1) / i
        montante = capital * fator + serie
        investido = capital + aporte * periodos
        return {"montante": montante, "juros": montante - investido, "investido": investido}


def price(valor, taxa_pct, parcelas, unidade_taxa="mes"):
    """Tabela Price (parcelas iguais). Devolve parcela, total, juros e a tabela de amortização."""
    n = int(parcelas)
    if n <= 0:
        raise A.ErroCalculo("Número de parcelas precisa ser maior que zero")
    if n > 1200:
        raise A.ErroCalculo("No máximo 1200 parcelas")
    i = taxa_no_periodo(taxa_pct, unidade_taxa, "mes")
    with localcontext() as c:
        c.prec = A.PRECISAO
        if i.is_zero():
            pmt = valor / n
        else:
            pmt = valor * i / (UM - (UM + i) ** -n)
        tabela, saldo = [], valor
        for k in range(1, n + 1):
            juros = saldo * i
            amort = pmt - juros
            saldo = saldo - amort
            if k == n:
                saldo = Decimal(0)
            tabela.append((k, pmt, juros, amort, saldo))
        total = pmt * n
        return {"parcela": pmt, "total": total, "juros": total - valor, "tabela": tabela}


def sac(valor, taxa_pct, parcelas, unidade_taxa="mes"):
    """SAC: amortização constante, parcelas que caem."""
    n = int(parcelas)
    if n <= 0:
        raise A.ErroCalculo("Número de parcelas precisa ser maior que zero")
    if n > 1200:
        raise A.ErroCalculo("No máximo 1200 parcelas")
    i = taxa_no_periodo(taxa_pct, unidade_taxa, "mes")
    with localcontext() as c:
        c.prec = A.PRECISAO
        amort = valor / n
        tabela, saldo, total = [], valor, Decimal(0)
        for k in range(1, n + 1):
            juros = saldo * i
            p = amort + juros
            saldo -= amort
            total += p
            tabela.append((k, p, juros, amort, max(saldo, Decimal(0))))
        return {"parcela": tabela[0][1], "ultima": tabela[-1][1], "total": total, "juros": total - valor,
                "tabela": tabela}


def porcentagem_de(p, x):
    """p % de x."""
    return Decimal(p) * x / 100


def quanto_porcento(parte, todo):
    if todo.is_zero():
        raise A.ErroCalculo("Divisão por zero")
    return parte * 100 / todo


def variacao(de, para):
    if de.is_zero():
        raise A.ErroCalculo("Divisão por zero")
    return (para - de) * 100 / de


def desconto(preco, pct):
    economia = preco * pct / 100
    return {"final": preco - economia, "economia": economia}


def acrescimo(preco, pct):
    extra = preco * pct / 100
    return {"final": preco + extra, "extra": extra}


def taxa_equivalente(taxa_pct, de="mes"):
    """1 % ao mês -> 12,68 % ao ano (e o contrário)."""
    para = "ano" if de == "mes" else "mes"
    return taxa_no_periodo(taxa_pct, de, para) * 100


def dinheiro(v):
    """R$ 1.234,56"""
    q = Decimal(v).quantize(CENTAVO, rounding=ROUND_HALF_UP)
    sinal = "−" if q < 0 else ""
    inteiro, _p, frac = format(abs(q), "f").partition(".")
    return f"{sinal}R$ {A._agrupar(inteiro)},{frac}"


def pct(v, casas=4):
    q = Decimal(v).quantize(Decimal(1).scaleb(-casas), rounding=ROUND_HALF_UP)
    return A.formatar(q.normalize() if q else Decimal(0)) + " %"


# ------------------------------------------------------------------ fluxo de caixa e metas
def vpl(taxa_pct, fluxos):
    """Valor presente líquido. fluxos[0] é o período 0 (normalmente o investimento, negativo)."""
    i = Decimal(taxa_pct) / 100
    if i <= -1:
        raise A.ErroCalculo("Taxa precisa ser maior que −100 %")
    with localcontext() as c:
        c.prec = A.PRECISAO
        return sum((f / (UM + i) ** k for k, f in enumerate(fluxos)), Decimal(0))


def tir(fluxos):
    """Taxa interna de retorno (% por período), por bisseção entre −99,99 % e 10⁶ %.
    Erro se o fluxo não troca de sinal (não existe TIR)."""
    if len(fluxos) < 2:
        raise A.ErroCalculo("Digite pelo menos dois valores")
    if not (any(f < 0 for f in fluxos) and any(f > 0 for f in fluxos)):
        raise A.ErroCalculo("O fluxo precisa ter entradas e saídas (valores + e −)")
    with localcontext() as c:
        c.prec = A.PRECISAO

        def f(i):
            return sum((v / (UM + i) ** k for k, v in enumerate(fluxos)), Decimal(0))
        baixo, alto = Decimal("-0.9999"), Decimal("0.01")
        fb = f(baixo)
        while f(alto) * fb > 0:
            alto *= 2
            if alto > 10000:
                raise A.ErroCalculo("Não encontrei uma TIR para esse fluxo")
        for _ in range(200):
            meio = (baixo + alto) / 2
            fm = f(meio)
            if fm.is_zero() or (alto - baixo) < Decimal("1e-20"):
                break
            if fm * fb > 0:
                baixo, fb = meio, fm
            else:
                alto = meio
        return meio * 100


def aporte_para_meta(meta, taxa_pct, periodos, inicial=Decimal(0), unidade_taxa="mes"):
    """Quanto aportar no fim de cada mês para chegar à meta em 'periodos' meses."""
    n = int(periodos)
    if n <= 0:
        raise A.ErroCalculo("Prazo precisa ser maior que zero")
    i = taxa_no_periodo(taxa_pct, unidade_taxa, "mes")
    with localcontext() as c:
        c.prec = A.PRECISAO
        fator = (UM + i) ** n
        falta = meta - inicial * fator
        if falta <= 0:
            return Decimal(0)
        return falta / n if i.is_zero() else falta * i / (fator - 1)


def meses_para_meta(meta, taxa_pct, aporte, inicial=Decimal(0), unidade_taxa="mes"):
    """Em quantos meses (inteiros, arredondando para cima) a meta é atingida. None se nunca."""
    i = taxa_no_periodo(taxa_pct, unidade_taxa, "mes")
    saldo, n = Decimal(inicial), 0
    with localcontext() as c:
        c.prec = A.PRECISAO
        while saldo < meta:
            novo = saldo * (UM + i) + aporte
            if novo <= saldo:
                return None
            saldo, n = novo, n + 1
            if n > 12000:
                return None
        return n


def valor_real(valor, inflacao_pct, periodos):
    """Quanto 'valor' de daqui a n períodos vale hoje, com inflação constante por período."""
    with localcontext() as c:
        c.prec = A.PRECISAO
        return valor / (UM + Decimal(inflacao_pct) / 100) ** periodos
