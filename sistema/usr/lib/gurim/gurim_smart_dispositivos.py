"""Preferências da sessão. Sem processo residente e sem comandos vindos do JSON."""
import json
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path

CONFIG = Path(os.getenv("XDG_CONFIG_HOME") or Path.home()/".config")
ARQ = CONFIG/"gurim"/"smart-dispositivos.json"
FLUXOS = {"sink": "sink-input", "source": "source-output"}
TIPOS = ("tela", "sink", "source", "impressora")


def executar(*args, limite=10):
    p = subprocess.run(args, capture_output=True, text=True, timeout=limite,
                       env=dict(os.environ, LC_ALL="C.UTF-8"))
    if p.returncode:
        raise RuntimeError((p.stderr or p.stdout or args[0]).strip()[-600:])
    return p.stdout.strip()


def ler():
    if not ARQ.exists():
        return {}
    dados = json.loads(ARQ.read_text())
    if not isinstance(dados, dict) or any(not isinstance(v, dict) or
            not isinstance(v.get("id"), str) for v in dados.values()):
        raise ValueError("Confira o arquivo " + str(ARQ))
    return dados


def salvar(dados):
    ARQ.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=ARQ.parent, delete=False) as f:
        json.dump(dados, f, ensure_ascii=False, indent=2)
    os.replace(f.name, ARQ)


def atual(tipo):
    if tipo in FLUXOS:
        return executar("pactl", "get-default-"+tipo)
    if tipo == "impressora":
        return executar("lpstat", "-d").partition(":")[2].strip()
    return ""


def nomes_audio(tipo, itens):
    # Algumas versões do pactl descartam texto UTF-8 ao serializar JSON.
    detalhes = {}
    if any(x.get("description") in (None, "", "(null)") for x in itens):
        try:
            texto = executar("pactl", "list", tipo+"s")
        except (OSError, RuntimeError, subprocess.SubprocessError):
            texto = ""
        for bloco in re.split(r"(?m)^(?:Sink|Source) #", texto):
            campos = dict(re.findall(r"(?m)^\s*(Name|Description|Active Port): (.+)$", bloco))
            porta = campos.get("Active Port", "")
            linha = re.search(r"(?m)^\s*"+re.escape(porta)+r": (.+)$", bloco) if porta else None
            detalhes[campos.get("Name")] = (campos.get("Description"), linha[1].split(" (type:")[0] if linha else "")
    virtuais = {"easyeffects_sink": "Easy Effects · Saída virtual",
                "easyeffects_source": "Easy Effects · Microfone virtual",
                "jamesdsp_sink": "JamesDSP · Saída virtual"}
    nomes = {}
    for x in itens:
        nome = x["name"]
        if tipo == "source" and nome.endswith(".monitor"):
            continue
        props = x.get("properties") or {}
        descricao, porta = detalhes.get(nome, (None, ""))
        candidatos = [virtuais.get(nome), descricao, x.get("description")]
        candidatos.extend(props.get(k) for k in ("node.description", "device.description",
                          "device.product.name", "node.nick", "alsa.card_name"))
        titulo = next((v for v in candidatos if v and v.strip().lower() not in ("(null)", "null", "n/a")), nome)
        if porta and porta != "(null)" and porta not in titulo:
            titulo = porta+" · "+titulo
        nomes[nome] = titulo
    valores = list(nomes.values())
    return {k: v if valores.count(v) == 1 else v+" · "+k for k, v in nomes.items()}


def listar(tipo):
    if tipo == "tela":
        itens = json.loads(executar("kscreen-doctor", "-j"))["outputs"]
        telas = {}
        for x in itens:
            if not (x["connected"] and x["enabled"]):
                continue
            modo = next((m for m in x.get("modes", []) if m["id"] == x.get("currentModeId")), {})
            tamanho = modo.get("size") or {}
            texto = x["name"]
            if tamanho:
                texto += f"  ·  {tamanho['width']} × {tamanho['height']}"
            if x.get("priority") == 1:
                texto += "  ·  Principal"
            telas[x["name"]] = texto
        return telas
    if tipo in FLUXOS:
        itens = json.loads(executar("pactl", "-f", "json", "list", tipo+"s"))
        return nomes_audio(tipo, itens)
    if tipo == "impressora":
        return {s.split()[0]: s.split()[0] for s in executar("lpstat", "-e").splitlines() if s.strip()}
    raise ValueError(tipo)


