"""Gurim Smart, lado do PC: pedidos das IAs (Claude Code, Codex, scripts) aprovados e respondidos pelo celular.

Como as IAs chegam aqui: o programa `gurim-smart-ia` (chamado pelos ganchos do Claude Code, pelo `notify` do Codex
ou por qualquer script) fala com o serviço por um soquete local, $XDG_RUNTIME_DIR/gurim-smart/ia.sock (0600; o
serviço confere também o UID de quem conecta). Nenhuma porta de rede nova.

Soquete: uma linha JSON por conexão, a resposta é outra linha JSON.
  {"tipo": "permissao"|"pergunta"|"fim"|"aviso", "ia", "projeto", "titulo", "texto", "comando", "perguntas",
   "esperar": segundos}
  → {"resposta": {...}}  ou  {"sem_resposta": true, "motivo": "..."}   (aviso: {"ok": true} na hora)
  "permissao": resposta {"decisao": "permitir"|"negar", "motivo"?}
  "pergunta":  perguntas = [{"pergunta", "opcoes": [{"rotulo", "descricao"}], "varias": bool}];
               resposta {"respostas": {pergunta: rótulo (várias: "a, b")}} ou {"decisao": "negar"}
  "fim":       a IA terminou a vez; resposta {"texto": instrução nova} (só aparelhos com "ia_instrucoes")

Pelo celular (protocolo v1, pedidos pareados):
  GET  /v1/ia          pedidos esperando resposta e avisos recentes para este aparelho
  POST /v1/ia/<id>     {"decisao", "respostas", "texto"}: vale uma vez, só dentro do prazo
  GET  /v1/esperar     responde também quando a lista de IA deste celular muda ({"caixa", "ia", "ia_mudou"})

Segurança:
- Chaves por aparelho, as duas DESLIGADAS por padrão: "ia" (aprovar, negar, responder perguntas) e
  "ia_instrucoes" (mandar instruções novas para a IA).
- Só espera o celular se algum aparelho com a chave ligada falou com o PC há pouco (ONLINE s). Senão a IA segue
  na hora para a pergunta normal no PC. Sem resposta no prazo, idem: nada é aprovado por omissão.
- Cada pedido tem id aleatório (128 bits), vale uma resposta só e expira. Não existe "permitir sempre".
- Histórico em historico-ia.json (o que foi pedido, por quem foi respondido, quando).
"""
from __future__ import annotations

import json
import os
import secrets
import socket
import struct
import threading
import time
from pathlib import Path

ONLINE = 120                  # segundos desde o último contato do celular para valer a pena esperar por ele
ESPERA_PADRAO = 120           # permissão e pergunta
ESPERA_FIM = 600              # instrução depois que a IA termina
VIDA_AVISO = 900              # aviso fica na lista do celular por 15 min
LIMITE_TEXTO = 6000
LIMITE_HIST = 300
TIPOS = ("permissao", "pergunta", "fim", "aviso")

_pedidos: dict[str, dict] = {}
_trava = threading.Lock()
_novidade = threading.Condition()


def caminho_soquete() -> Path:
    base = os.environ.get("GURIM_SMART_IA_SOQUETE")
    if base:
        return Path(base)
    run = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    return Path(run) / "gurim-smart" / "ia.sock"


def _s():
    import gurim_smart_servico as S
    return S


def _corta(t, n=LIMITE_TEXTO) -> str:
    t = str(t or "")
    return t if len(t) <= n else t[:n] + "…"


def _aparelhos_com(chave: str, online: bool = True) -> list[str]:
    agora = time.time()
    return [a for a, d in _s().aparelhos().items()
            if d.get(chave) and (not online or agora - d.get("visto_em", 0) < ONLINE)]


def _acordar() -> None:
    with _novidade:
        _novidade.notify_all()
    S = _s()
    with S._novidade_caixa:              # quem está no /v1/esperar acorda também
        S._novidade_caixa.notify_all()


def _historico(p: dict, resultado: str, quem: str = "") -> None:
    S = _s()
    with S._trava():
        h = S._ler_json("historico-ia.json", [])
        h.append({"quando": time.time(), "ia": p["ia"], "tipo": p["tipo"], "titulo": p["titulo"],
                  "resumo": _corta(p.get("comando") or p.get("texto"), 300), "projeto": p["projeto"],
                  "resultado": resultado, "aparelho": quem})
        S._gravar_json("historico-ia.json", h[-LIMITE_HIST:])


