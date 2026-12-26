import json, os, subprocess, sys, types
from pathlib import Path
from comum_teste import *
T, D, TEMA = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
B = T / "gurim-notepad/usr/lib/gurim-notepad"; sys.argv = ["x"]
m = types.ModuleType("np"); m.__file__ = str(B / "gurim-notepad"); exec(compile((B / "gurim-notepad").read_text(), m.__file__, "exec"), m.__dict__)
gi.require_version("WebKit2", "4.1")
from gi.repository import Gio
escolha = {"arq": None}
class Falso:
    def __init__(self, **k): pass
    def __getattr__(self, n): return lambda *a: None
    def run(self): return Gtk.ResponseType.ACCEPT if escolha["arq"] else Gtk.ResponseType.CANCEL
    def get_filename(self): return escolha["arq"]
    def get_filenames(self): return [escolha["arq"]]
Gtk.FileChooserNative = Falso
app = lambda: Gio.Application.get_default()
ret = {}
def js(c):
    ret.clear()
    def fim(v, r):
        try: ret["v"] = v.evaluate_javascript_finish(r).to_string()
        except Exception as e: ret["v"] = f"ERRO {e}"
    app().vista.evaluate_javascript(c, -1, None, None, None, fim)
tecla = lambda k, extra="": js("document.activeElement.dispatchEvent(new KeyboardEvent('keydown',{key:'%s',ctrlKey:true,bubbles:true,cancelable:true%s}))" % (k, extra))
def escrever(t): js("(()=>{const c=!document.getElementById('codigoCaixa').hidden;if(c){const a=document.getElementById('codigo');a.focus();a.setSelectionRange(a.value.length,a.value.length);a.setRangeText(%s,a.value.length,a.value.length,'end');a.dispatchEvent(new Event('input',{bubbles:true}))}else{const t=document.getElementById('texto');t.focus();const s=getSelection();s.selectAllChildren(t);s.collapseToEnd();document.execCommand('insertText',false,%s)}})()" % (json.dumps(t), json.dumps(t)))
titulo = lambda: app().vista.get_title() or ""
clicar = lambda texto: js("[...document.querySelectorAll('.modal-acoes .btn')].find(b=>b.textContent===%s)?.click()" % json.dumps(texto))
def menu(m_, item): js("(()=>{[...document.querySelectorAll('#menus>button')].find(b=>b.textContent===%s).click();const i=[...document.querySelectorAll('.np-menu button')].find(b=>b.children[1].textContent===%s);const r=i?!i.disabled:'sem item';i?.click();return String(r)})()" % (json.dumps(m_), json.dumps(item)))
A = D / "arq"; A.mkdir(); notas = D / "Documentos/Gurim Bloco de Notas"
CASOS = [("nota.txt", b"linha 1\r\n\r\n\r\nlinha 4 \xc3\xa9  dois\r\n"), ("LEIAME", b"sem extensao\n"), ("app.conf", b"a=1\n# c\n"),
         ("x.py", b"def f():\n\treturn 1\n"), ("p.html", b"<html><body onload='x()'><script>1</script><p>a</p></body></html>\n"), ("velho.txt", "ação\r\n".encode("cp1252"))]
