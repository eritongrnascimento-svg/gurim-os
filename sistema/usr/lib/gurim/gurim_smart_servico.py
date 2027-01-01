"""Gurim Smart, lado do PC: troca de arquivos com o app do celular pela rede local.

Protocolo v1 (o app Android fala exatamente isto; mude os dois juntos):
- Descoberta: o celular manda por UDP (broadcast, porta 47821) o texto "GURIM-SMART?1". O PC responde para quem
  perguntou com JSON {"gurim_smart":1, "id", "nome", "porta", "impressao"}; "impressao" é o SHA-256 do certificado.
- Tudo o mais é HTTPS na porta 47820, com um certificado próprio do PC (criado na primeira vez). O celular aceita
  só o certificado com a impressão que guardou ao parear.
- Pareamento: o PC mostra um código de 6 dígitos (vale 5 minutos, 5 tentativas). O celular manda
  POST /v1/parear {"aparelho", "nome", "prova"} com prova = HMAC-SHA256(chave=código, texto=impressão + aparelho).
  Quem estiver no meio da conexão apresenta outro certificado, então a prova não fecha e o pareamento falha.
  Resposta: {"token", "id", "nome"}. O PC guarda só o hash do token.
- Pedidos pareados levam "Authorization: Bearer <token>" e "X-Aparelho: <id>".
  PUT /v1/arquivos/<nome>  corpo = o arquivo (Content-Length obrigatório) → vai para Downloads/Gurim Smart
  GET /v1/caixa            arquivos que o PC separou para este celular (gurim-smart --enviar)
  GET /v1/caixa/<id>       baixa um deles;  DELETE /v1/caixa/<id>  o celular confirma que recebeu
  DELETE /v1/aparelho      o celular desfaz o pareamento
  GET /v1/esperar?ate=N    o celular fica conectado: a resposta só sai quando houver arquivo na caixa (ou em até
                           N segundos, máx. 55) → {"caixa": n}. É o que deixa o app receber sem estar aberto.
  Comandos (controlar o PC pelo celular): ver gurim_smart_comandos. Só com "comandos" ligado para o aparelho.
  Pedidos das IAs (aprovar, responder, mandar instruções): ver gurim_smart_ia. Só com "ia"/"ia_instrucoes" ligados.
  POST /v1/webcam          o celular como webcam do PC (quadros JPEG): ver gurim_smart_webcam.
"""
from __future__ import annotations

import contextlib
import fcntl
import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import socket
import ssl
import stat
import subprocess
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

VERSAO = "1.4.7"
RECURSOS = ["arquivos", "caixa", "esperar", "comandos", "ia", "webcam"]
ESPERA_MAX = 55
_novidade_caixa = threading.Condition()
PROTOCOLO = 1
PORTA = 47820
PORTA_DESCOBERTA = 47821
PERGUNTA = b"GURIM-SMART?1"
VALIDADE_CODIGO = 300          # segundos
TENTATIVAS_CODIGO = 5
VALIDADE_CAIXA = 7 * 86400     # arquivo separado para o celular some da caixa depois de 7 dias
BLOCO = 256 * 1024


# ── onde ficam as coisas ──────────────────────────────────────────────────
def pasta_dados() -> Path:
    base = os.environ.get("GURIM_SMART_DADOS") or os.path.join(
        os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "gurim-smart")
    p = Path(base)
    p.mkdir(parents=True, exist_ok=True, mode=0o700)
    return p


def pasta_recebidos() -> Path:
    if os.environ.get("GURIM_SMART_RECEBIDOS"):
        p = Path(os.environ["GURIM_SMART_RECEBIDOS"])
    else:
        try:
            d = subprocess.run(["xdg-user-dir", "DOWNLOAD"], capture_output=True, text=True, timeout=3).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            d = ""
        p = Path(d or os.path.expanduser("~/Downloads")) / "Gurim Smart"
    p.mkdir(parents=True, exist_ok=True)
    # até a 1.4.5 esta pasta podia nascer trancada (0600): devolve a entrada ao dono, sem mexer no resto
    modo = p.stat()
    if modo.st_uid == os.getuid() and stat.S_IMODE(modo.st_mode) == 0o600:
        os.chmod(p, 0o700)
    return p


