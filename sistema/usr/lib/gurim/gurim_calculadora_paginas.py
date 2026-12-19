"""Gurim Calculadora: páginas dos modos Equações, Matrizes, Probabilidade, Frações, Geometria e Cálculo.

Cada página é um Gtk.Box que recalcula sozinho a cada mudança (sem botão "calcular").
"""
import math
from decimal import Decimal
from fractions import Fraction as F

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

import gurim_calculadora_avaliador as A  # noqa: E402
import gurim_calculadora_mat as MT  # noqa: E402
from gurim_calculadora_ui import cartao, campo, chips, classe, fluxo, rotulo, valor  # noqa: E402

ERROS = (A.ErroCalculo, ArithmeticError, ValueError, OverflowError, ZeroDivisionError, RecursionError)
SUB = "₀₁₂₃₄₅₆₇₈₉"


def _msg(e):
    return str(e) if isinstance(e, A.ErroCalculo) and str(e) else "Não deu para calcular"


class Pagina(Gtk.Box):
    """Base: avaliador decimal compartilhado, leitura de números e atualização adiada."""

    def __init__(self, av, **kw):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=12, **kw)
        self.av = av
        self._pendente = False

    def num(self, e, padrao=None):
        t = e.get_text().strip()
        if not t:
            if padrao is not None:
                return padrao
            raise A.ErroCalculo("Preencha os campos")
        return self.av.calcular(t)

    def fr(self, e, padrao=None):
        t = e.get_text().strip()
        if not t and padrao is not None:
            return padrao
        return MT.ler_fracao(t, self.av)

    def mudou(self, *_a):
        if not self._pendente:
            self._pendente = True
            GLib.idle_add(self._agora)

    def _agora(self):
        self._pendente = False
        self.calcular()
        return False

    def calcular(self):
        pass

    def sub_paginas(self, opcoes, ativo):
        self.pilha = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=100)
        self.pilha.set_homogeneous(False)
        caixa, self.chips = chips(opcoes, ativo, lambda v: (self.pilha.set_visible_child_name(v), self.mudou()))
        self.pack_start(fluxo(caixa), False, False, 0)
        self.pack_start(self.pilha, True, True, 0)
        return self.pilha


