from grafo import grafo_saida
import tempfile,sys,time
from pathlib import Path
import cairo
import efeitos
from efeitos import Gtk,TEMAS
config=tempfile.TemporaryDirectory()
efeitos.PREF=Path(config.name)/"tema"
Gtk.Settings.get_default().set_property("gtk-enable-animations",False)
w,p=efeitos.janela()
w.show_all()
for i,nome in enumerate(TEMAS):
    p.botoes[nome].set_active(True)
    p.menta.set_active(nome=="Céu")
    for j,aba in enumerate(("Microfone","Saída do sistema")):
        p.paginas.set_visible_child_name(aba)
        p.redes[1].set_active(True)
        p.curva(Gtk.Button(label="Diálogos"))
        assert "rede3" in p.gerar() and any(n["name"]=="eq2000" for n in grafo_saida(p.dados())["nodes"])
        for _ in range(8):
            while Gtk.events_pending():
                Gtk.main_iteration_do(False)
            time.sleep(.01)
        surf=cairo.ImageSurface(cairo.FORMAT_ARGB32,w.get_allocated_width(),w.get_allocated_height())
        w.draw(cairo.Context(surf))
        surf.write_to_png(sys.argv[1]+f"/tema{i}-{j}.png")
assert efeitos.PREF.read_text()=="Claro"
from grafo import VOZ,PADRAO
p.modo.set_active(1)
for i in range(1,len(VOZ)+1):
    p.perfil.set_active(i)
    p.gerar()
p.resolucao.set_active(1)
assert len(p.ganhos)==31
p.ganhos[30].set_value(4)
assert any(n["name"]=="eq20000" for n in grafo_saida(p.dados())["nodes"])
p.carregar(PADRAO)
assert p.dados()==PADRAO
for j,aba in enumerate(("Microfone","Saída do sistema","Aplicativos","Monitor","Ajustes")):
    p.paginas.set_visible_child_name(aba)
    p.botoes["Céu"].set_active(True)
    p.menta.set_active(True)
    for _ in range(6):
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        time.sleep(.02)
    surf=cairo.ImageSurface(cairo.FORMAT_ARGB32,w.get_allocated_width(),w.get_allocated_height())
    w.draw(cairo.Context(surf))
    surf.write_to_png(sys.argv[1]+f"/av{j}.png")
import painel
painel.dispositivos=lambda t:[("teste."+t,"Teste")]
painel.listar=lambda t:[{"properties":{"application.name":"Teste","application.id":"teste"},"index":23},
    {"properties":{"application.name":"ilha","application.id":"ilha"},"index":24}] if t.endswith(("inputs","outputs")) else []
acoes=[]
painel.ajustar=lambda *a:acoes.append(a)
p.apps_exp.set_expanded(True)
p.atualizar()
assert len(p.lista.get_children())==2
assert "Dispositivos" == p.paginas.child_get_property(p.paginas.get_child_by_name("Aplicativos"),"title")
assert p.volume_mic.get_value() == 70
p.lista.get_children()[1].get_children()[2].clicked()
assert acoes==[("source-output",23,"teste.sources")]
p.lista.get_children()[1].get_children()[4].set_active(2)
assert p.regras.rotas=={"source-output/teste":True}
print("Telas, perfis e fluxos simulados OK")

p.loudness.set_active(True)
assert p.dados()["loudness"]
assert not p.faixas.get_sensitive()
from grafo import grafo_saida
assert grafo_saida(p.dados())["nodes"][0]["label"]=="gurim_loudness"
p.loudness.set_active(False)
assert p.faixas.get_sensitive()
assert grafo_saida(p.dados())["nodes"][0]["label"]!="gurim_loudness"

padrao=["teste.segunda"]
mudancas=[]
painel.saida_padrao=lambda:padrao[0]
painel.dispositivos=lambda tipo: ([("teste.primeira","Primeira"),("teste.segunda","Segunda")]
    if tipo=="sinks" else [("teste.sources","Teste")])
def definir_teste(nome):
    mudancas.append(nome)
    padrao[0]=nome
painel.definir_saida_padrao=definir_teste
p.atualizar()
assert p.disps[1].get_active_id()=="teste.segunda"
assert not mudancas
p.disps[1].set_active_id("teste.primeira")
assert mudancas==["teste.primeira"]
assert w.get_icon() is not None

