# O Livro do Gurim

**Registro histórico e técnico do Gurim OS, da 0.1-alfa à 0.5.6 "Bem Te Vi" (dezembro de 2026)**

> Este documento reúne a história, a arquitetura, os aplicativos e as lições do Gurim OS. Ele foi montado a
> partir do `CHANGELOG.md`, das notas de trabalho, dos planos em `docs/`, dos hooks de build, do histórico do
> Git e das notas de versão dos repositórios irmãos. É a base para um futuro "Livro do Gurim".
>
> Por regra, este arquivo não traz dados sensíveis: nada de endereços de servidor, chaves, impressões
> digitais, senhas, contas ou caminhos pessoais. Só aparecem domínios e repositórios públicos do projeto.

---

## Sumário

- [Prólogo — O trajeto do Gurim, contado do começo](#prólogo--o-trajeto-do-gurim-contado-do-começo)
1. [O que é o Gurim OS](#capítulo-1--o-que-é-o-gurim-os)
2. [A base: Mint, Ubuntu e KDE Plasma](#capítulo-2--a-base-mint-ubuntu-e-kde-plasma)
3. [Linha do tempo das versões](#capítulo-3--linha-do-tempo-das-versões)
4. [Arquitetura: como a ISO é feita](#capítulo-4--arquitetura-como-a-iso-é-feita)
5. [Distribuição: repositório APT e atualização OTA](#capítulo-5--distribuição-repositório-apt-e-atualização-ota)
6. [Os aplicativos do Gurim](#capítulo-6--os-aplicativos-do-gurim)
7. [A Ilha (Gurim Shell)](#capítulo-7--a-ilha-gurim-shell)
8. [Visual e identidade: o gaturamo](#capítulo-8--visual-e-identidade-o-gaturamo)
9. [Problemas marcantes e como foram resolvidos](#capítulo-9--problemas-marcantes-e-como-foram-resolvidos)
10. [Decisões de design e princípios](#capítulo-10--decisões-de-design-e-princípios)
11. [Lições aprendidas](#capítulo-11--lições-aprendidas)
12. [Pendências e próximos passos](#capítulo-12--pendências-e-próximos-passos)
- [Apêndice A — Mapa de pastas do projeto](#apêndice-a--mapa-de-pastas-do-projeto)
- [Apêndice B — Lista dos hooks](#apêndice-b--lista-dos-hooks)
- [Apêndice C — Créditos e licenças](#apêndice-c--créditos-e-licenças)
- [Apêndice D — Glossário](#apêndice-d--glossário)
- [Apêndice E — Como manter este livro em dia](#apêndice-e--como-manter-este-livro-em-dia)

---

## Prólogo — O trajeto do Gurim, contado do começo

Este prólogo conta a história do Gurim OS na ordem em que ela aconteceu, do jeito que se conta pra um amigo.
Quando aparece uma palavra técnica, ela vem explicada logo em seguida. Para quem quiser ir mais fundo, alguns
trechos têm uma caixa **"Por dentro"** com o detalhe técnico. Os capítulos seguintes voltam a cada assunto com
mais calma.

### Antes do Gurim: um monte de programas soltos

O Gurim não nasceu do nada. Em novembro de 2026, já existia uma pasta cheia de projetos do autor, cada um
resolvendo um problema diferente:

- a **Lume Store**, uma loja de aplicativos;
- o **Nexus Boot**, um painel para cuidar da inicialização do computador;
- o **GPU PRO**, um monitor da placa de vídeo;
- o **ProGamer**, que colocava o computador em modo desempenho quando um jogo abria;
- o **FlowSetup**, com ferramentas de segurança e monitoramento;
- o **AlianDeb**, que abria pacotes `.deb` e `.rpm` com dois cliques.

Eram programas bons, mas espalhados. Cada um tinha que ser baixado e instalado à parte. A ideia do Gurim
foi juntar tudo isso num sistema só, já pronto para usar.

### A faísca: a tela preta

O plano original registra o problema que motivou o projeto: uma **tela preta** com placa NVIDIA no Linux
Mint 22.3. Quem já passou por isso sabe como é: o computador liga, mas a imagem não
aparece, e a pessoa comum não tem ideia do que fazer.

O plano lista as causas mais comuns desse problema: driver sem assinatura com o Secure Boot ligado (o Secure
Boot é uma trava da placa-mãe que só deixa rodar programas de inicialização assinados), módulo da NVIDIA que
carrega tarde demais, o driver livre `nouveau` brigando com o da NVIDIA, atualização de kernel que quebra o
driver e driver errado para a geração da placa.

Daí veio uma das promessas centrais do Gurim: **NVIDIA sem tela preta**. Ela atravessa toda a história do
sistema, até a versão mais nova.

### O plano: editar uma ISO em vez de construir um sistema do zero

No fim de novembro, o Linux Mint publicou a beta da versão 27 (a compilação de 25/11/2026), feita sobre o
Ubuntu 26.04. Foi essa ISO que serviu de ponto de partida. A ISO é o arquivo que a gente grava no pendrive
para instalar o sistema.

Em vez de montar uma distribuição peça por peça, o que leva meses, a decisão foi **abrir essa ISO, mexer
dentro dela com scripts e fechar de novo**. Tudo por script, nada feito à mão. Assim, quando sair o Mint 27
final, basta trocar a ISO de entrada e rodar tudo de novo.

O plano tinha **dez fases**, da F1 à F10:

| Fase | O que entregava |
|---|---|
| F1 — Pipeline | Abrir e fechar a ISO do Mint e ela continuar ligando |
| F2 — Limpeza | Tirar o que não fazia falta e deixar só português e inglês |
| F3 — NVIDIA | Driver certo, sem tela preta, com e sem Secure Boot |
| F4 — Identidade | Nada visível dizendo "Mint" |
| F5 — Visual | Barra no topo, Dock e troca de layout num clique |
| F6 — Apps próprios | Loja, GPU PRO, Nexus Boot, ProGamer e outros |
| F7 — Boas-vindas | Instalar navegador, jogos e programas de uma vez |
| F8 — Desempenho | Ajustes de CPU, energia e NVIDIA, medidos antes e depois |
| F9 — Captura de tela | Uma ferramenta de captura com a cara do Gurim |
| F10 — Lançamento | A primeira ISO alfa |

Junto com as fases vieram quatro princípios: **tudo por script**, **mudanças em pacotes próprios** (para
que as atualizações do Mint não desfaçam a identidade do Gurim), **nenhuma marca do Mint visível** e
**respeito às licenças**. O Chrome e a Steam, por exemplo, não podem ir dentro da ISO, então a tela de
boas-vindas instala os dois direto da fonte oficial.

As cores também já estavam escolhidas e saíram do pássaro que dá nome ao sistema, o gaturamo: **azul-cobalto
`#1F3F8F`** e **amarelo `#F6B800`**.

> **Por dentro.** O trabalho começou no WSL2 (o Linux que roda dentro do Windows), numa pasta em ext4, porque
> o NTFS do Windows estraga as permissões do squashfs, o arquivo compactado que guarda o sistema dentro da
> ISO. Os testes de boot eram feitos no QEMU, um emulador de computador, em BIOS, UEFI e com Secure Boot.

### 1º de dezembro: o primeiro dia

Às 15h08 de 1º de dezembro entrou o primeiro registro no Git (o histórico de versões do código): o
**pipeline inicial**. Era um script, o `build.sh`, que abria a ISO do Mint, rodava os *hooks* lá dentro e
gerava uma ISO nova com o mesmo boot da original. *Hook* é um script numerado que roda dentro do sistema
durante a montagem, em ordem: o 10 antes do 20, o 20 antes do 30, e assim por diante.

Cinco horas depois, às 20h02, o sistema já tinha cara própria:

- nome Gurim OS no sistema, no GRUB (o menu que aparece ao ligar), na animação de boot e no "Sobre";
- barra no topo e Dock, no estilo do macOS, com fontes Inter e JetBrains Mono;
- Dolphin, Konsole, Okular, Gwenview e Kate no lugar dos apps do Mint;
- os primeiros apps do Gurim: GPU PRO e ProGamer, Nexus Boot, Gurim Store (ainda a Lume Store 0.3.0) e
  GurimDeb;
- uma primeira tela de boas-vindas, com o Chrome já marcado;
- sessão live em português, com teclado ABNT2.

Um detalhe desse dia mostra o cuidado com o acabamento: o GRUB mostrava um **retângulo preto** ao iniciar.
A correção fez o fundo e o texto ocuparem a tela toda, na resolução certa do monitor.

### 2 de dezembro: duas versões no mesmo dia

Na manhã do dia 2 saiu a **0.1-alfa**, ainda com o **Cinnamon**, a área de trabalho padrão do Mint. A ISO
tinha cerca de **3,1 GB**. Foi a "última rodada" do Cinnamon: tema de vidro, efeito de desfoque, papéis de
parede em 4K, sons e o Fastfetch com o logo do Gurim.

No mesmo dia saiu a **0.2-alfa**, com uma virada grande: a área de trabalho passou a ser o **KDE Plasma
6.6**, com Wayland (o sistema de tela mais novo do Linux) por padrão. Olhando pra trás, faz sentido: vários
apps escolhidos para o Gurim, como Dolphin, Konsole e Kate, já eram do KDE, e o efeito de vidro que o visual
pedia funciona melhor no KWin, o gerenciador de janelas do Plasma.

A 0.2 trouxe os temas **Gurim Escuro** e **Gurim Claro**, a troca automática entre dia e noite, o desfoque
Better Blur DX e os três layouts que existem até hoje: **Gurim Mac**, **Gurim Mac com Plank** e **Gurim 11**.

### 3 e 4 de dezembro: a fase das alfas e o painel de tarefas

Para não se perder, o projeto ganhou um **painel de progresso**, uma página aberta no navegador com cada
tarefa numerada. Até a 0.3.1 foram **51 tarefas**. Elas mostram bem como é fazer um sistema operacional:
muita coisa que parece simples tem uma causa escondida. Alguns exemplos:

- **Botões das janelas sumiram.** No Plasma 6.6, o motor que desenha a moldura das janelas (Aurorae) virou
  um pacote separado e não estava na ISO.
- **O botão "Instalar" das boas-vindas não fazia nada.** O clique se ligava de novo a si mesmo no meio da
  ação, e a instalação nunca começava.
- **Janelas de configuração abriam transparentes.** Era um defeito do Kirigami 6.24 com o Qt 6.10. Corrigir o
  arquivo no disco não bastava, porque a biblioteca usava uma cópia embutida. A solução foi recompilar a
  biblioteca durante a montagem da ISO.
- **Estalos no som.** O chip de áudio "dormia" para economizar energia e o filtro de ruído não dava conta a
  tempo. O PipeWire (o sistema de som) ganhou um intervalo mínimo maior, e o chip deixou de dormir.
- **Jogos do Windows em disco NTFS não abriam pelo Proton.** O jeito antigo de montar NTFS proibia o caractere
  `:` nos nomes de arquivo, e o Proton precisa dele. O Gurim passou a montar NTFS com o driver `ntfs3`.
- **O OBS piscava na NVIDIA.** O desfoque do vidro atrapalhava a captura de tela. Primeiro veio um remédio,
  desligar o desfoque durante a gravação. A cura de verdade só chegaria na 0.5.1.
- **Sons de aves.** Os primeiros sons do sistema foram *sintetizados* para imitar aves brasileiras, como o
  gaturamo faz. Na 0.3.2 eles deram lugar ao canto gravado do próprio pássaro.

A **0.3-alfa** saiu em 3 de dezembro, com cerca de **4,2 GB**. O tamanho subiu por um bom motivo: o driver
da NVIDIA passou a ir **dentro da ISO** (19 pacotes, cerca de 364 MB), pronto para ser instalado sem
internet. Foi também a primeira build feita **a partir da anterior**, e não da ISO do Mint. Esse virou o
jeito de trabalhar dali em diante.

> **Por dentro.** Durante a build da 0.3, o `mksquashfs` 4.7.5 quebrou duas vezes, em pontos diferentes, na
> busca por arquivos duplicados com compressão xz. A máquina passou no teste de estabilidade, então o
> problema era da ferramenta. Daí nasceu a variável `SEM_DUPLICADOS=1`, usada até hoje.

A **0.3.1-alfa**, de 4 de dezembro, juntou todas as atualizações num lugar só: o **Gurim Update**. Ele separa
as atualizações por risco e deixa desmarcadas as mais perigosas (kernel, NVIDIA e Plasma). Foi também a
primeira ISO compartilhada pela internet, num link do Google Drive. Para as próximas, ficou decidido usar o
SourceForge, porque o GitHub não aceita arquivos acima de 2 GB.

### De 5 a 8 de dezembro: o sistema ganha alma

Nesses dias o Gurim deixou de ser "um Mint arrumado" e passou a ter personalidade:

- **O gaturamo virou o rosto do sistema.** Uma foto do pássaro, ampliada por inteligência artificial, gerou
  os papéis de parede Gurim-Mata e uma versão desenhada para o boot.
- **Os sons passaram a ser o canto gravado** do gaturamo.
- **Os programas do Mint foram trocados por apps do Gurim**, um por um: Calculadora, PDF, Archive (o
  compactador), Monitor, e as abas de Fontes, Drivers e Kernels dentro do Gurim Update.

A regra para trocar um programa ficou clara: **primeiro o app do Gurim fica pronto e aprovado, depois o
programa antigo sai**. Nunca o contrário. Assim surgiram a 0.3.2-alfa (5/12) e a 0.3.3-alfa (7 e 8/12).

### De 8 a 10 de dezembro: a beta e a Ilha

Em 8 de dezembro começou uma árvore de trabalho separada, só para a **beta**. O motivo era a **Ilha**, uma
shell feita por um amigo do autor e inspirada na "ilha" e na Dock do macOS. *Shell* é a parte do sistema
que a gente vê e toca: barra, Dock, menu e notificações. A Ilha foi adaptada ao visual do Gurim e passou a
ser compilada dentro da própria ISO.

Em 10 de dezembro saiu a **0.5.0-beta1, a "Beta One"**. A numeração pulou da 0.3.3 direto para a 0.5.0
para marcar o começo da fase beta.

### 11 e 12 de dezembro: consertar na raiz

Nesses dois dias vieram três mudanças que definem o Gurim de hoje:

1. **O KWin consertado.** O pisca-pisca do OBS e o rastro do vidro eram um defeito do próprio KWin. Em vez de
   continuar com o remédio de desligar o desfoque, o Gurim passou a levar um KWin recompilado com a
   correção. Saiu a **0.5.1-beta1** (11/12).
2. **O Gurim Recovery.** Um app novo, escrito do zero, que cria uma partição de recuperação no disco. Se o
   boot quebrar, ela liga sozinha e conserta tudo com um botão. Ele substituiu o Timeshift e entrou na
   **0.5.2-beta1, a "Beta One Recovery"** (12/12).
3. **A atualização pela internet (OTA).** O Gurim Update 1.3.0 passou a baixar uma versão nova do sistema
   inteiro do servidor do projeto, conferindo assinatura e hash de cada arquivo. *Hash* é uma "impressão" do
   arquivo: se um único byte mudar, ela muda junto.

Também em 12 de dezembro, a árvore da beta voltou para a pasta principal e o projeto ficou **unificado**. Na
conferência apareceu um defeito antigo: arquivos criados como "atalho" no Windows não eram atalhos de
verdade no Linux, e um script copiava por cima deles. Foi corrigido na hora.

### 13 e 14 de dezembro: a Beta Two

A **0.5.2-beta2** foi a primeira versão feita **só para a atualização pela internet**, sem ISO nova. Ela
serviu para provar que o caminho inteiro, do servidor até o computador, funcionava.

Logo depois veio a **0.5.3-beta2, a "Beta Two"**, com cerca de **4,6 GB**. A primeira tentativa de build
caiu porque o servidor do KDE ficou fora do ar na hora de baixar uma biblioteca. Desde então o projeto
guarda uma cópia dela. A Beta Two trouxe a loja 0.7.6, o Gurim Effects (tratamento do microfone) e uma
regra nova: **nenhum driver da NVIDIA instalado na imagem**. O driver fica guardado na ISO e só é
instalado quando o computador tem placa NVIDIA.

No dia 14, sem precisar de ISO nova, o repositório de pacotes recebeu o Gurim Update 1.3.3, 1.3.4 e 1.4.0
(este último com atualização também em EXT4), o Gurim Teclado 1.0.0, o Gurim Jogos 1.0.0 e a Ilha 0.2.0.

### 15 de dezembro: medir antes de mexer

O trabalho mais recente foi o **Perfil Gaming**, no Gurim Jogos: ajustes automáticos quando um jogo abre,
desfeitos quando ele fecha. Antes de prometer qualquer ganho, foram feitas medições com um jogo de verdade
(Euro Truck Simulator 2). Dezenas de milhares de tempos de quadro foram registrados, com e sem OBS, com a
Ilha e com o Plasma.

O resultado foi honesto: **não havia um culpado único**. Os maiores engasgos vinham do carregamento do
próprio jogo. Mesmo assim, a medição achou um desperdício real: a Ilha gastava CPU à toa procurando quem
estava usando a câmera. Isso foi corrigido sem mexer em nenhum efeito ou animação.

### 16 e 17 de dezembro: polir o que se usa todo dia

Antes de chamar uma versão de estável, faltava cuidar do que a pessoa vê e toca. A Ilha chegou à **0.3.0**:
grade mais fluida, busca melhor, atualizações instaladas ali mesmo e textos que mudam de cor conforme o papel
de parede, com contraste medido. O botão do logo passou a funcionar sozinho, sem depender do menu global.

Entraram também os aplicativos de um colaborador, Aryeh Yilut (Marcelo): **Bloco de Notas**, **Captura** e
**Câmera**. Eles foram revisados por segurança, ganharam o visual do Gurim e levam o nome dele na tela Sobre.

### 18 de dezembro: a Release BR

No dia 18 saiu a **0.5.4, a "Gurim OS Release BR"**, a primeira versão estável. A regra dessa build foi curta:
não pode faltar nada, mas também não pode sobrar. Saíram os programas repetidos (Spectacle, editor de menus,
monitor do Plasma, Boot Repair, particionador do KDE, Firefox e Kate), porque o Gurim já tem os seus ou porque
a escolha é de quem usa. O navegador, por exemplo, é escolhido nas Boas-vindas.

Ela foi publicada como recente **e** estável na atualização pela internet, num servidor principal novo. Quem
estava na 0.5.3 passou a receber a 0.5.4 sem formatar.

E veio o primeiro tropeço de uma versão estável. Um usuário atualizou o sistema e, ao atualizar os programas,
recebeu um erro no lugar da janela de senha. A causa era pequena: um script da build copiava os arquivos sem
a **permissão de execução**, que é a marca que diz ao Linux "isto é um programa". O programa que abre a janela
de senha estava lá, mas não podia rodar. Em vez de refazer a ISO, o conserto foi publicado no mesmo dia no
**Gurim Update 1.4.4**, que se atualiza sozinho e não precisa da janela de senha.

### 19 e 20 de dezembro: a 0.5.5 e a auditoria

Em vez de deixar a correção da janela de senha só no atualizador, o projeto gerou uma ISO corrigida: a **0.5.5**,
publicada em 19 de dezembro. Quem instala do zero já recebe o sistema certo.

Nos mesmos dias começou a **auditoria**. A pergunta deixou de ser só "funciona?" e passou a ser também "dá para
provar que o que chega ao usuário é o que saiu do projeto?". Repositórios, assinaturas e servidor foram
conferidos um a um, e publicar passou a exigir uma lista de verificação de segurança, com evidência guardada.

### 21 e 22 de dezembro: atualizar sem perder nada

O **Gurim Update** foi revisto com uma regra acima de todas: ele nunca apaga configurações, pastas de quem usa nem
a cópia anterior do sistema sem autorização. A revisão achou lugares em que isso ainda podia acontecer, e cada um
foi corrigido. Ele também aprendeu a consertar sozinho as falhas comuns, a explicar em português o que vai mudar e
a guardar **snapshots**, que são fotografias do sistema para onde dá para voltar.

Veio junto uma arrumação de casa. Os aplicativos ganharam a mesma moldura e as mesmas cores, e as partes que todos
dividem viraram um pacote próprio, o **gurim-comum**. Antes elas vinham soltas na ISO e nunca eram atualizadas.

A forma de trabalhar também mudou: nada mais é compilado no computador do autor, só no servidor. E as próximas
versões ganharam nomes de aves que o gaturamo imita. A primeira será a **0.5.6, "Bem Te Vi"**.

Na tarde de 22 de dezembro os dezoito pacotes foram liberados. Horas depois saiu a **0.5.6**, a primeira ISO gerada
no servidor do projeto.

### 22 a 25 de dezembro: a Bem Te Vi vira a base

A 0.5.6 entrou primeiro no canal recente, à noite do dia 22, e no dia 25 passou a ser também a **estável**. Desde então
ela é a única base do projeto: tudo o que vem depois parte dela.

Os dias seguintes foram de retoques que só aparecem com o uso. O atualizador deixou de travar quando um serviço demorava
a responder. A loja aprendeu uma regra nova: **remover um aplicativo do Gurim nunca leva outro junto**. E o Gurim Smart
passou a vir com o controle do computador pelo celular desligado, para cada pessoa ligar se quiser.

No Natal chegaram dois programas para quem edita vídeo: o **Gurim DaVinci**, que cuida da instalação do DaVinci Resolve a
partir do arquivo oficial, e o **Gurim Converter**, que prepara os vídeos para ele. O dia terminou com a **Captura** lendo
o texto de uma imagem e traduzindo, tudo dentro do próprio computador.

### 26 de dezembro: dividir para simplificar

O Bloco de Notas fazia coisas demais numa janela só, e a decisão foi dividi-lo em dois. O **Gurim NotePad** ficou com os
textos e os códigos, em abas. O **Gurim Notes** ficou com as notas adesivas. As notas de quem já usava foram mantidas.

No mesmo dia apareceu a primeira versão de testes do **Gurim Files**, um gerenciador de arquivos próprio, escrito do zero
e sem depender do KDE. Ele é opcional: o Dolphin continua instalado e continua sendo o padrão.

E um relato de quem usa placa AMD levou a uma causa inesperada. O contador de quadros não aparecia nos jogos, mas o motivo
encontrado não era a placa: era o jeito como a Steam estava instalada. Em Flatpak, ela roda isolada e não enxergava a
peça que faz a contagem.

### 27 de dezembro: revisar o que já estava no ar

A auditoria olhou os aplicativos já publicados e achou o que corrigir na Captura, no NotePad, no antigo Bloco e no Gurim
GPU. As correções saíram na mesma madrugada, com o código aberto e um **aviso público** que explica o problema em palavras
simples e diz o que fazer.

Faltava ainda uma promessa: os ícones do Gurim deviam acompanhar a **cor de destaque**, e não acompanhavam. Dois programas
do próprio Gurim disputavam a mesma pasta, e só dez dos cinquenta e cinco ícones estavam preparados para mudar. A correção
veio com um cuidado a mais: a Dock mostra a cor nova sem reiniciar.

### O que essa história ensina

Em menos de três semanas, o Gurim foi de um script que abria uma ISO até a primeira versão estável, com
repositório próprio, atualização pela internet e partição de recuperação. O ritmo foi rápido, mas três
coisas se repetem do começo ao fim:

- **cada problema é investigado até a causa**, e não só escondido;
- **nada vai para o computador de quem usa sem prévia e aprovação**;
- **o que funciona hoje não pode quebrar amanhã**: simulação antes de atualizar, desfazer sempre que dá e
  uma recuperação para quando tudo falhar.

### De onde vem esta história

Nem todo período tem a mesma quantidade de registro. Para quem for escrever o livro, vale saber:

| Período | Fontes | Observação |
|---|---|---|
| Até 22/11 | Estado dos projetos anteriores | Fala dos programas que viraram apps do Gurim, não do Gurim |
| 01/12 a 03/12 | Plano original, seis registros no Git, lista de ISOs | Fase mais bem documentada no Git |
| 02/12 a 04/12 | Painel de progresso (51 tarefas) e lista de ISOs com datas e tamanhos | Melhor fonte para os detalhes das alfas |
| 03/12 a 14/12 | Histórico de versões (`CHANGELOG.md`), notas de trabalho, notas da antiga pasta beta | **Não há registros no Git nesse período**: a história vem só das notas |
| 14/12 em diante | Git do projeto, do repositório de pacotes e do Gurim Update, e notas de trabalho | Registro detalhado, dia a dia |

As ISOs das versões 0.1 a 0.5.0 não foram guardadas; os registros de build começam na 0.3.2. Para essas
versões, a fonte é o que ficou escrito.

---

## Capítulo 1 — O que é o Gurim OS

O Gurim OS é uma distribuição Linux em português, pensada para **jogos, criação de conteúdo e placas NVIDIA**.
O nome e o símbolo vêm do **gaturamo**, pássaro brasileiro de peito amarelo e dorso azul-escuro: as cores
cobalto, marinho e amarelo do sistema saem dele, e o canto gravado do pássaro virou o tema de sons.

Três ideias guiam o projeto desde o primeiro dia:

1. **Não compilar do zero.** O Gurim é feito *editando ISOs*: cada versão parte da ISO anterior, roda scripts
   numerados dentro dela e é empacotada de novo. Tudo por script, tudo reproduzível.
2. **Um app próprio para cada tarefa.** Aos poucos, os utilitários herdados do Mint e do GNOME foram trocados
   por apps nativos do Gurim (Python + GTK3, com o visual "vidro fino"), cada um com o seu pacote `.deb`.
3. **Nunca quebrar o computador de quem usa.** Atualizações com simulação antes, nada removido sem aviso,
   desfazer sempre que possível, e uma partição de recuperação para quando tudo der errado.

Site oficial: <https://gurimos.cloud>. Repositório APT público:
<https://eritongrnascimento-svg.github.io/gurim-apt>.

O projeto é escrito e mantido por um autor principal, com a ajuda de assistentes de IA (Claude e Codex) em
sessões de trabalho registradas nas notas do projeto. A shell Ilha nasceu do trabalho de um amigo do autor e
foi adaptada ao Gurim (Capítulo 7).

---

## Capítulo 2 — A base: Mint, Ubuntu e KDE Plasma

| Camada | Versão |
|---|---|
| Base de pacotes | Linux Mint 27 (beta) sobre **Ubuntu 26.04** ("resolute") |
| Área de trabalho | **KDE Plasma 6.6** (6.6.7), sessão **Wayland** por padrão, X11 disponível |
| Toolkit | Qt 6.10, KDE Frameworks 6.24 |
| Kernel | série 7.0 do Ubuntu |
| Login | SDDM com tema Gurim |
| Instalador | Calamares com identidade Gurim (o instalador do Mint fica como reserva) |
| Sistema de arquivos padrão | **Btrfs** com subvolumes `@` e `@home`, compressão `zstd:1` |
| Memória extra | **zram** no lugar de swap em disco |

A 0.1-alfa ainda usava o **Cinnamon** do Mint. Já na 0.2-alfa a interface passou para o **KDE Plasma 6.6**,
e o Cinnamon, o LightDM e os apps que o Plasma substitui saíram da imagem (hook 22).

A marca do Mint é retirada do sistema: GRUB, Plymouth, tela de login, "Sobre", `os-release` e
`lsb-release` falam "Gurim OS". O projeto não é afiliado ao Linux Mint.

---

## Capítulo 3 — Linha do tempo das versões

Todas as datas são de **dezembro de 2026**. O projeto foi do primeiro script à primeira versão estável em menos
de três semanas, num ritmo de uma build nova a cada um ou dois dias.

### Visão geral

| Versão | Nome | Data | Parte de | Marco |
|---|---|---|---|---|
| 0.1-alfa | — | 01–02/12 | ISO do Mint 27 Cinnamon | Identidade própria, Cinnamon, primeiros apps |
| 0.2-alfa | — | 02/12 | 0.1-alfa | Troca para KDE Plasma 6.6 e Wayland |
| 0.3-alfa | — | 03/12 | 0.2-alfa | Apps novos, NVIDIA offline, Calamares com Btrfs |
| 0.3.1-alfa | — | 04/12 | 0.3-alfa | Gurim Update único, layouts guardados |
| 0.3.2-alfa | — | 05/12 | 0.3.1-alfa | Player com vídeo, visual do gaturamo, sons |
| 0.3.3-alfa | — | 07–08/12 | 0.3.2-alfa | Calculadora, PDF, Archive, Monitor, abas Drivers e Kernels |
| 0.5.0-beta1 | Gurim OS Beta One | 10/12 | 0.3.3-alfa | Primeira beta, com a Ilha |
| 0.5.1-beta1 | Beta One 0.5.1 | 11/12 | 0.5.0-beta1 | KWin corrigido, Better Blur DX, GPU PRO |
| 0.5.2-beta1 | Gurim OS Beta One Recovery | 12/12 | 0.5.1-beta1 | Gurim Recovery na ISO |
| 0.5.2-beta2 | Beta One Recovery 2 | 13/12 | 0.5.2-beta1 | Só mídia OTA, sem ISO nova |
| 0.5.3-beta2 | Gurim OS Beta Two | 13–14/12 | 0.5.2-beta1 | Store 0.7.6, Update novo, Effects, sem NVIDIA na imagem |
| **0.5.4** | **Gurim OS Release BR** | 18/12 | 0.5.3-beta2 | **Primeira estável**: Ilha 0.3.0, Bloco, Captura, Câmera, Certificados, sem programas repetidos |
| 0.5.5 | Gurim OS Release BR | 19/12 | 0.5.4 | ISO corrigida (permissões, Update 1.5.5) |
| **0.5.6** | **Gurim OS Release BR Bem Te Vi** | 22/12 | 0.5.5 | Update com snapshots, tema comum, `gurim-comum`, Informações do sistema; **recente e estável desde 25/12** |

> **Sobre a numeração.** A regra combinada era: o terceiro número conta as atualizações, e ao passar de 9 vira
> `0.4.0`. Na prática, a numeração saltou da 0.3.3-alfa para a **0.5.0-beta1** com a entrada da Ilha e o
> início da fase beta; não houve 0.4 publicada. A partir da 0.5.2 a build ganhou também um **nome** (arquivo
> `NOME`), que vai para o `PRETTY_NAME`, para o `lsb-release` e para o menu da ISO; o número continua no
> `VERSION_ID`.

### 0.1-alfa — o começo (Cinnamon)

- Pipeline inicial: extrair a ISO, rodar hooks, empacotar.
- Identidade própria: GRUB, Plymouth, tela de login e "Sobre", sem a marca do Mint.
- Visual inspirado no macOS: barra no topo e Dock (Plank), fontes Inter e JetBrains Mono.
- Dolphin, Konsole, Okular, Gwenview e Kate no lugar dos apps do Mint.
- Primeiros apps: GPU-PRO, ProGamer, Nexus Boot, Gurim Store e GurimDeb.
- Boas-vindas que instalam navegador, escritório, jogos e mídia de uma vez.

### 0.2-alfa — a mudança para o KDE Plasma

- Interface do Cinnamon para o **KDE Plasma 6.6**, com **Wayland** por padrão e SDDM.
- Temas globais **Gurim Escuro** e **Gurim Claro** (derivados do MacTahoe-kde), troca automática dia/noite e
  Kvantum Gurim.
- Desfoque **Better Blur DX** no KWin e menu Andromeda Launcher.
- Layouts **Gurim Mac**, **Gurim Mac com Plank** e **Gurim 11** (`gurim-layout`).
- Spectacle com OCR (português e inglês); Dolphin com menus de edição de imagem, vídeo e áudio.

### 0.3-alfa — os apps próprios

- Apps novos: **Gurim Player**, **Gurim Segurança**, **Gurim Teclado**, **Gurim Jogos** e `gurim-gpu`.
- Haruna como player de vídeo, com todos os codecs.
- **Driver NVIDIA aberto (módulos assinados) dentro do pool da ISO**, instalado pelo Calamares sem internet.
- Calamares com Btrfs e compressão.
- Cursor Gurim, papéis de parede claros e Dock com folga da borda.
- Acabamentos **vidro, fosco e opaco** (`gurim-tema`). O OBS deixou de piscar na NVIDIA.
- Build mais seguro: nunca remove o desktop, não trava no apt e parte da ISO anterior.

### 0.3.1-alfa — um só lugar para atualizar

- **Gurim Update reescrito**: único lugar de atualizações (APT, Flatpak e apps do Gurim), em grupos com risco.
  Kernel, NVIDIA e Plasma vêm desmarcados; botões "Simular"; nunca remove pacotes.
- A instalação de versão nova pela ISO (sem formatar) passou a rodar dentro do Update, em "Versão do sistema".
- Gurim Store 0.6.4 e 0.6.5; tema opcional **Gurim Ícones**.
- Layouts guardados em tempo real, com "Salvar meu layout".
- Instalador: correção do Secure Boot (MOK) e entrada "Gurim OS" no firmware.
- Áudio: PipeWire fixo em 48 kHz, sem estalos em jogos pelo Proton.

### 0.3.2-alfa — vídeo, gaturamo e sons

- **Gurim Player toca vídeo**, com visual vidro fino e cor de destaque tirada da capa.
- Haruna, VLC e mpv saíram da ISO; as boas-vindas oferecem instalar.
- **Gurim Store 0.7.0** com aba AppImage (sem FUSE).
- **Gurim Jogos** absorveu o modo jogo do ProGamer, que saiu.
- **Visual do gaturamo**: papéis de parede Gurim-Mata, Manhã e Destaque em 4K; versão desenho no boot.
- Sons do sistema com o canto gravado.
- O Gerenciador de atualizações do Mint saiu de vez.

### 0.3.3-alfa — a grande onda de apps

Aplicada primeiro no PC de testes e depois levada à ISO:

- **Gurim Update 1.1**: abas **Fontes**, **Drivers** e **Kernels**; avisador por timer; ícone próprio.
  Saíram o `mintdrivers`, o `mintsysadm` e "Fontes de Programas" do Mint.
- **Gurim Segurança**: página Firewall completa (ufw), "Liberar programa" com todos os programas, aba Boot.
- Apps novos: **Gurim Calculadora**, **Gurim PDF**, **Gurim Archive** (no lugar de Ark e Unfold), **Gurim
  Monitor** e o **otimizador de memória**.
- **Gurim Store 0.7.2**: o pacote passou a se chamar `gurim-store`; o GurimDeb saiu e a loja converte `.deb`/`.rpm`.
- Gurim Smart 0.2 (troca de arquivos com o celular).
- Boot sem o aviso de medição do TPM; menus suspensos refeitos; perfis de desempenho Econômico/Padrão/Completo.
- **GurimZap** (cliente de WhatsApp) ficou **fora** da build por decisão de 10/12, para voltar depois.

### 0.5.0-beta1 — Gurim OS Beta One

- Primeira beta, construída numa árvore separada a partir da 0.3.3-alfa.
- Entra a **Ilha** (Gurim Shell), compilada dentro do chroot pelo novo hook 70.
- Botão "Instalar o Gurim OS" entregue pelo gaturamo voando, na sessão live.
- VLC e KDE Connect fora (trava no APT).

### 0.5.1-beta1 — o KWin corrigido

- **KWin 6.6.7 com patches do Gurim** (backport da correção do desfoque, bug KDE 529523, e sincronização da
  captura na NVIDIA), travado no APT.
- Better Blur DX com correção para janelas gelatinosas.
- GPU PRO com a opção "Sincronização da captura de tela"; depois renomeado para **Gurim-GPU** no Gurim.
- O paliativo `gurim-vidro-captura` saiu.

### 0.5.2-beta1 — Gurim OS Beta One Recovery

- **Gurim Recovery na ISO** (hook 75): app, auxiliar root, polkit, atalho, gatilho do APT e o ambiente de
  recuperação (cerca de 314 MB).
- Tela de recuperação 100% gráfica; espelho da posição da partição do sistema; "Consertar tudo".
- Timeshift removido: os pontos de restauração passam a ser do Gurim Recovery.

### 0.5.2-beta2 — a primeira versão só por OTA

- Compilada como **mídia OTA**, sem ISO nova: Recovery 0.3.1 e complementos de convidado do VirtualBox.
- Validada no servidor em rota de homologação; serviu para provar a cadeia de atualização pelo servidor.

### 0.5.3-beta2 — Gurim OS Beta Two

- Parte da 0.5.2-beta1; ISO de cerca de 4,6 GB gerada em 14/12.
- **Gurim Store 0.7.6**, **Gurim Update 1.3.x** com aviso de novidades do repositório, **Gurim Recovery
  0.3.3**, **Gurim Effects 0.2** (Easy Effects e JamesDSP fora).
- Plank visível só no X11, escondido no Wayland.
- Ilha com pastas automáticas na grade e escolha de microfone.
- **Nenhum driver NVIDIA instalado na imagem** (hook 90 confere e falha se sobrar): o driver fica só no pool
  da ISO e entra quando há placa NVIDIA.
- Primeira compilação caiu porque o servidor de downloads do KDE devolveu erro 503 ao baixar o Kirigami; o
  arquivo passou a ser guardado localmente em `terceiros/`.

### Depois da 0.5.3 — distribuição pelo APT (14 e 15/12)

Sem reconstruir a ISO, o repositório APT recebeu:

- **Gurim Update 1.3.3** (fontes de terceiros), **1.3.4** (programas instalados por `.deb` voltam) e **1.4.0**
  (atualização em EXT4, aba Sobre).
- **Gurim Teclado 1.0.0** e **Gurim Jogos 1.0.0**: primeiros pacotes APT desses dois apps.
- **Ilha 0.2.0**: menu do botão direito, pastas na grade, busca com miniaturas.
- Entre 15 e 18/12: **Ilha 0.3.0** (com a otimização de CPU), **Gurim Certificados 1.0.0**, os apps do
  colaborador e o **Gurim Effects 0.2.2**.

### 0.5.4 — Gurim OS Release BR (primeira versão estável)

- Parte da 0.5.3-beta2; ISO de cerca de 4,5 GB, gerada e publicada em 18/12 nos canais **recente** e **estável**.
- **Entra**: Gurim Bloco de Notas 0.2.4, Gurim Captura 1.0.7, Gurim Câmera 1.0.8, Gurim Certificados 1.0.0,
  câmera virtual, Gurim Ícones Claro e 21 papéis de parede.
- **Sobe**: Ilha 0.1.0 → 0.3.0, Update 1.3.2 → 1.4.3, Smart 1.3.1 → 1.4.4, Store 0.7.6 → 0.7.7, Monitor 1.0.0 →
  1.1.0, Fotos 1.1.1 → 1.1.3, Effects 0.2 → 0.2.1, Jogos → 1.2.0.
- **Sai**: Spectacle, kmenuedit, monitor do Plasma, Boot Repair, partitionmanager, Firefox e Kate. Em PC sem placa
  NVIDIA, o instalador também retira o `nvidia-settings` e o `nvidia-prime-applet`.
- **Padrões novos**: Gurim Ícones Claro como tema de ícones e o Bloco de Notas como editor de texto. Não há navegador
  até a pessoa escolher um nas Boas-vindas.
- Visual da Release no Plymouth, na tela de login, no bloqueio e na abertura do Plasma.
- **Defeito conhecido**: quatro programas saíram sem permissão de execução, e a janela de senha não abria (ver
  [9.14](#914-a-janela-de-senha-que-não-abria-na-054)). Corrigido pelo **Gurim Update 1.4.4**, sem ISO nova.

### 0.5.5 — Release BR corrigida

- Parte da 0.5.4; publicada em 19/12 nos canais **recente** e **estável**. ISO de 4.785.416.192 bytes.
- Leva o **Gurim Update 1.5.5** e as permissões de execução corrigidas na própria imagem.
- A lista de somas SHA-256 e a ISO são assinadas com a chave de versões do projeto. Download e verificação em
  <https://dl.gurimos.cloud/gurim/versoes/0.5.5/>.

### Depois da 0.5.5 — pelo APT (20 e 21/12)

- **Gurim Update 1.5.6** (avisa quando a atualização das listas falha) e **Gurim Store 0.7.9** (capturas renovadas).
- **Ilha 0.3.0~gurim7** e **Gurim Captura 1.0.9** (gravação em H.264/AAC pela placa de vídeo, com x264 de reserva).

### Patch da 0.5.5 (liberado em 22/12)

Dezoito pacotes que chegaram pelo Gurim Update a quem já usa a 0.5.5, sem ISO nova. A simulação sobre a lista de pacotes
da 0.5.5 mostrou 16 atualizações, 2 pacotes novos, nenhuma remoção e nenhum conflito de arquivos.

| Pacote | Versão | O que muda |
|---|---|---|
| gurim-comum | 1.0.0 (novo) | Aparência dos aplicativos, Layout e Informações do sistema |
| gurim-icones | 1.0.3 (novo na instalação) | Setas e botões legíveis no claro e no escuro |
| gurim-update | 1.6.0 | Reparo automático, resumo antes de instalar e snapshots |
| ilha | 0.3.0~gurim8 | Menos trabalho em segundo plano; abre o Informações do sistema |
| gurim-agenda | 1.1.0 | Google Agenda, só para leitura |
| gurim-captura | 1.0.10 | Painel de configurações e webcam |
| gurim-effects | 0.2.4 | Só na bandeja; menos eco, ruído e processador |
| gurim-gpu | 1.0.0+gurim4 | Neon leve e cor de destaque do sistema |
| gurim-store | 0.8.1 | Versão mais nova da loja |
| gurim-monitor | 1.1.0 | Moldura comum |
| Bloco, Calculadora, Certificados, Emojis, Fotos, Leitor, Pendrive e Player | 0.2.5, 1.2.2, 1.0.2, 1.0.4, 1.1.4, 1.0.1, 1.0.1 e 1.1.2 | Aparência comum e janelas em paisagem; o Bloco não busca mais letras na internet |

### 0.5.6 — Release BR Bem Te Vi (recente e estável)

- Publicada em 22/12 no canal **recente** e, em 25/12, também no **estável**. É a base única do projeto desde então.
- Leva os pacotes do patch já instalados. O `kinfocenter` saiu, substituído pelo **Informações do sistema** do Gurim.
- Primeira ISO gerada no servidor do projeto, testada em máquina virtual e assinada.
- O codinome abre uma série: aves que o gaturamo imita.
- A imagem recusa a troca de versão feita por um Gurim Update anterior à 1.6.0, que não levava todas as configurações.

### Depois da 0.5.6 — pelo APT (22 a 27/12)

Estes pacotes chegam pelo Gurim Update e ainda não fazem parte da imagem da 0.5.6.

| Data | Pacote | O que muda |
|---|---|---|
| 24/12 | Update 1.6.2 | Não trava esperando um serviço ou um Flatpak parado e mostra o andamento |
| 24/12 | Smart 1.4.6 | Controle pelo celular desligado até a pessoa ligar; o celular não instala mais atualizações |
| 24/12 | gurim-comum 1.0.2 e Store 0.8.2 | A base dos aplicativos fica protegida; remover um app não leva outro |
| 24/12 | Player 1.1.3 | Botões de legenda e de tela cheia |
| 25/12 | DaVinci 1.0.0 (novo) | Instala, atualiza e remove o DaVinci Resolve a partir do pacote oficial |
| 25/12 | Converter 1.0.0 e 1.0.1 (novo) | Prepara vídeos para o DaVinci Resolve; janela em paisagem |
| 25/12 | Captura 1.1.0 e Player 1.1.4 | Leitura de texto, corretor e tradução local; detalhes da mídia |
| 26/12 | Update 1.6.3, Ilha 0.3.0~gurim10 e Effects 0.2.6 | LibreOffice integrado ao KDE; menus longos; o motor de áudio volta sozinho |
| 26/12 | Captura 1.3.0 | "Copiar texto" logo na abertura (Meta+Shift+T); emojis reconhecidos |
| 26/12 | NotePad 1.0.1 e Notes 1.0.0 (novos) | O Bloco de Notas dividido em dois |
| 26/12 | GPU 1.0.0+gurim5 | Contador de FPS com Steam, Lutris, Heroic e Bottles em Flatpak |
| 26/12 | Files 0.1.0 beta 2 (novo, opcional) | Gerenciador de arquivos próprio |
| 27/12 | Captura 1.3.1, NotePad 1.0.2, Bloco 0.3.1 e GPU 1.0.0+gurim6 | Correções de segurança, com aviso público |
| 27/12 | Ícones 1.0.4 e Ilha 0.3.0~gurim11 | Ícones do Gurim na cor de destaque; a Dock acompanha sem reiniciar |

### 20 de dezembro: auditoria dividida em fases

A revisão de segurança foi organizada em duas frentes. A **Fase 1** verifica repositórios, assinaturas, publicações e servidores. A **Fase 2** deve examinar os aplicativos Gurim depois de instalados: fonte e pacote, integridade dos arquivos instalados, controles de segurança do sistema e ferramentas que façam sentido para a próxima build. O relatório da Fase 1 foi mantido intacto; o documento da Fase 2 será produzido depois da auditoria dos aplicativos.

O Revisor Code passou a limitar o catálogo de apps aos componentes e pacotes Gurim locais do projeto, mais os arquivos correspondentes instalados no computador. A regra de trabalho é somente leitura: não compilar nem baixar clones, ISO ou pacotes. Os temporários de análise ficam na pasta `testes/` do projeto e são apagados ao final. A pasta própria do Revisor foi limpa de clones e temporários antigos; os relatórios foram preservados.

A página de resultados ganhou um resumo simples, no estilo do painel de Diagnósticos, com itens analisados, achados por prioridade e cobertura de arquivos. O texto explica que achados de análise estática são sinais para revisão, não prova automática de comprometimento.

A primeira versão do executável não abria por uma importação incorreta das funções de diretório temporário. A origem foi localizada, a importação corrigida e o executável regenerado; uma execução breve confirmou que ele inicia sem erro imediato. Ainda falta uma execução completa da auditoria.

**Limite atual:** a Fase 2 ainda não compara a integridade dos binários instalados com os pacotes correspondentes nem verifica de forma própria o estado do firewall/AppArmor e ferramentas de segurança contra uma baseline documentada. Assim, o painel novo não significa que a Fase 2 esteja concluída. Nenhum commit ou publicação foi feito nessa alteração.

---

## Capítulo 4 — Arquitetura: como a ISO é feita

### 4.1 Build por edição de ISO

O Gurim não é uma distribuição montada do zero com `debootstrap`. O `build.sh` trabalha em quatro etapas:

| Etapa | O que faz |
|---|---|
| `extrair` | Abre a ISO base e o squashfs numa pasta de trabalho (em ext4, porque NTFS e exFAT não guardam donos nem dispositivos) |
| `chroot` | Roda os `hooks/NN-*.sh` dentro do sistema, em ordem numérica |
| `empacotar` | Compacta o sistema em squashfs (xz na versão final; zstd para testes rápidos) |
| `iso` | Monta a ISO com o boot do Gurim (`iso-overlay/`) |

Cada versão parte da ISO anterior (`ISO_BASE`). Assim, a 0.5.4 carrega tudo o que a 0.5.3 já tinha e só
roda os hooks necessários (`SO_HOOKS`). O script `construir-iso.sh` guarda a receita da build atual.

Variáveis importantes: `ISO_BASE`, `SO_HOOKS`, `COMPRESSAO=zstd`, `SEM_DUPLICADOS=1` (obrigatória com o
mksquashfs 4.7.5 e xz, que falhava com "xz uncompress failed"), `INCLUIR_PLASMA_DRAWER=0` e `GPU_PRO_SRC`.

### 4.2 Hooks

Os hooks são scripts numerados executados **dentro** do sistema. Regras que valem para todos:

- **Idempotentes**: rodam de novo sobre a ISO anterior sem estragar nada.
- `apt` sempre com `< /dev/null` (com `sudo … | tee`, o apt mexendo no terminal congelava a build).
- Arquivo de pacote só se troca por **`dpkg-divert`**; o que um pacote sobrescreveria volta por gatilhos do
  APT (`/etc/apt/apt.conf.d/99gurim-*`).
- A build se recusa a empacotar se faltar Plasma, Dolphin, Konsole, SDDM ou Calamares, e não apaga a pasta
  de trabalho com `/dev` ou `/proc` montados.
- Os hooks são copiados no início do chroot: mudar um hook com a build rodando não tem efeito.
- Antes de gerar: `bash tools/verificar-scripts.sh` precisa terminar com zero falhas.

A lista completa está no [Apêndice B](#apêndice-b--lista-dos-hooks).

### 4.3 `sistema/` e `sistema-live/`

- **`sistema/`** espelha a raiz `/` do sistema instalado: apps (`usr/bin/gurim-*`), bibliotecas
  (`usr/lib/gurim/`), ajudantes root (`usr/libexec/`), unidades systemd, regras polkit, configurações do Plasma
  em `etc/xdg/`, travas do APT em `etc/apt/preferences.d/`. O hook 30 copia tudo para `/`.
- **`sistema-live/`** só entra na sessão live: Calamares, branding do instalador, slideshow.
- Os arquivos do instalador saem do sistema instalado ao final da instalação (`finalizar`).

Uma lição importante (Capítulo 9): o hook 30 copiava `sistema/` *através* dos links simbólicos da ISO base e
estragou arquivos. Hoje a cópia usa `cp --remove-destination` e o projeto guarda links de verdade.

### 4.4 `pacotes-prontos/` e `pacotes-compilados/`

- **`pacotes-prontos/`** guarda os `.deb` dos apps do Gurim que entram na ISO. O hook 20 instala todos os
  `.deb` do topo da pasta e pula os que já estão na mesma versão.
- Regra: **só a versão mais nova de cada pacote**. Ao gerar uma versão nova, a anterior sai (para
  `antigos/`). Pacote renomeado conta como o mesmo (ex.: `gpu-pro` → `gurim-gpu`).
- A ISO vem só dos scripts e desta pasta, **nunca do que está instalado no computador de testes**.
- Pacotes compilados dentro do chroot (Ilha, Gurim Effects) ficam em `pacotes-compilados/` para conferência e
  publicação.

### 4.5 Listas de pacotes

`config/pacotes-instalar.txt` e `config/pacotes-remover.txt`. A política para tirar algo herdado do Mint:
primeiro o substituto do Gurim fica pronto e aprovado, depois o pacote antigo entra na lista de remoção, e
nada sai sem simulação (`apt-get -s`) e conferência de dependências reversas.

### 4.6 Ferramentas compiladas na build

- **Hook 25**: compila apps contra as bibliotecas da base (Qt 6 do Ubuntu 26.04), inclusive um **Kirigami
  6.24 recompilado**, a única forma encontrada de corrigir janelas em branco com Qt 6.10. As ferramentas de
  compilação saem no fim, com uma trava que confere que nada além delas foi removido.
- **Hook 70**: compila a Ilha e o Gurim Effects dentro do chroot e empacota cada um em `.deb`.

### 4.7 Onde se compila

Até a 0.5.5, a build rodava no computador do autor. Desde 21/12, pacotes, ISO e máquinas virtuais de teste ficam no
servidor de build, com uma conta sem poder de administrador. O computador do autor guarda só os pacotes prontos, as
cópias das ISOs e os projetos, além das chaves de assinatura, que nunca vão para o servidor.

O caminho de um pacote: fonte fixada por hashes → geração no servidor → `lintian` sem erros → simulação de instalação
sobre a lista de pacotes da última ISO → teste em máquina virtual → publicação assinada.

A build da ISO no servidor ainda depende de um lançador isolado, que limita onde os scripts podem escrever e apagar.

### 4.8 Teste

- `tools/testar-iso.sh <iso> uefi|bios|secureboot` inicia a ISO no QEMU.
- A ISO leva o `qemu-guest-agent`, o que permite rodar comandos na sessão live (usuário da live: `gurim`).
- Visual dos apps é conferido por **render fora da tela** (GTK pelo Broadway, GdkPixbuf/cairo, Firefox
  headless) ou por captura da VM. Nunca por captura da tela de quem usa.

---

## Capítulo 5 — Distribuição: repositório APT e atualização OTA

### 5.1 O repositório APT (gurim-apt)

- Publicado pelo GitHub Pages em <https://eritongrnascimento-svg.github.io/gurim-apt>.
- `InRelease` e `Release.gpg` assinados com a chave do projeto; a chave pública vai na ISO junto do arquivo
  `gurim.sources`.
- Publicar: `./publicar.sh pacote.deb` e enviar ao GitHub. Os índices são assinados localmente pelo
  responsável.
- O repositório chegou a mais de 50 pacotes, preservados a cada publicação.

**Marcos do repositório**, em ordem:

1. Scripts, página e primeiros pacotes (Store 0.6.4/0.6.5, Update 1.0.0, Player 1.1.0, LinTrucks VTC, PDV PRO).
2. Chave nova e apps da 0.3.3.
3. Update 1.1.1 (ícone), Agenda 1.0.1, Emojis 1.0.3.
4. Store 0.7.3 (aba Apps Gurim), Player 1.1.1, Fotos, Discos, Pendrive, Leitor.
5. Capturas de tela dos apps para a loja; Store 0.7.5.
6. Gurim-GPU 1.0.0+gurim3; KWin 6.6.7 gurim3 e Better Blur DX corrigidos.
7. Update 1.3.0 (versão nova pelo servidor); Recovery 0.3.0 a 0.3.3; Smart 1.3.1.
8. Update 1.3.1 (EFI offline, integridade OTA); Effects 0.1 e 0.2; Store 0.7.6.
9. Ilha 0.2.0; Update 1.3.3, 1.3.4 e 1.4.0; Teclado e Jogos 1.0.0.
10. Ilha 0.3.0; Certificados 1.0.0; Bloco, Captura e Câmera.
11. Effects 0.2.2; Update 1.4.4 e Bloco de Notas 0.2.4 (18/12).
12. Update 1.5.6; Store 0.7.9; Ilha 0.3.0~gurim7; Captura 1.0.9 (20 e 21/12).

### 5.2 O servidor OTA

O Gurim atualiza **o sistema inteiro**, de uma versão para outra, sem formatar. Desde a versão 1.3.0 do Gurim
Update isso pode vir pela internet, do servidor de atualização do projeto.

- **Índice público**: `https://dl.gurimos.cloud/gurim/canais.json`, com dois canais: **recente** e **estável**.
- **Confiança em cadeia**: o índice é assinado; ele aponta o SHA-256 do manifesto; o manifesto lista o SHA-256
  de cada arquivo da mídia. A chave pública que confere o índice vem dentro do sistema.
- **Download** com retomada (HTTP Range), restrito às pastas da mídia (`casper/`, `pool/`, `dists/`,
  `.disk/`), num cache que é apagado no fim.
- A **chave privada de assinatura fica no computador do responsável**, nunca no servidor.
- Antes de ativar uma versão em produção: publicação em homologação, validação de assinaturas, tamanhos e
  hashes, teste do cliente e só então a troca dos canais.
- O servidor tem um painel administrativo privado, acessível apenas por túnel, e um monitor defensivo
  (logins, mudanças de configuração, validade do HTTPS, picos de tráfego).

Estado em 27/12/2026: a **0.5.6** é a versão recente e a estável. Desde a 0.5.4, a publicação usa um servidor principal
novo, com o mesmo endereço público; o anterior ficou como redundância.

### 5.3 Atualizar sem formatar

`gurim-atualizar-sistema` instala uma versão nova a partir de uma ISO local, de um pendrive ou do servidor OTA:

- **Btrfs**: a troca é atômica, por subvolume, e pode ser **desfeita**. A versão anterior fica guardada
  (`@antes-*`).
- **EXT4** (desde o Update 1.4.0): prepara uma segunda árvore, troca na partida seguinte e reinicia mais uma
  vez sozinho. A árvore anterior fica guardada para conferência. Exige `/boot` na raiz e boot padrão por GRUB.
- **XFS**: pelo pendrive.
- Arquivos pessoais, contas e apps são mantidos. Pacotes que o Gurim retirou de propósito não voltam (lista
  `pacotes-retirados`). Programas instalados por `.deb` externo são refeitos a partir do sistema antigo e
  reinstalados (1.3.4).
- **Configurações** (desde a 1.6.0): tudo o que a pessoa criou ou mudou em `/etc` acompanha a troca, e não só
  uma lista fixa de pastas. Vêm também tarefas agendadas, bancos de dados e pastas criadas na raiz do disco.
- **Queda no meio**: uma troca interrompida pode ser repetida e continua com as configurações originais.
- Pelo **pendrive** não existe cópia completa do sistema anterior, e o Update avisa isso antes de começar.

### 5.4 Segurança da publicação

Toda publicação passa por uma lista de verificação obrigatória. Falha, dado ausente ou verificação incompleta
significam **não publicar**.

- **Duas chaves separadas**: uma assina o repositório APT, a outra assina as ISOs e o OTA. As chaves privadas ficam com
  o responsável, que digita a senha a cada assinatura.
- **GitHub**: nos repositórios do projeto, o ramo principal só aceita commits assinados e não pode ser apagado nem reescrito.
  A busca por segredos, o bloqueio de envio de segredos e o canal privado para relatar falhas estão ligados.
- **Correspondência**: o código publicado precisa ser o mesmo que gerou o pacote.
- **Etapas separadas**: enviar o código para revisão não libera nada; liberar exige autorização própria.
- **Mesmo pacote, duas vezes**: o pacote é gerado em duas pastas diferentes, a partir do código público, e os dois
  arquivos precisam sair idênticos.
- **Revisão**: a equipe tem um auditor, que revisa as mudanças antes de elas entrarem no ramo principal.
- **Avisos**: uma falha corrigida ganha um aviso público no GitHub, com as versões afetadas e o que fazer.
- **Suspender uma versão**: se um defeito grave se confirmar, a oferta para com uma lista assinada sem aquela versão.
  Nenhum arquivo é apagado, para não cortar quem já está atualizando.
- **Depois de publicar**: baixar pelo endereço público, sem cache, e conferir assinaturas e somas.

---

## Capítulo 6 — Os aplicativos do Gurim

Padrão comum: **Python + GTK3**, executável em `/usr/bin/gurim-*`, bibliotecas em `/usr/lib/gurim/`, ações de
administrador por ajudantes em `/usr/libexec/` liberados por **polkit** (nunca regras de sudo), visual
**"motor vidro fino"** (cantos de 4 px, borda de 1 px, rótulos em JetBrains Mono maiúsculo, cores marinho,
cobalto e amarelo), tema claro/escuro e opção de usar o tema do sistema. Cada app tem `.deb` próprio, vai na
ISO e no repositório APT.

### Gurim Update

O coração da manutenção do sistema. É **a única ferramenta de atualização** do Gurim.

| Versão | O que trouxe |
|---|---|
| 1.0.0 | Publicado separado do sistema, em `.deb`, AppImage e executável. A atualização por ISO traz as chaves dos repositórios extras; aviso dos programas que não voltaram |
| 1.0.1 | Reconhece o mesmo app reinstalado como Flatpak; botão "Não quero de volta" |
| 1.1.0–1.1.1 | Abas **Fontes** (repositórios, espelhos, PPAs, chaves), **Drivers** (ramos NVIDIA com simulação e "voltar para o anterior", microcode, firmware) e **Kernels** (instalar/remover sem tocar no kernel em uso, menu do GRUB, suspensão, limpeza semanal). Avisador por timer de baixa prioridade. Ícone próprio |
| 1.3.0 | **Versão nova do sistema pelo servidor OTA**, com "Voltar para a versão estável" |
| 1.3.1 | Transação EFI offline, verificação de cache, autoatualização exclusiva do próprio app |
| 1.3.2 | Aviso de novidades do repositório, com o gaturamo voando e balão (camada por cima no Wayland). Foi na ISO 0.5.3, mas nunca saiu sozinha no APT: o repositório foi direto para a 1.3.3 |
| 1.3.3 | Fontes de terceiros: repositório com "/ubuntu" no endereço deixou de ser tratado como espelho oficial; aviso e botão para repositórios de outra versão do Ubuntu; chaves gravadas **por repositório**, nunca globais |
| 1.3.4 | Programas instalados por `.deb` (RustDesk, Iriun, plugins do OBS...) voltam depois de atualizar |
| 1.4.0 | Atualização em **EXT4**, aba Sobre, primeira atualização APT do Teclado e do Jogos, reparo do serviço de LED do teclado |
| 1.4.1 | EXT4: voltar à versão anterior, apagar cópias antigas e UEFI; Flatpak, contêineres e máquinas virtuais mudam de lugar em vez de serem copiados |
| 1.4.2 | Segurança: só instala o que confere com o índice assinado, nunca remove sem avisar e pede a senha em toda ação. Instalação pelo terminal (`--instalar`), usada pela Ilha |
| 1.4.3 | Apps do Gurim só pelo repositório assinado; janela em paisagem. Foi na ISO 0.5.4 |
| 1.4.4 | Conserta a janela de senha da 0.5.4 e corrige as permissões também durante a troca de versão |
| 1.5.5 | Atualiza a si mesmo antes dos outros programas e para se isso falhar. Foi na ISO 0.5.5 |
| 1.5.6 | Avisa quando a atualização das listas falha, mesmo que o sistema não acuse erro. |
| 1.5.7 | Não publicada; entrou na 1.6.0. A troca de versão leva todas as configurações, mantém os programas instalados e traz de volta o que ficou na cópia antiga |
| 1.6.0 | Conserta falhas comuns e tenta de novo, confere os discos, mostra "O que vai mudar" e cria **snapshots** |
| 1.6.1 | Troca de versão mais rápida, com todos os núcleos do processador. Foi na ISO 0.5.6 |
| 1.6.2 | Não trava mais esperando um serviço ou um Flatpak parado; mostra o andamento dos Flatpaks |
| 1.6.3 | Instala a integração com o KDE em quem já tem o LibreOffice. É a versão publicada em 27/12 |

**Snapshots (1.6.0).** São cópias do sistema feitas pelo próprio Update; a pasta pessoal não entra. Em **Btrfs** são
instantâneos e vêm ligados antes de cada atualização. Em **EXT4** são cópias de alguns minutos, automáticas só se a
pessoa ligar. Restaurar guarda o sistema que estava em uso, e nenhum snapshot sai sem ordem ou sem um limite escolhido.

Princípios: grupos com risco (Kernel, NVIDIA e Plasma desmarcados), simulação antes de instalar, aviso se uma
dependência puxar um item desmarcado, **nunca remove pacotes**, cópia de segurança antes de mexer em fontes e nada
de quem usa apagado sem autorização.

### Gurim Store

Loja de apps (APT, Flatpak e AppImage). Começou como **Lume Store**, projeto anterior do autor; no Gurim
ganhou nome e ícone próprios.

- 0.6.4–0.6.5: sugestões na busca, atualizações com conferência e registro ao vivo.
- 0.7.0: aba **AppImage** sem FUSE (extrai e integra ao menu, simula, procura versão nova pelo GitHub ou zsync).
- 0.7.1: tema claro/escuro, botão Início, catálogo enxuto (memória de 494 para 173 MB).
- 0.7.2: pacote renomeado para `gurim-store` (com pacote de transição vazio `lume-store`); conversão `.deb` ↔ `.rpm` no lugar do GurimDeb.
- 0.7.3: aba **Apps Gurim**, com selo.
- 0.7.5: capturas de tela dos apps do Gurim.
- 0.7.6: dois cliques num `.deb` com a loja fechada pergunta e instala de primeira.
- 0.7.7: a versão que foi na 0.5.4.
- 0.7.9: corrige a renovação do cache de capturas e atualiza os detalhes dos apps abertos. Fonte GPL-3.0-only e histórico em [gurim-store](https://github.com/eritongrnascimento-svg/gurim-store).
- 0.8.1: fonte já pública; o pacote sai com o patch da 0.5.5.

### Gurim Recovery

Escrito do zero (nenhuma linha do Timeshift), substitui o Timeshift e protege o boot.

- **Ideia**: uma partição de recuperação isolada (`GURIM-RECOVERY`, 2 GiB, FAT32 do tipo "EFI System") que
  inicia pela placa-mãe mesmo com o GRUB, a partição EFI ou o sistema quebrados. Não é montada no uso normal
  e não muda a ordem de boot.
- **Cópia de segurança do boot**: partição EFI arquivo por arquivo com hashes, tabela de partições, entradas
  da placa-mãe, `fstab`, configuração do GRUB, kernel e initrd. Atualizada por gatilho do APT.
- **Modo recuperação**: diagnóstico automático e **"Consertar tudo"**: recria a partição EFI apagada no mesmo
  lugar, restaura arquivos, reinstala o GRUB, registra de novo as entradas na placa, repõe kernel/initrd.
  Guarda a posição da partição do sistema: apagada da tabela, ela volta no mesmo lugar **sem formatar**.
- Tela 100% gráfica, Wi-Fi e Ethernet pela tela, terminal só de emergência.
- Integra o **Nexus Boot** (projeto anterior do autor, GPL-3) como seletor opcional.
- Versões: 0.3.0 (ícone na dock no Wayland), 0.3.1 (testar conexão com o serviço de recuperação), 0.3.2
  (kernel, initrd e imagem verificados), 0.3.3 (Ethernet, DNS automático, certificados). A 0.3.4 segue em
  desenvolvimento, com o modo recuperação do atualizador.

### Gurim Effects

Processamento de áudio do microfone e da saída, sem internet. Substituiu o Easy Effects e o JamesDSP.

- 0.1: integrado à ISO, compilado no hook 70 com RNNoise e DeepFilterNet locais; restauração do áudio no login.
- 0.2: perfil "Chiado mínimo" = cadeia RNNoise → DeepFilterNet → compressor, soma estéreo→mono normalizada.
- 0.2.1: corrige o **atraso crescente do DeepFilterNet** (a fila do plugin crescia a cada falta de dados, de
  60 ms para 670 ms em duas horas): um vigia mede o atraso por correlação e recria o filtro numa pausa.
  Microfone virtual estéreo, folga de −6 dB antes da IA (estalos por saturação interna), menu na bandeja.
- 0.2.2: ao ligar o computador, abre só na bandeja, sem a janela saltar na tela.
- 0.2.4: menos eco e menos ruído ambiente na voz, com menor uso do processador.
- 0.2.6: corrige o microfone que ficava mudo e religa o motor de áudio sozinho.

### Gurim Jogos

- Na 0.3.2 absorveu o modo jogo do **ProGamer** (cadastrar e abrir jogos), que saiu.
- Funções: modo jogo, núcleos da CPU, jogos em disco NTFS, Proton, GPU e MangoHud.
- O serviço root `gurim-nucleos` foi corrigido para subir no boot (ciclo com o power-profiles-daemon).
- 1.0.0: primeiro pacote APT (14/12).
- **Perfil Gaming** (1.1 a 1.2, em desenvolvimento): uma aba única "Modo jogo" que aplica ajustes
  automaticamente ao detectar o jogo e restaura ao fechar. Detalhes:
  - Identifica o jogo por UID, PID, executável, contexto do launcher (Steam, Lutris, Heroic) e cgroup; no
    Proton, acha o `.exe` real nos argumentos do Wine e ignora auxiliares.
  - Pede o perfil de energia **Desempenho** de forma temporária (HoldProfile) e eleva o peso de CPU/I/O do
    grupo do jogo e do OBS. Não limita núcleos, não mata processos, não mexe em afinidade.
  - 1.2.0: limita a **1% da máquina** apenas tarefas de fundo verificadas (indexadores de arquivos e serviços
    autorizados), nunca jogo, OBS, áudio, rede, segurança ou processos desconhecidos.
  - Um **diário** gravado antes de cada mudança permite restaurar tudo, mesmo se o serviço cair.
  - 47 testes isolados e uma prova controlada no computador de testes. Falta a validação com jogos reais.

### Gurim Teclado

- Substituiu o OnLed. Serviço root que mantém a **luz do teclado** (LED do Scroll Lock), liberado por polkit.
- Atalhos gamer globais e **trava da tecla Windows** durante jogos.
- Aba **Teclado virtual** (Onboard) desde 11/12.
- 1.0.0: primeiro pacote APT, com ícone próprio e aba Sobre (ver no Capítulo 9 o caso do LED).

### Gurim Segurança

- Verificações de segurança, "Revisar" com lista e checklist em todas as categorias.
- Saúde do hardware: SMART, velocidade e blocos ruins dos discos, temperaturas.
- **Firewall** (ufw) ligado por padrão: bloqueia entrada, libera saída; página completa com regras, conexões
  e registro; "Liberar programa" mostra as portas antes. Tudo passa por `ufw --dry-run`.
- **Aba Boot**: entradas da placa-mãe classificadas (em uso, válida, inválida, repetida, da placa), limpeza com
  cópia de segurança e "Desfazer".
- **Aba Digitação** (IBus), com ícone novo.

### Gurim Player

- Música, playlists, rádios, letras com tradução, equalizador e visualizadores.
- 0.3.2: toca **vídeo** (legenda ao lado, tela cheia, controles que somem).
- Vídeo pela placa de verdade com `GST_GL_API=opengl3` (Capítulo 9).
- 1.1.1: vídeo em tela cheia por opção, controles flutuantes.

### Gurim Fotos

Visualizador e editor de imagens no lugar do Gwenview. Pasta inteira com miniaturas, zoom, giro sem perda
(JPEG/HEIC só muda a marca de orientação), dados da foto, editor (cortar, girar, brilho/contraste/saturação,
olhos vermelhos), importar do celular ou câmera sem nunca apagar do aparelho. 1.1.1: tela cheia e apresentação
de verdade. Mais de 80 testes.

### Gurim Discos

No lugar do `gnome-disk-utility`, no estilo AOMEI: mapa do disco, montar, verificar/reparar, criar, formatar,
redimensionar, tabela GPT/MBR, SMART em português e **teste de velocidade** (1.0.1) que nunca escreve direto no
disco. "Montar ao iniciar" sempre com `nofail` e tempo limite (a causa de um boot quebrado era um `fstab` sem
`nofail`). Partições do sistema travadas. Testes só em disco virtual.

### Gurim Pendrive

Gravador e formatador num só, no lugar do `mintstick`. Tudo pelo UDisks2, sem root próprio, só discos
removíveis. Grava ISO/IMG e compactados, acha o SHA-256 ao lado da imagem e **confere lendo de volta**;
formata em FAT32, exFAT, NTFS ou ext4.

### Gurim Agenda

Agenda com cronômetro. A 1.0.1 corrigiu o cronômetro (o clique em INICIAR não ligava a atualização da tela).

1.1.0: mostra os compromissos do **Google Agenda**, só para leitura e com avisos. Funciona com o endereço
secreto iCal que o próprio Google fornece. Os dados ficam no computador, legíveis só pelo dono, e fora do backup.

### Gurim Emojis

Painel de emojis (Meta+.) que **insere com um clique** e fica aberto. Para funcionar no Wayland, um script
do KWin anota a janela ativa, mantém o painel por cima e reativa o app antes de colar; a colagem usa um
ajudante em C pela interface de entrada falsa do KWin, e a área de transferência original volta depois.

### Gurim Calculadora, Gurim PDF, Gurim Archive, Gurim Monitor e Leitor

- **Calculadora** 1.0: básica, científica, programador, conversões (funciona sem internet), financeira e gráfico; contas exatas (0,1 + 0,2 = 0,3).
- **PDF** 1.0: leitor e editor completo (anotações, formulários, assinatura, páginas, OCR, marca d'água).
- **Archive** 1.0: compactador com visual inspirado no WinRAR, no lugar do Ark e do Unfold; 237 testes.
- **Monitor** 1.0 e **otimizador de memória**: perfis Rigoroso, Recomendado e Completo; nunca mexe no essencial nem durante jogo em tela cheia; encerra com educação (SIGTERM, espera, depois força).
- **Leitor de livros** 1.0, com uma Bíblia em licença livre e "versículo do dia".

### Gurim NotePad, Notes, Captura e Câmera

Aplicativos de um colaborador, Aryeh Yilut (Marcelo), revisados por segurança e adaptados ao visual do Gurim.

- **NotePad** e **Notes**: até 26/12 eram um só, o Bloco de Notas. O **NotePad** é o editor de textos e códigos, com abas
  e o menu Linguagem. Mantém a codificação e o fim de linha dos arquivos e é o padrão para texto. O **Notes** cuida das
  notas adesivas na tela. O pacote `gurim-bloco` ficou só para levar quem já usava aos dois.
- **Captura**: tela com marcação ao vivo (seta, caixa, caneta, borrar, texto e números), no lugar do Spectacle. Grava
  vídeo, tem painel de configurações e, desde a 1.1.0, **lê o texto da imagem**, corrige e traduz sem enviar nada pela
  internet. O atalho Meta+Shift+T copia o texto direto.
- **Câmera**: foto, vídeo e ajustes da webcam, câmera virtual para outros programas e o celular como webcam,
  junto com o Gurim Smart.
- **Licença**: GPL-3.0, com o código em `apps/`, no repositório gurim-os.

### Gurim DaVinci e Gurim Converter

Para quem edita vídeo, desde 25/12. Os dois têm repositório próprio e licença GPL-3.0.

- **DaVinci**: instala, atualiza e remove o DaVinci Resolve. O programa da Blackmagic **não vem no pacote**: a pessoa
  baixa no site oficial e aceita a licença por conta própria.
- **Converter**: prepara os vídeos para o DaVinci Resolve no Linux, com predefinições de resolução e quadros.

### Gurim Files (beta)

Gerenciador de arquivos próprio, em Rust e GTK 4, sem depender do KDE. Tem dois modos, Tradicional e Colunas, com abas,
tela dividida, visão rápida, etiquetas e busca. Cada cópia é gravada com nome temporário, lida de volta e comparada com
o original antes de valer; ao mover, o original só sai depois disso.

É uma versão de testes, opcional e fora da ISO. O Dolphin segue instalado e padrão. Falta testar com pendrive e celular
reais.

### Gurim Certificados

1.0.0: ajuda a configurar certificados digitais. Instala sob demanda o que faltar. Testado com armazenamento e
cadeia simulados; ainda falta o teste com um token físico.

### Gurim Smart

Ponte entre o PC e o app Android Gurim Smart pela rede local: troca de arquivos, descoberta por UDP, HTTPS com
certificado próprio e pareamento por código; depois comandos (mídia, volume, área de transferência, energia
com tempo para cancelar). Não depende do KDE Connect. Desde a 1.4.6, os comandos vêm desligados e são liberados no PC,
para cada celular.

### Gurim-GPU (antes GPU PRO)

Monitor e ajustes da placa de vídeo, de um projeto anterior do autor. No Gurim virou `gurim-gpu`, com nome,
logo e tema cobalto e amarelo; ganhou a opção "Sincronização da captura de tela". O `gurim-gpu` também detecta
a placa e instala o driver certo.

1.0.0+gurim4: os cartões com luz neon travavam. Com 32 cartões, cada quadro caiu de 40 para 6,5 ms, e a
animação para quando a janela perde o foco. As cores seguem o destaque do sistema.

1.0.0+gurim5: o contador de FPS passa a funcionar com jogos da Steam, Lutris, Heroic e Bottles em Flatpak. A gurim6
corrige a segurança dessa parte. Falta confirmar em uma placa AMD real; jogos de 32 bits e OpenGL nativo dentro do
Flatpak seguem sem o contador.

### Gurim Layout e Gurim Tema

- `gurim-layout`: Gurim Mac, Gurim Mac com Plank (X11) e Gurim 11; estado guardado em tempo real; "Salvar meu
  layout"; perfis de desempenho; monitores sumidos voltam ao principal; widget de GPU que acompanha a placa
  certa. Com a Ilha, os layouts gravam as opções dela em vez de montar painéis.
- `gurim-tema`: escuro, claro ou automático; acabamentos vidro, fosco e opaco.
- Desde 22/12: janelas de cor uniforme com cantos redondos em todos os aplicativos, e a opção **Vidro da Ilha**
  (desfoque real) no Layout.

### Pacote gurim-comum e Informações do sistema

O **gurim-comum** reúne o que os aplicativos dividem: motor visual, aparência, desfoque, Layout e
Informações do sistema. Essas partes vinham soltas na ISO e só mudavam com uma versão nova do sistema; agora se
atualizam pelo APT, e os aplicativos dependem delas. Desde a 1.0.2 o pacote é protegido contra remoção.

O **Informações do sistema** ocupa o lugar do centro de informações do Plasma. Mostra os dados do computador e do
Gurim e gera um relatório para pedir ajuda.

### Boas-vindas

Primeiro login: navegador, apps, jogos e aparência (os três layouts lado a lado). Instala Chrome e Steam dos
repositórios oficiais, porque os termos deles proíbem redistribuição na ISO. Só abre no sistema instalado.

### Apps que saíram ou esperam

- **GurimDeb** saiu (a loja faz o papel). **ProGamer** saiu (absorvido pelo Jogos).
- **GurimZap** fora da build desde 10/12, para voltar depois.
- **Gurim Gravador** iniciado (gravação de tela com x264/NVENC, mixer de som), ainda sem integração.

---

## Capítulo 7 — A Ilha (Gurim Shell)

A **Ilha** é a shell do Gurim: um app próprio em **C++20 / Qt Quick** (não é um plasmoide), desenhado numa
superfície *layer-shell* do Wayland, por cima do Plasma.

- **Origem**: fork da Ilha de Heber Freitas, réplica para o Plasma do mod "Mac Island & Dock" (de caliberda,
  para o Windhawk), com aparência e opções inspiradas nele e código próprio, sob GPL-3.0.
- **No Gurim** (branch `gurim`): opção **Visual do Gurim OS** (cores, cantos de 4 px, títulos em mono), barra
  flutuante para o layout Gurim 11, Dock com os apps do Gurim fixados, menu global (Modo Painel), menu do
  logo separado, busca pelo KRunner, animação de minimizar seguindo o efeito do Plasma, botão de instalar da
  live com o gaturamo voando.
- **0.2.0** (14/12): menu do botão direito em cada app (área de trabalho, pasta do programa, editar,
  propriedades, desinstalar), grade com "Aplicativos | Categorias" e pastas automáticas (Wine, Steam, Lutris,
  Heroic, DaVinci...), busca com miniaturas, saída de som e microfone no mesmo bloco.
- Compilada **dentro do chroot** no hook 70, contra o Qt e o KDE Frameworks da base. Um binário compilado com
  outra versão do Qt não serve.

**Consumo de CPU.** A Ilha gastava cerca de 11 a 13% de um núcleo parada. Uma amostragem de funções mostrou
que **71% do tempo** ia para a varredura periódica de `/proc` atrás de quem usava a câmera, e 14% para
converter repetidamente a data/hora do clima. A correção trocou a varredura por eventos `inotify` (abrir,
fechar e conectar câmeras), com varredura esparsa de segurança em repouso, e guardou a data do clima em
cache. **Nenhum efeito ou animação foi alterado.**

**0.3.0** (17/12, na ISO 0.5.4): a otimização de CPU foi para o pacote; botão do logo independente do menu global;
atualizações instaladas pelo próprio painel; nome do app ao passar o mouse e cinco indicadores na Dock; busca
ordenada por qualidade; texto que acompanha o papel de parede, com teste automático de contraste; ícones da área
de trabalho fora da faixa ocupada pela Ilha e pela Dock.

**0.3.0~gurim8** (22/12): a vigia da câmera confere só quem já a usa, e o medidor de som descansa no
silêncio e acorda com o som. Nenhum efeito ou animação saiu.

**0.3.0~gurim10** (26/12): o menu global mostra os menus do DaVinci Resolve e de outros programas X11. Os menus longos usam
o espaço livre da barra, e o que não cabe vai para o botão "»".

**0.3.0~gurim11** (27/12): quando os ícones mudam de cor, a Ilha pede de novo só as imagens dos aplicativos que estão na
tela. Antes, ela precisava reiniciar.

---

## Capítulo 8 — Visual e identidade: o gaturamo

- **Cores**: cobalto, marinho e amarelo, do gaturamo.
- **Papéis de parede**: a partir de uma foto do pássaro ampliada 4x por IA, o pacote **Gurim-Mata**
  (natural no claro, noite no escuro), mais Manhã e Destaque em 4K. A versão **desenho** aparece no Plymouth,
  no GRUB e na tela de carregamento do Plasma.
- **GRUB**: tema com fundo creme do gaturamo; menu visível por 5 s para poder escolher outro kernel.
- **Sons**: todos os 67 eventos do tema vêm do **canto gravado** e dos piados; nenhum som herdado do Plasma.
- **Vidro**: Better Blur DX, desfoque com força 1, sem refração, sem sombra transparente. Três acabamentos.
- **Temas**: Gurim Escuro e Claro, Kvantum Gurim, decorações de janela Gurim e Layan (com a Ilha).
- **Ícones**: até a 0.5.3, MacTahoe sem a maçã como padrão. Na 0.5.4 o padrão é o **Gurim Ícones Claro**; a versão
  escura (quadrado azul-marinho, símbolo amarelo) segue como opção. Atenção: a pasta `Gurim` em `/usr/share/icons` é o **cursor**; o tema de ícones é `Gurim-Icones`.
- **Contraste**: setas e botões seguem o esquema de cores da janela, e não o pacote de ícones. Trocar os ícones não muda
  outros elementos dos aplicativos (Gurim Ícones 1.0.3).
- **Cor de destaque nos ícones** (Gurim Ícones 1.0.4): o amarelo dos ícones do Gurim vira a cor de destaque escolhida, com
  a luz ajustada para continuar legível no vidro claro e no escuro. O gaturamo e os logos de marca guardam as cores.
- **Codinomes**: a partir da 0.5.6, cada versão leva o nome de uma ave que o gaturamo imita. A primeira é "Bem Te Vi".
- **Cursor**: Bibata Modern recolorido.
- **Apps**: visual "motor vidro fino", o mesmo da loja, dos apps e do site.

---

## Capítulo 9 — Problemas marcantes e como foram resolvidos

### 9.1 O vidro que piscava no OBS e deixava rastro

- **Sintoma**: com o desfoque, janelas sumiam por instantes na gravação do OBS (18 vezes em 51 s) e as
  janelas gelatinosas deixavam rastro no vidro.
- **Paliativos**: desligar o desfoque durante a captura (`gurim-vidro-captura`) e as janelas gelatinosas.
- **Causa**: um bug do KWin 6.6.7 (KDE 529523) e a sincronização da captura com a NVIDIA.
- **Solução**: KWin recompilado com o backport da correção e um patch de sincronização para NVIDIA, travado no
  APT; Better Blur DX corrigido. Ficou em 2 ocorrências em 90 s; o resto era do próprio OBS.
- **Lição**: medir com um analisador próprio, e corrigir na origem quando o paliativo começa a custar caro.

### 9.2 Janelas em branco (Kirigami)

Kirigami 6.24 com Qt 6.10 deixava janelas do Plasma em branco. Só a biblioteca recompilada resolveu (hook 25).
Depois que um erro 503 do servidor do KDE derrubou uma build, o código-fonte passou a ser guardado no projeto.

### 9.3 O hook 30 que estragava arquivos através de links

Ao unificar o projeto, descobriu-se que o hook 30 copiava `sistema/` **através** dos links simbólicos da ISO
base. Na 0.5.2 um executável virou lixo de 28 bytes e 16 sons do tema ficaram trocados. A origem eram arquivos
"link" criados no Windows, que não eram links de verdade. Correção: links reais no projeto e
`cp --remove-destination`.

### 9.4 A NVIDIA dentro da imagem

O driver NVIDIA ia instalado na imagem e chegava até em PCs AMD/Intel, inclusive pela atualização OTA, que
copia a imagem inteira. Na 0.5.3, o hook 90 retira qualquer driver ou biblioteca NVIDIA e **falha a build se
sobrar algo**. O driver fica só no pool da ISO e entra pelo instalador ou pelo `gurim-gpu` quando há placa.

### 9.5 Vídeo pela CPU no Gurim Player

O GStreamer tentava GLES enquanto o GTK usa OpenGL de desktop; o contexto compartilhado falhava e o vídeo
caía para cópia pela CPU (4K60 perdia quase todos os quadros). Com `GST_GL_API=opengl3`, o caminho ficou
decodificador → textura → tela, sem quadro perdido.

### 9.6 Fontes de terceiros que voltavam para a versão errada

Um usuário com o repositório do Insync configurado para a versão "xenial" (de 2016) via o Update "atualizar"
de volta para a versão quebrada, porque para o dpkg "xenial" é maior que "noble" ("x" vem depois de "n"). E a
aba Fontes não deixava desligar o repositório: qualquer endereço terminado em `/ubuntu` era tratado como
espelho oficial. A 1.3.3 passou a reconhecer o oficial pelo servidor ou pelos componentes, avisar sobre
repositórios de outra versão do Ubuntu e oferecer a troca (conferindo antes que a versão existe).

**Correção de segurança junto**: "Buscar chaves que faltam" gravava a chave na pasta global de confiança do
APT, onde valeria para qualquer repositório, até para se passar pelo Ubuntu. Agora cada chave fica ligada só
ao repositório que pediu por ela.

### 9.7 O LED do teclado que nunca acendia

O systemd registrava erro `203/EXEC` e depois `start-limit-hit`. Parecia um problema da shell, mas a causa era
simples: o executável do serviço estava sem permissão de execução (modo 0644). O pacote 1.0.0 entrega o
arquivo em 0755, e o Update 1.4.0 repara instalações antigas, **conferindo dono, tipo e SHA-256** antes de
mudar a permissão e só reativando um serviço habilitado que estava em falha.

### 9.8 Notificações do WhatsApp sem foto

O WhatsApp roda como app web do Chrome em Flatpak, que grava a foto no `/tmp` do sandbox e manda esse
caminho. Fora do sandbox, o arquivo fica em outro lugar. A Ilha passou a procurar na pasta temporária do
Flatpak.

### 9.9 Hibernar que aparecia e falhava

Com swap em zram, a hibernação não tem onde guardar o estado. Ao remover a ferramenta de administração do Mint,
a opção voltaria a aparecer no Plasma; uma configuração do systemd a mantém desligada.

### 9.10 O widget de GPU apontando para a placa errada

O número da placa segue `/sys/class/drm/cardN`; com o `simpledrm`, a NVIDIA virava `gpu1` e o número muda com
o kernel. Padrão passou para "todas" e um conserto no login reaponta widgets para a placa que existe.

### 9.11 Boot com avisos do TPM

O GRUB registrava no TPM cada arquivo do tema; o registro enchia e o kernel avisava por cima do fundo. O GRUB
do Gurim deixou de fazer essas medições.

### 9.12 Atualização por ISO que trazia o GRUB do Mint

A atualização copiava o `/etc/default/grub` do Mint por cima e as mensagens do kernel voltavam antes do
splash. O atualizador passou a preservar o GRUB do sistema.

### 9.13 Stutter em jogos: medir antes de culpar

Numa investigação com Euro Truck Simulator 2 (Proton/DXVK, i5 de 4 núcleos e RTX 3060 Ti), foram coletados
dezenas de milhares de tempos de quadro reais por um socket passivo da camada Vulkan do Gurim-GPU, junto com
CPU por thread, GPU, memória, disco e OBS. Resultados:

- A irregularidade existia **com e sem OBS** e **com a Ilha ou com o Plasma**.
- Os maiores engasgos coincidiam com **carregamento de recursos e transições do próprio jogo** (rajadas de
  leitura, thread principal perto de 100%, GPU ociosa), não com picos da shell.
- A Ilha custava cerca de 11% de um núcleo (cerca de 3% da máquina), sem subir nos momentos de engasgo.

Conclusão: não havia um culpado único; as frentes (custo ocioso da shell, carregamento do jogo, tarefas de
fundo) passaram a ser tratadas separadamente, sem matar processos nem limitar núcleos.

### 9.14 A janela de senha que não abria na 0.5.4

- **Sintoma**: "Error creating textual authentication agent" ao atualizar os programas.
- **Causa**: o hook 30 copiava `sistema/` sem preservar atributos, e o arquivo novo perdia a permissão de execução. O
  agente que abre a janela de senha ficou em 0644 e o systemd não conseguia iniciá-lo. O programa que pediu a
  senha não tinha culpa.
- **Correção para quem já usa**: o Gurim Update 1.4.4 devolve as permissões ao ser instalado e durante a troca de
  versão. Ele chega sozinho, porque a autoatualização do Update roda como serviço e não pede senha.
- **Correção para as próximas builds**: o hook 30 devolve a permissão aos programas, e o hook 90 interrompe a build se
  um programa de serviço, início automático ou atalho não puder ser executado.
- O mesmo tipo de falha já tinha atingido o LED do teclado ([9.7](#97-o-led-do-teclado-que-nunca-acendia)). Daí a trava
  automática: lembrar de conferir não bastou.

### 9.15 O que a troca de versão podia apagar

- **Sintoma**: nenhum erro na tela. Uma revisão do código, em 21/12, procurou tudo que o Update apagava sem perguntar.
- **Causas**: repetir uma troca interrompida pelo pendrive refazia a única cópia das configurações originais; a limpeza
  automática tirava dependências e configurações; pacotes guardados que ainda não tinham voltado se perdiam na troca
  seguinte; no EXT4, cancelar uma troca apagava também a cópia do sistema anterior.
- **Correção**: a troca interrompida continua da cópia original, a limpeza ficou só com downloads e temporários, e apagar
  a cópia anterior virou uma pergunta separada.

### 9.16 O segundo snapshot em EXT4 que falhava

- **Sintoma**: na máquina virtual, o primeiro snapshot era criado e o segundo não.
- **Causa**: no modo de ensaio, o rsync 3.5 acusa erro ao combinar cópia por links (`--link-dest`) com atributos
  estendidos (`-X`). A falha estava no ensaio que vem antes da cópia, e não na cópia.
- **Correção**: o ensaio deixou de levar `-X`, e o erro mostrado passou a trazer a causa. Provado numa árvore pequena e
  liberado no Gurim Update 1.6.0.

### 9.17 Dois pacotes com o mesmo arquivo

- **Sintoma**: a simulação mostrou que a Store e o pacote de ícones traziam o mesmo desenho, no mesmo lugar. Instalados
  juntos, o segundo falharia.
- **Correção**: o arquivo ficou só na Store. A procura por arquivos repetidos entrou na simulação dos pacotes.

### 9.18 O contador de FPS que sumia no Flatpak

- **Sintoma**: em um computador com placa AMD, o contador do Gurim GPU não mostrava os quadros por segundo dos jogos.
- **Causa**: os lançadores em Flatpak rodam isolados e não carregavam a peça que faz a contagem. É assim que as
  Boas-vindas da 0.5.6 instalam alguns deles.
- **Correção**: o Gurim GPU leva a peça para dentro da pasta de cada lançador. A gurim6 passou a recusar atalhos (links)
  nessas pastas.

### 9.19 Aplicativos que atendiam qualquer um dentro do computador

- **Sintoma**: nenhum visível. A auditoria achou lendo o código.
- **Causa**: a Captura, o NotePad e o antigo Bloco conversavam com a própria janela por uma porta interna, sem conferir
  quem estava do outro lado. Outra conta do mesmo computador podia usá-la.
- **Correção**: a porta muda a cada abertura, exige uma chave própria e fecha junto com a janela.

### 9.20 Os ícones que não mudavam de cor

- **Sintoma**: a cor de destaque mudava, e os ícones do Gurim continuavam amarelos.
- **Causa**: dois programas do Gurim gravavam na mesma pasta. O primeiro a criá-la bloqueava o outro. Além disso, só 10 de
  55 ícones estavam marcados para mudar, e a Dock guardava a imagem antiga.
- **Correção**: cada programa tem a sua pasta, os ícones próprios foram marcados e a Ilha passou a escutar o aviso do KDE.
  A conta de contraste também mudou: ela aceitava símbolo preto sobre vidro escuro.

---

## Capítulo 10 — Decisões de design e princípios

1. **Editar ISOs em vez de compilar do zero.** Ganha velocidade e herda a base testada do Mint/Ubuntu.
2. **Cada versão parte da anterior.** Hooks idempotentes e listas de pacotes mantêm o histórico reproduzível.
3. **A ISO vem só dos scripts e dos pacotes prontos**, nunca do computador de testes.
4. **Uma versão de cada pacote** em `pacotes-prontos/`.
5. **Substituir só quando o substituto estiver pronto**, e sempre com simulação.
6. **Um só lugar para atualizar** (Gurim Update) que **nunca remove pacotes**.
7. **Risco visível**: Kernel, NVIDIA e Plasma desmarcados por padrão.
8. **Desfazer sempre que possível**: Btrfs com subvolumes, árvore anterior guardada no EXT4, cópia antes de
   mexer em fontes, boot e drivers.
9. **Privilégio mínimo**: polkit para ações específicas, ajudantes root que validam a entrada, nada de
   sudoers com curinga, chaves de repositório por repositório.
10. **Arquivos de pacote só por `dpkg-divert`**, para sobreviver a atualizações.
11. **Português claro em tudo**, nos apps e nas mensagens.
12. **Prévia antes de aplicar**: todo app novo é mostrado por render fora da tela e só vai para o computador
    de testes com aval.
13. **Testes em disco virtual ou VM**: nada que mexe em partição ou boot é testado em disco real.
14. **Software de terceiros respeitado**: Chrome e Steam não vão na ISO; o Plasma Drawer, sem licença, pode
    ser retirado; o Recovery foi escrito do zero em vez de copiar o Timeshift.
15. **Não prometer o que não foi medido**: nada de "ganho de FPS" sem benchmark; testes sintéticos não são
    validação de jogo real.
16. **Nada de quem usa é apagado sem autorização**: configurações, pastas, programas e cópias anteriores do sistema.
17. **Snapshots são do Gurim Update**, e a recuperação do boot é do Gurim Recovery.
18. **Publicar é uma decisão separada de preparar**, com verificação de segurança completa e autorização própria.

---

## Capítulo 11 — Lições aprendidas

- **Hooks são copiados no início.** Mudar um hook com a build rodando não tem efeito.
- **Guardar dependências externas no projeto.** Um 503 de um servidor de terceiros derrubou uma build de
  uma hora.
- **Links do Windows não são links.** Projeto que passou pelo Windows precisa de conferência dos links.
- **`cp` segue links do destino.** Copiar por cima de uma árvore de terceiros pede `--remove-destination`.
- **Ordem de versão do dpkg engana.** Sufixos de série como "xenial" e "noble" comparam por letra.
- **Permissão de arquivo derruba serviço em silêncio.** Antes de procurar culpados complexos, conferir o
  óbvio (`stat`, `systemctl status`). Aconteceu duas vezes; na segunda virou trava automática da build.
- **O reparo não pode depender do que quebrou.** Sem janela de senha, nenhum conserto pela interface funcionaria; a
  autoatualização por serviço foi o que evitou refazer a ISO.
- **Ferramentas variam em sintaxe.** O `loginctl show-session` desta base exige `-p` repetido por
  propriedade; uma lista separada por vírgula devolvia saída vazia e fez a primeira instalação do Perfil
  Gaming voltar sozinha.
- **Medir antes de otimizar.** A amostragem de funções da Ilha apontou a câmera, não as animações, que
  pareciam as suspeitas óbvias.
- **Instalação com reversão automática.** Instaladores que fazem backup, validam e restauram sozinhos
  transformaram uma falha em um incidente sem dano.
- **Nunca reiniciar serviços de base no computador em uso.** Reiniciar o udisks2 desmontou um disco inteiro;
  PipeWire e udisks2 ficam intocados.
- **`apt` sempre com `< /dev/null`.** Sem isso, a build travava com `sudo … | tee`.
- **Cópias antigas na pasta pessoal encobrem as do sistema.** Uma decoração de janela antiga e um atalho com
  outro `Exec` causaram defeitos que pareciam do sistema.
- **Gerador sobrescreve edição manual.** Uma opção da Ilha sumiu porque foi posta num arquivo gerado; hoje ela
  fica nas regras do gerador.
- **A suspeita óbvia nem sempre é a causa.** O contador de FPS "da placa AMD" era do Flatpak.
- **Um aplicativo não pode levar outro junto.** Bloquear a remoção vale mais do que avisar.
- **Dois programas, uma pasta, um dono.** Quando dois escrevem no mesmo lugar, um dia um deles perde.
- **Conferir o que o usuário vê.** O pacote de ícones passou nos testes por dias, mas ninguém tinha olhado a Dock mudar.
- **Testar com o que vai ao ar.** O pacote assinado precisa ser o mesmo que passou na máquina virtual.
- **Um bug de cima pode ser de baixo.** O pisca do OBS era do KWin, o atraso do microfone era uma fila do
  plugin e, em parte, um Easy Effects ligado em série.

---

## Capítulo 12 — Pendências e próximos passos

- **Próxima ISO**: Boas-vindas com a Steam do Ubuntu, o Gurim Teclado e uma página com os aplicativos do Gurim que não vêm
  instalados. Leva também os pacotes publicados depois da 0.5.6.
- **Gurim Files**: sair da fase beta e decidir se substitui o Dolphin.
- **Contador de FPS**: confirmar em uma placa AMD real; 32 bits e OpenGL dentro do Flatpak.
- **Repositório de aplicativos**: passou de 1 GB, o limite recomendado pelo serviço que o hospeda. Precisa de outro lugar.
- **Google Agenda**: o botão "Entrar com o Google" depende de um cadastro do projeto no Google.
- **Revisão de segurança dos aplicativos**: comparar a fonte, o pacote e os arquivos instalados de cada um.
- **Gurim Certificados** com token físico e **câmera do celular** com mais aparelhos.
- **UEFI** e login gráfico na atualização EXT4 (testados só em BIOS até agora).
- **Gurim Recovery 0.3.4** e o modo recuperação do atualizador.
- **Perfil Gaming**: validar com jogos reais (Steam, Proton, Lutris, Heroic) e OBS; suspensão, encerramento e
  adiamento de tarefas seguem bloqueados de propósito.
- **Ilha**: 18 testes automáticos desatualizados, os mesmos desde antes da gurim8.
- **GurimZap** de volta; **Gurim Gravador**.
- Tema "Liquid Glass" próprio, sem depender do desfoque em tempo real.
- Decidir o `gwenview` (sai se o Fotos ficar completo) e acessibilidade (Orca, Onboard).
- Confirmar o direito de uso da foto do gaturamo antes da ISO pública definitiva.

---

## Apêndice A — Mapa de pastas do projeto

| Pasta | Conteúdo |
|---|---|
| `build.sh`, `construir-iso.sh` | Etapas da build e receita da versão atual |
| `VERSION`, `NOME` | Número e nome da build |
| `hooks/` | Scripts executados dentro do sistema |
| `sistema/` | Arquivos copiados para `/` |
| `sistema-live/` | Arquivos só da sessão live |
| `iso-overlay/` | Boot da ISO (GRUB, isolinux, tema) |
| `config/` | Listas de pacotes a instalar e remover |
| `pacotes-prontos/` | `.deb` dos apps que entram na ISO (uma versão de cada) |
| `pacotes-compilados/` | `.deb` gerados dentro do chroot |
| `apps/` | Código de apps empacotados à parte (Effects, Fotos, Discos, Pendrive, Emojis...) |
| `temas/`, `artwork/` | Temas, logos, papéis de parede e sons |
| `terceiros/` | Componentes de terceiros em versões fixas |
| `tools/` | Geradores, empacotadores, verificador de scripts, teste em VM, ferramentas do OTA |
| `testes/` | Testes, prévias e evidências |
| `docs/` | Documentação |
| `dist/` | ISOs e registros de build (fora do Git) |

Repositórios irmãos: **gurim-update** (o Update publicado à parte, com releases), **gurim-apt** (o
repositório APT), **gurim-store** (a loja), **gurim-shell** (a Ilha) e **GPU-PRO** (o Gurim-GPU).

## Apêndice B — Lista dos hooks

| Hook | Função |
|---|---|
| 10 | Remove pacotes da lista sem derrubar o desktop |
| 20 | Instala pacotes da lista e os `.deb` de `pacotes-prontos/` |
| 22 | Troca o Cinnamon/LightDM pelo Plasma/SDDM com Wayland |
| 25 | Compila apps contra a base (inclui Kirigami e Gurim-GPU) |
| 30 | Identidade do Gurim: copia `sistema/`, desvia arquivos do Mint, nome da build |
| 32 | Instalador do Mint com Btrfs (reserva) |
| 33 | Calamares com a identidade Gurim |
| 34 | Driver NVIDIA no pool da ISO, para instalar sem internet |
| 40 | Tema e menu do GRUB do sistema instalado |
| 50 | Visual no Plasma: ícones, menu, layouts, Plank, Dolphin |
| 55 | Temas Gurim Escuro/Claro, vidro, SDDM, KSplash |
| 57 | Botões de janela em apps GTK com barra própria |
| 60 | Jogos, zram e Gurim Effects |
| 65 | Boot rápido e indexação sem atrapalhar |
| 66 | Gurim Segurança e firewall ligado |
| 67 | Gurim Teclado |
| 70 | Compila e empacota a Ilha |
| 75 | Gurim Recovery e o ambiente de recuperação |
| 85 | Tema de ícones Gurim Ícones |
| 90 | Limpeza final; garante que nenhum driver NVIDIA ficou na imagem |

## Apêndice C — Créditos e licenças

O código do Gurim OS é distribuído sob a **GNU GPL v3.0**. Componentes de terceiros mantêm as próprias
licenças (lista completa em [CREDITOS.md](CREDITOS.md)):

- Linux Mint e Ubuntu (base), KDE Plasma e apps do KDE, Calamares.
- MacTahoe-kde (LGPL-3.0) e MacTahoe-icon-theme (GPL-3.0), Bibata Cursor (GPL-3.0), Better Blur DX (GPL-3.0),
  Andromeda Launcher (GPL-2.0), Kirigami (LGPL-2.1+), Fastfetch (MIT), Layan (GPL-3.0).
- Plasma Drawer: sem licença declarada; pode ser retirado da ISO.
- Ilha: fork da Ilha de Heber Freitas, baseada no mod Mac Island & Dock de caliberda (GPL-3.0).
- RNNoise e DeepFilterNet no Gurim Effects.

## Apêndice D — Glossário

| Termo | Significado |
|---|---|
| Hook | Script numerado que roda dentro do sistema durante a build |
| Chroot | Execução de comandos dentro da árvore do sistema extraído |
| Squashfs | Sistema de arquivos compactado onde vive o sistema da ISO |
| `dpkg-divert` | Mecanismo do Debian para trocar um arquivo de pacote sem que atualizações o desfaçam |
| OTA | Atualização pela internet ("over the air") do sistema inteiro |
| Canal recente/estável | As duas trilhas de versões oferecidas pelo servidor OTA |
| Manifesto | Lista assinada de arquivos e hashes de uma versão |
| Polkit | Sistema que autoriza ações de administrador específicas |
| Layer-shell | Protocolo Wayland para superfícies de shell (painéis, docks) |
| Btrfs `@`/`@home` | Subvolumes da raiz e da pasta pessoal |
| zram | Memória comprimida usada como swap |
| Snapshot | Cópia do sistema num momento, para poder voltar a ele |
| Patch | Conjunto de pacotes novos para uma versão já instalada, sem ISO nova |
| Commit assinado | Mudança no código com prova criptográfica de autoria |
| Ramo de revisão | Cópia paralela do código, conferida antes de entrar no ramo principal |
| Lintian | Verificador de qualidade de pacotes do Debian |
| Prévia fora da tela | Render do app sem usar a tela real, para conferir o visual |
| Gaturamo | O pássaro brasileiro que dá nome, cores e sons ao Gurim |

## Apêndice E — Como manter este livro em dia

Este livro acompanha o projeto: cada vez que os arquivos `.md` do projeto mudam, ele também precisa ser
atualizado. A conferência é sempre a mesma:

1. Ver o que mudou desde a última revisão do livro nas fontes:
   - `CLAUDE.md` (estado atual, sempre a seção mais nova primeiro);
   - `CHANGELOG.md` e `PROXIMA-BUILD.md`;
   - tudo em `docs/` (planos, notas de apps, `HISTORICO-CLAUDE.md`);
   - `NOVIDADES.md` e o Git dos repositórios irmãos (gurim-update, gurim-apt);
   - `VERSION`, `NOME`, `releases.json` e o `git log` do projeto.
2. Levar para o livro o que faltar: versão nova na linha do tempo (Capítulo 3) e no Prólogo, mudanças de app
   (Capítulo 6), problemas resolvidos (Capítulo 9) e pendências (Capítulo 12).
3. Nunca copiar dados sensíveis das notas: endereços e nomes de servidor, chaves e impressões digitais,
   senhas, contas, nomes de usuário e caminhos pessoais ou do servidor.
4. Rodar a varredura de dados sensíveis antes de publicar.
5. Atualizar a linha "Última revisão" abaixo.

**Última revisão:** 27/12/2026, com a 0.5.6 "Bem Te Vi" como base, recente e estável, e os pacotes publicados até 27/12. A auditoria Fase 2 continua pendente.
