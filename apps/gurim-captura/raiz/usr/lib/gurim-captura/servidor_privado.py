"""Servidor local que só atende a janela que o abriu.

Qualquer programa deste computador alcança 127.0.0.1, inclusive outra conta e apps em sandbox. Por isso:
  - a janela abre a porta (sorteada, nunca fixa) e passa o socket já aberto ao servidor: ninguém toma o lugar dele;
  - cada janela sorteia uma chave e a entrega por um cano, fora da linha de comando e do ambiente;
  - a página troca a chave por um cookie da própria janela, e todo pedido sem ele é recusado;
  - quando a janela termina, mesmo por falha, o cano fecha e o servidor sai.

Só biblioteca padrão: a janela (python do sistema) e o servidor (venv) usam este mesmo arquivo.
"""
from __future__ import annotations

import http.cookies
import os
import secrets
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from urllib.parse import parse_qsl, urlencode

COOKIE = "gurim_janela"


# ── do lado da janela ───────────────────────────────────────────────────────
class Servidor:
    def __init__(self, comando: list[str], cwd, saida=subprocess.DEVNULL):
        self.chave = secrets.token_urlsafe(32)
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", 0))
            s.listen(64)
            self.base = f"http://127.0.0.1:{s.getsockname()[1]}/"
            self.processo = subprocess.Popen([*comando, "--socket", str(s.fileno())], cwd=cwd, stdin=subprocess.PIPE,
                                             stdout=saida, stderr=saida, pass_fds=(s.fileno(),), start_new_session=True)
        # o cano fica aberto enquanto esta janela existir
        self.processo.stdin.write(self.chave.encode() + b"\n")
        self.processo.stdin.flush()

    def esperar(self, segundos: float = 15) -> None:
        pedido = urllib.request.Request(self.base + "api/saude", headers={"Cookie": f"{COOKIE}={self.chave}"})
        abrir = urllib.request.build_opener(urllib.request.ProxyHandler({})).open     # nunca por proxy
        fim = time.monotonic() + segundos
        while time.monotonic() < fim and self.processo.poll() is None:
            try:
                with abrir(pedido, timeout=2) as r:
                    if r.status == 200:
                        return
            except (OSError, urllib.error.URLError):
                time.sleep(0.1)
        raise RuntimeError("O programa não conseguiu iniciar.")

    def entrada(self, **parametros: str) -> str:
        """Primeiro endereço da janela: troca a chave pelo cookie e cai na página inicial."""
        return self.base + "entrar?" + urlencode({"chave": self.chave, **parametros})


# ── do lado do servidor ─────────────────────────────────────────────────────
class Porteiro:
    """Camada ASGI por fora de tudo (páginas, API e arquivos): sem a chave desta janela, 403."""

    def __init__(self, app, chave: str, porta: int):
        self.app, self.chave, self.host = app, chave.encode(), f"127.0.0.1:{porta}".encode()

    def _confere(self, valor: str) -> bool:
        return secrets.compare_digest(valor.encode("utf-8", "replace"), self.chave)

    def _tem_cookie(self, cabecalhos: list) -> bool:
        for nome, valor in cabecalhos:
            if nome == b"cookie":
                try:
                    c = http.cookies.SimpleCookie(valor.decode("latin-1")).get(COOKIE)
                except http.cookies.CookieError:
                    continue
                if c is not None and self._confere(c.value):
                    return True
        return False

    async def __call__(self, scope, receive, send):
        if scope["type"] == "lifespan":
            return await self.app(scope, receive, send)
        if scope["type"] != "http":
            return await send({"type": "websocket.close", "code": 1008})
        cabecalhos = scope["headers"]
        if [v for n, v in cabecalhos if n == b"host"] != [self.host]:
            return await self._responder(send, 403)
        if scope["path"] == "/entrar" and scope["method"] == "GET":
            pares = parse_qsl(scope["query_string"].decode("latin-1"))
            if not self._confere(dict(pares).get("chave", "")):
                return await self._responder(send, 403)
            resto = urlencode([(k, v) for k, v in pares if k != "chave"])
            return await self._responder(send, 303, [
                (b"location", ("/" + ("?" + resto if resto else "")).encode()),
                (b"set-cookie", f"{COOKIE}={self.chave.decode()}; Path=/; HttpOnly; SameSite=Strict".encode())])
        if not self._tem_cookie(cabecalhos):
            return await self._responder(send, 403)
        await self.app(scope, receive, send)

    async def _responder(self, send, status: int, extra: list = ()):
        corpo = b"" if status == 303 else "Pedido recusado.".encode()
        await send({"type": "http.response.start", "status": status, "headers": [
            (b"content-type", b"text/plain; charset=utf-8"), (b"content-length", str(len(corpo)).encode()),
            (b"cache-control", b"no-store"), (b"referrer-policy", b"no-referrer"),
            (b"x-content-type-options", b"nosniff"), *extra]})
        await send({"type": "http.response.body", "body": corpo})


def servir(criar_app) -> None:
    """Atende até a janela terminar. Só funciona quando aberto por Servidor()."""
    try:
        s = socket.socket(fileno=int(sys.argv[sys.argv.index("--socket") + 1]))
        os.set_inheritable(s.fileno(), False)
        porta = s.getsockname()[1]
    except (ValueError, IndexError, OSError):
        raise SystemExit("Este servidor só é aberto pela janela do aplicativo.") from None
    cano = os.fdopen(os.dup(0), "rb")            # dup não passa aos programas filhos
    nulo = os.open(os.devnull, os.O_RDONLY)
    os.dup2(nulo, 0)
    os.close(nulo)
    chave = cano.readline().strip().decode()
    if len(chave) < 40:
        raise SystemExit("Este servidor só é aberto pela janela do aplicativo.")
    import uvicorn

    servidor = uvicorn.Server(uvicorn.Config(Porteiro(criar_app(), chave, porta), proxy_headers=False, access_log=False,
                                             server_header=False, timeout_graceful_shutdown=5))

    def vigiar():
        cano.read()                              # volta quando a janela termina
        servidor.should_exit = True

    threading.Thread(target=vigiar, daemon=True).start()
    servidor.run(sockets=[s])
