# Histórico de versões

## Patch da Release BR 0.5.5 — dezembro de 2026

Chega pelo Gurim Update, sem ISO nova e sem remover programas nem configurações.

- Gurim Update 1.6.0: diagnóstico e reparo de atualizações que falham, resumo antes de instalar e snapshots do sistema em Btrfs e EXT4.
- `gurim-comum` 1.0.0 (novo): aparência dos aplicativos, Layout e Informações do sistema passam a ser atualizados pelo APT.
- Gurim Ícones 1.0.3: setas e botões legíveis nos temas claro e escuro.
- Agenda 1.1.0 com Google Agenda, só para leitura.
- Captura 1.0.10, Effects 0.2.4, Gurim GPU 1.0.0+gurim4 e Ilha 0.3.0~gurim8.
- Bloco 0.2.5, Calculadora 1.2.2, Certificados 1.0.2, Emojis 1.0.4, Fotos 1.1.4, Leitor 1.0.1, Pendrive 1.0.1 e Player 1.1.2.

## Release BR 0.5.5 — 19 de dezembro de 2026

- Build corrigida baseada na 0.5.4 e com Gurim Update 1.5.5. O manifesto da ISO confirma `gurim-update 1.5.5`, `gurim-effects 0.2.1-1` e `gurim-recovery 0.3.3`.
- ISO `gurim-os-0.5.5-amd64.iso`, 4.785.416.192 bytes; SHA-256 `c37eb74281f0bb48d70bf8e69048c2719a604198c335f5fd3a17490d2eb02c60`.
- A assinatura do manifesto SHA-256 e a assinatura da ISO foram verificadas com a chave de versões do Gurim OS, fingerprint `BEDC89D70A28B88968CE73AA39DDA0BDBBB64621`.
- Gurim Store 0.7.9: corrige a atualização das capturas de tela do catálogo e atualiza os detalhes já abertos. Código-fonte e histórico em [gurim-store](https://github.com/eritongrnascimento-svg/gurim-store).
- Download e arquivos de verificação: <https://dl.gurimos.cloud/gurim/versoes/0.5.5/>. O site oficial publica os links e a chave pública de verificação.

## Release BR 0.5.4 — 18 de dezembro de 2026

- Primeira versão classificada como estável.
- Oferecida também pelo Gurim Update, a partir de um índice assinado, sem baixar a ISO à mão.
- A soma SHA-256 da ISO passa a ser assinada.
- O Gurim Update e a Gurim Store recebem atualizações pelo repositório APT assinado.

As versões entre a 0.3.1-alfa e a 0.5.4 não foram registradas aqui.

## 0.3.1-alfa — dezembro de 2026

Feita sobre a 0.3-alfa.

- **Gurim Update reescrito**: passa a ser o único lugar de atualizações (sistema, Flatpak e apps do Gurim).
  Separa as atualizações em grupos com risco: Kernel, NVIDIA e Plasma vêm desmarcados. Tem os botões
  "Simular" e "Simular este grupo", avisa se uma dependência puxar um item desmarcado e nunca remove pacotes.
  A verificação diária só notifica. O Gerenciador de atualizações do Mint saiu do menu e do login.
- **Tema de ícones Gurim Ícones** (escuro e claro), opcional: ícones de apps em vidro com símbolos vetoriais e
  PNG de 16 a 256 px. As pastas acompanham a cor de destaque do Plasma.
- **Gurim Store 0.6.4**: sugestões na busca, atualizações com conferência no fim e log em tempo real. No Gurim, a
  aba Atualizações abre o Gurim Update.
- **Apps do Gurim** opacos em azul-marinho por padrão, com o menu "Aparência da janela" (cores do Gurim ou do
  Plasma, barra do app ou do KWin).
- **Painel**: botão Multitarefas e widgets em modo suspenso. O botão do menu no Dock tem o tamanho dos ícones.
- **Layouts**: ao trocar de layout, os ajustes do anterior ficam guardados e podem ser restaurados ao voltar.
- **Instalador**: correção do Secure Boot (MOK) e entrada "Gurim OS" no firmware UEFI.
- **Áudio**: PipeWire fixo em 48 kHz, sem estalos em jogos pelo Proton.
- **Visual**: o Dolphin ganhou ícone próprio; os ícones simbólicos acompanham o tema; saiu o brilho branco atrás
  dos números do monitor do painel; a borda do vidro ficou sem artefatos.

## 0.3-alfa — dezembro de 2026

- Apps novos: Gurim Player, Gurim Segurança, Gurim Teclado, Gurim Jogos e `gurim-gpu`.
- Haruna como player de vídeo, com todos os codecs de multimídia e imagem.
- O driver NVIDIA aberto (módulos assinados) vem no pool da ISO e é instalado pelo Calamares sem internet.
- Instalador Calamares com Btrfs e compressão.
- Cursor Gurim, papéis de parede claros para o tema claro e Dock com folga da borda.
- Acabamentos vidro, fosco e opaco (`gurim-tema`). O OBS não pisca mais na NVIDIA.
- Build mais seguro: nunca remove o desktop, não trava no apt e parte da ISO anterior.

## 0.2-alfa — dezembro de 2026

- A interface passou do Cinnamon para o **KDE Plasma 6.6**, com sessão Wayland por padrão e SDDM.
- Temas globais Gurim Escuro e Claro (derivados do MacTahoe-kde) com troca automática dia/noite e Kvantum Gurim.
- Desfoque Better Blur DX no KWin e menu Andromeda Launcher.
- Layouts Gurim Mac, Gurim Mac com Plank e Gurim 11 (`gurim-layout`).
- Spectacle com OCR (português e inglês) e Dolphin com menus de edição de imagem, vídeo e áudio.

## 0.1-alfa — dezembro de 2026

- Primeira versão, com Cinnamon. Identidade própria: GRUB, Plymouth, tela de login e "Sobre", sem a marca do Mint.
- Barra no topo e Dock (Plank), fontes Inter e JetBrains Mono.
- Dolphin, Konsole, Okular, Gwenview e Kate no lugar dos apps do Mint.
- Apps: GPU-PRO, ProGamer, Nexus Boot, Gurim Store e GurimDeb. As boas-vindas instalam navegador, escritório,
  jogos e mídia de uma vez.
