"""Senhas (scrypt), sessões, criptografia de segredos guardados no banco e limite de tentativas."""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import threading
import time
from datetime import datetime, timedelta, timezone

from . import config

DIAS_SESSAO = 14


def hash_senha(senha: str) -> str:
    sal = secrets.token_bytes(16)
    h = hashlib.scrypt(senha.encode("utf-8"), salt=sal, n=2 ** 14, r=8, p=1, dklen=32)
    return "scrypt$" + base64.b64encode(sal).decode() + "$" + base64.b64encode(h).decode()


def confere_senha(senha: str, guardado: str) -> bool:
    try:
        _, sal, h = guardado.split("$")
        calc = hashlib.scrypt(senha.encode("utf-8"), salt=base64.b64decode(sal), n=2 ** 14, r=8, p=1, dklen=32)
        return hmac.compare_digest(calc, base64.b64decode(h))
    except Exception:
        return False


def senha_fraca(senha: str) -> str | None:
    if len(senha or "") < 8:
        return "A senha precisa ter pelo menos 8 caracteres."
    if senha.isdigit() or senha.isalpha():
        return "Misture letras e números na senha."
    return None


def novo_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def expira(dias: int = DIAS_SESSAO) -> str:
    return (datetime.now(timezone.utc) + timedelta(days=dias)).isoformat(timespec="seconds")


# ── segredos guardados no banco (tokens de pagamento, senha de e-mail…) ─────
def _fernet():
    from cryptography.fernet import Fernet

    arq = config.dados() / "chave-segredos.key"      # fora da pasta pública; faça backup junto com o banco
    if not arq.exists():
        arq.write_bytes(Fernet.generate_key())
    return Fernet(arq.read_bytes())


def cifrar(texto: str | None) -> str | None:
    return _fernet().encrypt(texto.encode()).decode() if texto else None


def decifrar(cifrado: str | None) -> str | None:
    return _fernet().decrypt(cifrado.encode()).decode() if cifrado else None


def mascara(texto: str | None) -> str:
    t = texto or ""
    return (t[:4] + "…" + t[-4:]) if len(t) > 10 else ("•" * len(t))


# ── limite de tentativas (login, formulários públicos) ──────────────────────
class Limite:
    """Janela deslizante em memória: `permitido(chave)` devolve False depois de `maximo` tentativas em `janela_s`."""

    def __init__(self, maximo: int, janela_s: int):
        self.maximo, self.janela = maximo, janela_s
        self._marcas: dict[str, list[float]] = {}
        self._trava = threading.Lock()

    def permitido(self, chave: str) -> bool:
        agora = time.monotonic()
        with self._trava:
            marcas = [t for t in self._marcas.get(chave, []) if agora - t < self.janela]
            if len(marcas) >= self.maximo:
                self._marcas[chave] = marcas
                return False
            marcas.append(agora)
            self._marcas[chave] = marcas
            return True

    def limpar(self) -> None:
        with self._trava:
            self._marcas.clear()


falhas_login = Limite(maximo=8, janela_s=15 * 60)
envios_publicos = Limite(maximo=20, janela_s=60 * 60)


# ── primeiro acesso: código impresso no log, exigido quando o acesso não é local ──
def codigo_configuracao() -> str:
    arq = config.dados() / "CODIGO-PRIMEIRO-ACESSO.txt"
    if not arq.exists():
        arq.write_text(f"{secrets.randbelow(10 ** 8):08d}\n", encoding="utf-8")
    return arq.read_text(encoding="utf-8").strip()


def apagar_codigo_configuracao() -> None:
    (config.dados() / "CODIGO-PRIMEIRO-ACESSO.txt").unlink(missing_ok=True)
