# Gurim Effects 0.1 · primeira versão de teste

Execute `./gurim-effects` nesta pasta. O atalho gurim-audio abre o mesmo programa. O aplicativo restaura o último estado dos efeitos quando os dispositivos do perfil estiverem disponíveis. Na primeira execução, ele começa desligado.

## Primeiro uso

1. Na aba Microfone, escolha um perfil de voz. Comece com Natural, sem IA. O botão 60 Hz tira o zumbido da rede elétrica e os múltiplos dele até 4 kHz. Ele aprende o zumbido nas pausas da fala.
2. Ajuste a Saída do sistema. A resolução de 31 bandas fica no modo Avançado. Ao alternar a resolução, cada nova banda recebe o valor da frequência anterior mais próxima. Os presets de fábrica retornam a 10 bandas.
3. Em Dispositivos, confira o microfone e a saída física. Ativar efeitos define apenas o microfone tratado como padrão temporário. O equalizador e o Loudness entram no dispositivo estéreo físico pelo DSP interno do PipeWire. Desligar restaura a entrada anterior e retira o DSP da saída.
4. O Volume global do microfone controla o nível final da entrada tratada. Em Ajustes, abra Volume e rotas por aplicativo para reduzir o percentual do volume global recebido por um programa. Use Usar global para removê-la. A opção Sempre direto ignora a cadeia. O monitor da Ilha e capturas de monitor da saída não entram no roteamento global.
5. Reaplicar recria os dispositivos e pode interromper o som brevemente. Confira o roteamento depois. Desligar encerra os filtros, a escuta e a medição. Para ouvir a própria voz, use fones e volume baixo.
6. Ajustes permite importar e exportar perfis JSON. O último perfil solicitado na ativação fica em ~/.config/gurim-effects. O modo simples oculta opções avançadas sem anulá-las. O início automático é optativo e restaura o último estado dos efeitos. A bandeja depende de suporte a Gtk.StatusIcon.

## Requisitos

Linux x86-64, GTK 3, Python 3 com gi, PipeWire, WirePlumber, pipewire-pulse, pactl, parec e pw-loopback. A versão vem com o cliente nativo gurim-pipewire e a biblioteca libgurim.so. Para recompilar, use `make -B` com GCC ou Clang, pkg-config e os cabeçalhos do PipeWire. A opção padrão pede blocos de 256 amostras e tenta usar prioridade de tempo real. O PipeWire negocia o tamanho efetivo. O menu usa gurim_aparencia quando disponível.

RNNoise e DeepFilterNet são plugins LADSPA opcionais independentes (librnnoise.so da Xiph e libdeep_filter_ladspa.so do DeepFilterNet). DeepFilterNet v0.5.6 para Linux x86-64 está instalado na subpasta ladspa desta cópia. O programa procura primeiro nessa subpasta e depois em LADSPA_PATH e nos diretórios padrão. RNNoise 0.2 também está instalado nesta cópia. No modo combinado o DeepFilterNet limpa e o RNNoise só decide se há voz, fechando o microfone nas pausas. O processamento não corrige saturação na entrada física. Sem IA funciona sem esses plugins. O cancelamento de eco experimental anterior fica desativado neste modo para manter uma única entrada Gurim.

## Limites

O Monitor mostra CPU do cliente, bloco solicitado, pico e nove frequências do sinal selecionado. O bloco não mede a latência de ponta a ponta. Não há contador de perdas de áudio ou de interrupções. A ampliação estéreo é uma matriz lateral, sem simulação surround. O ganho automático aproxima os níveis, sem alvo LUFS. A dinâmica é independente por canal. O limitador suaviza picos de amostra, sem medição true peak. As regras escolhem a rota e não criam cadeias simultâneas com presets distintos por aplicativo. A mudança de dispositivo exige atualização manual. Escuta, Inicialização e roteamento em hardware real ainda precisam de validação.

## Verificação