# ------------------------------------------------------------------ equações
class Equacoes(Pagina):
    def __init__(self, av):
        super().__init__(av)
        p = self.sub_paginas((("grau2", "1º E 2º GRAU"), ("poli", "POLINÔMIO"), ("sistema", "SISTEMA"),
                              ("qualquer", "QUALQUER EQUAÇÃO")), "grau2")
        m = self.mudou
        # 2º grau
        v = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        c = cartao("a·x² + b·x + c = 0")
        h = Gtk.Box(spacing=6)
        self.a, self.b, self.c = campo("1", m, 5), campo("−5", m, 5), campo("6", m, 5)
        for w in (self.a, rotulo("x²  +", "gc-mono"), self.b, rotulo("x  +", "gc-mono"), self.c,
                  rotulo("= 0", "gc-mono")):
            h.pack_start(w, False, False, 0)
        c.pack_start(h, False, False, 0)
        c.pack_start(rotulo("Com a = 0 vira 1º grau (b·x + c = 0).", "gc-fraco"), False, False, 0)
        v.pack_start(c, False, False, 0)
        r = cartao("RAÍZES", destaque=True)
        self.g_raizes = rotulo("—", "gc-grande", wrap=True)
        self.g_raizes.set_selectable(True)
        r.pack_start(self.g_raizes, False, False, 0)
        self.g_forma = rotulo("", "gc-sub gc-mono", wrap=True)
        self.g_forma.set_selectable(True)
        r.pack_start(self.g_forma, False, False, 0)
        g = Gtk.Grid(column_spacing=12, row_spacing=4)
        self.g_m = {k: valor(g, i, n) for i, (k, n) in enumerate((
            ("delta", "Discriminante (Δ)"), ("vertice", "Vértice (x, y)"), ("soma", "Soma das raízes"),
            ("produto", "Produto das raízes"), ("conc", "Concavidade")))}
        r.pack_start(g, False, False, 4)
        v.pack_start(r, False, False, 0)
        p.add_named(v, "grau2")
        # polinômio
        v = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        c = cartao("COEFICIENTES, DO MAIOR GRAU PARA O MENOR")
        self.p_coefs = campo("1; −6; 11; −6", m, 24, xalign=0)
        c.pack_start(self.p_coefs, False, False, 0)
        c.pack_start(rotulo("Separe com ; (vírgula é decimal). Ex.: 1; 0; −1 é x² − 1. Até grau 10.", "gc-fraco",
                            wrap=True), False, False, 0)
        v.pack_start(c, False, False, 0)
        r = cartao("RAÍZES", destaque=True)
        self.p_texto = rotulo("", "gc-mono gc-sub", wrap=True)
        self.p_texto.set_selectable(True)
        r.pack_start(self.p_texto, False, False, 0)
        self.p_raizes = rotulo("—", "gc-medida", wrap=True)
        self.p_raizes.set_selectable(True)
        r.pack_start(self.p_raizes, False, False, 0)
        v.pack_start(r, False, False, 0)
        p.add_named(v, "poli")
        # sistema
        v = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        c = cartao("SISTEMA LINEAR")
        tam, self.s_tam = chips(((2, "2 × 2"), (3, "3 × 3"), (4, "4 × 4")), 2, lambda _v: self._s_montar())
        c.pack_start(tam, False, False, 0)
        self.s_grade = Gtk.Grid(column_spacing=4, row_spacing=6)
        c.pack_start(self.s_grade, False, False, 0)
        v.pack_start(c, False, False, 0)
        r = cartao("SOLUÇÃO", destaque=True)
        self.s_res = rotulo("—", "gc-medio gc-mono", wrap=True)
        self.s_res.set_selectable(True)
        r.pack_start(self.s_res, False, False, 0)
        v.pack_start(r, False, False, 0)
        p.add_named(v, "sistema")
        self.s_campos = {}
        self._s_montar(inicial=[["1", "1", "10"], ["1", "−1", "2"]])
        # qualquer
        v = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        c = cartao("EQUAÇÃO EM x")
        self.q_eq = campo("x^3 − 2x = 1", m, 24, xalign=0)
        c.pack_start(self.q_eq, False, False, 0)
        h = Gtk.Box(spacing=6)
        self.q_de, self.q_ate = campo("−100", m, 6), campo("100", m, 6)
        for w in (rotulo("Procurar entre", "gc-sub"), self.q_de, rotulo("e", "gc-sub"), self.q_ate):
            h.pack_start(w, False, False, 0)
        c.pack_start(h, False, False, 0)
        c.pack_start(rotulo("Raízes reais, por aproximação. Sem “=”, resolve f(x) = 0. Ângulos em radianos.",
                            "gc-fraco", wrap=True), False, False, 0)
        v.pack_start(c, False, False, 0)
        r = cartao("SOLUÇÕES", destaque=True)
        self.q_res = rotulo("—", "gc-medida", wrap=True)
        self.q_res.set_selectable(True)
        r.pack_start(self.q_res, False, False, 0)
        v.pack_start(r, False, False, 0)
        p.add_named(v, "qualquer")
        self.mudou()

    def _s_montar(self, inicial=None):
        n = next(k for k, b in self.s_tam.items() if b.get_active())
        antigos = {k: e.get_text() for k, e in self.s_campos.items()}
        for w in self.s_grade.get_children():
            self.s_grade.remove(w)
        self.s_campos = {}
        nomes = "xyzw"
        for i in range(n):
            for j in range(n + 1):
                if j == n:
                    self.s_grade.attach(rotulo("=", "gc-mono"), 2 * j - 1, i, 1, 1)
                t = (inicial[i][j] if inicial else antigos.get((i, j), "0" if j != i else "1"))
                e = campo(t, self.mudou, 4)
                self.s_grade.attach(e, 2 * j, i, 1, 1)
                if j < n:
                    self.s_grade.attach(rotulo(nomes[j] + ("  +" if j < n - 1 else ""), "gc-mono"),
                                        2 * j + 1, i, 1, 1)
                self.s_campos[(i, j)] = e
        self.s_grade.show_all()
        self.mudou()

    def calcular(self):
        f = MT.fmt_fracao
        # 2º grau
        try:
            r = MT.segundo_grau(self.num(self.a, Decimal(0)), self.num(self.b, Decimal(0)), self.num(self.c, Decimal(0)))
            raizes = r["raizes"]
            if r.get("complexas"):
                txt = "\n".join(f"x{SUB[i + 1]} = {MT.fmt_complexo(z)}" for i, z in enumerate(raizes))
            elif len(raizes) == 1:
                x = raizes[0]
                txt = f"x = {f(x)}" + (f" ≈ {MT.fmt_num(x)}" if isinstance(x, F) and x.denominator != 1 else "")
            else:
                txt = "\n".join(f"x{SUB[i + 1]} = " + (f(x) + (f"  ≈ {MT.fmt_num(x)}" if x.denominator != 1 else "")
                                                       if isinstance(x, F) else MT.fmt_num(x))
                                for i, x in enumerate(raizes))
            self.g_raizes.set_text(txt)
            self.g_forma.set_text(r.get("forma", "") if r["grau"] == 2 else "Equação de 1º grau")
            if r["grau"] == 2:
                xv, yv = r["vertice"]
                self.g_m["delta"].set_text(f(r["delta"]) + ("  (raízes complexas)" if r["delta"] < 0 else
                                                            "  (raiz dupla)" if r["delta"] == 0 else ""))
                self.g_m["vertice"].set_text(f"({f(xv)}; {f(yv)})")
                self.g_m["soma"].set_text(f(r["soma"]))
                self.g_m["produto"].set_text(f(r["produto"]))
                a = MT._f(self.num(self.a))
                self.g_m["conc"].set_text("para cima (a > 0)" if a > 0 else "para baixo (a < 0)")
            else:
                for lab in self.g_m.values():
                    lab.set_text("—")
        except ERROS as e:
            self.g_raizes.set_text(_msg(e))
            self.g_forma.set_text("")
            for lab in self.g_m.values():
                lab.set_text("—")
        # polinômio
        try:
            partes = [p for p in self.p_coefs.get_text().replace("\n", ";").split(";") if p.strip()]
            if len(partes) > 11:
                raise A.ErroCalculo("No máximo grau 10")
            coefs = [self.av.calcular(p) for p in partes]
            while coefs and coefs[0] == 0:
                coefs.pop(0)
            n = len(coefs) - 1
            termos = []
            for k, c in enumerate(coefs):
                g = n - k
                if c == 0:
                    continue
                s = "−" if c < 0 else "+"
                v = A.formatar(abs(c))
                v = "" if v == "1" and g else v
                x = "" if g == 0 else "x" if g == 1 else "x" + str(g).translate(A._SUP)
                termos.append(f"{s} {v}{x}")
            self.p_texto.set_text(" ".join(termos).lstrip("+ ").replace("− ", "−", 1 if termos and
                                                                          termos[0].startswith("−") else 0) + " = 0")
            raizes = MT.polinomio(coefs)
            self.p_raizes.set_text("\n".join(f"x{SUB[(i + 1) % 10] if i < 9 else str(i + 1)} = {MT.fmt_complexo(z)}"
                                             for i, z in enumerate(raizes)))
        except ERROS as e:
            self.p_texto.set_text("")
            self.p_raizes.set_text(_msg(e))
        # sistema
        try:
            n = next(k for k, b in self.s_tam.items() if b.get_active())
            coefs = [[self.fr(self.s_campos[(i, j)], F(0)) for j in range(n)] for i in range(n)]
            termos = [self.fr(self.s_campos[(i, n)], F(0)) for i in range(n)]
            sol = MT.sistema(coefs, termos)
            self.s_res.set_text("\n".join(f"{'xyzw'[i]} = {f(x)}" + (f"  ≈ {MT.fmt_num(x)}" if x.denominator != 1
                                                                     else "") for i, x in enumerate(sol)))
        except ERROS as e:
            self.s_res.set_text(_msg(e))
        # qualquer
        try:
            de, ate = float(self.num(self.q_de)), float(self.num(self.q_ate))
            if not de < ate or ate - de > 1e7:
                raise A.ErroCalculo("Intervalo inválido")
            raizes = MT.resolver_qualquer(self.q_eq.get_text(), de, ate)
            self.q_res.set_text("\n".join(f"x{SUB[(i + 1) % 10] if i < 9 else str(i + 1)} ≈ {MT.fmt_num(x)}"
                                          for i, x in enumerate(raizes)) or "Nenhuma raiz real nesse intervalo")
        except ERROS as e:
            self.q_res.set_text(_msg(e))


