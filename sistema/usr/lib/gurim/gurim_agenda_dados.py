"""Gurim Agenda: dados e regras (sem GTK; usado pelo app e pelo serviço em segundo plano).

Tudo fica em ~/.local/share/gurim-agenda/dados.json (nada sai do computador). Os eventos do Google Agenda, para
quem ligar, ficam à parte e só para leitura (gurim_agenda_google.py). App e serviço
gravam pelo mesmo caminho: alterar(funcao) trava o arquivo, relê, aplica e grava de uma vez.

Itens:
  eventos     {id, titulo, inicio, fim, dia_inteiro, local, descricao, categoria, aviso (min ou -1),
               rec: {freq: "" | diaria | semanal | mensal | anual, intervalo, dias [0=seg..6=dom], ate, vezes},
               excecoes: [data ISO de ocorrências apagadas]}
  alarmes     {id, nome, descricao, hora "HH:MM", dias [0..6] (vazio = uma vez), ativo, toque, volume (0..1),
               gradual, soneca (min), soneca_ate (epoch)}
  temporizadores {id, nome, duracao (s), fim (epoch, rodando) | None, restante (s, pausado), repetir, toque, tocou}
  lembretes   {id, titulo, quando (ISO), rec (freq), prioridade (0 baixa, 1 média, 2 alta), categoria, concluido,
               avisado (ISO da ocorrência já avisada)}
  especiais   {id, nome, tipo, dia, mes, ano (opcional), aviso_dias}
  cidades     [[nome, fuso]]
  cronometro  [{quando, total, voltas[]}]  (histórico)
  historico   [{quando, tipo, titulo}]     (avisos que o serviço deu)
  config      ver CONFIG_PADRAO
"""
import calendar
import copy
import fcntl
import json
import os
import re
import sys
import time
import uuid
from datetime import date, datetime, timedelta

try:
    from zoneinfo import ZoneInfo, available_timezones
except ImportError:  # pragma: no cover
    ZoneInfo = None

    def available_timezones():
        return set()

PASTA = os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "gurim-agenda")
ARQUIVO = os.path.join(PASTA, "dados.json")
ESTADO_SERVICO = os.path.join(PASTA, "servico.json")

DIAS_CURTOS = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]
DIAS_LETRA = ["S", "T", "Q", "Q", "S", "S", "D"]
DIAS_LONGOS = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"]
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
         "novembro", "dezembro"]
MESES_CURTOS = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]

CATEGORIAS_PADRAO = [
    {"id": "pessoal", "nome": "Pessoal", "cor": "#3B82F6"},
    {"id": "trabalho", "nome": "Trabalho", "cor": "#F6B800"},
    {"id": "estudos", "nome": "Estudos", "cor": "#8B5CF6"},
    {"id": "saude", "nome": "Saúde", "cor": "#10B981"},
    {"id": "familia", "nome": "Família", "cor": "#EC4899"},
    {"id": "outros", "nome": "Outros", "cor": "#64748B"},
]
COR_FERIADO = "#EF4444"
COR_ESPECIAL = "#F97316"

CONFIG_PADRAO = {
    "tema": "sistema",            # sistema | claro | escuro
    "formato_24h": True,
    "primeiro_dia": 6,            # 6 = domingo, 0 = segunda
    "uf": "",                     # feriados estaduais
    "comemorativas": True,        # Dia das Mães, Dia dos Pais...
    "feriados": True,
    "soneca": 5,
    "toque": "alarm-clock-elapsed",
    "volume": 0.8,
    "gradual": True,
    "toque_temporizador": "complete",
    "hora_especiais": "09:00",
    "aviso_evento": 15,
    "categorias": CATEGORIAS_PADRAO,
    "categorias_ocultas": [],
    "visao": "mes",
}

TOQUES = [("alarm-clock-elapsed", "Despertador"), ("phone-incoming-call", "Chamada"), ("bell", "Sino"),
          ("complete", "Concluído"), ("message-new-instant", "Mensagem"), ("dialog-information", "Aviso"),
          ("service-login", "Suave"), ("desktop-login", "Gurim (canto)")]
PASTAS_SONS = ["/usr/share/sounds/gurim/stereo", "/usr/share/sounds/freedesktop/stereo",
               "/usr/share/sounds/ocean/stereo", "/usr/share/sounds/oxygen/stereo"]

AVISOS = [(-1, "Sem aviso"), (0, "Na hora"), (5, "5 minutos antes"), (10, "10 minutos antes"),
          (15, "15 minutos antes"), (30, "30 minutos antes"), (60, "1 hora antes"), (120, "2 horas antes"),
          (1440, "1 dia antes"), (2880, "2 dias antes"), (10080, "1 semana antes")]
FREQS = [("", "Não repete"), ("diaria", "Todo dia"), ("semanal", "Toda semana"), ("mensal", "Todo mês"),
         ("anual", "Todo ano")]
PRIORIDADES = ["Baixa", "Média", "Alta"]
TIPOS_ESPECIAIS = [("aniversario", "Aniversário"), ("casamento", "Casamento"), ("comemorativa", "Data comemorativa"),
                   ("memoria", "Em memória"), ("personalizada", "Personalizada")]


def novo_id():
    return uuid.uuid4().hex[:12]


