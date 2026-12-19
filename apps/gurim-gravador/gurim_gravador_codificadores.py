"""Sondagem de codificadores H.264 com quadros sintéticos."""
from dataclasses import dataclass

import gi

gi.require_version("Gst", "1.0")
from gi.repository import GLib, Gst


@dataclass(frozen=True)
class Codificador:
    elemento: str
    gop: str
    ajuste: str = ""

    def cadeia(self, fps):
        return f"{self.elemento} {self.gop}={2 * fps} {self.ajuste}".strip()


CODIFICADORES = (
    Codificador("nvh264enc", "gop-size"),
    Codificador("vah264enc", "key-int-max"),
    Codificador("vaapih264enc", "keyframe-period"),
    Codificador("x264enc", "key-int-max", "speed-preset=veryfast"),
)

VIDEO_TESTE = "video/x-raw,format=NV12,width=640,height=360,framerate=30/1"


def executar_ate_eos(pipeline, segundos=15):
    try:
        resultado = pipeline.set_state(Gst.State.PLAYING)
        espera = 1 if resultado == Gst.StateChangeReturn.FAILURE else segundos
        mensagem = pipeline.get_bus().timed_pop_filtered(
            espera * Gst.SECOND, Gst.MessageType.EOS | Gst.MessageType.ERROR
        )
        if mensagem is None:
            raise RuntimeError("O pipeline excedeu o tempo previsto.")
        if mensagem.type == Gst.MessageType.ERROR:
            erro, detalhe = mensagem.parse_error()
            raise RuntimeError(f"{erro.message} ({detalhe or mensagem.src.get_name()})")
    finally:
        pipeline.set_state(Gst.State.NULL)


def testar_codificador(codificador):
    if Gst.ElementFactory.find(codificador.elemento) is None:
        return "plugin indisponível"
    try:
        executar_ate_eos(Gst.parse_launch(
            f"videotestsrc num-buffers=30 ! {VIDEO_TESTE} ! "
            f"{codificador.cadeia(30)} ! h264parse ! fakesink"
        ), segundos=5)
    except (GLib.Error, RuntimeError) as erro:
        return str(erro)
    return None