def _ler_json(nome: str, padrao):
    try:
        return json.loads((pasta_dados() / nome).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return padrao


def _gravar_json(nome: str, valor) -> None:
    alvo = pasta_dados() / nome
    tmp = alvo.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(valor, f, ensure_ascii=False, indent=1)
    os.replace(tmp, alvo)


@contextlib.contextmanager
def _trava():
    """Uma trava de arquivo para o serviço, a janela e o --enviar não gravarem os JSON ao mesmo tempo."""
    with open(pasta_dados() / ".trava", "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def nome_do_pc() -> str:
    try:
        n = subprocess.run(["hostnamectl", "--pretty"], capture_output=True, text=True, timeout=3).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        n = ""
    return n or socket.gethostname()


def config() -> dict:
    with _trava():
        c = _ler_json("config.json", {})
        if not c.get("id"):
            c["id"] = secrets.token_hex(8)
            _gravar_json("config.json", c)
    return c


# ── certificado ───────────────────────────────────────────────────────────
def certificado() -> tuple[Path, Path]:
    d = pasta_dados()
    cert, chave = d / "cert.pem", d / "chave.pem"
    if not (cert.exists() and chave.exists()):
        subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1",
                        "-nodes", "-days", "3650", "-subj", "/CN=gurim-smart", "-keyout", str(chave), "-out", str(cert)],
                       check=True, capture_output=True)
        os.chmod(chave, 0o600)
    return cert, chave


def impressao() -> str:
    der = ssl.PEM_cert_to_DER_cert(certificado()[0].read_text())
    return hashlib.sha256(der).hexdigest()


# ── aparelhos e pareamento ────────────────────────────────────────────────
def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def aparelhos() -> dict:
    return _ler_json("aparelhos.json", {})


def ligar_comandos(aparelho: str, sim: bool) -> None:
    """Liga/desliga o controle do PC por este celular (padrão: desligado)."""
    with _trava():
        ap = aparelhos()
        if aparelho in ap:
            ap[aparelho]["comandos"] = bool(sim)
            _gravar_json("aparelhos.json", ap)


def ligar_chave(aparelho: str, chave: str, sim: bool) -> None:
    """Chaves por aparelho: "comandos", "ia" e "ia_instrucoes" (todas desligadas por padrão)."""
    if chave not in ("comandos", "ia", "ia_instrucoes"):
        raise ValueError(chave)
    with _trava():
        ap = aparelhos()
        if aparelho in ap:
            ap[aparelho][chave] = bool(sim)
            _gravar_json("aparelhos.json", ap)


def esquecer(aparelho: str) -> bool:
    with _trava():
        ap = aparelhos()
        if ap.pop(aparelho, None) is None:
            return False
        _gravar_json("aparelhos.json", ap)
        caixa = [x for x in _ler_json("caixa.json", []) if x.get("para") != aparelho]
        _gravar_json("caixa.json", caixa)
    return True


def novo_codigo() -> str:
    codigo = f"{secrets.randbelow(10 ** 6):06d}"
    with _trava():
        _gravar_json("pareamento.json", {"codigo": codigo, "expira": time.time() + VALIDADE_CODIGO, "tentativas": 0})
    return codigo


def codigo_atual() -> dict | None:
    p = _ler_json("pareamento.json", None)
    return p if p and p.get("expira", 0) > time.time() and p.get("tentativas", 0) < TENTATIVAS_CODIGO else None


def cancelar_codigo() -> None:
    with _trava():
        with contextlib.suppress(FileNotFoundError):
            (pasta_dados() / "pareamento.json").unlink()


