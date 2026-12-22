"""Gurim Agenda: eventos do Google Agenda, só para leitura (sem GTK; usado pelo app e pelo serviço).

Dois jeitos de ligar:
  endereço  o "Endereço secreto no formato iCal" que o próprio Google Agenda dá para cada agenda.
  conta     login com o Google no navegador (OAuth 2.0 para programa de computador, com PKCE). Precisa do
            código de cliente do Gurim em CLIENTE; sem ele o app mostra só o primeiro jeito.

Tudo fica em ~/.local/share/gurim-agenda/google.json, com permissão só para o dono: o endereço secreto e a
chave da conta valem como senha. O arquivo é separado de dados.json para não ir junto no backup.
Nada da agenda do computador é enviado ao Google.
"""
import base64
import bisect
import fcntl
import hashlib
import http.server
import json
import os
import re
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone

import gurim_agenda_dados as D

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None

ARQUIVO = os.path.join(D.PASTA, "google.json")
CLIENTE = "/usr/share/gurim/agenda-google.json"      # {"client_id": ..., "client_secret": ...}
ESCOPO = "https://www.googleapis.com/auth/calendar.readonly"
AUTORIZAR = "https://accounts.google.com/o/oauth2/v2/auth"
TROCAR = "https://oauth2.googleapis.com/token"
REVOGAR = "https://oauth2.googleapis.com/revoke"
API = "https://www.googleapis.com/calendar/v3"
SITE = "https://calendar.google.com/calendar"
CATEGORIA = "google"
COR = "#4285F4"
INTERVALO = 15 * 60          # s entre uma busca e outra
PASSADO, FUTURO = 120, 400   # dias guardados
MAX_BYTES = 30 * 1024 * 1024
MAX_OCORRENCIAS = 1500


class Erro(Exception):
    """Mensagem pronta para mostrar."""


class Desligada(Erro):
    """O Google recusou o endereço ou a chave: não adianta insistir."""


# ------------------------------------------------------------------ arquivo
def _vazio():
    return {"fontes": [], "conta": None, "eventos": [], "quando": 0, "erro": ""}


def ler():
    try:
        with open(ARQUIVO, encoding="utf-8") as f:
            d = json.load(f)
        if not isinstance(d, dict):
            raise ValueError
    except (OSError, ValueError):
        return _vazio()
    for k, v in _vazio().items():
        d.setdefault(k, v)
    return d


def alterar(funcao):
    os.makedirs(D.PASTA, exist_ok=True)
    with open(ARQUIVO + ".trava", "w") as trava:
        fcntl.flock(trava, fcntl.LOCK_EX)
        d = ler()
        r = funcao(d)
        tmp = ARQUIVO + ".tmp"
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass
        with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, ARQUIVO)
    return r


def ligada(d=None):
    d = d or ler()
    return bool(d["fontes"] or d["conta"])


_guardado = {"marca": 0, "eventos": [], "inicios": [], "maior": timedelta(0)}


def _recarregar():
    try:
        e = os.stat(ARQUIVO)
        marca = (e.st_mtime_ns, e.st_ino)
    except OSError:
        marca = None
    if marca == _guardado["marca"]:
        return
    itens = []
    for ev in ler()["eventos"] if marca else []:
        s, f = D.ler_dt(ev.get("inicio")), D.ler_dt(ev.get("fim"))
        if s and f:
            itens.append((s, f, ev))
    itens.sort(key=lambda x: x[0])
    _guardado.update(marca=marca, eventos=[x[2] for x in itens], inicios=[x[0] for x in itens],
                     maior=max((f - s for s, f, _e in itens), default=timedelta(0)) + timedelta(days=1))


def todos():
    _recarregar()
    return _guardado["eventos"]


def entre(a, b):
    """Eventos que podem tocar [a, b). Busca pela data: o serviço pergunta a cada segundo."""
    _recarregar()
    ini = _guardado["inicios"]
    return _guardado["eventos"][bisect.bisect_left(ini, a - _guardado["maior"]):bisect.bisect_left(ini, b)]


# ------------------------------------------------------------------ rede
class _SemDesvio(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_a, **_k):
        return None          # o endereço secreto e a chave não seguem para outro servidor


