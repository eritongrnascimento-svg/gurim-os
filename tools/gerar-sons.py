#!/usr/bin/env python3
"""Gera o tema de sons do Gurim OS (freedesktop sound theme) por síntese, sem amostras de terceiros.

Identidade: o gaturamo, o passarinho do Gurim, imita outras aves. Cada som do sistema é o canto
sintetizado de uma ave brasileira (sabiá, bem-te-vi, tico-tico, canário, beija-flor, rolinha,
coruja, quero-quero, joão-de-barro, sanhaço, pica-pau), com sinos de vidro onde cabe. Tudo em estéreo 48 kHz, Ogg Vorbis (.oga).

Uso: gerar-sons.py <pasta de saída>   (ex.: sistema/usr/share/sounds/gurim)
Precisa de numpy e ffmpeg (com libvorbis). Rodar de novo gera os mesmos arquivos.
Depois dele, rode tools/sons-da-gravacao.sh: 6 sons (notificação, aviso, concluído, dispositivo
conectado/removido e alarme) vêm de recortes da gravação real em artwork/sons/canto-gurim-os.mp3.
"""
import os
import subprocess
import sys
import tempfile
import wave

import numpy as np

SR = 48000
rng = np.random.default_rng(1987)

# notas (Hz): pentatônica de Dó em várias oitavas
N = {"G3": 196.0, "C4": 261.63, "D4": 293.66, "E4": 329.63, "G4": 392.0, "A4": 440.0,
     "C5": 523.25, "D5": 587.33, "E5": 659.25, "G5": 783.99, "A5": 880.0,
     "C6": 1046.5, "D6": 1174.66, "E6": 1318.5, "G6": 1567.98}


def t_(dur):
    return np.arange(int(dur * SR)) / SR


def sino(f, dur=1.2, brilho=1.0, decai=3.2):
    """Sino de vidro: parciais inarmônicos com decaimento próprio e ataque macio."""
    t = t_(dur)
    s = np.zeros_like(t)
    for mult, amp, d in ((1.0, 1.0, 1.0), (2.0, 0.28 * brilho, 1.6), (2.76, 0.18 * brilho, 2.4),
                         (5.40, 0.07 * brilho, 4.0), (8.93, 0.025 * brilho, 6.0)):
        s += amp * np.sin(2 * np.pi * f * mult * t + rng.uniform(0, 2 * np.pi)) * np.exp(-decai * d * t)
    ataque = np.minimum(1.0, t / 0.004)
    return s * ataque


def chilreio(f0, f1, dur=0.09, vibrato=0.0):
    """Chilreio de passarinho: varredura rápida de frequência com um leve harmônico."""
    t = t_(dur)
    k = np.linspace(0, 1, t.size)
    freq = f0 * (f1 / f0) ** (k ** 0.7)
    if vibrato:
        freq = freq * (1 + vibrato * np.sin(2 * np.pi * 38 * t))
    fase = 2 * np.pi * np.cumsum(freq) / SR
    env = np.sin(np.pi * k) ** 1.5
    return (np.sin(fase) + 0.18 * np.sin(2 * fase) + 0.05 * np.sin(3 * fase)) * env


def clique(dur=0.025, f=2600):
    t = t_(dur)
    return (np.sin(2 * np.pi * f * t) * 0.6 + rng.normal(0, 0.25, t.size)) * np.exp(-t * 260)


def sopro(dur=0.5, de=600, para=3000):
    """Ruído filtrado com varredura (esvaziar lixeira)."""
    n = rng.normal(0, 1, int(dur * SR))
    espec = np.fft.rfft(n)
    fr = np.fft.rfftfreq(n.size, 1 / SR)
    centro = np.sqrt(de * para)
    espec *= np.exp(-((np.log(fr + 1) - np.log(centro)) ** 2) / 0.9)
    s = np.fft.irfft(espec, n.size)
    k = np.linspace(0, 1, n.size)
    return s / (np.abs(s).max() + 1e-9) * np.sin(np.pi * k ** 0.6) ** 2


def montar(partes, total=None):
    """partes: (início em s, sinal, volume, pan -1..1)."""
    fim = max(i + len(s) / SR for i, s, *_ in partes)
    total = total or fim + 0.05
    out = np.zeros((int(total * SR) + 1, 2))
    for inicio, s, vol, pan in partes:
        a = int(inicio * SR)
        b = min(out.shape[0], a + len(s))
        g_e, g_d = np.cos((pan + 1) * np.pi / 4), np.sin((pan + 1) * np.pi / 4)
        out[a:b, 0] += s[: b - a] * vol * g_e * 1.414
        out[a:b, 1] += s[: b - a] * vol * g_d * 1.414
    return out