def caminho_som(nome):
    """Arquivo do toque (nome do tema de sons ou caminho)."""
    if nome and os.path.isabs(nome) and os.path.exists(nome):
        return nome
    for pasta in PASTAS_SONS:
        for ext in (".oga", ".ogg", ".wav"):
            p = os.path.join(pasta, (nome or "") + ext)
            if os.path.exists(p):
                return p
    for pasta in PASTAS_SONS:
        p = os.path.join(pasta, "alarm-clock-elapsed.oga")
        if os.path.exists(p):
            return p
    return None


# ------------------------------------------------------------------ arquivo
def vazio():
    return {"versao": 1, "eventos": [], "alarmes": [], "temporizadores": [], "lembretes": [], "especiais": [],
            "cidades": [["São Paulo", "America/Sao_Paulo"], ["Lisboa", "Europe/Lisbon"],
                        ["Nova York", "America/New_York"], ["Tóquio", "Asia/Tokyo"]],
            "cronometro": [], "historico": [], "config": copy.deepcopy(CONFIG_PADRAO)}


def _completar(d):
    base = vazio()
    if not isinstance(d, dict):
        return base
    for k, v in base.items():
        if k not in d or type(d[k]) is not type(v):
            d[k] = v
    cfg = d["config"]
    for k, v in CONFIG_PADRAO.items():
        cfg.setdefault(k, copy.deepcopy(v))
    return d


def ler(arquivo=None):
    try:
        with open(arquivo or ARQUIVO, encoding="utf-8") as f:
            return _completar(json.load(f))
    except (OSError, ValueError):
        return vazio()


def _gravar(d, arquivo):
    os.makedirs(os.path.dirname(arquivo), exist_ok=True)
    tmp = arquivo + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, arquivo)


def alterar(funcao, arquivo=None):
    """Trava, relê, chama funcao(dados) e grava. Devolve os dados novos (e o que a função devolver)."""
    arquivo = arquivo or ARQUIVO
    os.makedirs(os.path.dirname(arquivo), exist_ok=True)
    with open(arquivo + ".trava", "w") as trava:
        fcntl.flock(trava, fcntl.LOCK_EX)
        d = ler(arquivo)
        r = funcao(d)
        d["versao"] = int(d.get("versao", 1)) + 1
        _gravar(d, arquivo)
    return d, r


def achar(lista, ident):
    for x in lista:
        if x.get("id") == ident:
            return x
    return None


def trocar_item(d, chave, item):
    """Põe item (pelo id) na lista d[chave]; novo se não existir."""
    lista = d[chave]
    for i, x in enumerate(lista):
        if x.get("id") == item.get("id"):
            lista[i] = item
            return item
    item.setdefault("id", novo_id())
    lista.append(item)
    return item


def apagar_item(d, chave, ident):
    d[chave] = [x for x in d[chave] if x.get("id") != ident]


def registrar(d, tipo, titulo, quando=None):
    d["historico"].append({"quando": (quando or datetime.now()).isoformat(timespec="seconds"),
                           "tipo": tipo, "titulo": titulo})
    del d["historico"][:-300]


# ------------------------------------------------------------------ datas e horas
def ler_dt(texto):
    if not texto:
        return None
    if isinstance(texto, datetime):
        return texto
    if isinstance(texto, date):
        return datetime(texto.year, texto.month, texto.day)
    try:
        return datetime.fromisoformat(str(texto)).replace(tzinfo=None)
    except ValueError:
        return None


def hora_texto(dt, h24=True):
    if not h24:
        h = dt.hour % 12 or 12
        return f"{h}:{dt.minute:02d} {'AM' if dt.hour < 12 else 'PM'}"
    return f"{dt.hour:02d}:{dt.minute:02d}"


def data_curta(d):
    return f"{d.day:02d}/{d.month:02d}/{d.year}"


def data_extensa(d, com_semana=True, com_ano=True):
    t = f"{d.day} de {MESES[d.month - 1]}"
    if com_ano:
        t += f" de {d.year}"
    if com_semana:
        t = f"{DIAS_LONGOS[d.weekday()]}, " + t
    return t


def dia_relativo(d, hoje=None):
    hoje = hoje or date.today()
    n = (d - hoje).days
    if n == 0:
        return "hoje"
    if n == 1:
        return "amanhã"
    if n == -1:
        return "ontem"
    if 1 < n < 7:
        return DIAS_LONGOS[d.weekday()]
    return f"{d.day:02d}/{d.month:02d}" + ("" if d.year == hoje.year else f"/{d.year}")


def duracao_texto(seg, curto=False):
    """3 h 05 min / 2 dias 4 h / 45 s."""
    seg = int(round(seg))
    if seg < 60:
        return f"{seg} s"
    m, _s = divmod(seg, 60)
    h, m = divmod(m, 60)
    dias, h = divmod(h, 24)
    if dias:
        return f"{dias} dia{'s' if dias > 1 else ''}" + (f" {h} h" if h else "")
    if h:
        return f"{h} h" + (f" {m:02d} min" if m else "")
    return f"{m} min"


