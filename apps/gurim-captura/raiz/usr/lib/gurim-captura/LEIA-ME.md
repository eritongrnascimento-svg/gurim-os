# Gurim Captura 1.3.1

Captura de tela do Gurim OS. Tira foto, grava vídeo em MP4, anota a imagem, lê o texto da foto e traduz esse texto no próprio computador.

A foto sai em JPEG ou PNG. O vídeo sai em MP4 com H.264, para abrir no celular e em outros programas. O programa escuta só em `127.0.0.1` quando a página local é aberta. A captura, o texto lido e a tradução não são enviados para um serviço.

## Histórico local

O repositório é a pasta `Gurim OS - APPs`. Cada commit fica neste computador. Não há remoto e nada é enviado para fora.

A pasta do programa é `01 - Gurim Captura/gurim-captura`. As cópias `gurim-captura v 0.1`, `v 0.2` e `v 1.0`, os arquivos `.7z` e o pacote antigo `gurim-captura_0.2.0_amd64.deb` foram apagados. O git substitui esses backups. O instalador atual, `gurim-captura_1.0.1_amd64.deb`, fica ao lado do código e na pasta `02 - deploy`, fora do git.

O ambiente Python, o banco `servidor/dados`, o `servidor/.env` e os caches não entram no commit.

As capturas abertas no editor ficam como quadros temporários em `dados/quadros`. Um quadro some depois de 24 horas sem uso, e abrir o quadro no editor renova esse prazo.

## Instalar

O pacote desta versão é `gurim-captura_1.0.1_amd64.deb`, na pasta acima do código e em `02 - deploy`.

```bash
sudo dpkg -i gurim-captura_1.0.1_amd64.deb
sudo apt-get install -f
```

O segundo comando só completa dependências se o `dpkg` avisar que falta alguma. Depois da instalação, o comando é `gurim-captura` e o menu mostra **Gurim Captura**.

Para remover o programa e manter fotos, vídeos, idiomas baixados e ajustes:

```bash
sudo dpkg -r gurim-captura
```

`dpkg -P` também não apaga `~/Imagens/Gurim Captura`, `~/Vídeos/Gurim Captura` nem `~/.local/share/gurim-captura`.

O pacote pede Python 3.14, GTK 3, Gtk Layer Shell, GStreamer para receber o fluxo PipeWire, FFmpeg para codificar H.264/AAC e montar o MP4, PipeWire, o portal de tela do KDE, `wl-clipboard`, Pillow e as bibliotecas Python de D-Bus e GObject. O motor de leitura de texto e o motor de tradução não entram no `.deb`. Os dois ficam em pastas à parte e só acordam quando o botão é usado.

O ambiente Python que vai dentro do pacote é compilado para a 3.14, por isso o pacote só aceita Python 3.14.x. Se a distro mudar para outra versão, é preciso recriar o `.venv` e gerar o pacote de novo.

## Abrir

Pelo menu, pelo comando `gurim-captura`, ou pela tecla Print Screen. Os três abrem a faixa de seleção no topo da tela. Não abrem o navegador.

A janela com a página do programa só aparece com `-l` ou `-E` em alguns fluxos antigos. Ela liga um servidor próprio, numa porta sorteada, que só atende a ela e termina junto com ela. O caminho normal da foto é a faixa, o editor e, no fim, salvar, copiar ou exportar.

## Tirar uma foto

A faixa tem, da esquerda para a direita:

1. **Janela atual**
2. **Tela inteira**
3. **Seleção**
4. **Sob o cursor**
5. **Copiar**
6. **Salvar**
7. **Gravar tela**
8. **Gravar janela**
9. **Gravar seleção**, quando já existe um retângulo
10. **Exportar** e **Cancelar**, juntos no canto direito, separados dos outros por um espaço

**Cancelar** desiste da captura. Esc e o botão direito do mouse fazem o mesmo. **Cancelar** fica sempre disponível, mesmo sem uma área marcada.