# ------------------------------------------------------------------ matrizes
class Matrizes(Pagina):
    OPERACOES = (("soma", "A + B"), ("sub", "A − B"), ("mult", "A × B"), ("multba", "B × A"), ("det", "det A"),
                 ("inv", "A⁻¹"), ("transp", "Aᵀ"), ("pot", "Aⁿ"), ("esc", "k · A"), ("posto", "posto A"))

    def __init__(self, av):
        super().__init__(av)
        self.campos = {"A": {}, "B": {}}
        self.tam = {"A": [2, 2], "B": [2, 2]}
        topo = Gtk.Box(spacing=12)
        self.grades = {}
        iniciais = {"A": [["2", "1"], ["1", "3"]], "B": [["1", "0"], ["4", "−1"]]}
        for nome in ("A", "B"):
            c = cartao(None)
            h = Gtk.Box(spacing=6)
            h.pack_start(rotulo(f"MATRIZ {nome}", "gc-rotulo"), False, False, 0)
            for k, dica in ((0, "linhas"), (1, "colunas")):
                s = Gtk.SpinButton.new_with_range(1, 6, 1)
                s.set_value(2)
                s.set_tooltip_text(dica)
                s.set_width_chars(2)
                classe(s, "gc-campo")
                s.connect("value-changed", lambda sp, n=nome, i=k: self._redimensionar(n, i, sp.get_value_as_int()))
                h.pack_end(s, False, False, 0)
                if k == 0:
                    h.pack_end(rotulo("×", "gc-sub"), False, False, 0)
            c.pack_start(h, False, False, 0)
            g = Gtk.Grid(column_spacing=4, row_spacing=4)
            c.pack_start(g, False, False, 0)
            self.grades[nome] = g
            topo.pack_start(c, True, True, 0)
            self._montar(nome, iniciais[nome])
        self.pack_start(topo, False, False, 0)
        ops = Gtk.Box(spacing=6)
        caixa, self.ops = chips(self.OPERACOES, "mult", lambda _v: self.mudou())
        ops.pack_start(fluxo(caixa), True, True, 0)
        self.k = campo("2", self.mudou, 4)
        self.k.set_valign(Gtk.Align.START)
        self.k.set_tooltip_text("n da potência ou k do produto por escalar")
        ops.pack_start(rotulo("n / k", "gc-rotulo"), False, False, 0)
        ops.pack_start(self.k, False, False, 0)
        self.pack_start(ops, False, False, 0)
        r = cartao("RESULTADO", destaque=True)
        self.titulo = rotulo("", "gc-sub gc-mono")
        r.pack_start(self.titulo, False, False, 0)
        self.res_grade = Gtk.Grid(column_spacing=18, row_spacing=4)
        rol = Gtk.ScrolledWindow(propagate_natural_height=True, propagate_natural_width=False)
        rol.add(self.res_grade)
        r.pack_start(rol, True, True, 0)
        self.res_texto = rotulo("", "gc-medio", wrap=True)
        self.res_texto.set_selectable(True)
        r.pack_start(self.res_texto, False, False, 0)
        self.decimal = Gtk.CheckButton(label="Mostrar em decimal (em vez de fração)")
        self.decimal.set_can_focus(False)
        self.decimal.connect("toggled", self.mudou)
        r.pack_start(self.decimal, False, False, 0)
        self.pack_start(r, True, True, 0)
        self.mudou()

    def _montar(self, nome, valores=None):
        g = self.grades[nome]
        antigos = {k: e.get_text() for k, e in self.campos[nome].items()}
        for w in g.get_children():
            g.remove(w)
        self.campos[nome] = {}
        l, c = self.tam[nome]
        for i in range(l):
            for j in range(c):
                t = valores[i][j] if valores else antigos.get((i, j), "0")
                e = campo(t, self.mudou, 4)
                g.attach(e, j, i, 1, 1)
                self.campos[nome][(i, j)] = e
        g.show_all()

    def _redimensionar(self, nome, k, n):
        self.tam[nome][k] = n
        self._montar(nome)
        self.mudou()

    def matriz(self, nome):
        l, c = self.tam[nome]
        return [[self.fr(self.campos[nome][(i, j)], F(0)) for j in range(c)] for i in range(l)]

    def _fmt(self, x):
        return MT.fmt_num(x, 10) if self.decimal.get_active() else MT.fmt_fracao(x)

    def calcular(self):
        for w in self.res_grade.get_children():
            self.res_grade.remove(w)
        self.res_texto.set_text("")
        op = next(k for k, b in self.ops.items() if b.get_active())
        self.titulo.set_text(dict(self.OPERACOES)[op].replace("n", "n" if op != "pot" else "n").replace(
            "k ·", "k ·"))
        try:
            a, b = self.matriz("A"), self.matriz("B")
            if op in ("pot", "esc"):
                k = self.fr(self.k)
            if op == "soma":
                m = MT.mat_soma(a, b)
            elif op == "sub":
                m = MT.mat_soma(a, b, -1)
            elif op == "mult":
                m = MT.mat_mult(a, b)
            elif op == "multba":
                m = MT.mat_mult(b, a)
            elif op == "det":
                self.res_texto.set_text("det A = " + self._fmt(MT.determinante(a)))
                return
            elif op == "posto":
                self.res_texto.set_text(f"posto A = {MT.posto(a)}")
                return
            elif op == "inv":
                m = MT.inversa(a)
            elif op == "transp":
                m = MT.transposta(a)
            elif op == "pot":
                if k.denominator != 1 or abs(k) > 64:
                    raise A.ErroCalculo("n inteiro, de −64 a 64")
                m = MT.potencia_matriz(a, int(k))
            else:
                m = MT.mat_escalar(a, k)
            for i, linha in enumerate(m):
                for j, x in enumerate(linha):
                    lab = rotulo(self._fmt(x), "gc-medida", xalign=1)
                    lab.set_selectable(True)
                    self.res_grade.attach(lab, j, i, 1, 1)
            self.res_grade.show_all()
        except ERROS as e:
            self.res_texto.set_text(_msg(e))


