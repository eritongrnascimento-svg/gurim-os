"""Gurim Player: mede o FPS real de uma gravação, só com o GStreamer e o cairo.

Uma gravação a 60 quadros por segundo repete imagens quando o jogo cai para 40. Aqui o vídeo é lido em segundo
plano, cada quadro é comparado com o anterior e só os que trazem imagem nova contam: esse é o FPS real.
Um trecho de 1 s ou mais sem nenhuma imagem nova (menu, carregamento) é "parado" e fica fora das contas.
"""
import array
import bisect
import math
import os
import threading

import cairo
import gi

gi.require_version("Gst", "1.0")
from gi.repository import Gst  # noqa: E402

LARGURA, ALTURA = 320, 176     # amostra do quadro, por pixels vizinhos (a média esconderia movimentos pequenos)
BLOCO = 8                      # a diferença é somada em blocos de 8 x 8 da amostra
# Diferença média (0 a 255) do bloco que mais mudou. Um quadro repetido também muda um pouco, pela compressão: ele é
# reconhecido por mudar bem menos que os vizinhos. Medido em gravações reais: repetido até 4, novo de 50 para cima.
MINIMO, CERTEZA = 2, 80        # abaixo do mínimo nunca é novo; da certeza para cima sempre é
FRACAO = 0.45                  # entre os dois, novo é o que muda ao menos isto do que os vizinhos mudam
VIZINHOS = 15                  # quadros olhados para cada lado
TOPO = 5                       # a referência é o 5º maior dos vizinhos: cortes de cena não contam, 10 FPS em 60 conta
PARADO = 1.0                   # segundos sem imagem nova para o trecho ser "parado"


class Comparador:
    """Diz quanto um quadro mudou em relação ao anterior."""

    def __init__(self):
        self.antes = None
        self.dif = cairo.ImageSurface(cairo.FORMAT_RGB24, LARGURA, ALTURA)
        self.mini = cairo.ImageSurface(cairo.FORMAT_RGB24, LARGURA // BLOCO, ALTURA // BLOCO)

    def mudou(self, dados):
        """`dados`: quadro BGRx de LARGURA x ALTURA. Devolve a diferença do bloco que mais mudou (255 no primeiro)."""
        agora = cairo.ImageSurface.create_for_data(bytearray(dados), cairo.FORMAT_RGB24, LARGURA, ALTURA, LARGURA * 4)
        antes, self.antes = self.antes, agora
        if antes is None:
            return 255
        cr = cairo.Context(self.dif)
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_surface(antes)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_DIFFERENCE)
        cr.set_source_surface(agora)
        cr.paint()
        cr = cairo.Context(self.mini)
        cr.scale(1 / BLOCO, 1 / BLOCO)
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_surface(self.dif)
        cr.get_source().set_filter(cairo.FILTER_GOOD)
        cr.paint()
        self.mini.flush()
        b = bytes(self.mini.get_data())          # B, G, R, x: o x não entra
        return max(max(b[0::4]), max(b[1::4]), max(b[2::4]))


