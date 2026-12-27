"""O servidor da janela do Gurim NotePad. Quem o abre é a janela, com uma chave própria (servidor_privado.py)."""
from servidor_privado import servir

from .app import criar_app

if __name__ == "__main__":
    servir(criar_app)
