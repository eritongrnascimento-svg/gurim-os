"""Roteamento global temporário e exceções por aplicativo."""
import json
import subprocess
from gi.repository import GLib
from sessao import listar, ajustar, executar

ROTAS = (("source", "source-output", "gurim.effects.mic"),)
ERROS = (OSError, ValueError, subprocess.TimeoutExpired)

def interno(obj):
    props = obj.get("properties") or {}
    node = props.get("node.name", "")
    binario = props.get("application.process.binary", "").lower()
    categoria = str(props.get("media.category") or "").lower()
    if "ilha" in (binario, props.get("application.id"), props.get("application.name","").lower()):
        return True
    return (node.startswith("gurim.effects.") or binario in ("pipewire", "gurim-pipewire", "jamesdsp", "jamesdsp-pipewire")
            or categoria in ("filter", "monitor"))

def chave(tipo, obj):
    props = obj.get("properties") or {}
    ident = props.get("application.id") or props.get("application.process.binary")
    if not ident or interno(obj):
        return None
    return tipo + "/" + ident

def identidade(tipo, obj):
    props = obj.get("properties") or {}
    return tipo, obj["index"], props.get("object.serial"), obj.get("client")

class Regras:
    def __init__(self, base, estado):
        self.arq = base / "rotas.json"
        self.arq_volumes = base / "volumes-app.json"
        self.volumes_originais = {}
        self.estado = estado
        self.timer = None
        self.padroes = {}
        self.originais = {}
        self.vistos = set()
        self.ignorados = set()
        self.movidos = {}
        self.alvos = {}
        self.falhas = set()
        try:
            d = json.loads(self.arq.read_text())
            self.rotas = {k:v for k,v in d.items() if type(v) is bool} if isinstance(d, dict) else {}
        except (OSError, ValueError):
            self.rotas = {}

        try:
            d = json.loads(self.arq_volumes.read_text())
            self.volumes = {k:v for k,v in d.items() if type(v) is int and 0 <= v <= 100} if isinstance(d,dict) else {}
        except (OSError,ValueError):
            self.volumes = {}

    def gravar_volume(self, app, volume):
        if volume is None:
            self.volumes.pop(app,None)
        else:
            self.volumes[app]=volume
        try:
            self.arq_volumes.parent.mkdir(parents=True,exist_ok=True)
            self.arq_volumes.write_text(json.dumps(self.volumes))
            self.estado.set_text("Volume próprio salvo." if volume is not None else "Aplicativo segue o volume global.")
        except OSError as erro:
            self.estado.set_text(str(erro)[:140])

    def volume_app(self, app, indice, volume):
        self.gravar_volume(app,volume)
        self.vistos = {k for k in self.vistos if k[0] != "source-output" or k[1] != indice}
        self.acompanhar()

    def salvar(self, seletor, chave_app):
        escolha = seletor.get_active()
        if escolha == 0:
            self.rotas.pop(chave_app, None)
        else:
            self.rotas[chave_app] = escolha == 2
        try:
            self.arq.parent.mkdir(parents=True, exist_ok=True)
            self.arq.write_text(json.dumps(self.rotas))
            self.vistos.clear()
            self.estado.set_text("Regra de roteamento salva.")
        except OSError as erro:
            self.estado.set_text(str(erro)[:110])

    def iniciar(self, alvos):
        self.alvos = dict(zip(("source", "sink"), alvos))
        for lado, fluxo, virtual in ROTAS:
            dispositivos = listar(lado + "s")
            nomes = {d["index"]: d["name"] for d in dispositivos}
            if virtual not in nomes.values():
                return False
            if self.alvos[lado] not in nomes.values():
                raise ValueError("O dispositivo selecionado foi desconectado.")
        for lado, fluxo, virtual in ROTAS:
            nomes = {d["index"]: d["name"] for d in listar(lado + "s")}
            anterior = executar("pactl", "get-default-" + lado).strip()
            if anterior and not anterior.startswith("gurim.effects."):
                self.padroes[lado] = anterior
            else:
                self.padroes[lado] = self.alvos[lado]
            for obj in listar(fluxo + "s"):
                k = identidade(fluxo, obj)
                if interno(obj) or str(nomes.get(obj.get(lado), "")).endswith(".monitor"):
                    self.ignorados.add(k)
                    continue
                self.originais[k] = nomes.get(obj.get(lado))
        try:
            for lado, _, virtual in ROTAS:
                executar("pactl", "set-default-" + lado, virtual)
            self.verificar()
        except ERROS:
            self.parar()
            raise
        self.timer = GLib.timeout_add(1500, self.acompanhar)
        return True

    def acompanhar(self):
        try:
            self.verificar()
        except ERROS:
            self.estado.set_text("Não foi possível atualizar as rotas de áudio.")
        return True

    def verificar(self):
        vistos = set()
        falhas = set()
        for lado, fluxo, virtual in ROTAS:
            nomes = {d["index"]: d["name"] for d in listar(lado + "s")}
            for obj in listar(fluxo + "s"):
                k = identidade(fluxo, obj)
                if k in self.ignorados or interno(obj):
                    continue
                atual = nomes.get(obj.get(lado))
                if atual is None or atual.endswith(".monitor"):
                    continue
                if k in self.vistos:
                    vistos.add(k)
                    continue
                app = chave(fluxo,obj)
                encaminhar = self.rotas.get(app, True)
                volume = self.volumes.get(app) if lado=="source" and encaminhar else None
                destino = virtual if encaminhar else self.alvos[lado]
                try:
                    if destino != atual:
                        self.originais.setdefault(k, atual if not atual.startswith("gurim.effects.") else None)
                        ajustar(fluxo,obj["index"],destino)
                        self.movidos[k] = destino
                    if lado == "source":
                        if volume is not None:
                            nivel = next(iter((obj.get("volume") or {}).values()),{}).get("value_percent","100%")
                            self.volumes_originais.setdefault(k,nivel)
                            ajustar(fluxo,obj["index"],f"{volume}%",True)
                        elif k in self.volumes_originais:
                            ajustar(fluxo,obj["index"],self.volumes_originais.pop(k),True)
                except ERROS:
                    falhas.add(k)
                    continue
                vistos.add(k)
        self.vistos = vistos
        if falhas and falhas != self.falhas:
            self.estado.set_text("Efeitos globais ativos. Alguns fluxos recusaram a mudança de rota.")
        self.falhas = falhas

    def parar(self):
        if self.timer is not None:
            GLib.source_remove(self.timer)
            self.timer = None
        ok = True
        for lado, fluxo, virtual in ROTAS:
            if lado not in self.padroes:
                continue
            try:
                nomes = {d["index"]: d["name"] for d in listar(lado + "s")}
                disponiveis = set(nomes.values())
                anterior = self.padroes[lado]
                fisico = self.alvos[lado]
                atual_padrao = executar("pactl","get-default-" + lado).strip()
                fallback = next((n for n in (anterior, fisico, atual_padrao)
                                 if n in disponiveis and not n.startswith("gurim.effects.")), None)
                fluxos = listar(fluxo + "s")
                if atual_padrao == virtual and fallback:
                    executar("pactl","set-default-" + lado, fallback)
                for obj in fluxos:
                    k = identidade(fluxo,obj)
                    if k in self.ignorados or interno(obj):
                        continue
                    atual = nomes.get(obj.get(lado))
                    original = self.originais.get(k)
                    destino = original if original in disponiveis and not original.startswith("gurim.effects.") else fallback
                    if k in self.volumes_originais:
                        try:
                            ajustar(fluxo,obj["index"],self.volumes_originais[k],True)
                        except ERROS:
                            ok = False
                    if destino and destino != atual and (atual == virtual or (k in self.movidos and atual == self.movidos[k])):
                        try:
                            ajustar(fluxo,obj["index"],destino)
                        except ERROS as erro:
                            if any(identidade(fluxo, item) == k for item in listar(fluxo + "s")):
                                print(f"Gurim Effects: não restaurou {fluxo} {obj['index']} para {destino}: {erro}", flush=True)
                                ok = False
            except ERROS as erro:
                print(f"Gurim Effects: não restaurou padrão {lado}: {erro}", flush=True)
                ok = False
        self.padroes.clear()
        self.originais.clear()
        self.vistos.clear()
        self.ignorados.clear()
        self.movidos.clear()
        self.volumes_originais.clear()
        self.falhas.clear()
        return ok
