# Apps do Gurim OS com código nesta pasta

| App | Pasta | Licença |
|---|---|---|
| Gurim Bloco de Notas | `gurim-bloco` | GPL-3.0 ou posterior |
| Gurim Captura | `gurim-captura` | GPL-3.0 ou posterior |
| Gurim Câmera | `gurim-camera` | GPL-3.0 ou posterior |

Desenvolvimento principal de Aryeh Yilut (Marcelo), com cooperação e revisão do Gurim OS.

Em cada pasta, `raiz/` são os arquivos instalados, `DEBIAN/` é o controle do pacote e `bibliotecas.lock` lista as
bibliotecas Python do PyPI, com a versão e o SHA-256 de cada uma.

A Captura também compila o tradutor de `gurim-captura/motor` (código do Bergamot, MPL-2.0, com o commit fixado);
isso pede `git`, `g++`, `cmake`, `ninja`, `libpcre2-dev` e `zlib1g-dev`.

Para gerar os pacotes (precisa de `python3`, `dpkg-deb`, `strip` e internet; não precisa de root):

```bash
python3 -I apps/empacotar-apps.py saida
```

Com as mesmas versões do `dpkg` e do `binutils`, duas gerações dão arquivos `.deb` idênticos.