def prova(codigo: str, imp: str, aparelho: str) -> str:
    return hmac.new(codigo.encode(), (imp + aparelho).encode(), hashlib.sha256).hexdigest()


def parear(aparelho: str, nome: str, prova_recebida: str, imp: str) -> dict | None:
    """Confere a prova; certo → registra o aparelho e devolve o token. Errado → gasta uma tentativa."""
    with _trava():
        p = _ler_json("pareamento.json", None)
        if not p or p.get("expira", 0) <= time.time() or p.get("tentativas", 0) >= TENTATIVAS_CODIGO:
            return None
        if not hmac.compare_digest(prova(p["codigo"], imp, aparelho).encode(), (prova_recebida or "").encode("utf-8", "replace")):
            p["tentativas"] = p.get("tentativas", 0) + 1
            _gravar_json("pareamento.json", p)
            return None
        (pasta_dados() / "pareamento.json").unlink()
        token = secrets.token_urlsafe(32)
        ap = aparelhos()
        ap[aparelho] = {"nome": nome[:60] or "Celular", "token": _hash(token), "pareado_em": time.time(),
                        "visto_em": time.time(), "comandos": False}
        _gravar_json("aparelhos.json", ap)
    _avisar("Celular pareado", f"{nome or 'Celular'} agora troca arquivos com este computador.")
    return {"token": token}


def autenticar(aparelho: str, token: str) -> dict | None:
    a = aparelhos().get(aparelho or "")
    if a and token and hmac.compare_digest(a["token"], _hash(token)):
        return a
    return None


def marcar_visto(aparelho: str) -> None:
    with _trava():
        ap = aparelhos()
        if aparelho in ap and time.time() - ap[aparelho].get("visto_em", 0) > 60:
            ap[aparelho]["visto_em"] = time.time()
            _gravar_json("aparelhos.json", ap)


# ── caixa de saída (PC → celular) ─────────────────────────────────────────
def enviar(caminhos: list[str], para: str = "") -> int:
    """Separa arquivos para o(s) celular(es) buscarem. para = id do aparelho, ou "" para todos."""
    n = 0
    with _trava():
        caixa = _limpar_caixa(_ler_json("caixa.json", []))
        destinos = [para] if para else list(aparelhos())
        for c in caminhos:
            p = Path(c).resolve()
            if not p.is_file():
                continue
            for d in destinos:
                caixa.append({"id": secrets.token_hex(8), "caminho": str(p), "nome": p.name, "tamanho": p.stat().st_size,
                              "para": d, "criado": time.time()})
                n += 1
        _gravar_json("caixa.json", caixa)
    with _novidade_caixa:
        _novidade_caixa.notify_all()
    return n


def _limpar_caixa(caixa: list) -> list:
    agora = time.time()
    return [x for x in caixa if agora - x.get("criado", 0) < VALIDADE_CAIXA and os.path.isfile(x.get("caminho", ""))]


def caixa_de(aparelho: str) -> list[dict]:
    return [{k: x[k] for k in ("id", "nome", "tamanho", "criado")}
            for x in _limpar_caixa(_ler_json("caixa.json", [])) if x["para"] == aparelho]


def tirar_da_caixa(aparelho: str, item: str) -> dict | None:
    with _trava():
        caixa = _ler_json("caixa.json", [])
        achado = next((x for x in caixa if x["id"] == item and x["para"] == aparelho), None)
        if achado:
            _gravar_json("caixa.json", [x for x in caixa if x is not achado])
    return achado


# ── recebidos (celular → PC) ──────────────────────────────────────────────
def nome_seguro(nome: str) -> str:
    nome = os.path.basename(nome.replace("\\", "/")).strip()
    nome = re.sub(r"[\x00-\x1f/]", "", nome).lstrip(".")[:180]
    return nome or "arquivo"


def nome_livre(pasta: Path, nome: str) -> Path:
    alvo = pasta / nome
    base, ext = os.path.splitext(nome)
    n = 2
    while alvo.exists():
        alvo = pasta / f"{base} ({n}){ext}"
        n += 1
    return alvo


