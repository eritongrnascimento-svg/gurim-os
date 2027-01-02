"""Gurim OS — layouts da área de trabalho no KDE Plasma (módulo compartilhado
pelo gurim-layout e pelo Gurim Welcome).

Layouts:
  mac    Gurim Mac: barra no topo + Dock (painel flutuante do Plasma; Wayland e X11)
  plank  Gurim Mac com Plank: só em quem ainda tem o Plank instalado (saiu da imagem na 0.5.7)
  11     Gurim 11: barra embaixo com os ícones no centro, estilo Windows 11

Os painéis são montados pelo modelo /usr/share/plasma/layout-templates/org.gurim.desktop,
que lê a escolha em ~/.config/gurimrc ([Layout] Atual). Os temas (escuro/claro)
não mexem nos painéis.
"""
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import time

LAYOUTS = {
    "mac": ("Gurim Mac", "Menu Gurim no topo e Dock flutuante com a gaveta de apps"),
    "plank": ("Gurim Mac com Plank", "Barra no topo com o menu Andromeda e o Dock Plank (só na sessão X11)"),
    "11": ("Gurim 11", "Barra flutuante embaixo, ícones no centro e menu de apps centralizado"),
}
if shutil.which("plank") is None:   # sem ele, quem usava esse layout passa ao Gurim Mac (acertar_sessao)
    del LAYOUTS["plank"]
ULTIMA_SAIDA = ""
LADO_PADRAO = {"mac": "esquerda", "plank": "esquerda", "11": "direita"}
FUNDO = "/usr/share/backgrounds/gurim/gurim-mata.jpg"
# O padrão vem no gurim-wallpapers; sem ele, fica o que já acompanha o sistema
PACOTE_FUNDO = next((p for p in ("/usr/share/wallpapers/Gurim-LencoisMaranhenses",) if os.path.isdir(p)), "/usr/share/wallpapers/Gurim-Mata")

MODELO = "/usr/share/plasma/layout-templates/org.gurim.desktop/contents/layout.js"

# ------------------------------------------------------------------ a Ilha (build beta)
# Com a Ilha (a Shell do Gurim, pacote "ilha") ligada, os layouts não montam painéis do Plasma:
# gravam as opções da Ilha em ~/.config/ilharc, que ela relê sozinha. A dock dela tira os painéis.
ILHARC = os.path.expanduser("~/.config/ilharc")
ILHA_LAYOUT = {
    # Gurim Mac: o Painel no topo (logo, nome do app e menu global à esquerda, itens à direita) e a
    # dock flutuante
    "mac": {"islandBar": "3", "islandNotches": "3", "dockOn": "1", "dockBar": "0", "dockCorner": "22", "dockHidePanel": "1", "gurimLook": "1",
            # o tamanho da dock de antes (o Gurim 11 a deixa fina)
            "dockIconSize": "48", "dockBottomGap": "2",
            # a grade de sempre; o menu do Gurim também funciona aqui, para quem ligar
            "dockAppMenu": "0",
            # os cantos redondos da dock voltam ao sair do Gurim 11, que usa o vidro da Ilha
            "dockGlassStyle": "0"},
    # Gurim 11: a pílula solta no topo e a dock como barra flutuante e fina (ícones de 32 px, barra de
    # 42 px) de ponta a ponta: botão G e busca à esquerda, apps no centro com o botão da grade, o estado
    # e o relógio à direita (o clique direito nele escolhe os itens)
    "11": {"islandBar": "0", "islandPillNotches": "0", "dockOn": "1", "dockBar": "1", "dockCorner": "22", "dockHidePanel": "1", "gurimLook": "1", "dockGlassStyle": "1", "dockDropActivate": "1",
           "dockIconSize": "32", "dockBottomGap": "6", "dockLauncher": "1",
           # o menu de apps no centro, com favoritos, monitor, calendário e notificações (Ilha 0.3.0~gurim17)
           "dockAppMenu": "1"},
}


# Gurim Mac (maquete aprovada em 10/12): o menu global fica sozinho à esquerda e, à direita, só o que a
# barra do macOS tem: o que está tocando (capa, título e visualizador), o monitor, o Wi-Fi, o volume, a
# bateria com a porcentagem, a central de controle e "qua 10 dez 14:05". O resto dos itens sai.
# Ordem em uso no painel do host, 10/12/2026: mantém juntos os grupos de sistema e o relógio no fim.
# É a sequência completa, para que a primeira configuração da Gurim Shell reproduza o painel já
# aprovado pelo usuário, sem depender da ordem interna que o pacote da Ilha vier a adotar.
_ORDEM_MAC = [7, 51, 38, 4, 0, 1, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 3, 23, 2, 5, 6, 22, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61]  # IslandModel::Group e kActions; exportado do ~/.config/ilharc do host


def _ordem_da_ilha(primeiros):
    """O texto de islandOrder (um caractere por grupo, a partir de '0'): os pedidos e depois o resto."""
    grupos = list(primeiros) + [g for g in range(62) if g not in primeiros]
    return "".join(chr(ord("0") + g) for g in grupos).replace("\\", "\\\\")  # KConfig: \ é escape


# O painel da Ilha como o usuário deixou no host em 10/12/2026 (aprovado): os itens, os ícones de controle,
# o relógio, o vidro e as animações. Vale para todos os layouts da Shell (só a forma muda: Painel no Mac,
# pílula no 11). Fora ficam o que é de cada máquina (monitor, clima, apps fixados, lugares) e a bateria,
# que fica ligada (o PC do usuário não tem; sem bateria a Ilha não mostra o item).
PAINEL_PADRAO = {
    "animationsIsland": "3850", "clockDate": "1", "clockSeconds": "0", "clockWeekday": "1", "clockYear": "0",
    "gurimLook": "1", "islandAiUsage": "0", "islandApps": "0", "islandAutoHide": "0", "islandBattery": "1",
    "islandBatteryPercent": "1", "islandBell": "1", "islandBrightness": "0", "islandClock": "1",
    "islandClockCenter": "0", "islandClockFormat": "0", "islandCommands": "0", "islandCountdown": "0",
    "islandDesktops": "0", "islandFillCopyColor": "2", "islandFocusedApp": "0", "islandFocusedTitle": "0",
    "islandFolders": "0", "islandGlassLight": "1", "islandGlassObsProfile": "0", "islandGlassStyle": "1",
    "islandGlassTranslucent": "1", "islandIconPack": "11", "islandLauncher": "0", "islandLiquidGlass": "1",
    "islandMedia": "1", "islandMediaAlways": "0", "islandMicrophone": "0", "islandNetSpeed": "0",
    "islandNetwork": "1", "islandNotchCurve": "70", "islandNotchEach": "0", "islandNotchHideEmpty": "0",
    "islandNotchOpen": "0",
    "islandNotchSides": "02222111222211000022220200222222222222222200220002112220222221", "islandNotes": "1",
    "islandOpacity": "70", "islandPanelsFollow": "0", "islandPower": "0", "islandPrivacy": "1",
    "islandProfiles": "0", "islandRecycleBin": "0", "islandShelf": "0", "islandShortcuts": "0",
    "islandTasks": "1", "islandTheme": "5", "islandThemeButton": "1", "islandTimer": "0",
    "islandTrayStyle": "0", "islandUpdates": "1", "islandVisualizer": "1", "islandVolume": "1",
    "islandVolumePercent": "1", "islandWallpaper": "0", "islandWeather": "1", "islandWindowColor": "0",
    "mediaButtons": "0", "mediaTitle": "1", "pillBluetooth": "0", "pillClipboard": "0", "pillEmoji": "0",
    "pillExplorer": "0", "pillNetwork": "1", "pillProject": "0", "pillScreenshot": "0", "pillTaskManager": "0",
    "usageCpu": "1", "usageRam": "1", "usageVram": "0",
    "islandOrder": _ordem_da_ilha(_ORDEM_MAC),
}
ITENS_MAC = PAINEL_PADRAO  # nome antigo, usado pelos testes
# O que faz de cada layout ele mesmo (a forma da Ilha e da dock): sempre o do Gurim ao trocar. O resto
# (itens, ícones de controle, ordem, vidro, tamanho da dock...) é o que o usuário deixou naquele layout.
FORMA_DO_LAYOUT = ("islandBar", "islandNotches", "islandPillNotches", "dockOn", "dockBar")
for _layout in ILHA_LAYOUT:
    ILHA_LAYOUT[_layout] = {**PAINEL_PADRAO, **ILHA_LAYOUT[_layout]}


def com_ilha():
    """A Ilha instalada e não desligada pelo usuário ([Ilha] Ligada=false no gurimrc). Ela só existe na
    Wayland: na sessão X11 valem os painéis do Plasma, com o mesmo layout."""
    return ilha_instalada() and ler("Ilha", "Ligada", "true") != "false"


def gravar_ilharc(valores):
    """Grava chaves no ilharc (KConfig simples, sem grupo), mantendo as outras; troca o arquivo inteiro."""
    linhas, vistas = [], set()
    if os.path.exists(ILHARC):
        with open(ILHARC, encoding="utf-8", errors="surrogateescape") as f:
            for linha in f.read().splitlines():
                chave = linha.split("=", 1)[0].strip()
                if "=" in linha and chave in valores and not linha.startswith("["):
                    linhas.append(f"{chave}={valores[chave]}")
                    vistas.add(chave)
                else:
                    linhas.append(linha)
    novas = [f"{k}={v}" for k, v in valores.items() if k not in vistas]
    # sem grupo: as chaves novas vão antes do primeiro [grupo], se houver
    i = next((n for n, l in enumerate(linhas) if l.startswith("[")), len(linhas))
    linhas[i:i] = novas
    os.makedirs(os.path.dirname(ILHARC), exist_ok=True)
    tmp = ILHARC + ".gurim-tmp"
    if os.path.lexists(tmp):   # sobra de uma troca interrompida, talvez de outro dono
        os.unlink(tmp)
    with open(tmp, "w", encoding="utf-8", errors="surrogateescape") as f:
        f.write("\n".join(linhas) + "\n")
    os.replace(tmp, ILHARC)


