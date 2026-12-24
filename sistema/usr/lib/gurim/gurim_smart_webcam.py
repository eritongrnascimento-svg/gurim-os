"""Gurim Smart: o celular como webcam do PC.

O celular pareado manda a imagem da câmera dele quadro a quadro, em H.264 (codificador de hardware do
celular, o padrão desde o app 0.5.1) ou em JPEG (celulares antigos sem o codificador):

    POST /v1/webcam   (pareado: Authorization + X-Aparelho)
    X-Webcam: <largura>x<altura>@<fps>      ex.: 1280x720@30
    X-Webcam-Formato: h264 | jpeg           (sem ele: jpeg)
    X-Webcam-Giro: 0 | 180                  (H.264 sai como o sensor vê; o PC desvira)
    Transfer-Encoding: chunked
    corpo: cada quadro = 4 bytes (tamanho, big-endian) + o JPEG ou a unidade H.264 (Annex-B; o quadro-chave
    vem com SPS e PPS na frente)

A resposta só sai quando a transmissão acaba. Um celular por vez (o segundo recebe 409).

No PC, os quadros saem por um soquete local, só do usuário:
    $XDG_RUNTIME_DIR/gurim-smart/webcam.sock   (pasta 0700)
Quem conecta (a Gurim Câmera) recebe uma linha JSON com nome, tamanho e quadros, e depois os quadros no
mesmo formato (4 bytes + JPEG). Ao lado fica webcam.json enquanto o celular transmite; o campo
"atualizado" muda a cada segundo, e o arquivo some quando a transmissão acaba.
A Gurim Câmera mostra o celular como uma câmera e pode repassá-lo para a câmera virtual (OBS, Zoom...).
"""
from __future__ import annotations

import contextlib
import json
import os
import re
import socket
import struct
import threading
import time
from pathlib import Path

MAX_QUADRO = 8 * 1024 * 1024
_trava = threading.Lock()
_ativo: dict | None = None          # {"aparelho", "nome", "largura", "altura", "fps", "quadros"}
_clientes: list["_Cliente"] = []
_servidor_iniciado = threading.Event()


def pasta() -> Path:
    base = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    p = Path(base) / "gurim-smart"
    p.mkdir(parents=True, exist_ok=True, mode=0o700)
    with contextlib.suppress(OSError):
        os.chmod(p, 0o700)
    return p


def ler_cabecalho(valor: str) -> tuple[int, int, int] | None:
    m = re.fullmatch(r"\s*(\d{2,4})x(\d{2,4})(?:@(\d{1,2}))?\s*", valor or "")
    if not m:
        return None
    w, h, fps = int(m[1]), int(m[2]), int(m[3] or 30)
    if not (16 <= w <= 4096 and 16 <= h <= 4096 and 1 <= fps <= 60):
        return None
    return w, h, fps


def quadro_chave(dados: bytes) -> bool:
    """H.264 Annex-B: tem SPS (7) ou IDR (5) logo no começo?"""
    i = 0
    for _ in range(6):
        i = dados.find(b"\x00\x00\x01", i)
        if i < 0 or i + 3 >= len(dados):
            return False
        if dados[i + 3] & 0x1F in (5, 7):
            return True
        i += 3
    return False


ATRASO_MAXIMO = 8     # quadros H.264 na fila de um leitor (30 por segundo)


class _Cliente:
    """Um leitor do soquete local. Se ele atrasar, perde quadro em vez de atrasar a imagem.

    JPEG: fica só o mais novo. H.264: um quadro depende do anterior, então a fila só esvazia por inteiro
    e recomeça no próximo quadro-chave (o celular manda um por segundo)."""

    def __init__(self, conexao: socket.socket, h264: bool = False):
        self.conexao = conexao
        self.quadros: list[bytes] = []
        self.cond = threading.Condition()
        self.vivo = True
        self.h264 = h264
        self.esperando_chave = h264

    def entregar(self, quadro: bytes) -> None:
        with self.cond:
            if not self.h264:
                self.quadros = (self.quadros + [quadro])[-2:]
            else:
                chave = quadro_chave(quadro)
                if len(self.quadros) >= ATRASO_MAXIMO:   # ~0,25 s atrás: pula para o próximo quadro-chave
                    self.quadros = []
                    self.esperando_chave = True
                if self.esperando_chave and not chave:
                    return
                self.esperando_chave = False
                self.quadros.append(quadro)
            self.cond.notify()

    def fechar(self) -> None:
        with self.cond:
            self.vivo = False
            self.cond.notify()

    def rodar(self, cabecalho: bytes) -> None:
        try:
            self.conexao.sendall(cabecalho)
            while True:
                with self.cond:
                    while self.vivo and not self.quadros:
                        self.cond.wait(1)
                    if not self.vivo:
                        break
                    quadro = self.quadros.pop(0)
                self.conexao.sendall(struct.pack(">I", len(quadro)) + quadro)
        except OSError:
            pass
        finally:
            with _trava:
                if self in _clientes:
                    _clientes.remove(self)
            with contextlib.suppress(OSError):
                self.conexao.close()


def _info() -> dict:
    a = _ativo or {}
    return {"nome": a.get("nome", "Celular"), "largura": a.get("largura", 0), "altura": a.get("altura", 0),
            "fps": a.get("fps", 30), "formato": a.get("formato", "jpeg"), "giro": a.get("giro", 0),
            "atualizado": time.time()}


