"""API local da captura. Escrita só com o cabeçalho X-Painel e só a partir deste computador."""
from __future__ import annotations

import subprocess
import sys

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, Response

from . import ajustes as ajustes_mod
from . import config, db, gravacao, imagem, nucleo
from .comum import acesso_local, erro

router = APIRouter()

PADRAO = ajustes_mod.PADRAO


def _exigir(request: Request) -> None:
    if not acesso_local(request):
        erro(403, "O Gurim Captura só atende neste computador.")
    if request.method not in ("GET", "HEAD") and request.headers.get("x-painel") != "1":
        erro(403, "Requisição recusada.")


def _booleano(data: dict, chave: str, padrao: bool) -> bool:
    if chave not in data:
        return padrao
    return bool(data[chave])


def _ajustes(conn) -> dict:
    return ajustes_mod.normalizar(db.cfg_get(conn, "ajustes", {}) or {}, migrar=True)


def _quadro_png(ident: str) -> bytes:
    try:
        im = nucleo.abrir_quadro(ident)
    except RuntimeError as exc:
        erro(404, str(exc))
    return imagem.png_de_imagem(im)


@router.get("/api/ajustes")
def ler_ajustes(request: Request):
    _exigir(request)
    conn = db.conectar()
    try:
        return _ajustes(conn)
    finally:
        conn.close()


@router.put("/api/ajustes")
def gravar_ajustes(data: dict, request: Request):
    _exigir(request)
    conn = db.conectar()
    try:
        novos = {chave: data[chave] for chave in ajustes_mod.PADRAO
                 if chave in data and chave not in ajustes_mod.PASTAS}  # pasta só pela janela de configurações
        atual = ajustes_mod.normalizar({**_ajustes(conn), **novos})
        recusados = [chave for chave, valor in novos.items()
                     if isinstance(valor, str) and atual[chave] != valor]
        if recusados:
            erro(422, "Valor não aceito em: " + ", ".join(recusados) + ".")
        db.cfg_put(conn, "ajustes", atual)
        return atual
    finally:
        conn.close()


@router.get("/api/opcoes")
def opcoes(request: Request):
    """O que a página pode oferecer: os mesmos valores da janela de configurações."""
    _exigir(request)
    from . import webcam

    return {
        "formatos": ajustes_mod.FORMATOS_FOTO, "videos": ajustes_mod.FORMATOS_VIDEO,
        "resolucoes": ajustes_mod.RESOLUCOES, "taxas": ajustes_mod.TAXAS,
        "webcams": webcam.listar(),
    }


@router.post("/api/configurar")
def abrir_configuracoes(request: Request):
    _exigir(request)
    subprocess.Popen([sys.executable, "-m", "servidor.ajustes_ui"], cwd=config.RAIZ, start_new_session=True)
    return {"ok": True}


@router.post("/api/captura")
def capturar(data: dict, request: Request):
    _exigir(request)
    conn = db.conectar()
    try:
        ajustes = _ajustes(conn)
    finally:
        conn.close()
    modo = str(data.get("modo") or "tela")
    try:
        atraso = int(data.get("atraso_ms", ajustes["atraso_s"] * 1000))
    except (TypeError, ValueError):
        erro(422, "O atraso não é um número.")
    atraso = min(30000, max(0, atraso))
    try:
        im = nucleo.fotografar(
            modo,
            _booleano(data, "ponteiro", ajustes["ponteiro"]),
            _booleano(data, "decoracao", ajustes["decoracao"]),
            _booleano(data, "sombra", ajustes["sombra"]),
            atraso,
            _booleano(data, "ao_clicar", False),
        )
        ident = nucleo.guardar(im)
    except RuntimeError as exc:
        erro(400, str(exc))
    return {"id": ident, "largura": im.width, "altura": im.height, "url": f"/api/captura/imagem/{ident}"}


@router.get("/api/captura/imagem/{ident}")
def baixar_quadro(ident: str, request: Request):
    _exigir(request)
    return Response(_quadro_png(ident), media_type="image/png")


@router.post("/api/captura/quadro")
async def receber_quadro(request: Request):
    _exigir(request)
    dados = await request.body()
    try:
        im = imagem.ler_png_seguro(dados)
        ident = nucleo.guardar(im)
    except (ValueError, RuntimeError) as exc:
        erro(422, str(exc))
    return {"id": ident, "largura": im.width, "altura": im.height, "url": f"/api/captura/imagem/{ident}"}


@router.post("/api/captura/quadro/{ident}")
async def substituir_quadro(ident: str, request: Request):
    _exigir(request)
    dados = await request.body()
    try:
        nucleo.substituir(ident, dados)
        im = nucleo.abrir_quadro(ident)
    except (ValueError, RuntimeError) as exc:
        erro(422, str(exc))
    return {"id": ident, "largura": im.width, "altura": im.height, "url": f"/api/captura/imagem/{ident}"}