def ler_data(texto, hoje=None):
    """dd/mm/aaaa, dd/mm/aa, dd/mm, ISO, hoje, amanhã."""
    hoje = hoje or date.today()
    t = (texto or "").strip().lower()
    if t in ("hoje", ""):
        return hoje
    if t in ("amanhã", "amanha"):
        return hoje + timedelta(days=1)
    if t == "ontem":
        return hoje - timedelta(days=1)
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", t)
    if m:
        return date(int(m[1]), int(m[2]), int(m[3]))
    m = re.fullmatch(r"(\d{1,2})[/.\-](\d{1,2})(?:[/.\-](\d{2,4}))?", t)
    if not m:
        raise ValueError("Data inválida (use dd/mm/aaaa)")
    ano = int(m[3]) if m[3] else hoje.year
    if ano < 100:
        ano += 2000
    return date(ano, int(m[2]), int(m[1]))


def ler_hora(texto):
    t = (texto or "").strip().lower().replace("h", ":").replace(".", ":")
    m = re.fullmatch(r"(\d{1,2})(?::(\d{0,2}))?\s*(am|pm)?", t)
    if not m:
        raise ValueError("Hora inválida (use hh:mm)")
    h, mi = int(m[1]), int(m[2] or 0)
    if m[3] == "pm" and h < 12:
        h += 12
    if m[3] == "am" and h == 12:
        h = 0
    if not (0 <= h < 24 and 0 <= mi < 60):
        raise ValueError("Hora inválida")
    return h, mi


# ------------------------------------------------------------------ feriados
def pascoa(ano):
    a, b, c = ano % 19, ano // 100, ano % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l_ = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l_) // 451
    mes = (h + l_ - 7 * m + 114) // 31
    dia = (h + l_ - 7 * m + 114) % 31 + 1
    return date(ano, mes, dia)


def _n_domingo(ano, mes, n):
    d = date(ano, mes, 1)
    d += timedelta(days=(6 - d.weekday()) % 7)
    return d + timedelta(weeks=n - 1)


ESTADUAIS = {
    "AC": [(1, 23, "Dia do Evangélico"), (6, 15, "Aniversário do Acre"), (8, 6, "Revolução Acreana"),
           (9, 5, "Dia da Amazônia"), (11, 17, "Tratado de Petrópolis")],
    "AL": [(6, 24, "São João"), (6, 29, "São Pedro"), (9, 16, "Emancipação de Alagoas")],
    "AM": [(9, 5, "Elevação do Amazonas"), (12, 8, "Nossa Senhora da Conceição")],
    "AP": [(3, 19, "São José"), (10, 5, "Criação do Amapá")],
    "BA": [(7, 2, "Independência da Bahia")],
    "CE": [(3, 19, "São José"), (3, 25, "Data Magna do Ceará")],
    "DF": [(11, 30, "Dia do Evangélico")],
    "MA": [(7, 28, "Adesão do Maranhão")],
    "MS": [(10, 11, "Criação de Mato Grosso do Sul")],
    "PA": [(8, 15, "Adesão do Pará")],
    "PB": [(8, 5, "Fundação da Paraíba")],
    "PE": [(3, 6, "Revolução Pernambucana"), (6, 24, "São João")],
    "PI": [(10, 19, "Dia do Piauí")],
    "PR": [(12, 19, "Emancipação do Paraná")],
    "RJ": [(4, 23, "São Jorge")],
    "RN": [(10, 3, "Mártires de Cunhaú e Uruaçu")],
    "RO": [(1, 4, "Criação de Rondônia"), (6, 18, "Dia do Evangélico")],
    "RR": [(10, 5, "Criação de Roraima")],
    "RS": [(9, 20, "Revolução Farroupilha")],
    "SE": [(7, 8, "Emancipação de Sergipe")],
    "SP": [(7, 9, "Revolução Constitucionalista")],
    "TO": [(9, 8, "Nossa Senhora da Natividade"), (10, 5, "Criação do Tocantins")],
}
UFS = ["", "AC", "AL", "AM", "AP", "BA", "CE", "DF", "ES", "GO", "MA", "MG", "MS", "MT", "PA", "PB", "PE", "PI",
       "PR", "RJ", "RN", "RO", "RR", "RS", "SC", "SE", "SP", "TO"]


def feriados(ano, uf="", comemorativas=False):
    """{date: [(nome, tipo)]}, tipo: nacional | ponto | estadual | comemorativa."""
    p = pascoa(ano)
    lista = [(date(ano, 1, 1), "Confraternização Universal", "nacional"),
             (p - timedelta(days=48), "Carnaval", "ponto"), (p - timedelta(days=47), "Carnaval", "ponto"),
             (p - timedelta(days=46), "Quarta-feira de Cinzas", "ponto"),
             (p - timedelta(days=2), "Sexta-feira Santa", "nacional"), (p, "Páscoa", "comemorativa"),
             (date(ano, 4, 21), "Tiradentes", "nacional"), (date(ano, 5, 1), "Dia do Trabalho", "nacional"),
             (p + timedelta(days=60), "Corpus Christi", "ponto"),
             (date(ano, 9, 7), "Independência do Brasil", "nacional"),
             (date(ano, 10, 12), "Nossa Senhora Aparecida", "nacional"),
             (date(ano, 11, 2), "Finados", "nacional"), (date(ano, 11, 15), "Proclamação da República", "nacional"),
             (date(ano, 12, 25), "Natal", "nacional")]
    if ano >= 2024:
        lista.append((date(ano, 11, 20), "Dia da Consciência Negra", "nacional"))
    for mes, dia, nome in ESTADUAIS.get(uf or "", []):
        lista.append((date(ano, mes, dia), nome, "estadual"))
    if comemorativas:
        lista += [(date(ano, 3, 8), "Dia Internacional da Mulher", "comemorativa"),
                  (_n_domingo(ano, 5, 2), "Dia das Mães", "comemorativa"),
                  (date(ano, 6, 12), "Dia dos Namorados", "comemorativa"),
                  (_n_domingo(ano, 8, 2), "Dia dos Pais", "comemorativa"),
                  (date(ano, 10, 12), "Dia das Crianças", "comemorativa"),
                  (date(ano, 10, 15), "Dia do Professor", "comemorativa"),
                  (date(ano, 12, 24), "Véspera de Natal", "comemorativa"),
                  (date(ano, 12, 31), "Véspera de Ano-Novo", "comemorativa")]
    r = {}
    for d, nome, tipo in lista:
        r.setdefault(d, []).append((nome, tipo))
    return r


