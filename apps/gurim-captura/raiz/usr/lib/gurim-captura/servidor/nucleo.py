"""Tira a foto: seletor de região, atraso, KWin e, se faltar autorização, o portal."""
from __future__ import annotations

import json
import os
import secrets
import shutil
import subprocess
import sys
import time
from pathlib import Path

from PIL import Image

from . import config, imagem

MODOS = {
    "regiao": "area",
    "janela": "janela",
    "cursor": "interativa-janela",
    "tela": "tela",
    "todas": "workspace",
}


def instalado() -> bool:
    """Instalado pelo pacote (em /usr): binário e atalhos são do sistema, do root, e nada vai para a pasta pessoal."""
    return str(config.RAIZ).startswith("/usr/")


MOTOR_DO_SISTEMA = Path("/usr/lib/gurim-captura/bin/gurim-captura-kwin")
DESKTOP_DO_SISTEMA = Path("/usr/share/applications/io.github.gurim.Captura.KWin.desktop")


def pacote_no_sistema() -> bool:
    """O pacote está instalado. Rodando do código-fonte, usa o motor dele: um .desktop com o mesmo nome em
    ~/.local passaria na frente do pacote e o KWin negaria a captura ao motor do sistema ("unauthorized")."""
    return MOTOR_DO_SISTEMA.is_file() and DESKTOP_DO_SISTEMA.is_file()


def motor() -> Path:
    """Binário cujo caminho é o Exec= do .desktop autorizado pelo KWin."""
    if instalado():
        return config.RAIZ / "bin" / "gurim-captura-kwin"
    if pacote_no_sistema():
        return MOTOR_DO_SISTEMA
    return Path.home() / ".local/lib/gurim-captura/gurim-captura-kwin"


def garantir_motor() -> Path:
    dest = motor()
    if instalado() or pacote_no_sistema():
        # /usr/share/applications/io.github.gurim.Captura.KWin.desktop (do pacote) autoriza este binário
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    src = config.RAIZ / "bin" / "gurim-captura-kwin.c"
    pronto = config.RAIZ / "bin" / "gurim-captura-kwin"
    if not dest.exists() or src.stat().st_mtime > dest.stat().st_mtime:
        if pronto.is_file() and pronto.stat().st_mtime >= src.stat().st_mtime:
            shutil.copy2(pronto, dest)
            dest.chmod(0o755)
        else:
            subprocess.run(
                ["gcc", "-O2", "-Wall", "-o", str(dest), str(src), "-ldl"],
                check=True,
            )
    desktop = Path.home() / ".local/share/applications/io.github.gurim.Captura.KWin.desktop"
    desktop.parent.mkdir(parents=True, exist_ok=True)
    texto = (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=Gurim Captura Motor\n"
        "Comment=Autoriza a captura de tela do Gurim Captura no KWin\n"
        f"Exec={dest}\n"
        "NoDisplay=true\n"
        "Terminal=false\n"
        "X-KDE-DBUS-Restricted-Interfaces=org.kde.KWin.ScreenShot2\n"
    )
    if not desktop.exists() or desktop.read_text(encoding="utf-8") != texto:
        desktop.write_text(texto, encoding="utf-8")
        subprocess.run(["kbuildsycoca6", "--noincremental"], check=False, capture_output=True)
    return dest


def _chamar(args: list[str], espera: int) -> tuple[int, dict, Path]:
    bruto = Path(config.dados()) / "bruto.raw"
    cmd = [str(garantir_motor()), *args, "--raw", str(bruto)]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=espera)
        if proc.returncode == 2:
            raise RuntimeError("Captura cancelada.")
        if proc.returncode != 0:
            detalhe = (proc.stderr or proc.stdout or "falha na captura").strip().splitlines()[-1]
            raise RuntimeError(detalhe)
        meta = json.loads(proc.stdout.strip().splitlines()[-1])
    except BaseException:
        bruto.unlink(missing_ok=True)  # não deixa captura parcial em disco
        raise
    return proc.returncode, meta, bruto