A foto inclui o ponteiro do mouse quando essa opção está ligada. Ela não tem mais botão na faixa. Liga e desliga na pergunta da gravação, em **Capturar o mouse**, ou em **Configurações** (`Ctrl+,`), em “Incluir o ponteiro do mouse”. A última escolha fica salva e vale para a foto seguinte e para os atalhos que fotografam direto.

Copiar, Salvar e Exportar ficam apagados até existir um alvo. A foto passa pelo editor de anotações antes de copiar, salvar ou exportar. Esc ou **Cancelar** no editor descarta a foto.

As fotos vão para `~/Imagens/Gurim Captura`. O nome é `GurimCaptura_AAAA-MM-DD_HH-MM-SS.jpg` ou `.png`. Se já existir um arquivo nesse segundo, o próximo ganha `_2`, `_3` e assim por diante. O formato padrão é JPEG com qualidade 90. PNG e a qualidade de 70 a 95 ficam em **Configurações** (`Ctrl+,`).

A notificação da foto mostra o nome do arquivo, como `GurimCaptura_2026-12-16_19-13-00.jpg`. A do vídeo mostra o caminho completo.

## Seleção retangular

**Seleção** desenha um retângulo. Soltar o mouse não tira a foto. O retângulo continua na tela e pode ser movido pelas bordas ou pelos cantos.

Confirmar: Enter, Enter do teclado numérico, ou clique duplo dentro da área. Esc cancela.

Setas movem 1 px. Shift+setas movem 10 px. Alt+setas mudam a largura e a altura a partir do canto superior esquerdo. Alt+Shift+setas fazem o mesmo passo de 10 px.

Segurar Shift enquanto arrasta ou redimensiona abre uma lupa de 4 vezes. A lupa usa uma foto da tela tirada antes da faixa escurecer. Se essa foto falhar, a seleção segue sem a lupa.

## Editor de anotações

A janela **Anotar captura** abre maximizada. As ferramentas são Seta, Retângulo, Círculo, Destaque, Borrar, Escrever e Ler seleção. A cor inicial é o vermelho `rgb(226, 59, 59)`. A espessura vai de 2 a 28 e começa em 4.

**Borrar** cobre a área com blocos de 14 px, para esconder senha, rosto ou outro dado. **Destaque** marca o texto sem tapar o desenho por baixo. **Desfazer** volta um passo (`Ctrl+Z`).

**Ler seleção** não desenha na foto. Arraste um retângulo sobre o parágrafo e solte. A leitura usa só esse recorte, com uma folga de 8 px para não cortar a letra. Um retângulo menor que 8 px pede uma área maior.

**Ler texto** lê a foto inteira. O atalho é `Ctrl+T`.

O texto aparece no quadro **Texto da captura**, com a certeza média da leitura. **Copiar texto** manda o original para a área de transferência. Nada disso é enviado para fora.

Cancelar, Esc ou fechar a janela imprime `cancel` e não regrava o PNG. Copiar, Salvar e Exportar gravam o PNG anotado e seguem a ação. `Ctrl+Shift+S` abre **Salvar como** e deixa a janela aberta. `Ctrl+N` descarta esta captura e volta para a faixa, para tirar outra.

## Copiar texto da tela

Na faixa, clique em **Copiar texto** (ou aperte `T`) e arraste sobre o texto. Ao soltar o mouse, o texto é lido, vai para a área de transferência e aparece numa janela para conferir ou traduzir. `Meta+Shift+T` abre direto nesse modo. Com uma área já marcada, **Copiar texto** lê essa área na hora.

## Ler texto

O leitor é o Tesseract do sistema. Os pacotes de português e inglês vêm como dependência; outro idioma entra com o pacote `tesseract-ocr-…` dele e aparece na lista **Ler em**. Em **Automático**, o programa lê com os idiomas instalados, reconhece qual é e lê de novo só com ele. Nada é enviado para fora.

