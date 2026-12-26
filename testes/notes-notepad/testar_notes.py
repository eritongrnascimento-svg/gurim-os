import json, os, signal, subprocess, sys, time
from datetime import datetime, timedelta
from pathlib import Path
from comum_teste import *
T, D, TEMA = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
sys.path.insert(0, str(T / "gurim-notes/usr/lib/gurim-notes")); sys.argv = ["x"]
import notes_comum as C, notes_dados as dados, notes_janela as J
from gi.repository import Gio
PROG = str(T / "gurim-notes/usr/lib/gurim-notes/gurim-notes")
f = lambda h: (datetime.now() + timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M")
# arquivo como o do Bloco 0.2.6, sem campo novo nenhum
ANTIGO = {"notas": [{"id": "abc123def456", "texto": "nota antiga do Bloco", "vence_em": None, "avisos": [], "x": 40, "y": 50, "pid": None, "na_mesa": False, "tema": "claro", "criada_em": "2026-12-20T10:00", "largura": 260, "altura": 200}]}
dados.arquivo().write_text(json.dumps(ANTIGO))
app = lambda: Gio.Application.get_default()
vivas = lambda: [n["id"] for n in dados.ler() if dados.viva(n)]
def passos():
    yield 1500
    j = app().janela
    ok(len(j.grade.get_children()) == 1 and j.pilha.get_visible_child_name() == "notas" and j.grade.get_children()[0].get_mapped(), "a nota do Bloco antigo aparece")
    ok(dados.ler() == ANTIGO["notas"], "abrir o app não muda o arquivo")
    ok(not j.colocar.get_sensitive(), "sem texto não cria")
    j.escrever.get_buffer().set_text("Pagar a conta de luz"); j.escolher_prazo("amanha"); j.criar(); yield 2500
    ns = dados.ler(); nova = ns[-1]
    ok(len(ns) == 2 and nova["vence_em"] == C.as_horas(1, 9), "cria com prazo"); ok(nova["id"] in vivas(), "a nota abriu na área de trabalho")
    ok(j.texto() == "" and j.prazo is None, "o campo fica pronto para outra")
    dados.definir_prazo(nova["id"], f(-1)); yield 1500
    ok(dados.urgencia(dados.nota(nova["id"])["vence_em"]) == "vencida" and "vencida" in dados.nota(nova["id"])["avisos"], "mudar o prazo pinta a nota aberta na hora e avisa")
    j.esconder(nova["id"]); yield 1500
    ok(nova["id"] not in vivas() and dados.nota(nova["id"])["na_mesa"] is False, "tirar da tela fecha a nota e a mantém")
    j.mostrar(nova["id"]); yield 2000
    ok(nova["id"] in vivas(), "mostrar traz de volta")
    os.kill(dados.nota(nova["id"])["pid"], signal.SIGTERM); yield 1000
    ok(nova["id"] not in vivas() and dados.nota(nova["id"])["na_mesa"] is True, "fim de sessão não tira a nota da tela")
    subprocess.run(["python3", "-B", PROG, "--restaurar"]); yield 2000
    ok(vivas() == [nova["id"]], "no login voltam só as que estavam na tela")
    j.apagar(nova["id"]); yield 1500
    ok(dados.nota(nova["id"]) is None and not vivas(), "apagar tira da lista e fecha a nota, sem ressuscitar"); ok(j.aviso.get_visible(), "oferece desfazer")
    j.desfazer(); yield 1800
    ok(dados.nota(nova["id"])["texto"] == "Pagar a conta de luz" and nova["id"] in vivas(), "desfazer devolve a nota")
    r = subprocess.run(["python3", "-B", PROG, "--nova"], input="vinda do NotePad\n", text=True); yield 1500
    ok(r.returncode == 0 and dados.ler()[-1]["texto"] == "vinda do NotePad", "--nova recebe o texto do NotePad")
    for n in dados.ler(): dados.atualizar(n["id"], na_mesa=False)
    yield 1500
    ok(not vivas(), "todas saíram da tela")
    # 12 processos gravando ao mesmo tempo: nenhum perde a gravação do outro
    ids = [dados.criar(f"n{i}")["id"] for i in range(12)]
    cod = "import sys;sys.path.insert(0,sys.argv[1]);import notes_dados as d\nfor k in range(15): d.atualizar(sys.argv[2],texto=f'fim{k}')"
    ps = [subprocess.Popen(["python3", "-B", "-c", cod, sys.path[0] if "gurim-notes" in sys.path[0] else str(T / "gurim-notes/usr/lib/gurim-notes"), i]) for i in ids]
    [p.wait() for p in ps]
    ok(all(dados.nota(i)["texto"] == "fim14" for i in ids) and len(dados.ler()) == 15, "várias notas gravando juntas não se perdem")
    bom = dados.arquivo().read_text(); dados.arquivo().write_text(bom[:-40]); dados.criar("x")
    ok(any(p.read_text() == bom[:-40] for p in dados.arquivo().parent.glob("*.danificado-*")), "arquivo estragado ganha cópia antes de recomeçar")
    # prévias
    ex = [("Ideias para o vídeo:\n- mostrar as abas\n- mostrar o Notes\n- pedir sugestões", None, "gurim"), ("Enviar o relatório do mês", f(72), "gurim"), ("Reunião com o Marcelo às 15h, levar as prévias impressas", f(10), "gurim"),
          ("Pagar a conta de luz", f(1), "gurim"), ("Renovar o certificado A1", f(-5), "gurim"), ("Comprar tinta branca e rolo pequeno", None, "vidro"), ("Senha do Wi-Fi novo está no caderno azul", None, "gurim")]
    dados.arquivo().write_text(json.dumps({"notas": []})); yield 700
    foto(j, str(T / f"previa/notes-vazio-{TEMA}.png"))
    dados.gravar([{"id": f"p{i}", "texto": t, "vence_em": v, "tema": k, "avisos": ["hoje", "perto", "vencida"], "na_mesa": False} for i, (t, v, k) in enumerate(ex)])
    j.escrever.get_buffer().set_text("Ligar para o contador"); j.escolher_prazo("hoje"); yield 1200
    ok(j.pilha.get_visible_child_name() == "notas" and len(j.grade.get_children()) == 7, "a janela acompanha o arquivo")
    foto(j, str(T / f"previa/notes-{TEMA}.png"))
    cor = cor_media(str(T / f"previa/notes-{TEMA}.png"), 360, 400)
    ok(cor[3] > 230 and (sum(cor[:3]) < 200) == (TEMA == "escuro"), f"fundo da janela segue o tema: {cor}")
    rol = j.grade.get_parent().get_parent().get_vadjustment(); ok(rol.get_upper() <= rol.get_page_size() + 1, f"sete notas cabem sem rolar ({rol.get_upper()} de {rol.get_page_size()})")
    j.filtrar("vencida"); yield 300
    ok(len(j.grade.get_children()) == 1, "filtro Vencidas"); j.filtrar("todas"); j.busca.set_text("MARCELO"); yield 600
    ok(len(j.grade.get_children()) == 1, "busca sem ligar para maiúsculas")
    # as notas da área de trabalho, cada uma no próprio processo
    fotografar = "import sys;sys.path[:0]=[sys.argv[1],sys.argv[2]]\nfrom comum_teste import *\nimport notes_adesiva\no=Gtk.main\ndef m():\n GLib.timeout_add(900,lambda:(foto([w for w in Gtk.Window.list_toplevels() if w.get_style_context().has_class('adesiva')][0],sys.argv[4]),__import__('os')._exit(0)));o()\nGtk.main=m\nnotes_adesiva.abrir(sys.argv[3])"
    for n in dados.ler(): dados.atualizar(n["id"], largura=250, altura=180)
    for i in range(6): subprocess.run(["python3", "-B", "-c", fotografar, str(T), str(T / "gurim-notes/usr/lib/gurim-notes"), f"p{i}", str(D / f"p{i}.png")], timeout=20)
    W, H = 900, 480; s = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H); c = cairo.Context(s); g = cairo.LinearGradient(0, 0, W, H)
    for k, cor in enumerate(((.10, .20, .32), (.35, .28, .18)) if TEMA == "escuro" else ((.62, .76, .84), (.93, .84, .68))): g.add_color_stop_rgb(k, *cor)
    c.set_source(g); c.paint()
    for i in range(6):
        im = cairo.ImageSurface.create_from_png(str(D / f"p{i}.png")); c.set_source_surface(im, 30 + 285 * (i % 3), 30 + 215 * (i // 3)); c.paint()
    s.write_to_png(str(T / f"previa/notes-mesa-{TEMA}.png")); ok(True, "prévias prontas")
rodar(passos); J.abrir()
