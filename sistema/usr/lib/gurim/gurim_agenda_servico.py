"""Gurim Agenda: serviço em segundo plano (gurim-agenda --servico, unidade systemd --user gurim-agenda.service).

Toca alarmes e temporizadores e avisa lembretes, eventos e datas especiais com a janela fechada.
Uma vez por segundo compara o relógio com a última checagem (guardada em servico.json): o que caiu
no meio é avisado. Depois de desligar ou suspender, o que passou há mais de 3 minutos vira "perdido"
(aviso sem tocar), até 12 h para trás.

Avisos pelo org.freedesktop.Notifications, com botões (Soneca / Desligar / Adiar / Concluir).
Som pelo pw-play (ou paplay), em laço, com volume gradual. Barramento: io.github.gurim.Agenda.Servico
(Parar, Soneca, Estado, Testar) para o app mostrar o que está tocando e parar.
"""
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta

from gi.repository import Gio, GLib

sys.path.insert(1, "/usr/lib/gurim")
import gurim_agenda_dados as D  # noqa: E402
import gurim_agenda_google as G  # noqa: E402

NOME_BARRAMENTO = "io.github.gurim.Agenda.Servico"
CAMINHO = "/io/github/gurim/Agenda/Servico"
INTERFACE = """
<node>
  <interface name="io.github.gurim.Agenda.Servico">
    <method name="Parar"/>
    <method name="Soneca"/>
    <method name="Estado"><arg type="s" direction="out"/></method>
    <method name="Testar">
      <arg type="s" direction="in"/><arg type="d" direction="in"/><arg type="b" direction="in"/>
    </method>
    <signal name="Mudou"/>
  </interface>
</node>
"""
ATRASO_PERDIDO = 180          # s: passou disso, o alarme vira "perdido" (não toca)
JANELA_MAX = 12 * 3600        # s: o que passou há mais tempo é ignorado
TOQUE_MAX_ALARME = 10 * 60    # s tocando no máximo
TOQUE_MAX_TEMPORIZADOR = 60


def _agora():
    return datetime.now().replace(microsecond=0)


class Toque:
    """Toca um arquivo em laço, com volume gradual, até parar() ou o tempo máximo."""

    def __init__(self, arquivo, volume=0.8, gradual=True, maximo=TOQUE_MAX_ALARME):
        self.arquivo = arquivo
        self.volume = max(0.05, min(1.0, float(volume)))
        self.gradual = gradual
        self.inicio = time.monotonic()
        self.maximo = maximo
        self.proc = None
        self.parado = False
        self._fonte = GLib.timeout_add(250, self._laco)
        self._laco()

    def _vol_agora(self):
        if not self.gradual:
            return self.volume
        t = time.monotonic() - self.inicio
        return min(self.volume, 0.12 + (self.volume - 0.12) * t / 30.0) if self.volume > 0.12 else self.volume

    def _laco(self):
        if self.parado:
            return False
        if time.monotonic() - self.inicio > self.maximo:
            self.parar()
            return False
        if self.proc is None or self.proc.poll() is not None:
            self.proc = tocar(self.arquivo, self._vol_agora())
            if self.proc is None:          # sem player: não insiste
                self.parado = True
                return False
        return True

    def parar(self):
        self.parado = True
        if self._fonte:
            GLib.source_remove(self._fonte)
            self._fonte = None
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
        self.proc = None


def tocar(arquivo, volume):
    """Toca uma vez (sem esperar). Devolve o Popen ou None."""
    if not arquivo:
        return None
    if shutil.which("pw-play"):
        cmd = ["pw-play", f"--volume={volume:.2f}", "--media-role=Notification", arquivo]
    elif shutil.which("paplay"):
        cmd = ["paplay", f"--volume={int(volume * 65536)}", arquivo]
    else:
        return None
    try:
        return subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        return None