def _tirar_paineis_do_plasma():
    """Com a Gurim Shell, os painéis do Plasma saem (a Ilha não tira um painel com bandeja, por
    segurança). Antes, ficam guardados em "antes-da-shell", para a volta ao visual do Plasma."""
    if not _tem_paineis(CONFIG):
        return
    _guardar(os.path.join(ESTADOS, "antes-da-shell"), atual())
    _cmd(qdbus(), "org.kde.plasmashell", "/PlasmaShell", "org.kde.PlasmaShell.evaluateScript",
         "panels().forEach(function (p) { p.remove(); });")


def _ilha_guardada(layout):
    return os.path.join(ESTADOS, f"ilha-{layout}.json")


def ler_ilharc():
    valores = {}
    try:
        with open(ILHARC, encoding="utf-8", errors="surrogateescape") as f:
            for linha in f.read().splitlines():
                if linha.startswith("["):
                    break  # só as chaves sem grupo
                if "=" in linha:
                    k, v = linha.split("=", 1)
                    valores[k.strip()] = v
    except OSError:
        pass
    return valores


def guardar_ilha(layout):
    """Guarda os ajustes da Ilha de agora como os daquele layout da Shell (Painel no Mac, pílula no 11):
    voltar a ele traz tudo como estava, em vez do padrão do Gurim."""
    if layout not in ILHA_LAYOUT:
        return False
    agora = ler_ilharc()
    chaves = set(ILHA_LAYOUT[layout]) | {k for k in agora if k.startswith("dock") and k != "dockPinned"}
    valores = {k: agora[k] for k in sorted(chaves) if k in agora and k not in FORMA_DO_LAYOUT}
    if not valores:
        return False
    os.makedirs(ESTADOS, exist_ok=True)
    tmp = _ilha_guardada(layout) + ".novo"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(valores, f, indent=1)
    os.replace(tmp, _ilha_guardada(layout))
    return True


def valores_da_ilha(layout):
    """O padrão do layout, os ajustes que o usuário deixou nele por cima e, por último, a forma dele."""
    valores = dict(ILHA_LAYOUT[layout])
    try:
        with open(_ilha_guardada(layout), encoding="utf-8") as f:
            valores.update({k: str(v) for k, v in json.load(f).items() if k not in FORMA_DO_LAYOUT})
    except (OSError, ValueError, AttributeError):
        pass
    return valores


def _ativa(servico):
    return _cmd("systemctl", "--user", "is-active", servico)[1].strip() == "active"


def _ilha_atenta():
    """A Ilha acompanha o ~/.config (inotify). Sem vagas de vigia ao abrir, ela fica surda e o layout gravado
    só valeria no próximo login. Na dúvida, True."""
    pid = _cmd("systemctl", "--user", "show", "ilha.service", "-p", "MainPID", "--value")[1].strip()
    try:
        alvo = f"ino:{os.stat(os.path.dirname(ILHARC)).st_ino:x} "
        pasta = f"/proc/{int(pid)}/fdinfo"
        for n in os.listdir(pasta):
            try:
                with open(os.path.join(pasta, n), encoding="ascii", errors="replace") as f:
                    if any(l.startswith("inotify ") and alvo in l for l in f):
                        return True
            except OSError:
                continue
        return False
    except (OSError, ValueError):
        return True


def _garantir_ilha(reiniciar=False):
    """Deixa a Ilha no ar, lendo o ajuste novo. Devolve "" ou o motivo de não dar."""
    servico = "ilha.service"
    if _cmd("systemctl", "--user", "show", servico, "-p", "LoadState", "--value")[1].strip() == "not-found":
        return "o serviço da Gurim Shell não está instalado. Reinstale o pacote ilha pelo Gurim Update"
    if not reiniciar and _ativa(servico) and _ilha_atenta():
        return ""
    # parada, desligada, travada por reinícios seguidos ou sem ver os ajustes: começa de novo
    _cmd("systemctl", "--user", "unmask", servico)
    _cmd("systemctl", "--user", "reset-failed", servico)
    _cmd("systemctl", "--user", "restart", servico)
    seguidas, fim = 0, time.time() + 12
    while time.time() < fim:   # no ar por 2 s: não abriu e caiu logo em seguida
        seguidas = seguidas + 1 if _ativa(servico) else 0
        if seguidas >= 5:
            return ""
        time.sleep(0.5)
    if sessao_x11():
        return "a Gurim Shell só funciona na sessão Wayland. Escolha o visual padrão do Plasma"
    return "a Gurim Shell não abriu. Reinicie o computador e tente de novo, ou escolha o visual padrão do Plasma"


def _aplicar_ilha(layout, conferir=True):
    if layout not in ILHA_LAYOUT:
        return False, (f"O layout {LAYOUTS[layout][0]} não funciona com a Ilha (o Plank é só da sessão X11). "
                       "Escolha Gurim Mac ou Gurim 11.")
    # o layout que sai guarda o que o usuário mudou nele (a Ilha estava nele: a forma do ilharc diz)
    if com_ilha():
        de = ler("Layout", "Atual", "")
        forma = ler_ilharc()
        if de in ILHA_LAYOUT and all(forma.get(k, ILHA_LAYOUT[de].get(k)) == ILHA_LAYOUT[de].get(k)
                                     for k in ("islandBar", "dockBar")):
            guardar_ilha(de)
    _tirar_paineis_do_plasma()
    gravar_ilharc(valores_da_ilha(layout))
    gravar("Layout", "Atual", layout)
    if atual() != layout:
        return False, "Não consegui gravar o layout: o arquivo ~/.config/gurimrc não aceita mudanças."
    gravar("Layout", "Aplicado", "true")
    if conferir:
        motivo = _garantir_ilha()
        if motivo:
            return False, f"O layout ficou gravado, mas {motivo}."
    _reaplicar_botoes(layout)
    plank(False)
    return True, f"Layout {LAYOUTS[layout][0]} aplicado na Ilha."


# ------------------------------------------------------------------ visual: Gurim Shell ou Plasma
# A escolha do usuário (Layout e Boas-vindas): o visual moderno com a Gurim Shell (a Ilha: ilha no topo,
# dock e GurimPad, sem painéis do Plasma) ou o visual padrão, com os painéis do Plasma.
# Fica em [Ilha] Ligada no gurimrc; o serviço da Ilha é mascarado no visual do Plasma (na ISO ele vem
# ligado para todos com systemctl --global, e o "disable" do usuário não vence isso).
TECLA_META = 16777250                 # Qt::Key_Meta
TECLA_ALT_F1 = 134217728 + 16777264   # Qt::ALT | Qt::Key_F1


def menu_central():
    """O botão dos apps abre o menu central (True) ou a grade em tela cheia."""
    return ler_ilharc().get("dockAppMenu", "0").strip() not in ("", "0")


def definir_menu_central(ligar):
    """Vale na hora (a Ilha acompanha o ilharc) e fica guardado para o layout em uso."""
    if menu_central() != ligar:
        atenta = _ilha_atenta()
        gravar_ilharc({"dockAppMenu": "1" if ligar else "0"})
        if not atenta:
            _garantir_ilha(reiniciar=True)
    return True, "O botão dos apps abre " + ("o menu central." if ligar else "a grade em tela cheia.")


def ilha_instalada():
    """Instalada e com como rodar: na sessão X11 ela não abre."""
    return shutil.which("ilha") is not None and not sessao_x11()


def visual_atual():
    """'shell' (Gurim Shell) ou 'plasma'."""
    return "shell" if com_ilha() else "plasma"


def _tecla_windows(para_shell):
    """A tecla Windows sozinha: o GurimPad (a própria Ilha a pega ao iniciar) ou o lançador do Plasma."""
    if para_shell:
        return
    gd = ["gdbus", "call", "--session", "-d", "org.kde.kglobalaccel", "-o", "/kglobalaccel",
          "-m", "org.kde.KGlobalAccel."]
    _cmd(*gd[:-1], gd[-1] + "unregister", "ilha", "abrir-gurimpad")
    # Cada atalho vai com as 4 teclas da sequência (as que faltam são 0), como o KWin devolve em
    # shortcutKeys: o KWin lê sempre 4 e, com menos, aborta e leva a sessão junto (10/12).
    _cmd(*gd[:-1], gd[-1] + "setForeignShortcutKeys",
         "['plasmashell', 'activate application launcher', '', '']",
         _sequencias(TECLA_META, TECLA_ALT_F1))


def _sequencias(*teclas):
    """O a(ai) do KGlobalAccel no texto do gdbus: uma sequência de 4 inteiros por atalho."""
    return "[" + ", ".join(f"([{int(t)}, 0, 0, 0],)" for t in teclas) + "]"


INTERVALO_VISUAL = 30   # segundos entre duas trocas de visual


_TROCA = {"fd": None, "fundo": 0}


def _anotar_erro(f, e):
    import traceback
    try:
        os.makedirs(DADOS, exist_ok=True)
        with open(os.path.join(DADOS, "layout-erros.log"), "a", encoding="utf-8", errors="replace") as r:
            r.write(time.strftime("%Y-%m-%d %H:%M:%S ") + f.__name__ + "\n" + traceback.format_exc() + "\n")
    except OSError:
        pass
    if isinstance(e, PermissionError) and e.filename:
        return False, f"Não consegui trocar o layout: sem permissão para gravar em {e.filename}."
    return False, f"Não consegui trocar o layout: {e}"


def _uma_troca_por_vez(f):
    """Só uma troca de layout/visual por vez na sessão (app Layout, Boas-vindas, linha de comando):
    uma segunda chamada no meio devolve aviso em vez de remontar o painel por cima da primeira."""
    import fcntl
    import functools

    @functools.wraps(f)
    def envolta(*a, **k):
        if _TROCA["fundo"]:
            _TROCA["fundo"] += 1
            try:
                return f(*a, **k)
            finally:
                _TROCA["fundo"] -= 1
        pasta = os.environ.get("XDG_RUNTIME_DIR") or DADOS
        try:
            os.makedirs(pasta, exist_ok=True)
            fd = open(os.path.join(pasta, "gurim-layout-troca.lock"), "w")
        except OSError as e:
            return _anotar_erro(f, e)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            fd.close()
            return False, "Já há uma troca de layout em andamento. Aguarde ela terminar."
        _TROCA["fundo"] = 1
        try:
            return f(*a, **k)
        except Exception as e:  # quem chamou está com o aviso "Aguarde" aberto: sempre recebe resposta
            return _anotar_erro(f, e)
        finally:
            _TROCA["fundo"] = 0
            fd.close()
    return envolta


