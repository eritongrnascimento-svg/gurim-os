"""Gurim Calculadora: conversão de unidades (exata, com Fraction) e de moedas (pelo qalc).

Unidades: fator para a unidade base de cada categoria, em Fraction (sem erro de float).
Temperatura tem conversão própria.

Moedas: pelo qalc (libqalculate), num diretório só da calculadora
(~/.local/share/gurim-calculadora/qalc), com atualização automática desligada: sem internet usa as
cotações que vêm no pacote (libqalculate-data) ou as da última atualização. Atualizar é pedido pelo
usuário ("qalc -e"). Tudo assíncrono (Gio.Subprocess), sem threads.
"""
import os
import re
import shutil
from decimal import Decimal, localcontext
from fractions import Fraction as F

import gurim_calculadora_avaliador as A

# categoria: (rótulo, base, [(id, nome, fator para a base)])
CATEGORIAS = {
    "comprimento": ("Comprimento", [
        ("km", "Quilômetro (km)", F(1000)), ("m", "Metro (m)", F(1)), ("cm", "Centímetro (cm)", F(1, 100)),
        ("mm", "Milímetro (mm)", F(1, 1000)), ("um", "Micrômetro (µm)", F(1, 10**6)),
        ("nm", "Nanômetro (nm)", F(1, 10**9)), ("mi", "Milha (mi)", F("1609.344")),
        ("yd", "Jarda (yd)", F("0.9144")), ("ft", "Pé (ft)", F("0.3048")), ("in", "Polegada (in)", F("0.0254")),
        ("nmi", "Milha náutica", F(1852)), ("ly", "Ano-luz", F(9460730472580800)),
    ]),
    "massa": ("Massa", [
        ("t", "Tonelada (t)", F(1000)), ("kg", "Quilograma (kg)", F(1)), ("g", "Grama (g)", F(1, 1000)),
        ("mg", "Miligrama (mg)", F(1, 10**6)), ("ug", "Micrograma (µg)", F(1, 10**9)),
        ("arroba", "Arroba (15 kg)", F(15)), ("lb", "Libra (lb)", F("0.45359237")),
        ("oz", "Onça (oz)", F("0.028349523125")), ("st", "Stone (st)", F("6.35029318")),
        ("ct", "Quilate (ct)", F("0.0002")),
    ]),
    "temperatura": ("Temperatura", [
        ("C", "Celsius (°C)", None), ("F", "Fahrenheit (°F)", None), ("K", "Kelvin (K)", None),
        ("R", "Rankine (°R)", None),
    ]),
    "area": ("Área", [
        ("km2", "Quilômetro quadrado (km²)", F(10**6)), ("ha", "Hectare (ha)", F(10**4)),
        ("alq", "Alqueire paulista", F(24200)), ("alqm", "Alqueire mineiro", F(48400)),
        ("m2", "Metro quadrado (m²)", F(1)), ("cm2", "Centímetro quadrado (cm²)", F(1, 10**4)),
        ("mm2", "Milímetro quadrado (mm²)", F(1, 10**6)), ("acre", "Acre", F("4046.8564224")),
        ("mi2", "Milha quadrada (mi²)", F("2589988.110336")), ("ft2", "Pé quadrado (ft²)", F("0.09290304")),
        ("in2", "Polegada quadrada (in²)", F("0.00064516")),
    ]),
    "volume": ("Volume", [
        ("m3", "Metro cúbico (m³)", F(1000)), ("L", "Litro (L)", F(1)), ("mL", "Mililitro (mL)", F(1, 1000)),
        ("cm3", "Centímetro cúbico (cm³)", F(1, 1000)), ("galus", "Galão americano", F("3.785411784")),
        ("galuk", "Galão imperial", F("4.54609")), ("qt", "Quarto americano (qt)", F("0.946352946")),
        ("pt", "Pint americano (pt)", F("0.473176473")), ("floz", "Onça líquida (fl oz)", F("0.0295735295625")),
        ("xic", "Xícara (240 mL)", F("0.24")), ("cs", "Colher de sopa (15 mL)", F("0.015")),
        ("cc", "Colher de chá (5 mL)", F("0.005")), ("ft3", "Pé cúbico (ft³)", F("28.316846592")),
        ("in3", "Polegada cúbica (in³)", F("0.016387064")), ("bbl", "Barril de petróleo", F("158.987294928")),
    ]),
    "velocidade": ("Velocidade", [
        ("ms", "Metro por segundo (m/s)", F(1)), ("kmh", "Quilômetro por hora (km/h)", F(1000, 3600)),
        ("mph", "Milha por hora (mph)", F("1609.344") / 3600), ("kn", "Nó (kn)", F(1852, 3600)),
        ("fts", "Pé por segundo (ft/s)", F("0.3048")), ("mach", "Mach (ar a 20 °C, 343 m/s)", F(343)),
        ("c", "Velocidade da luz (c)", F(299792458)),
    ]),
    "dados": ("Dados", [
        ("bit", "Bit", F(1, 8)), ("B", "Byte (B)", F(1)), ("kB", "Quilobyte (kB)", F(10**3)),
        ("MB", "Megabyte (MB)", F(10**6)), ("GB", "Gigabyte (GB)", F(10**9)), ("TB", "Terabyte (TB)", F(10**12)),
        ("PB", "Petabyte (PB)", F(10**15)), ("KiB", "Kibibyte (KiB)", F(2**10)), ("MiB", "Mebibyte (MiB)", F(2**20)),
        ("GiB", "Gibibyte (GiB)", F(2**30)), ("TiB", "Tebibyte (TiB)", F(2**40)),
        ("kbit", "Quilobit (kbit)", F(125)), ("Mbit", "Megabit (Mbit)", F(125000)),
        ("Gbit", "Gigabit (Gbit)", F(125000000)),
    ]),
    "tempo": ("Tempo", [
        ("ns", "Nanossegundo (ns)", F(1, 10**9)), ("us", "Microssegundo (µs)", F(1, 10**6)),
        ("ms", "Milissegundo (ms)", F(1, 1000)), ("s", "Segundo (s)", F(1)), ("min", "Minuto", F(60)),
        ("h", "Hora", F(3600)), ("d", "Dia", F(86400)), ("sem", "Semana", F(604800)),
        ("mes", "Mês (30,44 dias)", F(2629746)), ("ano", "Ano (365,24 dias)", F(31556952)),
        ("dec", "Década", F(315569520)), ("sec", "Século", F(3155695200)),
    ]),
    "energia": ("Energia", [
        ("J", "Joule (J)", F(1)), ("kJ", "Quilojoule (kJ)", F(1000)), ("cal", "Caloria (cal)", F("4.184")),
        ("kcal", "Quilocaloria (kcal)", F(4184)), ("Wh", "Watt-hora (Wh)", F(3600)),
        ("kWh", "Quilowatt-hora (kWh)", F(3600000)), ("eV", "Elétron-volt (eV)", F("1.602176634E-19")),
        ("BTU", "BTU", F("1055.05585262")),
    ]),
    "pressao": ("Pressão", [
        ("Pa", "Pascal (Pa)", F(1)), ("kPa", "Quilopascal (kPa)", F(1000)), ("bar", "Bar", F(100000)),
        ("atm", "Atmosfera (atm)", F(101325)), ("psi", "Libra por pol² (psi)", F("6894.757293168")),
        ("mmHg", "Milímetro de mercúrio (mmHg)", F("133.322387415")), ("mca", "Metro de coluna d'água", F("9806.65")),
        ("kgfcm2", "kgf/cm²", F("98066.5")),
    ]),
    "potencia": ("Potência", [
        ("W", "Watt (W)", F(1)), ("kW", "Quilowatt (kW)", F(1000)), ("MW", "Megawatt (MW)", F(10**6)),
        ("cv", "Cavalo-vapor (cv)", F("735.49875")), ("hp", "Horsepower (hp)", F("745.69987158227022")),
        ("BTUh", "BTU por hora (BTU/h)", F("0.29307107017222")), ("kcalh", "Quilocaloria por hora", F("1.1622222222222222")),
        ("TR", "Tonelada de refrigeração (TR)", F("3516.8528420667")),
    ]),
    "angulo": ("Ângulo", [
        ("grau", "Grau (°)", F(1)), ("rad", "Radiano (rad)", None), ("grad", "Grado (gon)", F(9, 10)),
        ("min", "Minuto de arco (′)", F(1, 60)), ("seg", "Segundo de arco (″)", F(1, 3600)),
        ("volta", "Volta completa", F(360)), ("mrad", "Miliradiano (mrad)", None),
    ]),
}
ORDEM = ["comprimento", "area", "volume", "massa", "temperatura", "velocidade", "tempo", "dados",
         "pressao", "energia", "potencia", "angulo"]