class Analise:
    """Lê o vídeo inteiro numa thread; as contas podem ser pedidas a qualquer momento, pelo que já foi lido."""

    def __init__(self, uri):
        self.uri = uri
        self.novos = array.array("d")     # instantes (s) dos quadros com imagem nova
        self.quadros = 0                  # quadros do arquivo já lidos
        self.ate = 0.0                    # até que instante já foi lido
        self.fim = False
        self.erro = ""
        self._fila, self._decididos = [], 0   # [(instante, diferença)] dos vizinhos
        self._parar = threading.Event()
        self._resumo = (-1, None)
        self.thread = threading.Thread(target=self._rodar, daemon=True)

    def iniciar(self):
        self.thread.start()
        return self

    def cancelar(self):
        self._parar.set()

    def _rodar(self):
        try:
            os.setpriority(os.PRIO_PROCESS, threading.get_native_id(), 10)   # a reprodução vem primeiro
        except OSError:
            pass
        p = None
        try:
            p = Gst.parse_launch(
                'uridecodebin name=d expose-all-streams=false caps="video/x-raw(ANY)" ! queue max-size-buffers=4 max-size-bytes=0 '
                "max-size-time=0 ! videoconvert name=c ! videoscale method=nearest-neighbour add-borders=false ! videoconvert ! "
                f"video/x-raw,format=BGRx,width={LARGURA},height={ALTURA},pixel-aspect-ratio=1/1 ! "
                "appsink name=s sync=false max-buffers=4")
            p.get_by_name("d").set_property("uri", self.uri)
            self._ler(p, p.get_by_name("s"))
        except Exception as ex:  # noqa: BLE001 — o erro aparece no painel do vídeo
            self.erro = str(ex)
        finally:
            if p:
                p.set_state(Gst.State.NULL)
            self.fim = True

    def _ler(self, p, saida):
        comparador, bus = Comparador(), p.get_bus()
        p.set_state(Gst.State.PLAYING)
        while not self._parar.is_set():
            amostra = saida.emit("try-pull-sample", 200 * Gst.MSECOND)
            if amostra is None:
                m = bus.pop_filtered(Gst.MessageType.ERROR)
                if m:
                    self.erro = m.parse_error()[0].message
                    return
                if saida.get_property("eos"):
                    while self._decididos < len(self._fila):
                        self._decidir()
                    return
                continue
            buf = amostra.get_buffer()
            t = amostra.get_segment().to_stream_time(Gst.Format.TIME, buf.pts)
            if t == Gst.CLOCK_TIME_NONE:
                continue
            ok, m = buf.map(Gst.MapFlags.READ)
            if not ok:
                continue
            try:
                d = comparador.mudou(m.data)
            finally:
                buf.unmap(m)
            t /= Gst.SECOND
            self._fila.append((t, d))
            if len(self._fila) - self._decididos > VIZINHOS:
                self._decidir()

    def _decidir(self):
        """Conta o quadro mais antigo que ainda esperava pelos vizinhos."""
        i = self._decididos
        t, d = self._fila[i]
        if MINIMO <= d < CERTEZA:
            vizinhos = sorted((x for _t, x in self._fila), reverse=True)
            novo = d >= FRACAO * vizinhos[min(TOPO, len(vizinhos)) - 1]
        else:
            novo = d >= CERTEZA
        if novo and (not self.novos or t > self.novos[-1]):
            self.novos.append(t)
        self.quadros += 1
        self.ate = max(self.ate, t)
        if i >= VIZINHOS:
            self._fila.pop(0)
        else:
            self._decididos += 1

    # ------------------------------------------------------------ contas
    def fps_arquivo(self):
        return (self.quadros - 1) / self.ate if self.quadros > 1 and self.ate else 0.0

    def fps_em(self, pos):
        """Imagens novas no último segundo até `pos`; None se esse trecho ainda não foi lido."""
        a = max(0.0, pos - 1.0)
        if a + 1.0 > self.ate + 0.05 and not self.fim:
            return None
        if self.ate < 1.0:
            return len(self.novos) / self.ate if self.ate else None
        a = min(a, self.ate - 1.0)
        a -= 1e-6                          # começo dentro, fim fora: 60 quadros dão 60, não 61
        return bisect.bisect_left(self.novos, a + 1.0) - bisect.bisect_left(self.novos, a)

    def resumo(self, inicio=0.0, final=None):
        """{media, baixo, maior (ms), parado (s), repetidos (%)} do trecho já lido, ou None."""
        final = self.ate if final is None else min(final, self.ate)
        n = len(self.novos)
        chave = (n, self.quadros, inicio, final)
        if self._resumo[0] == chave:
            return self._resumo[1]
        t = self.novos[bisect.bisect_left(self.novos, inicio, 0, n):bisect.bisect_right(self.novos, final, 0, n)]
        saltos = [b - a for a, b in zip(t, t[1:])]
        bons = sorted((s for s in saltos if s < PARADO), reverse=True)
        r = None
        if len(bons) >= 10:
            piores = bons[:max(1, math.ceil(len(bons) / 100))]
            pontas = [p for p in (t[0] - inicio, final - t[-1]) if p >= PARADO]
            total = self.fps_arquivo() * (final - inicio)
            r = {"media": len(bons) / sum(bons), "baixo": len(piores) / sum(piores), "maior": bons[0] * 1000,
                 "parado": sum(s for s in saltos if s >= PARADO) + sum(pontas),
                 "repetidos": max(0.0, 100 * (1 - len(t) / total)) if total else 0.0}
        self._resumo = (chave, r)
        return r

    def serie(self, duracao, pontos=500):
        """[(instante, fps)] para o gráfico, até onde já foi lido."""
        passo = max(0.1, duracao / pontos)
        saida, t = [], min(0.5, duracao)
        while t <= self.ate:
            f = self.fps_em(t + 0.5)        # janela de 1 s centrada no instante
            if f is None:
                break
            saida.append((t, f))
            t += passo
        return saida