def _esperar_plasmashell(segundos=25):
    """O painel do Plasma responde no D-Bus (depois de um reinício ele leva alguns segundos):
    montar o layout antes disso falhava e o usuário clicava de novo."""
    fim = time.time() + segundos
    while time.time() < fim:
        if _cmd(qdbus(), "org.kde.plasmashell", "/PlasmaShell", timeout=5)[0] == 0:
            return True
        time.sleep(0.5)
    return False


@_uma_troca_por_vez
def aplicar_com_visual(visual, layout, restaurar=False):
    """O que os apps chamam ao aplicar: escolher o visual não muda nada sozinho; só ao aplicar um
    layout daquele visual. Devolve (ok, mensagem)."""
    if visual not in ("shell", "plasma"):
        return False, f"visual desconhecido: {visual}"
    if visual != visual_atual():
        # Cada troca reinicia o painel do Plasma (e a Ilha, ao subir, o reinicia de novo para assumir as
        # notificações): trocas seguidas fazem o systemd travar o plasmashell. Uma por vez, com folga.
        marca = os.path.join(ESTADOS, ".ultima-troca-de-visual")
        try:
            falta = INTERVALO_VISUAL - (time.time() - os.path.getmtime(marca))
        except OSError:
            falta = 0
        if falta > 0:
            return False, f"Espere {int(falta) + 1} segundos: a troca anterior ainda está terminando."
        os.makedirs(ESTADOS, exist_ok=True)
        open(marca, "w").close()
        return definir_visual(visual, layout, restaurar=restaurar)
    return aplicar(layout, restaurar=restaurar)


@_uma_troca_por_vez
def definir_visual(visual, layout=None, restaurar=False):
    """visual: 'shell' ou 'plasma'; layout: o escolhido (sem ele, o de agora). Devolve (ok, mensagem)."""
    if visual not in ("shell", "plasma"):
        return False, f"visual desconhecido: {visual}"
    if visual == "shell" and not ilha_instalada():
        return False, ("A Gurim Shell só funciona na sessão Wayland." if sessao_x11()
                       else "A Gurim Shell não está instalada.")
    escolhido = layout
    layout = atual()
    # Os painéis do Plasma de agora ficam guardados para a volta (a dock da Shell os tira).
    antes = os.path.join(ESTADOS, "antes-da-shell")
    if visual == "shell":
        gravar("Ilha", "Ligada", "true")
        _cmd("systemctl", "--user", "unmask", "ilha.service")
        alvo = escolhido or layout
        ok, msg = _aplicar_ilha(alvo if alvo in ILHA_LAYOUT else "mac", conferir=False)
        if not ok:
            return ok, msg
        motivo = _garantir_ilha(reiniciar=True)
        if motivo:
            return False, f"O visual moderno não entrou: {motivo}."
        _tecla_windows(True)
        aplicar_decoracao("shell")
        return True, "Visual moderno aplicado: Gurim Shell ligada."
    # visual do Plasma: a Ilha sai, os painéis do layout voltam; os ajustes dela ficam guardados
    if com_ilha() and layout in ILHA_LAYOUT:
        guardar_ilha(layout)
    gravar("Ilha", "Ligada", "false")
    _cmd("systemctl", "--user", "stop", "ilha.service")
    _cmd("systemctl", "--user", "mask", "ilha.service")
    _tecla_windows(False)
    # Outro layout que o de antes da Shell: monta o escolhido (ou os ajustes guardados dele).
    trocou = escolhido is not None and escolhido != layout
    layout = escolhido or layout
    if layout == "plank" and not sessao_x11():
        layout = "mac"
    _marcar_troca(True)
    try:
        if restaurar and tem_estado(layout):
            gravar("Layout", "Atual", layout)
            ok, msg = restaurar_estado(layout)
            if ok:
                gravar("Layout", "Aplicado", "true")
        elif trocou or not _tem_paineis(antes):
            # sem painéis guardados de antes da Shell: monta o layout escolhido como o Gurim entrega
            ok, msg = _aplicar_padrao(layout)
        else:
            gravar("Layout", "Atual", layout)
            ok, msg = restaurar_estado(layout, origem=antes)
            if ok:
                gravar("Layout", "Aplicado", "true")
    finally:
        _marcar_troca(False)
    if not ok:
        return ok, msg
    _reaplicar_botoes(layout)
    aplicar_decoracao("plasma")
    return True, "Visual padrão do Plasma aplicado: painéis do Plasma de volta."


def script_layout():
    """Remove os painéis e roda o script do layout direto no plasmashell
    (o loadTemplate do Plasma 6.6 não executa modelos de terceiros de forma confiável)."""
    nv = gpu_nvidia()
    topo = f'var GURIM_GPU_NVIDIA = "gpu{nv}";' + chr(10) if nv is not None else ""
    with open(MODELO, encoding="utf-8") as f:
        return topo + "panels().forEach(function (p) { p.remove(); });" + chr(10) + f.read()


def _cmd(*args, entrada=None, timeout=30):
    try:
        with tempfile.TemporaryFile() as saida:
            r = subprocess.run(args, stdout=saida, stderr=subprocess.DEVNULL, timeout=timeout,
                               **({"stdin": subprocess.DEVNULL} if entrada is None else {"input": entrada.encode()}))
            saida.seek(0)
            return r.returncode, saida.read().decode("utf-8", "replace").strip()
    except subprocess.TimeoutExpired:
        return 1, f"{os.path.basename(args[0])} não respondeu em {timeout} segundos"
    except OSError as e:
        return 1, str(e)


def ler(grupo, chave, padrao=""):
    rc, saida = _cmd("kreadconfig6", "--file", "gurimrc", "--group", grupo, "--key", chave)
    return saida if rc == 0 and saida else padrao


def gravar(grupo, chave, valor):
    _cmd("kwriteconfig6", "--file", "gurimrc", "--group", grupo, "--key", chave, str(valor))


def atual():
    v = ler("Layout", "Atual", "mac")
    return v if v in LAYOUTS else "mac"


def sessao_x11():
    return os.environ.get("XDG_SESSION_TYPE", "") == "x11"


def qdbus():
    return shutil.which("qdbus6") or shutil.which("qdbus") or "qdbus6"


def lado_botoes():
    esquerda = _cmd("kreadconfig6", "--file", "kwinrc", "--group", "org.kde.kdecoration2",
                    "--key", "ButtonsOnLeft")[1]
    return "esquerda" if "X" in esquerda else "direita"


def cor_do_tema():
    """'claro' ou 'escuro': o que o gurim-tema aplicou (esquema de cores do kdeglobals)."""
    esquema = _cmd("kreadconfig6", "--file", "kdeglobals", "--group", "General", "--key", "ColorScheme")[1]
    return "claro" if "claro" in esquema.lower() or "light" in esquema.lower() else "escuro"


def decoracao_do_visual(visual, cor=None):
    """(biblioteca, tema) da borda das janelas: a Layan com a Gurim Shell (visual moderno) e a
    Gurim-Claro/Escuro com os painéis do Plasma, na cor do tema."""
    if visual == "shell":
        return "org.kde.kwin.aurorae.v2", "__aurorae__svg__Layan"
    tema = "Gurim-Claro" if (cor or cor_do_tema()) == "claro" else "Gurim-Escuro"
    return "org.kde.kwin.aurorae", "__aurorae__svg__" + tema


def aplicar_decoracao(visual):
    """Troca a borda das janelas para a do visual, se ainda não for ela."""
    biblioteca, tema = decoracao_do_visual(visual)
    agora = tuple(_cmd("kreadconfig6", "--file", "kwinrc", "--group", "org.kde.kdecoration2", "--key", k)[1]
                  for k in ("library", "theme"))
    if agora == (biblioteca, tema):
        return
    _cmd("kwriteconfig6", "--file", "kwinrc", "--group", "org.kde.kdecoration2", "--key", "library", biblioteca)
    _cmd("kwriteconfig6", "--notify", "--file", "kwinrc", "--group", "org.kde.kdecoration2",
         "--key", "theme", tema)
    _cmd(qdbus(), "org.kde.KWin", "/KWin", "reconfigure")


def definir_botoes(lado, explicito=True):
    """Botões fechar/minimizar/maximizar (bolinhas estilo macOS) à esquerda ou à direita."""
    esq, dir_ = ("XIA", "") if lado == "esquerda" else ("", "IAX")
    if explicito:
        gravar("Janelas", "Botoes", lado)
    agora = tuple(_cmd("kreadconfig6", "--file", "kwinrc", "--group", "org.kde.kdecoration2", "--key", k)[1]
                  for k in ("ButtonsOnLeft", "ButtonsOnRight"))
    if agora != (esq, dir_):
        # --notify: o módulo gtkconfig do Plasma também fica sabendo da troca
        _cmd("kwriteconfig6", "--notify", "--file", "kwinrc", "--group", "org.kde.kdecoration2",
             "--key", "ButtonsOnLeft", esq)
        _cmd("kwriteconfig6", "--notify", "--file", "kwinrc", "--group", "org.kde.kdecoration2",
             "--key", "ButtonsOnRight", dir_)
        # recarregar o KWin refaz todos os efeitos e a decoração (a tela para um instante): só
        # quando o lado mudou de verdade, não a cada troca de layout
        _cmd(qdbus(), "org.kde.KWin", "/KWin", "reconfigure")
    botoes_gtk(lado)


