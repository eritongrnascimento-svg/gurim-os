"""Grava a tela pelo portal de screencast, que pede permissão, e a webcam direto do dispositivo.

Formato, resolução, quadros por segundo e codec vêm dos ajustes (ajustes.py, video.py).
O arquivo só é entregue na pasta de vídeos depois que fecha direito.
A gravação para pelo indicador da bandeja, com Esc ou Print Screen.
"""
from __future__ import annotations

import os
import secrets
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

from . import ajustes, config, db, imagem, video, webcam

_trava = threading.Lock()
_estado: dict = {"gravando": False, "desde": 0.0, "erro": "", "arquivo": "", "codificador": ""}
_pedido = threading.Event()
_loop_glib = None
_sinal_instalado = False
_MARCA = Path("/tmp/gurim-captura-gravando.pid")
_ESCAPE = 16777216


def estado() -> dict:
    with _trava:
        segundos = int(time.monotonic() - _estado["desde"]) if _estado["gravando"] else 0
        return {"gravando": _estado["gravando"], "segundos": segundos,
                "erro": _estado["erro"], "arquivo": _estado["arquivo"],
                "codificador": _estado.get("codificador", "")}


def _chave_token(tipos: int) -> str:
    """Tela e janela não podem dividir a mesma permissão.

    O portal devolve a última fonte gravada. Com um token só, gravar a
    janela reabria a tela inteira.
    """
    return "restore_token_janela" if int(tipos) == 2 else "restore_token_tela"


def _cfg_token(chave: str) -> str:
    conn = db.conectar()
    try:
        return str(db.cfg_get(conn, chave, "") or "")
    finally:
        conn.close()


def _guardar_token(token: str, chave: str) -> None:
    conn = db.conectar()
    try:
        db.cfg_put(conn, chave, token or "")
    finally:
        conn.close()


def _token_para(tipos: int) -> tuple[str, str]:
    chave = _chave_token(tipos)
    token = _cfg_token(chave)
    if not token and int(tipos) != 2:
        token = _cfg_token("restore_token")
    return chave, token


def _props_fluxo(fluxo) -> dict:
    if isinstance(fluxo, (list, tuple)) and len(fluxo) > 1 and isinstance(fluxo[1], dict):
        return fluxo[1]
    return {}


def _escolher_fluxo(fluxos, tipos: int):
    """Para janela, recusa um fluxo que o portal marcou como tela inteira."""
    if not fluxos:
        return None
    pedido = 2 if int(tipos) == 2 else 1
    desconhecidos = []
    outros = []
    for fluxo in fluxos:
        fonte = _numero(_props_fluxo(fluxo).get("source_type"), 0)
        if fonte == pedido:
            return fluxo
        if fonte == 0:
            desconhecidos.append(fluxo)
        else:
            outros.append(fonte)
    if int(tipos) == 2 and 1 in outros:
        return None
    return desconhecidos[0] if desconhecidos else None


def _numero(valor, padrao=0):
    try:
        return int(valor)
    except (TypeError, ValueError):
        return padrao


def _par(valor):
    if valor is None:
        return None
    if isinstance(valor, (list, tuple)) and len(valor) >= 2:
        return _numero(valor[0]), _numero(valor[1])
    return None


def _corte(rect, posicao, tamanho):
    if not rect or not tamanho:
        return None
    x, y, w, h = rect
    px, py = posicao or (0, 0)
    sw, sh = tamanho
    esquerda, topo = x - px, y - py
    if esquerda < 0 or topo < 0 or esquerda + w > sw or topo + h > sh:
        return None
    w -= w % 2
    h -= h % 2
    if w < 2 or h < 2:
        return None
    direita = sw - (esquerda + w)
    baixo = sh - (topo + h)
    return esquerda, topo, direita, baixo


def em_andamento() -> bool:
    try:
        pid = int(_MARCA.read_text().strip())
    except (OSError, ValueError):
        return False
    if pid == os.getpid():
        return True
    try:
        os.kill(pid, 0)
    except OSError:
        _MARCA.unlink(missing_ok=True)
        return False
    return True