def _pedir(url, dados=None, cabecalhos=None, limite=MAX_BYTES):
    abrir = urllib.request.build_opener(_SemDesvio)
    req = urllib.request.Request(url, data=urllib.parse.urlencode(dados).encode() if dados is not None else None,
                                 headers={"User-Agent": "Gurim-Agenda", **(cabecalhos or {})})
    try:
        with abrir.open(req, timeout=30) as r:
            corpo = r.read(limite + 1)
    except urllib.error.HTTPError as e:
        if e.code in (400, 401, 403, 404, 410):
            raise Desligada(f"o Google recusou o acesso ({e.code})") from None
        raise Erro(f"o Google respondeu com erro ({e.code})") from None
    except (OSError, ValueError):
        raise Erro("sem conexão com o Google") from None
    if len(corpo) > limite:
        raise Erro("a agenda é grande demais")
    return corpo


def _pedir_json(url, dados=None, cabecalhos=None):
    try:
        r = json.loads(_pedir(url, dados, cabecalhos))
    except ValueError:
        r = None
    if not isinstance(r, dict):
        raise Erro("o Google mandou uma resposta que não entendi")
    return r


# ------------------------------------------------------------------ endereço secreto (iCal)
def conferir_endereco(texto):
    """Só aceita o endereço iCal do próprio Google Agenda. Devolve o endereço limpo."""
    t = re.sub(r"\s+", "", texto or "")
    t = re.sub(r"^webcal://", "https://", t, flags=re.I)
    p = urllib.parse.urlsplit(t)
    try:
        porta = p.port
    except ValueError:
        porta = 0
    if p.scheme != "https" or p.hostname not in ("calendar.google.com", "www.google.com") or porta not in (None, 443) \
            or p.username or not re.fullmatch(r"/calendar/ical/[^/]+/[^/]+/(basic|full)\.ics", p.path):
        if "calendar.google.com" in t:
            raise Erro("Esse é o endereço da página. Copie o \"Endereço secreto no formato iCal\", que termina em .ics.")
        raise Erro("Cole o \"Endereço secreto no formato iCal\" do Google Agenda, que termina em .ics.")
    return urllib.parse.urlunsplit(("https", p.hostname, p.path, "", ""))


def _linhas(texto):
    saida = []
    for ln in texto.replace("\r\n", "\n").split("\n"):
        if ln[:1] in (" ", "\t") and saida:
            saida[-1].append(ln[1:])
        else:
            saida.append([ln])
    return ["".join(x) for x in saida]


def _prop(ln):
    """NOME;PAR=x;PAR="a:b":valor → (nome, {par: x}, valor)."""
    m = re.match(r'([A-Za-z0-9-]+)((?:;[A-Za-z0-9-]+=(?:"[^"]*"|[^":;]*))*):(.*)$', ln, re.S)
    if not m:
        return None, {}, ""
    pars = {k.upper(): v.strip('"') for k, v in re.findall(r';([A-Za-z0-9-]+)=("[^"]*"|[^":;]*)', m[2])}
    return m[1].upper(), pars, m[3]


def _fuso(nome):
    try:
        return ZoneInfo(nome)
    except Exception:
        return None


def _quando(valor, pars, padrao=None):
    """datetime com fuso, datetime sem fuso (hora do lugar) ou date."""
    v = valor.strip()
    if pars.get("VALUE") == "DATE" or re.fullmatch(r"\d{8}", v):
        return datetime.strptime(v[:8], "%Y%m%d").date()
    dt = datetime.strptime(v.rstrip("Z")[:15], "%Y%m%dT%H%M%S")
    if v.endswith("Z"):
        return dt.replace(tzinfo=timezone.utc)
    f = _fuso(pars.get("TZID", "")) or padrao
    return dt.replace(tzinfo=f) if f else dt


def _local(q):
    if not isinstance(q, datetime):
        return datetime(q.year, q.month, q.day)
    return q.astimezone().replace(tzinfo=None) if q.tzinfo else q


def _duracao(v):
    m = re.fullmatch(r"([+-]?)P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?", v.strip())
    if not m:
        return None
    n = [int(x or 0) for x in m.groups()[1:]]
    t = timedelta(weeks=n[0], days=n[1], hours=n[2], minutes=n[3], seconds=n[4])
    return -t if m[1] == "-" else t