def janela_sob_cursor() -> str:
    import dbus

    bus = dbus.SessionBus()
    kwin = dbus.Interface(bus.get_object("org.kde.KWin", "/KWin"), "org.kde.KWin")
    info = kwin.queryWindowInfo()
    uuid = str(info.get("uuid") or "")
    if not uuid:
        raise RuntimeError("Não há uma janela sob o cursor.")
    return uuid


def capturar_kwin(modo: str, cursor: bool, decoracao: bool, sombra: bool,
                  area: tuple[int, int, int, int] | None = None,
                  janela_id: str | None = None) -> Image.Image:
    flags = ["--cursor", "1" if cursor else "0", "--decoracao", "1" if decoracao else "0",
             "--sombra", "1" if sombra else "0"]
    if modo == "area":
        if not area:
            raise RuntimeError("Marque uma área da tela.")
        x, y, w, h = area
        args = ["area", str(x), str(y), str(w), str(h), *flags]
        espera = 30
    elif modo == "janela-id":
        if not janela_id:
            raise RuntimeError("Não há uma janela sob o cursor.")
        args = ["janela-id", janela_id, *flags]
        espera = 30
    else:
        args = [modo, *flags]
        espera = 300 if modo.startswith("interativa") else 30
    _rc, meta, bruto = _chamar(args, espera)
    try:
        dados = bruto.read_bytes()
    finally:
        bruto.unlink(missing_ok=True)
    return imagem.raw_para_imagem(dados, int(meta["width"]), int(meta["height"]),
                                  int(meta["stride"]), int(meta["format"]))


def escolher_area() -> tuple[int, int, int, int]:
    proc = subprocess.run([sys.executable, "-m", "servidor.regiao", "retangulo"],
                          cwd=config.RAIZ, capture_output=True, text=True, timeout=300)
    linha = (proc.stdout or "").strip()
    if proc.returncode != 0 or not linha or linha == "cancel":
        raise RuntimeError("Captura cancelada.")
    esperar_veu_sumir()
    x, y, w, h = (int(p) for p in linha.split())
    if w < 2 or h < 2:
        raise RuntimeError("A área ficou pequena demais.")
    return x, y, w, h


def esperar_clique() -> None:
    proc = subprocess.run([sys.executable, "-m", "servidor.regiao", "clique"],
                          cwd=config.RAIZ, capture_output=True, text=True, timeout=300)
    if proc.returncode != 0 or (proc.stdout or "").strip() == "cancel":
        raise RuntimeError("Captura cancelada.")
    esperar_veu_sumir()


def esperar_veu_sumir() -> None:
    """O véu fechou, mas o KWin ainda o apaga com a animação de fechar (barra e borda saíam na foto).
    Espera a animação acabar, na escala de velocidade das animações do Plasma."""
    fator = 1.0
    try:
        import configparser
        cfg = configparser.ConfigParser(interpolation=None, strict=False)
        cfg.read(Path.home() / ".config/kdeglobals", encoding="utf-8")
        fator = float(cfg.get("KDE", "AnimationDurationFactor", fallback="1"))
    except Exception:
        pass
    time.sleep(min(1.5, 0.12 + 0.35 * max(0.0, fator)))


