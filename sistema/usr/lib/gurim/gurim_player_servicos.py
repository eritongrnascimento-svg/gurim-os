"""Gurim Player — biblioteca, capas, rádios, letras, tradução e playlists (sem interface).

Serviços online usados (todos gratuitos e sem conta):
  * Radio Browser (radio-browser.info): diretório comunitário de rádios reais do mundo todo;
  * SomaFM (somafm.com): rádios online sem anúncios, mantidas pelos ouvintes;
  * LRCLIB (lrclib.net): letras, sincronizadas quando existem;
  * MyMemory (mymemory.translated.net): tradução das letras;
  * iTunes Search (Apple): capa do álbum quando o arquivo não traz uma.
Só o artista, o título e o álbum da música saem do computador (para achar letra e capa).
"""
import hashlib
import json
import os
import random
import re
import shutil
import threading
import time
import urllib.parse
import urllib.request

AGENTE = "GurimPlayer/1.0 (+https://github.com/eritongrnascimento-svg)"
EXTENSOES = {".mp3", ".flac", ".ogg", ".oga", ".opus", ".m4a", ".aac", ".wav", ".wma", ".ape", ".mpc", ".wv", ".aiff"}
# vídeo: o Player vira player de vídeo ao abrir um destes (não entram na biblioteca de músicas)
VIDEO_EXT = {".mp4", ".mkv", ".webm", ".avi", ".mov", ".m4v", ".wmv", ".flv", ".mpg", ".mpeg", ".ts", ".m2ts",
             ".3gp", ".ogv", ".vob", ".divx", ".asf"}
LEGENDA_EXT = (".srt", ".ass", ".ssa", ".vtt", ".sub")


def legenda_ao_lado(caminho):
    """Legenda com o mesmo nome do vídeo (filme.srt, filme.pt-BR.srt...), a de português primeiro."""
    pasta, nome = os.path.split(caminho)
    base = os.path.splitext(nome)[0].lower()
    try:
        achadas = [n for n in os.listdir(pasta or ".")
                   if n.lower().startswith(base) and n.lower().endswith(LEGENDA_EXT)]
    except OSError:
        return None
    achadas.sort(key=lambda n: (not any(t in n.lower() for t in (".pt", "portug", ".por")), len(n)))
    return os.path.join(pasta, achadas[0]) if achadas else None
CAPAS_PASTA = ("cover", "folder", "front", "capa", "album", "albumart")


def _dir(var, padrao, *sub):
    base = os.environ.get(var) or os.path.expanduser(padrao)
    caminho = os.path.join(base, "gurim-player", *sub)
    os.makedirs(caminho, exist_ok=True)
    return caminho


DADOS = _dir("XDG_DATA_HOME", "~/.local/share")
CACHE = _dir("XDG_CACHE_HOME", "~/.cache")
CONFIG = os.path.join(_dir("XDG_CONFIG_HOME", "~/.config"), "config.json")
PLAYLISTS = _dir("XDG_DATA_HOME", "~/.local/share", "playlists")
CAPAS = _dir("XDG_CACHE_HOME", "~/.cache", "capas")
LETRAS = _dir("XDG_CACHE_HOME", "~/.cache", "letras")


# ------------------------------------------------------------------ rede
def baixar(url, timeout=12, json_=True):
    req = urllib.request.Request(url, headers={"User-Agent": AGENTE})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        dados = r.read()
    return json.loads(dados) if json_ else dados


def _hash(*partes):
    return hashlib.sha1("\x1f".join(str(p).casefold() for p in partes).encode()).hexdigest()[:20]


# ------------------------------------------------------------------ configuração
PADRAO = {
    "tema": "gaturamo", "volume": 0.8, "eq": [0.0] * 10, "eq_preset": "Plano", "eq_ligado": True,
    "visualizador": "aleatorio", "pastas": [], "aleatorio": False, "repetir": "nao",
    "cor_da_capa": True, "traduzir_para": "pt-BR", "radios_favoritas": [], "ultima_aba": "tocando", "pais_radio": "BR",
}