PADROES = {"comprimento": ("m", "cm"), "massa": ("kg", "lb"), "temperatura": ("C", "F"), "area": ("m2", "ha"),
           "volume": ("L", "mL"), "velocidade": ("kmh", "ms"), "dados": ("GB", "GiB"), "tempo": ("h", "min"),
           "energia": ("kcal", "kJ"), "pressao": ("psi", "bar"), "potencia": ("cv", "kW"),
           "angulo": ("grau", "rad"), "moedas": ("USD", "BRL")}


def unidades(cat):
    return CATEGORIAS[cat][1]


def _fator(cat, uid):
    for i, _n, f in CATEGORIAS[cat][1]:
        if i == uid:
            if f is None and cat == "angulo":       # radiano: 180/π graus (π na precisão em uso)
                return F(180) / F(A.PI) / (1000 if uid == "mrad" else 1)
            return f
    raise KeyError(uid)


def _temp_para_kelvin(v, u):
    if u == "C":
        return v + F("273.15")
    if u == "F":
        return (v - 32) * F(5, 9) + F("273.15")
    if u == "R":
        return v * F(5, 9)
    return v


def _temp_de_kelvin(k, u):
    if u == "C":
        return k - F("273.15")
    if u == "F":
        return (k - F("273.15")) * F(9, 5) + 32
    if u == "R":
        return k * F(9, 5)
    return k