def pedir_parada() -> None:
    """Pede para a gravação desta sessão fechar o MP4."""
    _pedido.set()
    try:
        pid = int(_MARCA.read_text().strip())
    except (OSError, ValueError):
        return
    if pid != os.getpid():
        try:
            os.kill(pid, signal.SIGUSR1)
        except OSError:
            pass


def _acordar(*_args) -> None:
    _pedido.set()
    loop = _loop_glib
    if loop is None:
        return
    try:
        from gi.repository import GLib

        GLib.idle_add(loop.quit)
    except Exception:
        pass


def _garantir_sinal() -> None:
    global _sinal_instalado
    if _sinal_instalado or threading.current_thread() is not threading.main_thread():
        return
    signal.signal(signal.SIGUSR1, _acordar)
    _sinal_instalado = True


def _preparar_dbus() -> None:
    """O barramento da sessão precisa nascer já ligado ao GLib.

    Se a primeira conexão abre sem isso, o portal não recebe a resposta
    e a gravação morre na hora.
    """
    from dbus.mainloop.glib import DBusGMainLoop

    DBusGMainLoop(set_as_default=True)


def _atalho_esc(ligar: bool) -> None:
    """Esc só dispara o parar enquanto uma gravação está aberta."""
    try:
        import dbus

        _preparar_dbus()
        bus = dbus.SessionBus()
        iface = dbus.Interface(bus.get_object("org.kde.kglobalaccel", "/kglobalaccel"), "org.kde.KGlobalAccel")
        acao = dbus.Array(
            ["io.github.gurim.Captura.desktop", "Parar", "Gurim Captura", "Parar gravação"],
            signature="s",
        )
        try:
            iface.doRegister(acao)
        except Exception:
            pass
        teclas = dbus.Array([dbus.Int32(_ESCAPE)] if ligar else [], signature="i")
        iface.setForeignShortcut(acao, teclas)
    except Exception:
        pass


def _monitor_aplicativos() -> str | None:
    try:
        sink = subprocess.check_output(["pactl", "get-default-sink"], text=True, timeout=3).strip()
    except (OSError, subprocess.SubprocessError):
        return None
    return f"{sink}.monitor" if sink else None


def _pipeline_pipewire(fd: int, no: int, raw_fd: int, corte, largura: int, altura: int,
                       fps: int = 30):
    """O portal entrega PipeWire; o GStreamer só transforma o fluxo em quadros BGRA para o FFmpeg."""
    import gi

    gi.require_version("Gst", "1.0")
    from gi.repository import Gst

    Gst.init(None)
    pipe = Gst.Pipeline.new("gurim-gravacao")
    # o relógio do PipeWire segue quem manda os quadros e pode correr ou parar com a tela; o do sistema, não
    pipe.use_clock(Gst.SystemClock.obtain())
    src = Gst.ElementFactory.make("pipewiresrc", "src")
    fila = Gst.ElementFactory.make("queue", "fila")
    conv = Gst.ElementFactory.make("videoconvert", "conv")
    crop = Gst.ElementFactory.make("videocrop", "crop")
    rate = Gst.ElementFactory.make("videorate", "vrate")
    escala = Gst.ElementFactory.make("videoscale", "escala")
    caps = Gst.ElementFactory.make("capsfilter", "vcaps")
    sink = Gst.ElementFactory.make("fdsink", "raw")
    pecas = [src, fila, conv, crop, rate, escala, caps, sink]
    if any(p is None for p in pecas):
        faltam = [nome for nome, peca in zip(
            ("pipewiresrc", "queue", "videoconvert", "videocrop", "videorate", "videoscale", "capsfilter", "fdsink"), pecas)
                  if peca is None]
        raise RuntimeError("Faltam componentes de captura PipeWire: " + ", ".join(faltam) + ".")
    src.set_property("fd", fd)
    src.set_property("path", str(no))
    src.set_property("do-timestamp", True)
    src.set_property("always-copy", True)
    src.set_property("client-name", "gurim-captura")
    if src.find_property("keepalive-time"):
        # tela parada não gera quadros: repetir o último mantém o vídeo junto do som e da webcam
        src.set_property("keepalive-time", 200)
    # O FFmpeg leva um instante para começar a ler. Sem a fila a captura espera por ele, gasta os quadros do portal
    # do wlroots e trava de vez. Aqui sai o quadro velho; o videorate repete o anterior e o tempo do vídeo fica certo.
    fila.set_property("leaky", 2)
    fila.set_property("max-size-buffers", 4)
    fila.set_property("max-size-bytes", 0)
    fila.set_property("max-size-time", 0)
    if corte:
        crop.set_property("left", corte[0])
        crop.set_property("top", corte[1])
        crop.set_property("right", corte[2])
        crop.set_property("bottom", corte[3])
    caps.set_property("caps", Gst.Caps.from_string(
        f"video/x-raw,format=BGRA,width={largura},height={altura},pixel-aspect-ratio=1/1,framerate={fps}/1"))
    sink.set_property("fd", raw_fd)
    sink.set_property("sync", False)
    sink.set_property("async", False)
    for peca in pecas:
        pipe.add(peca)
    for a, b in zip(pecas, pecas[1:]):
        if not a.link(b):
            raise RuntimeError("Não consegui montar o vídeo.")
    return pipe, Gst


