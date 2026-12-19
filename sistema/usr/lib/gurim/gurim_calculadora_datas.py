"""Gurim Calculadora: contas com datas (diferença, soma de prazos, dias úteis, idade).

Datas em pt-BR (dd/mm/aaaa, aceita dd/mm/aa, dd-mm-aaaa, "hoje", "amanhã", "ontem" e aaaa-mm-dd).
Dias úteis: segunda a sexta, com ou sem os feriados nacionais do Brasil (fixos e móveis: Carnaval,
Sexta-feira Santa e Corpus Christi, que são pontos facultativos mas param a maior parte do país).
"""
import calendar
import re
from datetime import date, timedelta

import gurim_calculadora_avaliador as A

DIAS_SEMANA = ("segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado",
               "domingo")
MESES = ("janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
         "novembro", "dezembro")

FIXOS = {(1, 1): "Confraternização Universal", (4, 21): "Tiradentes", (5, 1): "Dia do Trabalho",
         (9, 7): "Independência", (10, 12): "Nossa Senhora Aparecida", (11, 2): "Finados",
         (11, 15): "Proclamação da República", (11, 20): "Consciência Negra", (12, 25): "Natal"}


def pascoa(ano):
    """Domingo de Páscoa (algoritmo de Meeus/Jones/Butcher, calendário gregoriano)."""
    a, b, c = ano % 19, ano // 100, ano % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    mes = (h + l - 7 * m + 114) // 31
    dia = (h + l - 7 * m + 114) % 31 + 1
    return date(ano, mes, dia)


_CACHE_FERIADOS = {}


def feriados(ano):
    """{date: nome} dos feriados nacionais do ano."""
    if ano in _CACHE_FERIADOS:
        return _CACHE_FERIADOS[ano]
    r = {}
    for (m, d), nome in FIXOS.items():
        if (m, d) == (11, 20) and ano < 2024:     # Consciência Negra virou nacional em 2024
            continue
        r[date(ano, m, d)] = nome
    p = pascoa(ano)
    r[p - timedelta(days=48)] = "Carnaval (segunda)"
    r[p - timedelta(days=47)] = "Carnaval (terça)"
    r[p - timedelta(days=2)] = "Sexta-feira Santa"
    r[p + timedelta(days=60)] = "Corpus Christi"
    _CACHE_FERIADOS[ano] = r
    return r


def eh_feriado(d):
    return feriados(d.year).get(d)


def eh_util(d, com_feriados=True):
    return d.weekday() < 5 and not (com_feriados and d in feriados(d.year))


# ------------------------------------------------------------------ leitura
_DATA = re.compile(r"^\s*(\d{1,2})\s*[/.\-]\s*(\d{1,2})\s*(?:[/.\-]\s*(\d{2,4}))?\s*$")
_ISO = re.compile(r"^\s*(\d{4})-(\d{1,2})-(\d{1,2})\s*$")


def ler(texto, hoje=None):
    """Texto -> date. Erro amigável (ErroCalculo) se não for uma data válida."""
    hoje = hoje or date.today()
    t = (texto or "").strip().lower()
    if not t:
        raise A.ErroCalculo("Preencha a data")
    atalhos = {"hoje": 0, "amanhã": 1, "amanha": 1, "ontem": -1}
    if t in atalhos:
        return hoje + timedelta(days=atalhos[t])
    m = _ISO.match(t)
    if m:
        a, me, d = (int(x) for x in m.groups())
    else:
        m = _DATA.match(t)
        if not m:
            raise A.ErroCalculo("Data inválida: use dd/mm/aaaa")
        d, me = int(m.group(1)), int(m.group(2))
        a = int(m.group(3)) if m.group(3) else hoje.year
        if m.group(3) and len(m.group(3)) == 2:
            a += 2000 if a <= (hoje.year % 100) + 20 else 1900
        elif m.group(3) and len(m.group(3)) == 3:
            raise A.ErroCalculo("Ano com 2 ou 4 algarismos")
    try:
        return date(a, me, d)
    except ValueError:
        raise A.ErroCalculo("Essa data não existe") from None


def escrever(d):
    return d.strftime("%d/%m/%Y")


def por_extenso(d):
    return f"{DIAS_SEMANA[d.weekday()]}, {d.day} de {MESES[d.month - 1]} de {d.year}"