def fotografar(modo: str, cursor: bool, decoracao: bool, sombra: bool,
               atraso_ms: int, ao_clicar: bool) -> Image.Image:
    if modo not in MODOS:
        raise RuntimeError("Escolha o que capturar.")
    if atraso_ms:
        time.sleep(atraso_ms / 1000)
    area = None
    janela_id = None
    kwin = MODOS[modo]
    if modo == "regiao":
        area = escolher_area()
        kwin = "area"
    elif modo == "cursor" and not ao_clicar:
        janela_id = janela_sob_cursor()
        kwin = "janela-id"
    elif ao_clicar and modo == "tela":
        kwin = "interativa-tela"
    elif ao_clicar and modo == "todas":
        esperar_clique()
    elif ao_clicar and modo in ("janela", "cursor"):
        kwin = "interativa-janela"
    try:
        return capturar_kwin(kwin, cursor, decoracao, sombra, area, janela_id)
    except RuntimeError as exc:
        texto = str(exc).lower()
        if "unauthorized" in texto or "not authorized" in texto or "não autor" in texto:
            return _portal(modo == "regiao" or ao_clicar)
        raise


def _portal(interativo: bool) -> Image.Image:
    """Reservado para quando o KWin recusar o programa. O portal pede confirmação."""
    import dbus
    from dbus.mainloop.glib import DBusGMainLoop
    from gi.repository import GLib

    DBusGMainLoop(set_as_default=True)
    bus = dbus.SessionBus()
    portal = bus.get_object("org.freedesktop.portal.Desktop", "/org/freedesktop/portal/desktop")
    iface = dbus.Interface(portal, "org.freedesktop.portal.Screenshot")
    token = "g" + secrets.token_hex(8)
    recebido: dict = {}
    loop = GLib.MainLoop()

    def resposta(_code, results):
        recebido["code"] = int(_code)
        recebido["uri"] = str(results.get("uri", ""))
        loop.quit()

    caminho = iface.Screenshot("", {"interactive": interativo, "modal": True, "handle_token": token})
    bus.add_signal_receiver(resposta, signal_name="Response", dbus_interface="org.freedesktop.portal.Request",
                            path=str(caminho))
    GLib.timeout_add_seconds(120, lambda: (loop.quit(), False)[1])
    loop.run()
    if recebido.get("code") != 0 or not recebido.get("uri", "").startswith("file://"):
        raise RuntimeError("Captura cancelada.")
    origem = Path(recebido["uri"][7:])
    im = Image.open(origem).convert("RGBA")
    try:
        origem.unlink()
    except OSError:
        pass
    return im


def pasta_quadros() -> Path:
    p = Path(config.dados()) / "quadros"
    p.mkdir(parents=True, exist_ok=True)
    os.chmod(p, 0o700)
    return p


QUADRO_VALIDADE = 24 * 3600  # segundos sem uso até o quadro temporário ser apagado


def limpar_quadros_antigos(preservar: str = "") -> None:
    """Apaga quadros temporários sem uso há mais de QUADRO_VALIDADE."""
    limite = time.time() - QUADRO_VALIDADE
    for arq in pasta_quadros().glob("*.png"):
        if arq.stem == preservar:
            continue
        try:
            if arq.stat().st_mtime < limite:
                arq.unlink()
        except OSError:
            pass


def guardar(im: Image.Image) -> str:
    ident = secrets.token_hex(8)
    destino = pasta_quadros() / f"{ident}.png"
    destino.write_bytes(imagem.png_de_imagem(im))
    os.chmod(destino, 0o600)
    limpar_quadros_antigos(ident)
    return ident


def abrir_quadro(ident: str) -> Image.Image:
    if not ident or len(ident) != 16 or any(c not in "0123456789abcdef" for c in ident):
        raise RuntimeError("Captura não encontrada.")
    caminho = pasta_quadros() / f"{ident}.png"
    if not caminho.is_file():
        raise RuntimeError("Captura não encontrada.")
    try:
        os.utime(caminho)  # quadro em uso não expira
    except OSError:
        pass
    return Image.open(caminho).convert("RGBA")


def substituir(ident: str, dados: bytes) -> None:
    abrir_quadro(ident)
    im = imagem.ler_png_seguro(dados)
    destino = pasta_quadros() / f"{ident}.png"
    destino.write_bytes(imagem.png_de_imagem(im))
    os.chmod(destino, 0o600)