def converter(valor, cat, de, para):
    """Decimal -> (Decimal, inexato). Exato sempre que a divisão fecha (1 km = 1000 m)."""
    v = F(valor)
    if cat == "temperatura":
        k = _temp_para_kelvin(v, de)
        if k < 0:
            raise A.ErroCalculo("Abaixo do zero absoluto")
        r = _temp_de_kelvin(k, para)
    else:
        r = v * _fator(cat, de) / _fator(cat, para)
    return fracao_para_decimal(r)


def fracao_para_decimal(r):
    with localcontext() as ctx:
        ctx.prec = A.PRECISAO
        d = Decimal(r.numerator) / Decimal(r.denominator)
        exato = F(d) == r
    return d, not exato


# ------------------------------------------------------------------ moedas
MOEDAS = [
    ("BRL", "Real brasileiro"), ("USD", "Dólar americano"), ("EUR", "Euro"), ("GBP", "Libra esterlina"),
    ("ARS", "Peso argentino"), ("CLP", "Peso chileno"), ("UYU", "Peso uruguaio"), ("PYG", "Guarani paraguaio"),
    ("COP", "Peso colombiano"), ("MXN", "Peso mexicano"), ("CAD", "Dólar canadense"), ("AUD", "Dólar australiano"),
    ("JPY", "Iene japonês"), ("CNY", "Yuan chinês"), ("CHF", "Franco suíço"), ("INR", "Rupia indiana"),
    ("KRW", "Won sul-coreano"), ("ZAR", "Rand sul-africano"), ("TRY", "Lira turca"), ("SEK", "Coroa sueca"),
    ("NOK", "Coroa norueguesa"), ("DKK", "Coroa dinamarquesa"), ("PLN", "Zlóti polonês"), ("RUB", "Rublo russo"),
    ("BTC", "Bitcoin"),
]
_NUM = re.compile(r"[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?")
_ANSI = re.compile(r"\x1b\[[0-9;]*m")


def pasta_dados():
    return os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "gurim-calculadora")


