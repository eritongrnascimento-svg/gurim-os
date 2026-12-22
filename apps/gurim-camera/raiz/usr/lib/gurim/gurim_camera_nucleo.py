"""Gurim Câmera: achar a webcam, mostrar a imagem e gravar foto ou vídeo.

A captura usa o GStreamer que já vem no sistema. Cada câmera física aparece uma vez.
Quando o PipeWire oferece a câmera, ele é a primeira tentativa (é o caminho do Wayland
e de várias câmeras USB). Se ele não entregar imagem, a mesma câmera abre direto pelo
V4L2 (/dev/videoN). O modo preferido é MJPEG até 1920×1080, que a maior parte das
webcams entrega sem sobrecarregar o processador.

Este módulo não abre janela. A interface fica em gurim-camera.
"""
import ctypes
import fcntl
import json
import os
import socket
import struct
import re
import threading
import time
from collections import namedtuple

import gi

gi.require_version("Gst", "1.0")
gi.require_version("GstVideo", "1.0")
from gi.repository import GLib, Gst, GstVideo  # noqa: E402

Gst.init(None)

PASTA_FOTOS = "Gurim Câmera"
PASTA_VIDEOS = "Gurim Câmera"


class Modo:
    """Um formato que a câmera anunciou: tipo, tamanho e quadros por segundo."""

    def __init__(self, mime, formato, largura, altura, num, den):
        self.mime = mime
        self.formato = formato or ""
        self.largura = int(largura)
        self.altura = int(altura)
        self.num = int(num) if int(den) else 0
        self.den = int(den) if int(den) else 1

    @property
    def fps(self):
        return self.num / self.den if self.den else 0

    @property
    def tamanho(self):
        return f"{self.largura}x{self.altura}"

    @property
    def rotulo(self):
        return f"{self.largura}×{self.altura}"

    def caps(self):
        if self.mime == "video/x-h264":
            return (f"video/x-h264,stream-format=byte-stream,alignment=au,width={self.largura},"
                    f"height={self.altura},framerate={self.num}/{self.den}")
        if self.mime == "image/jpeg":
            return f"image/jpeg,width={self.largura},height={self.altura},framerate={self.num}/{self.den}"
        formato = self.formato or "YUY2"
        return (f"video/x-raw,format={formato},width={self.largura},height={self.altura},"
                f"framerate={self.num}/{self.den}")

    def chave(self):
        return (self.mime, self.formato, self.largura, self.altura, self.num, self.den)

    def __eq__(self, outro):
        return isinstance(outro, Modo) and self.chave() == outro.chave()

    def __hash__(self):
        return hash(self.chave())

    def __repr__(self):
        return f"Modo({self.caps()})"


class Camera:
    def __init__(self, nome, caminho, serial, modos, bruta="", celular=False):
        self.celular = bool(celular)
        self.nome = nome
        self.caminho = caminho or ""
        self.serial = str(serial or "")
        self.modos = tuple(modos)
        self.bruta = bruta or nome

    def identidade(self):
        if self.celular:
            return "celular:gurim-smart"
        return self.caminho or self.serial or self.nome


def log(*partes):
    if os.environ.get("GURIM_CAMERA_DEBUG"):
        print("gurim-camera:", *partes, flush=True)


def nome_amigavel(bruto):
    """'User Facing' vira 'Câmera frontal'. O resto fica com o nome que o aparelho informa."""
    texto = re.sub(r"\s*\(V4L2\)\s*", "", bruto or "").strip()
    baixo = texto.lower()
    if any(p in baixo for p in ("user facing", "front", "frontal", "facetime")):
        return "Câmera frontal"
    if any(p in baixo for p in ("back", "rear", "traseira")):
        return "Câmera traseira"
    return texto or "Câmera"


def parece_frontal(bruto):
    return nome_amigavel(bruto) == "Câmera frontal"


def traduzir_erro(mensagem):
    m = (mensagem or "").lower()
    if "celular" in m:
        return mensagem.strip()
    if any(p in m for p in ("busy", "em uso", "resource busy")):
        return "A câmera está em uso por outro programa. Feche-o e use Procurar câmeras no menu."
    if any(p in m for p in ("permission", "permiss", "not authorized", "autoriz")):
        return "Sem permissão para usar a câmera."
    if any(p in m for p in ("no such", "not found", "could not open", "não encontr")):
        return "Não encontrei essa câmera. Ela pode ter sido desconectada."
    if not mensagem:
        return "Não consegui abrir a câmera."
    return "Não consegui abrir a câmera. " + mensagem.strip()


def _inteiros(estrutura, campo):
    try:
        ok, valor = estrutura.get_int(campo)
        if ok and valor > 0:
            return [valor]
    except Exception:
        pass
    try:
        ok, arr = estrutura.get_list(campo)
        if ok and arr is not None and arr.n_values:
            saida = []
            for i in range(arr.n_values):
                item = arr.get_nth(i)
                if isinstance(item, int) and item > 0:
                    saida.append(item)
            if saida:
                return saida
    except Exception:
        pass
    texto = estrutura.to_string()
    faixa = re.search(rf"(?:^|, ){re.escape(campo)}=\(int\)\[\s*(\d+)\s*,\s*(\d+)\s*\]", texto)
    if faixa:
        minimo, maximo = int(faixa.group(1)), int(faixa.group(2))
        marcas = [minimo, maximo, 320, 360, 480, 640, 720, 1080, 1280, 1920]
        return sorted({n for n in marcas if minimo <= n <= maximo and n > 0})
    return []


def _fracoes(estrutura):
    try:
        ok, num, den = estrutura.get_fraction("framerate")
        if ok and den and num > 0:
            return [(num, den)]
    except Exception:
        pass
    try:
        ok, arr = estrutura.get_list("framerate")
        if ok and arr is not None and arr.n_values:
            saida = []
            for i in range(arr.n_values):
                item = arr.get_nth(i)
                num = getattr(item, "num", None)
                den = getattr(item, "denom", None)
                if num and den:
                    saida.append((int(num), int(den)))
            if saida:
                return saida
    except Exception:
        pass
    return []


def modos_das_caps(caps):
    """Lê os modos anunciados. Ignora DMABuf: o visor pede memória normal do sistema."""
    if caps is None:
        return []
    modos = []
    vistos = set()
    for i in range(caps.get_size()):
        try:
            recursos = caps.get_features(i)
            if recursos is not None and "DMABuf" in recursos.to_string():
                continue
        except Exception:
            pass
        estrutura = caps.get_structure(i)
        mime = estrutura.get_name()
        if mime not in ("image/jpeg", "video/x-raw"):
            continue
        formato = ""
        if mime == "video/x-raw":
            try:
                formato = estrutura.get_string("format") or ""
            except Exception:
                formato = ""
            if not formato or formato == "DMA_DRM":
                continue
        larguras = _inteiros(estrutura, "width")
        alturas = _inteiros(estrutura, "height")
        fracoes = _fracoes(estrutura)
        if not larguras or not alturas or not fracoes:
            continue
        for largura in larguras:
            for altura in alturas:
                if largura < 160 or altura < 120 or largura > 4096 or altura > 2160:
                    continue
                for num, den in fracoes:
                    if den <= 0 or num / den < 1:
                        continue
                    modo = Modo(mime, formato, largura, altura, num, den)
                    if modo in vistos:
                        continue
                    vistos.add(modo)
                    modos.append(modo)
    return modos


def escolher_modo(modos, tamanho="", hz=0):
    """MJPEG primeiro, até Full HD, no ritmo pedido.

    hz=0 deixa o ritmo livre: entre dois modos iguais, ganha o de mais quadros,
    sem teto em 30. Assim uma câmera de 60 Hz não é rebaixada para 30.
    """
    candidatos = list(modos)
    if hz:
        no_ritmo = [m for m in candidatos if int(round(m.fps)) == int(hz)]
        if no_ritmo:
            candidatos = no_ritmo
    pedido = (tamanho or "").lower().replace("×", "x").strip()
    if pedido and "x" in pedido:
        try:
            largura, altura = (int(p) for p in pedido.split("x", 1))
        except ValueError:
            largura = altura = 0
        do_tamanho = [m for m in candidatos if m.largura == largura and m.altura == altura]
        if do_tamanho:
            candidatos = do_tamanho
    if not candidatos:
        return None

    def nota(modo):
        jpeg = 1 if modo.mime == "image/jpeg" else 0
        cabe = 1 if modo.largura <= 1920 and modo.altura <= 1080 else 0
        fluido = 1 if modo.fps >= 15 else 0
        return (jpeg, cabe, fluido, modo.largura * modo.altura, modo.fps)

    return max(candidatos, key=nota)


def taxas(modos):
    """Hz de verdade, do maior para o menor. Cada tamanho entra uma vez, no melhor formato."""
    vistos = []
    for tamanho in tamanhos(modos):
        modo = escolher_modo([m for m in modos if m.tamanho == tamanho])
        if modo is None:
            continue
        hz = int(round(modo.fps))
        if hz not in vistos:
            vistos.append(hz)
    return sorted(vistos, reverse=True)


def tamanhos_em(modos, hz):
    """Tamanhos cujo melhor formato entrega esse Hz."""
    saida = []
    for tamanho in tamanhos(modos):
        modo = escolher_modo([m for m in modos if m.tamanho == tamanho])
        if modo is not None and int(round(modo.fps)) == int(hz):
            saida.append(tamanho)
    return saida


# A tela usa -100..100 ou 0..200. O ponto natural é brilho 0, contraste 100,
# saturação 100 e nitidez 0. A nitidez fica numa faixa curta: o filtro aceita
# valores enormes que só deixam a imagem pesada.
IMAGEM_PADRAO = {"brilho": 0, "contraste": 100, "saturacao": 100, "nitidez": 0}