def ambiente(x, mix=0.16, tempo=0.9):
    """Reverberação curta e discreta (resposta de ruído com decaimento exponencial)."""
    n = int(tempo * SR)
    t = np.arange(n) / SR
    out = x.copy()
    for c in range(2):
        ir = rng.normal(0, 1, n) * np.exp(-t * 6.5)
        ir[: int(0.012 * SR)] = 0
        ir /= np.sqrt((ir ** 2).sum())
        cauda = np.fft.irfft(np.fft.rfft(x[:, c], x.shape[0] + n) * np.fft.rfft(ir, x.shape[0] + n))
        out = np.pad(out, ((0, max(0, x.shape[0] + n - out.shape[0])), (0, 0))) if c == 0 else out
        out[: cauda.size, c] += mix * cauda[: out.shape[0]]
    return out


def finalizar(x, pico_db=-6.0, reverb=True):
    if reverb:
        x = ambiente(x)
    # fim limpo: corta silêncio e faz um fade curto
    lim = np.abs(x).max(axis=1)
    ult = np.nonzero(lim > lim.max() * 10 ** (-60 / 20))[0]
    x = x[: (ult[-1] + 1) if ult.size else x.shape[0]]
    f = min(x.shape[0], int(0.03 * SR))
    x[-f:] *= np.linspace(1, 0, f)[:, None]
    return x / (np.abs(x).max() + 1e-9) * 10 ** (pico_db / 20)


def arpejo(notas, passo=0.11, dur=1.4, vol=0.8, brilho=1.0, decai=3.2):
    return montar([(i * passo, sino(N[n], dur, brilho, decai), vol, -0.35 + 0.7 * i / max(1, len(notas) - 1))
                   for i, n in enumerate(notas)])


def canto(inicio=0.0, base=3200, vol=0.5):
    """O 'tchi-tchi' do gaturamo: dois chilreios subindo e um descendo."""
    return [(inicio, chilreio(base, base * 1.45, 0.075), vol, 0.25),
            (inicio + 0.11, chilreio(base * 1.05, base * 1.55, 0.075), vol, 0.3),
            (inicio + 0.23, chilreio(base * 1.6, base * 1.15, 0.11, 0.01), vol * 0.85, 0.2)]


# ------------------------------------------------------------------ vozes de pássaros
# O gaturamo imita outras aves; cada som do sistema é uma ave diferente, sintetizada aqui
# (inspirada no desenho do canto de cada espécie, sem gravações).

def curva(pontos, n):
    """Frequência ao longo da nota: pontos (posição 0..1, Hz), interpolação em escala log."""
    k = np.linspace(0, 1, n)
    xs, fs = zip(*pontos)
    return np.exp(np.interp(k, xs, np.log(fs)))