def ler_config():
    cfg = json.loads(json.dumps(PADRAO))
    try:
        with open(CONFIG, encoding="utf-8") as f:
            cfg.update(json.load(f))
    except (OSError, ValueError):
        pass
    if not cfg["pastas"]:
        cfg["pastas"] = [pasta_musica()]
    return cfg


def gravar_config(cfg):
    tmp = f"{CONFIG}.{os.getpid()}.tmp"      # várias janelas do Player podem gravar ao mesmo tempo
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=1)
    os.replace(tmp, CONFIG)


def pasta_musica():
    try:
        with open(os.path.expanduser("~/.config/user-dirs.dirs"), encoding="utf-8") as f:
            for l in f:
                if l.startswith("XDG_MUSIC_DIR="):
                    return os.path.expandvars(l.split("=", 1)[1].strip().strip('"'))
    except OSError:
        pass
    for nome in ("Música", "Músicas", "Music"):
        p = os.path.expanduser(f"~/{nome}")
        if os.path.isdir(p):
            return p
    return os.path.expanduser("~/Música")


# ------------------------------------------------------------------ equalizador
# 10 bandas (29 Hz a 15 kHz, as do equalizer-10bands do GStreamer), em dB
BANDAS = ["29", "59", "119", "237", "474", "947", "1,9k", "3,8k", "7,5k", "15k"]
PRESETS = {
    "Plano":       [0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
    "Graves":      [7, 6, 5, 3, 1, 0, 0, 0, 0, 0],
    "Rock":        [5, 4, 2, -1, -2, -1, 2, 4, 5, 5],
    "Pop":         [-1, 1, 3, 4, 3, 0, -1, -1, 1, 2],
    "Vocal":       [-2, -2, -1, 1, 4, 5, 4, 2, 0, -1],
    "Eletrônica":  [6, 5, 2, 0, -2, 1, 0, 2, 4, 5],
    "Sertanejo":   [3, 3, 1, 0, 1, 3, 3, 2, 1, 1],
    "Clássica":    [4, 3, 2, 1, -1, -1, 0, 2, 3, 4],
    "Agudos":      [0, 0, 0, 0, 0, 1, 3, 5, 6, 7],
    "Fone de ouvido": [3, 2, 0, -1, 0, 1, 2, 3, 3, 2],
}


# ------------------------------------------------------------------ biblioteca
def _tag(t, *chaves):
    for k in chaves:
        v = t.get(k) if t else None
        if v:
            v = v[0] if isinstance(v, list) else v
            v = str(v).strip()
            if v:
                return v
    return ""


def ler_faixa(caminho):
    """{caminho, titulo, artista, album, faixa, ano, genero, duracao} — sem mutagen, só o nome."""
    nome = os.path.splitext(os.path.basename(caminho))[0]
    faixa = {"caminho": caminho, "titulo": nome, "artista": "", "album": "", "faixa": 0, "ano": "",
             "genero": "", "duracao": 0.0}
    try:
        import mutagen
        m = mutagen.File(caminho, easy=True)
    except Exception:
        m = None
    if m is not None:
        faixa["titulo"] = _tag(m, "title") or nome
        faixa["artista"] = _tag(m, "artist", "albumartist")
        faixa["album"] = _tag(m, "album")
        faixa["ano"] = _tag(m, "date", "year")[:4]
        faixa["genero"] = _tag(m, "genre")
        try:
            faixa["faixa"] = int(_tag(m, "tracknumber").split("/")[0] or 0)
        except ValueError:
            pass
        if getattr(m, "info", None) is not None:
            faixa["duracao"] = float(getattr(m.info, "length", 0) or 0)
    if os.path.splitext(caminho)[1].lower() in VIDEO_EXT:
        faixa["video"] = True
        return faixa
    if not faixa["artista"] and " - " in nome:   # "Artista - Título.mp3"
        faixa["artista"], faixa["titulo"] = (p.strip() for p in nome.split(" - ", 1))
    return faixa


class Biblioteca:
    """Índice das músicas nas pastas escolhidas, com cache por data de modificação."""
    INDICE = os.path.join(DADOS, "biblioteca.json")

    def __init__(self):
        self.faixas = []
        self._lock = threading.Lock()
        try:
            with open(self.INDICE, encoding="utf-8") as f:
                self.faixas = json.load(f).get("faixas", [])
        except (OSError, ValueError):
            pass

    def escanear(self, pastas, progresso=None):
        antigos = {f["caminho"]: f for f in self.faixas}
        arquivos = []
        for pasta in pastas:
            for raiz, dirs, nomes in os.walk(os.path.expanduser(pasta)):
                dirs[:] = [d for d in dirs if not d.startswith(".")]
                arquivos += [os.path.join(raiz, n) for n in nomes if os.path.splitext(n)[1].lower() in EXTENSOES]
        novas = []
        for i, caminho in enumerate(sorted(set(arquivos))):
            try:
                mtime = os.path.getmtime(caminho)
            except OSError:
                continue
            f = antigos.get(caminho)
            if not f or f.get("mtime") != mtime:
                f = ler_faixa(caminho)
                f["mtime"] = mtime
            novas.append(f)
            if progresso and i % 25 == 0:
                progresso(i, len(arquivos))
        with self._lock:
            self.faixas = novas
        tmp = self.INDICE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump({"faixas": novas, "quando": time.time()}, fh, ensure_ascii=False)
        os.replace(tmp, self.INDICE)
        return novas

    def pesquisar(self, termo):
        t = termo.casefold().strip()
        if not t:
            return list(self.faixas)
        return [f for f in self.faixas
                if t in f["titulo"].casefold() or t in f["artista"].casefold() or t in f["album"].casefold()]

    def albuns(self):
        grupos = {}
        for f in self.faixas:
            chave = (f["album"] or "Sem álbum", f["artista"] or "Artista desconhecido")
            grupos.setdefault(chave, []).append(f)
        for faixas in grupos.values():
            faixas.sort(key=lambda f: (f.get("faixa") or 999, f["titulo"].casefold()))
        return sorted(grupos.items(), key=lambda kv: (kv[0][1].casefold(), kv[0][0].casefold()))

    def artistas(self):
        grupos = {}
        for f in self.faixas:
            grupos.setdefault(f["artista"] or "Artista desconhecido", []).append(f)
        return sorted(grupos.items(), key=lambda kv: kv[0].casefold())

    def pastas(self):
        grupos = {}
        for f in self.faixas:
            grupos.setdefault(os.path.dirname(f["caminho"]), []).append(f)
        return sorted(grupos.items(), key=lambda kv: kv[0].casefold())


# ------------------------------------------------------------------ capas
def capa_embutida(caminho):
    """Bytes da imagem dentro do arquivo (ID3 APIC, MP4 covr, FLAC/Ogg picture) ou None."""
    try:
        import mutagen
        m = mutagen.File(caminho)
    except Exception:
        return None
    if m is None:
        return None
    try:
        for k in (m.tags or {}).keys() if hasattr(m.tags, "keys") else []:
            if str(k).startswith("APIC"):
                return m.tags[k].data
        if "covr" in (m.tags or {}):
            return bytes(m.tags["covr"][0])
        if getattr(m, "pictures", None):
            return m.pictures[0].data
        for valor in (m.tags or {}).get("metadata_block_picture", []) if hasattr(m.tags, "get") else []:
            import base64
            from mutagen.flac import Picture
            return Picture(base64.b64decode(valor)).data
    except Exception:
        return None
    return None


def capa_da_pasta(caminho):
    pasta = os.path.dirname(caminho)
    try:
        nomes = os.listdir(pasta)
    except OSError:
        return None
    imagens = [n for n in nomes if os.path.splitext(n)[1].lower() in (".jpg", ".jpeg", ".png", ".webp")]
    for preferido in CAPAS_PASTA:
        for n in imagens:
            if os.path.splitext(n)[0].lower() == preferido:
                return os.path.join(pasta, n)
    return os.path.join(pasta, imagens[0]) if len(imagens) == 1 else None


def capa(faixa, online=True):
    """Caminho de uma imagem para a faixa: embutida → pasta → internet (iTunes). Em cache."""
    chave = _hash(faixa.get("artista"), faixa.get("album") or faixa.get("titulo"))
    destino = os.path.join(CAPAS, chave + ".img")
    if os.path.exists(destino):
        return destino if os.path.getsize(destino) else None
    caminho = faixa.get("caminho", "")
    dados = capa_embutida(caminho) if caminho and os.path.exists(caminho) else None
    if dados:
        with open(destino, "wb") as f:
            f.write(dados)
        return destino
    da_pasta = capa_da_pasta(caminho) if caminho else None
    if da_pasta:
        return da_pasta
    if online and faixa.get("artista"):
        termo = f"{faixa['artista']} {faixa.get('album') or faixa.get('titulo')}"
        try:
            r = baixar("https://itunes.apple.com/search?" + urllib.parse.urlencode(
                {"term": termo, "entity": "album" if faixa.get("album") else "song", "limit": 1}))
            url = (r.get("results") or [{}])[0].get("artworkUrl100", "")
            if url:
                with open(destino, "wb") as f:
                    f.write(baixar(url.replace("100x100", "600x600"), json_=False))
                return destino
        except Exception:
            return None
        open(destino, "wb").close()   # lembra que não tem (não pergunta de novo)
    return None


# ------------------------------------------------------------------ rádios
_SERVIDOR_RADIO = None
GENEROS_RADIO = ["MPB", "Sertanejo", "Pop", "Rock", "Eletrônica", "Gospel", "Samba", "Pagode", "Funk",
                 "Jazz", "Clássica", "Lo-fi", "Notícias", "Anos 80"]
_TAG_GENERO = {"Eletrônica": "electronic", "Clássica": "classical", "Notícias": "news", "Anos 80": "80s",
               "Lo-fi": "lofi", "Samba": "samba", "Pagode": "pagode", "Funk": "funk", "Gospel": "gospel"}


def _servidor_radio():
    """Um dos servidores do Radio Browser (a lista oficial muda; tenta os conhecidos)."""
    global _SERVIDOR_RADIO
    if _SERVIDOR_RADIO:
        return _SERVIDOR_RADIO
    candidatos = ["de1.api.radio-browser.info", "de2.api.radio-browser.info", "fi1.api.radio-browser.info",
                  "nl1.api.radio-browser.info", "at1.api.radio-browser.info"]
    random.shuffle(candidatos)
    for s in candidatos:
        try:
            baixar(f"https://{s}/json/stats", timeout=5)
            _SERVIDOR_RADIO = s
            return s
        except Exception:
            continue
    raise RuntimeError("o diretório de rádios não respondeu (sem internet?)")


def _estacao(s):
    return {"id": s.get("stationuuid", ""), "nome": (s.get("name") or "").strip(), "url": s.get("url_resolved") or s.get("url"),
            "pais": s.get("countrycode", ""), "cidade": s.get("state", ""), "codec": s.get("codec", ""),
            "bitrate": s.get("bitrate") or 0, "icone": s.get("favicon", ""), "tags": s.get("tags", ""),
            "site": s.get("homepage", ""), "servico": "Radio Browser"}


def buscar_radios(nome="", genero="", pais="BR", limite=60):
    params = {"limit": limite, "hidebroken": "true", "order": "clickcount", "reverse": "true"}
    if nome:
        params["name"] = nome
    if genero:
        params["tag"] = _TAG_GENERO.get(genero, genero.lower())
    if pais:
        params["countrycode"] = pais
    r = baixar(f"https://{_servidor_radio()}/json/stations/search?" + urllib.parse.urlencode(params))
    vistos, saida = set(), []
    for s in r:
        e = _estacao(s)
        if e["url"] and e["nome"] and e["nome"].casefold() not in vistos:
            vistos.add(e["nome"].casefold())
            saida.append(e)
    return saida


def avisar_clique_radio(estacao):
    """O Radio Browser ordena as rádios por cliques; avisar é a forma de contribuir."""
    if estacao.get("servico") == "Radio Browser" and estacao.get("id"):
        try:
            baixar(f"https://{_servidor_radio()}/json/url/{estacao['id']}", timeout=5)
        except Exception:
            pass


def radios_somafm():
    r = baixar("https://somafm.com/channels.json")
    saida = []
    for c in r.get("channels", []):
        pls = sorted(c.get("playlists", []), key=lambda p: (p.get("format") != "aac", p.get("quality") != "highest"))
        if not pls:
            continue
        saida.append({"id": "somafm-" + c["id"], "nome": "SomaFM · " + c["title"], "url": pls[0]["url"],
                      "pais": "US", "cidade": "", "codec": pls[0].get("format", "").upper(), "bitrate": 0,
                      "icone": c.get("largeimage") or c.get("image", ""), "tags": c.get("genre", ""),
                      "site": f"https://somafm.com/{c['id']}/", "servico": "SomaFM",
                      "descricao": c.get("description", "")})
    return saida


def resolver_playlist_radio(url):
    """.pls/.m3u de rádio → primeiro endereço do fluxo (o playbin também entende, mas assim é mais rápido)."""
    if not re.search(r"\.(pls|m3u8?)(\?|$)", url, re.I):
        return url
    try:
        texto = baixar(url, json_=False, timeout=8).decode("utf-8", "replace")
    except Exception:
        return url
    for l in texto.splitlines():
        l = l.strip()
        m = re.match(r"File\d+=(.+)", l)
        if m:
            return m.group(1).strip()
        if l.startswith("http"):
            return l
    return url


# ------------------------------------------------------------------ letras
_LRC = re.compile(r"\[(\d+):(\d+(?:\.\d+)?)\]")


def interpretar_lrc(texto):
    """[(segundos, linha)] ordenado; linhas sem tempo ficam com None."""
    linhas = []
    for l in (texto or "").splitlines():
        tempos = _LRC.findall(l)
        conteudo = _LRC.sub("", l).strip()
        if tempos:
            for m, s in tempos:
                linhas.append((int(m) * 60 + float(s), conteudo))
        elif l.strip() and not re.match(r"\[[a-z]+:", l.strip(), re.I):
            linhas.append((None, l.strip()))
    if any(t is not None for t, _ in linhas):
        linhas = sorted((x for x in linhas if x[0] is not None), key=lambda x: x[0])
    return linhas


def letra(faixa):
    """{'sincronizada': [(t, linha)], 'texto': str, 'fonte': str} ou None."""
    caminho = faixa.get("caminho", "")
    lrc_local = os.path.splitext(caminho)[0] + ".lrc" if caminho else ""
    if lrc_local and os.path.exists(lrc_local):
        texto = open(lrc_local, encoding="utf-8", errors="replace").read()
        return {"sincronizada": interpretar_lrc(texto), "texto": _LRC.sub("", texto).strip(), "fonte": "arquivo .lrc"}
    if not faixa.get("titulo") or not faixa.get("artista"):
        return None   # sem artista, um título como "teste" casa com a letra de qualquer música
    chave = os.path.join(LETRAS, _hash(faixa.get("artista"), faixa.get("titulo")) + ".json")
    if os.path.exists(chave):
        try:
            d = json.load(open(chave, encoding="utf-8"))
            return d if d.get("texto") else None
        except ValueError:
            pass
    d = {}
    try:
        params = {"artist_name": faixa.get("artista", ""), "track_name": faixa["titulo"]}
        if faixa.get("album"):
            params["album_name"] = faixa["album"]
        if faixa.get("duracao"):
            params["duration"] = int(faixa["duracao"])
        try:
            d = baixar("https://lrclib.net/api/get?" + urllib.parse.urlencode(params))
        except urllib.error.HTTPError:
            q = f"{faixa['artista']} {faixa['titulo']}"
            r = baixar("https://lrclib.net/api/search?" + urllib.parse.urlencode({"q": q})) or []
            dur = faixa.get("duracao") or 0     # resultado aproximado só vale com duração parecida
            r = [x for x in r if not dur or abs((x.get("duration") or dur) - dur) <= 5]
            d = r[0] if r else {}
    except Exception:
        return None   # sem internet: tenta de novo na próxima vez (não grava cache)
    sinc = d.get("syncedLyrics") or ""
    resultado = {"sincronizada": interpretar_lrc(sinc) if sinc else [],
                 "texto": (d.get("plainLyrics") or _LRC.sub("", sinc)).strip(), "fonte": "LRCLIB"}
    with open(chave, "w", encoding="utf-8") as f:
        json.dump(resultado, f, ensure_ascii=False)
    return resultado if resultado["texto"] else None


IDIOMAS = [("pt-BR", "Português"), ("en", "Inglês"), ("es", "Espanhol"), ("fr", "Francês"),
           ("it", "Italiano"), ("de", "Alemão"), ("ja", "Japonês"), ("ko", "Coreano")]


def traduzir_linhas(linhas, para="pt-BR"):
    """Traduz uma lista de linhas (em blocos de até ~450 caracteres). Cache por letra."""
    chave = os.path.join(LETRAS, "tr-" + _hash(para, *linhas) + ".json")
    if os.path.exists(chave):
        try:
            return json.load(open(chave, encoding="utf-8"))
        except ValueError:
            pass
    saida, bloco = [], []

    def enviar(b):
        if not b:
            return
        texto = "\n".join(b)
        r = baixar("https://api.mymemory.translated.net/get?" + urllib.parse.urlencode(
            {"q": texto, "langpair": f"autodetect|{para}"}), timeout=15)
        trad = (r.get("responseData") or {}).get("translatedText") or ""
        if r.get("responseStatus") not in (200, "200") or not trad:
            raise RuntimeError(trad or "o serviço de tradução recusou")
        partes = trad.split("\n")
        if len(partes) != len(b):       # o serviço juntou linhas: traduz uma a uma
            partes = []
            for l in b:
                r1 = baixar("https://api.mymemory.translated.net/get?" + urllib.parse.urlencode(
                    {"q": l, "langpair": f"autodetect|{para}"}), timeout=15)
                partes.append((r1.get("responseData") or {}).get("translatedText") or l)
        saida.extend(partes)

    for l in linhas:
        if not l.strip():
            if bloco:
                enviar(bloco)
                bloco = []
            saida.append("")
            continue
        if sum(len(x) + 1 for x in bloco) + len(l) > 450:
            enviar(bloco)
            bloco = []
        bloco.append(l)
    enviar(bloco)
    with open(chave, "w", encoding="utf-8") as f:
        json.dump(saida, f, ensure_ascii=False)
    return saida


# ------------------------------------------------------------------ playlists
def listar_playlists():
    return sorted((os.path.splitext(n)[0] for n in os.listdir(PLAYLISTS) if n.endswith(".m3u8")),
                  key=str.casefold)


def _arquivo_playlist(nome):
    nome = re.sub(r"[/\\\x00]", "-", nome).strip() or "Playlist"
    return os.path.join(PLAYLISTS, nome + ".m3u8")


def salvar_playlist(nome, faixas, caminho=None, relativos=False):
    destino = caminho or _arquivo_playlist(nome)
    base = os.path.dirname(destino)
    linhas = ["#EXTM3U", f"#PLAYLIST:{nome}"]
    for f in faixas:
        artista = f.get("artista") or ""
        titulo = f.get("titulo") or os.path.basename(f.get("caminho", ""))
        linhas.append(f"#EXTINF:{int(f.get('duracao') or -1)},{artista + ' - ' if artista else ''}{titulo}")
        alvo = f.get("caminho") or f.get("url", "")
        if relativos and alvo.startswith("/"):
            alvo = os.path.relpath(alvo, base)
        linhas.append(alvo)
    with open(destino, "w", encoding="utf-8") as fh:
        fh.write("\n".join(linhas) + "\n")
    return destino


def abrir_playlist(caminho, biblioteca=None):
    """Lê .m3u/.m3u8/.pls/.xspf. Faixas da biblioteca vêm com as tags; o resto, pelo #EXTINF."""
    por_caminho = {f["caminho"]: f for f in (biblioteca.faixas if biblioteca else [])}
    base = os.path.dirname(caminho)
    texto = open(caminho, encoding="utf-8", errors="replace").read()
    itens, info = [], None
    if caminho.lower().endswith(".xspf"):
        for loc in re.findall(r"<location>(.*?)</location>", texto, re.S):
            itens.append((urllib.parse.unquote(loc.replace("file://", "")), None))
    elif caminho.lower().endswith(".pls"):
        itens = [(m, None) for m in re.findall(r"^File\d+=(.+)$", texto, re.M)]
    else:
        for l in texto.splitlines():
            l = l.strip()
            if l.startswith("#EXTINF:"):
                info = l.split(",", 1)[1] if "," in l else None
            elif l and not l.startswith("#"):
                itens.append((l, info))
                info = None
    faixas = []
    for alvo, rotulo in itens:
        if alvo.startswith("file://"):
            alvo = urllib.parse.unquote(alvo[7:])
        if not alvo.startswith(("/", "http://", "https://")):
            alvo = os.path.normpath(os.path.join(base, alvo))
        if alvo in por_caminho:
            faixas.append(por_caminho[alvo])
        elif alvo.startswith("http"):
            faixas.append({"url": alvo, "titulo": rotulo or alvo, "artista": "", "album": "", "duracao": 0})
        elif os.path.exists(alvo):
            faixas.append(ler_faixa(alvo))
    return faixas


def apagar_playlist(nome):
    try:
        os.remove(_arquivo_playlist(nome))
    except OSError:
        pass


def compartilhar_playlist(nome, faixas, pasta_destino):
    """Cria <pasta>/<nome>/ com as músicas copiadas e a playlist com caminhos relativos:
    pode ir para um pendrive, um ZIP ou a nuvem e abrir em qualquer player."""
    pasta = os.path.join(pasta_destino, re.sub(r"[/\\\x00]", "-", nome))
    os.makedirs(pasta, exist_ok=True)
    copiadas = []
    for i, f in enumerate(faixas, 1):
        origem = f.get("caminho")
        if not origem or not os.path.exists(origem):
            continue
        destino = os.path.join(pasta, f"{i:02d} - {os.path.basename(origem)}")
        if not os.path.exists(destino):
            shutil.copy2(origem, destino)
        copiadas.append(dict(f, caminho=destino))
    salvar_playlist(nome, copiadas, os.path.join(pasta, f"{nome}.m3u8"), relativos=True)
    return pasta


def playlist_como_texto(nome, faixas):
    linhas = [f"🎵 {nome} — Gurim Player", ""]
    for i, f in enumerate(faixas, 1):
        artista = f.get("artista")
        linhas.append(f"{i}. {artista + ' — ' if artista else ''}{f.get('titulo', '')}")
    return "\n".join(linhas)


def tempo(seg):
    seg = int(seg or 0)
    return f"{seg // 3600}:{seg % 3600 // 60:02d}:{seg % 60:02d}" if seg >= 3600 else f"{seg // 60}:{seg % 60:02d}"
