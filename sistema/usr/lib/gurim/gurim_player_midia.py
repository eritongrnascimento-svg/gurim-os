"""Gurim Player: lê as especificações de um arquivo de mídia e do que está tocando, só com o GStreamer.

`analisar(caminho)` devolve [(título da seção, [(nome, valor)])]. Demora um instante: chamar fora da interface.
"""
import datetime
import os

import gi

gi.require_version("Gst", "1.0")
gi.require_version("GstPbutils", "1.0")
from gi.repository import GLib, Gst, GstPbutils  # noqa: E402

CODECS = {"video/x-h264": "H.264 (AVC)", "video/x-h265": "H.265 (HEVC)", "video/x-av1": "AV1", "video/x-vp9": "VP9", "video/x-vp8": "VP8",
          "video/x-prores": "Apple ProRes", "video/x-dnxhd": "DNxHD / DNxHR", "video/mpeg": "MPEG", "image/jpeg": "JPEG",
          "image/png": "PNG", "audio/x-opus": "Opus", "audio/x-flac": "FLAC", "audio/x-vorbis": "Vorbis", "audio/x-alac": "ALAC",
          "audio/x-ac3": "Dolby Digital (AC-3)", "audio/x-eac3": "Dolby Digital Plus (E-AC-3)", "audio/x-dts": "DTS",
          "audio/x-true-hd": "Dolby TrueHD", "audio/x-raw": "PCM", "audio/x-wavpack": "WavPack"}
CAIXAS = {"video/quicktime": "MP4 / MOV", "video/x-matroska": "Matroska (MKV)", "audio/x-matroska": "Matroska (MKA)", "video/webm": "WebM",
          "audio/webm": "WebM", "video/x-msvideo": "AVI", "video/mpegts": "MPEG-TS", "application/ogg": "Ogg", "audio/ogg": "Ogg", "video/ogg": "Ogg",
          "audio/x-wav": "WAV", "audio/x-m4a": "M4A", "application/x-id3": "MP3", "application/x-apetag": "APE"}
SEM_PERDA = ("audio/x-flac", "audio/x-alac", "audio/x-raw", "audio/x-wavpack", "audio/x-true-hd")
CANAIS = {1: "Mono", 2: "Estéreo", 6: "5.1", 8: "7.1"}
LEGENDAS = {"application/x-subtitle-vtt": "WebVTT", "application/x-ass": "ASS", "application/x-ssa": "SSA", "text/x-raw": "Texto",
            "subpicture/x-pgs": "PGS (imagem)", "subpicture/x-dvd": "DVD (imagem)", "application/x-subtitle": "SRT"}
IDIOMAS = {"pt": "Português", "por": "Português", "en": "Inglês", "eng": "Inglês", "es": "Espanhol", "spa": "Espanhol", "fr": "Francês",
           "fra": "Francês", "fre": "Francês", "de": "Alemão", "deu": "Alemão", "ger": "Alemão", "it": "Italiano", "ita": "Italiano",
           "ja": "Japonês", "jpn": "Japonês", "ko": "Coreano", "kor": "Coreano", "zh": "Chinês", "zho": "Chinês", "chi": "Chinês",
           "ru": "Russo", "rus": "Russo"}


def numero(n, casas=0):
    s = f"{n:,.{casas}f}".replace(",", "\0").replace(".", ",").replace("\0", ".")
    return s.rstrip("0").rstrip(",") if "," in s else s


def tamanho(b):
    for u, d in (("TB", 1e12), ("GB", 1e9), ("MB", 1e6), ("KB", 1e3)):
        if b >= d:
            return f"{numero(b / d, 2 if u in ('TB', 'GB') else 1)} {u}"
    return f"{b} bytes"


def taxa(bps):
    return f"{numero(bps / 1e6, 1)} Mb/s" if bps >= 1e6 else f"{numero(bps / 1e3)} kb/s"


def tempo(s):
    s = int(round(s))
    return f"{s // 3600}:{s % 3600 // 60:02}:{s % 60:02}" if s >= 3600 else f"{s // 60}:{s % 60:02}"


def _int(e, campo):
    ok, v = e.get_int(campo)
    return v if ok else 0