def voz(pontos, dur, harm=(1, 0.12, 0.03), ataque=0.15, vibrato=(0, 0), aspero=0.0):
    """Uma nota de ave: frequência variando, harmônicos, envelope e aspereza (modulação rápida)."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    k = np.linspace(0, 1, n)
    f = curva(pontos, n)
    if vibrato[0]:
        f = f * (1 + vibrato[1] * np.sin(2 * np.pi * vibrato[0] * t))
    fase = 2 * np.pi * np.cumsum(f) / SR
    s = sum(a * np.sin((i + 1) * fase) for i, a in enumerate(harm))
    if aspero:
        s *= 1 - aspero * (0.5 + 0.5 * np.sin(2 * np.pi * 95 * t))
    sobe = np.minimum(1, k / max(ataque, 1e-3))
    desce = np.minimum(1, (1 - k) / 0.35) ** 1.3
    return s * sobe * desce


def frase(notas, inicio=0.0, vol=0.8, pan=0.0):
    """notas: (atraso desde a anterior, sinal)."""
    partes, t = [], inicio
    for atraso, sinal in notas:
        t += atraso
        partes.append((t, sinal, vol, pan))
        t += len(sinal) / SR
    return partes


def sabia(inicio=0.0, vol=0.8, pan=-0.2, alto=1.0):
    """Sabiá-laranjeira: frase de flauta, notas com glissando."""
    v = dict(harm=(1, 0.07, 0.02), vibrato=(24, 0.006))
    return frase([(0, voz([(0, 2050 * alto), (0.3, 2500 * alto), (1, 2350 * alto)], 0.24, **v)),
                  (0.07, voz([(0, 2850 * alto), (1, 2620 * alto)], 0.16, **v)),
                  (0.06, voz([(0, 2300 * alto), (0.55, 3150 * alto), (1, 2950 * alto)], 0.26, **v))],
                 inicio, vol, pan)


def bem_te_vi(inicio=0.0, vol=0.8, pan=0.2, completo=True):
    """Bem-te-vi: "bem-te-VI" áspero, o último descendo."""
    h = dict(harm=(1, 0.45, 0.25, 0.12), aspero=0.35, ataque=0.08)
    notas = []
    if completo:
        notas.append((0, voz([(0, 2500), (1, 2950)], 0.11, **h)))
    notas += [(0.05 if completo else 0, voz([(0, 3050), (1, 3150)], 0.08, **h)),
              (0.05, voz([(0, 3350), (0.25, 3450), (1, 2500)], 0.30, **h))]
    return frase(notas, inicio, vol, pan)


def tico_tico(inicio=0.0, vol=0.7, pan=0.1, desce=False):
    """Tico-tico: "ti-ti-tiiii" assobiado."""
    a, b = (4300, 3900) if not desce else (3900, 3300)
    v = dict(harm=(1, 0.06), ataque=0.1)
    return frase([(0, voz([(0, 3700), (1, 3850)], 0.07, **v)), (0.05, voz([(0, 3700), (1, 3850)], 0.07, **v)),
                  (0.06, voz([(0, a), (1, b)], 0.32, vibrato=(30, 0.01), **v))], inicio, vol, pan)


def trinado(inicio=0.0, vol=0.7, pan=0.0, n=10, de=2800, para=3600, ritmo=17, nota=0.04):
    """Canário-da-terra: trinado rápido de notas curtas."""
    partes = []
    for i in range(n):
        f = de * (para / de) ** (i / max(1, n - 1))
        partes.append((inicio + i / ritmo, voz([(0, f * 0.85), (0.5, f * 1.12), (1, f)], nota,
                                                  harm=(1, 0.2, 0.05), ataque=0.2), vol, pan))
    return partes


def beija_flor(inicio=0.0, vol=0.6, pan=0.3, n=1, sobe=False):
    """Beija-flor: "tsip" fininho e agudo."""
    pts = [(0, 6200), (1, 7400)] if sobe else [(0, 7400), (1, 6000)]
    return [(inicio + i * 0.075, voz(pts, 0.045, harm=(1, 0.05), ataque=0.15), vol, pan) for i in range(n)]


def gaturamo(inicio=0.0, vol=0.7, pan=0.2):
    """Gaturamo: "tchi-tchi" e um "bé" anasalado."""
    h = dict(harm=(1, 0.3, 0.1), ataque=0.12)
    return frase([(0, voz([(0, 3100), (1, 4400)], 0.07, **h)), (0.04, voz([(0, 3200), (1, 4600)], 0.07, **h)),
                  (0.08, voz([(0, 2100), (0.4, 2300), (1, 1900)], 0.16, harm=(1, 0.7, 0.5, 0.3, 0.15),
                             aspero=0.2, ataque=0.1))], inicio, vol, pan)


def rolinha(inicio=0.0, vol=0.8, pan=-0.1, notas=(610, 560, 600, 520)):
    """Rolinha: arrulho grave, calmo ("fo-go-pa-gou")."""
    h = dict(harm=(1, 0.35, 0.08), ataque=0.3, vibrato=(9, 0.01))
    return frase([(0 if i == 0 else 0.07, voz([(0, f * 1.04), (1, f)], 0.2 if i < len(notas) - 1 else 0.34, **h))
                  for i, f in enumerate(notas)], inicio, vol, pan)


def coruja(inicio=0.0, vol=0.8, pan=0.0, n=2, f=430):
    """Coruja: pio grave e suave."""
    h = dict(harm=(1, 0.12), ataque=0.35, vibrato=(5, 0.008))
    return frase([(0 if i == 0 else 0.15, voz([(0, f), (0.3, f * 1.03), (1, f * 0.9)], 0.38, **h)) for i in range(n)],
                 inicio, vol, pan)


def quero_quero(inicio=0.0, vol=0.8, pan=0.0, n=2):
    """Quero-quero: alarme áspero repetido."""
    h = dict(harm=(1, 0.6, 0.45, 0.3, 0.15), aspero=0.45, ataque=0.05)
    return frase([(0 if i == 0 else 0.06, voz([(0, 2500), (0.2, 2650), (1, 2000)], 0.15, **h)) for i in range(n)],
                 inicio, vol, pan)


def joao_de_barro(inicio=0.0, vol=0.7, pan=0.0, n=14, desce=True):
    """João-de-barro: trinado que acelera e desce."""
    partes, t = [], inicio
    for i in range(n):
        x = i / max(1, n - 1)
        f = 3500 - 1100 * x if desce else 2400 + 1100 * x
        partes.append((t, voz([(0, f * 1.1), (1, f * 0.92)], 0.05, harm=(1, 0.3, 0.1), ataque=0.1), vol, pan))
        t += 0.11 - 0.055 * x
    return partes


def sanhaco(inicio=0.0, vol=0.7, pan=0.0, sobe=True):
    """Sanhaço: assobio curto, subindo ou descendo."""
    pts = [(0, 2400), (1, 3600)] if sobe else [(0, 3600), (1, 2400)]
    return frase([(0, voz(pts, 0.16, harm=(1, 0.1), ataque=0.2)),
                  (0.03, voz([(0, pts[1][1]), (1, pts[1][1] * 1.02)], 0.09, harm=(1, 0.1), ataque=0.2))],
                 inicio, vol, pan)


def pica_pau(inicio=0.0, vol=0.9, pan=-0.2, n=12, ritmo=17):
    """Pica-pau: batidas na madeira."""
    partes = []
    for i in range(n):
        d = 0.03
        t = np.arange(int(d * SR)) / SR
        bat = (rng.normal(0, 0.5, t.size) + np.sin(2 * np.pi * 1150 * t) + 0.5 * np.sin(2 * np.pi * 620 * t)) \
            * np.exp(-t * 170)
        partes.append((inicio + i / ritmo, bat, vol * (1 - 0.4 * i / n), pan))
    return partes


SONS = {}


def som(nome, pico=-6.0, reverb=True):
    def reg(fn):
        SONS[nome] = (fn, pico, reverb)
        return fn
    return reg


# Início e fim de sessão: sabiá sobre um acorde de sino; rolinha no fim de tarde
@som("desktop-login", -5)
def _():
    sinos = [(i * 0.14, sino(N[n], 2.4, 0.7, 1.4), 0.4, -0.4 + 0.27 * i) for i, n in enumerate(("C5", "E5", "G5", "C6"))]
    return montar(sinos + [(0, sino(N["C4"], 2.6, 0.3, 1.1), 0.25, 0)] + sabia(0.55, 0.85) + gaturamo(1.45, 0.5))


@som("desktop-logout", -6)
def _():
    return montar(rolinha(0, 0.9) + [(0.1, sino(N["G4"], 2.0, 0.4, 1.6), 0.25, 0)])


@som("service-login", -7)
def _():
    return montar(tico_tico())


@som("service-logout", -7)
def _():
    return montar(tico_tico(desce=True))


@som("bell-window-system", -10)
def _():
    return montar(beija_flor(n=2))


@som("dialog-information", -8)
def _():
    return montar(bem_te_vi(completo=False, vol=0.7))


@som("dialog-question", -8)
def _():
    return montar(frase([(0, voz([(0, 2200), (0.6, 2350), (1, 3200)], 0.3, harm=(1, 0.07), vibrato=(24, 0.006)))]))


@som("dialog-warning", -6)
def _():
    return montar(bem_te_vi())


@som("dialog-warning-auth", -7)
def _():
    return montar(gaturamo())


@som("dialog-error", -6)
def _():
    return montar(quero_quero(n=2))


@som("dialog-error-serious", -5)
def _():
    return montar(quero_quero(n=4))


@som("message-new-instant", -7)
def _():
    return montar(gaturamo(vol=0.8)[:2] + beija_flor(0.2, 0.4))


@som("message-highlight", -7)
def _():
    return montar(trinado(n=8))


@som("message-attention", -6)
def _():
    return montar(trinado(n=8) + trinado(0.65, n=8, de=3000, para=3900))


@som("message-sent-instant", -11)
def _():
    return montar(beija_flor(sobe=True))


@som("message-contact-in", -9)
def _():
    return montar(sanhaco(sobe=True))


@som("message-contact-out", -9)
def _():
    return montar(sanhaco(sobe=False))


@som("completion-success", -7)
def _():
    return montar(trinado(n=7, de=2600, para=3800, ritmo=20))


@som("outcome-success", -6)
def _():
    return montar(trinado(n=9, de=2600, para=3900, ritmo=20) + sabia(0.5, 0.7, alto=1.1))


@som("completion-fail", -7)
def _():
    return montar(rolinha(notas=(560, 500)))


@som("outcome-failure", -6)
def _():
    return montar(coruja(n=2, f=400))


@som("completion-partial", -8)
def _():
    return montar(tico_tico()[:2])


@som("completion-rotation", -14)
def _():
    return montar(beija_flor(vol=0.5))


@som("device-added", -8)
def _():
    return montar(sanhaco(sobe=True, pan=-0.2))


@som("device-removed", -8)
def _():
    return montar(sanhaco(sobe=False, pan=0.2))


@som("power-plug", -8)
def _():
    return montar(joao_de_barro(n=8, desce=False))


@som("power-unplug", -8)
def _():
    return montar(joao_de_barro(n=8, desce=True))


@som("battery-low", -6)
def _():
    return montar(coruja(n=1))


@som("battery-caution", -5)
def _():
    return montar(coruja(n=3, f=410))


@som("audio-volume-change", -16, reverb=False)
def _():
    return montar([(0, sino(N["E6"], 0.12, 0.3, 30), 1, 0)])


@som("button-pressed", -18, reverb=False)
def _():
    return montar([(0, clique(0.02, 2400), 1, 0)])


@som("button-pressed-modifier", -18, reverb=False)
def _():
    return montar([(0, clique(0.02, 1800), 1, 0)])


@som("trash-empty", -7)
def _():
    return montar(pica_pau(n=10) + [(0.1, sopro(0.45, 500, 3500), 0.3, 0.3)])


@som("screen-capture", -9, reverb=False)
def _():
    return montar([(0, clique(0.03, 3000), 1, -0.1), (0.07, clique(0.04, 2000), 0.9, 0.1)])


@som("alarm-clock-elapsed", -5)
def _():
    return montar(sabia(0, 0.8) + bem_te_vi(0.9) + sabia(1.6, 0.8, alto=1.08) + bem_te_vi(2.5))


@som("phone-incoming-call", -5)
def _():
    return montar(joao_de_barro(0, 0.8, -0.3) + joao_de_barro(0.15, 0.6, 0.3, n=12) + joao_de_barro(2.0, 0.8, -0.3))


@som("media-insert-request", -8)
def _():
    return montar(tico_tico()[:2] + sanhaco(0.25))


# eventos que reusam outro som (como o Ocean faz)
LINKS = {
    "bell": "bell-window-system",
    "theme-demo": "desktop-login",
    "complete": "completion-success",
    "battery-full": "outcome-success",
    "complete-media-burn": "outcome-success",
    "complete-media-error": "completion-partial",
    "dialog-error-critical": "dialog-error-serious",
    "game-over-winner": "outcome-success",
    "game-over-loser": "outcome-failure",
    "network-connectivity-established": "device-added",
    "network-connectivity-lost": "device-removed",
    "camera-shutter": "screen-capture",
    "suspend-error": "dialog-error",
    "window-attention": "message-attention",
    "message": "message-new-instant",
    "message-new-email": "message-new-instant",
}

INDEX = """[Sound Theme]
Name=Gurim
Name[pt_BR]=Gurim
Comment=Gurim OS sound theme: Brazilian bird calls, as the gaturamo imitates them
Comment[pt_BR]=Sons do Gurim OS: cantos de aves brasileiras, como o gaturamo imita
Inherits=ocean,freedesktop
Directories=stereo
Example=theme-demo

