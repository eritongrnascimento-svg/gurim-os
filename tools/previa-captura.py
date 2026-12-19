#!/usr/bin/env python3
"""Fotografa a tela do KWin virtual pelo D-Bus (org.kde.KWin.ScreenShot2) e grava em PNG."""
import os, sys, threading
import dbus
from PIL import Image

saida = sys.argv[1]
bus = dbus.SessionBus()
kwin = bus.get_object("org.kde.KWin", "/org/kde/KWin/ScreenShot2")
ler, escrever = os.pipe()
dados = bytearray()
def ler_tudo():
    with os.fdopen(ler, "rb") as f:
        while True:
            b = f.read(1 << 20)
            if not b:
                break
            dados.extend(b)
t = threading.Thread(target=ler_tudo); t.start()
meta = kwin.CaptureWorkspace({"include-cursor": False, "native-resolution": True},
                             dbus.types.UnixFd(escrever),
                             dbus_interface="org.kde.KWin.ScreenShot2")
os.close(escrever)
t.join()
w, h, stride = int(meta["width"]), int(meta["height"]), int(meta["stride"])
# QImage::Format_ARGB32 / RGB32 / ARGB32_Premultiplied: BGRA na memória
img = Image.frombuffer("RGBA", (w, h), bytes(dados), "raw", "BGRA", stride, 1).convert("RGB")
img.save(saida)
print("salvo", saida, w, h, "formato", int(meta.get("format", -1)))