# ------------------------------------------------------------------ probabilidade
class Probabilidade(Pagina):
    def __init__(self, av):
        super().__init__(av)
        p = self.sub_paginas((("comb", "COMBINATÓRIA"), ("binom", "BINOMIAL"), ("normal", "NORMAL"),
                              ("eventos", "EVENTOS")), "comb")
        m = self.mudou

        def bloco(nome, titulo, campos, saidas, nota=""):
            v = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
            c = cartao(titulo)
            g = Gtk.Grid(column_spacing=10, row_spacing=8)
            es = {}
            for i, (k, rot, ini) in enumerate(campos):
                g.attach(rotulo(rot, "gc-sub"), 0, i, 1, 1)
                es[k] = campo(ini, m, 8)
                g.attach(es[k], 1, i, 1, 1)
            c.pack_start(g, False, False, 0)
            if nota:
                c.pack_start(rotulo(nota, "gc-fraco", wrap=True), False, False, 0)
            v.pack_start(c, False, False, 0)
            r = cartao("RESULTADOS", destaque=True)
            g = Gtk.Grid(column_spacing=12, row_spacing=5)
            ss = {k: valor(g, i, rot) for i, (k, rot) in enumerate(saidas)}
            r.pack_start(g, False, False, 0)
            v.pack_start(r, False, False, 0)
            p.add_named(v, nome)
            return es, ss
        self.c_e, self.c_s = bloco("comb", "n ELEMENTOS, k ESCOLHIDOS", (("n", "n", "10"), ("k", "k", "3")), (
            ("combinacoes", "Combinações  C(n, k)"), ("arranjos", "Arranjos  A(n, k)"),
            ("permutacoes", "Permutações  n!"), ("arranjos_rep", "Arranjos com repetição  nᵏ"),
            ("combinacoes_rep", "Combinações com repetição")),
            "Combinação: a ordem não importa (times, loteria). Arranjo: a ordem importa (pódio, senhas).")
        self.b_e, self.b_s = bloco("binom", "DISTRIBUIÇÃO BINOMIAL", (
            ("n", "Tentativas (n)", "10"), ("p", "Chance de sucesso (p)", "50%"), ("k", "Sucessos (k)", "5")), (
            ("igual", "P(X = k)"), ("ate", "P(X ≤ k)"), ("pelo_menos", "P(X ≥ k)"), ("media", "Média  n·p"),
            ("desvio", "Desvio padrão")), "p pode ser 0,3 ou 30%.")
        self.n_e, self.n_s = bloco("normal", "DISTRIBUIÇÃO NORMAL", (
            ("mu", "Média (μ)", "100"), ("sigma", "Desvio padrão (σ)", "15"), ("x", "Valor x", "130"),
            ("x2", "Até x₂ (opcional)", "")), (
            ("ate", "P(X ≤ x)"), ("acima", "P(X > x)"), ("entre", "P(x ≤ X ≤ x₂)"), ("z", "Escore z")))
        self.e_e, self.e_s = bloco("eventos", "EVENTOS INDEPENDENTES", (
            ("pa", "P(A)", "50%"), ("pb", "P(B)", "1/6")), (
            ("e", "P(A e B)"), ("ou", "P(A ou B)"), ("so_um", "Só um dos dois"), ("nenhum", "Nenhum dos dois"),
            ("nao_a", "P(não A)")))
        self.mudou()

    @staticmethod
    def _pct(x):
        x = float(x)
        return f"{MT.fmt_num(x, 8)}  ({MT.fmt_num(x * 100, 6)} %)"

    def _erro(self, saidas, e):
        primeiro = True
        for lab in saidas.values():
            lab.set_text(_msg(e) if primeiro else "—")
            primeiro = False

    def calcular(self):
        try:
            r = MT.combinatoria(self.num(self.c_e["n"]), self.num(self.c_e["k"]))
            for k, lab in self.c_s.items():
                v = r[k]
                lab.set_text("grande demais" if v is None else A.formatar(Decimal(v)))
        except ERROS as e:
            self._erro(self.c_s, e)
        try:
            r = MT.binomial(self.num(self.b_e["n"]), self.num(self.b_e["p"]), self.num(self.b_e["k"]))
            for k in ("igual", "ate", "pelo_menos"):
                self.b_s[k].set_text(self._pct(r[k]))
            self.b_s["media"].set_text(MT.fmt_num(r["media"]))
            self.b_s["desvio"].set_text(MT.fmt_num(r["desvio"], 10))
        except ERROS as e:
            self._erro(self.b_s, e)
        try:
            x2 = self.n_e["x2"].get_text().strip()
            r = MT.normal(self.num(self.n_e["mu"]), self.num(self.n_e["sigma"]), self.num(self.n_e["x"]),
                          self.num(self.n_e["x2"]) if x2 else None)
            self.n_s["ate"].set_text(self._pct(r["ate"]))
            self.n_s["acima"].set_text(self._pct(r["acima"]))
            self.n_s["entre"].set_text(self._pct(r["entre"]) if "entre" in r else "—")
            self.n_s["z"].set_text(MT.fmt_num(r["z"], 8))
        except ERROS as e:
            self._erro(self.n_s, e)
        try:
            r = MT.eventos(self.num(self.e_e["pa"]), self.fr(self.e_e["pb"]))
            for k, lab in self.e_s.items():
                lab.set_text(f"{MT.fmt_fracao(r[k])}  =  {MT.fmt_num(float(r[k]) * 100, 6)} %")
        except ERROS as e:
            self._erro(self.e_s, e)