A janela mostra a foto ao lado do texto. O texto pode ser editado.

**Limpar** vem ligado. O leitor só conhece letras, então um ícone de pasta virava `P3` e um emoji virava `&`. Com a opção ligada, cada figura da linha é comparada com os emojis da fonte Noto Color Emoji, que é a do sistema: a que combina entra no texto como emoji, as outras são ícones e saem. Na dúvida, a palavra fica. Emojis com desenho de outra marca (WhatsApp na web, iPhone) podem não ser reconhecidos e, nesse caso, ficam de fora. Na primeira leitura o programa prepara os modelos e demora uns segundos a mais.

**Corrigir sozinho** usa os dicionários do Hunspell. Só troca uma palavra quando o leitor confundiu letras parecidas (`0` e `o`, `rn` e `m`) e existe uma única palavra certa possível. A troca fica sublinhada em verde e pode voltar. O resto fica sublinhado em amarelo, com sugestões ao clicar. Letra muito pequena ainda pode sair com erro: confira.

## Traduzir

Marque **Traduzir para** e escolha o idioma. A tradução acompanha o que for editado no texto.

Na primeira vez aparece **Baixar**, com o tamanho. São os modelos publicados pelo Firefox Translations. A rede é usada só nesse momento, e cada arquivo é conferido pelo SHA-256 do catálogo; um arquivo diferente é descartado. **Idiomas…** lista, baixa e remove idiomas.

O inglês não é um pacote: ele é a ponte. Inglês e português traduzem direto. Português e espanhol passam pelos dois modelos do inglês, e os dois idiomas precisam estar baixados.

Os modelos ficam em `~/.local/share/gurim-captura/traducao/modelos`. O motor é o Bergamot, em `/usr/lib/gurim-captura/motor/gurim-tradutor`, e fecha junto com a janela. A tradução é automática: confira antes de usar.

**Copiar tradução** copia a coluna da direita.

## Gravar vídeo

**Gravar tela**, **Gravar janela**, **Gravar seleção** e os atalhos Meta+Shift+R, Meta+Alt+R e Meta+Ctrl+R abrem a mesma pergunta antes de começar. As caixas são **Capturar o mouse**, **Áudio dos aplicativos** e **Microfone**. O mouse e o microfone começam como foram deixados da última vez. O áudio dos aplicativos começa desmarcado. **Gravar** inicia com o que estiver marcado. **Cancelar**, ou Esc, não grava.

A escolha do mouse e do microfone fica salva. Ela passa a valer na próxima foto, nos atalhos que fotografam direto e em **Configurações** (`Ctrl+,`). O áudio dos aplicativos vale só para essa gravação.

A gravação usa o portal de tela do KDE e o PipeWire. Quando há um encoder H.264 compatível, tenta primeiro a aceleração por hardware (NVIDIA, VA-API, Intel Quick Sync ou V4L2); se o driver não inicializar, tenta o encoder x264 por CPU. O pacote recomenda os plugins GStreamer adicionais, sem tornar a aceleração obrigatória. Na primeira vez o sistema pede permissão. Gravar janela pede uma janela. Se o portal devolver um monitor no lugar da janela, o programa recusa essa sessão e pede de novo, para não gravar a tela inteira no lugar da janela.

Não há faixa “gravando” desenhada em cima do vídeo. O aviso fica no ícone de bandeja, com o símbolo de gravação. Clicar nesse ícone não para a gravação.

Parar: Esc ou Print Screen. Print Screen durante a gravação não abre outra seleção. O arquivo vai para `~/Vídeos/Gurim Captura`, em MP4, 30 quadros por segundo, H.264. A notificação mostra o caminho completo.