[stereo]
OutputProfile=stereo
"""


def gravar_wav(caminho, x):
    dados = (np.clip(x, -1, 1) * 32767).astype("<i2")
    with wave.open(caminho, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(dados.tobytes())


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    saida = sys.argv[1]
    estereo = os.path.join(saida, "stereo")
    os.makedirs(estereo, exist_ok=True)
    with open(os.path.join(saida, "index.theme"), "w", encoding="utf-8") as f:
        f.write(INDEX)
    with tempfile.TemporaryDirectory() as tmp:
        for nome, (fn, pico, reverb) in SONS.items():
            x = finalizar(fn(), pico, reverb)
            wav = os.path.join(tmp, nome + ".wav")
            gravar_wav(wav, x)
            oga = os.path.join(estereo, nome + ".oga")
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", wav, "-c:a", "libvorbis", "-q:a", "5",
                            "-map_metadata", "-1", "-fflags", "+bitexact", "-flags:a", "+bitexact",
                            "-f", "ogg", oga], check=True)
    for nome, alvo in LINKS.items():
        p = os.path.join(estereo, nome + ".oga")
        if os.path.lexists(p):
            os.remove(p)
        os.symlink(alvo + ".oga", p)
    print(f"sons do Gurim: {len(SONS)} sons e {len(LINKS)} atalhos em {estereo}")


if __name__ == "__main__":
    main()