class Moedas:
    """Cotações em relação ao euro, lidas de uma vez pelo qalc e guardadas na memória da sessão."""

    def __init__(self, qalc=None):
        self.qalc = qalc or shutil.which("qalc")
        self.taxas = {}            # código -> unidades por 1 EUR (Decimal)
        self.ocupado = False
        self.erro = ""

    def disponivel(self):
        return bool(self.qalc)

    def _ambiente(self):
        base = os.path.join(pasta_dados(), "qalc")
        cfg = os.path.join(base, "config", "qalculate")
        os.makedirs(cfg, exist_ok=True)
        os.makedirs(os.path.join(base, "data"), exist_ok=True)
        arq = os.path.join(cfg, "qalc.cfg")
        if not os.path.exists(arq):
            with open(arq, "w", encoding="utf-8") as f:
                f.write("[General]\nsave_config=0\ncolorize=0\nauto_update_exchange_rates=0\n"
                        "ignore_locale=1\n[Mode]\nprecision=15\n")
        return {"XDG_CONFIG_HOME": os.path.join(base, "config"), "XDG_DATA_HOME": os.path.join(base, "data"),
                "LC_ALL": "C.UTF-8", "LANG": "C.UTF-8"}

    def data_cotacoes(self):
        """Data das cotações do BCE que o qalc está usando (a baixada ou a do pacote)."""
        locais = [os.path.join(pasta_dados(), "qalc", "data", "qalculate", "eurofxref-daily.xml"),
                  "/usr/share/qalculate/eurofxref-daily.xml"]
        for p in locais:
            try:
                with open(p, encoding="utf-8", errors="replace") as f:
                    m = re.search(r"time=['\"](\d{4})-(\d\d)-(\d\d)['\"]", f.read(4096))
                if m:
                    return f"{m.group(3)}/{m.group(2)}/{m.group(1)}"
            except OSError:
                continue
        return ""

    def comando(self, atualizar=False):
        args = [self.qalc, "-t", "-set", "precision 15"]
        if atualizar:
            args.insert(1, "-e")
        return args

    def entrada(self):
        return "".join(f"1 EUR to {c}\n" for c, _n in MOEDAS if c != "EUR")

    def ler_saida(self, texto):
        taxas = {"EUR": Decimal(1)}
        codigos = [c for c, _n in MOEDAS if c != "EUR"]
        linhas = [l.strip() for l in _ANSI.sub("", texto or "").splitlines()]
        resultados = [l for l in linhas if l and not l.startswith(">")]
        for cod, linha in zip(codigos, resultados):
            if "/" in linha:
                continue
            m = _NUM.search(linha.replace(",", ""))
            if m:
                try:
                    v = Decimal(m.group(0))
                except ArithmeticError:
                    continue
                if v > 0:
                    taxas[cod] = v
        return taxas

    def carregar(self, ao_terminar, atualizar=False):
        """Lê (ou atualiza, com internet) as cotações sem travar a janela. ao_terminar(ok, msg)."""
        if not self.qalc:
            ao_terminar(False, "Instale o qalc (Qalculate) para converter moedas.")
            return
        if self.ocupado:
            return
        from gi.repository import Gio
        self.ocupado = True
        lanc = Gio.SubprocessLauncher.new(Gio.SubprocessFlags.STDIN_PIPE | Gio.SubprocessFlags.STDOUT_PIPE |
                                          Gio.SubprocessFlags.STDERR_SILENCE)
        for k, v in self._ambiente().items():
            lanc.setenv(k, v, True)
        try:
            proc = lanc.spawnv(self.comando(atualizar))
        except Exception as e:     # noqa: BLE001
            self.ocupado = False
            ao_terminar(False, f"Não deu para rodar o qalc: {e}")
            return
        canc = Gio.Cancellable()

        def pronto(p, res):
            self.ocupado = False
            try:
                _ok, saida, _err = p.communicate_utf8_finish(res)
            except Exception as e:  # noqa: BLE001
                ao_terminar(False, f"O qalc falhou: {e}")
                return
            taxas = self.ler_saida(saida)
            if len(taxas) < 3:
                ao_terminar(False, "O qalc não devolveu as cotações.")
                return
            self.taxas = taxas
            ao_terminar(True, "")
        proc.communicate_utf8_async(self.entrada(), canc, pronto)

    def converter(self, valor, de, para):
        if de not in self.taxas or para not in self.taxas:
            raise A.ErroCalculo("Cotação indisponível para essa moeda")
        with localcontext() as ctx:
            ctx.prec = A.PRECISAO
            return valor / self.taxas[de] * self.taxas[para]
