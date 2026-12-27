"""O servidor da janela do Gurim Captura. Quem o abre é servidor/janela.py, com uma chave própria (servidor_privado.py)."""
import time

from servidor_privado import servir

from . import config, gravacao
from .app import criar_app

if __name__ == "__main__":
    config.carregar_env()
    gravacao._garantir_sinal()        # Print Screen para a gravação por este sinal; só a linha principal pode ligá-lo
    servir(criar_app)
    # A janela fechou. Uma gravação em andamento termina normalmente, pelo Esc, pelo Print Screen ou pelo fim dela.
    while gravacao.estado()["gravando"] or gravacao.em_andamento():
        time.sleep(0.4)
