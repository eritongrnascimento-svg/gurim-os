#!/usr/bin/env python3
"""Fala com o qemu-guest-agent da VM de teste (socket qga.sock nesta pasta).

  qga.py ping
  qga.py exec 'comando de shell' [segundos]     roda como root na VM (bash -c), mostra saída e código
  qga.py put ARQUIVO_LOCAL CAMINHO_NA_VM         copia um arquivo pequeno para a VM
"""
import base64, json, os, socket, sys, time

AQUI = os.path.dirname(os.path.abspath(__file__))


class Agente:
    def __init__(self):
        self.s = socket.socket(socket.AF_UNIX)
        self.s.settimeout(30)
        self.s.connect(os.path.join(AQUI, "qga.sock"))
        self.buf = b""
        # sincroniza (descarta respostas velhas)
        n = int(time.time()) % 100000
        self.s.sendall(b"\xff" + json.dumps({"execute": "guest-sync-delimited", "arguments": {"id": n}}).encode())
        while True:
            r = self.ler()
            if r.get("return") == n:
                break

    def ler(self):
        while b"\n" not in self.buf:
            d = self.s.recv(65536)
            if not d:
                raise ConnectionError("agente fechou")
            self.buf += d
        linha, self.buf = self.buf.split(b"\n", 1)
        linha = linha.lstrip(b"\xff").strip()
        return json.loads(linha) if linha else self.ler()

    def cmd(self, execute, **arguments):
        msg = {"execute": execute}
        if arguments:
            msg["arguments"] = arguments
        self.s.sendall(json.dumps(msg).encode() + b"\n")
        r = self.ler()
        if "error" in r:
            raise RuntimeError(r["error"])
        return r.get("return")


def executar(comando, limite=600):
    a = Agente()
    pid = a.cmd("guest-exec", path="/bin/bash", arg=["-c", comando], **{"capture-output": True})["pid"]
    fim = time.time() + limite
    while time.time() < fim:
        st = a.cmd("guest-exec-status", pid=pid)
        if st.get("exited"):
            out = base64.b64decode(st.get("out-data", "")).decode(errors="replace")
            err = base64.b64decode(st.get("err-data", "")).decode(errors="replace")
            sys.stdout.write(out)
            sys.stderr.write(err)
            return st.get("exitcode", 0)
        time.sleep(1)
    print(f"[tempo esgotado depois de {limite}s; pid {pid} continua na VM]")
    return 124


def enviar(local, remoto):
    a = Agente()
    h = a.cmd("guest-file-open", path=remoto, mode="wb")
    with open(local, "rb") as f:
        while True:
            bloco = f.read(48 * 1024)
            if not bloco:
                break
            a.cmd("guest-file-write", handle=h, **{"buf-b64": base64.b64encode(bloco).decode()})
    a.cmd("guest-file-close", handle=h)


if __name__ == "__main__":
    if sys.argv[1] == "ping":
        Agente().cmd("guest-ping"); print("ok")
    elif sys.argv[1] == "exec":
        sys.exit(executar(sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 600))
    elif sys.argv[1] == "put":
        enviar(sys.argv[2], sys.argv[3]); print("enviado")
