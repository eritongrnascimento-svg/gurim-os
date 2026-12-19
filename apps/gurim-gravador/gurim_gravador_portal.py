"""Uma sessão ScreenCast do portal KDE, com descritor PipeWire próprio."""
import os
from uuid import uuid4

from gi.repository import Gio, GLib

NOME = "org.freedesktop.portal.Desktop"
OBJETO = "/org/freedesktop/portal/desktop"
SCREENCAST = "org.freedesktop.portal.ScreenCast"
REQUEST = "org.freedesktop.portal.Request"
SESSION = "org.freedesktop.portal.Session"


class Captura:
    def __init__(self, pronta, erro, encerrada):
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self.pronta = pronta
        self.erro = erro
        self.encerrada = encerrada
        self.sessao = None
        self.pedido = None
        self.sinal = None
        self.sinal_sessao = None
        self.fd = None

    def abrir(self):
        self._pedir("CreateSession", "(a{sv})", (), {
            "session_handle_token": GLib.Variant("s", "gurim_" + uuid4().hex),
        }, self._criada)

    def _pedir(self, metodo, assinatura, args, opcoes, resposta):
        token = "gurim_" + uuid4().hex
        opcoes["handle_token"] = GLib.Variant("s", token)
        remetente = self.bus.get_unique_name()[1:].replace(".", "_")
        self.pedido = f"{OBJETO}/request/{remetente}/{token}"

        def recebido(_bus, _sender, _path, _interface, _signal, parametros):
            self.bus.signal_unsubscribe(self.sinal)
            self.sinal = self.pedido = None
            codigo, resultado = parametros.unpack()
            if codigo:
                self._falhou("Seleção cancelada." if codigo == 1 else "O portal recusou a captura.")
                return
            resposta(resultado)

        def chamada(bus, resultado):
            try:
                bus.call_finish(resultado)
            except GLib.Error as falha:
                self._falhou(falha.message)

        self.sinal = self.bus.signal_subscribe(
            NOME, REQUEST, "Response", self.pedido, None, Gio.DBusSignalFlags.NONE, recebido,
        )
        self.bus.call(NOME, OBJETO, SCREENCAST, metodo, GLib.Variant(assinatura, (*args, opcoes)),
                      GLib.VariantType.new("(o)"), Gio.DBusCallFlags.NONE, -1, None, chamada)

    def _criada(self, resultado):
        self.sessao = resultado["session_handle"]
        self.sinal_sessao = self.bus.signal_subscribe(
            NOME, SESSION, "Closed", self.sessao, None, Gio.DBusSignalFlags.NONE, self._fechada,
        )
        self._pedir("SelectSources", "(oa{sv})", (self.sessao,), {
            "types": GLib.Variant("u", 3),
            "cursor_mode": GLib.Variant("u", 2),
        }, self._selecionada)

    def _selecionada(self, _resultado):
        self._pedir("Start", "(osa{sv})", (self.sessao, ""), {}, self._iniciada)

    def _iniciada(self, resultado):
        streams = resultado.get("streams", ())
        if not streams:
            self._falhou("O portal não retornou uma fonte de vídeo.")
            return
        capturada = self.sessao

        def aberto(bus, resultado):
            try:
                resposta, descritores = bus.call_with_unix_fd_list_finish(resultado)
                fd = descritores.get(resposta.unpack()[0])
            except GLib.Error as falha:
                self._falhou(falha.message)
                return
            if self.sessao != capturada:
                os.close(fd)
                return
            self.fd = fd
            self.pronta(fd, streams[0][0])

        self.bus.call_with_unix_fd_list(
            NOME, OBJETO, SCREENCAST, "OpenPipeWireRemote",
            GLib.Variant("(oa{sv})", (self.sessao, {})), GLib.VariantType.new("(h)"),
            Gio.DBusCallFlags.NONE, -1, None, None, aberto,
        )

    def _falhou(self, mensagem):
        self.fechar()
        self.erro(mensagem)

    def _fechada(self, *_args):
        self.encerrada()

    def fechar(self):
        for sinal in (self.sinal, self.sinal_sessao):
            if sinal is not None:
                self.bus.signal_unsubscribe(sinal)
        for caminho, interface in ((self.pedido, REQUEST), (self.sessao, SESSION)):
            if caminho:
                self.bus.call(NOME, caminho, interface, "Close", None, None,
                              Gio.DBusCallFlags.NONE, -1, None, None)
        self.sinal = self.sinal_sessao = self.pedido = self.sessao = None
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None