def _avisar(titulo: str, texto: str, pasta: Path | None = None) -> None:
    """Notificação do Plasma; com pasta, ganha o botão "Abrir pasta". Nunca trava o serviço."""
    if os.environ.get("GURIM_SMART_SEM_AVISO"):
        return

    def rodar():
        cmd = ["notify-send", "-a", "Gurim Smart", "-i", "gurim-smart", titulo, texto]
        if pasta:
            cmd[1:1] = ["--action=abrir=Abrir pasta", "--wait"]
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
            if pasta and r.stdout.strip() == "abrir":
                subprocess.Popen(["xdg-open", str(pasta)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError):
            pass
    threading.Thread(target=rodar, daemon=True).start()


# ── HTTPS ─────────────────────────────────────────────────────────────────
class Pedido(BaseHTTPRequestHandler):
    server_version = f"GurimSmart/{VERSAO}"
    protocol_version = "HTTP/1.1"
    timeout = 60

    def log_message(self, fmt, *args):     # sem log de cada pedido (não vazar nomes de arquivo no journal)
        pass

    def _json(self, codigo: int, corpo) -> None:
        dados = json.dumps(corpo, ensure_ascii=False).encode()
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(dados)))
        self.end_headers()
        self.wfile.write(dados)

    def _erro(self, codigo: int, msg: str) -> None:
        self.close_connection = True
        self._json(codigo, {"erro": msg})

    def _corpo_json(self, maximo=4096) -> dict:
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = 0
        if n <= 0 or n > maximo:
            self.close_connection = True      # o corpo ficou sem ler
            return {}
        try:
            d = json.loads(self.rfile.read(n))
            return d if isinstance(d, dict) else {}
        except ValueError:
            return {}

    def _aparelho(self) -> str | None:
        ap = self.headers.get("X-Aparelho", "")
        tok = self.headers.get("Authorization", "").removeprefix("Bearer ").strip()
        if not autenticar(ap, tok):
            self._erro(401, "Este celular não está pareado com o computador.")
            return None
        marcar_visto(ap)
        return ap

    def _rota(self) -> list[str]:
        return [urllib.parse.unquote(x) for x in urllib.parse.urlsplit(self.path).path.strip("/").split("/")]

    def do_GET(self):
        r = self._rota()
        if r == ["v1", "oi"]:
            c = self.server.info
            return self._json(200, {"gurim_smart": PROTOCOLO, "id": c["id"], "nome": c["nome"], "versao": VERSAO,
                                    "recursos": RECURSOS})
        if r == ["v1", "esperar"]:
            ap = self._aparelho()
            if not ap:
                return
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            try:
                ate = max(1, min(ESPERA_MAX, int(q.get("ate", ["50"])[0])))
            except ValueError:
                ate = 50
            import gurim_smart_ia as ia
            fim = time.monotonic() + ate
            n, m = len(caixa_de(ap)), ia.mudou(ap)
            while not n and not m and time.monotonic() < fim and not self.server.parando.is_set():
                with _novidade_caixa:
                    _novidade_caixa.wait(min(5, fim - time.monotonic()))   # e confere de 5 em 5 s (--enviar é outro processo)
                n, m = len(caixa_de(ap)), ia.mudou(ap)
            return self._json(200, {"caixa": n, "ia": ia.pendentes(ap), "ia_mudou": m})
        if r == ["v1", "ia"]:
            ap = self._aparelho()
            if not ap:
                return
            import gurim_smart_ia as ia
            d = aparelhos().get(ap, {})
            return self._json(200, {"pedidos": ia.lista_do_celular(ap), "aprovar": bool(d.get("ia")),
                                    "instrucoes": bool(d.get("ia_instrucoes"))})
        if r in (["v1", "estado"], ["v1", "comandos"], ["v1", "apps"]):
            ap = self._aparelho()
            if not ap or not self._comandos_ligados(ap):
                return
            import gurim_smart_comandos as cmd
            return self._json(200, {"estado": cmd.estado, "comandos": cmd.lista, "apps": lambda: {"apps": cmd.apps()}}[r[1]]())
        if r == ["v1", "caixa"]:
            ap = self._aparelho()
            if ap:
                self._json(200, {"arquivos": caixa_de(ap)})
            return
        if len(r) == 3 and r[:2] == ["v1", "caixa"]:
            ap = self._aparelho()
            if not ap:
                return
            x = next((x for x in _ler_json("caixa.json", []) if x["id"] == r[2] and x["para"] == ap), None)
            if not x or not os.path.isfile(x["caminho"]):
                return self._erro(404, "Esse arquivo não está mais disponível no computador.")
            tam = os.path.getsize(x["caminho"])
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(tam))
            self.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + urllib.parse.quote(x["nome"]))
            self.end_headers()
            with open(x["caminho"], "rb") as f:
                shutil.copyfileobj(f, self.wfile, BLOCO)
            return
        self._erro(404, "Endereço desconhecido.")

    def _comandos_ligados(self, ap: str) -> bool:
        if aparelhos().get(ap, {}).get("comandos", False):
            return True
        self._erro(403, "Os comandos pelo celular estão desligados no Gurim Smart do computador.")
        return False

    def do_POST(self):
        r = self._rota()
        if len(r) == 3 and r[:2] == ["v1", "comandos"]:
            ap = self._aparelho()
            if not ap or not self._comandos_ligados(ap):
                return
            import gurim_smart_comandos as cmd
            quem = aparelhos().get(ap, {}).get("nome") or "celular"
            codigo, corpo = cmd.executar(r[2], self._corpo_json(32 * 1024).get("valor"), ap, quem)
            return self._json(codigo, corpo)
        if r == ["v1", "webcam"]:
            ap = self._aparelho()
            if not ap:
                return
            import gurim_smart_webcam as webcam
            quem = aparelhos().get(ap, {}).get("nome") or "Celular"
            if webcam.ativo() is None:
                _avisar(f"{quem} como webcam", "Abra a Gurim Câmera e escolha o celular. Ele também sai na câmera virtual.")
            codigo, corpo = webcam.receber(self, ap, quem)
            self.close_connection = True
            return self._json(codigo, corpo)
        if len(r) == 3 and r[:2] == ["v1", "ia"]:
            ap = self._aparelho()
            if not ap:
                return
            import gurim_smart_ia as ia
            codigo, corpo = ia.responder(ap, r[2], self._corpo_json(32 * 1024))
            return self._json(codigo, corpo)
        if r != ["v1", "parear"]:
            return self._erro(404, "Endereço desconhecido.")
        d = self._corpo_json()
        ap = str(d.get("aparelho", ""))
        if not re.fullmatch(r"[A-Za-z0-9-]{8,64}", ap):
            return self._erro(400, "Pedido de pareamento inválido.")
        r = parear(ap, str(d.get("nome", ""))[:60], str(d.get("prova", "")), self.server.info["impressao"])
        if not r:
            return self._erro(403, "Código errado ou vencido. Gere um código novo no Gurim Smart do computador.")
        self._json(200, {**r, "id": self.server.info["id"], "nome": self.server.info["nome"]})

    def do_PUT(self):
        r = self._rota()
        if len(r) != 3 or r[:2] != ["v1", "arquivos"]:
            return self._erro(404, "Endereço desconhecido.")
        ap = self._aparelho()
        if not ap:
            return
        try:
            n = int(self.headers.get("Content-Length", ""))
        except ValueError:
            return self._erro(411, "Tamanho do arquivo não informado.")
        pasta = pasta_recebidos()
        if n < 0 or shutil.disk_usage(pasta).free - n < 512 * 1024 * 1024:
            return self._erro(507, "O computador está sem espaço para esse arquivo.")
        alvo = nome_livre(pasta, nome_seguro(r[2]))
        parte = pasta / f".{secrets.token_hex(8)}.parte"     # nome sorteado: ninguém deixa um atalho esperando
        faltam = n
        try:
            with open(parte, "xb") as f:
                while faltam:
                    bloco = self.rfile.read(min(BLOCO, faltam))
                    if not bloco:
                        raise ConnectionError
                    f.write(bloco)
                    faltam -= len(bloco)
            alvo = nome_livre(pasta, alvo.name)         # outro envio pode ter usado o nome nesse meio-tempo
            os.replace(parte, alvo)
        except (OSError, ConnectionError):
            with contextlib.suppress(OSError):
                parte.unlink()
            self.close_connection = True
            return
        quem = aparelhos().get(ap, {}).get("nome", "Celular")
        _avisar(f"Arquivo recebido de {quem}", alvo.name, pasta)
        self._json(200, {"ok": True, "nome": alvo.name})

    def do_DELETE(self):
        r = self._rota()
        ap = self._aparelho()
        if not ap:
            return
        if len(r) == 3 and r[:2] == ["v1", "caixa"]:
            x = tirar_da_caixa(ap, r[2])
            if x:
                quem = aparelhos().get(ap, {}).get("nome", "o celular")
                _avisar(f"Entregue para {quem}", f"{x['nome']} chegou no celular (pasta Download/Gurim Smart).")
            return self._json(200, {"ok": bool(x)})
        if r == ["v1", "aparelho"]:
            esquecer(ap)
            return self._json(200, {"ok": True})
        self._erro(404, "Endereço desconhecido.")


