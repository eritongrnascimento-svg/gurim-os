"""As placas são descobertas pelo PipeWire. Este teste não altera um mixer físico."""
from unittest.mock import patch
import auto_mute

placas={
    "analogica":{"device.api":"alsa","api.alsa.pcm.card":"2"},
    "hdmi":{"device.api":"alsa","alsa.card":"1"},
    "bluetooth":{"device.api":"bluez5","alsa.card":"2"},
    "virtual":{"alsa.card":"2"},
}
estados={"2":"Speaker Only"}
mudancas=[]

def consultar(_):
    return [{"name":nome,"properties":props} for nome,props in placas.items()]

def mixer(placa,acao,*valores):
    if placa not in estados:
        return ""
    if acao=="sset":
        mudancas.append((placa,valores[0]))
        estados[placa]=valores[0]
    return f"  Items: 'Disabled' 'Speaker Only' 'Line Out+Speaker'\n  Item0: '{estados[placa]}'"

with patch.object(auto_mute,"listar",consultar),patch.object(auto_mute,"amixer",mixer):
    assert auto_mute.ler_auto_mute("analogica").placa=="2"
    assert auto_mute.ler_auto_mute("hdmi") is None
    assert auto_mute.ler_auto_mute("bluetooth") is None
    assert auto_mute.ler_auto_mute("virtual") is None
    assert not mudancas
    desligado=auto_mute.configurar_auto_mute("analogica",False)
    assert not desligado.ativo
    restaura=auto_mute.configurar_auto_mute("analogica",True,"Speaker Only")
    assert restaura.ativo and restaura.atual=="Speaker Only"
    assert mudancas==[("2","Disabled"),("2","Speaker Only")]
print("Placa ALSA correta, leitura sem escrita e restauração do modo anterior confirmadas.")
