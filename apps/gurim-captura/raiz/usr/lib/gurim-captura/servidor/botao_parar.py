"""Ícone na bandeja enquanto o vídeo grava.

Não desenha nada na tela, para não entrar no vídeo. Esc e Print Screen
param a gravação por fora. Este processo só mostra o estado.
"""
from __future__ import annotations

import os
import signal
import sys

import dbus
import dbus.service
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib

_IFACE = "org.kde.StatusNotifierItem"
_CAMINHO = "/StatusNotifierItem"
_DICA = "Gravando. Esc ou Print Screen para parar."


class _Bandeja(dbus.service.Object):
    def __init__(self, bus: dbus.SessionBus) -> None:
        nome = dbus.service.BusName(f"org.kde.StatusNotifierItem-{os.getpid()}-1", bus)
        super().__init__(nome, _CAMINHO)
        self._bus = bus

    def _propriedades(self) -> dict:
        dica = dbus.Struct(
            (
                dbus.String("media-record"),
                dbus.Array([], signature="(iiay)"),
                dbus.String("Gurim Captura"),
                dbus.String(_DICA),
            ),
            signature="sa(iiay)ss",
        )
        vazio = dbus.Array([], signature="(iiay)")
        return {
            "Category": dbus.String("ApplicationStatus"),
            "Id": dbus.String("gurim-captura"),
            "Title": dbus.String("Gurim Captura"),
            "Status": dbus.String("Active"),
            "WindowId": dbus.Int32(0),
            "IconName": dbus.String("media-record"),
            "IconPixmap": vazio,
            "OverlayIconName": dbus.String("gurim-captura"),
            "OverlayIconPixmap": vazio,
            "AttentionIconName": dbus.String("media-record"),
            "AttentionIconPixmap": vazio,
            "AttentionMovieName": dbus.String(""),
            "ToolTip": dica,
            "ItemIsMenu": dbus.Boolean(False),
            "Menu": dbus.ObjectPath("/"),
            "IconThemePath": dbus.String(""),
        }

    @dbus.service.method("org.freedesktop.DBus.Properties", in_signature="ss", out_signature="v")
    def Get(self, _interface: str, prop: str):
        return self._propriedades()[prop]

    @dbus.service.method("org.freedesktop.DBus.Properties", in_signature="s", out_signature="a{sv}")
    def GetAll(self, _interface: str):
        return self._propriedades()

    @dbus.service.method("org.freedesktop.DBus.Properties", in_signature="ssv", out_signature="")
    def Set(self, _interface: str, _prop: str, _value) -> None:
        return None

    @dbus.service.method(_IFACE, in_signature="ii", out_signature="")
    def Activate(self, _x: int, _y: int) -> None:
        return None

    @dbus.service.method(_IFACE, in_signature="ii", out_signature="")
    def SecondaryActivate(self, _x: int, _y: int) -> None:
        return None

    @dbus.service.method(_IFACE, in_signature="ii", out_signature="")
    def ContextMenu(self, _x: int, _y: int) -> None:
        return None

    @dbus.service.method(_IFACE, in_signature="is", out_signature="")
    def Scroll(self, _delta: int, _orientacao: str) -> None:
        return None

    def registrar(self) -> None:
        watcher = dbus.Interface(
            self._bus.get_object("org.kde.StatusNotifierWatcher", "/StatusNotifierWatcher"),
            "org.kde.StatusNotifierWatcher",
        )
        watcher.RegisterStatusNotifierItem(self._bus.get_unique_name())


def main() -> int:
    DBusGMainLoop(set_as_default=True)
    loop = GLib.MainLoop()

    def sair(*_args) -> None:
        GLib.idle_add(loop.quit)

    signal.signal(signal.SIGTERM, sair)
    signal.signal(signal.SIGINT, sair)
    bus = dbus.SessionBus()
    item = _Bandeja(bus)
    item.registrar()
    loop.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