# ------------------------------------------------------------------ frações
class Fracoes(Pagina):
    OPS = (("+", "+"), ("-", "−"), ("*", "×"), ("/", "÷"))

    def __init__(self, av):
        super().__init__(av)
        m = self.mudou
        c = cartao("OPERAÇÃO COM FRAÇÕES")
        h = Gtk.Box(spacing=8)
        self.a = campo("3/4", m, 8)
        self.b = campo("1 2/3", m, 8)
        caixa, self.op = chips(self.OPS, "+", lambda _v: m())
        h.pack_start(self.a, False, False, 0)
        h.pack_start(caixa, False, False, 0)
        h.pack_start(self.b, False, False, 0)
        c.pack_start(h, False, False, 0)
        c.pack_start(rotulo("Aceita 3/4, número misto (1 2/3), decimal (0,25) e dízima (0,(3)).", "gc-fraco",
                            wrap=True), False, False, 0)
        self.pack_start(c, False, False, 0)
        r = cartao("RESULTADO", destaque=True)
        self.res = rotulo("—", "gc-grande")
        self.res.set_selectable(True)
        r.pack_start(self.res, False, False, 0)
        g = Gtk.Grid(column_spacing=12, row_spacing=4)
        self.r_m = {k: valor(g, i, n) for i, (k, n) in enumerate((
            ("mista", "Número misto"), ("decimal", "Decimal"), ("pct", "Porcentagem"), ("inv", "Inverso")))}
        r.pack_start(g, False, False, 0)
        self.pack_start(r, False, False, 0)
        c = cartao("DECIMAL OU DÍZIMA → FRAÇÃO")
        self.d = campo("0,1(6)", m, 14, xalign=0)
        c.pack_start(self.d, False, False, 0)
        g = Gtk.Grid(column_spacing=12, row_spacing=4)
        self.d_m = {k: valor(g, i, n) for i, (k, n) in enumerate((
            ("fracao", "Fração geratriz"), ("mista", "Número misto"), ("expansao", "Expansão decimal")))}
        c.pack_start(g, False, False, 0)
        self.pack_start(c, False, False, 0)
        self.mudou()

    def _preencher(self, x, saidas, grande=None):
        if grande is not None:
            grande.set_text(MT.fmt_fracao(x))
        if "mista" in saidas:
            saidas["mista"].set_text(MT.fmt_fracao(x, mista=True))
        if "decimal" in saidas:
            saidas["decimal"].set_text(MT.decimal_para_periodica(x))
        if "pct" in saidas:
            saidas["pct"].set_text(MT.decimal_para_periodica(x * 100) + " %")
        if "inv" in saidas:
            saidas["inv"].set_text(MT.fmt_fracao(1 / x) if x else "—")

    def calcular(self):
        try:
            a, b = self.fr(self.a), self.fr(self.b)
            op = next(k for k, bt in self.op.items() if bt.get_active())
            if op == "/" and b == 0:
                raise A.ErroCalculo("Divisão por zero")
            x = {"+": a + b, "-": a - b, "*": a * b, "/": a / b if b else F(0)}[op]
            self._preencher(x, self.r_m, self.res)
        except ERROS as e:
            self.res.set_text(_msg(e))
            for lab in self.r_m.values():
                lab.set_text("—")
        try:
            x = self.fr(self.d)
            self.d_m["fracao"].set_text(MT.fmt_fracao(x))
            self.d_m["mista"].set_text(MT.fmt_fracao(x, mista=True))
            self.d_m["expansao"].set_text(MT.decimal_para_periodica(x))
        except ERROS as e:
            self.d_m["fracao"].set_text(_msg(e))
            self.d_m["mista"].set_text("—")
            self.d_m["expansao"].set_text("—")


