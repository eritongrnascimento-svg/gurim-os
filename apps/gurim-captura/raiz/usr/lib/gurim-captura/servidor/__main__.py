"""Inicia o servidor:  python -m servidor   (dentro da pasta do site)  ou  python iniciar_servidor.py

Variáveis (servidor/.env): HOST (padrão 127.0.0.1), PORTA (padrão 8765), SITE_URL, SITE_DADOS.
"""
import uvicorn

from . import config
from .app import criar_app

if __name__ == "__main__":
    config.carregar_env()
    # Só este computador. Sem proxy: um cabeçalho forjado não muda o endereço de quem chama.
    uvicorn.run(criar_app(), host=config.get("HOST", "127.0.0.1"), port=int(config.get("PORTA", "8765")),
                proxy_headers=False)
