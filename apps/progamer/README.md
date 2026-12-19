# ProGamer

Aplicativo para KDE Plasma 6 que solicita o perfil de energia **Desempenho** quando um jogo identificado está em tela cheia e em foco. Ao sair da tela cheia, mudar de janela ou encerrar o aplicativo, o ProGamer libera a solicitação. O serviço de energia volta a decidir o perfil efetivo conforme as demais solicitações da sessão.

## Como usar

Abra `ProGamer.desktop` no Dolphin. Se o Dolphin pedir autorização para executar o lançador ou não executá-lo a partir do NTFS, use:

```bash
python3 ./progamer.py
```

Use a caixa **Ativar perfil de desempenho em jogos em tela cheia** para ligar ou desligar a seleção automática. Fechar a janela envia o ProGamer para a bandeja quando ela está disponível. Para concluir a sessão do aplicativo, use **Encerrar** na bandeja ou **Encerrar ProGamer** na janela. Abra o aplicativo a cada sessão do Plasma em que quiser usar a função. A preferência fica em `config.json` nesta pasta.

O detector reconhece classes de janela Steam no formato `steam_app_<ID>`. Se o jogo não for reconhecido, coloque esta opção de inicialização nas propriedades do jogo na Steam:

```text
PROGAMER_GAME=1 %command%
```

Em outro launcher, adicione a variável de ambiente `PROGAMER_GAME` com valor `1` à configuração daquele jogo. A marca precisa chegar ao processo dono da janela. Gamescope, wrappers ou sandboxes podem apresentar ao KWin a janela de outro processo; nesses casos, a detecção depende de qual processo abre a janela visível e quais variáveis ele herda. Use `powerprofilesctl get` a partir de outra sessão ou consulte `powerprofilesctl list-holds` em uma segunda sessão para verificar o comportamento sem tirar o foco do jogo.

São necessários Python 3 com PyQt6, KWin e power-profiles-daemon. Os três estão presentes nesta máquina. O app roda na sessão do usuário e usa um script temporariamente carregado pelo KWin e a API HoldProfile. Em caso de encerramento abrupto, o daemon libera o perfil com o fim da conexão D-Bus. O desktop e suas animações seguem configurados pelo Plasma.

## Auditoria de 22 de novembro de 2026

| Componente | Estado observado |
| --- | --- |
| Sistema gráfico | CachyOS, Plasma/KWin 6.8.3, Wayland |
| CPU | Intel Core i5-7500, 4 núcleos e 4 threads, até 3,8 GHz. Intel P-state ativo, turbo permitido e perfil inicial Equilibrado |
| Kernel | 7.3.5-2-cachyos iniciado, 6.18.60-3-cachyos-lts instalado. sched_ext estava desativado |
| Agendamento e energia | ananicy-cpp e power-profiles-daemon ativos. Feral GameMode ausente. O wrapper game-performance está instalado e solicita Desempenho durante a execução do comando |
| GPU | GeForce RTX 3060 Ti, 8 GiB. NVIDIA 620.73.04 reconhecida pelo Vulkan, DRM modesetting ligado, bibliotecas NVIDIA 32/64 bits na mesma versão e DKMS instalado nos dois kernels. A placa reportava P8 durante a coleta em repouso |
| Memória | Cerca de 16 GiB instalados e zram de 15,6 GiB. Uma coleta mostrou 2,2 GiB ocupados na zram, insuficiente para estabelecer pressão durante um jogo |
| Armazenamento | Raiz Btrfs em SSD SATA. Biblioteca Steam em outro SSD SATA, montado com NTFS3. HDD separado em Programas |

O estado inativo do Feral GameMode é compatível com a configuração encontrada. Nesta instalação, o ananicy-cpp já cuida de prioridades e o caminho recomendado pelo CachyOS é o perfil do daemon de energia. A diferença do ProGamer é vincular a solicitação do perfil à janela em tela cheia e em foco.

A versão instalada do NVIDIA já foi compilada pelo DKMS para os kernels locais. Uma compilação personalizada do módulo aberto ainda depende do firmware e das bibliotecas do driver da versão correspondente. A auditoria encontrou GPU e Vulkan operacionais. A decisão desta primeira versão foi aproveitar o controle de energia existente e deixar alterações de kernel, driver, prioridades, clocks e montagem para hipóteses que possam ser medidas.

## Como comparar com Windows