def historico() -> list[dict]:
    return _s()._ler_json("historico-ia.json", [])


# ── pedidos ───────────────────────────────────────────────────────────────
def _limpar(agora: float) -> None:
    for i, p in list(_pedidos.items()):
        if p["expira"] < agora - 5:
            _pedidos.pop(i, None)


def novo(d: dict) -> dict:
    """Registra um pedido vindo da IA e devolve o registro (com o Event que a resposta dispara)."""
    tipo = d.get("tipo") if d.get("tipo") in TIPOS else "aviso"
    espera = d.get("esperar")
    try:
        espera = max(5, min(3600, int(espera)))
    except (TypeError, ValueError):
        espera = ESPERA_FIM if tipo == "fim" else ESPERA_PADRAO
    perguntas = []
    for q in (d.get("perguntas") or [])[:6]:
        if isinstance(q, dict) and q.get("pergunta"):
            perguntas.append({"pergunta": _corta(q["pergunta"], 500), "varias": bool(q.get("varias")),
                              "opcoes": [{"rotulo": _corta(o.get("rotulo"), 120), "descricao": _corta(o.get("descricao"), 300)}
                                         for o in (q.get("opcoes") or [])[:8] if isinstance(o, dict) and o.get("rotulo")]})
    agora = time.time()
    p = {"id": secrets.token_hex(16), "tipo": tipo, "ia": _corta(d.get("ia") or "IA", 40),
         "projeto": _corta(d.get("projeto"), 300), "titulo": _corta(d.get("titulo") or "Pedido da IA", 200),
         "texto": _corta(d.get("texto")), "comando": _corta(d.get("comando")), "perguntas": perguntas,
         "criado": agora, "expira": agora + (VIDA_AVISO if tipo == "aviso" else espera),
         "resposta": None, "evento": threading.Event()}
    with _trava:
        _limpar(agora)
        _pedidos[p["id"]] = p
    _acordar()
    return p


def _publico(p: dict) -> dict:
    return {k: p[k] for k in ("id", "tipo", "ia", "projeto", "titulo", "texto", "comando", "perguntas", "criado", "expira")}


def chave_do_tipo(tipo: str) -> str:
    return "ia_instrucoes" if tipo == "fim" else "ia"


def para_aparelho(ap: str) -> list[dict]:
    """O que este celular vê: pedidos ainda sem resposta (conforme as chaves dele) e avisos recentes."""
    d = _s().aparelhos().get(ap, {})
    agora = time.time()
    with _trava:
        _limpar(agora)
        return [_publico(p) for p in sorted(_pedidos.values(), key=lambda x: x["criado"])
                if p["resposta"] is None and p["expira"] > agora
                and (d.get("ia") or d.get("ia_instrucoes")) and (p["tipo"] == "aviso" or d.get(chave_do_tipo(p["tipo"])))]


_visto: dict[str, frozenset] = {}        # o que cada celular já buscou em GET /v1/ia


def lista_do_celular(ap: str) -> list[dict]:
    """GET /v1/ia: a lista, e anota o que o celular já viu (o /v1/esperar só acorda quando ela muda)."""
    ls = para_aparelho(ap)
    _visto[ap] = frozenset(p["id"] for p in ls)
    return ls


def mudou(ap: str) -> bool:
    return frozenset(p["id"] for p in para_aparelho(ap)) != _visto.get(ap, frozenset())


def pendentes(ap: str) -> int:
    return len(para_aparelho(ap))