# ------------------------------------------------------------------ geometria
class Geometria(Pagina):
    def __init__(self, av):
        super().__init__(av)
        c = cartao("FORMA")
        self.forma = Gtk.ComboBoxText()
        for k, (nome, plana, _c) in MT.FORMAS.items():
            self.forma.append(k, ("▭  " if plana else "▣  ") + nome)
        self.forma.set_active_id("retangulo")
        self.forma.connect("changed", lambda *_: self._montar())
        c.pack_start(self.forma, False, False, 0)
        self.grade = Gtk.Grid(column_spacing=10, row_spacing=8)
        c.pack_start(self.grade, False, False, 0)
        c.pack_start(rotulo("▭ figura plana · ▣ sólido. Use a mesma unidade em todas as medidas.", "gc-fraco",
                            wrap=True), False, False, 0)
        self.pack_start(c, False, False, 0)
        r = cartao("RESULTADOS", destaque=True)
        self.res = Gtk.Grid(column_spacing=12, row_spacing=5)
        r.pack_start(self.res, False, False, 0)
        self.erro = rotulo("", "gc-erro", wrap=True)
        r.pack_start(self.erro, False, False, 0)
        self.pack_start(r, False, False, 0)
        self.campos = {}
        self._montar()

    def _montar(self):
        antigos = {k: e.get_text() for k, e in self.campos.items()}
        for w in self.grade.get_children():
            self.grade.remove(w)
        self.campos = {}
        exemplos = {"n": "6", "a": "3", "b": "4", "c": "5", "l": "2", "h": "3", "r": "1", "B": "6", "D": "8", "d": "6"}
        for i, (k, nome) in enumerate(MT.FORMAS[self.forma.get_active_id()][2]):
            self.grade.attach(rotulo(nome, "gc-sub"), 0, i, 1, 1)
            e = campo(antigos.get(k, exemplos.get(k, "1")), self.mudou, 10)
            self.grade.attach(e, 1, i, 1, 1)
            self.campos[k] = e
        self.grade.show_all()
        self.mudou()

    def calcular(self):
        for w in self.res.get_children():
            self.res.remove(w)
        self.erro.set_text("")
        try:
            v = {k: float(self.num(e)) for k, e in self.campos.items()}
            for i, (nome, x) in enumerate(MT.geometria(self.forma.get_active_id(), v)):
                lab = valor(self.res, i, nome)
                lab.set_text(x if isinstance(x, str) else MT.fmt_num(x, 10))
            self.res.show_all()
        except ERROS as e:
            self.erro.set_text(_msg(e))