A captura com permissão continua vindo do portal do KDE e do PipeWire. O FFmpeg recebe os quadros e grava o MP4 com áudio AAC. Ele tenta NVIDIA NVENC, Intel Quick Sync e VAAPI (AMD/Intel) quando o driver e o encoder estão disponíveis; testa cada encoder antes de gravar e usa x264 por CPU se nenhum encoder de hardware funcionar. O GStreamer fica apenas no transporte PipeWire e na conversão dos quadros; não codifica nem muxa o vídeo.

O token de permissão da janela e o da tela ficam separados. Um token de monitor não é reaproveitado para gravar uma janela.

## Exportar

**Exportar** abre um diálogo para mandar a foto ou o vídeo a um programa compatível, abrir a pasta no gerenciador de arquivos, ou imprimir a foto. Na faixa, **Exportar** e **Cancelar** ficam juntos no canto direito. **Cancelar** é o último botão.

## Ajustes

`Ctrl+,` na faixa ou no editor abre **Configurações**. Dá para escolher JPEG ou PNG, qualidade de 70 a 95, “Incluir o ponteiro do mouse”, decoração da janela, sombra, atraso de 0 a 30 segundos e o microfone já marcado na pergunta da gravação. Os valores ficam no banco local. Numa foto pela linha de comando, `-p` inclui o ponteiro nessa execução, `-e` tira a decoração, `-S` tira a sombra e `-d` espera em milissegundos. Numa gravação, a pergunta decide o mouse e o microfone daquela tomada, mesmo que `-p` tenha sido usado.

## Atalhos de teclado

O Meta é a tecla Super.

| Ação | Atalho |
| --- | --- |
| Abrir a faixa | Print Screen, ou Meta+Shift+S |
| Copiar texto da tela | Meta+Shift+T |
| Monitor atual | Meta+Print Screen |
| Toda a área de trabalho | Shift+Print Screen |
| Janela ativa | Meta+Ctrl+Print Screen |
| Região | Meta+Shift+Print Screen |
| Janela sob o cursor | Meta+Alt+Print Screen |
| Gravar uma região | Meta+Shift+R, ou Meta+Alt+R |
| Gravar a janela | Meta+Ctrl+R |
| Parar a gravação | Esc, ou Print Screen, só enquanto grava |

Gravar a tela inteira não tem atalho global. Ela fica na faixa, em **Gravar tela**.

Na faixa e na janela de anotação:

| Ação | Atalho |
| --- | --- |
| Nova captura | Ctrl+N |
| Salvar | Ctrl+S |
| Salvar como | Ctrl+Shift+S |
| Copiar | Ctrl+C |
| Configurações | Ctrl+, |
| Sair sem salvar | Ctrl+Q, ou Esc |

Só na janela de anotação:

| Ação | Atalho |
| --- | --- |
| Mostrar ou ocultar as ferramentas | Ctrl+E |
| Imprimir | Ctrl+P |
| Desfazer | Ctrl+Z |
| Ler a foto inteira | Ctrl+T |

Na faixa, Ctrl+E salva a captura. Ctrl+P e Ctrl+Z não têm efeito ali.

Na seleção retangular, além de Enter e do clique duplo: Esc cancela, setas movem, Shift aumenta o passo, Alt redimensiona, e Shift segurado durante o arrasto abre a lupa.

## Linha de comando

```text
gurim-captura              abre a faixa
gurim-captura --na-tela    abre a faixa
gurim-captura --texto      marcar uma área e copiar o texto
gurim-captura -m           monitor atual
gurim-captura -f           todas as telas
gurim-captura -a           janela ativa
gurim-captura -u           janela sob o cursor
gurim-captura -t           o mesmo que -u
gurim-captura -r           região
gurim-captura -R screen    gravar a tela
gurim-captura -R window    gravar a janela
gurim-captura -R region    gravar a região
gurim-captura --parar      parar a gravação
gurim-captura -b           salvar sem o editor
gurim-captura -o ARQUIVO   gravar nesse arquivo, sem o editor
gurim-captura -c           abre o editor com Copiar em destaque
gurim-captura -C           salvar e copiar o caminho, sem o editor
gurim-captura -d 2000      esperar 2 segundos
gurim-captura -p           incluir o ponteiro
gurim-captura -e           sem barra e bordas
gurim-captura -S           sem sombra
gurim-captura -w           esperar um clique
gurim-captura -n           sem notificação
gurim-captura -l           só abre a página local
gurim-captura -E ARQUIVO   abre a página local com essa imagem
```