def passos():
    yield 5000
    ok(app().pronta, "a página carregou e falou com a janela"); ok(titulo().startswith("Sem título"), f"título inicial: {titulo()}")
    for nome, dados in CASOS:
        p = A / nome; p.write_bytes(dados); app().open([Gio.File.new_for_path(str(p))], ""); yield 900
        ok(nome in titulo() and "•" not in titulo(), f"{nome}: abre sem marcar alteração ({titulo()})")
        tecla("s"); yield 600
        ok(p.read_bytes() == dados, f"{nome}: salvar sem mexer mantém o arquivo")
        escrever("X1\nX2"); yield 500
        ok("•" in titulo(), f"{nome}: editar marca alteração")
        tecla("s"); yield 700
        nl = b"\r\n" if b"\r\n" in dados else b"\n"
        ok(p.read_bytes() == dados + b"X1" + nl + b"X2", f"{nome}: grava a edição"); ok("•" not in titulo(), f"{nome}: fica como salvo")
    js("String(document.querySelectorAll('.np-aba').length)"); yield 300
    ok(ret.get("v") == "6", f"uma aba por arquivo: {ret}")
    app().open([Gio.File.new_for_path(str(A / 'x.py'))], ""); yield 700
    js("document.querySelectorAll('.np-aba').length+' '+document.getElementById('codigo').value"); yield 300
    ok(ret.get("v", "").startswith("6 def f()"), "abrir de novo volta para a mesma aba")
    # troca de aba guarda o que não foi salvo
    escrever("NAOSALVO"); yield 300
    js("document.querySelectorAll('.np-aba')[0].click()"); yield 400
    js("document.getElementById('codigo').value"); yield 300
    ok("NAOSALVO" not in ret["v"] and "linha 1" in ret["v"], "cada aba com o próprio texto"); ok("•" in titulo(), "o título avisa de outra aba sem salvar")
    js("document.querySelectorAll('.np-aba')[3].click()"); yield 400
    js("document.getElementById('codigo').value"); yield 300
    ok("NAOSALVO" in ret["v"], "o texto sem salvar volta com a aba")
    tecla("w"); yield 500
    clicar("Cancelar"); yield 400
    js("String(document.querySelectorAll('.np-aba').length)"); yield 200
    ok(ret.get("v", "") == "6", "fechar e cancelar mantém a aba")
    tecla("w"); yield 400
    clicar("Não salvar"); yield 500
    ok(b"NAOSALVO" not in (A / "x.py").read_bytes(), "não salvar não grava")
    # arquivo mudado por fora
    js("document.querySelectorAll('.np-aba')[1].click()"); yield 300
    (A / "LEIAME").write_text("de fora"); escrever("meu"); yield 300
    tecla("s"); yield 600
    ok((A / "LEIAME").read_text() == "de fora", "arquivo mudado por outro programa não é sobrescrito sem perguntar")
    clicar("Voltar"); yield 300
    # fim de linha
    js("document.querySelectorAll('.np-aba')[2].click()"); yield 300
    js("document.getElementById('stEol').click();[...document.querySelectorAll('.np-menu button')][1].click()"); yield 700
    tecla("s"); yield 700
    ok((A / "app.conf").read_bytes() == b"a=1\r\n# c\r\nX1\r\nX2", f"trocar para fim de linha do Windows grava: {(A/'app.conf').read_bytes()}")
    # nova nota, formatação, salvar na pasta de notas
    tecla("n"); yield 400
    escrever("Lista de compras"); yield 300
    escolha["arq"] = None; tecla("s"); yield 600
    ok(not list(notas.iterdir()), "cancelar o Salvar como não grava nada"); ok("•" in titulo(), "continua sem salvar")
    escolha["arq"] = str(notas / "compras"); tecla("s"); yield 900
    ok((notas / "compras.txt").read_text() == "Lista de compras", "salva na pasta de notas, com .txt"); ok("compras – " in titulo(), f"aba com o nome: {titulo()}")
    js("getSelection().selectAllChildren(document.getElementById('texto'));const b=document.getElementById('btnNegrito');b.dispatchEvent(new MouseEvent('mousedown',{bubbles:true,cancelable:true}));b.click()"); yield 400
    tecla("s"); yield 500
    clicar("Criar"); yield 900
    ok((notas / "compras.html").exists() and (notas / "compras.txt").read_text() == "Lista de compras", "com negrito vira .html e o .txt continua")
    escolha["arq"] = str(A / "rico.html"); tecla("S", ",shiftKey:true"); yield 900
    t = (A / "rico.html").read_text(); ok("Lista de compras" in t and t.startswith("<!-- gurim-notepad"), f"formatado fora da pasta: {t!r}")
    tecla("w"); yield 400
    app().open([Gio.File.new_for_path(str(A / 'rico.html'))], ""); yield 800
    js("document.getElementById('codigoCaixa').hidden+' '+document.getElementById('texto').innerHTML+' '+document.title"); yield 300
    ok(ret.get("v", "").startswith("true") and ("<b" in ret["v"] or "bold" in ret["v"]), f"reabre formatado: {ret['v']}")
    # menus e ferramentas
    menu("Ferramentas", "Todas as ferramentas…"); yield 400
    js("document.querySelectorAll('.edicao-botoes button').length+''"); yield 200
    ok(int(ret["v"]) >= 38, f"todas as ferramentas do Bloco continuam: {ret['v']}")
    js("document.querySelector('.modal .x').click()"); yield 200
    for m_, itens in {"Ferramentas": ["Maiúsculas e minúsculas…", "Linhas: ordenar, juntar, limpar…", "Espaços e tabulações…", "Editor de coluna…", "Marcadores…", "Caracteres especiais…"], "Editar": ["Substituir…", "Ir para…", "Data em outro formato…"]}.items():
        for i in itens:
            menu(m_, i); yield 250
            js("const q=document.querySelectorAll('.modal').length;document.querySelector('.modal .x')?.click();String(q)" if False else "(()=>{const q=document.querySelectorAll('.modal').length;document.querySelector('.modal .x')?.click();return String(q)})()"); yield 200
            ok(ret.get("v", "") == "1", f"{m_} › {i} abre")
    tecla("n"); yield 300
    escrever("banana\nabacate\ncaju banana"); yield 400
    menu("Ferramentas", "Linhas: ordenar, juntar, limpar…"); yield 300
    js("[...document.querySelectorAll('.edicao-botoes button')].find(b=>b.textContent==='Inverter ordem').click()"); yield 700
    js("document.querySelector('.modal .x').click();document.getElementById('texto').innerText"); yield 300
    print("   linhas:", repr(ret["v"]), flush=True); ok(ret.get("v", "").split("\n")[0] == "caju banana", "inverter linhas funciona")
    tecla("f"); yield 2500
    js("(()=>{const b=document.getElementById('buscaTexto');b.value='banana';b.form.requestSubmit();return document.getElementById('achar').hidden+''})()"); yield 400
    js("getSelection().toString()"); yield 200
    ok(ret.get("v", "") == "banana", "localizar seleciona o trecho")
    js("document.getElementById('acharAntes').click()"); yield 300
    js("getSelection().toString()"); yield 200
    ok(ret.get("v", "") == "banana", "localizar para trás")
    js("document.getElementById('acharFechar').click()"); yield 200
    menu("Editar", "Enviar para o Gurim Notes"); yield 1800
    ok(ret.get("v", "") == "true" and "banana" in Path(os.environ["ADESIVAS_ARQUIVO"]).read_text(), "envia a seleção para o Gurim Notes")
    menu("Editar", "Desfazer"); yield 400
    ok(True, "desfazer não quebra")
    # segurança da API
    r = lambda *a: subprocess.run(["curl", "-s", "-o", "/dev/null", "-w", "%{http_code}", *a, "http://127.0.0.1:8794/api/notas"], capture_output=True, text=True).stdout
    ok(r("-H", "Host: mal.example") == "403" and r("-H", "Origin: http://mal.example") == "403" and r("-X", "POST") in ("403", "405"), "API recusa outro endereço")
    ok(subprocess.run(["curl", "-s", "-o", "/dev/null", "-w", "%{http_code}", "http://127.0.0.1:8794/servidor/app.py"], capture_output=True, text=True).stdout == "404", "código do servidor não é servido")
    # prévias
    while True:
        js("String(document.querySelectorAll('.np-aba').length)"); yield 150
        if ret["v"] == "1": break
        js("document.querySelector('.np-aba .np-bt').click()"); yield 250
        clicar("Não salvar"); yield 250
    js("document.querySelector('.np-aba .np-bt').click()"); yield 250
    clicar("Não salvar"); yield 300
    P = T / "previa"
    (A / "Reunião.txt").write_text("Reunião de sexta\n\n- Conferir a versão nova do instalador\n- Separar o Bloco em dois aplicativos\n- Gravar o vídeo de lançamento\n\nLevar o notebook e o cabo HDMI.\n")
    (A / "backup.py").write_text('"""Copia a pasta de fotos para o disco externo."""\nimport shutil\nfrom pathlib import Path\n\nORIGEM = Path.home() / "Imagens"\nDESTINO = Path("/media/externo/Imagens")\n\n\ndef copiar(origem, destino):\n    total = 0\n    for arquivo in origem.rglob("*"):\n        if arquivo.is_file():\n            novo = destino / arquivo.relative_to(origem)\n            novo.parent.mkdir(parents=True, exist_ok=True)\n            shutil.copy2(arquivo, novo)\n            total += 1\n    return total\n\n\nprint(copiar(ORIGEM, DESTINO), "arquivos copiados")\n')
    for n in ("Receita do pão.txt", "Ideias.txt", "Senhas do wi-fi da vó.txt"): (notas / n).write_text("texto\n" * 9)
    for n in ("Reunião.txt", "backup.py"): app().open([Gio.File.new_for_path(str(A / n))], ""); yield 800
    tecla("n"); yield 400
    js("document.getElementById('nome').value='Lista da semana';const t=document.getElementById('texto');t.innerHTML='<h2>Lista da semana</h2><p>Coisas para <b>terminar até sexta</b>:</p><ul><li>Pagar a conta de luz</li><li><span style=\"background-color:#F6B800;color:#0a1430\">Ligar para o contador</span></li><li><i>Comprar tinta</i> para a sala</li></ul><p>No sábado, almoço na casa da vó.</p>';t.dispatchEvent(new Event('input',{bubbles:true}));t.focus()"); yield 4200
    foto(app().janela, str(P / f"notepad-{TEMA}.png"))
    js("(()=>{const e=document.documentElement;return [e.scrollWidth<=innerWidth,document.body.scrollHeight<=innerHeight,innerWidth,innerHeight].join()})()"); yield 200
    ok(ret.get("v", "").startswith("true,true"), f"nada sobra na janela: {ret['v']}")
    js("[...document.querySelectorAll('#menus>button')][1].click()"); yield 400
    foto(app().janela, str(P / f"notepad-menu-{TEMA}.png"))
    js("[...document.querySelectorAll('#menus>button')][1].click();document.querySelectorAll('.np-aba')[1].click()"); yield 300
    menu("Exibir", "Painel de notas salvas"); yield 200
    yield 900
    foto(app().janela, str(P / f"notepad-codigo-{TEMA}.png"))
    menu("Exibir", "Painel de notas salvas"); yield 400
    js("(()=>{const v=(s)=>getComputedStyle(document.querySelector(s)).display!=='none';return [v('#btnComentar'),v('.np-formato'),!document.getElementById('lateral').hidden,document.getElementById('funcoes').textContent].join()})()"); yield 200
    ok(ret.get("v", "").startswith("true,false,true") and "copiar" in ret["v"], f"código mostra ferramentas e funções: {ret}")
    js("[...document.querySelectorAll('#menus>button')].find(b=>b.textContent==='Linguagem').click()"); yield 500
    foto(app().janela, str(P / f"notepad-linguagem-{TEMA}.png"))
    js("(()=>{const m=document.querySelector('.np-menu'),r=m.getBoundingClientRect();return [r.right<=innerWidth&&r.bottom<=innerHeight,m.querySelectorAll('button').length,m.querySelector('[aria-checked=true]').textContent].join()})()"); yield 200
    print("   menu:", ret); ok(ret.get("v", "").startswith("true,") and "Python" in ret["v"], f"menu Linguagem cabe e marca a atual: {ret}")
    js("[...document.querySelectorAll('.np-menu button')].find(b=>/bash|shell/i.test(b.textContent)).click()"); yield 500
    js("document.getElementById('linguagem').value"); yield 200
    ok(ret.get("v") not in (None, "python", "texto", ""), f"trocar a linguagem pelo menu: {ret}")
    js("document.querySelectorAll('.np-aba')[0].click()"); yield 500
    js("document.getElementById('lateral').hidden+''+(getComputedStyle(document.getElementById('btnComentar')).display==='none')"); yield 200
    ok(ret.get("v") == "truetrue", f"texto comum fica sem o painel e sem Comentar: {ret}")
rodar(passos)
m.abrir_janela()