class Servico:
    def __init__(self, arquivo=None, estado=None, notificar=True):
        self.arquivo = arquivo or D.ARQUIVO
        self.arq_estado = estado or D.ESTADO_SERVICO
        self.notificar_de_verdade = notificar
        self.tocando = {}          # chave -> {"toque", "notif", "tipo", "id", "titulo"}
        self.notifs = {}           # id da notificação -> chave
        self.avisos = []           # (tipo, titulo, corpo) — para os testes
        self.bus = None
        self._mtime = None
        self.dados = D.ler(self.arquivo)
        est = self._ler_estado()
        agora = _agora()
        try:
            ult = datetime.fromisoformat(est.get("ultimo", ""))
        except ValueError:
            ult = agora
        self.ultimo = max(min(ult, agora), agora - timedelta(seconds=JANELA_MAX))

    # ---------------------------------------------------------------- estado
    def _ler_estado(self):
        try:
            with open(self.arq_estado, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    def _gravar_estado(self):
        try:
            os.makedirs(os.path.dirname(self.arq_estado), exist_ok=True)
            tmp = self.arq_estado + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"ultimo": self.ultimo.isoformat(), "batida": time.time(), "pid": os.getpid(),
                           "tocando": [{"tipo": v["tipo"], "titulo": v["titulo"]} for v in self.tocando.values()]},
                          f)
            os.replace(tmp, self.arq_estado)
        except OSError:
            pass

    def _recarregar_se_mudou(self):
        try:
            m = os.stat(self.arquivo).st_mtime_ns
        except OSError:
            m = None
        if m != self._mtime:
            self._mtime = m
            self.dados = D.ler(self.arquivo)

    def _alterar(self, funcao):
        self.dados, r = D.alterar(funcao, self.arquivo)
        try:
            self._mtime = os.stat(self.arquivo).st_mtime_ns
        except OSError:
            pass
        return r

    # ---------------------------------------------------------------- barramento
    def ligar_barramento(self):
        try:
            self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        except GLib.Error:
            self.bus = None
            return True
        no = Gio.DBusNodeInfo.new_for_xml(INTERFACE)
        self.bus.register_object(CAMINHO, no.interfaces[0], self._metodo, None, None)
        r = self.bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                               "RequestName", GLib.Variant("(su)", (NOME_BARRAMENTO, 4)),  # 4 = não enfileirar
                               GLib.VariantType("(u)"), Gio.DBusCallFlags.NONE, -1, None)
        if r.unpack()[0] not in (1, 4):
            return False            # outro serviço já está rodando
        self.bus.signal_subscribe("org.freedesktop.Notifications", "org.freedesktop.Notifications",
                                  "ActionInvoked", "/org/freedesktop/Notifications", None,
                                  Gio.DBusSignalFlags.NONE, self._acao)
        self.bus.signal_subscribe("org.freedesktop.Notifications", "org.freedesktop.Notifications",
                                  "NotificationClosed", "/org/freedesktop/Notifications", None,
                                  Gio.DBusSignalFlags.NONE, self._fechou)
        return True

    def _metodo(self, _con, _rem, _cam, _int, metodo, params, inv):
        if metodo == "Parar":
            self.parar_tudo()
            inv.return_value(None)
        elif metodo == "Soneca":
            for chave in list(self.tocando):
                if self.tocando[chave]["tipo"] == "alarme":
                    self.soneca(chave)
                else:
                    self.parar(chave)
            inv.return_value(None)
        elif metodo == "Estado":
            inv.return_value(GLib.Variant("(s)", (json.dumps(
                [{"tipo": v["tipo"], "titulo": v["titulo"], "id": v["id"]} for v in self.tocando.values()]),)))
        elif metodo == "Testar":
            toque, vol, ligar = params.unpack()
            self.parar("teste")
            if ligar:
                self._comecar_toque("teste", "teste", "", "Teste de som", D.caminho_som(toque), vol, False, 8)
            inv.return_value(None)

    def _emitir_mudou(self):
        self._gravar_estado()
        if self.bus:
            try:
                self.bus.emit_signal(None, CAMINHO, NOME_BARRAMENTO, "Mudou", None)
            except GLib.Error:
                pass

    # ---------------------------------------------------------------- avisos
    def notificar(self, tipo, titulo, corpo, acoes=(), critica=False, chave=None, icone="gurim-agenda"):
        self.avisos.append((tipo, titulo, corpo))
        nid = 0
        if self.bus and self.notificar_de_verdade:
            lista = []
            for k, t in list(acoes) + [("default", "Abrir")]:
                lista += [k, t]
            dicas = {"urgency": GLib.Variant("y", 2 if critica else 1),
                     "desktop-entry": GLib.Variant("s", "io.github.gurim.Agenda"),
                     "category": GLib.Variant("s", "x-gurim.agenda")}
            if critica:
                dicas["resident"] = GLib.Variant("b", True)
            try:
                r = self.bus.call_sync("org.freedesktop.Notifications", "/org/freedesktop/Notifications",
                                       "org.freedesktop.Notifications", "Notify",
                                       GLib.Variant("(susssasa{sv}i)", ("Gurim Agenda", 0, icone, titulo, corpo, lista,
                                                                        dicas, 0 if critica else -1)),
                                       GLib.VariantType("(u)"), Gio.DBusCallFlags.NONE, 3000, None)
                nid = r.unpack()[0]
            except GLib.Error:
                nid = 0
        if nid and chave:
            self.notifs[nid] = chave
        return nid

    def _fechar_notif(self, nid):
        if self.bus and nid:
            try:
                self.bus.call_sync("org.freedesktop.Notifications", "/org/freedesktop/Notifications",
                                   "org.freedesktop.Notifications", "CloseNotification", GLib.Variant("(u)", (nid,)),
                                   None, Gio.DBusCallFlags.NONE, 2000, None)
            except GLib.Error:
                pass

    def _acao(self, _c, _r, _o, _i, _s, params):
        nid, acao = params.unpack()
        chave = self.notifs.get(nid)
        if chave is None:
            return
        if acao == "default":
            subprocess.Popen(["gurim-agenda"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            acao = "parar" if chave in self.tocando else ""
        if acao == "soneca":
            self.soneca(chave)
        elif acao == "parar":
            self.parar(chave)
        elif acao.startswith("adiar:"):
            self.adiar_lembrete(chave.split(":", 1)[1], int(acao.split(":")[1]))
        elif acao == "concluir":
            ident = chave.split(":", 1)[1]
            self._alterar(lambda d: D.concluir_lembrete(D.achar(d["lembretes"], ident) or {}))
        elif acao == "reiniciar":
            ident = chave.split(":", 1)[1]
            self.parar(chave)

            def reiniciar(d):
                t = D.achar(d["temporizadores"], ident)
                if t:
                    t["fim"], t["tocou"] = time.time() + t["duracao"], False
            self._alterar(reiniciar)

    def _fechou(self, _c, _r, _o, _i, _s, params):
        nid, motivo = params.unpack()
        chave = self.notifs.pop(nid, None)
        if chave and motivo == 2 and chave in self.tocando:   # 2 = a pessoa fechou o aviso
            self.parar(chave)

    # ---------------------------------------------------------------- toques
    def _comecar_toque(self, chave, tipo, ident, titulo, arquivo, volume, gradual, maximo):
        self.parar(chave)
        toque = Toque(arquivo, volume, gradual, maximo) if arquivo else None
        self.tocando[chave] = {"toque": toque, "notif": 0, "tipo": tipo, "id": ident, "titulo": titulo}
        if toque:
            GLib.timeout_add_seconds(maximo + 1, self._expirou, chave, toque)
        self._emitir_mudou()

    def _expirou(self, chave, toque):
        v = self.tocando.get(chave)
        if v and v["toque"] is toque:
            self.parar(chave)
        return False

    def parar(self, chave):
        v = self.tocando.pop(chave, None)
        if not v:
            return
        if v["toque"]:
            v["toque"].parar()
        if v["notif"]:
            self.notifs.pop(v["notif"], None)
            self._fechar_notif(v["notif"])
        self._emitir_mudou()

    def parar_tudo(self):
        for chave in list(self.tocando):
            self.parar(chave)

    def soneca(self, chave):
        v = self.tocando.get(chave)
        ident = v["id"] if v else chave.split(":", 1)[-1]
        self.parar(chave)

        def f(d):
            al = D.achar(d["alarmes"], ident)
            if al:
                minutos = int(al.get("soneca") or d["config"].get("soneca", 5))
                al["soneca_ate"] = time.time() + minutos * 60
                al["ativo"] = True
                return minutos
            return 0
        minutos = self._alterar(f)
        if minutos:
            self.notificar("soneca", "Soneca", f"O alarme toca de novo em {minutos} min.")

    def adiar_lembrete(self, ident, minutos):
        def f(d):
            lb = D.achar(d["lembretes"], ident)
            if lb:
                lb["quando"] = (_agora() + timedelta(minutes=minutos)).isoformat(timespec="minutes")
                lb["avisado"] = ""
        self._alterar(f)

    # ---------------------------------------------------------------- checagem
    def checar(self, agora=None):
        """Avisa o que caiu entre a última checagem e agora. Devolve a lista de avisos novos."""
        agora = agora or _agora()
        self._recarregar_se_mudou()
        antes = len(self.avisos)
        ult = self.ultimo
        if agora < ult:                     # relógio voltou (troca de fuso, ajuste): só segue
            self.ultimo = agora
            return []
        ult = max(ult, agora - timedelta(seconds=JANELA_MAX))
        d = self.dados
        cfg = d["config"]
        mudancas = []

        # alarmes
        for al in d["alarmes"]:
            p = D.proximo_alarme(al, ult)
            if not p or p > agora:
                continue
            atraso = (agora - p).total_seconds()
            nome = al.get("nome") or "Alarme"
            hora = D.hora_texto(p, cfg.get("formato_24h", True))
            if atraso > ATRASO_PERDIDO:
                self.notificar("perdido", f"Alarme perdido: {nome}", f"Era para tocar às {hora} "
                               f"({D.dia_relativo(p.date(), agora.date())}). O computador estava desligado ou suspenso.")
            else:
                chave = "alarme:" + al["id"]
                self._comecar_toque(chave, "alarme", al["id"], nome, D.caminho_som(al.get("toque") or cfg["toque"]),
                                    al.get("volume", cfg["volume"]), al.get("gradual", cfg["gradual"]),
                                    TOQUE_MAX_ALARME)
                soneca = int(al.get("soneca") or cfg.get("soneca", 5))
                nid = self.notificar("alarme", f"⏰ {nome} — {hora}", al.get("descricao") or "Hora do alarme.",
                                     [("soneca", f"Soneca {soneca} min"), ("parar", "Desligar")], True, chave,
                                     "alarm-symbolic")
                if chave in self.tocando:
                    self.tocando[chave]["notif"] = nid
            mudancas.append(("alarme", al["id"]))

        # temporizadores
        for t in d["temporizadores"]:
            if t.get("fim") and t["fim"] <= agora.timestamp() + 0.5 and not t.get("tocou"):
                nome = t.get("nome") or "Temporizador"
                atrasado = agora.timestamp() - t["fim"] > ATRASO_PERDIDO
                chave = "temporizador:" + t["id"]
                if not atrasado:
                    self._comecar_toque(chave, "temporizador", t["id"], nome,
                                        D.caminho_som(t.get("toque") or cfg["toque_temporizador"]),
                                        cfg["volume"], False, TOQUE_MAX_TEMPORIZADOR)
                nid = self.notificar("temporizador", f"⏲ {nome} terminou",
                                     f"{D.duracao_texto(t['duracao'])} se passaram."
                                     + (" (enquanto o computador estava desligado)" if atrasado else ""),
                                     [("parar", "Parar"), ("reiniciar", "De novo")], not atrasado, chave)
                if chave in self.tocando:
                    self.tocando[chave]["notif"] = nid
                mudancas.append(("temporizador", t["id"]))

        # lembretes
        for lb in d["lembretes"]:
            q = D.ler_dt(lb.get("quando"))
            if lb.get("concluido") or not q or q > agora or lb.get("avisado") == q.isoformat(timespec="minutes"):
                continue
            atrasado = (agora - q).total_seconds() > ATRASO_PERDIDO
            prio = int(lb.get("prioridade", 1))
            chave = "lembrete:" + lb["id"]
            self.notificar("lembrete", ("❗ " if prio == 2 else "") + (lb.get("titulo") or "Lembrete"),
                           ("Atrasado: era para " if atrasado else "") + D.hora_texto(q, cfg.get("formato_24h", True))
                           + (f" ({D.dia_relativo(q.date(), agora.date())})" if atrasado else ""),
                           [("concluir", "Concluir"), ("adiar:10", "Adiar 10 min"), ("adiar:60", "Adiar 1 h")],
                           prio == 2, chave)
            mudancas.append(("lembrete", lb["id"]))

        # eventos (aviso antes)
        try:
            hh, mm = D.ler_hora(cfg.get("hora_especiais", "09:00"))
        except ValueError:
            hh, mm = 9, 0
        do_google = []
        if "google" not in cfg.get("categorias_ocultas", []):
            do_google = D.do_google(ult - timedelta(days=1), agora + timedelta(days=9))
        for ev in d["eventos"] + do_google:
            aviso = ev.get("aviso", -1)
            # None: a agenda do Google não diz quando avisar; vale o aviso padrão daqui
            aviso = int(cfg.get("aviso_evento", 15) if aviso is None else aviso)
            if aviso < 0:
                continue
            a = ult + timedelta(minutes=aviso) - timedelta(days=1)
            b = agora + timedelta(minutes=aviso) + timedelta(days=1)
            for s, _e in D.ocorrencias(ev, a, b):
                base = s.replace(hour=hh, minute=mm) if ev.get("dia_inteiro") else s
                gatilho = base - timedelta(minutes=aviso)
                if ult < gatilho <= agora and (agora - gatilho).total_seconds() <= 3600:
                    quando = "dia inteiro" if ev.get("dia_inteiro") else D.hora_texto(s, cfg.get("formato_24h", True))
                    falta = "" if aviso == 0 else f"Em {D.duracao_texto(max(0, (s - agora).total_seconds()))} · "
                    corpo = falta + f"{D.dia_relativo(s.date(), agora.date())}, {quando}"
                    if ev.get("local"):
                        corpo += f" · {ev['local']}"
                    self.notificar("evento", ev.get("titulo") or "Evento", corpo, chave="evento:" + ev["id"])
                    mudancas.append(("registro", ("evento", ev.get("titulo", ""))))

        # datas especiais (no dia e N dias antes, na hora configurada)
        for es in d["especiais"]:
            prox = D.proxima_especial(es, ult.date())
            if not prox:
                continue
            for dias_antes in sorted({0, int(es.get("aviso_dias") or 0)}):
                gatilho = datetime.combine(prox - timedelta(days=dias_antes), datetime.min.time()).replace(hour=hh, minute=mm)
                if ult < gatilho <= agora:
                    falta, anos = D.texto_especial(es, gatilho.date())
                    self.notificar("especial", es.get("nome", "Data especial"),
                                   " · ".join(x for x in (falta.capitalize(), anos) if x), chave="especial:" + es["id"])
                    mudancas.append(("registro", ("especial", es.get("nome", ""))))

        self.ultimo = agora
        if mudancas:
            self._aplicar(mudancas, agora)
        self._gravar_estado()
        return self.avisos[antes:]

    def _aplicar(self, mudancas, agora):
        def f(d):
            for tipo, ident in mudancas:
                if tipo == "alarme":
                    al = D.achar(d["alarmes"], ident)
                    if al:
                        D.registrar(d, "alarme", al.get("nome") or "Alarme", agora)
                        if al.get("soneca_ate") and al["soneca_ate"] <= agora.timestamp() + 1:
                            al["soneca_ate"] = None
                        if not al.get("dias"):
                            al["ativo"] = False          # alarme de uma vez: desliga depois de tocar
                elif tipo == "temporizador":
                    t = D.achar(d["temporizadores"], ident)
                    if t:
                        D.registrar(d, "temporizador", t.get("nome") or "Temporizador", agora)
                        if t.get("repetir"):
                            while t["fim"] <= agora.timestamp():
                                t["fim"] += max(1, t["duracao"])
                        else:
                            t["fim"], t["restante"], t["tocou"] = None, 0, True
                elif tipo == "lembrete":
                    lb = D.achar(d["lembretes"], ident)
                    if lb:
                        D.registrar(d, "lembrete", lb.get("titulo") or "Lembrete", agora)
                        lb["avisado"] = D.ler_dt(lb["quando"]).isoformat(timespec="minutes")
                elif tipo == "registro":
                    D.registrar(d, ident[0], ident[1], agora)
        self._alterar(f)

    def buscar_google(self):
        """A cada minuto confere se é hora de buscar o Google Agenda, fora da linha dos alarmes."""
        t = getattr(self, "_google", None)
        if not (t and t.is_alive()) and G.ligada():
            def f():
                try:
                    G.sincronizar()
                except Exception as e:
                    print("gurim-agenda: Google Agenda:", e, file=sys.stderr)
            self._google = threading.Thread(target=f, daemon=True)
            self._google.start()
        return True

    def rodar(self):
        if not self.ligar_barramento():
            print("gurim-agenda: o serviço já está rodando", file=sys.stderr)
            return 0
        laco = GLib.MainLoop()

        def tique():
            try:
                self.checar()
            except Exception as e:      # o serviço não pode morrer por um item estranho
                print("gurim-agenda: erro na checagem:", e, file=sys.stderr)
            # acorda no começo do próximo segundo
            GLib.timeout_add(max(50, 1000 - int(time.time() % 1 * 1000)), tique)
            return False
        tique()
        GLib.timeout_add_seconds(60, self.buscar_google)
        try:
            laco.run()
        except KeyboardInterrupt:
            pass
        self.parar_tudo()
        return 0


def principal():
    return Servico().rodar()