def aplicar(tipo, opcao):
    nome = opcao["id"]
    global_ = opcao.get("global", True)
    if nome not in listar(tipo):
        raise RuntimeError("Dispositivo indisponível: " + nome)
    if tipo == "tela":
        executar("kscreen-doctor", f"output.{nome}.priority.1")
        if global_:
            executar("qdbus6", "org.kde.plasmashell", "/PlasmaShell",
                     "org.kde.PlasmaShell.evaluateScript",
                     "var ps=panels(); for(var i=0;i<ps.length;i++){"
                     "var ws=ps[i].widgets(); for(var j=0;j<ws.length;j++){"
                     "if(ws[j].type=='org.kde.plasma.icontasks'||ws[j].type=='org.kde.plasma.appmenu')"
                     "{ps[i].screen=0;break;}}}")
    elif tipo == "impressora":
        # O padrão do servidor afeta todos os usuários. Só alterar quando solicitado.
        if opcao.get("servidor"):
            # Consultar diretamente o CUPS, sem o padrão pessoal de lpoptions.
            import cups
            conexao = cups.Connection()
            if conexao.getDefault() != nome:
                conexao.setDefault(nome)
        if global_:
            executar("lpoptions", "-d", nome)
    else:
        executar("pactl", "set-default-"+tipo, nome)
        if global_:
            fluxo = FLUXOS[tipo]
            erros = []
            for item in json.loads(executar("pactl", "-f", "json", "list", fluxo+"s")):
                if item.get("properties", {}).get("media.role") in ("filter", "production"):
                    continue
                try:
                    executar("pactl", "move-"+fluxo, str(item["index"]), nome)
                except RuntimeError as e:
                    erros.append(str(e))
            if erros:
                raise RuntimeError("Padrão aplicado. Alguns fluxos não mudaram. " + erros[0])


def restaurar():
    pendentes = {k: v for k, v in ler().items() if k in TIPOS and v.get("login")}
    erros = {}
    for atraso in (0, 3, 7):
        if not pendentes:
            return 0
        time.sleep(atraso)
        for tipo in list(pendentes):
            try:
                aplicar(tipo, pendentes[tipo])
                del pendentes[tipo]
            except Exception as e:
                erros[tipo] = str(e)
    for k in pendentes:
        print(k, erros[k])
    return int(bool(pendentes))


def reparar():
    # Isolar sobreposições locais. Nunca escrever em /etc ou /usr.
    destino = CONFIG/"gurim"/"backup-audio"
    destino.mkdir(parents=True, exist_ok=True)
    pasta = Path(tempfile.mkdtemp(dir=destino))
    movidos = []
    def reiniciar():
        executar("systemctl", "--user", "restart", "pipewire.service",
                 "pipewire-pulse.service", "wireplumber.service", limite=30)
    try:
        for nome in ("wireplumber", "pipewire", "pulse"):
            origem = CONFIG/nome
            if origem.exists() or origem.is_symlink():
                origem.rename(pasta/nome)
                movidos.append(origem)
        reiniciar()
        for _ in range(8):
            time.sleep(1)
            try:
                if any(n != "auto_null" for n in listar("sink")):
                    break
            except RuntimeError:
                pass
        else:
            raise RuntimeError("Nenhuma saída de áudio foi detectada.")
    except Exception as erro:
        for origem in movidos:
            if origem.exists() or origem.is_symlink():
                origem.rename(pasta/(origem.name+".nova"))
            (pasta/origem.name).rename(origem)
        try:
            reiniciar()
        except Exception:
            pass
        raise RuntimeError(f"{erro} Configuração anterior restaurada. {pasta}") from erro
    return f"Áudio reiniciado. Backup em {pasta}"


def diagnostico():
    linhas = []
    for args in (("lpstat", "-t"), ("lpstat", "-W", "not-completed", "-o"),
                 ("scanimage", "-L")):
        try:
            msg = executar(*args, limite=25) or "Nenhum item."
            if args == ("lpstat", "-t"):
                if "disabled" in msg:
                    msg = "Fila pausada. Abra a configuração e reative a impressora.\n" + msg
                if "not accepting" in msg:
                    msg = "A fila recusa trabalhos. Confira a conexão e a fila.\n" + msg
            elif "No scanners" in msg:
                msg = "Scanner não detectado. Confira a rede, o USB e o driver.\n" + msg
        except Exception as e:
            msg = str(e)
        linhas.append(" ".join(args)+"\n"+msg)
    return "\n\n".join(linhas)


def imprimir(nome):
    import cairo
    if nome not in listar("impressora"):
        raise RuntimeError("Confira a fila de impressão.")
    with tempfile.TemporaryDirectory() as d:
        pdf = str(Path(d)/"Gurim.pdf")
        pagina = cairo.PDFSurface(pdf, 595, 842)
        c = cairo.Context(pagina)
        c.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        def texto(y, tamanho, frase):
            c.set_source_rgb(.04, .08, .19)
            c.set_font_size(tamanho)
            c.move_to(52, y)
            c.show_text(frase)
        texto(85, 12, "TESTE DE IMPRESSÃO     /     "+nome[:32])
        texto(184, 66, "Gurim OS")
        texto(230, 21, "Seu computador, do seu jeito.")
        texto(275, 14, "Conheça o sistema e seus aplicativos em gurimos.cloud")
        for i, cor in enumerate(((0, .73, .9), (.96, 0, .45), (1, .85, 0), (0, 0, 0))):
            c.set_source_rgb(*cor)
            c.rectangle(52+i*124, 350, 116, 54)
            c.fill()
        for i in range(10):
            c.set_source_rgb(*([i/10]*3))
            c.rectangle(52+i*49, 428, 49, 30)
            c.fill()
        for i in range(6):
            c.set_line_width(.25*(i+1))
            c.move_to(52, 510+i*12)
            c.line_to(542, 510+i*12)
            c.stroke()
        for i, t in enumerate((8, 12, 16)):
            texto(630+i*36, t, f"{t} pt    Ação, precisão e nitidez   0123456789")
        pagina.finish()
        return executar("lp", "-d", nome, pdf)
