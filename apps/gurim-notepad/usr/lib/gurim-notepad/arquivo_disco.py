"""Gurim NotePad: abrir e salvar um arquivo do disco (dois cliques no Dolphin, "Abrir com", Ctrl+O).

Só este módulo, na janela, lê e grava o arquivo. A página recebe o texto e uma senha de uso interno
(`id`); para salvar, devolve o `id` e o texto. O caminho nunca vem da página.
A gravação mantém a codificação, o BOM, o tipo de fim de linha, as permissões e os links simbólicos.
"""
from __future__ import annotations

import os
import secrets
import shutil
import tempfile
from pathlib import Path

LIMITE = 5 * 1024 * 1024


class Erro(Exception):
    pass


class Mudou(Erro):
    """O arquivo foi alterado por outro programa depois de aberto."""


def _marca(st) -> tuple:
    return (st.st_mtime_ns, st.st_size, st.st_ino)


class Arquivo:
    def __init__(self, caminho):
        self.id = secrets.token_hex(16)
        self.caminho = Path(os.path.realpath(caminho))
        self.nome = os.path.basename(str(caminho))
        if not self.caminho.exists():
            raise Erro("O arquivo não existe mais.")
        if not self.caminho.is_file():
            raise Erro("Isto não é um arquivo de texto.")
        try:
            with open(self.caminho, "rb") as f:
                st = os.fstat(f.fileno())
                if st.st_size > LIMITE:
                    raise Erro("O arquivo passa de 5 MB.")
                dados = f.read()
        except PermissionError:
            raise Erro("Sem permissão para ler este arquivo.") from None
        self.marca = _marca(st)
        self.texto = self._decodificar(dados)

    @classmethod
    def novo(cls, caminho) -> "Arquivo":
        """Destino do "Salvar como": nada é gravado até o primeiro salvar()."""
        a = cls.__new__(cls)
        a.id = secrets.token_hex(16)
        a.caminho = Path(os.path.realpath(caminho))
        a.nome = os.path.basename(str(caminho))
        a.codificacao, a.fim, a.marca, a.texto = "utf-8", "\n", None, ""
        return a

    def _decodificar(self, dados: bytes) -> str:
        if dados.startswith(b"\xef\xbb\xbf"):
            self.codificacao = "utf-8-sig"
        elif dados.startswith((b"\xff\xfe", b"\xfe\xff")):
            self.codificacao = "utf-16"
        else:
            self.codificacao = "utf-8"
        try:
            texto = dados.decode(self.codificacao)
        except UnicodeDecodeError:
            # arquivos antigos do Windows em português; se não couber, latin-1 aceita qualquer byte
            for self.codificacao in ("cp1252", "latin-1"):
                try:
                    texto = dados.decode(self.codificacao)
                    break
                except UnicodeDecodeError:
                    continue
        if "\0" in texto:
            raise Erro("Este arquivo não é texto puro.")
        crlf = texto.count("\r\n")
        self.fim = "\r\n" if crlf and crlf >= texto.count("\n") - crlf else "\n"
        return texto.replace("\r\n", "\n").replace("\r", "\n")

    def salvar(self, texto: str, forcar: bool = False) -> None:
        try:
            atual = os.stat(self.caminho)
        except FileNotFoundError:
            atual = None
        if atual is not None and not forcar and _marca(atual) != self.marca:
            raise Mudou("Outro programa alterou este arquivo depois que ele foi aberto.")
        texto = texto.replace("\r\n", "\n").replace("\r", "\n")
        saida = texto.replace("\n", self.fim) if self.fim != "\n" else texto
        try:
            dados = saida.encode(self.codificacao)
        except UnicodeEncodeError:          # entrou um caractere que a codificação antiga não tem
            self.codificacao = "utf-8"
            dados = saida.encode("utf-8")
        try:
            if atual is not None and not os.access(self.caminho, os.W_OK):
                raise PermissionError
            self._gravar(dados, atual)
        except PermissionError:
            raise Erro("Sem permissão para gravar neste arquivo.") from None
        except OSError as e:
            raise Erro(f"Não consegui gravar: {e.strerror or e}") from None
        self.marca = _marca(os.stat(self.caminho))

    def _gravar(self, dados: bytes, atual) -> None:
        """Arquivo novo ao lado e troca no fim: uma queda de energia não deixa o original pela metade."""
        simples = atual is None or (atual.st_nlink == 1 and atual.st_uid == os.getuid())
        if simples and os.access(self.caminho.parent, os.W_OK):
            fd, tmp = tempfile.mkstemp(prefix=".gurim-notepad-", dir=self.caminho.parent)
            try:
                with os.fdopen(fd, "wb") as f:
                    f.write(dados)
                    f.flush()
                    os.fsync(f.fileno())
                if atual is not None:
                    shutil.copystat(self.caminho, tmp)
                    os.utime(tmp)
                else:
                    os.chmod(tmp, 0o644)
                os.replace(tmp, self.caminho)
                return
            except BaseException:
                if os.path.exists(tmp):
                    os.unlink(tmp)
                raise
        with open(self.caminho, "r+b") as f:     # links fixos, outro dono ou pasta só leitura
            f.write(dados)
            f.truncate()
            f.flush()
            os.fsync(f.fileno())