def feriados_entre(a, b, cfg):
    """{date: [(nome, tipo)]} de a até b (inclusive), conforme a configuração."""
    r = {}
    if not cfg.get("feriados", True):
        return r
    for ano in range(a.year, b.year + 1):
        for d, itens in feriados(ano, cfg.get("uf", ""), cfg.get("comemorativas", True)).items():
            if a <= d <= b:
                r[d] = itens
    return r


# ------------------------------------------------------------------ recorrência
def _somar_meses(d, n):
    m = d.month - 1 + n
    ano, mes = d.year + m // 12, m % 12 + 1
    return ano, mes


def datas_da_regra(inicio, rec, ate_data, limite=5000):
    """Gera as datas (date) da regra a partir de inicio (date) até ate_data (inclusive)."""
    freq = (rec or {}).get("freq") or ""
    intervalo = max(1, int((rec or {}).get("intervalo") or 1))
    fim = ler_dt((rec or {}).get("ate"))
    vezes = int((rec or {}).get("vezes") or 0)
    if fim:
        ate_data = min(ate_data, fim.date())
    n = 0
    if not freq:
        if inicio <= ate_data:
            yield inicio
        return
    if freq == "diaria":
        d = inicio
        while d <= ate_data and n < limite:
            yield d
            n += 1
            if vezes and n >= vezes:
                return
            d += timedelta(days=intervalo)
        return
    if freq == "semanal":
        dias = sorted(set((rec or {}).get("dias") or [inicio.weekday()]))
        seg = inicio - timedelta(days=inicio.weekday())
        k = 0
        while n < limite:
            base = seg + timedelta(weeks=k * intervalo)
            if base > ate_data:
                return
            for wd in dias:
                d = base + timedelta(days=wd)
                if d < inicio:
                    continue
                if d > ate_data:
                    return
                yield d
                n += 1
                if vezes and n >= vezes:
                    return
            k += 1
        return
    if freq in ("mensal", "anual"):
        passo = intervalo * (12 if freq == "anual" else 1)
        k = 0
        while n < limite:
            ano, mes = _somar_meses(inicio, k * passo)
            if date(ano, mes, 1) > ate_data:
                return
            k += 1
            if inicio.day > calendar.monthrange(ano, mes)[1]:
                continue           # 31 em mês de 30 dias, 29/02 em ano comum: pula
            d = date(ano, mes, inicio.day)
            if d > ate_data:
                return
            yield d
            n += 1
            if vezes and n >= vezes:
                return


def ocorrencias(ev, a, b):
    """Ocorrências do evento que tocam o intervalo [a, b) (datetimes): lista de (inicio, fim)."""
    ini, fim = ler_dt(ev.get("inicio")), ler_dt(ev.get("fim"))
    if ini is None:
        return []
    if ev.get("dia_inteiro"):
        ini = datetime(ini.year, ini.month, ini.day)
        fim = datetime(fim.year, fim.month, fim.day) + timedelta(days=1) if fim else ini + timedelta(days=1)
        if fim <= ini:
            fim = ini + timedelta(days=1)
    if fim is None or fim < ini:
        fim = ini + timedelta(hours=1)
    dur = fim - ini
    exc = set(ev.get("excecoes") or [])
    r = []
    for d in datas_da_regra(ini.date(), ev.get("rec"), (b - timedelta(microseconds=1)).date()):
        s = datetime.combine(d, ini.time())
        e = s + dur
        if e > a and s < b and d.isoformat() not in exc:
            r.append((s, e))
    return r


def do_google(a=None, b=None):
    """Eventos do Google Agenda guardados (todos, ou os que podem tocar [a, b))."""
    try:
        import gurim_agenda_google as G
        return G.todos() if a is None else G.entre(a, b)
    except Exception as e:           # a agenda do computador abre mesmo com a parte do Google estragada
        print("gurim-agenda: Google Agenda:", e, file=sys.stderr)
        return []


def eventos_entre(d, a, b, categorias_ocultas=()):
    """[(inicio, fim, evento)] ordenado, com os do Google Agenda."""
    r = []
    for ev in d["eventos"] + do_google(a, b):
        if ev.get("categoria") in categorias_ocultas:
            continue
        for s, e in ocorrencias(ev, a, b):
            r.append((s, e, ev))
    r.sort(key=lambda x: (not x[2].get("dia_inteiro"), x[0], x[2].get("titulo", "")))
    return r