def codec(caps):
    """Nome do codec e perfil a partir das caps do GStreamer."""
    if not caps or caps.is_empty() or caps.is_any():
        return "Desconhecido"
    e = caps.get_structure(0)
    n = e.get_name()
    if n == "audio/mpeg":
        nome = "AAC" if _int(e, "mpegversion") in (2, 4) else {1: "MP1", 2: "MP2"}.get(_int(e, "layer"), "MP3")
    elif n == "video/mpeg":
        nome = {1: "MPEG-1", 2: "MPEG-2", 4: "MPEG-4"}.get(_int(e, "mpegversion"), "MPEG")
    else:
        nome = CODECS.get(n) or GstPbutils.pb_utils_get_codec_description(caps) or n.split("/")[-1]
    p = e.get_string("profile")
    if n == "audio/x-raw":
        return nome
    if n == "audio/mpeg":
        p = {"lc": "LC", "he-aac-v1": "HE-AAC", "he-aac-v2": "HE-AAC v2"}.get(p)
    elif n == "video/x-prores":
        p, nome = None, "Apple ProRes " + {"hq": "422 HQ", "standard": "422", "lt": "422 LT", "proxy": "422 Proxy", "4444": "4444",
                                              "4444xq": "4444 XQ"}.get(e.get_string("variant"), "")
    elif p:
        p = p.replace("-", " ").title()
    nivel = e.get_string("level")
    return " · ".join(x for x in (nome.strip(), p and f"perfil {p}", nivel and n.startswith("video/") and f"nível {nivel}") if x)


def _cor(e):
    """(bits e subamostragem, espaço de cor/HDR)"""
    bits, croma = 0, e.get_string("chroma-format") or ""
    ok, v = e.get_uint("bit-depth-luma")
    if ok:
        bits = v
    croma = ":".join(croma) if croma in ("420", "422", "444") else croma.replace("4:0:0", "monocromático")
    c = e.get_string("colorimetry") or ""
    curva = c.split(":")[2] if c.count(":") == 3 else ""        # faixa:matriz:curva:primárias
    if c == "bt2100-pq" or curva == "14":
        espaco = "HDR10 (PQ), BT.2020"
    elif c == "bt2100-hlg" or curva == "15":
        espaco = "HDR (HLG), BT.2020"
    else:
        espaco = {"bt709": "BT.709 (SDR)", "bt601": "BT.601 (SDR)", "bt2020": "BT.2020", "bt2020-10": "BT.2020", "sRGB": "sRGB"}.get(c, "")
    return " · ".join(x for x in (bits and f"{bits} bits", croma) if x), espaco


def idioma(c):
    if (c or "").lower() in ("und", "zxx", "mis"):       # "não definido"
        return ""
    return IDIOMAS.get((c or "").lower().split("-")[0], c or "")


def _proporcao(w, h):
    for nome, r in (("16:9", 16 / 9), ("9:16", 9 / 16), ("4:3", 4 / 3), ("3:4", 3 / 4), ("1:1", 1), ("21:9", 64 / 27), ("21:9", 43 / 18), ("3:2", 1.5)):
        if h and abs(w / h - r) < 0.012:
            return nome
    return f"{numero(w / h, 2)}:1" if h else ""


def _limpa(linhas):
    return [(n, str(v)) for n, v in linhas if v]


def _info(uri, limite=10):
    d = GstPbutils.Discoverer.new(limite * Gst.SECOND)
    return d.discover_uri(uri)


def _capa(info, videos, audios):
    """A capa vem como faixa de imagem (MP4) ou dentro das etiquetas (MP3, FLAC)."""
    for v in videos:
        if v.is_image():
            return [(v.get_caps(), v.get_width(), v.get_height())]
    for origem in (*audios, info):
        t = origem.get_tags()
        ok, a = t.get_sample("image") if t else (False, None)
        if ok and a.get_caps():
            e = a.get_caps().get_structure(0)
            return [(a.get_caps(), _int(e, "width"), _int(e, "height"))]
    return []