def _ler_erro_ffmpeg(proc, linhas: list[str]) -> None:
    if proc.stderr is None:
        return
    for linha in proc.stderr:
        texto = linha.strip()
        if texto:
            linhas.append(texto)
            del linhas[:-20]


def _soltar_marca() -> None:
    try:
        if int(_MARCA.read_text().strip()) == os.getpid():
            _MARCA.unlink(missing_ok=True)
    except (OSError, ValueError):
        pass


def _fechar_sessao(bus, sessao: str) -> None:
    try:
        import dbus

        dbus.Interface(
            bus.get_object("org.freedesktop.portal.Desktop", sessao),
            "org.freedesktop.portal.Session",
        ).Close()
    except Exception:
        pass


def _remoto(portal, sessao) -> int:
    fd_obj = portal.OpenPipeWireRemote(sessao, {})
    return fd_obj.take() if hasattr(fd_obj, "take") else int(fd_obj)


def _chegam_quadros(pipe, Gst, prazo: float = 1.5) -> bool:
    """Liga a captura e espera o segundo quadro. Com a tela parada ele também vem: o keepalive repete o primeiro."""
    chegou = threading.Event()
    vistos = []

    def olhar(_pad, _info):
        vistos.append(1)
        if len(vistos) < 2:
            return Gst.PadProbeReturn.OK
        chegou.set()
        return Gst.PadProbeReturn.REMOVE

    pipe.get_by_name("src").get_static_pad("src").add_probe(Gst.PadProbeType.BUFFER, olhar)
    pipe.set_state(Gst.State.PLAYING)
    return chegou.wait(prazo)


def _tamanho_do_fluxo(fd: int, no: int) -> tuple[int, int] | None:
    """Largura e altura do primeiro quadro, numa conexão só para isso."""
    import gi

    gi.require_version("Gst", "1.0")
    from gi.repository import Gst

    Gst.init(None)
    pipe = None
    try:
        pipe = Gst.parse_launch("pipewiresrc name=src always-copy=true ! video/x-raw ! fakesink name=fim sync=false")
        src = pipe.get_by_name("src")
        src.set_property("fd", fd)
        src.set_property("path", str(no))
        pipe.set_state(Gst.State.PAUSED)
        if pipe.get_state(8 * Gst.SECOND)[0] == Gst.StateChangeReturn.FAILURE:
            return None
        caps = pipe.get_by_name("fim").get_static_pad("sink").get_current_caps()
        if not caps:
            return None
        quadro = caps.get_structure(0)
        return quadro.get_value("width"), quadro.get_value("height")
    finally:
        if pipe is not None:
            pipe.set_state(Gst.State.NULL)
        try:
            os.close(fd)
        except OSError:
            pass