def botoes_gtk(lado):
    """Mesmo lado nos apps GTK/Chromium/Firefox, que não leem o kwinrc: GSettings (portal do
    Wayland, lido ao vivo), settings.ini do GTK 3/4 e xsettingsd (apps no XWayland)."""
    valor = "close,minimize,maximize:" if lado == "esquerda" else ":minimize,maximize,close"
    _cmd("gsettings", "set", "org.gnome.desktop.wm.preferences", "button-layout", valor)
    for versao in ("gtk-3.0", "gtk-4.0"):
        caminho = os.path.join(CONFIG, versao, "settings.ini")
        try:
            with open(caminho, encoding="utf-8", errors="surrogateescape") as f:
                linhas = f.read().splitlines()
        except FileNotFoundError:
            linhas = ["[Settings]"]
        except OSError:
            continue
        linhas = [l for l in linhas if not l.replace(" ", "").startswith("gtk-decoration-layout=")]
        if "[Settings]" not in linhas:
            linhas.insert(0, "[Settings]")
        linhas.insert(linhas.index("[Settings]") + 1, "gtk-decoration-layout=" + valor)
        try:
            os.makedirs(os.path.dirname(caminho), exist_ok=True)
            with open(caminho, "w", encoding="utf-8", errors="surrogateescape") as f:
                f.write("\n".join(linhas) + "\n")
        except OSError:   # arquivo de um tema só de leitura ou de outro dono: fica como está
            pass
    xs = os.path.join(CONFIG, "xsettingsd", "xsettingsd.conf")
    if os.path.isfile(xs):
        try:
            with open(xs, encoding="utf-8", errors="surrogateescape") as f:
                linhas = [l for l in f.read().splitlines() if not l.startswith("Gtk/DecorationLayout ")]
            linhas.append('Gtk/DecorationLayout "%s"' % valor)
            with open(xs, "w", encoding="utf-8", errors="surrogateescape") as f:
                f.write("\n".join(linhas) + "\n")
        except OSError:
            return
        _cmd("pkill", "-HUP", "-u", str(os.getuid()), "-x", "xsettingsd")


