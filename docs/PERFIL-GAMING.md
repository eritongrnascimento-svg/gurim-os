# Modo jogo / Perfil Gaming experimental — 1.1.1 de desenvolvimento

## Fluxo para testar

Uma única aba **Modo jogo** reúne controles, monitoramento, jogos cadastrados e MangoHud. **Aplicar ajustes automaticamente ao abrir um jogo** fica habilitado na instalação local solicitada pelo usuário. Quando um jogo é identificado, o serviço solicita Desempenho e prioriza os pesos disponíveis de CPU/I/O do grupo do jogo, sem exigir cadastro de tarefas de fundo. A opção OBS usa o mesmo mecanismo para o grupo de captura identificado.

**Aplicar agora** habilita o automático e solicita o perfil Desempenho antes de abrir o jogo. A preparação expira após cinco minutos se não houver jogo. Se o jogo abrir, os ajustes passam a acompanhar a partida e são restaurados quando o último jogo identificado terminar. **Restaurar ajustes / observar** interrompe os ajustes, inclusive com o jogo aberto. Deixe o Gurim Jogos aberto: a autorização expira se a interface fechar ou travar.

A interface informa o estado confirmado pelo serviço: perfil de energia, recursos aplicados, valores anteriores/atuais, processos, uso por núcleo/GPU e motivos de bloqueio. Não mostra um ajuste como ativo apenas porque sua opção foi marcada. Controle indisponível é informado. As listas de fundo são opcionais e não são exigidas para priorizar o jogo.

## Arquitetura

App Python/GTK3: `sistema/usr/bin/gurim-jogos`. Preferências: `~/.config/gurim/jogos.json`. O serviço root existente `gurim-nucleos` identifica a sessão gráfica via logind e publica `/run/gurim-nucleos/estado.json`. Módulo independente `gurim_gaming.py`, usando telemetria de `gurim_monitor_dados.py`. Sem daemon duplicado ou interface para comandos root arbitrários.

O caminho experimental substitui os ajustes legados enquanto `perfil_gaming` estiver selecionado. A interface unificada controla o caminho experimental; as antigas opções redundantes de balanceamento/energia não aparecem em outra aba. Preferências e mecanismo legado continuam no código para compatibilidade, mas não rodam em paralelo ao perfil experimental.

A classificação cruza UID real/efetivo/salvo/fs, PID/início, executável, marcadores de launcher, árvore pai/filho e membros do cgroup. Protege sistema, sessão, áudio, rede, segurança, Gurim e comunicação/captura contra otimizações de fundo. Desconhecidos não são suspensos ou encerrados. Argumentos e ambiente completos não são publicados.

Para Proton, identifica o executável Windows efetivo nos argumentos do Wine com contexto do launcher; auxiliares conhecidos não contam sozinhos como jogo. Steam/Lutris/Heroic usam marcadores do ambiente, sem configurar cada jogo. Reconhecimento real precisa ser conferido nos jogos do usuário: launchers ou jogos incomuns podem não ser identificados corretamente. Cadastro por caminho e marcador `GURIM_JOGO=1` permanecem como alternativas.

## Ajustes efetivos

- **Energia:** `powerprofilesctl launch` mantém uma solicitação temporária HoldProfile de Desempenho no daemon existente. Não muda o perfil selecionado permanentemente nem grava EPP. O hold é liberado no encerramento e pelo daemon quando seu processo/conexão desaparece. Outras solicitações podem prevalecer; a interface só confirma ativo ao ler `performance`.
- **Jogo/OBS:** eleva pesos disponíveis até 200 em cgroup folha de app/background do usuário ativo; admite serviços e scopes do aplicativo. Todos os membros devem ter identidade/UID conhecidos e corresponder ao grupo inspecionado. Se jogo e launcher compartilham o grupo, a prioridade vale para o grupo inteiro, explicitamente registrado. Não toca em scopes de sessão, serviços do sistema, grupos de outros usuários, grupos pai ou grupos aninhados. Não reduz pesos que já sejam superiores.
- **Fundo opcional:** somente serviços autorizados, com definição instalada root, identidade/dependências verificadas no systemd e sem consumidores nas dependências reversas consultadas. Reduz `cpu.weight` para 25 com consumo de ao menos 50% de um núcleo; só considera `io.weight` se não houver gatilho de CPU, tráfego de pelo menos 8 MiB/s e PSI I/O `some avg10` de ao menos 1%. Não eleva pesos já menores.

Pesos são relativos entre grupos concorrentes; eficácia depende da hierarquia/controladores/escalonador. O controlador de I/O pode estar indisponível enquanto CPU funciona: a interface lista somente o recurso efetivamente alterado. Nenhuma promessa de FPS.

Não altera afinidade, núcleos disponíveis, autogroup, política de escalonamento nem threads individuais. Amostra até 8 processos de jogo e 4 de fundo, até 128 threads por processo, mostrando as 32 threads de maior uso. Utilização não revela a função de uma thread.