def _abrir_portal(tipos: int, ponteiro: bool, retentar: bool = True):
    global _loop_glib
    import dbus
    from gi.repository import GLib

    _preparar_dbus()
    bus = dbus.SessionBus()
    portal = dbus.Interface(
        bus.get_object("org.freedesktop.portal.Desktop", "/org/freedesktop/portal/desktop"),
        "org.freedesktop.portal.ScreenCast",
    )
    loop = GLib.MainLoop()
    _loop_glib = loop
    caixa: dict = {}

    def ao_responder(codigo, results, chave):
        caixa["codigo"] = int(codigo)
        caixa[chave] = results
        loop.quit()

    def chamar(metodo, *args):
        chave = caixa.get("_chave", "results")
        caixa.clear()
        caixa["_chave"] = chave
        caminho = str(metodo(*args))
        bus.add_signal_receiver(
            lambda c, r, chave=chave: ao_responder(c, r, chave),
            signal_name="Response",
            dbus_interface="org.freedesktop.portal.Request",
            path=caminho,
        )
        prazo = GLib.timeout_add_seconds(180, lambda: loop.quit() or False)
        loop.run()
        GLib.source_remove(prazo)
        if _pedido.is_set():
            raise RuntimeError("Gravação cancelada.")
        if caixa.get("codigo") == 1:
            raise RuntimeError("Gravação cancelada.")
        if caixa.get("codigo") != 0:
            raise RuntimeError("O sistema recusou a gravação da tela.")
        return caixa

    token_sessao = "s" + secrets.token_hex(8)
    caixa["_chave"] = "sessao"
    chamar(
        portal.CreateSession,
        {"handle_token": "c" + secrets.token_hex(6), "session_handle_token": token_sessao},
    )
    sessao = str(caixa["sessao"].get("session_handle", ""))
    if not sessao:
        raise RuntimeError("Não abri a sessão de gravação.")
    opcoes = {
        "handle_token": "e" + secrets.token_hex(6),
        "types": dbus.UInt32(tipos),
        "multiple": False,
        "cursor_mode": dbus.UInt32(2 if ponteiro else 1),
        "persist_mode": dbus.UInt32(2),
    }
    chave_token, guardado = _token_para(tipos)
    if guardado and not retentar:
        guardado = ""
    if guardado:
        opcoes["restore_token"] = guardado
    caixa["_chave"] = "fontes"
    try:
        chamar(portal.SelectSources, sessao, opcoes)
    except RuntimeError:
        if guardado and retentar:
            _guardar_token("", chave_token)
            _fechar_sessao(bus, sessao)
            return _abrir_portal(tipos, ponteiro, retentar=False)
        raise
    caixa["_chave"] = "inicio"
    chamar(portal.Start, sessao, "", {"handle_token": "i" + secrets.token_hex(6)})
    resultados = caixa["inicio"]
    novo = str(resultados.get("restore_token", "") or "")
    fluxos = resultados.get("streams") or []
    if not fluxos:
        raise RuntimeError("Nenhuma tela foi escolhida.")
    primeiro = _escolher_fluxo(fluxos, tipos)
    if primeiro is None:
        if retentar:
            _guardar_token("", chave_token)
            _fechar_sessao(bus, sessao)
            return _abrir_portal(tipos, ponteiro, retentar=False)
        raise RuntimeError("O sistema devolveu a tela inteira em vez da janela.")
    if novo:
        _guardar_token(novo, chave_token)
    no = _numero(primeiro[0])
    props = _props_fluxo(primeiro)
    # "size" é opcional no portal: o KDE manda, o wlroots não manda para janelas
    tamanho = _par(props.get("size")) or _tamanho_do_fluxo(_remoto(portal, sessao), no)
    _loop_glib = None
    return _remoto(portal, sessao), no, _par(props.get("position")), tamanho, bus, portal, sessao


