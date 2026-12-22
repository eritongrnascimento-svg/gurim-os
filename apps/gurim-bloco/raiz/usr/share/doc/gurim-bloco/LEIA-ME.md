# Gurim Bloco de Notas

Editor de texto local do Gurim OS. Escreve nota, formata, traduz entre português e inglês neste computador, e solta nota adesiva na área de trabalho com prazo.

A pasta do projeto se chama `01 - Gurin Bloco de Notas`. O nome do app é Gurim Bloco de Notas.

O que abre pelo menu é a janela do sistema, não o navegador:

- comando: `gurim-bloco`, nesta pasta
- atalho: `~/.local/share/applications/io.github.gurim.Bloco.desktop`
- ícone: `~/.local/share/icons/hicolor/scalable/apps/gurim-bloco.svg`
- classe da janela: `gurim-bloco`
- identificador: `io.github.gurim.Bloco`

A janela é GTK 3 com WebKit2 e carrega só `http://127.0.0.1:8771/`. O servidor escuta apenas em `127.0.0.1`, na porta `8771`. A Gurim Captura usa a `8765`.

## Uso

Abra **Gurim Bloco de Notas** pelo menu ou com `gurim-bloco` nesta pasta.

| Ação | Como |
|---|---|
| Nota nova | **Novo** ou Ctrl+N |
| Abrir um arquivo deste computador | **Abrir** ou Ctrl+O |
| Salvar | **Salvar** ou Ctrl+S |
| Mudar o nome e salvar | **Salvar como** ou Ctrl+Shift+S, depois **Salvar** |
| Guardar uma cópia fora da pasta de notas | **Baixar**. Abre a janela do sistema para escolher pasta e nome. A cópia não entra na lista de notas e a nota aberta não muda |
| Imprimir a nota | **Imprimir**, na barra de cima. Abre o diálogo de impressão do sistema, que também salva em PDF |
| Apagar a nota salva | **Apagar** |
| Achar no texto | Campo **Localizar** e **Próxima**, ou Ctrl+F |
| Edição e busca avançada | **Edição** |
| Reconhecer código | **Linguagem**, ou um nome como `app.py` |
| Quebrar a linha | **Quebra de linha** |
| Nota na área de trabalho | **Nota adesiva** |
| Traduzir | **Traduzir** |
| Trocar o tema da janela | Clique em **Gurim**, **Claro** ou **Vidro** |
| Recuo | Tab insere quatro espaços |

O título não precisa de extensão. Sem formato, o arquivo sai como `.txt`. Com negrito, itálico, tópico, parágrafo, lista, marca, cor, fonte ou tamanho, sai como `.html`. O campo e a lista escondem `.txt` e o `.html` de nota formatada. Se o nome já termina em `.md`, `.log`, `.csv`, `.text` ou num sufixo de código, essa extensão fica.

Fechar a janela com texto sem salvar pede confirmação.

### Formato

A barra acima do texto tem **N**, *I*, **Tópico**, **Parágrafo**, **Lista**, **Marcar**, cor, fonte e tamanho. A marca usa fundo amarelo `#F6B800` e texto marinho `#0a1430`.

O `.html` de nota formatada só conserva estas marcas: `p`, `br`, `b`, `strong`, `i`, `em`, `u`, `span`, `h2`, `ul`, `ol`, `li`, `div`. No estilo, só entram cor, fundo, tamanho, família, peso e itálico. Script e o resto saem da nota formatada ao salvar e ao abrir. Com a linguagem HTML, ou quando o arquivo é um documento, a fonte fica no arquivo e volta para a área de código.

### Código

O modo código ajuda a escrever. Ele usa uma área de texto com realce por cima, separada da nota formatada. A barra **Linguagem** escolhe o modo. Um nome com sufixo de código entra sozinho. `.html` de nota formatada continua no editor rico. `.py` e os outros sufixos de código entram no modo código. `.md` mostra os títulos na lista.

Linguagens: Python, JavaScript (também `.ts` e `.tsx`), CSS, HTML, XML, JSON, Shell, SQL, C, C++, Java, Go, Rust, PHP, Ruby, Lua, YAML, TOML, INI e Markdown.

