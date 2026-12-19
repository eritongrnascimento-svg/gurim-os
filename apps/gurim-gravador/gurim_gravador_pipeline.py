"""Gravação em MKV e cópia das faixas H.264/AAC para MP4."""
from gurim_gravador_codificadores import Gst, executar_ate_eos


def montar_gravacao(video, audio, codificador, fps, destino):
    pipeline = Gst.parse_launch(
        "matroskamux name=mkv ! filesink name=saida "
        f"{video} ! {codificador.cadeia(fps)} ! h264parse ! queue ! mkv.video_0 "
        f"{audio} ! audioconvert ! audioresample ! avenc_aac ! aacparse ! queue ! mkv.audio_0"
    )
    pipeline.get_by_name("saida").set_property("location", str(destino))
    return pipeline


def remuxar_mp4(origem, destino):
    if destino.exists():
        raise FileExistsError(destino)
    pipeline = Gst.parse_launch(
        "filesrc name=entrada ! matroskademux name=mkv "
        "mp4mux name=mp4 ! filesink name=saida "
        "mkv.video_0 ! queue ! h264parse ! h264timestamper ! mp4.video_0 "
        "mkv.audio_0 ! queue ! aacparse ! mp4.audio_0"
    )
    pipeline.get_by_name("entrada").set_property("location", str(origem))
    temporario = destino.with_suffix(".mp4.part")
    with temporario.open("xb"):
        pass
    try:
        pipeline.get_by_name("saida").set_property("location", str(temporario))
        executar_ate_eos(pipeline, segundos=120)
        if destino.exists():
            raise FileExistsError(destino)
        temporario.rename(destino)
    finally:
        temporario.unlink(missing_ok=True)