def _gravar_estado() -> None:
    alvo = pasta() / "webcam.json"
    if _ativo is None:
        with contextlib.suppress(OSError):
            alvo.unlink()
        return
    tmp = alvo.with_name(".webcam.json.tmp")
    tmp.write_text(json.dumps(_info(), ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, alvo)


def servir_soquete(parar: threading.Event) -> None:
    """Soquete local que a Gurim Câmera lê. Roda junto do serviço."""
    caminho = pasta() / "webcam.sock"
    with contextlib.suppress(OSError):
        caminho.unlink()
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.bind(str(caminho))          # pasta() já é 0700; os.umask mudaria a permissão do programa inteiro
    os.chmod(caminho, 0o600)
    s.listen(4)
    s.settimeout(1)
    _servidor_iniciado.set()
    while not parar.is_set():
        try:
            c, _ = s.accept()
        except socket.timeout:
            continue
        except OSError:
            break
        with _trava:
            if _ativo is None:      # ninguém transmitindo: não há o que mandar
                with contextlib.suppress(OSError):
                    c.close()
                continue
            cliente = _Cliente(c, h264=bool(_ativo and _ativo.get("formato") == "h264"))
            _clientes.append(cliente)
            cabecalho = (json.dumps(_info(), ensure_ascii=False) + "\n").encode()
        threading.Thread(target=cliente.rodar, args=(cabecalho,), daemon=True).start()
    s.close()
    with contextlib.suppress(OSError):
        caminho.unlink()


class _Pedaços:
    """Lê um corpo HTTP com Transfer-Encoding: chunked."""

    def __init__(self, arquivo):
        self.arquivo = arquivo
        self.resto = 0
        self.fim = False

    def ler(self, n: int) -> bytes:
        partes = []
        while n and not self.fim:
            if self.resto == 0:
                linha = self.arquivo.readline(64)
                if not linha:
                    raise ConnectionError
                tamanho = int(linha.split(b";", 1)[0].strip() or b"0", 16)
                if tamanho == 0:
                    self.fim = True
                    self.arquivo.readline(64)
                    break
                self.resto = tamanho
            bloco = self.arquivo.read(min(n, self.resto))
            if not bloco:
                raise ConnectionError
            partes.append(bloco)
            n -= len(bloco)
            self.resto -= len(bloco)
            if self.resto == 0:
                self.arquivo.read(2)       # CRLF do fim do pedaço
        return b"".join(partes)


def receber(pedido, aparelho: str, nome: str) -> tuple[int, dict]:
    """Atende POST /v1/webcam até o celular parar. Devolve (código, corpo) da resposta."""
    global _ativo
    medidas = ler_cabecalho(pedido.headers.get("X-Webcam", ""))
    if not medidas:
        return 400, {"erro": "Tamanho da imagem inválido."}
    if "chunked" not in (pedido.headers.get("Transfer-Encoding", "") or "").lower():
        return 411, {"erro": "A transmissão precisa ir em pedaços (chunked)."}
    with _trava:
        if _ativo is not None and _ativo["aparelho"] != aparelho:
            return 409, {"erro": f"{_ativo['nome']} já está como webcam do computador."}
        w, h, fps = medidas
        formato = "h264" if (pedido.headers.get("X-Webcam-Formato", "") or "").strip().lower() == "h264" else "jpeg"
        giro = 180 if (pedido.headers.get("X-Webcam-Giro", "") or "").strip() == "180" else 0
        meu = {"aparelho": aparelho, "nome": nome, "largura": w, "altura": h, "fps": fps, "quadros": 0,
               "formato": formato, "giro": giro}
        # O mesmo celular reconectou (trocou o tamanho ou a câmera, ou a rede caiu): esta conexão assume e a
        # antiga para sozinha. Se o formato mudou, quem lê (a Gurim Câmera) reconecta para ler o cabeçalho novo.
        if _ativo is not None:
            chave = ("formato", "largura", "altura", "giro")
            if any(_ativo[k] != meu[k] for k in chave):
                for c in list(_clientes):
                    c.fechar()
        _ativo = meu
    pasta()
    _gravar_estado()
    corpo = _Pedaços(pedido.rfile)
    ultimo_estado = time.monotonic()
    try:
        while True:
            cab = corpo.ler(4)
            if len(cab) < 4:
                break
            n = struct.unpack(">I", cab)[0]
            if n == 0 or n > MAX_QUADRO:
                return 400, {"erro": "Quadro inválido."}
            quadro = corpo.ler(n)
            if len(quadro) < n:
                break
            if formato == "jpeg" and quadro[:2] != b"\xff\xd8":       # só JPEG
                continue
            with _trava:
                if _ativo is not meu:       # uma conexão nova do celular assumiu
                    break
                meu["quadros"] += 1
                for c in list(_clientes):
                    c.entregar(quadro)
            agora = time.monotonic()
            if agora - ultimo_estado >= 1:
                ultimo_estado = agora
                _gravar_estado()
    except (ConnectionError, OSError, ValueError):
        pass
    finally:
        with _trava:
            total = meu["quadros"]
            ultimo = _ativo is meu
            if ultimo:
                _ativo = None
                for c in list(_clientes):
                    c.fechar()
        if ultimo:
            _gravar_estado()
    return 200, {"ok": True, "quadros": total}


def ativo() -> dict | None:
    with _trava:
        return dict(_ativo) if _ativo else None
