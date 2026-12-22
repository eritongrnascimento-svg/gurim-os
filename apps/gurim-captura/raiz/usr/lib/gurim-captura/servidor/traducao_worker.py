"""Motor Bergamot. Quem inicia este arquivo é o Python 3.10 da tradução.

Ele não busca catálogos na rede. Os modelos já estão na pasta do idioma.
"""
from __future__ import annotations

import json
import sys
import types
from pathlib import Path

BASE = Path.home() / ".local/share/gurim-captura/traducao/modelos"


def carregar_nativo():
    raiz = Path(sys.prefix) / "lib" / f"python{sys.version_info.major}.{sys.version_info.minor}" / "site-packages" / "bergamot"
    if "bergamot" not in sys.modules:
        pacote = types.ModuleType("bergamot")
        pacote.__path__ = [str(raiz)]
        pacote.__package__ = "bergamot"
        sys.modules["bergamot"] = pacote
    from bergamot import _bergamot

    return _bergamot


class Motor:
    def __init__(self) -> None:
        nativo = carregar_nativo()
        self.nativo = nativo
        self.servico = nativo.Service(nativo.ServiceConfig(numWorkers=2, logLevel="off"))
        self.opcoes = nativo.ResponseOptions(alignment=False, qualityScores=False, HTML=False)
        self.modelos: dict[str, object] = {}

    def modelo(self, caminho: str):
        pasta = Path(caminho).resolve()
        if pasta.name != "config.yml" or BASE.resolve() not in pasta.parents or not pasta.is_file():
            raise RuntimeError("O modelo pedido não está na pasta de idiomas.")
        chave = str(pasta)
        if chave not in self.modelos:
            self.modelos[chave] = self.servico.modelFromConfigPath(chave)
        return self.modelos[chave]

    def traduzir(self, texto: str, caminhos: list[str]) -> str:
        if not str(texto).strip() or not caminhos:
            return texto
        if len(caminhos) > 2:
            raise RuntimeError("A tradução usa um ou dois modelos.")
        modelos = [self.modelo(caminho) for caminho in caminhos]
        frases = self.nativo.VectorString([texto])
        if len(modelos) == 1:
            respostas = self.servico.translate(modelos[0], frases, self.opcoes)
        else:
            respostas = self.servico.pivot(modelos[0], modelos[1], frases, self.opcoes)
        return next(iter(respostas)).target.text


def responder(dados: dict) -> None:
    print(json.dumps(dados, ensure_ascii=False), flush=True)


def main() -> int:
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    motor = None
    responder({"pronto": True})
    for linha in sys.stdin:
        linha = linha.strip()
        if not linha:
            continue
        try:
            pedido = json.loads(linha)
        except json.JSONDecodeError:
            responder({"erro": "Pedido inválido."})
            continue
        if pedido.get("op") == "sair":
            return 0
        try:
            if motor is None:
                motor = Motor()
            texto = motor.traduzir(str(pedido.get("texto") or ""), list(pedido.get("modelos") or []))
            responder({"texto": texto})
        except Exception as exc:
            responder({"erro": str(exc) or exc.__class__.__name__})
    return 0


if __name__ == "__main__":
    sys.exit(main())
