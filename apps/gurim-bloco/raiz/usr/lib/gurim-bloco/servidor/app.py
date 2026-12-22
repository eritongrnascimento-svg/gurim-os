"""Aplicação FastAPI: páginas públicas, painel e API, num único processo e num único domínio."""
from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import VERSAO, adesivas, aparencia, auth, codigo, config, db, edicao, itens, notas, seguranca, traducao

# Só estas pastas/arquivos são públicos. O código do servidor, o .env e o banco NUNCA são servidos.
PASTAS_PUBLICAS = ("assets", "painel")
ARQUIVOS_PUBLICOS = ("robots.txt",)


HOSTS_LOCAIS = {"127.0.0.1", "localhost", "[::1]", "testserver"}


def _host_local(host: str | None) -> bool:
    """Host do pedido sem a porta: só os nomes do próprio computador."""
    h = (host or "").strip().lower()
    if h.startswith("["):
        nome = h[: h.find("]") + 1]
    else:
        nome = h.split(":", 1)[0]
    return nome in HOSTS_LOCAIS


def _origem_local(origem: str | None) -> bool:
    """Sem Origin (app, curl) passa; com Origin, só http://<host local>[:porta]."""
    if not origem:
        return True
    o = origem.strip().lower()
    if o == "null" or not o.startswith("http://"):
        return False
    return _host_local(o[len("http://"):].split("/", 1)[0])


def criar_app() -> FastAPI:
    config.carregar_env()
    db.migrar()
    app = FastAPI(title="Gurim Bloco de Notas", version=VERSAO, docs_url=None, redoc_url=None, openapi_url=None)

    # Só este computador, pelo endereço local. Sem isto, um site aberto no navegador que troque o próprio
    # DNS para 127.0.0.1 (DNS rebinding) falaria com a API como se fosse o app: lendo e gravando arquivos.
    @app.middleware("http")
    async def so_endereco_local(request: Request, call_next):
        if not (_host_local(request.headers.get("host")) and
                _origem_local(request.headers.get("origin"))):
            return JSONResponse({"erro": "Requisição recusada."}, status_code=403)
        return await call_next(request)

    @app.middleware("http")
    async def cabecalhos(request: Request, call_next):
        resp = await call_next(request)
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        caminho = request.url.path
        if caminho.startswith(("/api/", "/painel")):
            resp.headers.setdefault("Cache-Control", "no-store")
            resp.headers.setdefault("X-Frame-Options", "DENY")
        elif caminho.endswith((".js", ".css", ".html", "/")):
            # revalida a cada visita (o ETag evita baixar de novo): atualização publicada chega na hora, sem ?v=
            resp.headers.setdefault("Cache-Control", "no-cache")
        return resp

    @app.exception_handler(HTTPException)
    async def erro_json(request: Request, exc: HTTPException):
        return JSONResponse({"erro": exc.detail}, status_code=exc.status_code)

    for r in (auth.router, itens.router, notas.router, adesivas.router, traducao.router, aparencia.router, edicao.router, codigo.router):
        app.include_router(r)

    @app.get("/api/saude")
    def saude():
        return {"ok": True, "versao": VERSAO}

    for nome in ARQUIVOS_PUBLICOS:
        def servir(nome=nome):
            return FileResponse(config.RAIZ / nome)
        app.add_api_route("/" + nome, servir, methods=["GET", "HEAD"], include_in_schema=False)

    def inicio():
        return FileResponse(config.RAIZ / "index.html")

    app.add_api_route("/", inicio, methods=["GET", "HEAD"], include_in_schema=False)
    for pasta in PASTAS_PUBLICAS:
        app.mount("/" + pasta, StaticFiles(directory=config.RAIZ / pasta, html=True), name=pasta)

    @app.on_event("startup")
    def aviso_primeiro_acesso():
        conn = db.conectar()
        try:
            if not db.valor(conn, "SELECT COUNT(*) FROM usuarios WHERE tipo='admin'", (), 0):
                print("\n" + "=" * 64)
                print(" Gurim Bloco de Notas escuta só neste computador.")
                print(" PRIMEIRO ACESSO: abra /painel/ e crie o login administrativo.")
                print(f" Código de primeiro acesso (pedido fora deste computador): {seguranca.codigo_configuracao()}")
                print("=" * 64 + "\n", flush=True)
        finally:
            conn.close()

    return app