def analisar(caminho):
    """Especificações do arquivo. Levanta OSError ou GLib.Error se não der para ler."""
    st = os.stat(caminho)
    info = _info(GLib.filename_to_uri(os.path.abspath(caminho), None))
    dur = info.get_duration() / Gst.SECOND if info.get_duration() != Gst.CLOCK_TIME_NONE else 0
    raiz = info.get_stream_info()
    tipo = ""
    if isinstance(raiz, GstPbutils.DiscovererContainerInfo) and raiz.get_caps():
        n = raiz.get_caps().get_structure(0).get_name()
        tipo = CAIXAS.get(n) or GstPbutils.pb_utils_get_codec_description(raiz.get_caps()) or n
    secoes = [("Arquivo", _limpa([
        ("Nome", os.path.basename(caminho)), ("Pasta", os.path.dirname(os.path.abspath(caminho))), ("Formato", tipo),
        ("Tamanho", tamanho(st.st_size)), ("Duração", dur and tempo(dur)), ("Taxa total", dur and taxa(st.st_size * 8 / dur)),
        ("Modificado", datetime.datetime.fromtimestamp(st.st_mtime).strftime("%d/%m/%Y %H:%M"))]))]
    videos = info.get_video_streams()
    reais = [v for v in videos if not v.is_image()]
    for i, v in enumerate(reais):
        e = v.get_caps().get_structure(0) if v.get_caps() else None
        w, h = v.get_width(), v.get_height()
        pw, ph = v.get_par_num() or 1, v.get_par_denom() or 1
        fps = v.get_framerate_num() / (v.get_framerate_denom() or 1)
        bits, cor = _cor(e) if e else ("", "")
        secoes.append(("Vídeo" + (f" {i + 1}" if len(reais) > 1 else ""), _limpa([
            ("Codec", codec(v.get_caps())), ("Resolução", w and f"{w} × {h}"), ("Proporção", w and _proporcao(w * pw / ph, h)),
            ("Quadros", f"{numero(fps, 3)} por segundo" if fps else "Variáveis"), ("Cor", bits), ("Espaço de cor", cor),
            ("Taxa de bits", (v.get_bitrate() or v.get_max_bitrate()) and taxa(v.get_bitrate() or v.get_max_bitrate())),
            ("Varredura", "Entrelaçada" if v.is_interlaced() else "Progressiva")])))
    audios, faixas = info.get_audio_streams(), []
    for a in audios:
        n = a.get_caps().get_structure(0).get_name() if a.get_caps() else ""
        c, b = a.get_channels(), a.get_bitrate() or a.get_max_bitrate()
        faixas.append(_limpa([
            ("Codec", codec(a.get_caps())), ("Canais", c and CANAIS.get(c, f"{c} canais")),
            ("Amostragem", a.get_sample_rate() and f"{numero(a.get_sample_rate() / 1000, 1)} kHz"),
            ("Resolução", n in SEM_PERDA and a.get_depth() and f"{a.get_depth()} bits, sem perda"),
            ("Taxa de bits", b and taxa(b)), ("Idioma", idioma(a.get_language()))]))
    if len(faixas) == 1:
        secoes.append(("Áudio", faixas[0]))
    elif faixas:                      # várias faixas: uma linha para cada, para caber sem rolar
        secoes.append(("Áudio", [(f"Faixa {i}", " · ".join(v for _n, v in (f[-1:] + f[:-1] if f[-1][0] == "Idioma" else f)))
                                 for i, f in enumerate(faixas, 1)]))
    leg = []
    for i, s in enumerate(info.get_subtitle_streams(), 1):
        n = s.get_caps().get_structure(0).get_name() if s.get_caps() else ""
        leg.append((f"Faixa {i}", " · ".join(x for x in (idioma(s.get_language()), LEGENDAS.get(n, n.split("/")[-1])) if x)))
    if leg:
        secoes.append(("Legendas", leg))
    for caps, w, h in _capa(info, videos, audios):
        secoes.append(("Capa", _limpa([("Imagem", codec(caps) + (f" · {w} × {h}" if w else ""))])))
    return secoes


def tocando(play):
    """O que o playbin está usando agora: decodificador do vídeo e saída de som. Rápido, chamar na interface."""
    linhas, it = [], play.iterate_recurse()
    while True:
        r, e = it.next()
        if r == Gst.IteratorResult.RESYNC:
            linhas = []
            it.resync()
            continue
        if r != Gst.IteratorResult.OK:
            break
        f = e.get_factory()
        classe = (f.get_metadata(Gst.ELEMENT_METADATA_KLASS) or "") if f else ""
        if "Decoder" not in classe or isinstance(e, Gst.Bin):
            continue
        if "Video" in classe:
            linhas.append(("Vídeo decodificado", f"{'Na placa de vídeo' if 'Hardware' in classe else 'No processador'} ({f.get_name()})"))
    pad = play.emit("get-audio-pad", max(0, play.get_property("current-audio")))
    caps = pad.get_current_caps() if pad else None
    if caps:
        e = caps.get_structure(0)
        c = _int(e, "channels")
        linhas.append(("Som", f"{CANAIS.get(c, f'{c} canais')} · {numero(_int(e, 'rate') / 1000, 1)} kHz"))
    return list(dict.fromkeys(linhas))


def fluxo(play):
    """Especificações de uma rádio, a partir das etiquetas do próprio fluxo que já está tocando."""
    linhas = []
    t = play.emit("get-audio-tags", max(0, play.get_property("current-audio")))
    if t:
        ok, c = t.get_string("audio-codec")
        linhas.append(("Codec", c if ok else ""))
        for campo in ("bitrate", "nominal-bitrate"):
            ok, b = t.get_uint(campo)
            if ok and b:
                linhas.append(("Taxa de bits", taxa(b)))
                break
    return _limpa(linhas)


def texto(secoes):
    return "\n\n".join(titulo + "\n" + "\n".join(f"  {n}: {v}" for n, v in linhas) for titulo, linhas in secoes if linhas) + "\n"
