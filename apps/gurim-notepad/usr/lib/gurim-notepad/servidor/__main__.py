"""Inicia o servidor do Gurim NotePad: python iniciar_servidor.py (porta em config.porta())."""
import uvicorn

from . import config
from .app import criar_app

if __name__ == "__main__":
    uvicorn.run(criar_app(), host="127.0.0.1", port=config.porta(), proxy_headers=False, access_log=False)