def proximos(d, agora=None, dias=30, n=12):
    """Próximos compromissos: eventos, lembretes pendentes e datas especiais."""
    agora = agora or datetime.now()
    fim = agora + timedelta(days=dias)
    r = []
    for s, e, ev in eventos_entre(d, agora, fim, d["config"].get("categorias_ocultas", [])):
        r.append((s, "evento", ev))
    for lb in d["lembretes"]:
        q = ler_dt(lb.get("quando"))
        if not lb.get("concluido") and q and q <= fim:
            r.append((q, "lembrete", lb))
    for es in d["especiais"]:
        prox = proxima_especial(es, agora.date())
        if prox and prox <= fim.date():
            r.append((datetime.combine(prox, datetime.min.time()), "especial", es))
    r.sort(key=lambda x: x[0])
    return r[:n]


def resumo_rec(rec):
    freq = (rec or {}).get("freq") or ""
    if not freq:
        return ""
    i = int(rec.get("intervalo") or 1)
    nomes = {"diaria": ("Todo dia", "dias"), "semanal": ("Toda semana", "semanas"),
             "mensal": ("Todo mês", "meses"), "anual": ("Todo ano", "anos")}
    t = nomes[freq][0] if i == 1 else f"A cada {i} {nomes[freq][1]}"
    if freq == "semanal" and rec.get("dias"):
        t += " (" + ", ".join(DIAS_CURTOS[x] for x in sorted(rec["dias"])) + ")"
    if rec.get("ate"):
        t += f" até {data_curta(ler_dt(rec['ate']).date())}"
    elif rec.get("vezes"):
        t += f", {rec['vezes']} vezes"
    return t


# ------------------------------------------------------------------ alarmes
def proximo_alarme(al, agora):
    """datetime do próximo toque do alarme depois de agora (None se desligado)."""
    if not al.get("ativo", True):
        return None
    soneca = al.get("soneca_ate")
    if soneca and (soneca > agora.timestamp() or not al.get("dias")):
        # alarme de uma vez com soneca: a soneca é o único toque que falta (mesmo que já tenha passado)
        return datetime.fromtimestamp(soneca)
    try:
        h, m = ler_hora(al.get("hora", "07:00"))
    except ValueError:
        return None
    dias = al.get("dias") or []
    for k in range(0, 8):
        dia = agora.date() + timedelta(days=k)
        if dias and dia.weekday() not in dias:
            continue
        dt = datetime.combine(dia, datetime.min.time()).replace(hour=h, minute=m)
        if dt > agora:
            return dt
    return None


def dias_alarme_texto(dias):
    dias = sorted(set(dias or []))
    if not dias:
        return "Uma vez"
    if dias == list(range(7)):
        return "Todos os dias"
    if dias == list(range(5)):
        return "Dias úteis (seg a sex)"
    if dias == [5, 6]:
        return "Fim de semana"
    return ", ".join(DIAS_CURTOS[d] for d in dias)


def proximo_de_todos(d, agora=None):
    """(datetime, alarme) do alarme mais próximo, ou (None, None)."""
    agora = agora or datetime.now()
    melhor = (None, None)
    for al in d["alarmes"]:
        p = proximo_alarme(al, agora)
        if p and (melhor[0] is None or p < melhor[0]):
            melhor = (p, al)
    return melhor


# ------------------------------------------------------------------ lembretes
def proxima_ocorrencia(quando, freq, depois):
    """Próxima data/hora da recorrência do lembrete depois de 'depois'."""
    if not freq:
        return None
    q = quando
    for _ in range(100000):
        if freq == "diaria":
            q += timedelta(days=1)
        elif freq == "semanal":
            q += timedelta(weeks=1)
        elif freq in ("mensal", "anual"):
            passo = 12 if freq == "anual" else 1
            ano, mes = _somar_meses(q, passo)
            dia = min(quando.day, calendar.monthrange(ano, mes)[1])
            q = q.replace(year=ano, month=mes, day=dia)
        else:
            return None
        if q > depois:
            return q
    return None


def concluir_lembrete(lb, agora=None):
    """Concluído: recorrente pula para a próxima vez; simples fica marcado."""
    agora = agora or datetime.now()
    freq = lb.get("rec") or ""
    q = ler_dt(lb.get("quando")) or agora
    if freq:
        prox = proxima_ocorrencia(q, freq, max(q, agora))
        lb["quando"] = prox.isoformat(timespec="minutes")
        lb["avisado"] = ""
        lb["concluido"] = False
    else:
        lb["concluido"] = True
        lb["feito_em"] = agora.isoformat(timespec="minutes")
    return lb


# ------------------------------------------------------------------ datas especiais
def proxima_especial(es, hoje):
    try:
        mes, dia = int(es["mes"]), int(es["dia"])
    except (KeyError, ValueError, TypeError):
        return None
    for ano in (hoje.year, hoje.year + 1, hoje.year + 2, hoje.year + 3, hoje.year + 4):
        if dia > calendar.monthrange(ano, mes)[1]:
            continue            # 29/02 só em ano bissexto
        d = date(ano, mes, dia)
        if d >= hoje:
            return d
    return None


def texto_especial(es, hoje):
    """('faltam 12 dias', 'faz 30 anos')."""
    prox = proxima_especial(es, hoje)
    if prox is None:
        return "", ""
    n = (prox - hoje).days
    falta = "é hoje!" if n == 0 else ("amanhã" if n == 1 else f"faltam {n} dias")
    anos = ""
    if es.get("ano"):
        k = prox.year - int(es["ano"])
        if k > 0:
            verbo = {"aniversario": "faz", "casamento": "completa"}.get(es.get("tipo"), "")
            anos = f"{verbo} {k} ano{'s' if k > 1 else ''}".strip()
    return falta, anos