`python3 -B teste_dsp.py` exige FFmpeg com LADSPA e usa apenas amostras sintéticas. teste_visual.py exige uma tela GTK privada, Pycairo e um diretório temporário fornecido como argumento. teste_cliente.py é destinado exclusivamente a um servidor PipeWire de laboratório sem drivers. motor.py e testar.py são experiências anteriores e não fazem parte da cadeia ao vivo. O formato PipeWire exportado contém caminhos absolutos locais.

Referências de método e plugins opcionais: https://github.com/wwmm/easyeffects, https://github.com/werman/noise-suppression-for-voice e https://github.com/Rikorose/DeepFilterNet/tree/main/ladspa

Em Dispositivos, ajuste o Volume do microfone físico e clique em Fixar volume. Enquanto o Gurim Effects estiver aberto, ele reaplica o nível do dispositivo se outro cliente o mudar. Liberar encerra a trava desse dispositivo. O Volume global do microfone continua controlando a saída tratada, e os ajustes por aplicativo não alteram a entrada física.

O adaptador RNNoise nativo usa a biblioteca oficial librnnoise.so em quadros de 480 amostras a 48 kHz, sem corte por limiar de voz. O corta-zumbido de 50/60 Hz atua antes do RNNoise e do DeepFilterNet. Com o DeepFilterNet, o ruído constante é medido nas pausas e reduzido antes da IA, o que acrescenta 21 ms de atraso.

Na aba Saída do sistema, Loudness parte de uma curva plana e aplica compensação de graves e presença em escuta baixa. O compressor estéreo mantém o equilíbrio entre os canais em níveis altos. O botão guarda os ajustes manuais do equalizador para quando o modo for desligado. Se os efeitos estiverem ativos, clique em Reaplicar ao entrar ou sair do modo.

## Saída padrão do sistema

Escolher uma saída em Dispositivos define o dispositivo padrão do PipeWire, mesmo com os efeitos desligados. A lista acompanha a saída do sistema ao ser atualizada. Se os efeitos estiverem ativos, o processamento sai do dispositivo anterior e passa para a nova saída física. O microfone permanece ativo. A escuta local da própria voz é pausada ao mudar de saída.

Na aba Dispositivos, a opção Auto-Mute aparece habilitada quando a saída selecionada pertence a uma placa ALSA e ela oferece o controle Auto-Mute Mode. Desmarque para manter a saída traseira ativa com fones conectados. O programa usa amixer, do pacote alsa-utils. A leitura do estado não escreve no mixer.

O DeepFilterNet recebe o sinal original da cadeia, sem limite de atenuação. O RNNoise ouve em paralelo e não altera o som: sem voz por 2,5 s o DeepFilterNet para de calcular, e volta no primeiro sinal de fala. Sem nenhum programa gravando, o consumo é zero. Nenhum dos modos identifica quem fala.

Em Ajustes, Manter na bandeja usa o serviço de bandeja do Plasma. Ao fechar a janela, o app permanece aberto se a bandeja estiver disponível. Clique no ícone para mostrar a janela e use Encerrar Gurim Effects para sair.

Iniciar com a sessão usa uma entrada de inicialização automática do KDE. Ela entra em vigor no próximo login: o app abre só com o ícone na bandeja, sem a janela (clique no ícone para mostrar). Se não houver bandeja em 45 segundos, a janela aparece. Se o último estado estava ativo, o aplicativo espera pelos dispositivos do perfil antes de restaurar os efeitos. Abrir o lançador outra vez traz a instância já em execução para a frente.

O Noise Gate fica na aba Microfone e também funciona com Sem IA. Ele reduz o nível nas pausas e usa histerese, retenção e 4 ms de antecipação para preservar o início das palavras. O modo Avançado oferece limiar e redução. O perfil Voz limpa combina o Gate, o corta-zumbido, o de-esser e o DeepFilterNet quando o plugin está disponível.

O perfil Chiado mínimo usa o modo combinado com o pós-filtro do DeepFilterNet e o compressor, sem corta-zumbido, de-esser nem realce de agudos.