# ------------------------------------------------------------------ cálculo
class Calculo(Pagina):
    def __init__(self, av, grafico=None):
        super().__init__(av)
        m = self.mudou
        topo = Gtk.Box(spacing=12)
        esq = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        c = cartao("FUNÇÃO")
        h = Gtk.Box(spacing=6)
        h.pack_start(rotulo("f(x) =", "gc-mono gc-sub"), False, False, 0)
        self.f = campo("x^3 − 3x", m, 18, xalign=0)
        h.pack_start(self.f, True, True, 0)
        c.pack_start(h, False, False, 0)
        g = Gtk.Grid(column_spacing=8, row_spacing=8)
        self.a = campo("2", m, 6)
        self.i_de, self.i_ate = campo("0", m, 6), campo("2", m, 6)
        self.lim = campo("0", m, 6)
        g.attach(rotulo("No ponto x =", "gc-sub"), 0, 0, 1, 1)
        g.attach(self.a, 1, 0, 1, 1)
        g.attach(rotulo("Integral de", "gc-sub"), 0, 1, 1, 1)
        g.attach(self.i_de, 1, 1, 1, 1)
        g.attach(rotulo("até", "gc-sub"), 2, 1, 1, 1)
        g.attach(self.i_ate, 3, 1, 1, 1)
        g.attach(rotulo("Limite com x →", "gc-sub"), 0, 2, 1, 1)
        g.attach(self.lim, 1, 2, 1, 1)
        c.pack_start(g, False, False, 0)
        c.pack_start(rotulo("Ângulos em radianos. No limite, ∞ ou inf vale para infinito. Valores numéricos "
                            "(aproximados).", "gc-fraco", wrap=True), False, False, 0)
        esq.pack_start(c, False, False, 0)
        r = cartao("RESULTADOS", destaque=True)
        gr = Gtk.Grid(column_spacing=12, row_spacing=5)
        self.r = {k: valor(gr, i, n) for i, (k, n) in enumerate((
            ("fa", "f(a)"), ("d1", "Derivada  f′(a)"), ("d2", "Segunda derivada  f″(a)"),
            ("tang", "Reta tangente"), ("int", "Integral definida"), ("lim", "Limite"),
            ("lados", "Pela esquerda / direita")))}
        r.pack_start(gr, False, False, 0)
        esq.pack_start(r, False, False, 0)
        topo.pack_start(esq, False, False, 0)
        self.grafico = grafico
        if grafico is not None:
            cg = classe(Gtk.Box(), "gc-card")
            cg.pack_start(grafico, True, True, 0)
            topo.pack_start(cg, True, True, 0)
        self.pack_start(topo, True, True, 0)
        self.mudou()

    @staticmethod
    def _ponto(texto, av):
        t = texto.strip().replace(" ", "").lower()
        if t in ("∞", "inf", "+inf", "+∞", "infinito"):
            return math.inf
        if t in ("-∞", "−∞", "-inf", "−inf", "-infinito", "−infinito"):
            return -math.inf
        return float(av.calcular(texto))

    def calcular(self):
        n = MT.fmt_num
        try:
            f = MT.Funcao(self.f.get_text())
        except ERROS as e:
            for lab in self.r.values():
                lab.set_text("—")
            self.r["fa"].set_text(_msg(e))
            if self.grafico:
                self.grafico.definir(0, "")
                self.grafico.definir(1, "")
            return
        if self.grafico:
            self.grafico.definir(0, self.f.get_text())
        try:
            a = float(self.num(self.a))
            fa = f(a)
            if not math.isfinite(fa):
                raise A.ErroCalculo("f não existe nesse ponto")
            d1, d2 = MT.derivada(f, a), MT.derivada(f, a, 2)
            self.r["fa"].set_text(n(fa, 10))
            self.r["d1"].set_text(n(d1, 8) if math.isfinite(d1) else "não existe")
            self.r["d2"].set_text(n(d2, 6) if math.isfinite(d2) else "não existe")
            if math.isfinite(d1):
                b = fa - d1 * a
                d1r, br = float(n(d1, 8).replace(".", "").replace(",", ".").replace("−", "-")), \
                    float(n(b, 8).replace(".", "").replace(",", ".").replace("−", "-"))
                self.r["tang"].set_text(f"y = {n(d1r, 8)}x {'−' if br < 0 else '+'} {n(abs(br), 8)}")
                if self.grafico:
                    self.grafico.definir(1, f"({d1r!r})*x + ({br!r})")
            else:
                self.r["tang"].set_text("—")
        except ERROS as e:
            for k in ("fa", "d1", "d2", "tang"):
                self.r[k].set_text("—")
            self.r["fa"].set_text(_msg(e))
            if self.grafico:
                self.grafico.definir(1, "")
        try:
            v = MT.integral(f, float(self.num(self.i_de)), float(self.num(self.i_ate)))
            self.r["int"].set_text(n(v, 10))
        except ERROS as e:
            self.r["int"].set_text(_msg(e))
        try:
            x0 = self._ponto(self.lim.get_text(), self.av)
            e, d, v = MT.limite(f, x0)
            self.r["lim"].set_text(n(v, 7) if v is not None else "não existe (lados diferentes)"
                                   if not (math.isnan(e) or math.isnan(d)) else "não deu para estimar")
            self.r["lados"].set_text(f"{n(e, 7)}  /  {n(d, 7)}")
        except ERROS as e:
            self.r["lim"].set_text(_msg(e))
            self.r["lados"].set_text("—")
