#!/usr/bin/env python3
# Gurim OS — fala com o qemu-guest-agent da VM de teste.
#   qga.py <socket> sessao "<comando>"   roda na sessão gráfica do usuário gurim (live)
#   qga.py <socket> iniciar "<comando>"  abre um programa na sessão sem esperar
#   qga.py <socket> root "<comando>"     roda como root
#   qga.py <socket> baixar <arquivo-na-vm> <destino>
import json, socket, sys, time, base64
sock = sys.argv[1]; modo = sys.argv[2]
s = socket.socket(socket.AF_UNIX); s.connect(sock); s.settimeout(30)
def req(o):
    s.sendall((json.dumps(o) + "\n").encode())
    buf = b""
    while not buf.endswith(b"\n"):
        buf += s.recv(1 << 20)
    return json.loads(buf)
req({"execute": "guest-sync", "arguments": {"id": 7}})
def run(path, args, wait=60):
    pid = req({"execute": "guest-exec", "arguments": {"path": path, "arg": args, "capture-output": True}})["return"]["pid"]
    for _ in range(wait * 2):
        st = req({"execute": "guest-exec-status", "arguments": {"pid": pid}})["return"]
        if st.get("exited"):
            return st
        time.sleep(0.5)
    return {}
if modo == "sessao":
    st = run("/usr/bin/systemd-run", ["--user", "-M", "gurim@", "--collect", "--quiet", "--pipe", "--wait", "--", "bash", "-lc", sys.argv[3]])
    for k in ("out-data", "err-data"):
        if st.get(k): print(base64.b64decode(st[k]).decode(errors="replace"), end="")
    print("exit", st.get("exitcode"))
elif modo == "iniciar":   # abre um programa na sessão e volta logo (ele continua rodando)
    run("/usr/bin/systemd-run", ["--user", "-M", "gurim@", "--collect", "--quiet", "--", "bash", "-lc", sys.argv[3]], wait=15)
    print("ok")
elif modo == "root":
    st = run("/bin/bash", ["-c", sys.argv[3]])
    for k in ("out-data", "err-data"):
        if st.get(k): print(base64.b64decode(st[k]).decode(errors="replace"), end="")
elif modo == "baixar":
    h = req({"execute": "guest-file-open", "arguments": {"path": sys.argv[3], "mode": "r"}})["return"]
    with open(sys.argv[4], "wb") as f:
        while True:
            r = req({"execute": "guest-file-read", "arguments": {"handle": h, "count": 1 << 19}})["return"]
            f.write(base64.b64decode(r["buf-b64"]))
            if r.get("eof"): break
    req({"execute": "guest-file-close", "arguments": {"handle": h}})
    print("ok")
