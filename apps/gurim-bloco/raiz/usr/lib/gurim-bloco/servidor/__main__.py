"""Inicia o servidor:  python -m servidor   (dentro da pasta do site)  ou  python iniciar_servidor.py

Variáveis (servidor/.env): HOST (padrão 127.0.0.1), PORTA (padrão 8771), SITE_URL, SITE_DADOS.
"""
import uvicorn

from . import config
from .app import criar_app

if __name__ == "__main__":
    config.carregar_env()
    uvicorn.run(criar_app(), host=config.get("HOST", "127.0.0.1"), port=int(config.get("PORTA", "8771")),
                proxy_headers=True, forwarded_allow_ips="127.0.0.1")