def plank(ligar):
    if ligar:
        if subprocess.run(["pgrep", "-u", str(os.getuid()), "-x", "plank"],
                          capture_output=True).returncode != 0:
            subprocess.Popen(["plank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True)
    else:
        _cmd("pkill", "-u", str(os.getuid()), "-x", "plank")


# ------------------------------------------------------------------ ajustes de cada layout
# Os painéis do layout em uso (Dock, painel, widgets, ícones fixados) são guardados em tempo real em
# ~/.local/share/gurim/layouts/<layout>/ pelo "gurim-layout --vigiar" (autostart), a cada mudança
# que o Plasma grava. Ao voltar a um layout, o usuário escolhe entre os ajustes dele e o padrão do
# Gurim. Aplicar o padrão por cima guarda antes os ajustes em <layout>.antes-padrao, para o botão
# "Restaurar configuração do usuário" trazer de volta.
# "Salvar meu layout" guarda tudo (painéis, tema, acabamento, botões, ícones) com um nome, em
# ~/.local/share/gurim/layouts-salvos/<nome>/, como um tema global do usuário.
CONFIG = os.path.expanduser(os.environ.get("XDG_CONFIG_HOME", "~/.config"))
DADOS = os.path.join(os.path.expanduser(os.environ.get("XDG_DATA_HOME", "~/.local/share")), "gurim")
ESTADOS = os.path.join(DADOS, "layouts")
SALVOS = os.path.join(DADOS, "layouts-salvos")
TROCANDO = os.path.join(ESTADOS, ".trocando")   # enquanto existe (e é recente), o vigia não guarda
ARQUIVOS_LAYOUT = ["plasma-org.kde.plasma.desktop-appletsrc", "plasmashellrc"]


def _pasta_estado(layout):
    return os.path.join(ESTADOS, layout)


def _marcar_troca(ligar):
    try:
        if ligar:
            os.makedirs(ESTADOS, exist_ok=True)
            with open(TROCANDO, "w") as f:
                f.write(str(time.time()))
        else:
            os.unlink(TROCANDO)
    except OSError:
        pass


def trocando():
    try:
        return time.time() - os.path.getmtime(TROCANDO) < 90
    except OSError:
        return False


def tem_estado(layout):
    return _tem_paineis(_pasta_estado(layout))


def _tem_paineis(pasta):
    """A cópia guardada tem algum painel do Plasma. Sem painel (guardada com a Shell ligada, que os
    tira), "restaurar" daria uma área de trabalho vazia: aí vale o padrão do layout."""
    try:
        with open(os.path.join(pasta, ARQUIVOS_LAYOUT[0]), encoding="utf-8", errors="replace") as f:
            return "plugin=org.kde.panel" in f.read()
    except OSError:
        return False


def _reaplicar_botoes(layout):
    """O lado dos botões das janelas escolhido no app Layout vale em qualquer visual: reaplicado no
    fim de cada troca (KWin, GTK e GSettings), porque a troca de tema/painel pode mexer nele."""
    lado = ler("Janelas", "Botoes")
    definir_botoes(lado if lado in ("esquerda", "direita") else LADO_PADRAO.get(layout, "esquerda"),
                   explicito=False)


def data_estado(layout):
    """Quando os ajustes desse layout foram guardados ("03/12/2026 14:30"), ou ""."""
    import datetime
    try:
        t = os.path.getmtime(os.path.join(_pasta_estado(layout), ARQUIVOS_LAYOUT[0]))
    except OSError:
        return ""
    return datetime.datetime.fromtimestamp(t).strftime("%d/%m/%Y %H:%M")


def salvar_estado(layout):
    """Guarda os painéis do layout em uso (o Plasma grava cada ajuste no arquivo na hora)."""
    if layout not in LAYOUTS or ler("Layout", "Aplicado") != "true":
        return False
    return _guardar(_pasta_estado(layout), layout)


def _guardar(destino, layout):
    tmp = destino + ".novo"
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)
    for nome in ARQUIVOS_LAYOUT:
        origem = os.path.join(CONFIG, nome)
        if os.path.isfile(origem):
            shutil.copy2(origem, tmp)
    if layout == "plank" and os.path.isdir(os.path.join(CONFIG, "plank")):
        shutil.copytree(os.path.join(CONFIG, "plank"), os.path.join(tmp, "plank"))
    if not os.path.isfile(os.path.join(tmp, ARQUIVOS_LAYOUT[0])):
        shutil.rmtree(tmp, ignore_errors=True)
        return False
    shutil.rmtree(destino, ignore_errors=True)
    os.rename(tmp, destino)
    return True


def esquecer_estado(layout):
    shutil.rmtree(_pasta_estado(layout), ignore_errors=True)


def _reiniciar_plasmashell(antes):
    """Para o plasmashell, roda antes() e sobe de novo (ele grava a configuração ao sair)."""
    # "failed" também é do serviço: o systemd o trava após reinícios seguidos (start-limit-hit, 10/12)
    servico = _cmd("systemctl", "--user", "is-active", "plasma-plasmashell.service")[1].strip() in ("active", "failed")
    if servico:
        _cmd("systemctl", "--user", "stop", "plasma-plasmashell.service")
    else:
        _cmd("kquitapp6", "plasmashell")
    for _ in range(50):
        if subprocess.run(["pgrep", "-u", str(os.getuid()), "-x", "plasmashell"],
                          capture_output=True).returncode != 0:
            break
        time.sleep(0.2)
    try:
        antes()
    finally:
        _subir_plasmashell(servico)


def _subir_plasmashell(servico):
    if servico:
        _cmd("systemctl", "--user", "reset-failed", "plasma-plasmashell.service")
        _cmd("systemctl", "--user", "start", "plasma-plasmashell.service")
        if _cmd("systemctl", "--user", "is-active", "plasma-plasmashell.service")[1].strip() != "active":
            subprocess.Popen(["plasmashell"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True)
    else:
        subprocess.Popen(["plasmashell"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)


def gpus_existentes():
    """Números das placas como o ksystemstats as chama (gpu/gpuN = /sys/class/drm/cardN)."""
    import glob
    import re
    return sorted(int(m.group(1)) for c in glob.glob("/sys/class/drm/card*")
                  if (m := re.fullmatch(r"card(\d+)", os.path.basename(c))))


def gpu_nvidia():
    """Número N (gpu/gpuN do ksystemstats = /sys/class/drm/cardN) da primeira placa NVIDIA, ou None."""
    for n in gpus_existentes():
        try:
            with open(f"/sys/class/drm/card{n}/device/vendor", encoding="ascii") as f:
                if f.read().strip().lower() == "0x10de":
                    return n
        except OSError:
            pass
    return None


# Widget "Uso da GPU" com placa NVIDIA: uso em pizza e a temperatura embaixo, em verde (como no PC de
# referência do Gurim). O padrão do layout (gpu/all com memória de vídeo) vale para as outras placas.
VERDE_GPU = "59,224,103"
_GPU_PADRAO = re.compile(r'highPrioritySensorIds=\["gpu/all/usage"\]\n'
                         r'lowPrioritySensorIds=\["gpu/all/usedVram","gpu/all/totalVram"\]\n'
                         r'totalSensors=\["gpu/all/usage"\]')


def _gpu_nvidia_no_widget(texto, n):
    """Troca o widget de GPU do padrão do Gurim (gpu/all) pelo da NVIDIA (gpu/gpuN). Só mexe no widget
    que ainda está como o Gurim criou: o que a pessoa configurou à mão fica como está."""
    g = f"gpu/gpu{n}"
    novo = (f'highPrioritySensorIds=["{g}/usage"]\nlowPrioritySensorIds=["{g}/temperature"]\n'
            f'totalSensors=["{g}/usage"]')
    blocos = re.split(r"(?m)^(?=\[)", texto)
    applets = set()
    for i, b in enumerate(blocos):
        m = re.match(r"(\[Containments\]\[\d+\]\[Applets\]\[\d+\])\[Configuration\]\[Sensors\]\n", b)
        if m and _GPU_PADRAO.search(b):
            blocos[i] = _GPU_PADRAO.sub(novo, b)
            applets.add(m.group(1))
    if not applets:
        return texto
    for i, b in enumerate(blocos):
        for a in applets:
            if b.startswith(a + "[Configuration][SensorColors]\n"):
                b = re.sub(r"(?m)^gpu/[^=\n]+=.*\n?", "", b)
                blocos[i] = b.rstrip("\n") + f"\n{g}/usage={VERDE_GPU}\n" + ("\n" if b.endswith("\n\n") else "")
                applets.discard(a)
                break
    for a in applets:   # widget sem cores guardadas
        blocos.append(f"{a}[Configuration][SensorColors]\n{g}/usage={VERDE_GPU}\n\n")
    return "".join(blocos)


def consertar_sensores_gpu(caminho=None):
    """Widgets de monitor apontando para uma placa que não existe mais (gpu/gpu0 quando a NVIDIA
    virou gpu1, ou o contrário, depois de uma atualização ou troca de kernel): passam para a placa
    que existe (com mais de uma, a NVIDIA; sem NVIDIA, gpu/all). Com NVIDIA, o widget de GPU que ainda
    está no padrão do Gurim passa a mostrar a NVIDIA (uso + temperatura). Roda antes do plasmashell
    subir (env do Plasma) e ao restaurar ajustes guardados. Devolve True se mudou algo."""
    caminho = caminho or os.path.join(CONFIG, ARQUIVOS_LAYOUT[0])
    try:
        with open(caminho, encoding="utf-8") as f:
            texto = f.read()
    except OSError:
        return False
    existem = gpus_existentes()
    if not existem:
        return False
    nv = gpu_nvidia()
    usados = {int(n) for n in re.findall(r"gpu/gpu(\d+)/", texto)}
    alvo = f"gpu{existem[0]}" if len(existem) == 1 else (f"gpu{nv}" if nv is not None else "all")
    trocas = {n: alvo for n in usados if n not in existem}
    novo = re.sub(r"gpu/gpu(\d+)/", lambda m: f"gpu/{trocas.get(int(m.group(1)), 'gpu' + m.group(1))}/", texto)
    if nv is not None:
        novo = _gpu_nvidia_no_widget(novo, nv)
    if novo == texto:
        return False
    with open(caminho + ".gurim-novo", "w", encoding="utf-8") as f:
        f.write(novo)
    os.replace(caminho + ".gurim-novo", caminho)
    return True


# ------------------------------------------------------------------ monitores
def _conectores_ligados():
    """Conectores com monitor ligado agora (HDMI-A-1, DP-2...), lidos do kernel: funciona antes do
    KWin e do plasmashell subirem."""
    import glob
    nomes = []
    for st in sorted(glob.glob("/sys/class/drm/card*-*/status")):
        try:
            with open(st, encoding="utf-8") as f:
                if f.read().strip() != "connected":
                    continue
        except OSError:
            continue
        nome = os.path.basename(os.path.dirname(st)).split("-", 1)[1]
        if nome not in nomes:
            nomes.append(nome)
    return nomes


def telas_ativas():
    """Quantas telas o Plasma vai ter: os monitores ligados, descontando os desligados no
    KScreen (configuração do KWin para esse conjunto de monitores, se existir)."""
    import json
    ligados = _conectores_ligados()
    try:
        with open(os.path.join(CONFIG, "kwinoutputconfig.json"), encoding="utf-8") as f:
            dados = {b.get("name"): b.get("data") for b in json.load(f)}
        saidas = dados.get("outputs") or []
        for setup in dados.get("setups") or []:
            itens = setup.get("outputs") or []
            nomes = [saidas[i["outputIndex"]].get("connectorName") for i in itens
                     if 0 <= i.get("outputIndex", -1) < len(saidas)]
            if sorted(nomes) == sorted(ligados) and not setup.get("lidClosed"):
                ativos = sum(1 for i in itens if i.get("enabled", True))
                if ativos:
                    return ativos
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    return len(ligados)


def _blocos_containments(texto):
    """[(id, início, fim)] dos grupos [Containments][N] (só o grupo de cima, sem os applets)."""
    import re
    cab = list(re.finditer(r"^\[([^\n]*)\]\s*$", texto, re.M))
    blocos = []
    for i, m in enumerate(cab):
        g = re.fullmatch(r"Containments\]\[(\d+)", m.group(1))
        if g:
            fim = cab[i + 1].start() if i + 1 < len(cab) else len(texto)
            blocos.append((int(g.group(1)), m.end(), fim))
    return blocos


def consertar_monitores(caminho=None, telas=None):
    """Painéis e áreas de trabalho presos numa tela que não existe (lastScreen de um monitor
    desligado, de outra placa ou de outra ordem de prioridade) voltam para o monitor principal
    (tela 0 do Plasma, a de prioridade 1 no KScreen). Roda antes do plasmashell subir.
      * painel: volta se o principal ainda não tem painel naquela borda (sem empilhar dois);
      * área de trabalho: por atividade, se o principal ficou sem nenhuma, volta a que tem mais
        widgets; as outras ficam guardadas para quando o monitor voltar.
    Vale para qualquer número de containment. Devolve a lista do que mudou."""
    import re
    caminho = caminho or os.path.join(CONFIG, ARQUIVOS_LAYOUT[0])
    try:
        with open(caminho, encoding="utf-8") as f:
            texto = f.read()
    except OSError:
        return []
    telas = telas_ativas() if telas is None else telas
    if telas < 1:
        return []
    itens = {}
    for cid, ini, fim in _blocos_containments(texto):
        corpo = texto[ini:fim]
        chaves = dict(re.findall(r"^([A-Za-z]+)=(.*)$", corpo, re.M))
        try:
            tela = int(chaves.get("lastScreen", "-1"))
        except ValueError:
            tela = -1
        widgets = len(re.findall(rf"^\[Containments\]\[{cid}\]\[Applets\]\[\d+\]\s*$", texto, re.M))
        itens[cid] = dict(plugin=chaves.get("plugin", ""), atividade=chaves.get("activityId", ""),
                          borda=chaves.get("location", ""), tela=tela, widgets=widgets)
    valida = lambda t: 0 <= t < telas  # noqa: E731
    mover, mudancas = set(), []
    paineis = {c: i for c, i in itens.items() if i["plugin"] == "org.kde.panel"}
    bordas_no_principal = {i["borda"] for i in paineis.values() if i["tela"] == 0}
    for cid in sorted(paineis):
        i = paineis[cid]
        if not valida(i["tela"]) and i["borda"] not in bordas_no_principal:
            mover.add(cid)
            bordas_no_principal.add(i["borda"])
            mudancas.append(f"painel {cid}: tela {i['tela']} → principal")
    areas = {c: i for c, i in itens.items() if i["atividade"]}
    for atividade in {i["atividade"] for i in areas.values()}:
        da = {c: i for c, i in areas.items() if i["atividade"] == atividade}
        if any(i["tela"] == 0 for i in da.values()):
            continue
        orfas = [c for c, i in da.items() if not valida(i["tela"])]
        if orfas:
            cid = max(orfas, key=lambda c: (da[c]["widgets"], -c))
            mover.add(cid)
            mudancas.append(f"área de trabalho {cid}: tela {da[cid]['tela']} → principal")
    if not mover:
        return []
    partes, pos = [], 0
    for cid, ini, fim in _blocos_containments(texto):
        if cid not in mover:
            continue
        corpo = texto[ini:fim]
        if re.search(r"^lastScreen=.*$", corpo, re.M):
            corpo = re.sub(r"^lastScreen=.*$", "lastScreen=0", corpo, count=1, flags=re.M)
        else:
            corpo = "\nlastScreen=0" + corpo
        partes += [texto[pos:ini], corpo]
        pos = fim
    novo = "".join(partes) + texto[pos:]
    copia = caminho + ".gurim-monitores"
    shutil.copy2(caminho, copia)   # cópia de antes do conserto (a última)
    with open(caminho + ".gurim-novo", "w", encoding="utf-8") as f:
        f.write(novo)
    os.replace(caminho + ".gurim-novo", caminho)
    try:
        os.makedirs(DADOS, exist_ok=True)
        with open(os.path.join(DADOS, "monitores.log"), "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M ") + f"{telas} tela(s): " + "; ".join(mudancas) + "\n")
    except OSError:
        pass
    return mudancas


REGRAS_SISTEMA = "/etc/xdg/kwinrulesrc"


def garantir_regras_kwin():
    """As regras do Gurim (/etc/xdg/kwinrulesrc) só valem enquanto o usuário não tem regras
    próprias: a lista dele ([General] rules=) esconde a do sistema. Aqui as do Gurim entram uma
    vez na lista dele; se depois ele apagar uma, ela não volta."""
    import configparser
    import re
    usuario = os.path.join(CONFIG, "kwinrulesrc")
    if not (os.path.isfile(usuario) and os.path.isfile(REGRAS_SISTEMA)):
        return False
    try:
        with open(REGRAS_SISTEMA, encoding="utf-8") as f:
            sistema = f.read()
        with open(usuario, encoding="utf-8") as f:
            texto = f.read()
    except OSError:
        return False
    m = re.search(r"^rules=(.*)$", sistema, re.M)
    if not m:
        return False
    ja = ler("Regras", "Adicionadas", "")
    feitas = [r for r in ja.split(",") if r]
    m_u = re.search(r"^rules=(.*)$", texto, re.M)
    if not m_u:   # sem lista própria: as do sistema já valem
        return False
    lista = [r for r in m_u.group(1).split(",") if r]
    novas = [r for r in m.group(1).split(",") if r and r not in lista and r not in feitas]
    if not novas:
        return False
    for r in novas:
        g = re.search(rf"^\[{re.escape(r)}\]\s*$(.*?)(?=^\[|\Z)", sistema, re.M | re.S)
        if g:
            texto = texto.rstrip("\n") + f"\n\n[{r}]" + g.group(1).rstrip("\n") + "\n"
            lista.append(r)
    texto = re.sub(r"^rules=.*$", "rules=" + ",".join(lista), texto, count=1, flags=re.M)
    texto = re.sub(r"^count=\d+$", f"count={len(lista)}", texto, count=1, flags=re.M)
    with open(usuario + ".gurim-novo", "w", encoding="utf-8") as f:
        f.write(texto)
    os.replace(usuario + ".gurim-novo", usuario)
    gravar("Regras", "Adicionadas", ",".join(feitas + novas))
    return True


def monitores():
    """[(nome, descrição, prioridade, ligado)] pelo kscreen-doctor (com a sessão rodando)."""
    import json
    rc, saida = _cmd("kscreen-doctor", "-j")
    if rc != 0:
        return []
    try:
        dados = json.loads(saida)
    except ValueError:
        return []
    lista = []
    for o in dados.get("outputs", []):
        if not o.get("connected"):
            continue
        modo = next((m for m in o.get("modes", []) if m.get("id") == o.get("currentModeId")), {})
        tam = modo.get("size") or {}
        desc = o.get("name", "?")
        if tam:
            desc += f" · {tam.get('width')}×{tam.get('height')}"
        lista.append((o.get("name"), desc, o.get("priority", 0), bool(o.get("enabled"))))
    return sorted(lista, key=lambda x: (x[2] or 99))


def definir_principal(nome):
    """Monitor principal = prioridade 1 no KScreen (vale na hora; os painéis seguem o principal)."""
    rc, saida = _cmd("kscreen-doctor", f"output.{nome}.priority.1")
    return rc == 0, (f"{nome} agora é o monitor principal." if rc == 0 else saida or "Não deu para mudar.")


def restaurar_estado(layout, origem=None):
    """Volta os painéis guardados desse layout. Devolve (ok, mensagem)."""
    origem = origem or _pasta_estado(layout)
    if not os.path.isfile(os.path.join(origem, ARQUIVOS_LAYOUT[0])):
        return False, "Não há ajustes guardados desse layout."

    def copiar():
        for nome in ARQUIVOS_LAYOUT:
            arq = os.path.join(origem, nome)
            if os.path.isfile(arq):
                shutil.copy2(arq, os.path.join(CONFIG, nome))
        consertar_sensores_gpu()
        if os.path.isdir(os.path.join(origem, "plank")):
            shutil.rmtree(os.path.join(CONFIG, "plank"), ignore_errors=True)
            shutil.copytree(os.path.join(origem, "plank"), os.path.join(CONFIG, "plank"))

    _reiniciar_plasmashell(copiar)
    if not _esperar_plasmashell():
        return False, "Os seus ajustes voltaram, mas o painel do Plasma não abriu. Saia da sessão e entre de novo."
    return True, f"Layout {LAYOUTS[layout][0]} com os seus ajustes."


@_uma_troca_por_vez
def aplicar(layout, restaurar=False):
    """Aplica o layout. Devolve (ok, mensagem).
    Os ajustes do layout em uso são guardados antes; restaurar=True volta os ajustes guardados
    do layout escolhido em vez de montar o padrão do Gurim."""
    if layout not in LAYOUTS:
        return False, f"layout desconhecido: {layout}"
    if com_ilha():
        return _aplicar_ilha(layout)
    if layout == "plank" and not sessao_x11():
        return False, ("O Plank só funciona na sessão X11. Saia da sessão, escolha "
                       "“Plasma (X11)” na tela de login e escolha este layout de novo.")
    anterior = atual()
    salvar_estado(anterior)
    _marcar_troca(True)
    try:
        if restaurar and tem_estado(layout):
            gravar("Layout", "Atual", layout)
            ok, msg = restaurar_estado(layout)
            if ok:
                gravar("Layout", "Aplicado", "true")
                _reaplicar_botoes(layout)
                plank(layout == "plank")
            return ok, msg
        if tem_estado(layout):
            # o padrão vai por cima dos ajustes guardados: guarda antes, para poder voltar
            antes = _pasta_estado(layout) + ".antes-padrao"
            shutil.rmtree(antes, ignore_errors=True)
            shutil.copytree(_pasta_estado(layout), antes)
        return _aplicar_padrao(layout)
    finally:
        _marcar_troca(False)


def _aplicar_padrao(layout):
    gravar("Layout", "Atual", layout)
    if not _esperar_plasmashell():
        _reiniciar_plasmashell(lambda: None)   # travado ou fechado: abre de novo e tenta uma vez
        if not _esperar_plasmashell():
            return False, "O painel do Plasma não respondeu. Saia da sessão, entre de novo e aplique o layout."
    # montar os painéis leva alguns segundos com o plasmashell ocupado: prazo folgado
    rc, saida = _cmd(qdbus(), "org.kde.plasmashell", "/PlasmaShell",
                     "org.kde.PlasmaShell.evaluateScript", script_layout(), timeout=120)
    global ULTIMA_SAIDA
    ULTIMA_SAIDA = saida
    feitos = re.search(r"gurim: pain\S*is (\d+)", saida)   # sem UTF-8 na sessão o "é" chega trocado
    if rc != 0 or not feitos or feitos.group(1) == "0":
        return False, f"o Plasma não montou o layout: {saida}"
    gravar("Layout", "Aplicado", "true")
    _reaplicar_botoes(layout)
    plank(layout == "plank")
    return True, f"Layout {LAYOUTS[layout][0]} aplicado."


@_uma_troca_por_vez
def acertar_sessao():
    """A cada login no Plasma. A Ilha (Wayland) e os painéis do Plasma (X11) fazem o mesmo layout, e a
    pessoa pode alternar entre as duas sessões: no X11 os painéis entram; na Wayland os que o X11 pôs
    saem, guardados com os ajustes dela. Devolve (ok, mensagem)."""
    layout = atual()
    if ler("Layout", "Atual", "mac") not in LAYOUTS:     # o layout do Plank, sem o Plank
        gravar("Layout", "Atual", layout)
        if not com_ilha():
            _marcar_troca(True)
            try:
                return _aplicar_padrao(layout)
            finally:
                _marcar_troca(False)
    if sessao_x11():
        if shutil.which("ilha") is None or ler("Ilha", "Ligada", "true") == "false" or _tem_paineis(CONFIG):
            return True, "Painéis do Plasma no lugar."
        _marcar_troca(True)
        try:
            ok, msg = restaurar_estado(layout) if tem_estado(layout) else _aplicar_padrao(layout)
        finally:
            _marcar_troca(False)
        if ok:
            gravar("Layout", "PaineisX11", "true")
        return ok, msg
    if ler("Layout", "PaineisX11") == "true" and com_ilha():
        salvar_estado(layout)
        nova = ler("Layout", "IlhaPorMontar") == "true"
        if nova:
            ok, msg = _aplicar_ilha(layout)
            if not ok:
                return ok, msg
        else:
            _tirar_paineis_do_plasma()
        gravar("Layout", "PaineisX11", "false")
        gravar("Layout", "IlhaPorMontar", "false")
    return True, "Sessão conferida."


def depois_do_plasma(layout):
    """O layout foi montado pelas Configurações do Plasma (tema global "Layout Gurim …" ou um tema do
    Gurim com "Layout da área de trabalho"): termina o que o script do Plasma não faz."""
    if layout not in LAYOUTS:
        layout = atual()
    if com_ilha():
        return _aplicar_ilha(layout if layout in ILHA_LAYOUT else "mac")
    gravar("Layout", "Atual", layout)
    gravar("Layout", "Aplicado", "true")
    if ler("Janelas", "Botoes") not in ("esquerda", "direita"):
        definir_botoes(LADO_PADRAO[layout], explicito=False)
    plank(layout == "plank" and sessao_x11())
    return True, f"Layout {LAYOUTS[layout][0]} aplicado pelo Plasma."


# ------------------------------------------------------------------ perfis de desempenho
PERFIS = {
    "economico": ("Econômico", "Para PCs com pouca memória ou placa fraca: sem transparência nem desfoque, "
                               "sem animações, sem busca de arquivos."),
    "padrao": ("Padrão", "O Gurim como vem: vidro com desfoque leve, as animações do Gurim, busca de arquivos "
                         "desligada."),
    "completo": ("Completo", "Tudo ligado: vidro com desfoque mais forte, animações, busca de arquivos pelo nome "
                             "no menu."),
}
# o que cada perfil grava no ~/.config (None = apaga a chave: volta ao padrão do Gurim em /etc/xdg)
_ANIMACOES = ("bouncingWindowsEnabled", "kinetic_squashEnabled", "kinetic_maximizeEnabled")
AJUSTES_PERFIL = {
    "economico": [("kdeglobals", "KDE", "AnimationDurationFactor", "0")] +
                 [("kwinrc", "Plugins", k, "false") for k in _ANIMACOES] +
                 [("kwinrc", "Effect-better-blur-dx", "BlurStrength", None),
                  ("baloofilerc", "Basic Settings", "Indexing-Enabled", "false")],
    "padrao": [("kdeglobals", "KDE", "AnimationDurationFactor", None)] +
              [("kwinrc", "Plugins", k, None) for k in _ANIMACOES] +
              [("kwinrc", "Effect-better-blur-dx", "BlurStrength", None),
               ("baloofilerc", "Basic Settings", "Indexing-Enabled", "false")],
    "completo": [("kdeglobals", "KDE", "AnimationDurationFactor", None)] +
                [("kwinrc", "Plugins", k, None) for k in _ANIMACOES] +
                [("kwinrc", "Effect-better-blur-dx", "BlurStrength", "5"),
                 ("baloofilerc", "Basic Settings", "Indexing-Enabled", "true"),
                 ("baloofilerc", "General", "only basic indexing", "true")],
}


def perfil_atual():
    v = ler("Desempenho", "Perfil", "padrao")
    return v if v in PERFIS else "padrao"


def perfil_sugerido():
    """Pela memória e pelos núcleos: até 6 GB ou 2 núcleos → Econômico; 16 GB e 8 núcleos → Completo."""
    try:
        with open("/proc/meminfo", encoding="utf-8") as f:
            gb = int(f.readline().split()[1]) / 1024 / 1024
    except (OSError, ValueError, IndexError):
        gb = 8
    nucleos = os.cpu_count() or 4
    if gb < 6 or nucleos <= 2:
        return "economico"
    if gb >= 15 and nucleos >= 8:
        return "completo"
    return "padrao"


def _acabamento():
    try:
        with open(os.path.join(CONFIG, "gurim", "acabamento"), encoding="utf-8") as f:
            return f.read().strip() or "vidro"
    except OSError:
        return "vidro"


def aplicar_perfil(perfil):
    """Aplica o perfil de desempenho. Devolve (ok, mensagem). O acabamento (vidro/fosco/opaco) é do
    gurim-tema: o Econômico guarda o de antes e põe o opaco; sair do Econômico devolve o de antes."""
    if perfil not in PERFIS:
        return False, f"perfil desconhecido: {perfil}"
    antes = perfil_atual()
    for arquivo, grupo, chave, valor in AJUSTES_PERFIL[perfil]:
        if valor is None:
            _cmd("kwriteconfig6", "--file", arquivo, "--group", grupo, "--key", chave, "--delete")
        else:
            _cmd("kwriteconfig6", "--file", arquivo, "--group", grupo, "--key", chave, valor)
    if perfil == "economico" and _acabamento() != "opaco":
        gravar("Desempenho", "AcabamentoAntes", _acabamento())
        _cmd("gurim-tema", "opaco")
    elif perfil != "economico" and antes == "economico":
        volta = ler("Desempenho", "AcabamentoAntes", "vidro")
        if volta in ("vidro", "fosco") and _acabamento() == "opaco":
            _cmd("gurim-tema", volta)
    if shutil.which("balooctl6"):
        _cmd("balooctl6", "enable" if perfil == "completo" else "disable")
    gravar("Desempenho", "Perfil", perfil)
    _cmd(qdbus(), "org.kde.KWin", "/KWin", "reconfigure")
    return True, f"Desempenho: {PERFIS[perfil][0]}."


def tem_configuracao_usuario(layout):
    return os.path.isfile(os.path.join(_pasta_estado(layout) + ".antes-padrao", ARQUIVOS_LAYOUT[0])) \
        or tem_estado(layout)


@_uma_troca_por_vez
def restaurar_usuario(layout):
    """Botão "Restaurar configuração do usuário": volta a última configuração do usuário nesse
    layout (a de antes do padrão do Gurim, se ele foi aplicado por cima). Devolve (ok, mensagem)."""
    if layout not in LAYOUTS:
        return False, f"layout desconhecido: {layout}"
    if com_ilha():
        return _aplicar_ilha(layout)
    if layout == "plank" and not sessao_x11():
        return False, "O Plank só funciona na sessão X11."
    antes = _pasta_estado(layout) + ".antes-padrao"
    origem = antes if os.path.isfile(os.path.join(antes, ARQUIVOS_LAYOUT[0])) else _pasta_estado(layout)
    anterior = atual()
    if anterior != layout:
        salvar_estado(anterior)
    _marcar_troca(True)
    try:
        gravar("Layout", "Atual", layout)
        ok, msg = restaurar_estado(layout, origem)
        if ok:
            gravar("Layout", "Aplicado", "true")
            plank(layout == "plank")
            shutil.rmtree(antes, ignore_errors=True)
            msg = f"Layout {LAYOUTS[layout][0]} com a sua última configuração."
        return ok, msg
    finally:
        _marcar_troca(False)


# ------------------------------------------------------------------ "Salvar meu layout"
def _ler_arquivo_gurim(nome, padrao=""):
    try:
        with open(os.path.join(CONFIG, "gurim", nome), encoding="utf-8") as f:
            return f.read().strip() or padrao
    except OSError:
        return padrao


def _slug(nome):
    import re
    import unicodedata
    s = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:40] or "meu-layout"


def salvar_meu_layout(nome):
    """Guarda a área de trabalho inteira com um nome (painéis, Dock, widgets, tema, acabamento,
    botões das janelas e tema de ícones). Devolve (ok, mensagem)."""
    import json
    nome = nome.strip()
    if not nome:
        return False, "Dê um nome ao layout."
    pasta = os.path.join(SALVOS, _slug(nome))
    base = atual()
    if not _guardar(pasta, base):
        return False, "Não consegui ler a configuração dos painéis."
    info = {"nome": nome, "base": base, "data": time.strftime("%d/%m/%Y %H:%M"),
            "tema": _ler_arquivo_gurim("tema", "automatico"),
            "acabamento": _ler_arquivo_gurim("acabamento", "vidro"),
            "botoes": lado_botoes(),
            "icones": _cmd("kreadconfig6", "--file", "kdeglobals", "--group", "Icons", "--key", "Theme")[1]}
    with open(os.path.join(pasta, "layout.json"), "w", encoding="utf-8") as f:
        json.dump(info, f, ensure_ascii=False, indent=2)
    return True, f"“{nome}” salvo. Ele aparece em Meus layouts."


def meus_layouts():
    import json
    lista = []
    for slug in sorted(os.listdir(SALVOS)) if os.path.isdir(SALVOS) else []:
        try:
            with open(os.path.join(SALVOS, slug, "layout.json"), encoding="utf-8") as f:
                info = json.load(f)
        except (OSError, ValueError):
            continue
        info["id"] = slug
        lista.append(info)
    return lista


@_uma_troca_por_vez
def aplicar_meu_layout(slug):
    import json
    pasta = os.path.join(SALVOS, slug)
    try:
        with open(os.path.join(pasta, "layout.json"), encoding="utf-8") as f:
            info = json.load(f)
    except (OSError, ValueError):
        return False, "Layout salvo não encontrado."
    base = info.get("base") if info.get("base") in LAYOUTS else "mac"
    if base == "plank" and not sessao_x11():
        return False, "Este layout usa o Plank, que só funciona na sessão X11."
    salvar_estado(atual())
    _marcar_troca(True)
    try:
        gravar("Layout", "Atual", base)
        ok, msg = restaurar_estado(base, pasta)
        if not ok:
            return ok, msg
        gravar("Layout", "Aplicado", "true")
        plank(base == "plank")
    finally:
        _marcar_troca(False)
    if info.get("icones"):
        _cmd("kwriteconfig6", "--notify", "--file", "kdeglobals", "--group", "Icons", "--key", "Theme",
             info["icones"])
        mudar = "/usr/lib/x86_64-linux-gnu/libexec/plasma-changeicons"
        if os.path.exists(mudar):
            _cmd(mudar, info["icones"])
    if info.get("botoes") in ("esquerda", "direita"):
        definir_botoes(info["botoes"])
    for chave in ("acabamento", "tema"):
        if info.get(chave):
            _cmd("gurim-tema", info[chave])
    return True, f"“{info.get('nome', slug)}” aplicado."


def apagar_meu_layout(slug):
    shutil.rmtree(os.path.join(SALVOS, slug), ignore_errors=True)


# ------------------------------------------------------------------ vigia (tempo real)
def vigiar():
    """Autostart: guarda os ajustes do layout em uso a cada mudança que o Plasma grava."""
    if com_ilha():
        return 0   # com a Ilha não há painéis do Plasma a guardar; ela guarda o que é dela
    import fcntl
    from gi.repository import Gio, GLib
    trava = open(os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "gurim-layout-vigia.lock"), "w")
    try:
        fcntl.flock(trava, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return 0   # já está rodando
    pendente = [0]

    def guardar():
        pendente[0] = 0
        if not trocando():
            salvar_estado(atual())
        return False

    def mudou(*_a):
        if pendente[0]:
            GLib.source_remove(pendente[0])
        pendente[0] = GLib.timeout_add_seconds(4, guardar)

    monitores = []
    caminhos = [os.path.join(CONFIG, n) for n in ARQUIVOS_LAYOUT]
    for c in caminhos:
        m = Gio.File.new_for_path(c).monitor_file(Gio.FileMonitorFlags.WATCH_MOVES, None)
        m.connect("changed", mudou)
        monitores.append(m)
    m = Gio.File.new_for_path(os.path.join(CONFIG, "plank")).monitor_directory(Gio.FileMonitorFlags.NONE, None)
    m.connect("changed", mudou)
    monitores.append(m)
    GLib.timeout_add_seconds(20, guardar)   # um retrato logo depois do login
    GLib.MainLoop().run()
    return 0


def perguntar_restaurar(janela, layout):
    """Se há ajustes guardados desse layout, pergunta o que usar.
    Devolve True (ajustes do usuário), False (padrão do Gurim) ou None (cancelou)."""
    if layout == atual() or not tem_estado(layout):
        return False
    from gi.repository import Gtk
    d = Gtk.MessageDialog(transient_for=janela, modal=True, message_type=Gtk.MessageType.QUESTION,
                          buttons=Gtk.ButtonsType.NONE,
                          text=f"Restaurar os seus ajustes do layout {LAYOUTS[layout][0]}?")
    d.format_secondary_text(
        "Você já usou este layout e ele foi guardado com os seus ajustes "
        f"(painéis, widgets e Dock) em {data_estado(layout)}. Os ajustes do layout atual "
        "também ficam guardados para quando você voltar a ele.")
    d.add_button("Cancelar", Gtk.ResponseType.CANCEL)
    d.add_button("Usar o padrão do Gurim", 2)
    d.add_button("Restaurar meus ajustes", 1).get_style_context().add_class("suggested-action")
    d.set_default_response(1)
    r = d.run()
    d.destroy()
    return {1: True, 2: False}.get(r)


AGUARDE_LONGO = 45   # segundos até o aviso deixar a pessoa fechá-lo


def janela_aguarde(janela, titulo, texto=None):
    """Enquanto uma troca de layout ou de visual roda: uma janela por cima do app, que não deixa clicar
    de novo e explica que a barra some por uns segundos. Devolve a janela; quem chamou a fecha
    (destroy) no fim."""
    from gi.repository import GLib, Gtk
    w = Gtk.Window(type=Gtk.WindowType.TOPLEVEL, transient_for=janela, modal=True, decorated=False,
                   resizable=False, deletable=False, skip_taskbar_hint=True,
                   window_position=Gtk.WindowPosition.CENTER_ON_PARENT, default_width=420)
    w.get_style_context().add_class("gurim-aguarde")
    prov = Gtk.CssProvider()
    prov.load_from_data(b"""
        .gurim-aguarde { background-color: @theme_bg_color; border: 1px solid alpha(@theme_fg_color, 0.14);
                         border-radius: 4px; }
        .gurim-aguarde .titulo { font-size: 14pt; font-weight: 800; }
        .gurim-aguarde .texto { color: alpha(@theme_fg_color, 0.72); }
        .gurim-aguarde .tempo { font-family: "JetBrains Mono", monospace; font-size: 8.5pt;
                                letter-spacing: 1px; color: alpha(@theme_fg_color, 0.5); }
    """)
    w.get_style_context().add_provider(prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    caixa = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, margin=24)
    linha = Gtk.Box(spacing=14)
    giro = Gtk.Spinner(active=True)
    giro.set_size_request(28, 28)
    linha.pack_start(giro, False, False, 0)
    rot = Gtk.Label(label=titulo, xalign=0)
    rot.get_style_context().add_class("titulo")
    linha.pack_start(rot, True, True, 0)
    caixa.pack_start(linha, False, False, 0)
    corpo = Gtk.Label(label=texto or "A barra e a área de trabalho somem por alguns segundos e voltam sozinhas. "
                      "Seus apps continuam abertos: não precisa fazer nada.", xalign=0, wrap=True,
                      max_width_chars=48)
    corpo.get_style_context().add_class("texto")
    caixa.pack_start(corpo, False, False, 0)
    tempo = Gtk.Label(label="", xalign=0)
    tempo.get_style_context().add_class("tempo")
    caixa.pack_start(tempo, False, False, 0)
    fechar = Gtk.Button(label="Fechar este aviso", halign=Gtk.Align.END, no_show_all=True)
    fechar.connect("clicked", lambda *_a: w.hide())   # quem chamou ainda o destrói quando a troca acabar
    caixa.pack_start(fechar, False, False, 0)
    for c in (linha, rot, corpo, tempo):
        c.get_style_context().add_provider(prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    w.add(caixa)
    inicio = time.time()

    def tique():
        if not w.get_realized() and w.in_destruction():
            return False
        passou = int(time.time() - inicio)
        tempo.set_text(f"{passou} S")
        if passou >= AGUARDE_LONGO and not fechar.get_visible():
            corpo.set_text("Está demorando mais do que o normal. Você pode fechar este aviso e continuar usando o "
                           "computador: a troca segue e o resultado aparece no aplicativo.")
            fechar.show()
        return True
    fonte = GLib.timeout_add(1000, tique)
    w.connect("destroy", lambda *_a: GLib.source_remove(fonte))
    w.show_all()
    return w


# ------------------------------------------------------------------ prévia (GTK/cairo)
def _ret(cr, x, y, w, h, r):
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


def desenhar_previa(cr, w, h, tipo, lado, fundo=None):
    """Mini desktop do layout `tipo` com os botões das janelas do `lado` escolhido."""
    _ret(cr, 0, 0, w, h, 12)
    cr.clip()
    if fundo is not None:
        from gi.repository import Gdk  # noqa: import tardio (só com GTK carregado)
        Gdk.cairo_set_source_pixbuf(cr, fundo, 0, 0)
        cr.paint()
    else:
        cr.set_source_rgb(0.05, 0.1, 0.22)
        cr.paint()
    # janela de exemplo (vidro)
    cr.set_source_rgba(0.08, 0.1, 0.16, 0.78)
    _ret(cr, w * 0.2, h * 0.2, w * 0.56, h * 0.5, 7)
    cr.fill()
    for i, cor in enumerate(((1, 0.37, 0.34), (1, 0.74, 0.18), (0.16, 0.79, 0.25))):
        cx = w * 0.2 + 10 + i * 9 if lado == "esquerda" else w * 0.76 - 10 - (2 - i) * 9
        cr.set_source_rgb(*cor)
        cr.arc(cx, h * 0.2 + 8, 3, 0, 2 * math.pi)
        cr.fill()
    cores = [(0.23, 0.44, 0.88), (0.96, 0.72, 0), (0.9, 0.3, 0.3), (0.3, 0.8, 0.5),
             (0.6, 0.4, 0.9), (0.95, 0.5, 0.2)]
    if tipo in ("mac", "plank"):
        cr.set_source_rgba(0.02, 0.04, 0.1, 0.55)
        cr.rectangle(0, 0, w, 14)
        cr.fill()
        cr.set_source_rgba(1, 1, 1, 0.85)
        cr.arc(10, 7, 3.5, 0, 2 * math.pi)
        cr.fill()
        for i in range(3):   # sensores CPU/RAM/GPU
            cr.set_source_rgba(1, 1, 1, 0.45)
            cr.rectangle(w - 118 + i * 20, 5, 15, 4)
            cr.fill()
        cr.set_source_rgba(1, 1, 1, 0.8)
        cr.rectangle(w - 48, 5, 38, 4)
        cr.fill()
        dw = w * 0.5
        dy = h - 30 if tipo == "mac" else h - 28
        cr.set_source_rgba(1, 1, 1, 0.22 if tipo == "mac" else 0.32)
        _ret(cr, (w - dw) / 2, dy, dw, 24, 9 if tipo == "mac" else 5)
        cr.fill()
        for i, cor in enumerate(cores):
            cr.set_source_rgb(*cor)
            _ret(cr, (w - dw) / 2 + 8 + i * (dw - 16) / len(cores), dy + 4,
                 (dw - 16) / len(cores) - 4, 16, 4)
            cr.fill()
    else:
        cr.set_source_rgba(0.02, 0.04, 0.1, 0.7)
        cr.rectangle(0, h - 24, w, 24)
        cr.fill()
        n = len(cores) + 1
        larg = n * 22
        x0 = (w - larg) / 2
        cr.set_source_rgba(1, 1, 1, 0.9)
        cr.arc(x0 + 9, h - 12, 6, 0, 2 * math.pi)
        cr.fill()
        for i, cor in enumerate(cores):
            cr.set_source_rgb(*cor)
            _ret(cr, x0 + 22 * (i + 1) + 2, h - 20, 16, 16, 4)
            cr.fill()
        cr.set_source_rgba(1, 1, 1, 0.8)
        cr.rectangle(w - 46, h - 14, 36, 4)
        cr.fill()


# ------------------------------------------------------------------ tema de ícones
MUDAR_ICONES = "/usr/lib/x86_64-linux-gnu/libexec/plasma-changeicons"


def temas_de_icones(pastas=None):
    """[(id, nome)] dos temas de ícones instalados (os do Gurim primeiro; sem cursores nem temas ocultos)."""
    import configparser
    dados = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    achados = {}
    for pasta in pastas or ("/usr/share/icons", os.path.join(dados, "icons")):
        try:
            nomes = os.listdir(pasta)
        except OSError:
            continue
        for ident in nomes:
            c = configparser.RawConfigParser(strict=False, interpolation=None)
            try:
                c.read(os.path.join(pasta, ident, "index.theme"), encoding="utf-8")
                t = c["Icon Theme"]
            except (KeyError, configparser.Error, UnicodeDecodeError, OSError):
                continue
            if ident in achados or ident == "hicolor" or not t.get("directories", "").strip() or \
                    t.get("hidden", "").strip().lower() == "true":
                continue
            achados[ident] = t.get("name[pt_br]") or t.get("name") or ident
    return sorted(achados.items(), key=lambda i: (not i[0].startswith("Gurim"), i[1].lower()))


def icones_atuais():
    return _cmd("kreadconfig6", "--file", "kdeglobals", "--group", "Icons", "--key", "Theme")[1].strip()


PREF_ICONES = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "gurim/icones.json")


def botoes_seguem_janela():
    """True (padrão): setas, busca e outros botões dos programas usam a cor da janela, não a do pacote."""
    try:
        with open(PREF_ICONES, encoding="utf-8") as f:
            return json.load(f).get("controles") != "pacote"
    except (OSError, ValueError, AttributeError):
        return True


def definir_botoes_dos_programas(seguir):
    os.makedirs(os.path.dirname(PREF_ICONES), exist_ok=True)
    with open(PREF_ICONES + ".novo", "w", encoding="utf-8") as f:
        json.dump({"controles": "janela" if seguir else "pacote"}, f)
    os.replace(PREF_ICONES + ".novo", PREF_ICONES)
    _cmd("/usr/lib/gurim/gurim-icones-destaque")
    _avisar_icones()
    return True, ("Os botões dos programas acompanham a cor da janela." if seguir else
                  "Os botões dos programas usam a cor do pacote de ícones.")


def _avisar_icones():
    for grupo in range(6):   # área de trabalho, barras, painel, menus... cada um guarda os seus
        _cmd("dbus-send", "--session", "--type=signal", "/KIconLoader", "org.kde.KIconLoader.iconChanged",
             f"int32:{grupo}")


def definir_icones(tema):
    """Troca o tema de ícones na hora em tudo: Plasma e apps Qt (plasma-changeicons avisa os abertos), apps GTK
    (gsettings, que os abertos e os Flatpaks acompanham) e a Ilha, que guarda as imagens e precisa reiniciar."""
    nomes = dict(temas_de_icones())
    if tema not in nomes:
        return False, "Esse tema de ícones não está instalado."
    if os.path.exists(MUDAR_ICONES):
        _cmd(MUDAR_ICONES, tema)
    if icones_atuais() != tema:
        _cmd("kwriteconfig6", "--notify", "--file", "kdeglobals", "--group", "Icons", "--key", "Theme", tema)
    if icones_atuais() != tema:
        return False, "O Plasma não aceitou a troca do tema de ícones."
    _cmd("gsettings", "set", "org.gnome.desktop.interface", "icon-theme", tema)
    _cmd("/usr/lib/gurim/gurim-icones-destaque")
    _avisar_icones()
    # com o gurim-tema-vigia ligado é ele que reinicia a Ilha; sem ele, reinicia daqui
    if _cmd("pgrep", "-u", str(os.getuid()), "-f", "gurim-tema-vigia")[0] != 0:
        _cmd("systemctl", "--user", "try-restart", "ilha.service")
    return True, f"Ícones: {nomes[tema]}. A troca já vale nos apps abertos."