def _avisar(titulo: str, corpo: str) -> None:
    subprocess.run(["notify-send", "-a", "Gurim Captura", titulo, corpo], check=False)


def _texto_erro(msg) -> str:
    err, dbg = msg.parse_error()
    texto = err.message or "A gravação falhou."
    detalhe = (dbg or "").strip().splitlines()
    if detalhe:
        ultimo = detalhe[-1].strip()
        if ultimo and ultimo not in texto:
            texto = f"{texto} ({ultimo})"
    return texto


def _sons(microfone: bool, aplicativos: bool) -> list[str]:
    sons = []
    if aplicativos:
        monitor = _monitor_aplicativos()
        if not monitor:
            raise RuntimeError("Não encontrei a saída de áudio do sistema para gravar os aplicativos.")
        sons.append(monitor)
    if microfone:
        sons.append("default")
    return sons


def _camera(pref: dict) -> list[str]:
    dispositivo = webcam.escolher(pref["webcam_dispositivo"])
    if not dispositivo:
        raise RuntimeError("Nenhuma webcam foi encontrada. Ligue uma ou desmarque a webcam.")
    return webcam.entrada_que_funciona(dispositivo)


def _medidas(tamanho, corte) -> tuple[int, int, tuple | None]:
    """Largura e altura pares (os codecs exigem), com o corte acertado para isso."""
    if not tamanho or tamanho[0] < 2 or tamanho[1] < 2:
        raise RuntimeError("O portal não informou o tamanho do vídeo selecionado.")
    largura, altura = tamanho
    if corte:
        largura -= corte[0] + corte[2]
        altura -= corte[1] + corte[3]
    if largura % 2:
        largura -= 1
        corte = (corte[0], corte[1], corte[2] + 1, corte[3]) if corte else (0, 0, 1, 0)
    if altura % 2:
        altura -= 1
        corte = (corte[0], corte[1], corte[2], corte[3] + 1) if corte else (0, 0, 0, 1)
    if largura < 2 or altura < 2:
        raise RuntimeError("A região selecionada é pequena demais para gravar.")
    return largura, altura, corte


def _fechar_ffmpeg(ffmpeg, prazo: int = 15) -> int:
    try:
        return ffmpeg.wait(timeout=prazo)
    except subprocess.TimeoutExpired:
        ffmpeg.terminate()
    try:
        return ffmpeg.wait(timeout=3)
    except subprocess.TimeoutExpired:
        ffmpeg.kill()
        return ffmpeg.wait()


def _entregar(parcial: Path, pasta: Path, pref: dict, ffmpeg_bin: str) -> Path:
    """Dá o nome final ao vídeo que fechou direito (e monta o GIF, se foi o pedido)."""
    if not parcial.exists() or parcial.stat().st_size < 32:
        raise RuntimeError("O vídeo saiu vazio.")
    pronto = parcial
    if pref["video_formato"] == "gif":
        _avisar("Montando o GIF", "Clipes longos demoram um pouco.")
        pronto = parcial.with_suffix(".gif")
        try:
            video.montar_gif(ffmpeg_bin, parcial, pronto, pref["video_fps"])
        except Exception:
            pronto.unlink(missing_ok=True)
            raise
    final = pasta / imagem.nome_arquivo(pref["video_formato"])
    pronto.replace(final)
    os.chmod(final, 0o644)
    return final