`-f`, `-m`, `-a`, `-u`, `-t` e `-r` fotografam e abrem o editor. `-c` junto de um desses abre o mesmo editor, com **Copiar** em destaque. `-c` junto de `-b` ou `-o` copia a imagem na hora, sem o editor. `-b`, `-o` e `-C` salvam sem o editor. Uma captura cancelada termina sem notificação de erro.

## Pastas

| Caminho | Conteúdo |
| --- | --- |
| `~/Imagens/Gurim Captura` | fotos |
| `~/Vídeos/Gurim Captura` | vídeos |
| `~/.local/share/gurim-captura/dados` | ajustes e tokens do pacote instalado |
| `~/.local/share/gurim-captura/traducao` | idiomas da tradução |
| `~/.local/lib/gurim-captura/gurim-captura-kwin` | programa que pede a imagem ao KWin |
| `~/.local/share/applications/io.github.gurim.Captura.desktop` | atalho do menu deste usuário |
| `/usr/lib/gurim-captura` | programa instalado pelo `.deb` |
| `/usr/bin/gurim-captura` | comando do pacote |

A cópia de desenvolvimento, aberta pela pasta do código, guarda o banco em `servidor/dados` dessa pasta. O pacote instalado usa `~/.local/share/gurim-captura/dados`. As fotos e os vídeos são os mesmos nos dois casos, porque os dois gravam na pasta pessoal.

O código instalado fica em `/usr/lib/gurim-captura`. O ícone fica em `/usr/share/icons/hicolor/scalable/apps/gurim-captura.svg`.

## O que o programa não faz sozinho

Não publica a captura num servidor. Não baixa todos os idiomas de uma vez. Não restaura o Spectacle. O atalho do Spectacle, se existir neste computador, aponta para o Gurim Captura.

## Gerar o pacote de novo

Na pasta do código:

```bash
./empacotar-deb.sh
```

O script monta `gurim-captura_<versão>_amd64.deb` na pasta pai. A versão vem de `VERSAO` em `servidor/__init__.py`: mude lá, e só lá, antes de gerar. Ele copia o programa e o ambiente Python da captura, tira o banco, o `servidor/.env`, os testes e os caches, e troca o caminho antigo do ambiente pelo caminho `/usr/lib/gurim-captura/.venv`. É preciso rodar numa máquina com esse ambiente já criado, Python 3.14 e `dpkg-deb`.

## Se algo falhar

A faixa não aparece: confira se o pacote `gir1.2-gtklayershell-0.1` está instalado e se a sessão é Wayland.

A foto da janela falha na primeira vez: o KWin autoriza o programa auxiliar `gurim-captura-kwin`. Na primeira abertura ele é copiado para `~/.local/lib/gurim-captura/`. Se o binário não vier no pacote e o compilador não estiver instalado, instale `gcc` e abra o programa de novo.

A gravação não acha áudio ou imagem: confira o portal de tela do KDE, PipeWire, os plugins GStreamer `good` e `pipewire`, e o pacote `ffmpeg`. O FFmpeg precisa ter ao menos o encoder `libx264`; os encoders de hardware dependem dos drivers e bibliotecas correspondentes.

**Ler texto** avisa que o leitor não está instalado: instale `tesseract-ocr`.

**A tradução** avisa que o motor não está instalado: reinstale o pacote `gurim-captura`.

O menu ainda abre a pasta de desenvolvimento: apague `~/.local/share/applications/io.github.gurim.Captura.desktop` e abra `gurim-captura` uma vez. O programa regrava o atalho com o comando do pacote.
