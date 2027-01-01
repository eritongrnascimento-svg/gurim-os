"""O motor caiu: guarda o log e religa, no máximo 3 vezes por minuto. Não abre janela nem usa o áudio."""
import tempfile, types
from pathlib import Path
import gi
gi.require_version("Gtk", "3.0")
from painel import Recursos as Painel

class Falso:
    recuperar_motor = Painel.recuperar_motor
    def __init__(self, base):
        self.base, self.quedas, self.ligou, self.desligou, self.texto = base, [], 0, [], ""
        self.estado = types.SimpleNamespace(set_text=lambda t: setattr(self, "texto", t))
    def ligar(self):
        self.ligou += 1
    def desligar(self, guardar=True):
        self.desligou.append(guardar)

with tempfile.TemporaryDirectory() as pasta:
    base = Path(pasta)
    log = base / "log"
    log.write_text("Processing too slow!\n")
    p = Falso(base / "cfg")
    for _ in range(4):
        p.recuperar_motor(log, -6)
    assert p.ligou == 3 and p.desligou == [False] * 4, (p.ligou, p.desligou)
    assert "várias vezes" in p.texto
    assert "código -6" in (p.base / "ultima-falha.log").read_text()
    p.quedas = [q - 61 for q in p.quedas]
    p.recuperar_motor(base / "sumiu", 1)
    assert p.ligou == 4
print("recuperação do motor: ok")
