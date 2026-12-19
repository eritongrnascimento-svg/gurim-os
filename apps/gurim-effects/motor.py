"""Processamento local em blocos. Nenhum acesso a dispositivos."""
import subprocess
import sys

PERFIS = {
    "Gurim Live": ("Para chamadas e gravações com ruído constante.", 10, 2, 4, True),
    "Voz natural": ("Preserva respirações e falas suaves em ambientes calmos.", 4, 1, 2, False),
    "Ambiente ruidoso": ("Atenua ventiladores e chiado. Pode alterar o timbre.", 18, 3, 4, True),
    "Filmes e diálogos": ("Destaca a fala e suaviza diferenças de volume.", 0, 3, 2, True),
    "Música": ("Reforça levemente os graves e preserva a dinâmica.", 0, 0, 0, False),
}

def cadeia(perfil, ruido, clareza, ganho, comprimir):
    voz = perfil in list(PERFIS)[:3]
    filtros = ["aresample=48000"]
    if voz:
        filtros.append("highpass=f=75")
    if ruido:
        filtros.append(f"afftdn=nr={ruido}:nf=-35:tn=0:gs=5")
    if voz and perfil != "Voz natural":
        filtros.append("agate=threshold=0.003162:range=0.17783:ratio=2:attack=5:release=200")
    if perfil == "Música":
        filtros.append("bass=f=100:g=2")
    if clareza:
        filtros.append(f"equalizer=f=3000:t=q:w=1:g={clareza}")
    if comprimir:
        filtros.append("acompressor=threshold=0.1:ratio=3.5:attack=15:release=120")
    filtros.extend([f"volume={ganho}dB", "alimiter=limit=0.89125:attack=5:release=50:level=0:latency=1"])
    return ",".join(filtros)

BASE = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-protocol_whitelist", "file,pipe"]
def arquivo(origem, destino, filtros):
    return BASE + ["-i", str(origem), "-map", "0:a:0", "-af", filtros,
                   "-c:a", "pcm_s24le", "-f", "wav", "-y", str(destino)]

if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser(description="PCM f32le, 48 kHz, entrada e saída por pipes")
    p.add_argument("perfil", choices=PERFIS)
    p.add_argument("--canais", choices=["1","2"], default="1")
    a = p.parse_args()
    fmt = ["-f","f32le","-ar","48000","-ac",a.canais]
    sys.exit(subprocess.call(BASE + fmt + ["-probesize","32","-analyzeduration","0","-i","pipe:0",
        "-af",cadeia(a.perfil,*PERFIS[a.perfil][1:])] + fmt + ["-flush_packets","1","pipe:1"]))