1. Escolha um jogo com benchmark interno ou um trecho fácil de repetir. Use os mesmos presets, resolução, limite de FPS, DLSS/FSR, VSync e geração de quadros nos dois sistemas. Registre se o Linux usa Proton e qual versão.
2. Aqueça o cache e faça pelo menos três passagens por configuração. Compare FPS médio, 1% low e percentil 99 do tempo de quadro. Registre uso de GPU, VRAM e uso por núcleo durante as passagens.
3. Compare primeiro Linux Equilibrado contra Linux com ProGamer. Se houver picos persistentes, compare o mesmo título na biblioteca NTFS e numa biblioteca Btrfs, com cache igualmente aquecido. Teste o kernel LTS em outra rodada, mudando uma variável por vez.
4. Compare o melhor resultado reproduzível do Linux com o Windows. Esta versão valida a troca de perfil, sem aferir FPS em um jogo ou paridade com Windows.

## Referências

- [Guia oficial de jogos do CachyOS](https://wiki.cachyos.org/configuration/gaming/)
- [API de scripts do KWin](https://develop.kde.org/docs/plasma/kwin/api/)
- [API de perfis de energia](https://upower.pages.freedesktop.org/power-profiles-daemon/gdbus-org.freedesktop.UPower.PowerProfiles.html)
- [Módulos abertos da NVIDIA](https://github.com/NVIDIA/open-gpu-kernel-modules)

## ProGamer 0.2.0 · aplicativo nativo

Abra o lançador `ProGamer.desktop` da pasta do projeto. O executável `progamer` é C++/Qt 6, e o `progamer.py` acima é a versão anterior. O executável local usa `progamerv2.ini` nesta pasta para as preferências.

A opção **Solicitar desempenho ao detectar um jogo** vem ligada. Por padrão, vale enquanto o processo ou a janela reconhecida existe, inclusive em modo janela ou minimizado. A opção **Somente em tela cheia e em foco** restaura o gatilho da primeira versão. Com **Manter na bandeja ao fechar a janela** ligado, Fechar mantém o monitor ativo na sessão. Com a opção desligada, Fechar encerra o monitor e libera seu perfil. A bandeja também permite encerrar explicitamente. Depois de entrar no Plasma, abra o app para monitorar a sessão.

**Cadastrar…** aceita o executável Linux real de um jogo. O cadastro detecta esse processo mesmo quando iniciado fora do app. **Iniciar jogo** abre o executável escolhido e marca seus processos com `PROGAMER_GAME=1`. Para Steam e Proton, o app combina classes de janela Steam com uma heurística de processo da biblioteca Steam. Quando necessário, use a opção de lançamento `PROGAMER_GAME=1 %command%` na Steam. Launchers e sandboxes que substituem ou encapsulam a janela podem exigir a marca. Aplicativos sem uma dessas identificações não entram automaticamente.

### O que o script anterior fazia

O Python carregava temporariamente o JavaScript `kwin.js` pelo D-Bus do KDE. O KWin enviava o PID, a classe e o estado de tela cheia da janela ativa quando o foco ou a tela cheia mudava. O Python conferia a classe Steam ou a marca no ambiente do processo. Quando os requisitos batiam, chamava `HoldProfile("performance")` no power-profiles-daemon e guardava o identificador da solicitação. Quando o jogo perdia foco ou saía da tela cheia, a solicitação era devolvida com `ReleaseProfile`. O perfil observado nesta máquina retornava a Equilibrado. O encerramento da conexão também libera o perfil. Isso aciona a política de energia de CPU implementada pelo daemon para o Intel P-state. Nenhum clock de GPU ou ajuste de kernel era escrito pelo script.

A versão nativa usa o mesmo mecanismo de energia. A melhoria funcional é detectar processos cadastrados ou marcados desde o início da execução, com uma busca a cada 1,5 segundo, e manter a solicitação com o jogo em janela ou minimizado. O KWin continua fornecendo eventos de janela. O ananicy-cpp mantém o seu papel no agendamento. Para medir o efeito isolado, deixe qualquer wrapper de perfil já aplicado ao mesmo jogo fora da rodada de comparação.

### Empacotamento

`build-package.sh` compila o executável e gera `progamer_0.2.0_amd64.deb` nesta pasta. O .deb instala o executável, o script de integração, o lançador e a documentação. Uma instalação Debian compatível grava preferências no diretório de configuração do usuário em `progamer/preferences.ini`. O pacote feito nesta máquina exige bibliotecas compatíveis com o Qt e a glibc usados na compilação, declarados no controle do pacote. Para distribuir a uma versão Debian/Ubuntu específica, recompile com as bibliotecas dessa versão. No CachyOS use o lançador e executável locais.