| Ação | Como |
|---|---|
| Realce | Palavra-chave, texto, número, comentário e nome de função, até 200 mil caracteres |
| Recuo | Tab insere quatro espaços. Enter copia o recuo e soma mais quatro quando a linha termina em `:` ou `{` |
| Par | `(`, `[`, `{`, `'` e `"` fecham quando o próximo caractere está livre. Aspas depois de letra não fecham, para não partir um `don't`. Backspace no par vazio apaga os dois. Em HTML, `>` fecha a tag |
| Completar | A partir de duas letras, palavras da nota, chaves e um conjunto curto de funções. Ctrl+Espaço lista funções. Ctrl+Enter lista palavras da nota. Tab ou Enter aceita. Esc fecha |
| Dica | Ao abrir `(` numa função conhecida, a assinatura aparece. Ctrl+Shift+Espaço pede de novo |
| Funções | A lista na lateral acha função, classe ou título. O clique leva até a linha |

O conjunto de funções é curto: `print`, `len` e outras poucas de cada linguagem, não a biblioteca inteira. O realce de 80 linguagens do Scintilla continua de fora. A lista segue a ideia do manual [Function List](https://npp-user-manual.org/docs/function-list/) e o completar a do manual [Auto-Completion](https://npp-user-manual.org/docs/auto-completion/), com padrões nossos.

### Edição no estilo do Notepad++

O botão **Edição** reúne as operações de texto e de busca descritas no manual oficial do Notepad++, em código nosso:

- [Editing](https://npp-user-manual.org/docs/editing/)
- [Searching](https://npp-user-manual.org/docs/searching/)

A barra de estado mostra linha, coluna, posição, `INS` ou `OVR`, e o fim de linha escolhido. A tecla Insert alterna inserir e sobrescrever. F3 e Shift+F3 repetem a última busca. Ctrl+H abre substituir. Ctrl+G vai para uma linha ou para um deslocamento em caracteres.

| Grupo | O que faz |
|---|---|
| Gerais | Desfazer, refazer, recortar, copiar, colar, apagar, selecionar tudo, só leitura nesta nota |
| Seleção | Início/fim da seleção em dois passos; início/fim de coluna para o editor de coluna |
| Data | Curta, longa e personalizada (`dd-MM-yyyy HH:mm`), no formato brasileiro |
| Arquivo | Copia o nome, o caminho ou a pasta; abre outra nota se a seleção for o nome dela |
| Caixa | Maiúsculas, minúsculas, título, título mantendo o resto, frase, frase mantendo o resto, inverter, aleatório |
| Linhas | Duplicar, subir, descer, inverter, aleatorizar, ordenar, tirar duplicadas, tirar vazias e em branco, juntar, dividir, recortar e apagar a linha |
| Ordenar | Lexicográfica, sem caixa, local com números inteiros, inteiros, decimal com vírgula ou ponto, tamanho |
| Espaços | Recuo de 4 colunas, aparar, fim de linha vira espaço, tabulação e espaço nos limites de tabulação |
| Comentário | Linha ou bloco, pelo sufixo: `#` em texto, Python, Shell, Ruby, YAML, TOML e INI; `//` e `/* */` em JavaScript, TypeScript, PHP, C, C++, Java, Go e Rust; `/* */` em CSS; `<!-- -->` em HTML, XML e Markdown; `--` em SQL e Lua |
| Coluna | O mesmo texto, ou números decimal, hexadecimal, octal e binário, com passo, repetição e zeros ou espaços |
| Caracteres | Valores 0–255, com hexadecimal e entidade HTML. O nulo não entra |
| Busca | Normal, estendido (`\n`, `\t`, `\x20` e os outros do manual) e expressão regular; palavra inteira; maiúsculas; voltar ao início; para trás; na seleção; contar; substituir; substituir tudo; marcar a linha |
| Nas notas | Procura só na pasta de notas, com filtro `*.txt` e exclusão `!*.bin` |
| Marcadores | Marcar, próximo, anterior, limpar, inverter, copiar, recortar, colar por cima, apagar marcadas ou as outras |
| Chaves | Vai ao par de `()`, `[]` ou `{}`, ou seleciona o miolo com o par |
| Outros | Completar palavra com as palavras da própria nota, redigir com `█` ou `●`, histórico do que foi copiado nesta sessão |

A expressão regular é a do Python, não a Boost do Notepad++. A ordem “local” usa a caixa dobrada do Unicode e trata trechos numéricos como inteiros. A ordem inteira segue o exemplo do manual: uma linha `100` com um espaço vem antes de `10` com dois, e `1000` sem espaço fica por último.

Estas funções do manual não rodam aqui, porque dependem do Windows, de plugin ou do componente Scintilla:

- vários carets ao mesmo tempo e seleção retangular pintada na tela
- o catálogo de 80 realces do Scintilla e macros gravadas. O modo código cobre as linguagens desta página, com um conjunto curto de funções
- Plugins Admin, painel de projetos, duas vistas do mesmo arquivo e clone para outra janela
- atributo somente leitura do Windows, colar HTML/RTF da área de transferência do Windows e abrir o Explorer
- busca na internet e clique no espaço virtual depois do fim da linha
- margem colorida do histórico de alteração

O fim de linha Windows (CR LF) ou Macintosh (CR) vale para **Baixar** e para o indicador da barra. A pasta de notas continua gravando Unix (LF).

Uma ação que mexe no texto de uma nota formatada pede confirmação, porque ela passa a valer como texto puro.

### Traduzir

**Traduzir** manda o trecho selecionado. Sem seleção, manda a nota inteira. O texto não sai deste computador: o motor é o da Gurim Captura, com os pacotes inglês–português e português–inglês.

A direção é automática. Texto com acento ou com duas palavras comuns do português vai para o inglês. O resto vai para o inglês–português, isto é, inglês para português. O limite é 20 mil caracteres.

### Temas da janela

O botão com o nome do tema troca a cada clique: **Gurim**, **Claro**, **Vidro**. A escolha fica em `~/.local/share/gurim-bloco/aparencia.json` e vale só para esta janela. Um adesivo não muda o outro, nem a janela.

| Tema | Aparência |
|---|---|
| Gurim | Marinho `#0a1430` e amarelo `#F6B800`, o padrão |
| Claro | Esquema GurimClaro do sistema: branco, texto `#242424`, destaque `#3b6fe0` |
| Vidro | Cartões foscos, cantos arredondados e o desktop aparecendo por trás |

No Vidro, feche e abra a janela depois de atualizar o programa. A transparência é da janela GTK, não só da página.

### Nota adesiva

**Nota adesiva** pede o texto e um prazo. O texto inicial é a seleção, ou a nota, até 4 mil caracteres. Sem prazo, o prazo fica vazio.

A nota abre atrás das janelas, na área de trabalho. No Wayland ela fica na camada de baixo do desktop. Arraste pela faixa de cima. Os quadrados dos cantos e as barrinhas das bordas aparecem ao aproximar o mouse. O menor tamanho é 200×160. **×** fecha. O botão do tema, ao lado do **×**, troca só aquele adesivo.

Uma nota nova copia o tema da janela na hora em que nasce e depois segue sozinha.

A cor acompanha o prazo. A janela do adesivo confere ao abrir e de novo a cada 60 segundos.

| Falta para o prazo | Rótulo | Fundo no tema Gurim | Aviso |
|---|---|---|---|
| Sem data | Sem prazo | marinho, borda amarela | nenhum |
| Mais de 24 horas | No prazo | azul | nenhum |
| 24 horas ou menos | Vence em breve | amarelo `#F6B800` | uma vez |
| 3 horas ou menos | Vencendo agora | laranja `#E07A1F` | uma vez |
| Prazo passado | Vencida | vinho `#8e2430` | uma vez |

A data no cartão sai como `16-12-2026 15:30`. Nos temas Claro e Vidro o prazo continua mudando a cor, com a paleta daquele tema.

O aviso usa `notify-send`, com o nome Gurim Bloco de Notas. Cada nível avisa uma vez.

## Onde ficam as notas

Os arquivos ficam em `~/Documentos/Gurim Bloco de Notas`. Dá para apontar outra pasta com `NOTAS_DIR` em `servidor/.env`.

Os adesivos não ficam nessa pasta. Ficam em `~/.local/share/gurim-bloco/adesivas.json`, com texto, prazo, posição, tamanho e tema.

| Tipo | Entra |
|---|---|
| `.txt`, `.md`, `.log`, `.csv`, `.text`, `.html` | sim, nota |
| `.py`, `.js`, `.mjs`, `.jsx`, `.ts`, `.tsx`, `.css`, `.xml`, `.svg`, `.json`, `.sh`, `.bash`, `.sql`, `.c`, `.h`, `.cpp`, `.hpp`, `.cc`, `.java`, `.go`, `.rs`, `.php`, `.rb`, `.lua`, `.yml`, `.yaml`, `.toml`, `.ini` | sim, código |
| Sem extensão | vira `.txt`, ou `.html` se houver formato |
| Qualquer outro sufixo, nome com pasta, nome começando com ponto | não |

O texto é UTF-8, até 2 MB. Quebra de linha do Windows vira `\n`. A gravação é atômica. Atalho, link simbólico e pasta não são seguidos.

Escrever pela API exige o cabeçalho `X-Painel: 1` e a origem neste computador. Outra máquina na rede recebe recusa.

## Arquivos

```
01 - Gurin Bloco de Notas
├── gurim-bloco                  # janela GTK e, com --adesiva ID, o adesivo
├── iniciar_servidor.py          # sobe o servidor com o Python do .venv
├── empacotar-deb.sh             # monta o .deb (versão lida de servidor/__init__.py)
├── index.html                   # editor
├── io.github.gurim.Bloco.desktop
├── assets/css/notas.css         # temas Gurim, Claro e Vidro
├── assets/js/notas.js           # editor, formato, tradução e adesivo
├── assets/js/edicao.js          # menu Edição, busca e marcadores
├── assets/js/codigo.js          # realce, completar, recuo e lista
├── assets/img/gurim-bloco.svg
├── servidor/app.py              # rotas
├── servidor/edicao_texto.py     # operações de texto do manual do Notepad++
├── servidor/edicao.py           # POST /api/edicao e /api/edicao/notas
├── servidor/codigo.py           # linguagem e POST /api/codigo/funcoes
├── servidor/notas.py            # arquivos e limpeza do HTML
├── servidor/adesivas.py         # criar e apagar adesivo
├── servidor/adesiva_janela.py   # janela do adesivo
├── servidor/aparencia_dados.py  # tema só da janela do bloco
├── servidor/traducao.py         # ponte com o motor da Captura
├── tests/
└── LEIA-ME.md
```

O servidor sobe com o Python do `.venv`. A janela e o adesivo usam o Python do sistema, porque precisam do GTK. O adesivo não importa o FastAPI.

## Histórico

O código mora no git da pasta `Gurim OS - APPs`, no ramo `main`. Cada commit fica neste computador. A cópia `gurim-bloco v 0.1`, o arquivo `.7z` e o pacote `.deb` 0.1 saíram da pasta: o editor atual está à frente deles, e o git guarda o que segue. O instalador atual, `gurim-bloco_0.2.0_amd64.deb`, fica na pasta `02 - deploy`, fora do git.

## Instalar

```bash
sudo dpkg -i gurim-bloco_0.2.0_amd64.deb
sudo apt-get install -f
```

O segundo comando só completa dependências se o `dpkg` avisar que falta alguma. O pacote pede Python 3.14, GTK 3, WebKit2 4.1 e as ligações Python de GObject e Cairo. O ambiente Python do servidor (FastAPI, uvicorn, cryptography) vai dentro do pacote. Ele é compilado para a 3.14, por isso o pacote só aceita Python 3.14.x. Se a distro mudar de versão, recrie o `.venv` e gere o pacote de novo. Depois de instalar, o comando é `gurim-bloco` e o menu mostra **Gurim Bloco de Notas**.

Instalado, o programa fica em `/usr/lib/gurim-bloco`, que é só leitura. O banco e o log do servidor vão para `~/.local/share/gurim-bloco/dados`. As notas continuam em `~/Documentos/Gurim Bloco de Notas` e as adesivas em `~/.local/share/gurim-bloco/adesivas.json`, iguais nos dois modos.

Para remover o programa e manter as notas e os ajustes: `sudo dpkg -r gurim-bloco`.

## Gerar o pacote de novo

Na pasta do código, com o ambiente `.venv` já criado:

```bash
./empacotar-deb.sh
```

O script monta `gurim-bloco_<versão>_amd64.deb` na pasta pai. A versão vem de `VERSAO` em `servidor/__init__.py`: mude lá, e só lá, antes de gerar. Ele copia o programa e o ambiente Python, e deixa de fora o banco, o `servidor/.env`, os testes, a pasta `deploy` e os caches.

## Desenvolvimento

Nesta pasta:

```bash
uv venv .venv --python /usr/bin/python3.14
uv pip install -r requirements.txt
.venv/bin/python iniciar_servidor.py
```

Em outro terminal, a janela:

```bash
./gurim-bloco
```

Se a porta `8771` já responde em `/api/saude`, o comando da janela não sobe outro servidor.

Testes:

```bash
.venv/bin/python -m pytest -q
```

Os testes de adesivo usam `GURIM_SEM_JANELA=1` para não abrir janela de verdade.

Antes de importar o Gdk no `gurim-bloco`, o programa pede a versão 3.0. Sem isso o Gdk 4 carrega primeiro e a janela cai. O WebKit desta máquina também precisa de `WEBKIT_DISABLE_COMPOSITING_MODE=1` e `WEBKIT_DISABLE_DMABUF_RENDERER=1`.