class Servidor(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    address_family = socket.AF_INET6

    def handle_error(self, request, client_address):
        # handshake recusado (aparelho que não confia no certificado), conexão caída, tempo esgotado: rotina da rede
        import sys
        erro = sys.exc_info()[1]
        if not isinstance(erro, (ssl.SSLError, ConnectionError, TimeoutError, socket.timeout)):
            super().handle_error(request, client_address)

    def server_bind(self):
        with contextlib.suppress(OSError):      # aceita IPv4 também (::ffff:a.b.c.d)
            self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        super().server_bind()


def _descoberta(info: dict, porta_udp: int, parar: threading.Event) -> None:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("", porta_udp))
    s.settimeout(1)
    resposta = json.dumps({"gurim_smart": PROTOCOLO, "id": info["id"], "nome": info["nome"], "porta": info["porta"],
                           "impressao": info["impressao"]}).encode()
    while not parar.is_set():
        try:
            dados, quem = s.recvfrom(512)
        except socket.timeout:
            continue
        except OSError:
            break
        if dados.strip() == PERGUNTA:
            with contextlib.suppress(OSError):
                s.sendto(resposta, quem)
    s.close()


def servir(porta: int = PORTA, porta_udp: int = PORTA_DESCOBERTA, parar: threading.Event | None = None) -> None:
    cert, chave = certificado()
    info = {"id": config()["id"], "nome": nome_do_pc(), "porta": porta, "impressao": impressao()}
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(cert, chave)
    srv = Servidor(("::", porta), Pedido)
    # handshake só na thread de cada pedido: um celular lento não segura os outros
    srv.socket = ctx.wrap_socket(srv.socket, server_side=True, do_handshake_on_connect=False)
    srv.info = info
    parar = parar or threading.Event()
    srv.parando = parar
    threading.Thread(target=_descoberta, args=(info, porta_udp, parar), daemon=True).start()
    import gurim_smart_ia
    threading.Thread(target=gurim_smart_ia.servir_soquete, args=(parar,), daemon=True).start()
    import gurim_smart_webcam
    threading.Thread(target=gurim_smart_webcam.servir_soquete, args=(parar,), daemon=True).start()
    threading.Thread(target=lambda: (parar.wait(), srv.shutdown()), daemon=True).start()
    try:
        srv.serve_forever(poll_interval=0.5)
    finally:
        parar.set()
        srv.server_close()