def _entre(valor, minimo, maximo, padrao):
    try:
        numero = int(round(float(valor)))
    except (TypeError, ValueError):
        return padrao
    return max(minimo, min(maximo, numero))


def normalizar_imagem(valores):
    dados = valores if isinstance(valores, dict) else {}
    return {
        "brilho": _entre(dados.get("brilho", 0), -100, 100, 0),
        "contraste": _entre(dados.get("contraste", 100), 0, 200, 100),
        "saturacao": _entre(dados.get("saturacao", 100), 0, 200, 100),
        "nitidez": _entre(dados.get("nitidez", 0), -100, 100, 0),
    }


def propriedades_imagem(valores):
    """Números da tela convertidos para o filtro de cor e o de nitidez."""
    imagem = normalizar_imagem(valores)
    return {
        "brightness": imagem["brilho"] / 100.0,
        "contrast": imagem["contraste"] / 100.0,
        "saturation": imagem["saturacao"] / 100.0,
        "sigma": imagem["nitidez"] / 100.0 * 2.5,
    }


# Pele: borrão só da textura, misturado com a imagem nítida, para a pele limpar
# e o olho, o cabelo e a borda continuarem. Clarear é o companheiro mais usado.
EFEITOS = (
    ("nenhum", "Nenhum"),
    ("leve", "Pele leve"),
    ("pele", "Pele"),
    ("clarear", "Clarear"),
)
AJUSTE = {
    "leve": {"sigma": 2.2, "nitidez": 0.80, "brightness": 0.04, "saturation": 0.96, "gamma": 0.94},
    "pele": {"sigma": 3.6, "nitidez": 0.64, "brightness": 0.07, "saturation": 0.90, "gamma": 0.88},
    "clarear": {"sigma": 1.0, "nitidez": 0.88, "brightness": 0.10, "saturation": 1.05, "gamma": 0.82},
}