def _blocos(texto):
    """[{propriedades do VEVENT}], nome da agenda."""
    eventos, atual, alarme, nome, padrao = [], None, False, "", None
    for ln in _linhas(texto):
        n, pars, valor = _prop(ln)
        if n is None:
            continue
        if n == "BEGIN" and valor == "VEVENT":
            atual, alarme = {"exdate": [], "rdate": [], "avisos": []}, False
        elif n == "END" and valor == "VEVENT":
            if atual and atual.get("inicio") is not None:
                eventos.append(atual)
            atual = None
        elif atual is None:
            if n == "X-WR-CALNAME":
                nome = D._ics_desescapar(valor)
            elif n == "X-WR-TIMEZONE":
                padrao = _fuso(valor.strip())
        elif n in ("BEGIN", "END") and valor == "VALARM":
            alarme = n == "BEGIN"
        elif alarme:
            t = _duracao(valor) if n == "TRIGGER" and pars.get("RELATED") != "END" else None
            if t is not None and t <= timedelta(0):
                atual["avisos"].append(int(-t.total_seconds() // 60))
        else:
            try:
                if n in ("SUMMARY", "LOCATION", "DESCRIPTION"):
                    atual[n] = D._ics_desescapar(valor)
                elif n in ("UID", "RRULE", "STATUS"):
                    atual[n] = valor.strip()
                elif n in ("DTSTART", "DTEND", "RECURRENCE-ID"):
                    atual[{"DTSTART": "inicio", "DTEND": "fim"}.get(n, "de")] = _quando(valor, pars, padrao)
                elif n == "DURATION":
                    atual["duracao"] = _duracao(valor)
                elif n in ("EXDATE", "RDATE") and pars.get("VALUE") != "PERIOD":
                    atual[n.lower()] += [_quando(v, pars, padrao) for v in valor.split(",") if v.strip()]
            except ValueError:
                continue
    return eventos, nome


def _chave(q):
    """O mesmo instante escrito de jeitos diferentes (UTC, fuso) dá a mesma chave."""
    if not isinstance(q, datetime):
        return q.isoformat()
    return q.astimezone(timezone.utc).isoformat() if q.tzinfo else q.isoformat()


def _repeticoes(b, a, z):
    """Inícios das repetições do bloco dentro de [a, z] (datetimes locais)."""
    from dateutil.rrule import rrulestr, rruleset
    ini = b["inicio"]
    so_data = not isinstance(ini, datetime)
    base = datetime(ini.year, ini.month, ini.day) if so_data else ini

    def igualar(q):       # mesma natureza do início: a conta não mistura com e sem fuso
        if not isinstance(q, datetime):
            q = datetime(q.year, q.month, q.day, base.hour, base.minute, base.second)
            return q.replace(tzinfo=base.tzinfo)
        if base.tzinfo:
            return q.astimezone(base.tzinfo) if q.tzinfo else q.replace(tzinfo=base.tzinfo)
        return _local(q)
    regra = b["RRULE"]
    m = re.search(r"UNTIL=(\d{8})(T\d{6})?(Z?)", regra)
    if m:
        if base.tzinfo:
            ate = datetime.strptime(m[1] + (m[2] or "T235959"), "%Y%m%dT%H%M%S")
            ate = ate.replace(tzinfo=timezone.utc if m[3] else base.tzinfo).astimezone(timezone.utc)
            novo = ate.strftime("UNTIL=%Y%m%dT%H%M%SZ")
        else:
            novo = "UNTIL=" + m[1] + (m[2] or "T235959")
        regra = regra[:m.start()] + novo + regra[m.end():]
    conj = rruleset()
    conj.rrule(rrulestr(regra, dtstart=base))
    for q in b["rdate"]:
        conj.rdate(igualar(q))
    for q in b["exdate"]:
        conj.exdate(igualar(q))
    de, ate = a, z
    if base.tzinfo:
        de, ate = a.astimezone(), z.astimezone()
    r = []
    for q in conj.xafter(de, inc=True):
        if q > ate or len(r) >= MAX_OCORRENCIAS:
            break
        r.append(q.date() if so_data else q)
    return r


def _evento(b, ini, fonte, agenda):
    dia = not isinstance(ini, datetime)
    fim, dur = b.get("fim"), b.get("duracao")
    if fim is not None:
        dur = (fim - b["inicio"]) if dia == (not isinstance(fim, datetime)) and \
            getattr(fim, "tzinfo", None) == getattr(b["inicio"], "tzinfo", None) else _local(fim) - _local(b["inicio"])
    if dur is None or dur < timedelta(0):
        dur = timedelta(days=1) if dia else timedelta(0)
    s = _local(ini)
    f = s + dur
    if dia:
        f = max(s, f - timedelta(days=1))
    ident = hashlib.sha1(f"{fonte}|{b.get('UID', '')}|{_chave(ini)}".encode()).hexdigest()[:16]
    return {"id": "g" + ident, "titulo": b.get("SUMMARY") or "(sem título)", "local": b.get("LOCATION", ""),
            "descricao": re.sub(r"<[^>]+>", "", re.sub(r"<br\s*/?>|</p>", "\n", b.get("DESCRIPTION", ""))).strip(),
            "inicio": s.date().isoformat() if dia else s.isoformat(timespec="minutes"),
            "fim": f.date().isoformat() if dia else f.isoformat(timespec="minutes"),
            "dia_inteiro": dia, "categoria": CATEGORIA, "rec": {}, "excecoes": [], "google": agenda,
            "aviso": min(b["avisos"]) if b["avisos"] else None}


def eventos_do_ics(texto, fonte="", hoje=None):
    """(eventos já desdobrados, nome da agenda)."""
    if "BEGIN:VCALENDAR" not in texto[:2000]:
        raise Erro("esse endereço não devolveu uma agenda")
    hoje = hoje or datetime.now()
    a, z = hoje - timedelta(days=PASSADO), hoje + timedelta(days=FUTURO)
    blocos, nome = _blocos(texto)
    mudados = {(b.get("UID"), _chave(b["de"])) for b in blocos if b.get("de") is not None}
    r = []
    for b in blocos:
        if b.get("STATUS", "").upper() == "CANCELLED":
            continue
        inicios = [b["inicio"]]
        if b.get("RRULE") and b.get("de") is None:
            try:
                inicios = [q for q in _repeticoes(b, a - timedelta(days=31), z)
                           if (b.get("UID"), _chave(q)) not in mudados]
            except (ValueError, TypeError, OverflowError):
                pass              # regra que não entendi: ao menos a primeira vez aparece
        for q in inicios:
            ev = _evento(b, q, fonte, nome)
            if D.ler_dt(ev["fim"]) >= a and D.ler_dt(ev["inicio"]) <= z:
                r.append(ev)
    return r, nome


# ------------------------------------------------------------------ conta (OAuth)
def cliente():
    try:
        with open(CLIENTE, encoding="utf-8") as f:
            c = json.load(f)
        return c if c.get("client_id") else None
    except (OSError, ValueError, AttributeError):
        return None


PAGINA = ("<!doctype html><html lang=pt-BR><meta charset=utf-8><title>Gurim Agenda</title>"
          "<body style='font:18px system-ui;display:grid;place-items:center;height:90vh;margin:0;"
          "background:#08112b;color:#fff'><p>%s</p>")


class Login:
    """Um login no navegador. abrir → endereço; esperar() bloqueia (rode numa thread) até a volta."""

    def __init__(self):
        self.c = cliente()
        if not self.c:
            raise Erro("o login com o Google ainda não está disponível")
        self.estado = secrets.token_urlsafe(24)
        self.verificador = secrets.token_urlsafe(64)
        self.resposta, self.parar = None, False
        dono = self

        class Volta(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
                certo = secrets.compare_digest(q.get("state", [""])[0], dono.estado)
                if certo:
                    dono.resposta = q
                texto = ("Pronto. Pode fechar esta aba e voltar à Gurim Agenda." if certo and q.get("code")
                         else "O login não foi concluído. Volte à Gurim Agenda.")
                corpo = (PAGINA % texto).encode()
                self.send_response(200 if certo else 400)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(corpo)))
                self.end_headers()
                self.wfile.write(corpo)

            def log_message(self, *_a):
                pass
        self.servidor = http.server.HTTPServer(("127.0.0.1", 0), Volta)
        self.servidor.timeout = 1
        self.volta = f"http://127.0.0.1:{self.servidor.server_port}"
        desafio = base64.urlsafe_b64encode(hashlib.sha256(self.verificador.encode()).digest()).rstrip(b"=").decode()
        self.endereco = AUTORIZAR + "?" + urllib.parse.urlencode({
            "client_id": self.c["client_id"], "redirect_uri": self.volta, "response_type": "code", "scope": ESCOPO,
            "code_challenge": desafio, "code_challenge_method": "S256", "state": self.estado,
            "access_type": "offline", "prompt": "consent"})

    def esperar(self, limite=300):
        fim = time.monotonic() + limite
        try:
            while self.resposta is None and not self.parar and time.monotonic() < fim:
                self.servidor.handle_request()
        finally:
            self.servidor.server_close()
        if self.parar:
            raise Erro("login cancelado")
        if self.resposta is None:
            raise Erro("o login demorou demais. Tente de novo")
        if not self.resposta.get("code"):
            raise Erro("o acesso não foi autorizado")
        r = _pedir_json(TROCAR, {"client_id": self.c["client_id"], "client_secret": self.c.get("client_secret", ""),
                                 "code": self.resposta["code"][0], "code_verifier": self.verificador,
                                 "grant_type": "authorization_code", "redirect_uri": self.volta})
        if not r.get("refresh_token") or not r.get("access_token"):
            raise Erro("o Google não liberou o acesso à agenda")
        conta = {"chave": r["refresh_token"], "passe": r["access_token"], "nome": "",
                 "vence": time.time() + int(r.get("expires_in", 3600)) - 60, "ocultas": []}
        alterar(lambda d: d.__setitem__("conta", conta))


def _passe(conta):
    if conta.get("passe") and conta.get("vence", 0) > time.time():
        return conta["passe"]
    c = cliente()
    if not c:
        raise Erro("o login com o Google não está disponível")
    r = _pedir_json(TROCAR, {"client_id": c["client_id"], "client_secret": c.get("client_secret", ""),
                             "refresh_token": conta["chave"], "grant_type": "refresh_token"})
    if not r.get("access_token"):
        raise Erro("o Google não renovou o acesso")
    conta["passe"], conta["vence"] = r["access_token"], time.time() + int(r.get("expires_in", 3600)) - 60
    return conta["passe"]


def _paginas(url, pars, passe):
    for _ in range(40):
        r = _pedir_json(url + "?" + urllib.parse.urlencode(pars), cabecalhos={"Authorization": "Bearer " + passe})
        yield r
        if not r.get("nextPageToken"):
            return
        pars = {**pars, "pageToken": r["nextPageToken"]}


def _da_conta(conta, hoje):
    passe = _passe(conta)
    r = []
    for pag in _paginas(API + "/users/me/calendarList", {"maxResults": 250}, passe):
        for cal in pag.get("items", []):
            if cal.get("primary"):
                conta["nome"] = cal.get("id", "")
            if cal.get("selected", False) and "#holiday@" not in cal.get("id", ""):     # feriados o app já tem
                r += _da_agenda(cal, passe, hoje)
    return r


def _da_agenda(cal, passe, hoje):
    pars = {"singleEvents": "true", "maxResults": 2500,
            "timeMin": (hoje - timedelta(days=PASSADO)).astimezone().isoformat(timespec="seconds"),
            "timeMax": (hoje + timedelta(days=FUTURO)).astimezone().isoformat(timespec="seconds")}
    nome = cal.get("summaryOverride") or cal.get("summary") or ""
    r = []
    for pag in _paginas(f"{API}/calendars/{urllib.parse.quote(cal['id'], safe='')}/events", pars, passe):
        padrao = pag.get("defaultReminders", [])
        for e in pag.get("items", []):
            if e.get("status") == "cancelled" or not e.get("start"):
                continue

            def ler_q(x):
                return date.fromisoformat(x["date"]) if x.get("date") else \
                    datetime.fromisoformat(x["dateTime"].replace("Z", "+00:00"))
            lem = e.get("reminders") or {}
            av = [int(x.get("minutes", 0)) for x in (padrao if lem.get("useDefault") else lem.get("overrides", []))
                  if x.get("method") == "popup"]
            try:
                ini = ler_q(e["start"])
                b = {"inicio": ini, "fim": ler_q(e.get("end") or e["start"]), "UID": e.get("id", ""), "avisos": av,
                     "SUMMARY": e.get("summary", ""), "LOCATION": e.get("location", ""),
                     "DESCRIPTION": e.get("description", "")}
                ev = _evento(b, ini, cal["id"], nome)
            except (KeyError, ValueError):
                continue
            if not av:
                ev["aviso"] = -1          # aqui o Google diz que não tem aviso
            if re.match(r"https://(www|calendar)\.google\.com/calendar/", e.get("htmlLink", "")):
                ev["link"] = e["htmlLink"]
            r.append(ev)
    return r


# ------------------------------------------------------------------ uso pelo app e pelo serviço
def ligar_endereco(texto):
    """Confere, baixa e guarda. Devolve o nome da agenda."""
    url = conferir_endereco(texto)
    ident = hashlib.sha1(url.encode()).hexdigest()[:12]
    try:
        evs, nome = eventos_do_ics(_pedir(url).decode("utf-8", "replace"), ident)
    except Desligada:
        raise Erro("O Google não reconheceu esse endereço. Copie de novo o endereço secreto da agenda.") from None
    nome = nome or "Google Agenda"

    def f(d):
        d["fontes"] = [x for x in d["fontes"] if x["id"] != ident] + [{"id": ident, "url": url, "nome": nome, "erro": ""}]
        d["eventos"] = [x for x in d["eventos"] if x.get("fonte") != ident] + [{**x, "fonte": ident} for x in evs]
        d["quando"], d["erro"] = time.time(), ""
    alterar(f)
    return nome


def desligar(ident):
    """ident: id de um endereço ou "conta". Os eventos dela saem junto; no Google nada muda."""
    conta = ler()["conta"] if ident == "conta" else None

    def f(d):
        if ident == "conta":
            d["conta"] = None
        d["fontes"] = [x for x in d["fontes"] if x["id"] != ident]
        d["eventos"] = [x for x in d["eventos"] if x.get("fonte") != ident]
    alterar(f)
    if conta:
        try:
            _pedir(REVOGAR, {"token": conta["chave"]})
        except Erro:
            pass


def sincronizar(forcar=False):
    """Busca tudo de novo. O que falhar mantém os eventos da última vez. Devolve o texto do erro ("" = certo)."""
    d = ler()
    if not ligada(d) or (not forcar and 0 <= time.time() - d["quando"] < INTERVALO):
        return d["erro"]
    hoje, novos, erros, conta = datetime.now(), {}, {}, d["conta"]
    for x in d["fontes"]:
        try:
            novos[x["id"]] = eventos_do_ics(_pedir(x["url"]).decode("utf-8", "replace"), x["id"], hoje)
        except Desligada:
            erros[x["id"]] = "o endereço secreto não vale mais. Cole o novo"
        except Erro as e:
            erros[x["id"]] = str(e)
    if conta:
        chave = conta["chave"]
        try:
            novos["conta"] = (_da_conta(conta, hoje), conta["nome"])
        except Desligada:
            erros["conta"] = "o acesso à conta foi encerrado. Entre de novo"
        except Erro as e:
            erros["conta"] = str(e)

    def f(g):
        vivos = {x["id"] for x in g["fontes"]}
        if conta and g["conta"] and g["conta"]["chave"] == chave:
            g["conta"] = conta
            vivos.add("conta")
        for x in g["fontes"]:
            x["erro"] = erros.get(x["id"], "")
            if x["id"] in novos and novos[x["id"]][1]:
                x["nome"] = novos[x["id"]][1]
        if g["conta"]:
            g["conta"]["erro"] = erros.get("conta", "")
        for ident in vivos & set(novos):
            g["eventos"] = [e for e in g["eventos"] if e.get("fonte") != ident] + \
                [{**e, "fonte": ident} for e in novos[ident][0]]
        g["quando"] = time.time()
        g["erro"] = next(iter(erros.values()), "")
        return g["erro"]
    return alterar(f)


def endereco_no_site(ev, dia):
    return ev.get("link") or f"{SITE}/r/day/{dia.year}/{dia.month}/{dia.day}"