def iniciar(modo: str, ponteiro: bool, microfone: bool, rect, aplicativos: bool = False,
            com_webcam: bool | None = None) -> None:
    global _loop_glib
    pref = ajustes.ler()
    so_webcam = modo == "webcam"
    if com_webcam is None:
        com_webcam = pref["webcam"]
    tipos = 2 if modo == "janela" else 1
    _preparar_dbus()
    _pedido.clear()
    _MARCA.write_text(str(os.getpid()))
    aviso = None
    canal_parada = None
    parcial = None
    apoio: list[Path] = []
    fd = None
    pipe = None
    Gst = None
    raw_fd = None
    ffmpeg = None
    linhas_ffmpeg: list[str] = []
    leitor_ffmpeg = None
    sessao_portal = None
    try:
        camera = _camera(pref) if so_webcam or com_webcam else None
        corte = None
        if so_webcam:
            largura, altura = 1280, 720
        else:
            fd, no, pos, tamanho, bus_portal, _portal, sessao = _abrir_portal(tipos, ponteiro)
            sessao_portal = (bus_portal, sessao)
            corte = _corte(rect, pos, tamanho) if modo == "regiao" else None
            largura, altura, corte = _medidas(tamanho, corte)
        if _pedido.is_set():
            raise RuntimeError("Gravação cancelada.")
        largura, altura = video.tamanho_final(largura, altura, pref["video_resolucao"])
        pasta = imagem.pastas_usuario()["videos"]
        extensao = video.EXTENSAO_PROVISORIA if pref["video_formato"] == "gif" else pref["video_formato"]
        parcial = pasta / f".parcial-{secrets.token_hex(4)}.{extensao}"
        ffmpeg_bin, encoder = video.escolher_encoder(pref, largura, altura)
        comando, apoio = video.comando(ffmpeg_bin, encoder, pref, parcial, largura, altura,
                                       _sons(microfone, aplicativos), camera, so_webcam)
        if so_webcam:
            ffmpeg = subprocess.Popen(comando, stdin=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        else:
            leitura, raw_fd = os.pipe()
            try:
                ffmpeg = subprocess.Popen(comando, stdin=leitura, stderr=subprocess.PIPE, text=True,
                                          close_fds=True, pass_fds=(leitura,))
            finally:
                os.close(leitura)
        leitor_ffmpeg = threading.Thread(target=_ler_erro_ffmpeg, args=(ffmpeg, linhas_ffmpeg), daemon=True)
        leitor_ffmpeg.start()
        if not so_webcam:
            # No portal do wlroots a ligação às vezes para no primeiro quadro. Religar resolve, e ainda não há vídeo gravado:
            # o videorate só solta o primeiro quadro quando chega o segundo.
            for vez in range(4):
                pipe, Gst = _pipeline_pipewire(fd, no, raw_fd, corte, largura, altura, pref["video_fps"])
                if _chegam_quadros(pipe, Gst) or vez == 3 or _pedido.is_set():
                    break
                pipe.set_state(Gst.State.NULL)
                os.close(fd)
                fd = None
                fd = _remoto(_portal, sessao)
            estado_pipeline = pipe.get_state(8 * Gst.SECOND)
            msg_erro = pipe.get_bus().timed_pop_filtered(0, Gst.MessageType.ERROR)
            if estado_pipeline[0] == Gst.StateChangeReturn.FAILURE or msg_erro:
                detalhe = _texto_erro(msg_erro) if msg_erro else "o fluxo PipeWire não iniciou"
                raise RuntimeError("Não consegui iniciar a captura do portal. " + detalhe)
        with _trava:
            _estado["codificador"] = "FFmpeg / " + encoder["nome"]
        _atalho_esc(True)
        # O indicador recebe apenas a ponta de escrita desta gravação.
        # O fim do processo da bandeja, sozinho, não pede a parada.
        canal_parada, escrita = os.pipe2(os.O_NONBLOCK | os.O_CLOEXEC)
        try:
            aviso = subprocess.Popen(
                [sys.executable, "-m", "servidor.botao_parar", str(escrita)],
                cwd=config.RAIZ,
                pass_fds=(escrita,),
                start_new_session=True,
            )
        finally:
            os.close(escrita)
        erro = ""
        bus = pipe.get_bus() if pipe is not None else None
        while not _pedido.is_set():
            try:
                if os.read(canal_parada, 1) == b"1":
                    _pedido.set()
                    break
            except BlockingIOError:
                pass
            if ffmpeg.poll() is not None:
                erro = linhas_ffmpeg[-1] if linhas_ffmpeg else f"FFmpeg encerrou com código {ffmpeg.returncode}."
                break
            if bus is None:
                _pedido.wait(0.2)
                continue
            msg = bus.timed_pop_filtered(200 * Gst.MSECOND, Gst.MessageType.ERROR | Gst.MessageType.EOS)
            if msg and msg.type == Gst.MessageType.ERROR:
                erro = _texto_erro(msg)
                break
            if msg and msg.type == Gst.MessageType.EOS:
                break
        if so_webcam and not erro:
            try:
                ffmpeg.stdin.write("q")  # o FFmpeg fecha o arquivo e sai
                ffmpeg.stdin.close()
            except OSError:
                pass
        if pipe is not None:
            if not erro:
                pipe.send_event(Gst.Event.new_eos())
                msg = bus.timed_pop_filtered(8 * Gst.SECOND, Gst.MessageType.ERROR | Gst.MessageType.EOS)
                if msg and msg.type == Gst.MessageType.ERROR:
                    erro = _texto_erro(msg)
            pipe.set_state(Gst.State.NULL)
            pipe = None
        if raw_fd is not None:
            try:
                os.close(raw_fd)
            except OSError:
                pass
            raw_fd = None
        retorno = _fechar_ffmpeg(ffmpeg)
        leitor_ffmpeg.join(timeout=1)
        if retorno != 0 and not erro:
            erro = linhas_ffmpeg[-1] if linhas_ffmpeg else f"FFmpeg encerrou com código {retorno}."
        if erro:
            raise RuntimeError(webcam.explicar(erro) if camera else erro)
        final = _entregar(parcial, pasta, pref, ffmpeg_bin)
        with _trava:
            _estado.update(gravando=False, arquivo=str(final), erro="")
        _avisar("Vídeo salvo", str(final))
        subprocess.Popen(
            [sys.executable, "-m", "servidor.exportar", str(final)],
            cwd=config.RAIZ,
            start_new_session=True,
        )
    except Exception as exc:
        with _trava:
            _estado.update(gravando=False, erro=str(exc))
        if str(exc) != "Gravação cancelada.":
            _avisar("Não gravei o vídeo", str(exc))
        raise
    finally:
        _loop_glib = None
        if pipe is not None and Gst is not None:
            pipe.set_state(Gst.State.NULL)
        if raw_fd is not None:
            try:
                os.close(raw_fd)
            except OSError:
                pass
        if ffmpeg is not None and ffmpeg.poll() is None:
            ffmpeg.terminate()
            _fechar_ffmpeg(ffmpeg, 3)
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass
        if sessao_portal:
            _fechar_sessao(*sessao_portal)
        if canal_parada is not None:
            os.close(canal_parada)
        if aviso is not None and aviso.poll() is None:
            aviso.terminate()
        for sobra in ([parcial] if parcial is not None else []) + apoio:
            sobra.unlink(missing_ok=True)
        _atalho_esc(False)
        _soltar_marca()
        with _trava:
            _estado["gravando"] = False


def comecar(modo: str, ponteiro: bool, microfone: bool, rect, aplicativos: bool = False,
            com_webcam: bool | None = None) -> None:
    if modo not in ("regiao", "janela", "tela", "webcam"):
        raise RuntimeError("Escolha tela, janela, região ou webcam.")
    _garantir_sinal()

    def trabalho():
        try:
            iniciar(modo, ponteiro, microfone, rect, aplicativos, com_webcam)
        except Exception as erro:
            # iniciar() já avisa; isto cobre o que falha antes de ela começar, para não ficar "gravando" para sempre
            with _trava:
                if _estado["gravando"]:
                    _estado.update(gravando=False, erro=str(erro) or "A gravação falhou.")

    with _trava:
        if _estado["gravando"]:
            raise RuntimeError("Já existe uma gravação em andamento.")
        _estado.update(gravando=True, desde=time.monotonic(), erro="", arquivo="", codificador="")
    threading.Thread(target=trabalho, daemon=True).start()


def parar() -> dict:
    pedir_parada()
    for _ in range(80):
        if not estado()["gravando"]:
            break
        time.sleep(0.1)
    return estado()