# ------------------------------------------------------------------ contas
def somar_meses(d, meses):
    """Soma meses mantendo o dia (31/01 + 1 mês = 28 ou 29/02, como nos contratos)."""
    total = d.year * 12 + (d.month - 1) + meses
    a, m = divmod(total, 12)
    if not 1 <= a <= 9999:
        raise A.ErroCalculo("Data fora do calendário")
    return date(a, m + 1, min(d.day, calendar.monthrange(a, m + 1)[1]))


def anos_meses_dias(d1, d2):
    """Diferença em anos, meses e dias (d1 <= d2), contando como no calendário."""
    meses = (d2.year - d1.year) * 12 + d2.month - d1.month
    if somar_meses(d1, meses) > d2:
        meses -= 1
    base = somar_meses(d1, meses)
    return meses // 12, meses % 12, (d2 - base).days


def dias_uteis_entre(d1, d2, com_feriados=True):
    """Dias úteis depois de d1 até d2 inclusive (como prazos: não conta o dia de início)."""
    if d2 < d1:
        return -dias_uteis_entre(d2, d1, com_feriados)
    total = (d2 - d1).days
    semanas, resto = divmod(total, 7)
    n = semanas * 5
    dia = d1 + timedelta(days=semanas * 7)
    for _ in range(resto):
        dia += timedelta(days=1)
        if dia.weekday() < 5:
            n += 1
    if com_feriados:
        for a in range(d1.year, d2.year + 1):
            n -= sum(1 for f in feriados(a) if d1 < f <= d2 and f.weekday() < 5)
    return n


def diferenca(d1, d2, com_feriados=True):
    """Tudo o que se costuma querer saber entre duas datas."""
    sinal = 1
    if d2 < d1:
        d1, d2, sinal = d2, d1, -1
    dias = (d2 - d1).days
    a, m, d = anos_meses_dias(d1, d2)
    feriados_no_meio = sorted((f, n) for ano in range(d1.year, d2.year + 1)
                              for f, n in feriados(ano).items() if d1 < f <= d2) if dias <= 3700 else []
    return {
        "dias": dias * sinal, "anos": a, "meses": m, "resto_dias": d, "sinal": sinal,
        "semanas": divmod(dias, 7), "meses_total": a * 12 + m,
        "uteis": dias_uteis_entre(d1, d2, com_feriados),
        "fins_de_semana": dias - dias_uteis_entre(d1, d2, False),
        "horas": dias * 24, "feriados": feriados_no_meio,
    }


def somar(d, anos=0, meses=0, semanas=0, dias=0, uteis=False, com_feriados=True):
    """Data + prazo. Com uteis, 'dias' conta só dias úteis (pula fins de semana e feriados)."""
    try:
        r = somar_meses(d, anos * 12 + meses) + timedelta(weeks=semanas)
        if not uteis:
            return r + timedelta(days=dias)
        passo = 1 if dias >= 0 else -1
        falta = abs(dias)
        if falta > 100000:
            raise A.ErroCalculo("Prazo longo demais")
        while falta:
            r += timedelta(days=passo)
            if eh_util(r, com_feriados):
                falta -= 1
        return r
    except OverflowError:
        raise A.ErroCalculo("Data fora do calendário") from None


def idade(nascimento, hoje=None):
    hoje = hoje or date.today()
    if nascimento > hoje:
        raise A.ErroCalculo("A data de nascimento está no futuro")
    a, m, d = anos_meses_dias(nascimento, hoje)
    prox = somar_meses(nascimento, (a + 1) * 12)
    return {"anos": a, "meses": m, "dias": d, "dias_vividos": (hoje - nascimento).days,
            "proximo_aniversario": prox, "faltam": (prox - hoje).days,
            "dia_da_semana": DIAS_SEMANA[nascimento.weekday()]}


def plural(n, um, varios):
    return f"{A._agrupar(str(n)) if n >= 1000 else n} {um if n == 1 else varios}"


def texto_periodo(a, m, d):
    partes = [plural(a, "ano", "anos")] if a else []
    if m:
        partes.append(plural(m, "mês", "meses"))
    if d or not partes:
        partes.append(plural(d, "dia", "dias"))
    return " e ".join([", ".join(partes[:-1]), partes[-1]]) if len(partes) > 1 else partes[0]