**Ainda pendente:** suspensão segura, encerramento autorizado, adiamento de tarefas, novo ajuste NVIDIA, integração adicional GameMode e testes de afinidade. Permanecem bloqueados. Não apresentar esta etapa como implementação completa dos itens 1–11.

## Restauração

Diário root `/run/gurim-nucleos/gaming/diario.json` (diretório 0700), gravado/fsync antes da alteração, com boot, inode/dispositivo do cgroup e pesos originais. Restaura ao fechar jogo, observar, retirar autorização ou expirar heartbeat (~8 s mais um ciclo). Preserva alterações externas e registra conflitos. Grupos recriados não recebem estado antigo. Falhas conservam o diário para nova tentativa e aparecem nos registros.

O mesmo serviço recupera no início e via ExecStopPost após falha/SIGKILL do processo principal. RuntimeDirectoryPreserve retém o diário entre reinícios. Pesos desaparecem com o cgroup/reboot. O hold de energia não é configuração permanente. Existe uma janela entre verificar membros e escrever; por isso não se suspendem/encerram grupos e não se limitam núcleos.

## Instalação local e testes

Usuário autorizou substituir o app instalado e continuar desenvolvendo até a próxima build. **Não iniciar build de ISO, alterar empacotador ou publicar APT. Sem commit nesta rodada.**

`bash testes/perfil-gaming/instalar.sh` usa sudo no terminal, faz backup, desvio dpkg local do app e substituição de app/serviço/módulo. Habilita o automático, valida serviço e executa a prova controlada no host. `restaurar.sh` recupera o último backup. O desvio deve ser resolvido ao integrar o lançamento definitivo; updates APT ficam no caminho desviado durante o desenvolvimento.

Evidências:
- `testar.py` / `testes.log`: 42 testes isolados; inclui prioridade do scope do jogo sem lista de fundo, preparação antes da abertura, hold, aplicação parcial, queda, restauração e retentativa.
- `scripts.log`: verificação geral dos scripts, zero falhas.
- `previa.py` / `previa.png`: render da aba única via Broadway isolado, sem captura da tela do usuário.
- `provar-host.py` / `prova-host.json`: teste com processo sleep em scope próprio (sem carga de CPU/jogo real). Só considerar aprovado se `passou` for true. Confere Desempenho antes do processo, peso 200 ao abrir, restauração 100 com processo aberto, reativação e retirada dos ajustes por perda de heartbeat.
- `instalado-*/`: backups, logs, resultado pós-instalação; `CLAUDE.md` registra cada tentativa e resultado.

Jogos reais, frametimes, OBS em transmissão e cobertura de launchers precisam de validação separada. O processo sintético comprova aplicação/restauração, sem ser benchmark de jogo.

Referências: [systemd.resource-control](https://www.freedesktop.org/software/systemd/man/260/systemd.resource-control.html), [systemctl](https://www.freedesktop.org/software/systemd/man/latest/systemctl) e interface HoldProfile do power-profiles-daemon instalado.

## Atualização 1.2.0 — CPU de fundo e automático independente da janela

Esta seção substitui a dependência de heartbeat descrita no fluxo 1.1.1 acima. Com automático autorizado nas preferências e sessão gráfica ativa, detectar o jogo aplica os ajustes mesmo com a janela fechada, com ou sem OBS. Ao fechar o jogo, sair da sessão, desativar automático ou parar/falhar o serviço, restaura os ajustes. O heartbeat só mantém a preparação manual antes do jogo; não é mais pré-requisito para o automático com jogo real aberto.

Wrappers dash/sh, pv-adverb, versões de Python e auxiliares Wine svchost/tabtip/xalia/ctfmon não contam sozinhos como jogo. O executável real Proton continua a ser detectado pelo contexto de launcher e argumento Windows.

A opção de limitar fundo impõe `cpu.max` de **1% da capacidade total média**, em período de 100 ms, apenas a serviços dispensáveis verificados. São elegíveis unidades autorizadas pelo usuário ou indexadores de arquivo instalados e protegidos (Baloo/Tracker/Localsearch), sempre com validação do grupo e dependências. O cgroup de fundo recebe o orçamento compartilhado: não é 1% para cada filho. Medidores de curto prazo podem mostrar uma pequena variação em torno da cota. Limites anteriores mais baixos não são aumentados.

Jogo, OBS, Ilha, sessão, áudio, rede, segurança, comunicação e processos desconhecidos não recebem essa cota. Não há promessa de 0–1% para todo processo: serviços necessários têm trabalho real a executar. A Ilha é otimizada no código, com todos os efeitos e animações preservados, e não por suspensão ou estrangulamento de CPU. O orçamento original é registrado antes de escrever e restaurado no fim.

Prova real da cota em `testes/shell-cpu/cota-host.json`: `cpu.max` passou de `max 100000` para `4000 100000` num i5 de quatro núcleos, medição de cinco segundos ~1,05% da máquina (quantização/bordas do período), restaurando o original. Nenhum processo real do usuário foi usado como carga de teste.