# ------------------------------------------------------------------ temporizador
def restante(t, agora=None):
    agora = agora or time.time()
    if t.get("fim"):
        return max(0.0, t["fim"] - agora)
    return float(t.get("restante", t.get("duracao", 0)))


# ------------------------------------------------------------------ relógio mundial
CIDADES = [
    ("São Paulo", "America/Sao_Paulo"), ("Rio de Janeiro", "America/Sao_Paulo"), ("Brasília", "America/Sao_Paulo"),
    ("Belo Horizonte", "America/Sao_Paulo"), ("Porto Alegre", "America/Sao_Paulo"), ("Curitiba", "America/Sao_Paulo"),
    ("Salvador", "America/Bahia"), ("Recife", "America/Recife"), ("Fortaleza", "America/Fortaleza"),
    ("Belém", "America/Belem"), ("Manaus", "America/Manaus"), ("Cuiabá", "America/Cuiaba"),
    ("Campo Grande", "America/Campo_Grande"), ("Porto Velho", "America/Porto_Velho"),
    ("Boa Vista", "America/Boa_Vista"), ("Rio Branco", "America/Rio_Branco"), ("Fernando de Noronha", "America/Noronha"),
    ("Buenos Aires", "America/Argentina/Buenos_Aires"), ("Santiago", "America/Santiago"),
    ("Montevidéu", "America/Montevideo"), ("Assunção", "America/Asuncion"), ("Lima", "America/Lima"),
    ("Bogotá", "America/Bogota"), ("Caracas", "America/Caracas"), ("La Paz", "America/La_Paz"),
    ("Cidade do México", "America/Mexico_City"), ("Nova York", "America/New_York"),
    ("Miami", "America/New_York"), ("Chicago", "America/Chicago"), ("Denver", "America/Denver"),
    ("Los Angeles", "America/Los_Angeles"), ("São Francisco", "America/Los_Angeles"), ("Toronto", "America/Toronto"),
    ("Vancouver", "America/Vancouver"), ("Anchorage", "America/Anchorage"), ("Honolulu", "Pacific/Honolulu"),
    ("Havana", "America/Havana"), ("Lisboa", "Europe/Lisbon"), ("Porto", "Europe/Lisbon"),
    ("Açores", "Atlantic/Azores"), ("Madeira", "Atlantic/Madeira"), ("Londres", "Europe/London"),
    ("Dublin", "Europe/Dublin"), ("Madri", "Europe/Madrid"), ("Barcelona", "Europe/Madrid"), ("Paris", "Europe/Paris"),
    ("Bruxelas", "Europe/Brussels"), ("Amsterdã", "Europe/Amsterdam"), ("Berlim", "Europe/Berlin"),
    ("Roma", "Europe/Rome"), ("Milão", "Europe/Rome"), ("Zurique", "Europe/Zurich"), ("Viena", "Europe/Vienna"),
    ("Praga", "Europe/Prague"), ("Varsóvia", "Europe/Warsaw"), ("Estocolmo", "Europe/Stockholm"),
    ("Oslo", "Europe/Oslo"), ("Copenhague", "Europe/Copenhagen"), ("Helsinque", "Europe/Helsinki"),
    ("Atenas", "Europe/Athens"), ("Istambul", "Europe/Istanbul"), ("Kiev", "Europe/Kyiv"), ("Moscou", "Europe/Moscow"),
    ("Cairo", "Africa/Cairo"), ("Luanda", "Africa/Luanda"), ("Maputo", "Africa/Maputo"), ("Praia", "Atlantic/Cape_Verde"),
    ("Bissau", "Africa/Bissau"), ("São Tomé", "Africa/Sao_Tome"), ("Joanesburgo", "Africa/Johannesburg"),
    ("Lagos", "Africa/Lagos"), ("Nairóbi", "Africa/Nairobi"), ("Casablanca", "Africa/Casablanca"),
    ("Dubai", "Asia/Dubai"), ("Tel Aviv", "Asia/Jerusalem"), ("Riad", "Asia/Riyadh"), ("Teerã", "Asia/Tehran"),
    ("Mumbai", "Asia/Kolkata"), ("Nova Délhi", "Asia/Kolkata"), ("Daca", "Asia/Dhaka"), ("Bangcoc", "Asia/Bangkok"),
    ("Singapura", "Asia/Singapore"), ("Jacarta", "Asia/Jakarta"), ("Hong Kong", "Asia/Hong_Kong"),
    ("Pequim", "Asia/Shanghai"), ("Xangai", "Asia/Shanghai"), ("Taipé", "Asia/Taipei"), ("Seul", "Asia/Seoul"),
    ("Tóquio", "Asia/Tokyo"), ("Manila", "Asia/Manila"), ("Díli", "Asia/Dili"), ("Macau", "Asia/Macau"),
    ("Sydney", "Australia/Sydney"), ("Melbourne", "Australia/Melbourne"), ("Perth", "Australia/Perth"),
    ("Auckland", "Pacific/Auckland"), ("UTC", "UTC"),
]


def _sem_acento(t):
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", t.lower()) if unicodedata.category(c) != "Mn")