def responder(ap: str, pid: str, corpo: dict) -> tuple[int, dict]:
    """Resposta do celular. Vale uma vez, dentro do prazo, e só com a chave certa ligada para este aparelho."""
    S = _s()
    info = S.aparelhos().get(ap, {})
    with _trava:
        p = _pedidos.get(str(pid or ""))
        if not p or p["expira"] < time.time():
            return 410, {"erro": "Esse pedido já venceu ou foi respondido no computador."}
        if p["tipo"] == "aviso":
            p["resposta"] = {"visto": True}
            return 200, {"ok": True}
        if not info.get(chave_do_tipo(p["tipo"])):
            return 403, {"erro": "Este celular não tem permissão para isso. Ligue no Gurim Smart do computador."}
        if p["resposta"] is not None:
            return 409, {"erro": "Esse pedido já foi respondido."}
        resp = _validar(p, corpo)
        if resp is None:
            return 400, {"erro": "Resposta inválida para esse pedido."}
        p["resposta"] = resp
        p["aparelho"] = info.get("nome") or "celular"
        p["evento"].set()
    _historico(p, _resultado(p, resp), p["aparelho"])
    if p["tipo"] == "fim":
        S._avisar("Instrução do celular", f"{p['aparelho']} → {p['ia']}: {_corta(resp['texto'], 200)}")
    _acordar()
    return 200, {"ok": True}


def _validar(p: dict, c: dict) -> dict | None:
    dec = c.get("decisao")
    if p["tipo"] == "permissao":
        if dec not in ("permitir", "negar"):
            return None
        return {"decisao": dec, **({"motivo": _corta(c.get("motivo"), 500)} if dec == "negar" and c.get("motivo") else {})}
    if p["tipo"] == "pergunta":
        if dec == "negar":
            return {"decisao": "negar"}
        r = c.get("respostas")
        if not isinstance(r, dict):
            return None
        validas = {}
        for q in p["perguntas"]:
            v = r.get(q["pergunta"])
            if not isinstance(v, str) or not v.strip():
                return None
            rotulos = {o["rotulo"] for o in q["opcoes"]}
            escolhas = [x.strip() for x in v.split(",")] if q["varias"] else [v.strip()]
            # opção da lista ou resposta livre ("Outra"), como no próprio Claude Code
            validas[q["pergunta"]] = ", ".join(escolhas) if all(x in rotulos for x in escolhas) else _corta(v, 2000)
        return {"respostas": validas}
    if p["tipo"] == "fim":
        t = str(c.get("texto") or "").strip()
        return {"texto": _corta(t, 8000)} if t else None
    return None


def _resultado(p: dict, r: dict) -> str:
    if "decisao" in r:
        return "permitido" if r["decisao"] == "permitir" else "negado"
    if "respostas" in r:
        return "respondido"
    if "texto" in r:
        return "instrução enviada"
    return "visto"


def esperar(p: dict) -> dict:
    """Espera a resposta do celular (ou o prazo). Não aprova nada por omissão."""
    if p["tipo"] == "aviso":
        return {"ok": True}
    if not _aparelhos_com(chave_do_tipo(p["tipo"])):
        with _trava:
            _pedidos.pop(p["id"], None)
        return {"sem_resposta": True, "motivo": "nenhum celular com essa permissão conectado agora"}
    ok = p["evento"].wait(max(0, p["expira"] - time.time()))
    with _trava:
        r = p["resposta"]
        if r is None:
            _pedidos.pop(p["id"], None)          # venceu: a pergunta segue no PC
    if not ok or r is None:
        _historico(p, "sem resposta do celular")
        _acordar()
        return {"sem_resposta": True, "motivo": "o celular não respondeu a tempo"}
    return {"resposta": r}


def cancelar(pid: str) -> None:
    """A IA desistiu (gancho encerrado, resposta dada no PC): some da lista do celular."""
    with _trava:
        p = _pedidos.pop(pid, None)
    if p:
        _acordar()


# ── soquete local ─────────────────────────────────────────────────────────
def _uid_do_outro(con: socket.socket) -> int | None:
    try:
        cred = con.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
        return struct.unpack("3i", cred)[1]
    except OSError:
        return None


def _atender(con: socket.socket) -> None:
    with con:
        if _uid_do_outro(con) != os.getuid():
            return
        con.settimeout(10)
        dados = b""
        try:
            while not dados.endswith(b"\n") and len(dados) < 256 * 1024:
                b = con.recv(65536)
                if not b:
                    break
                dados += b
            d = json.loads(dados.decode("utf-8", "replace") or "{}")
        except (OSError, ValueError):
            return
        if not isinstance(d, dict):
            return
        p = novo(d)
        con.settimeout(None)
        # se a IA fechar a conexão (gancho morto, resposta dada no terminal), o pedido some do celular
        vigia = threading.Thread(target=_vigiar_fechamento, args=(con, p), daemon=True)
        vigia.start()
        r = esperar(p)
        try:
            con.sendall((json.dumps(r, ensure_ascii=False) + "\n").encode())
        except OSError:
            pass