trocas_dsp=[]
p.sessao.proc=object()
p.ativos=["teste.sources","teste.primeira"]
p.dsp_saida={"nodes":[]}
p.saida_direta.parar=lambda:trocas_dsp.append("retirar")
p.saida_direta.ligar=lambda nome,*_:trocas_dsp.append(nome)
p.disps[1].set_active_id("teste.segunda")
assert mudancas==["teste.primeira","teste.segunda"]
assert trocas_dsp==["retirar","teste.segunda"]
assert p.ativos[1]=="teste.segunda"
p.sessao.proc=None
print("Ícone, sincronização do padrão e migração do DSP OK")

from auto_mute import AutoMute
auto_alterado=[]
estado_mixer=AutoMute("2","Enabled",("Enabled","Disabled"))
painel.ler_auto_mute=lambda nome:estado_mixer if nome=="teste.segunda" else None
def configurar_teste(nome,ativo,anterior):
    auto_alterado.append((nome,ativo,anterior))
    return AutoMute("2","Enabled" if ativo else "Disabled",("Enabled","Disabled"))
painel.configurar_auto_mute=configurar_teste
p.atualizar()
assert p.auto_mute.get_active() and p.auto_mute.get_sensitive()
assert not auto_alterado
p.auto_mute.set_active(False)
assert auto_alterado==[("teste.segunda",False,"Enabled")]
p.disps[1].set_active_id("teste.primeira")
assert not p.auto_mute.get_sensitive()
assert len(auto_alterado)==1
print("Auto-Mute lê a placa e escreve apenas após ação explícita na caixa.")

p.paginas.set_visible_child_name("Microfone")
p.menu_sobre.clicked()
assert p.paginas.get_visible_child_name()=="Sobre"
pagina=p.paginas.get_visible_child()
cartao=pagina.get_child().get_child().get_children()[0]
nomes=[c.get_text() for c in cartao.get_children() if isinstance(c,Gtk.Label)]
assert "Desenvolvido por Ériton Nascimento" in nomes
assert "Versão "+painel.VERSAO in nomes
print("Aba Sobre, versão e crédito OK.")

class BandejaTeste:
    def __init__(self, abrir, estado, itens=None):
        self.registrada=True
        self.abrir=abrir
        estado(True)
    def fechar(self):
        self.registrada=False
painel.BandejaPlasma=BandejaTeste
p.preferencia_bandeja=Path(config.name)/"bandeja"
p.bandeja.set_active(True)
assert p.preferencia_bandeja.read_text()=="1" and p.icone.registrada
p.fechar_bandeja()
p.bandeja.set_active(False)
assert p.preferencia_bandeja.read_text()=="0" and p.icone is None
p.preferencia_bandeja.write_text("1")
p.carregar_bandeja()
assert p.icone.registrada
p.fechar_bandeja()
p.desktop=Path(config.name)/"autostart"/"gurim-effects.desktop"
p.autostart.set_active(True)
assert painel.autostart_ativo(p.desktop)
p.autostart.set_active(False)
assert not p.desktop.exists()
print("Preferência da bandeja restaurada e início automático configurável.")

import json,time
from grafo import PADRAO
p.base=Path(config.name)
p.estado_sessao=p.base/"estado-efeitos.json"
(p.base/"ultimo.json").write_text(json.dumps(PADRAO))
inicio=[]
p.ligar=lambda *_:inicio.append([w.get_active_id() for w in p.disps])
p.salvar_estado_efeitos(False)
p.restaurar_efeitos()
assert p.restauracao is None
p.ativos=["teste.sources","teste.segunda"]
p.salvar_estado_efeitos(True)
p.restaurar_efeitos()
assert p.restauracao is not None
p.cancelar_restauracao()
assert not inicio
assert p.tentar_restaurar("teste.sources","teste.segunda",time.monotonic()+30) is False
assert inicio==[["teste.sources","teste.segunda"]]
assert not p.tentar_restaurar("dispositivo-ausente","teste.segunda",time.monotonic()-1)
assert len(inicio)==1
print("Restauração aguarda os dispositivos, respeita estado desligado e expira com segurança.")

from grafo import PADRAO,projeto
p.carregar(PADRAO)
p.chaves["gate"].set_active(True)
p.chaves["sibilo"].set_active(True)
p.gate_limiar.set_value(-53)
assert p.dados()["gate_limiar"]==-53
cfg=projeto(p.dados())
assert "gurim_noise_gate" in cfg and "gurim_deesser_voz" in cfg and "rnnoise" not in cfg
print("Noise Gate nos controles e no perfil Sem IA.")