def procurar_cidade(texto, n=12):
    """Cidades da lista e fusos do sistema que combinam com o texto: [(nome, fuso)]."""
    t = _sem_acento(texto.strip())
    if not t:
        return []
    r = [c for c in CIDADES if t in _sem_acento(c[0])]
    vistos = {c[1] for c in r}
    for z in sorted(available_timezones()):
        if len(r) >= n:
            break
        if "/" in z and t in _sem_acento(z) and z not in vistos and not z.startswith(("Etc/", "SystemV/")):
            r.append((z.rsplit("/", 1)[-1].replace("_", " "), z))
    return r[:n]


def hora_em(fuso, quando=None):
    """datetime consciente no fuso (quando: datetime consciente; padrão agora)."""
    quando = quando or datetime.now().astimezone()
    try:
        return quando.astimezone(ZoneInfo(fuso))
    except Exception:
        return quando


def diferenca_texto(dt_fuso, dt_local):
    seg = (dt_fuso.utcoffset() - dt_local.utcoffset()).total_seconds()
    if seg == 0:
        return "mesmo horário"
    h, resto = divmod(abs(int(seg)), 3600)
    t = f"{h} h" + (f" {resto // 60:02d}" if resto else "")
    return ("+" if seg > 0 else "−") + t


def em_horario_de_verao(dt):
    try:
        return bool(dt.dst()) and dt.dst().total_seconds() != 0
    except Exception:
        return False


def utc_texto(dt):
    off = dt.utcoffset().total_seconds()
    s = "+" if off >= 0 else "−"
    h, r = divmod(abs(int(off)), 3600)
    return f"UTC{s}{h}" + (f":{r // 60:02d}" if r else "")