@router.post("/api/captura/salvar")
def salvar(data: dict, request: Request):
    _exigir(request)
    ident = str(data.get("id") or "")
    try:
        im = nucleo.abrir_quadro(ident)
    except RuntimeError as exc:
        erro(404, str(exc))
    conn = db.conectar()
    try:
        ajustes = _ajustes(conn)
    finally:
        conn.close()
    formato = str(data.get("formato") or ajustes["formato"])
    if formato not in {f[0] for f in ajustes_mod.FORMATOS_FOTO}:
        erro(422, "Esse formato de foto não é aceito.")
    try:
        qualidade = int(data.get("qualidade") or ajustes["qualidade"])
    except (TypeError, ValueError):
        qualidade = ajustes["qualidade"]
    qualidade = min(100, max(50, qualidade))
    pasta = imagem.pastas_usuario()["imagens"]
    destino = pasta / imagem.nome_arquivo(formato)
    try:
        imagem.salvar_imagem(im, destino, formato, qualidade)
    except (OSError, RuntimeError, ValueError) as exc:
        erro(500, str(exc))
    return {"nome": destino.name, "pasta": "imagens", "caminho": str(destino)}


@router.post("/api/captura/copiar")
def copiar(data: dict, request: Request):
    _exigir(request)
    tipo = str(data.get("tipo") or "imagem")
    if tipo == "caminho":
        try:
            alvo = imagem.caminho_seguro(str(data.get("pasta") or ""), str(data.get("nome") or ""))
        except ValueError:
            erro(422, "Arquivo inválido.")
        if not alvo.is_file():
            erro(404, "Arquivo não encontrado.")
        texto = str(alvo)
        proc = subprocess.run(["wl-copy"], input=texto.encode(), check=False)
        if proc.returncode != 0:
            erro(500, "Não copiei o caminho.")
        return {"ok": True, "caminho": texto}
    ident = str(data.get("id") or "")
    png = _quadro_png(ident)
    proc = subprocess.run(["wl-copy", "-t", "image/png"], input=png, check=False)
    if proc.returncode != 0:
        erro(500, "Não copiei a imagem.")
    return {"ok": True}


@router.post("/api/captura/abrir")
def abrir_pasta(data: dict, request: Request):
    _exigir(request)
    chave = str(data.get("pasta") or "imagens")
    if chave not in imagem.PASTAS:
        erro(422, "Pasta inválida.")
    pasta = imagem.pastas_usuario()[chave]
    subprocess.Popen(["xdg-open", str(pasta)])
    return {"ok": True, "caminho": str(pasta)}


@router.get("/api/historico")
def historico(request: Request):
    _exigir(request)
    itens = []
    for chave, pasta in imagem.pastas_usuario().items():
        for arq in pasta.iterdir():
            if arq.is_file() and imagem.NOME.fullmatch(arq.name):
                itens.append({"nome": arq.name, "pasta": chave, "bytes": arq.stat().st_size,
                              "modificado": arq.stat().st_mtime})
    itens.sort(key=lambda i: i["modificado"], reverse=True)
    return {"itens": itens[:40]}


@router.get("/api/captura/arquivo/{pasta}/{nome}")
def arquivo(pasta: str, nome: str, request: Request):
    _exigir(request)
    try:
        alvo = imagem.caminho_seguro(pasta, nome)
    except ValueError:
        erro(404, "Arquivo não encontrado.")
    if not alvo.is_file():
        erro(404, "Arquivo não encontrado.")
    tipo = imagem.TIPOS[alvo.suffix.lstrip(".")]
    return FileResponse(alvo, media_type=tipo, filename=alvo.name)


@router.post("/api/gravar")
def gravar(data: dict, request: Request):
    _exigir(request)
    modo = str(data.get("modo") or "tela")
    if modo not in ("tela", "janela", "regiao", "webcam"):
        erro(422, "Escolha tela, janela, região ou webcam.")
    rect = None
    if modo == "regiao":
        try:
            rect = nucleo.escolher_area()
        except RuntimeError as exc:
            erro(400, str(exc))
    try:
        gravacao.comecar(
            modo,
            _booleano(data, "ponteiro", False),
            _booleano(data, "microfone", False),
            rect,
            _booleano(data, "aplicativos", False),
            _booleano(data, "webcam", False),
        )
    except RuntimeError as exc:
        erro(400, str(exc))
    return {"ok": True}


@router.post("/api/gravar/parar")
def parar_gravacao(request: Request):
    _exigir(request)
    return gravacao.parar()


@router.get("/api/gravar/estado")
def estado_gravacao(request: Request):
    _exigir(request)
    return gravacao.estado()


def salvar_direto(im, formato: str, qualidade: int) -> Path:
    destino = imagem.pastas_usuario()["imagens"] / imagem.nome_arquivo(formato)
    imagem.salvar_imagem(im, destino, formato, qualidade)
    return destino