def _vigiar_fechamento(con: socket.socket, p: dict) -> None:
    try:
        while not p["evento"].is_set() and p["id"] in _pedidos:
            import select
            pronto, _, _ = select.select([con], [], [], 2)
            if pronto and not con.recv(1, socket.MSG_PEEK):
                cancelar(p["id"])
                p["evento"].set()
                return
    except (OSError, ValueError):
        return


def servir_soquete(parar: threading.Event) -> None:
    alvo = caminho_soquete()
    alvo.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(alvo.parent, 0o700)
    try:
        alvo.unlink()
    except FileNotFoundError:
        pass
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    # sem os.umask: ele vale para o programa inteiro e trancava pastas criadas no mesmo instante.
    # A pasta do soquete já é só do usuário (0700).
    s.bind(str(alvo))
    os.chmod(alvo, 0o600)
    s.listen(16)
    s.settimeout(1)
    while not parar.is_set():
        try:
            con, _ = s.accept()
        except socket.timeout:
            continue
        except OSError:
            break
        threading.Thread(target=_atender, args=(con,), daemon=True).start()
    s.close()
    try:
        alvo.unlink()
    except OSError:
        pass


# ── IAs próprias (janela do Gurim Smart) ─────────────────────────────────
# Qualquer IA que roda num terminal, local ou não, entra pela lista: a janela a abre com
# `gurim-smart-ia --ia NOME executar -- COMANDO`, que avisa no celular quando ela sai. Scripts e outras
# ferramentas usam os mesmos pedidos (permissao, perguntar, avisar) com --ia NOME.
MODELOS_DE_IA = (
    ("Ollama", "ollama run llama3.2", "IA local. Troque o modelo pelo que você baixou (ollama list)."),
    ("llama.cpp", "llama-cli -m ~/modelos/modelo.gguf -cnv", "IA local num arquivo .gguf."),
    ("LM Studio", "lms chat", "IA local pelo terminal do LM Studio."),
    ("Gemini CLI", "gemini", "Gemini do Google no terminal."),
    ("OpenCode", "opencode", "Agente de código no terminal."),
    ("Goose", "goose session", "Agente no terminal."),
    ("Outra", "", "Qualquer programa de IA que rode num terminal."),
)
LIMITE_IAS = 30


def _arquivo_ias() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return Path(base) / "gurim" / "smart-ias.json"


def ias_proprias() -> list[dict]:
    try:
        lista = json.loads(_arquivo_ias().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    saida = []
    for i in lista if isinstance(lista, list) else []:
        if isinstance(i, dict) and isinstance(i.get("nome"), str) and i["nome"].strip():
            saida.append({"nome": i["nome"].strip()[:60], "comando": str(i.get("comando") or "").strip()[:500]})
    return saida[:LIMITE_IAS]


def gravar_ias_proprias(lista: list[dict]) -> None:
    arq = _arquivo_ias()
    arq.parent.mkdir(parents=True, exist_ok=True)
    tmp = arq.with_suffix(".tmp")
    tmp.write_text(json.dumps(lista[:LIMITE_IAS], ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, arq)


def comando_no_terminal(nome: str, comando: str) -> list[str]:
    """A linha para abrir a IA num terminal, com o aviso no celular quando ela sai. Sem shell: os argumentos vão
    separados (shlex), então nome e comando não viram código."""
    import shlex
    import shutil as _sh
    partes = [os.path.expanduser(p) if p.startswith("~") else p for p in shlex.split(comando)] if comando else []
    dentro = ["gurim-smart-ia", "--ia", nome, "executar", "--", *partes]
    for term, antes in (("konsole", ["--hold", "-e"]), ("x-terminal-emulator", ["-e"]), ("xterm", ["-hold", "-e"])):
        if _sh.which(term):
            return [term, *antes, *dentro]
    return dentro
