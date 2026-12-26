"""Linha de comando no espírito do Spectacle, para atalhos do sistema.

Sem interface: grava o arquivo e sai. Com interface: abre o Gurim Captura já com a foto.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

from . import config, imagem, nucleo


def _parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="gurim-captura", description="Captura a tela em foto ou vídeo.")
    modo = ap.add_mutually_exclusive_group()
    modo.add_argument("-f", "--fullscreen", action="store_true", help="todas as telas")
    modo.add_argument("-m", "--current", action="store_true", help="tela atual")
    modo.add_argument("-a", "--activewindow", action="store_true", help="janela ativa")
    modo.add_argument("-u", "--windowundercursor", action="store_true", help="janela sob o cursor")
    modo.add_argument("-t", "--transientonly", action="store_true", help="janela sob o cursor, sem esperar menu")
    modo.add_argument("-r", "--region", action="store_true", help="captura uma região retangular")
    ap.add_argument("--na-tela", action="store_true", help="abre a tela de seleção")
    modo.add_argument("--texto", action="store_true", help="marca uma área e copia o texto dela")
    modo.add_argument("-l", "--launchonly", action="store_true", help="só abre")
    ap.add_argument("-R", "--record", choices=("region", "screen", "window", "webcam"), help="grava vídeo")
    ap.add_argument("-b", "--background", action="store_true", help="salva e sai, sem abrir a janela")
    ap.add_argument("-o", "--output", help="arquivo de saída no modo sem janela")
    ap.add_argument("-d", "--delay", type=int, default=0, help="atraso em milissegundos")
    ap.add_argument("-p", "--pointer", action="store_true", help="inclui o ponteiro")
    ap.add_argument("-e", "--no-decoration", action="store_true", help="sem barra e bordas")
    ap.add_argument("-S", "--no-shadow", action="store_true", help="sem sombra da janela")
    ap.add_argument("-w", "--onclick", action="store_true", help="espera um clique")
    ap.add_argument("-c", "--copy-image", action="store_true", help="copia a imagem")
    ap.add_argument("-C", "--copy-path", action="store_true", help="copia o caminho do arquivo")
    ap.add_argument("-E", "--edit-existing", help="abre uma imagem que já existe")
    ap.add_argument("-n", "--nonotify", action="store_true")
    ap.add_argument("--configurar", action="store_true", help="abre as configurações")
    ap.add_argument("--parar", action="store_true", help="para a gravação em andamento")
    ap.add_argument("--assumir-atalhos", action="store_true",
                    help="sem o Spectacle, a Captura fica com Print e os atalhos de captura (uma vez)")
    ap.add_argument("--simular", action="store_true", help="com --assumir-atalhos: só mostra o que faria")
    ap.add_argument("--forcar", action="store_true", help="com --assumir-atalhos: faz de novo")
    return ap


def modo_de(args: argparse.Namespace) -> str | None:
    if args.region:
        return "regiao"
    if args.activewindow:
        return "janela"
    if args.windowundercursor or args.transientonly:
        return "cursor"
    if args.current:
        return "tela"
    if args.fullscreen:
        return "todas"
    return None


def fotografar_cli(args: argparse.Namespace):
    modo = modo_de(args) or "tela"
    return nucleo.fotografar(
        modo,
        args.pointer,
        not args.no_decoration,
        not args.no_shadow,
        max(0, args.delay),
        args.onclick,
    )


def _notificar(titulo: str, corpo: str, silencioso: bool) -> None:
    if not silencioso:
        subprocess.run(["notify-send", "-a", "Gurim Captura", titulo, corpo], check=False)


def interpretar_escolha(texto: str) -> dict[str, bool] | None:
    """A pergunta devolve app, mic, mouse e cam. Cancelar não devolve nada."""
    partes = dict(parte.split("=", 1) for parte in texto.split() if "=" in parte)
    if not {"app", "mic", "mouse"} <= partes.keys():
        return None
    return {"aplicativos": partes["app"] == "1", "microfone": partes["mic"] == "1",
            "ponteiro": partes["mouse"] == "1", "webcam": partes.get("cam") == "1"}


def _perguntar_audio(modo: str = "tela") -> dict[str, bool] | None:
    proc = subprocess.run(
        [sys.executable, "-m", "servidor.pergunta_audio", modo],
        cwd=config.RAIZ,
        capture_output=True,
        text=True,
    )
    linhas = [linha.strip() for linha in (proc.stdout or "").splitlines() if linha.strip()]
    escolha = interpretar_escolha(linhas[-1] if linhas else "cancel")
    if proc.returncode != 0 or escolha is None:
        return None
    try:
        from .ajustes import gravar

        # na gravação só da webcam, mouse e "webcam no canto" não foram perguntados
        gravar({chave: valor for chave, valor in escolha.items()
                if modo != "webcam" or chave not in ("ponteiro", "webcam")})
    except Exception:
        pass
    return escolha


def _esperar_gravacao(modo: str, ponteiro: bool, rect, silencioso: bool) -> int:
    from . import gravacao

    escolha = _perguntar_audio(modo)
    if escolha is None:
        return 0
    gravacao.comecar(modo, escolha["ponteiro"], escolha["microfone"], rect, escolha["aplicativos"],
                     escolha["webcam"])
    print("Gravando. Esc ou Print Screen para parar.")
    while gravacao.estado()["gravando"]:
        time.sleep(0.4)
    est = gravacao.estado()
    if est["erro"]:
        print(est["erro"], file=sys.stderr)
        return 1
    print(est["arquivo"])
    return 0


def _concluir_foto(im, verbo: str, args: argparse.Namespace) -> int:
    """Abre o editor e só então copia, salva ou exporta a foto anotada."""
    from PIL import Image

    with tempfile.NamedTemporaryFile(prefix="gurim-anotar-", suffix=".png", delete=False) as bruto:
        caminho = Path(bruto.name)
    try:
        im.convert("RGBA").save(caminho, "PNG")
        proc = subprocess.run(
            [sys.executable, "-m", "servidor.anotar", str(caminho), verbo],
            cwd=config.RAIZ,
            capture_output=True,
            text=True,
        )
        linhas = [linha.strip() for linha in (proc.stdout or "").splitlines() if linha.strip()]
        acao = linhas[-1] if linhas else "cancel"
        if acao == "nova":
            return _na_tela(args)
        if proc.returncode != 0 or acao == "cancel":
            return 0
        editada = Image.open(caminho).convert("RGBA")
        editada.load()
    finally:
        caminho.unlink(missing_ok=True)
    return _entregar(editada, acao, args)


def _formato_da_foto() -> tuple[str, int]:
    try:
        from .ajustes import ler

        pref = ler()
        return pref["formato"], pref["qualidade"]
    except Exception:
        return "png", 90


def _entregar(editada, acao: str, args: argparse.Namespace) -> int:
    """Copia, salva, compartilha, imprime ou exporta a foto já pronta (marcada na tela ou no editor)."""
    if acao == "copiar":
        subprocess.run(["wl-copy", "-t", "image/png"], input=imagem.png_de_imagem(editada), check=False)
        _notificar("Imagem copiada", "A captura está na área de transferência.", args.nonotify)
        return 0
    formato, qualidade = _formato_da_foto()
    from . import rotas  # tardio: evita carregar o FastAPI em toda chamada

    destino = rotas.salvar_direto(editada, formato, qualidade)
    janelas = {"exportar": ["servidor.exportar"], "compartilhar": ["servidor.compartilhar"],
               "imprimir": ["servidor.compartilhar", "--imprimir"]}
    if acao in janelas:
        subprocess.Popen(
            [sys.executable, "-m", *janelas[acao], str(destino)],
            cwd=config.RAIZ,
            start_new_session=True,
        )
    else:
        _notificar("Captura salva", destino.name, args.nonotify)
    print(destino)
    return 0


def linha_da_faixa(linha: str, ponteiro: bool) -> tuple[list[str], bool]:
    """A faixa devolve a ação. mouse=1 ou mouse=0, se vierem, vencem o ajuste salvo."""
    partes = linha.split()
    if "mouse=1" in partes:
        ponteiro = True
    elif "mouse=0" in partes:
        ponteiro = False
    return [parte for parte in partes if not parte.startswith("mouse=")], ponteiro


def separar_extras(partes: list[str]) -> tuple[list[str], dict[str, str]]:
    """Tira da linha os pedaços nome=valor (marcas=1, atraso=5) que a tela de seleção acrescenta."""
    extras = {}
    resto = []
    for parte in partes:
        nome, igual, valor = parte.partition("=")
        if igual and nome in ("marcas", "atraso"):
            extras[nome] = valor
        else:
            resto.append(parte)
    return resto, extras


def _copiar_texto(im) -> int:
    """Lê a área marcada, copia o texto e mostra o que foi lido."""
    with tempfile.NamedTemporaryFile(prefix="gurim-texto-", suffix=".png", delete=False) as bruto:
        caminho = Path(bruto.name)
    try:
        im.convert("RGBA").save(caminho, "PNG", compress_level=1)
        return subprocess.run([sys.executable, "-m", "servidor.texto_ui", str(caminho)], cwd=config.RAIZ).returncode
    finally:
        caminho.unlink(missing_ok=True)


def _na_tela(args: argparse.Namespace) -> int:
    """A tela de seleção escolhe a função e se a foto é copiada ou salva."""
    proc = subprocess.run(
        [sys.executable, "-m", "servidor.regiao", "escolha", *(["texto"] if args.texto else [])],
        cwd=config.RAIZ,
        capture_output=True,
        text=True,
        timeout=300,
    )
    linhas = [linha.strip() for linha in (proc.stdout or "").splitlines() if linha.strip()]
    linha = linhas[-1] if linhas else ""
    if proc.returncode != 0 or not linha or linha == "cancel":
        return 0
    nucleo.esperar_veu_sumir()  # a barra e a borda da seleção não podem sair na foto nem no vídeo
    partes, ponteiro = linha_da_faixa(linha, args.pointer)
    partes, extras = separar_extras(partes)
    if extras.get("atraso", "").isdigit():
        args.delay = int(extras["atraso"]) * 1000
    if args.delay:
        time.sleep(args.delay / 1000)
    args.pointer = ponteiro
    verbo = partes[0]
    if verbo == "gravar":
        tipo = partes[1]
        if tipo == "area":
            rect = tuple(int(n) for n in partes[2:6])
            return _esperar_gravacao("regiao", ponteiro, rect, args.nonotify)
        modo = tipo if tipo in ("janela", "webcam") else "tela"
        return _esperar_gravacao(modo, ponteiro, None, args.nonotify)
    tipo = partes[1]
    if tipo == "janela":
        im = nucleo.fotografar("janela", ponteiro, not args.no_decoration, not args.no_shadow, 0, False)
    elif tipo == "cursor":
        im = nucleo.fotografar("cursor", ponteiro, not args.no_decoration, not args.no_shadow, 0, False)
    else:
        area = tuple(int(n) for n in partes[2:6])
        im = nucleo.capturar_kwin("area", ponteiro, not args.no_decoration, not args.no_shadow, area, None)
        if extras.get("marcas") == "1" and area[2] > 0:
            from . import marcas

            im = marcas.aplicar_marcas(im, marcas.ler(), (area[0], area[1]), im.width / area[2])
    # O que foi marcado na tela já está na foto: copiar, salvar e exportar saem direto, como no Spectacle.
    # Editar e Salvar como passam pelo editor.
    if verbo == "texto":
        return _copiar_texto(im)
    if verbo in ("copiar", "salvar", "exportar", "compartilhar", "imprimir"):
        return _entregar(im, verbo, args)
    return _concluir_foto(im, "salvar_como" if verbo == "salvar_como" else "salvar", args)


def _aplicar_ajustes(args: argparse.Namespace, argv: list[str] | None) -> None:
    """A configuração da janela vale quando o atalho não pediu o contrário."""
    try:
        from .ajustes import ler

        pref = ler()
    except Exception:
        return
    texto = argv if argv is not None else sys.argv[1:]
    if "-p" not in texto and "--pointer" not in texto:
        args.pointer = bool(pref["ponteiro"])
    if "-e" not in texto and "--no-decoration" not in texto:
        args.no_decoration = not bool(pref["decoracao"])
    if "-S" not in texto and "--no-shadow" not in texto:
        args.no_shadow = not bool(pref["sombra"])
    if "-d" not in texto and "--delay" not in texto:
        args.delay = int(pref["atraso_s"]) * 1000


def executar(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.assumir_atalhos:
        from . import atalhos_kde

        print(atalhos_kde.assumir(simular=args.simular, forcar=args.forcar))
        return 0
    config.carregar_env()
    # Chamadas pela faixa/atalho não iniciam o FastAPI, então não passam pela
    # migração feita em criar_app(). Prepare o banco antes de ler preferências
    # ou tokens do portal; sem isso a primeira gravação falha em config.
    from . import db

    db.migrar()
    _aplicar_ajustes(args, argv)
    if args.configurar:
        from .ajustes_ui import main as configurar

        return configurar([])
    from . import gravacao

    gravacao._garantir_sinal()
    if args.parar:
        gravacao.pedir_parada()
        gravacao._atalho_esc(False)
        return 0
    if gravacao.em_andamento():
        gravacao.pedir_parada()
        return 0
    if args.edit_existing:
        from PIL import Image

        im = Image.open(args.edit_existing).convert("RGBA")
        ident = nucleo.guardar(im)
        abrir_interface(ident)
        return 0
    if args.na_tela or args.texto or (modo_de(args) is None and not args.background and not args.launchonly and not args.record):
        return _na_tela(args)
    if args.record:
        mapa = {"region": "regiao", "screen": "tela", "window": "janela", "webcam": "webcam"}
        rect = nucleo.escolher_area() if args.record == "region" else None
        return _esperar_gravacao(mapa[args.record], args.pointer, rect, args.nonotify)
    if args.launchonly:
        abrir_interface(None)
        return 0
    im = fotografar_cli(args)
    if args.background or args.output or args.copy_path:
        formato, qualidade = _formato_da_foto()
        if args.output:
            destino = Path(args.output)
            destino.parent.mkdir(parents=True, exist_ok=True)
            try:
                formato = imagem.formato_da_extensao(destino.suffix)
                imagem.salvar_imagem(im, destino, formato, qualidade)
            except (OSError, RuntimeError, ValueError) as exc:
                print(exc, file=sys.stderr)
                return 1
        else:
            from . import rotas  # tardio: evita carregar o FastAPI em toda chamada

            destino = rotas.salvar_direto(im, formato, qualidade)
        if args.copy_image:
            subprocess.run(["wl-copy", "-t", "image/png"], input=imagem.png_de_imagem(im), check=False)
        if args.copy_path:
            subprocess.run(["wl-copy"], input=str(destino).encode(), check=False)
        _notificar("Captura salva", destino.name, args.nonotify)
        print(destino)
        return 0
    verbo = "copiar" if args.copy_image else "salvar"
    return _concluir_foto(im, verbo, args)


def _citar_exec(texto: str) -> str:
    if any(caractere.isspace() for caractere in texto) or '"' in texto:
        return '"' + texto.replace("\\", "\\\\").replace('"', '\\"') + '"'
    return texto


def comando_menu() -> str:
    """Comando que o menu deve chamar. O pacote .deb define GURIM_CAPTURA_BIN."""
    pedido = os.environ.get("GURIM_CAPTURA_BIN", "").strip()
    if pedido:
        return _citar_exec(pedido)
    script = Path(sys.argv[0])
    if not script.is_absolute():
        script = Path.cwd() / script
    return _citar_exec(sys.executable) + " " + _citar_exec(str(script))


def instalar_menu() -> None:
    nucleo.garantir_motor()
    if nucleo.instalado() or nucleo.pacote_no_sistema():
        return  # o pacote já traz o atalho e o ícone em /usr/share (um em ~/.local passaria na frente dele)
    destino = Path.home() / ".local/share/applications/io.github.gurim.Captura.desktop"
    destino.parent.mkdir(parents=True, exist_ok=True)
    texto = (config.RAIZ / "io.github.gurim.Captura.desktop").read_text(encoding="utf-8")
    texto = texto.replace("@EXEC@", comando_menu())
    if not destino.exists() or destino.read_text(encoding="utf-8") != texto:
        destino.write_text(texto, encoding="utf-8")
    icone = Path.home() / ".local/share/icons/hicolor/scalable/apps/gurim-captura.svg"
    icone.parent.mkdir(parents=True, exist_ok=True)
    icone.write_bytes((config.RAIZ / "assets/img/gurim-captura.svg").read_bytes())


def porta() -> int:
    config.carregar_env()
    return int(config.get("PORTA", "8765"))


def no_ar() -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{porta()}/api/saude", timeout=0.4) as resp:
            return resp.status == 200
    except (urllib.error.URLError, TimeoutError, OSError):
        return False


def abrir_interface(quadro: str | None) -> None:
    if not no_ar():
        subprocess.Popen(
            [sys.executable, str(config.RAIZ / "iniciar_servidor.py")],
            cwd=config.RAIZ,
            start_new_session=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        for _ in range(50):
            if no_ar():
                break
            time.sleep(0.1)
    url = f"http://127.0.0.1:{porta()}/"
    if quadro:
        url += f"?quadro={quadro}"
    # Numa janela do Gurim, como os outros apps (servidor/janela.py). Sem WebKit, o navegador.
    try:
        import gi

        gi.require_version("WebKit2", "4.1")
    except (ImportError, ValueError):
        webbrowser.open(url)
        return
    subprocess.Popen(
        [sys.executable, "-m", "servidor.janela", url],
        cwd=config.RAIZ,
        start_new_session=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