# ------------------------------------------------------------------ ICS (iCalendar)
def _ics_escapar(t):
    return (t or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _ics_desescapar(t):
    return re.sub(r"\\([nN;,\\])", lambda m: "\n" if m[1] in "nN" else m[1], t)


def exportar_ics(d):
    linhas = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Gurim OS//Gurim Agenda//PT", "CALSCALE:GREGORIAN"]
    carimbo = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
    mapa = {"diaria": "DAILY", "semanal": "WEEKLY", "mensal": "MONTHLY", "anual": "YEARLY"}
    for ev in d["eventos"]:
        ini, fim = ler_dt(ev["inicio"]), ler_dt(ev.get("fim")) or ler_dt(ev["inicio"])
        linhas += ["BEGIN:VEVENT", f"UID:{ev['id']}@gurim-agenda", f"DTSTAMP:{carimbo}",
                   f"SUMMARY:{_ics_escapar(ev.get('titulo'))}"]
        if ev.get("dia_inteiro"):
            linhas += [f"DTSTART;VALUE=DATE:{ini:%Y%m%d}", f"DTEND;VALUE=DATE:{fim + timedelta(days=1):%Y%m%d}"]
        else:
            linhas += [f"DTSTART:{ini:%Y%m%dT%H%M%S}", f"DTEND:{fim:%Y%m%dT%H%M%S}"]
        if ev.get("local"):
            linhas.append(f"LOCATION:{_ics_escapar(ev['local'])}")
        if ev.get("descricao"):
            linhas.append(f"DESCRIPTION:{_ics_escapar(ev['descricao'])}")
        if ev.get("categoria"):
            linhas.append(f"CATEGORIES:{_ics_escapar(ev['categoria'])}")
        rec = ev.get("rec") or {}
        if rec.get("freq"):
            r = f"RRULE:FREQ={mapa[rec['freq']]}"
            if int(rec.get("intervalo") or 1) > 1:
                r += f";INTERVAL={int(rec['intervalo'])}"
            if rec["freq"] == "semanal" and rec.get("dias"):
                r += ";BYDAY=" + ",".join(["MO", "TU", "WE", "TH", "FR", "SA", "SU"][x] for x in sorted(rec["dias"]))
            if rec.get("ate"):
                r += f";UNTIL={ler_dt(rec['ate']):%Y%m%d}T235959"
            elif rec.get("vezes"):
                r += f";COUNT={int(rec['vezes'])}"
            linhas.append(r)
        for x in ev.get("excecoes") or []:
            dx = ler_dt(x)
            linhas.append(f"EXDATE;VALUE=DATE:{dx:%Y%m%d}" if ev.get("dia_inteiro")
                          else f"EXDATE:{datetime.combine(dx.date(), ini.time()):%Y%m%dT%H%M%S}")
        if int(ev.get("aviso", -1)) >= 0:
            linhas += ["BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{_ics_escapar(ev.get('titulo'))}",
                       f"TRIGGER:-PT{int(ev['aviso'])}M", "END:VALARM"]
        linhas.append("END:VEVENT")
    linhas.append("END:VCALENDAR")
    # linhas de no máximo 75 octetos (dobra com espaço)
    saida = []
    for ln in linhas:
        b = ln.encode()
        while len(b) > 75:
            corte = 75
            while corte > 0 and (b[corte] & 0xC0) == 0x80:
                corte -= 1
            saida.append(b[:corte].decode())
            b = b" " + b[corte:]
        saida.append(b.decode())
    return "\r\n".join(saida) + "\r\n"


def _ics_dt(valor, params):
    v = valor.strip()
    if "VALUE=DATE" in params or re.fullmatch(r"\d{8}", v):
        return datetime.strptime(v[:8], "%Y%m%d"), True
    utc = v.endswith("Z")
    dt = datetime.strptime(v.rstrip("Z")[:15], "%Y%m%dT%H%M%S")
    if utc:
        dt = dt.replace(tzinfo=ZoneInfo("UTC")).astimezone().replace(tzinfo=None)
    else:
        m = re.search(r"TZID=([^;:]+)", params)
        if m and ZoneInfo:
            try:
                dt = dt.replace(tzinfo=ZoneInfo(m[1])).astimezone().replace(tzinfo=None)
            except Exception:
                pass
    return dt, False


def importar_ics(texto):
    """Lista de eventos (no formato da agenda) lidos de um .ics."""
    linhas = []
    for ln in texto.replace("\r\n", "\n").split("\n"):
        if ln.startswith((" ", "\t")) and linhas:
            linhas[-1] += ln[1:]
        else:
            linhas.append(ln)
    eventos, atual, em_alarme = [], None, False
    inverso = {"DAILY": "diaria", "WEEKLY": "semanal", "MONTHLY": "mensal", "YEARLY": "anual"}
    for ln in linhas:
        if ln == "BEGIN:VEVENT":
            atual = {"id": novo_id(), "titulo": "", "local": "", "descricao": "", "categoria": "pessoal",
                     "aviso": -1, "rec": {}, "excecoes": []}
            continue
        if atual is None or ":" not in ln:
            continue
        if ln == "BEGIN:VALARM":
            em_alarme = True
            continue
        if ln == "END:VALARM":
            em_alarme = False
            continue
        if ln == "END:VEVENT":
            if atual.get("inicio"):
                eventos.append(atual)
            atual = None
            continue
        chave, valor = ln.split(":", 1)
        nome, _, params = chave.partition(";")
        nome = nome.upper()
        if em_alarme:
            m = re.fullmatch(r"-?P(?:(\d+)W)?(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:\d+S)?", valor.strip())
            if nome == "TRIGGER" and m:
                atual["aviso"] = (int(m[1] or 0) * 10080 + int(m[2] or 0) * 1440 + int(m[3] or 0) * 60
                                  + int(m[4] or 0))
            continue
        if nome == "SUMMARY":
            atual["titulo"] = _ics_desescapar(valor)
        elif nome == "LOCATION":
            atual["local"] = _ics_desescapar(valor)
        elif nome == "DESCRIPTION":
            atual["descricao"] = _ics_desescapar(valor)
        elif nome == "DTSTART":
            dt, dia = _ics_dt(valor, params)
            atual["inicio"] = dt.isoformat(timespec="minutes")
            atual["dia_inteiro"] = dia
        elif nome == "DTEND":
            dt, dia = _ics_dt(valor, params)
            if dia:
                dt -= timedelta(days=1)
            atual["fim"] = dt.isoformat(timespec="minutes")
        elif nome == "EXDATE":
            for v in valor.split(","):
                atual["excecoes"].append(_ics_dt(v, params)[0].date().isoformat())
        elif nome == "RRULE":
            p = dict(x.split("=", 1) for x in valor.split(";") if "=" in x)
            rec = {"freq": inverso.get(p.get("FREQ", ""), ""), "intervalo": int(p.get("INTERVAL", 1))}
            if p.get("BYDAY") and rec["freq"] == "semanal":
                cod = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"]
                rec["dias"] = [cod.index(x[-2:]) for x in p["BYDAY"].split(",") if x[-2:] in cod]
            if p.get("UNTIL"):
                rec["ate"] = _ics_dt(p["UNTIL"], "")[0].date().isoformat()
            if p.get("COUNT"):
                rec["vezes"] = int(p["COUNT"])
            atual["rec"] = rec
    for ev in eventos:
        if not ev.get("fim"):
            ev["fim"] = ev["inicio"]
    return eventos


# ------------------------------------------------------------------ busca
def buscar(d, texto, agora=None):
    """[(quando, tipo, item, linha)] de eventos, lembretes, alarmes e datas especiais."""
    agora = agora or datetime.now()
    t = _sem_acento(texto.strip())
    if not t:
        return []
    r = []
    for ev in d["eventos"] + do_google():
        if t in _sem_acento(" ".join([ev.get("titulo", ""), ev.get("local", ""), ev.get("descricao", "")])):
            proximas = ocorrencias(ev, agora - timedelta(days=1), agora + timedelta(days=800))
            quando = proximas[0][0] if proximas else ler_dt(ev["inicio"])
            r.append((quando, "evento", ev, ev.get("local", "")))
    for lb in d["lembretes"]:
        if t in _sem_acento(lb.get("titulo", "")):
            r.append((ler_dt(lb.get("quando")) or agora, "lembrete", lb, "concluído" if lb.get("concluido") else ""))
    for al in d["alarmes"]:
        if t in _sem_acento(al.get("nome", "") + " " + al.get("descricao", "")):
            r.append((proximo_alarme(al, agora) or agora, "alarme", al, dias_alarme_texto(al.get("dias"))))
    for es in d["especiais"]:
        if t in _sem_acento(es.get("nome", "")):
            p = proxima_especial(es, agora.date())
            r.append((datetime.combine(p, datetime.min.time()) if p else agora, "especial", es, ""))
    r.sort(key=lambda x: (x[0] < agora - timedelta(days=1), x[0]))
    return r