def tamanho_borrado(largura, altura, limite=960):
    """Cópia menor para o borrão. No 4K o borrão cheio não acompanha o quadro e a imagem pisca."""
    largura = int(largura)
    altura = int(altura)
    maior = max(largura, altura)
    if maior <= limite or largura < 2 or altura < 2:
        return largura, altura
    escala = limite / maior
    return max(2, int(largura * escala) // 2 * 2), max(2, int(altura * escala) // 2 * 2)


def tamanhos(modos):
    """Tamanhos únicos, do maior para o menor."""
    vistos = []
    for modo in sorted(modos, key=lambda m: m.largura * m.altura, reverse=True):
        if modo.tamanho not in vistos:
            vistos.append(modo.tamanho)
    return vistos


def _texto_prop(props, campo):
    if props is None or not props.has_field(campo):
        return ""
    try:
        valor = props.get_value(campo)
    except Exception:
        try:
            valor = props.get_string(campo)
        except Exception:
            return ""
    if valor is None:
        return ""
    return str(valor)



# ── Câmera virtual (v4l2loopback) ─────────────────────────────────────────
# O pacote deixa o módulo carregado com um aparelho chamado NOME_VIRTUAL (/etc/modprobe.d/gurim-camera.conf).
# O que a Gurim Câmera mostra (com efeito, imagem e o celular) sai nele, e OBS, Zoom, Teams, Meet e
# o navegador escolhem "Gurim Câmera virtual" como qualquer webcam.
NOME_VIRTUAL = "Gurim Câmera virtual"
SYS_V4L = "/sys/class/video4linux"


def _nome_sys(no):
    try:
        with open(os.path.join(SYS_V4L, no, "name"), encoding="utf-8", errors="replace") as f:
            return f.read().strip()
    except OSError:
        return ""


def eh_loopback(no):
    """O aparelho é um v4l2loopback (o nosso ou o do OBS)?"""
    try:
        alvo = os.path.realpath(os.path.join(SYS_V4L, no, "device"))
    except OSError:
        return False
    return "v4l2loopback" in alvo or os.path.basename(alvo).startswith("v4l2loopback")


def dispositivo_virtual():
    """/dev/videoN da câmera virtual do Gurim, ou "" se o módulo não estiver carregado."""
    try:
        nos = sorted(os.listdir(SYS_V4L))
    except OSError:
        return ""
    for no in nos:
        if _nome_sys(no) == NOME_VIRTUAL:
            caminho = "/dev/" + no
            return caminho if os.path.exists(caminho) else ""
    return ""


def virtual_pronta():
    """(caminho, motivo): o aparelho existe e dá para escrever nele?"""
    caminho = dispositivo_virtual()
    if not caminho:
        return "", ("A câmera virtual não está ativa. Ela liga sozinha depois de reiniciar o computador; "
                    "para ligar agora, rode no terminal: sudo modprobe v4l2loopback")
    if not os.access(caminho, os.W_OK):
        return "", f"Sem permissão para usar {caminho}. Saia e entre de novo na sessão."
    return caminho, ""


# ── Celular como webcam (Gurim Smart) ─────────────────────────────────────
# O serviço do Gurim Smart recebe os quadros JPEG do celular pareado e os repassa por um soquete local,
# só do usuário ($XDG_RUNTIME_DIR/gurim-smart/webcam.sock). Enquanto o celular transmite, ele deixa
# webcam.json ao lado, com nome, tamanho e quadros. Protocolo do soquete: uma linha JSON (o mesmo
# webcam.json) e depois cada quadro como 4 bytes (tamanho, big-endian) + o JPEG.
def pasta_smart():
    base = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    return os.path.join(base, "gurim-smart")


def estado_celular():
    try:
        with open(os.path.join(pasta_smart(), "webcam.json"), encoding="utf-8") as f:
            dados = json.load(f)
    except (OSError, ValueError):
        return None
    if not isinstance(dados, dict):
        return None
    # transmissão parada há mais de 5 s: o celular saiu da tela ou perdeu a rede
    if time.time() - float(dados.get("atualizado", 0) or 0) > 5:
        return None
    if not os.path.exists(os.path.join(pasta_smart(), "webcam.sock")):
        return None
    return dados


def camera_do_celular():
    dados = estado_celular()
    if not dados:
        return None
    try:
        w, h = int(dados.get("largura") or 0), int(dados.get("altura") or 0)
        fps = int(dados.get("fps") or 30)
    except (TypeError, ValueError):
        return None
    if w < 16 or h < 16 or w > 4096 or h > 4096:
        return None
    nome = str(dados.get("nome") or "Celular")[:40]
    mime = "video/x-h264" if dados.get("formato") == "h264" and tem_h264() else "image/jpeg"
    modo = Modo(mime, "", w, h, max(1, min(fps, 60)), 1)
    cam = Camera(f"Celular · {nome}", "", "", [modo], "gurim-smart", celular=True)
    cam.giro = 180 if dados.get("giro") == 180 else 0
    return cam


def tem_h264():
    return all(Gst.ElementFactory.find(n) is not None for n in ("h264parse", "avdec_h264"))


def quadro_chave_h264(dados):
    """Quadro H.264 (Annex-B) que começa uma imagem nova: IDR (5) ou com SPS (7) na frente."""
    i, n = 0, min(len(dados), 4096)
    while True:
        i = dados.find(b"\x00\x00\x01", i, n)
        if i < 0 or i + 3 >= len(dados):
            return False
        if dados[i + 3] & 0x1F in (5, 7):
            return True
        i += 3


class LeitorCelular:
    """Lê os quadros do soquete e empurra no appsrc. Uma thread por abertura."""

    def __init__(self, appsrc, h264=False):
        self.appsrc = appsrc
        self.h264 = h264
        self.pulando = False
        self.limite = 512 * 1024      # ~0,4 s de vídeo a 10 Mb/s
        self.parar = threading.Event()
        self.sock = None
        self.thread = threading.Thread(target=self._rodar, daemon=True)

    def iniciar(self):
        self.thread.start()

    def fechar(self):
        self.parar.set()
        s = self.sock
        if s is not None:
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                s.close()
            except OSError:
                pass

    def _ler(self, n):
        partes = []
        while n:
            bloco = self.sock.recv(min(n, 1 << 16))
            if not bloco:
                raise ConnectionError
            partes.append(bloco)
            n -= len(bloco)
        return b"".join(partes)

    def _rodar(self):
        try:
            self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            self.sock.connect(os.path.join(pasta_smart(), "webcam.sock"))
            linha = b""
            while not linha.endswith(b"\n") and len(linha) < 4096:
                c = self.sock.recv(1)
                if not c:
                    raise ConnectionError
                linha += c
            while not self.parar.is_set():
                n = struct.unpack(">I", self._ler(4))[0]
                if n <= 0 or n > 16 * 1024 * 1024:
                    raise ConnectionError
                dados = self._ler(n)
                if self.h264:
                    # Atrasou (o PC ficou ocupado): descarta até o próximo quadro-chave em vez de mostrar velho.
                    if self.appsrc.get_property("current-level-bytes") > self.limite:
                        self.pulando = True
                    if self.pulando:
                        if not quadro_chave_h264(dados):
                            continue
                        self.pulando = False
                buf = Gst.Buffer.new_wrapped(dados)
                if self.appsrc.emit("push-buffer", buf) != Gst.FlowReturn.OK:
                    break
        except (OSError, ConnectionError, struct.error) as exc:
            log("celular", exc)
        if not self.parar.is_set():
            try:
                self.appsrc.emit("end-of-stream")
            except Exception:
                pass


# ── Ajustes do aparelho (V4L2): exposição, foco, balanço de branco, zoom… ─────
# ioctl direto no /dev/videoN, também com o PipeWire usando a câmera (o V4L2 aceita vários abertos).
_VIDIOC_QUERYCTRL = 0xC0445624
_VIDIOC_G_CTRL = 0xC008561B
_VIDIOC_S_CTRL = 0xC008561C
_VIDIOC_QUERYMENU = 0xC02C5625
_NEXT_CTRL = 0x80000000
_FLAG_DISABLED, _FLAG_READ_ONLY, _FLAG_INACTIVE = 0x1, 0x4, 0x10
_TIPOS = {1: "inteiro", 2: "ligado", 3: "menu"}
# Nomes em português para os controles mais comuns (UVC). O resto fica com o nome do aparelho.
_NOMES_CTRL = {
    "brightness": "Brilho", "contrast": "Contraste", "saturation": "Saturação", "hue": "Matiz",
    "gamma": "Gama", "gain": "Ganho", "sharpness": "Nitidez", "backlight compensation": "Compensar contraluz",
    "white balance, automatic": "Balanço de branco automático", "white balance automatic": "Balanço de branco automático",
    "white balance temperature": "Temperatura do branco", "white balance temperature, auto": "Balanço de branco automático",
    "auto exposure": "Exposição", "exposure, auto": "Exposição", "exposure time, absolute": "Tempo de exposição",
    "exposure (absolute)": "Tempo de exposição", "exposure, dynamic framerate": "Quadros variáveis na pouca luz",
    "exposure dynamic framerate": "Quadros variáveis na pouca luz",
    "focus, automatic continuous": "Foco automático", "focus, auto": "Foco automático",
    "focus (absolute)": "Foco", "focus, absolute": "Foco", "zoom, absolute": "Zoom", "zoom (absolute)": "Zoom",
    "pan, absolute": "Panorâmica", "pan (absolute)": "Panorâmica", "tilt, absolute": "Inclinação",
    "tilt (absolute)": "Inclinação", "power line frequency": "Frequência da rede elétrica",
    "privacy": "Privacidade",
}
_MENUS_PT = {
    "Manual Mode": "Manual", "Aperture Priority Mode": "Automática", "Auto Mode": "Automática",
    "Shutter Priority Mode": "Prioridade do obturador", "Disabled": "Desligado", "50 Hz": "50 Hz",
    "60 Hz": "60 Hz (Brasil)", "Auto": "Automática",
}
Controle = namedtuple("Controle", "id nome tipo minimo maximo passo padrao valor opcoes inativo")


def _abrir_v4l(caminho):
    return os.open(caminho, os.O_RDWR | os.O_NONBLOCK)


def controles_v4l2(caminho):
    """Lista os controles ajustáveis do aparelho. Lista vazia se não der para ler."""
    if not caminho or not caminho.startswith("/dev/video"):
        return []
    try:
        fd = _abrir_v4l(caminho)
    except OSError:
        return []
    saida = []
    try:
        ident = _NEXT_CTRL
        for _ in range(256):
            buf = bytearray(struct.pack("=II32siiiiI2I", ident, 0, b"", 0, 0, 0, 0, 0, 0, 0))
            try:
                fcntl.ioctl(fd, _VIDIOC_QUERYCTRL, buf, True)
            except OSError:
                break
            cid, tipo, nome, mi, ma, passo, padrao, flags, _r1, _r2 = struct.unpack("=II32siiiiI2I", bytes(buf))
            ident = cid | _NEXT_CTRL
            if tipo not in _TIPOS or flags & (_FLAG_DISABLED | _FLAG_READ_ONLY):
                continue
            bruto = nome.split(b"\0", 1)[0].decode("utf-8", "replace").strip()
            valor = padrao
            cb = bytearray(struct.pack("=Ii", cid, 0))
            try:
                fcntl.ioctl(fd, _VIDIOC_G_CTRL, cb, True)
                valor = struct.unpack("=Ii", bytes(cb))[1]
            except OSError:
                pass
            opcoes = []
            if tipo == 3:
                for i in range(mi, ma + 1):
                    mb = bytearray(struct.pack("=II32sI", cid, i, b"", 0))
                    try:
                        fcntl.ioctl(fd, _VIDIOC_QUERYMENU, mb, True)
                    except OSError:
                        continue
                    texto = struct.unpack("=II32sI", bytes(mb))[2].split(b"\0", 1)[0].decode("utf-8", "replace")
                    opcoes.append((i, _MENUS_PT.get(texto, texto)))
            saida.append(Controle(cid, _NOMES_CTRL.get(bruto.lower(), bruto), _TIPOS[tipo], mi, ma, max(1, passo),
                                  padrao, valor, tuple(opcoes), bool(flags & _FLAG_INACTIVE)))
    finally:
        os.close(fd)
    return saida


def definir_controle(caminho, cid, valor):
    """Muda um controle. Devolve True se o aparelho aceitou."""
    try:
        fd = _abrir_v4l(caminho)
    except OSError:
        return False
    try:
        fcntl.ioctl(fd, _VIDIOC_S_CTRL, bytearray(struct.pack("=Ii", int(cid), int(valor))), True)
        return True
    except OSError as exc:
        log("controle", cid, valor, exc)
        return False
    finally:
        os.close(fd)


def listar_cameras():
    """Uma entrada por câmera. Se o PipeWire e o V4L2 anunciam a mesma, fica o PipeWire."""
    monitor = Gst.DeviceMonitor()
    monitor.add_filter("Video/Source", None)
    monitor.start()
    try:
        dispositivos = list(monitor.get_devices() or [])
    finally:
        monitor.stop()
    por_chave = {}
    for dispositivo in dispositivos:
        props = dispositivo.get_properties()
        caminho = _texto_prop(props, "api.v4l2.path") or _texto_prop(props, "device.path")
        if caminho.startswith("v4l2:"):
            caminho = caminho[5:]
        serial = _texto_prop(props, "object.serial")
        bruto = dispositivo.get_display_name() or _texto_prop(props, "device.product.name") or "Câmera"
        modos = modos_das_caps(dispositivo.get_caps())
        if NOME_VIRTUAL in (bruto or "") or (caminho and caminho == dispositivo_virtual()):
            continue    # a nossa própria saída: abrir ela como entrada faria um espelho infinito
        if not modos or (not caminho and not serial):
            log("ignorada", bruto, "modos", len(modos), "caminho", caminho, "serial", serial)
            continue
        camera = Camera(nome_amigavel(bruto), caminho, serial, modos, bruto)
        # Sem serial o anúncio veio do V4L2 puro. Com serial, veio do PipeWire.
        if not serial:
            camera.serial = ""
        chave = caminho or serial
        atual = por_chave.get(chave)
        if atual is None or (camera.serial and not atual.serial) or (
                bool(camera.serial) == bool(atual.serial) and len(camera.modos) > len(atual.modos)):
            por_chave[chave] = camera
        log("câmera", camera.nome, camera.caminho, "serial", camera.serial, "modos", len(camera.modos))
    cameras = list(por_chave.values())
    cameras.sort(key=lambda c: (not parece_frontal(c.bruta), c.nome.lower()))
    celular = camera_do_celular()
    if celular is not None:
        cameras.append(celular)
    return cameras


Microfone = namedtuple("Microfone", "id nome padrao")


def filtrar_microfones(entradas):
    """Só microfones de verdade, um por dispositivo.

    O monitor do sistema anuncia o mesmo aparelho mais de uma vez (PipeWire e ALSA)
    e inclui os "monitores" das saídas, que gravam o som que toca, não um microfone.
    Cada entrada é um dict com id (nome do nó), nome, classe e padrao.
    """
    por_id = {}
    for entrada in entradas:
        ident = str(entrada.get("id") or "").strip()
        if not ident or entrada.get("classe") != "sound" or ident.endswith(".monitor"):
            continue
        nome = str(entrada.get("nome") or "").strip() or ident
        padrao = bool(entrada.get("padrao"))
        atual = por_id.get(ident)
        if atual is None:
            por_id[ident] = Microfone(ident, nome, padrao)
        elif padrao and not atual.padrao:
            por_id[ident] = atual._replace(padrao=True)
    return sorted(por_id.values(), key=lambda m: (m.nome.lower(), m.id))


def escolher_microfone(microfones, salvo=""):
    """O que o usuário usou da última vez, se ainda estiver ligado; senão o padrão do sistema."""
    ids = [m.id for m in microfones]
    if salvo and salvo in ids:
        return salvo
    for m in microfones:
        if m.padrao:
            return m.id
    return ids[0] if ids else ""


def listar_microfones():
    monitor = Gst.DeviceMonitor()
    monitor.add_filter("Audio/Source", None)
    monitor.start()
    try:
        dispositivos = list(monitor.get_devices() or [])
    finally:
        monitor.stop()
    entradas = []
    for dispositivo in dispositivos:
        props = dispositivo.get_properties()
        entradas.append({
            "id": _texto_prop(props, "node.name"),
            "nome": dispositivo.get_display_name(),
            "classe": _texto_prop(props, "device.class"),
            "padrao": _texto_prop(props, "is-default").lower() in ("true", "1"),
        })
    return filtrar_microfones(entradas)


def deduplicar(cameras):
    """A mesma regra de listar_cameras, exposta para o teste sem o monitor do sistema."""
    por_chave = {}
    for camera in cameras:
        chave = camera.caminho or camera.serial or camera.nome
        atual = por_chave.get(chave)
        if atual is None or (camera.serial and not atual.serial):
            por_chave[chave] = camera
    return list(por_chave.values())


def pasta_midia(tipo, base=None):
    if base:
        destino = base
    elif tipo == "video":
        destino = _xdg("VIDEOS") or os.path.join(os.path.expanduser("~"), "Vídeos")
        destino = os.path.join(destino, PASTA_VIDEOS)
    else:
        destino = _xdg("PICTURES") or os.path.join(os.path.expanduser("~"), "Imagens")
        destino = os.path.join(destino, PASTA_FOTOS)
    os.makedirs(destino, exist_ok=True)
    return destino


def _xdg(chave):
    try:
        import subprocess
        r = subprocess.run(["xdg-user-dir", chave], capture_output=True, text=True, timeout=2, check=False)
        caminho = (r.stdout or "").strip()
        if r.returncode == 0 and caminho and os.path.isdir(os.path.dirname(caminho) or caminho):
            return caminho
    except (OSError, subprocess.SubprocessError):
        pass
    return ""


def reservar_arquivo(pasta, extensao):
    os.makedirs(pasta, exist_ok=True)
    carimbo = time.strftime("%Y-%m-%d %H-%M-%S")
    caminho = os.path.join(pasta, f"{carimbo}.{extensao}")
    n = 2
    while os.path.exists(caminho):
        caminho = os.path.join(pasta, f"{carimbo}-{n}.{extensao}")
        n += 1
    return caminho


def _elemento(fabrica, nome=None):
    el = Gst.ElementFactory.make(fabrica, nome)
    if el is None:
        raise RuntimeError(f"Falta o componente {fabrica} do GStreamer.")
    return el


def _definir(el, nome, valor):
    if el is not None and el.find_property(nome) is not None:
        el.set_property(nome, valor)


def _ignorar_reconfigure(pad, info):
    """O efeito pede outro formato. A câmera não muda: isso apagava a imagem no 4K."""
    evento = info.get_event()
    if evento is not None and evento.type == Gst.EventType.RECONFIGURE:
        return Gst.PadProbeReturn.DROP
    return Gst.PadProbeReturn.OK


def _definir_pad(pad, nome, valor):
    if pad is None or pad.find_property(nome) is None:
        return
    try:
        pad.set_property(nome, valor)
    except Exception:
        pass


def _visor():
    """O gtksink aguenta trocar de câmera. O gtkwaylandsink cai ao substituir o visor."""
    ordem = ["gtksink", "gtkwaylandsink"]
    ultimo = None
    for fabrica in ordem:
        el = Gst.ElementFactory.make(fabrica, "visor")
        if el is None:
            continue
        widget = None
        try:
            widget = el.get_property("widget")
        except Exception as exc:
            ultimo = exc
        if widget is not None:
            _definir(el, "sync", False)
            return el, widget
        ultimo = RuntimeError(fabrica)
    raise RuntimeError(traduzir_erro(str(ultimo) if ultimo else "Sem visor de vídeo."))


def salvar_jpeg(amostra, caminho, qualidade=90):
    pipe = Gst.Pipeline.new("foto")
    src = _elemento("appsrc", "src")
    conv = _elemento("videoconvert")
    enc = _elemento("jpegenc")
    dest = _elemento("filesink")
    _definir(enc, "quality", int(qualidade))
    dest.set_property("location", caminho)
    for el in (src, conv, enc, dest):
        pipe.add(el)
    src.link(conv)
    conv.link(enc)
    enc.link(dest)
    src.set_property("caps", amostra.get_caps())
    _definir(src, "format", Gst.Format.TIME)
    pipe.set_state(Gst.State.PLAYING)
    src.emit("push-buffer", amostra.get_buffer())
    src.emit("end-of-stream")
    msg = pipe.get_bus().timed_pop_filtered(5 * Gst.SECOND, Gst.MessageType.EOS | Gst.MessageType.ERROR)
    pipe.set_state(Gst.State.NULL)
    if msg is None or msg.type == Gst.MessageType.ERROR:
        detalhe = ""
        if msg is not None and msg.type == Gst.MessageType.ERROR:
            detalhe = msg.parse_error()[0].message
        if os.path.exists(caminho) and os.path.getsize(caminho) == 0:
            os.remove(caminho)
        raise RuntimeError(detalhe or "Não consegui gravar a foto.")


def tentativas_de(camera, modo):
    """PipeWire com o modo escolhido, depois V4L2, depois o melhor modo cru."""
    if getattr(camera, "celular", False):
        return [("celular", camera.modos[0])]
    cru = escolher_modo([m for m in camera.modos if m.mime != "image/jpeg"])
    modos = []
    for item in (modo, cru):
        if item is not None and item not in modos and item in camera.modos:
            modos.append(item)
    if not modos and camera.modos:
        modos.append(camera.modos[0])
    saida = []
    for item in modos:
        if camera.serial:
            saida.append(("pipewire", item))
        if camera.caminho:
            saida.append(("v4l2", item))
    return saida


class Sessao:
    """Pré-visualização num pipeline e gravação noutro.

    A gravação não entra no mesmo tubo da imagem: um tubo separado recebe os quadros
    e o microfone, como um lançamento que já nasce com os dois. Assim, fechar o MP4
    não trava a câmera.
    """

    def __init__(self):
        self.pipe = None
        self.gravador = None
        self._video_src = None
        self._mic_pad = None
        self.quadros = 0
        self.widget = None
        self.flip = None
        self.appsink = None
        self.tee = None
        self.camera = None
        self.modo = None
        self.gravando = False
        self.com_audio = False
        self.arquivo = ""
        self.ao_widget = None
        self.ao_falha = None
        self.ao_pronta = None
        self.ao_fim_gravacao = None
        self._tentativas = []
        self._token = 0
        self._agendado = False
        self._pads = []
        self._ramos = []
        self._arquivo_el = None
        self._esperando_eos = False
        self._ultima = ""
        self._vigiar = False
        self.espelhar = True
        self.efeito = "nenhum"
        self.imagem = normalizar_imagem({})
        self.sigma_escala = 1.0
        self.selector = None
        self.pad_direto = None
        self.pad_efeito = None
        self.blur = None
        self.balanco = None
        self.gama = None
        self.pad_nitido = None
        self.ajuste_balanco = None
        self.ajuste_nitidez = None
        self.com_visor = True
        self.virtual = False            # mandar a imagem para a câmera virtual
        self.virtual_espelhada = False  # a câmera virtual sai como a tela (espelhada)?
        self.virtual_ativa = ""         # /dev/videoN em uso, "" se não saiu
        self.flip_virtual = None
        self._leitor = None
        self._backend = ""
        self.ao_virtual_falhou = None

    def abrir(self, camera, modo, espelhar, ao_widget, ao_falha, ao_pronta=None, com_visor=True):
        self.fechar()
        self.camera = camera
        self.modo = modo
        self.espelhar = espelhar
        self.ao_widget = ao_widget
        self.ao_falha = ao_falha
        self.ao_pronta = ao_pronta
        self.com_visor = com_visor
        self._tentativas = tentativas_de(camera, modo)
        self._ultima = ""
        self._agendado = False
        self._proxima()

    def fechar(self):
        if self.gravando and self.pipe is not None and not self._vigiar:
            try:
                self.parar_gravacao_bloquear(2)
            except Exception as exc:
                log("fechar gravação", exc)
        self._token += 1
        self._agendado = False
        self._esperando_eos = False
        self.gravando = False
        self._soltar_pipe()

    def definir_espelho(self, ligado):
        self.espelhar = ligado
        if self.flip is not None:
            self.flip.set_property("method", 4 if ligado else 0)
        self._acertar_flip_virtual()

    def _acertar_flip_virtual(self):
        """Por padrão a câmera virtual sai sem espelho (quem está na chamada lê o que você mostra)."""
        if self.flip_virtual is not None:
            desfazer = self.espelhar and not self.virtual_espelhada
            self.flip_virtual.set_property("method", 4 if desfazer else 0)

    def definir_efeito(self, nome):
        """Troca o efeito na hora. A foto e o vídeo saem como a tela."""
        self.efeito = nome if nome in AJUSTE or nome == "nenhum" else "nenhum"
        self._aplicar_efeito()

    def _aplicar_efeito(self):
        if self.selector is None or self.pad_direto is None:
            return
        ajuste = AJUSTE.get(self.efeito)
        if ajuste is None or self.pad_efeito is None or self.blur is None:
            self.selector.set_property("active-pad", self.pad_direto)
            return
        _definir(self.blur, "sigma", max(0.4, float(ajuste["sigma"]) * self.sigma_escala))
        _definir(self.balanco, "brightness", float(ajuste["brightness"]))
        _definir(self.balanco, "saturation", float(ajuste["saturation"]))
        _definir(self.gama, "gamma", float(ajuste["gamma"]))
        _definir_pad(self.pad_nitido, "alpha", float(ajuste["nitidez"]))
        self.selector.set_property("active-pad", self.pad_efeito)

    def definir_imagem(self, valores):
        """Brilho, contraste, saturação e nitidez. Vale na hora, na foto e no vídeo."""
        self.imagem = normalizar_imagem(valores)
        self._aplicar_imagem()

    def _aplicar_imagem(self):
        if self.ajuste_balanco is None or self.ajuste_nitidez is None:
            return
        props = propriedades_imagem(self.imagem)
        _definir(self.ajuste_balanco, "brightness", props["brightness"])
        _definir(self.ajuste_balanco, "contrast", props["contrast"])
        _definir(self.ajuste_balanco, "saturation", props["saturation"])
        _definir(self.ajuste_nitidez, "sigma", props["sigma"])

    def amostra(self):
        if self.appsink is None:
            return None
        return self.appsink.get_property("last-sample")

    def _sinais_quadro(self, ligado):
        """Liga o new-sample do appsink só enquanto há gravação para alimentar."""
        _definir(self.appsink, "emit-signals", bool(ligado))

    def iniciar_gravacao(self, caminho, com_audio=True, microfone=""):
        if self.pipe is None or self.appsink is None:
            raise RuntimeError("A câmera não está aberta.")
        if self.gravando or self.gravador is not None:
            raise RuntimeError("Já existe uma gravação em andamento.")
        amostra = self.amostra()
        if amostra is None:
            raise RuntimeError("A imagem ainda não chegou. Espere a câmera aparecer.")
        gravador = Gst.Pipeline.new("gravador")
        try:
            vsrc = _elemento("appsrc", "vsrc")
            _definir(vsrc, "is-live", True)
            _definir(vsrc, "format", Gst.Format.TIME)
            _definir(vsrc, "do-timestamp", True)
            _definir(vsrc, "block", False)
            _definir(vsrc, "max-buffers", 8)
            vsrc.set_property("caps", amostra.get_caps())
            conv = _elemento("videoconvert")
            taxa = _elemento("videorate")
            caps = _elemento("capsfilter")
            fps = max(1, int(round((self.modo.fps if self.modo else 30) or 30)))
            caps.set_property("caps", Gst.Caps.from_string(
                f"video/x-raw,format=I420,framerate={fps}/1"))
            enc = _elemento("x264enc")
            _definir(enc, "tune", "zerolatency")
            _definir(enc, "speed-preset", "veryfast")
            _definir(enc, "bitrate", 2500)
            _definir(enc, "key-int-max", fps * 2)
            analise = _elemento("h264parse")
            mux = _elemento("mp4mux")
            _definir(mux, "faststart", True)
            dest = _elemento("filesink")
            dest.set_property("location", caminho)
            _definir(dest, "sync", False)
            video = [vsrc, conv, taxa, caps, enc, analise]
            for el in video + [mux, dest]:
                gravador.add(el)
            for a, b in zip(video, video[1:]):
                if not a.link(b):
                    raise RuntimeError("Não consegui preparar o vídeo.")
            vpad = mux.get_request_pad("video_%u")
            if analise.get_static_pad("src").link(vpad) != Gst.PadLinkReturn.OK:
                raise RuntimeError("Não consegui preparar o vídeo.")
            audio = False
            mic_pad = None
            if com_audio:
                audio, mic_pad = self._audio_no(gravador, mux, microfone)
            if not mux.link(dest):
                raise RuntimeError("Não consegui preparar o arquivo de vídeo.")
            if self._vigiar:
                bus = gravador.get_bus()
                bus.add_signal_watch()
                bus.connect("message", self._na_gravacao)
            if gravador.set_state(Gst.State.PLAYING) == Gst.StateChangeReturn.FAILURE:
                raise RuntimeError("Não consegui começar a gravação.")
        except Exception:
            try:
                gravador.set_state(Gst.State.NULL)
            except Exception:
                pass
            if os.path.exists(caminho) and os.path.getsize(caminho) == 0:
                try:
                    os.remove(caminho)
                except OSError:
                    pass
            raise
        self.gravador = gravador
        self._video_src = vsrc
        self._mic_pad = mic_pad
        self._arquivo_el = dest
        self.arquivo = caminho
        self.com_audio = audio
        self._sinais_quadro(True)
        self.gravando = True
        log("gravando", caminho, "audio", audio)
        return audio

    def parar_gravacao(self, ao_fim):
        """Fecha o MP4 (EOS nos dois ramos) e chama ao_fim(ok, mensagem) no ciclo do GTK."""
        if not self.gravando:
            ao_fim(True, "")
            return
        self.ao_fim_gravacao = ao_fim
        self._esperando_eos = True
        self._enviar_eos()
        GLib.timeout_add(6000, self._tempo_esgotado)

    def bombear(self, segundos):
        """Esvazia os barramentos enquanto a gravação corre, no teste sem janela."""
        fim = time.monotonic() + segundos
        while time.monotonic() < fim:
            for tubo in (self.pipe, self.gravador):
                if tubo is None:
                    continue
                msg = tubo.get_bus().timed_pop_filtered(
                    40 * Gst.MSECOND, Gst.MessageType.ERROR | Gst.MessageType.EOS)
                if msg is not None and msg.type == Gst.MessageType.ERROR and tubo is self.pipe:
                    raise RuntimeError(msg.parse_error()[0].message)

    def aguardar_quadro(self, segundos=4):
        """Para o teste, sem a janela: esvazia o barramento até chegar um quadro ou um erro."""
        if self.pipe is None:
            return None
        fim = time.monotonic() + segundos
        while time.monotonic() < fim:
            msg = self.pipe.get_bus().timed_pop_filtered(
                100 * Gst.MSECOND, Gst.MessageType.ERROR | Gst.MessageType.EOS)
            if msg is not None and msg.type == Gst.MessageType.ERROR:
                self._ultima = msg.parse_error()[0].message
                return None
            amostra = self.amostra()
            if amostra is not None:
                self._tentativas = []
                return amostra
        return None

    def parar_gravacao_bloquear(self, segundos=6):
        if not self.gravando and self.gravador is None:
            return
        self._esperando_eos = True
        self._enviar_eos()
        tubo = self.gravador
        fim = time.monotonic() + segundos
        while tubo is not None and time.monotonic() < fim:
            msg = tubo.get_bus().timed_pop_filtered(
                100 * Gst.MSECOND, Gst.MessageType.ERROR | Gst.MessageType.EOS)
            if msg is None:
                continue
            if msg.type == Gst.MessageType.ERROR and not self._erro_do_microfone(msg):
                detalhe = msg.parse_error()[0].message
                self._desmontar_gravacao()
                raise RuntimeError(detalhe)
            if msg.type == Gst.MessageType.EOS:
                self._desmontar_gravacao()
                return
        self._desmontar_gravacao()
        raise RuntimeError("A gravação não terminou a tempo.")

    # --- internos ---

    def _agendar(self):
        if self._agendado:
            return
        self._agendado = True
        self._token += 1
        GLib.idle_add(self._proxima_ociosa)

    def _proxima_ociosa(self):
        self._agendado = False
        self._proxima()
        return False

    def _proxima(self):
        self._token += 1
        self._soltar_pipe()
        if not self._tentativas:
            if self.ao_falha:
                self.ao_falha(traduzir_erro(self._ultima))
            return
        backend, modo = self._tentativas.pop(0)
        self.modo = modo
        try:
            self._construir(backend, modo)
        except Exception as exc:
            log("tentativa falhou", backend, modo, exc)
            self._ultima = str(exc)
            self._soltar_pipe()
            self._proxima()
            return
        if self.ao_widget and self.widget is not None:
            self.ao_widget(self.widget)
        if self.com_visor and self.pipe is not None:
            ctx = GLib.MainContext.default()
            for _ in range(30):
                if not ctx.pending():
                    break
                ctx.iteration(False)
            if self.pipe.set_state(Gst.State.PLAYING) == Gst.StateChangeReturn.FAILURE:
                self._ultima = "A câmera recusou este formato."
                self._agendar()
                return
        token = self._token
        if self.com_visor:
            GLib.timeout_add(300, self._conferir_quadro, token, time.monotonic())

    def _construir(self, backend, modo):
        self._backend = backend
        pipe = Gst.Pipeline.new("camera")
        leitor = None
        if backend == "pipewire":
            src = _elemento("pipewiresrc", "fonte")
            src.set_property("target-object", self.camera.serial)
        elif backend == "celular":
            src = _elemento("appsrc", "fonte")
            _definir(src, "is-live", True)
            _definir(src, "format", Gst.Format.TIME)
            # Pouca folga: o que não couber é atraso. O LeitorCelular pula para o quadro-chave seguinte.
            _definir(src, "max-bytes", 2 * 1024 * 1024)
            _definir(src, "block", False)
            src.set_property("caps", Gst.Caps.from_string(modo.caps()))
            leitor = LeitorCelular(src, h264=modo.mime == "video/x-h264")
        else:
            src = _elemento("v4l2src", "fonte")
            src.set_property("device", self.camera.caminho)
        _definir(src, "do-timestamp", True)
        caps = _elemento("capsfilter", "formato")
        caps.set_property("caps", Gst.Caps.from_string(modo.caps()))
        caps.get_static_pad("src").add_probe(
            Gst.PadProbeType.EVENT_UPSTREAM, _ignorar_reconfigure)
        conv = _elemento("videoconvert", "cor")
        _definir(conv, "n-threads", 0)
        flip = _elemento("videoflip", "espelho")
        flip.set_property("method", 4 if self.espelhar else 0)
        tee = _elemento("tee", "tee")
        _definir(tee, "allow-not-linked", True)
        partes = [src, caps]
        if modo.mime == "image/jpeg":
            partes.append(_elemento("jpegdec", "jpeg"))
        elif modo.mime == "video/x-h264":
            partes.append(_elemento("h264parse", "h264"))
            dec = _elemento("avdec_h264", "dec-h264")
            # Threads por quadro seguram um quadro por thread (~130 ms num i5 de 4 núcleos). Por fatia, não.
            _definir(dec, "thread-type", 2)
            _definir(dec, "max-threads", 0)
            _definir(dec, "output-corrupt", False)
            partes.append(dec)
        if backend == "celular":
            # O decodificador nunca espera o resto: se a conversão atrasar, perde quadro em vez de acumular.
            solta = _elemento("queue", "fila-celular")
            _definir(solta, "max-size-buffers", 2)
            _definir(solta, "max-size-bytes", 0)
            _definir(solta, "max-size-time", 0)
            _definir(solta, "leaky", 2)
            partes.append(solta)
        if getattr(self.camera, "giro", 0) == 180:
            desvira = _elemento("videoflip", "giro-celular")
            desvira.set_property("method", 2)
            partes.append(desvira)
        partes += [conv, flip]
        for el in partes:
            pipe.add(el)
        for a, b in zip(partes, partes[1:]):
            if not a.link(b):
                raise RuntimeError(f"Não consegui ligar {a.get_name()} a {b.get_name()}.")
        self._ligar_efeito(pipe, flip, tee)
        fila = _elemento("queue", "fila-quadro")
        _definir(fila, "max-size-buffers", 1)
        _definir(fila, "leaky", 2)
        cor = _elemento("videoconvert", "cor-quadro")
        quadro = _elemento("appsink", "quadro")
        # Sinal só durante a gravação (ver _sinais_quadro). Sem ele o appsink
        # continua guardando o último quadro para foto e leitura, sem acordar o Python.
        _definir(quadro, "emit-signals", False)
        _definir(quadro, "max-buffers", 1)
        _definir(quadro, "drop", True)
        _definir(quadro, "sync", False)
        quadro.connect("new-sample", self._no_quadro)
        quadro.set_property("caps", Gst.Caps.from_string("video/x-raw,format=RGB"))
        for el in (fila, cor, quadro):
            pipe.add(el)
        fila.link(cor)
        cor.link(quadro)
        pad = tee.get_request_pad("src_%u")
        if pad.link(fila.get_static_pad("sink")) != Gst.PadLinkReturn.OK:
            raise RuntimeError("Não consegui preparar a captura do quadro.")
        widget = None
        if self.com_visor:
            visor, widget = _visor()
            fq = _elemento("queue", "fila-visor")
            _definir(fq, "max-size-buffers", 1)
            _definir(fq, "max-size-bytes", 0)
            _definir(fq, "max-size-time", 0)
            _definir(fq, "leaky", 2)
            # O widget não aguenta pintar 4K. A tela mostra até 1280; a foto e o vídeo ficam cheios.
            ver_tela = _elemento("videoscale", "escala-tela")
            _definir(ver_tela, "add-borders", False)
            caps_tela = _elemento("capsfilter", "caps-tela")
            if modo is not None:
                tw, th = tamanho_borrado(modo.largura, modo.altura, 1280)
                caps_tela.set_property("caps", Gst.Caps.from_string(
                    f"video/x-raw,width={tw},height={th}"))
            cor_tela = _elemento("videoconvert", "cor-tela")
            for el in (fq, ver_tela, caps_tela, cor_tela, visor):
                pipe.add(el)
            if not fq.link(ver_tela) or not ver_tela.link(caps_tela) or not caps_tela.link(cor_tela) \
                    or not cor_tela.link(visor):
                raise RuntimeError("Não consegui ligar o visor.")
            vpad = tee.get_request_pad("src_%u")
            if vpad.link(fq.get_static_pad("sink")) != Gst.PadLinkReturn.OK:
                raise RuntimeError("Não consegui ligar o visor na câmera.")
        self._ligar_virtual(pipe, tee, modo)
        self._vigiar = self.com_visor
        bus = pipe.get_bus()
        # Com a janela, o ciclo do GTK entrega as mensagens. Sem a janela, o teste
        # lê o barramento direto: os dois ao mesmo tempo fazem a leitura travar.
        if self._vigiar:
            bus.add_signal_watch()
            bus.connect("message", self._na_mensagem)
        # Com janela, o visor precisa estar na tela antes de PLAYING (o Wayland exige).
        # Sem janela, o teste pode tocar agora.
        if not self.com_visor:
            if pipe.set_state(Gst.State.PLAYING) == Gst.StateChangeReturn.FAILURE:
                pipe.set_state(Gst.State.NULL)
                raise RuntimeError("A câmera recusou este formato.")
        self.pipe = pipe
        self.flip = flip
        self.appsink = quadro
        self.tee = tee
        self.widget = widget
        self._pads = []
        self._ramos = []
        if leitor is not None:
            self._leitor = leitor
            leitor.iniciar()
        log("aberto", backend, modo.caps())

    def _ligar_virtual(self, pipe, tee, modo):
        """Ramo para a câmera virtual: sem espelho, YUY2 (o que Chrome, Firefox, OBS e Zoom aceitam)."""
        self.virtual_ativa = ""
        self.flip_virtual = None
        if not self.virtual:
            return
        caminho, motivo = virtual_pronta()
        if not caminho:
            log("virtual", motivo)
            return
        fila = _elemento("queue", "fila-virtual")
        _definir(fila, "max-size-buffers", 2)
        _definir(fila, "max-size-bytes", 0)
        _definir(fila, "max-size-time", 0)
        _definir(fila, "leaky", 2)
        flip = _elemento("videoflip", "espelho-virtual")
        escala = _elemento("videoscale", "escala-virtual")
        _definir(escala, "add-borders", True)
        cor = _elemento("videoconvert", "cor-virtual")
        caps = _elemento("capsfilter", "caps-virtual")
        w, h = (1280, 720) if modo is None else tamanho_borrado(modo.largura, modo.altura, 1920)
        # Faixa limitada (16–235), BT.601: o que OBS, Chrome e Firefox supõem para YUY2 de webcam. Sem isso o
        # JPEG (faixa cheia, 0–255) passava como está e o outro lado estourava os claros e afundava os escuros.
        caps.set_property("caps", Gst.Caps.from_string(
            f"video/x-raw,format=YUY2,width={w},height={h},colorimetry=bt601"))
        saida = _elemento("v4l2sink", "virtual")
        saida.set_property("device", caminho)
        _definir(saida, "sync", False)
        _definir(saida, "async", False)
        for el in (fila, flip, escala, cor, caps, saida):
            pipe.add(el)
        if not fila.link(flip) or not flip.link(escala) or not escala.link(cor) or not cor.link(caps) \
                or not caps.link(saida):
            log("virtual", "não liguei o ramo")
            return
        pad = tee.get_request_pad("src_%u")
        if pad.link(fila.get_static_pad("sink")) != Gst.PadLinkReturn.OK:
            log("virtual", "não liguei no tee")
            return
        self.flip_virtual = flip
        self.virtual_ativa = caminho
        self._acertar_flip_virtual()

    def _ligar_efeito(self, pipe, flip, tee):
        """Atalho direto ou pele, escolhido na hora, antes do visor e da foto."""
        pre = _elemento("tee", "pre")
        _definir(pre, "allow-not-linked", True)
        fila_direto = _elemento("queue", "fila-direto")
        selector = _elemento("input-selector", "seletor")
        fila_mix = _elemento("queue", "fila-mix")
        mix = _elemento("tee", "mix")
        _definir(mix, "allow-not-linked", True)
        fila_blur = _elemento("queue", "fila-blur")
        escala_baixo = _elemento("videoscale", "escala-baixo")
        caps_baixo = _elemento("capsfilter", "caps-baixo")
        blur = _elemento("gaussianblur", "blur")
        escala_cima = _elemento("videoscale", "escala-cima")
        _definir(escala_cima, "method", 0)
        _definir(escala_baixo, "add-borders", False)
        _definir(escala_cima, "add-borders", False)
        conv_blur = _elemento("videoconvert", "cor-blur")
        caps_blur = _elemento("capsfilter", "caps-blur")
        fila_nitido = _elemento("queue", "fila-nitido")
        conv_nitido = _elemento("videoconvert", "cor-nitido")
        caps_nitido = _elemento("capsfilter", "caps-nitido")
        comp = _elemento("compositor", "pele")
        # Espera o par do mesmo quadro. Um atraso curto não vira fantasma nem tela preta.
        _definir(comp, "latency", 80 * Gst.MSECOND)
        balanco = _elemento("videobalance", "balanco")
        gama = _elemento("gamma", "gama")
        fila_efeito = _elemento("queue", "fila-efeito")
        cor_saida = _elemento("videoconvert", "cor-saida")
        caps_saida = _elemento("capsfilter", "caps-saida")
        if self.modo is not None:
            caps_saida.set_property("caps", Gst.Caps.from_string(
                f"video/x-raw,width={int(self.modo.largura)},height={int(self.modo.altura)}"))
        cru = "video/x-raw,format=I420"
        self.sigma_escala = 1.0
        if self.modo is not None:
            bw, bh = tamanho_borrado(self.modo.largura, self.modo.altura)
            caps_baixo.set_property("caps", Gst.Caps.from_string(
                f"video/x-raw,width={bw},height={bh}"))
            cru = f"{cru},width={int(self.modo.largura)},height={int(self.modo.altura)}"
            if self.modo.largura:
                self.sigma_escala = bw / int(self.modo.largura)
        else:
            caps_baixo.set_property("caps", Gst.Caps.from_string("video/x-raw"))
        cheio = Gst.Caps.from_string(cru)
        caps_blur.set_property("caps", cheio)
        caps_nitido.set_property("caps", cheio)
        partes = (
            pre, fila_direto, selector, fila_mix, mix, fila_blur, escala_baixo, caps_baixo,
            blur, escala_cima, conv_blur, caps_blur, fila_nitido, conv_nitido, caps_nitido,
            comp, balanco, gama, fila_efeito, cor_saida, caps_saida, tee,
        )
        for el in partes:
            pipe.add(el)
        for fila in (fila_direto, fila_mix, fila_efeito):
            _definir(fila, "max-size-buffers", 1)
            _definir(fila, "max-size-bytes", 0)
            _definir(fila, "max-size-time", 0)
            _definir(fila, "leaky", 2)
        # Os dois ramos da pele precisam do mesmo quadro. Se um descarta, o rosto dobra.
        for fila in (fila_blur, fila_nitido):
            _definir(fila, "max-size-buffers", 4)
            _definir(fila, "max-size-bytes", 0)
            _definir(fila, "max-size-time", 0)
            _definir(fila, "leaky", 0)
        if not flip.link(pre):
            raise RuntimeError("Não consegui ligar o efeito.")

        def ramo(origem, destino):
            pad = origem.get_request_pad("src_%u")
            if pad is None or pad.link(destino.get_static_pad("sink")) != Gst.PadLinkReturn.OK:
                raise RuntimeError("Não consegui ligar o efeito.")

        def entrada(origem, destino):
            pad = destino.get_request_pad("sink_%u")
            if pad is None or origem.get_static_pad("src").link(pad) != Gst.PadLinkReturn.OK:
                raise RuntimeError("Não consegui ligar o efeito.")
            return pad

        ramo(pre, fila_direto)
        pad_direto = entrada(fila_direto, selector)
        ramo(pre, fila_mix)
        if not fila_mix.link(mix):
            raise RuntimeError("Não consegui ligar o efeito.")
        ramo(mix, fila_blur)
        if not fila_blur.link(escala_baixo) or not escala_baixo.link(caps_baixo) \
                or not caps_baixo.link(blur) or not blur.link(escala_cima) \
                or not escala_cima.link(conv_blur) or not conv_blur.link(caps_blur):
            raise RuntimeError("Não consegui ligar o efeito.")
        pad_blur = entrada(caps_blur, comp)
        _definir_pad(pad_blur, "alpha", 1.0)
        _definir_pad(pad_blur, "zorder", 0)
        _definir_pad(pad_blur, "max-last-buffer-repeat", 40 * Gst.MSECOND)
        if self.modo is not None:
            _definir_pad(pad_blur, "xpos", 0)
            _definir_pad(pad_blur, "ypos", 0)
            _definir_pad(pad_blur, "width", int(self.modo.largura))
            _definir_pad(pad_blur, "height", int(self.modo.altura))
        ramo(mix, fila_nitido)
        if not fila_nitido.link(conv_nitido) or not conv_nitido.link(caps_nitido):
            raise RuntimeError("Não consegui ligar o efeito.")
        pad_nitido = entrada(caps_nitido, comp)
        _definir_pad(pad_nitido, "operator", "over")
        _definir_pad(pad_nitido, "zorder", 1)
        _definir_pad(pad_nitido, "max-last-buffer-repeat", 40 * Gst.MSECOND)
        if self.modo is not None:
            _definir_pad(pad_nitido, "xpos", 0)
            _definir_pad(pad_nitido, "ypos", 0)
            _definir_pad(pad_nitido, "width", int(self.modo.largura))
            _definir_pad(pad_nitido, "height", int(self.modo.altura))
        if not comp.link(balanco) or not balanco.link(gama) or not gama.link(fila_efeito):
            raise RuntimeError("Não consegui ligar o efeito.")
        pad_efeito = entrada(fila_efeito, selector)
        ajuste_balanco = _elemento("videobalance", "ajuste-balanco")
        ajuste_nitidez = _elemento("gaussianblur", "ajuste-nitidez")
        _definir(ajuste_nitidez, "sigma", 0)
        for el in (ajuste_balanco, ajuste_nitidez):
            pipe.add(el)
        if not selector.link(cor_saida) or not cor_saida.link(caps_saida) \
                or not caps_saida.link(ajuste_balanco) or not ajuste_balanco.link(ajuste_nitidez) \
                or not ajuste_nitidez.link(tee):
            raise RuntimeError("Não consegui ligar o efeito.")
        self.ajuste_balanco = ajuste_balanco
        self.ajuste_nitidez = ajuste_nitidez
        self.selector = selector
        self.pad_direto = pad_direto
        self.pad_efeito = pad_efeito
        self.blur = blur
        self.balanco = balanco
        self.gama = gama
        self.pad_nitido = pad_nitido
        self._aplicar_efeito()
        self._aplicar_imagem()

    def _conferir_quadro(self, token, inicio):
        if token != self._token or self.pipe is None or self.gravando:
            return False
        if self.amostra() is None:
            if time.monotonic() - inicio < 2.5:
                return True
            log("sem quadro, próxima tentativa")
            self._ultima = self._ultima or "A câmera abriu, mas não chegou imagem."
            self._agendar()
            return False
        self._tentativas = []
        if self.ao_pronta:
            self.ao_pronta()
        return False

    def _na_mensagem(self, _bus, msg):
        if msg.type == Gst.MessageType.ERROR and msg.src is not None and msg.src.get_name() == "virtual" \
                and self.virtual:
            # a câmera virtual recusou (outro programa escrevendo nela?): a câmera continua, sem ela
            log("virtual", msg.parse_error()[0].message)
            self.virtual = False
            self.virtual_ativa = ""
            if self.gravando or self.gravador is not None:
                return      # não derruba a gravação; a câmera virtual volta na próxima abertura
            self._tentativas.insert(0, (self._backend, self.modo))
            if self.ao_virtual_falhou:
                GLib.idle_add(self.ao_virtual_falhou, "A câmera virtual está em uso por outro programa.")
            self._agendar()
            return
        if msg.type == Gst.MessageType.ERROR:
            try:
                self._ultima = msg.parse_error()[0].message
            except Exception:
                self._ultima = "erro"
            log("erro", self._ultima)
            if self.gravando or self.gravador is not None:
                cb = self.ao_fim_gravacao
                self._desmontar_gravacao()
                if cb:
                    GLib.idle_add(cb, False, traduzir_erro(self._ultima))
            self._agendar()
        elif msg.type == Gst.MessageType.EOS and self._backend == "celular":
            # o celular parou de transmitir (saiu da tela, travou a tela ou caiu a rede)
            if self.gravando or self.gravador is not None:
                cb = self.ao_fim_gravacao
                self._desmontar_gravacao()
                if cb:
                    GLib.idle_add(cb, False, "O celular parou de transmitir. O vídeo foi interrompido.")
            self._tentativas = []
            self._ultima = "O celular parou de transmitir. Abra a Webcam no Gurim Smart do celular."
            self._agendar()

    def _erro_do_microfone(self, msg):
        """Parar o microfone depois do EOS avisa que ele ficou sem destino. O arquivo segue válido."""
        try:
            return msg.src is not None and msg.src.get_name() == "mic"
        except Exception:
            return False

    def _na_gravacao(self, _bus, msg):
        if msg.type not in (Gst.MessageType.ERROR, Gst.MessageType.EOS):
            return
        if msg.type == Gst.MessageType.ERROR and self._erro_do_microfone(msg):
            return
        if msg.type == Gst.MessageType.ERROR:
            try:
                detalhe = msg.parse_error()[0].message
            except Exception:
                detalhe = "Não consegui gravar o vídeo."
            ok, texto = False, traduzir_erro(detalhe)
        else:
            ok, texto = True, ""
        cb = self.ao_fim_gravacao
        self._desmontar_gravacao()
        if cb:
            GLib.idle_add(cb, ok, texto)

    def _no_quadro(self, sink):
        amostra = sink.emit("pull-sample")
        src = self._video_src
        if self.gravando and amostra is not None and src is not None:
            try:
                buf = amostra.get_buffer().copy()
                buf.pts = Gst.CLOCK_TIME_NONE
                buf.dts = Gst.CLOCK_TIME_NONE
                src.emit("push-buffer", buf)
                self.quadros += 1
            except Exception as exc:
                log("quadro", exc)
        return Gst.FlowReturn.OK

    def _audio_no(self, gravador, mux, microfone=""):
        criados = []
        try:
            mic = _elemento("pulsesrc", "mic")
            if microfone:
                _definir(mic, "device", microfone)
            _definir(mic, "do-timestamp", True)
            _definir(mic, "provide-clock", False)
            conv = _elemento("audioconvert")
            taxa = _elemento("audioresample")
            enc = _elemento("avenc_aac")
            _definir(enc, "bitrate", 128000)
            analise = _elemento("aacparse")
            criados = [mic, conv, taxa, enc, analise]
            for el in criados:
                gravador.add(el)
            if not mic.link(conv) or not conv.link(taxa) or not taxa.link(enc) or not enc.link(analise):
                raise RuntimeError("áudio")
            apad = mux.get_request_pad("audio_%u")
            if analise.get_static_pad("src").link(apad) != Gst.PadLinkReturn.OK:
                raise RuntimeError("áudio")
            return True, mic.get_static_pad("src")
        except Exception as exc:
            log("sem áudio", exc)
            for el in criados:
                try:
                    gravador.remove(el)
                except Exception:
                    pass
            return False, None

    def _enviar_eos(self):
        self.gravando = False
        self._sinais_quadro(False)
        src = self._video_src
        if src is not None:
            try:
                src.emit("end-of-stream")
            except Exception as exc:
                log("eos vídeo", exc)
        pad = self._mic_pad
        if pad is not None:
            try:
                par = pad.get_peer()
                if par is not None:
                    par.send_event(Gst.Event.new_eos())
                mic = pad.get_parent()
                if mic is not None:
                    mic.set_state(Gst.State.NULL)
            except Exception as exc:
                log("eos áudio", exc)

    def _tempo_esgotado(self):
        if not self._esperando_eos:
            return False
        cb = self.ao_fim_gravacao
        self._desmontar_gravacao()
        if cb:
            cb(False, "A gravação foi interrompida e o arquivo pode estar incompleto.")
        return False

    def _desmontar_gravacao(self):
        self._esperando_eos = False
        self.gravando = False
        self._sinais_quadro(False)
        self._video_src = None
        self._mic_pad = None
        self._arquivo_el = None
        self.ao_fim_gravacao = None
        gravador = self.gravador
        self.gravador = None
        if gravador is not None:
            if self._vigiar:
                try:
                    gravador.get_bus().remove_signal_watch()
                except Exception:
                    pass
            gravador.set_state(Gst.State.NULL)

    def _soltar_pipe(self):
        if self._leitor is not None:
            self._leitor.fechar()
            self._leitor = None
        self.flip_virtual = None
        self.virtual_ativa = ""
        self._desmontar_gravacao()
        widget = self.widget
        pipe = self.pipe
        self.widget = None
        self.pipe = None
        self.flip = None
        self.appsink = None
        self.tee = None
        self.selector = None
        self.pad_direto = None
        self.pad_efeito = None
        self.blur = None
        self.sigma_escala = 1.0
        self.balanco = None
        self.gama = None
        self.pad_nitido = None
        self.ajuste_balanco = None
        self.ajuste_nitidez = None
        self._pads = []
        self._ramos = []
        self._arquivo_el = None
        if widget is not None:
            pai = widget.get_parent()
            if pai is not None:
                pai.remove(widget)
        if pipe is not None:
            if self._vigiar:
                try:
                    pipe.get_bus().remove_signal_watch()
                except Exception:
                    pass
            self._parar_pipeline(pipe)

    def _parar_pipeline(self, pipe):
        """Chega em NULL. Com o visor, o Wayland só solta o quadro se o GTK continuar rodando."""
        if not self._vigiar:
            pipe.set_state(Gst.State.NULL)
            return
        terminou = []

        def trabalho():
            try:
                pipe.set_state(Gst.State.NULL)
            finally:
                terminou.append(True)

        threading.Thread(target=trabalho, daemon=True).start()
        ctx = GLib.MainContext.default()
        fim = time.monotonic() + 3
        while not terminou and time.monotonic() < fim:
            if ctx.pending():
                ctx.iteration(False)
            else:
                time.sleep(0.01)
        if terminou:
            time.sleep(0.05)


# Leitura offline com a ZXing que já vem no sistema. O texto é dado cru:
# o app não abre link, não baixa nada e não interpreta o conteúdo.
Codigo = namedtuple("Codigo", "tipo texto")
_LIMITE_TEXTO = 4096
_NOMES_CODIGO = {
    "QRCode": "QR Code",
    "QR Code": "QR Code",
    "DataMatrix": "Data Matrix",
    "Data Matrix": "Data Matrix",
    "Aztec": "Aztec",
    "PDF417": "PDF 417",
    "Code128": "Code 128",
    "Code 128": "Code 128",
    "Code39": "Code 39",
    "Code 39": "Code 39",
    "Code93": "Code 93",
    "EAN13": "EAN-13",
    "EAN-13": "EAN-13",
    "EAN8": "EAN-8",
    "EAN-8": "EAN-8",
    "UPCA": "UPC-A",
    "UPCE": "UPC-E",
    "ITF": "ITF",
    "Codabar": "Codabar",
}
_lib_zxing = None
_zxing_erro = ""
_cadeado_zxing = threading.Lock()


class LeituraIndisponivel(RuntimeError):
    """A biblioteca de códigos não está neste sistema."""


def _zxing():
    global _lib_zxing, _zxing_erro
    with _cadeado_zxing:
        if _lib_zxing is not None:
            return _lib_zxing
        if _zxing_erro:
            raise LeituraIndisponivel(_zxing_erro)
        try:
            lib = ctypes.CDLL("libZXing.so.3")
        except OSError:
            _zxing_erro = "A leitura de códigos não está disponível neste sistema."
            raise LeituraIndisponivel(_zxing_erro)
        lib.ZXing_ImageView_new.argtypes = [
            ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int]
        lib.ZXing_ImageView_new.restype = ctypes.c_void_p
        lib.ZXing_ImageView_delete.argtypes = [ctypes.c_void_p]
        lib.ZXing_ReaderOptions_new.restype = ctypes.c_void_p
        lib.ZXing_ReaderOptions_delete.argtypes = [ctypes.c_void_p]
        for nome in ("setTryHarder", "setTryRotate", "setTryInvert", "setTryDownscale"):
            fn = getattr(lib, "ZXing_ReaderOptions_" + nome)
            fn.argtypes = [ctypes.c_void_p, ctypes.c_bool]
        lib.ZXing_ReaderOptions_setMaxNumberOfSymbols.argtypes = [ctypes.c_void_p, ctypes.c_int]
        lib.ZXing_ReadBarcodes.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        lib.ZXing_ReadBarcodes.restype = ctypes.c_void_p
        lib.ZXing_Barcodes_size.argtypes = [ctypes.c_void_p]
        lib.ZXing_Barcodes_size.restype = ctypes.c_int
        lib.ZXing_Barcodes_at.argtypes = [ctypes.c_void_p, ctypes.c_int]
        lib.ZXing_Barcodes_at.restype = ctypes.c_void_p
        lib.ZXing_Barcodes_delete.argtypes = [ctypes.c_void_p]
        lib.ZXing_Barcode_isValid.argtypes = [ctypes.c_void_p]
        lib.ZXing_Barcode_isValid.restype = ctypes.c_bool
        lib.ZXing_Barcode_text.argtypes = [ctypes.c_void_p]
        lib.ZXing_Barcode_text.restype = ctypes.c_void_p
        lib.ZXing_Barcode_format.argtypes = [ctypes.c_void_p]
        lib.ZXing_Barcode_format.restype = ctypes.c_int
        lib.ZXing_BarcodeFormatToString.argtypes = [ctypes.c_int]
        lib.ZXing_BarcodeFormatToString.restype = ctypes.c_void_p
        lib.ZXing_free.argtypes = [ctypes.c_void_p]
        _lib_zxing = lib
        return lib


def _texto_livre(ponteiro):
    if not ponteiro:
        return ""
    lib = _zxing()
    try:
        return ctypes.cast(ponteiro, ctypes.c_char_p).value.decode("utf-8", "replace")
    finally:
        lib.ZXing_free(ponteiro)


def _texto_seguro(texto):
    """Tira caracteres de controle. Um QR não pode injetar comando ao ser colado."""
    limpo = []
    for caractere in texto or "":
        if caractere in "\n\t" or caractere >= " ":
            limpo.append(caractere)
        if len(limpo) >= _LIMITE_TEXTO:
            break
    return "".join(limpo).strip()


def reduzir_rgb(dados, largura, altura, passo, limite=720):
    """Cópia RGB empacotada, menor se o quadro passar do limite.

    O quadro cheio, em 4K, deixaria a leitura pesada. O passo da câmera pode
    ser maior que a linha visível; a cópia devolve linha sem esse enchimento.
    Um pixel que não cabe na origem fica preto, sem encolher o buffer.
    """
    largura = int(largura)
    altura = int(altura)
    passo = int(passo)
    if largura < 1 or altura < 1 or passo < largura * 3:
        return b"", 0, 0, 0
    fator = 1
    if max(largura, altura) > int(limite):
        fator = (max(largura, altura) + int(limite) - 1) // int(limite)
    nova_l = max(1, largura // fator)
    nova_a = max(1, altura // fator)
    preciso = nova_l * nova_a * 3
    if fator == 1 and passo == largura * 3 and len(dados) >= preciso:
        trecho = dados[:preciso]
        return (trecho if isinstance(trecho, bytes) else bytes(trecho), largura, altura, passo)
    saida = bytearray(preciso)
    n = len(dados)
    salto = fator * 3
    o = 0
    for y in range(nova_a):
        linha = y * fator * passo
        # Pixels cuja origem cabe no buffer; os demais ficam pretos.
        validos = min(nova_l, (n - 3 - linha) // salto + 1) if n - 3 - linha >= 0 else 0
        if validos > 0:
            fim = linha + (validos - 1) * salto + 1
            for c in range(3):
                saida[o + c:o + 3 * validos:3] = dados[linha + c:fim + c:salto]
        o += nova_l * 3
    return bytes(saida), nova_l, nova_a, nova_l * 3


def nome_codigo(bruto):
    return _NOMES_CODIGO.get(bruto or "", bruto or "Código")


def ler_codigos_rgb(dados, largura, altura, passo):
    """Lê QR e códigos de barras numa imagem RGB. Devolve o texto, nada mais."""
    dados, largura, altura, passo = reduzir_rgb(dados, largura, altura, passo)
    if largura < 8 or altura < 8 or len(dados) < altura * passo:
        return []
    lib = _zxing()
    # O tamanho é o da imagem. O byte extra do construtor de texto não entra.
    buffer = ctypes.create_string_buffer(len(dados))
    ctypes.memmove(buffer, dados, len(dados))
    # RGB empacotado: R em 0, G em 1, B em 2.
    imagem = lib.ZXing_ImageView_new(
        ctypes.addressof(buffer), largura, altura, 0x03000102, passo, 3)
    if not imagem:
        raise LeituraIndisponivel("Não consegui preparar a imagem para a leitura.")
    opcoes = lib.ZXing_ReaderOptions_new()
    achados = []
    codigos = None
    try:
        lib.ZXing_ReaderOptions_setTryHarder(opcoes, True)
        lib.ZXing_ReaderOptions_setTryRotate(opcoes, True)
        lib.ZXing_ReaderOptions_setTryInvert(opcoes, True)
        lib.ZXing_ReaderOptions_setTryDownscale(opcoes, True)
        lib.ZXing_ReaderOptions_setMaxNumberOfSymbols(opcoes, 4)
        codigos = lib.ZXing_ReadBarcodes(imagem, opcoes)
        if not codigos:
            return []
        for i in range(lib.ZXing_Barcodes_size(codigos)):
            codigo = lib.ZXing_Barcodes_at(codigos, i)
            if not codigo or not lib.ZXing_Barcode_isValid(codigo):
                continue
            texto = _texto_seguro(_texto_livre(lib.ZXing_Barcode_text(codigo)))
            if not texto:
                continue
            tipo = nome_codigo(_texto_livre(lib.ZXing_BarcodeFormatToString(
                lib.ZXing_Barcode_format(codigo))))
            achados.append(Codigo(tipo, texto))
    finally:
        if codigos:
            lib.ZXing_Barcodes_delete(codigos)
        lib.ZXing_ReaderOptions_delete(opcoes)
        lib.ZXing_ImageView_delete(imagem)
    return achados


def pixels_da_amostra(amostra):
    """RGB do quadro atual, já copiado, para ler sem segurar a câmera."""
    if amostra is None:
        return None
    info = GstVideo.VideoInfo.new_from_caps(amostra.get_caps())
    if info is None:
        return None
    buffer = amostra.get_buffer()
    ok, mapa = buffer.map(Gst.MapFlags.READ)
    if not ok:
        return None
    try:
        passo = info.stride[0] if info.stride[0] else info.width * 3
        # Reduz aqui, com o quadro ainda mapeado, para não copiar o 4K inteiro.
        return reduzir_rgb(mapa.data, info.width, info.height, passo)
    finally:
        buffer.unmap(mapa)


def ler_codigos(amostra):
    pixels = pixels_da_amostra(amostra)
    if pixels is None:
        return []
    return ler_codigos_rgb(*pixels)
