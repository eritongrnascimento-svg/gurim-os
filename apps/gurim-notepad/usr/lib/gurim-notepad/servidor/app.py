"""O editor e a API dele, num processo só, neste computador."""
from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import VERSAO, codigo, config, edicao, notas, traducao

# A página só carrega o que é deste servidor: um .html aberto no editor não busca nada na internet nem roda código.
CSP = ("default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; font-src 'self'; img-src 'self' data: blob:; "
       "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
HOSTS_LOCAIS = {"127.0.0.1", "localhost", "[::1]", "testserver"}


def _host_local(host: str | None) -> bool:
    h = (host or "").strip().lower()
    nome = h[: h.find("]") + 1] if h.startswith("[") else h.split(":", 1)[0]
    return nome in HOSTS_LOCAIS


def _origem_local(origem: str | None) -> bool:
    """Sem Origin (app) passa; com Origin, só http://<host local>[:porta]."""
    if not origem:
        return True
    o = origem.strip().lower()
    return o.startswith("http://") and _host_local(o[len("http://"):].split("/", 1)[0])


def criar_app() -> FastAPI:
    app = FastAPI(title="Gurim NotePad", version=VERSAO, docs_url=None, redoc_url=None, openapi_url=None)

    # Um site aberto no navegador que troque o próprio DNS para 127.0.0.1 (DNS rebinding) não fala com a API.
    @app.middleware("http")
    async def so_endereco_local(request: Request, call_next):
        if not (_host_local(request.headers.get("host")) and _origem_local(request.headers.get("origin"))):
            return JSONResponse({"erro": "Requisição recusada."}, status_code=403)
        resp = await call_next(request)
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Content-Security-Policy", CSP)
        resp.headers.setdefault("Referrer-Policy", "no-referrer")
        resp.headers.setdefault("Cache-Control", "no-store" if request.url.path.startswith("/api/") else "no-cache")
        return resp

    @app.exception_handler(HTTPException)
    async def erro_json(request: Request, exc: HTTPException):
        return JSONResponse({"erro": exc.detail}, status_code=exc.status_code)

    for r in (notas.router, traducao.router, edicao.router, codigo.router):
        app.include_router(r)

    @app.get("/api/saude")
    def saude():
        return {"ok": True, "app": "gurim-notepad", "versao": VERSAO}

    @app.api_route("/", methods=["GET", "HEAD"], include_in_schema=False)
    def inicio():
        return FileResponse(config.RAIZ / "index.html")

    app.mount("/assets", StaticFiles(directory=config.RAIZ / "assets"), name="assets")
    return app
