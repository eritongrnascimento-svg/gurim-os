# Gurim Recovery — plano (10/12/2026, para aprovação)

Este app é **novo, escrito do zero** em Python + GTK3 com o visual motor-vidro. Do Timeshift não vem nenhuma
linha de código. O Nexus Boot (projeto do Ériton, GPLv3) entra como peça integrada.

## A ideia em uma frase
Uma **partição de recuperação isolada** no disco. Ela inicia pela BIOS/UEFI mesmo que o GRUB, a partição EFI
ou o próprio sistema estejam quebrados, e traz tudo o que é preciso para consertar o boot ou voltar o sistema.

## 1. A partição de recuperação (`GURIM-RECOVERY`)
- **Tamanho:** 2 GiB, em FAT32 e com o tipo de partição "EFI System". Por ser desse tipo, a placa-mãe
  enxerga e inicia a partição sozinha, como faz com o Nexus Boot hoje.
- **Nunca é montada** no uso normal (fora do `fstab`). Ela tem atributos GPT de "plataforma requerida" e
  "sem letra de unidade", para o Windows não mexer nela.
- **Conteúdo:**
  ```
  EFI/BOOT/BOOTX64.EFI            shim assinado (inicia com Secure Boot ligado)
  EFI/GurimRecovery/grubx64.efi   GRUB assinado, com o menu próprio da recuperação
  EFI/GurimRecovery/grub.cfg
  EFI/NexusBoot/nexus-efi.efi     seletor do Nexus Boot (opção no menu; só com Secure Boot desligado)
  EFI/NexusBoot/Backups/...       cópias dos arquivos EFI no formato que o Nexus já lê e restaura
  gurim/vmlinuz, gurim/initrd     kernel próprio da recuperação (cópia do kernel do sistema, ou baixado)
  gurim/recovery.squashfs         ambiente de recuperação (~600 MB: base mínima + GTK + o app)
  gurim/backup/                   cópia de segurança do boot (detalhes abaixo), com SHA-256 de tudo
  gurim/manifesto.json            versões, datas, discos e UUIDs, e o hash de cada arquivo
  ```
- **Entrada na placa-mãe:** "Gurim Recovery" é registrada com o `efibootmgr`, mas **não muda a ordem de boot**.
  Ela aparece no menu de boot da placa (F8/F11/F12). O caminho `EFI/BOOT/BOOTX64.EFI` serve de reserva: mesmo
  se a placa-mãe apagar as entradas, ela acha a partição sozinha.
- **No GRUB do sistema:** `/etc/grub.d/42_gurim-recovery` cria a entrada "Gurim Recovery", que encadeia o
  shim da partição pelo UUID.

## 2. O que a cópia de segurança do boot guarda
- A partição EFI inteira, arquivo por arquivo (`EFI/ubuntu`, `EFI/Microsoft`, `EFI/NexusBoot`...), com os
  hashes. Também vai para `EFI/NexusBoot/Backups` no formato do Nexus.
- A **tabela de partições** do disco do sistema (`sgdisk --backup`), com os UUIDs, os tipos e os tamanhos da
  partição EFI e da partição do sistema.
- As **entradas de boot da placa-mãe** (`efibootmgr -v`: ordem, caminhos e PARTUUIDs).
- `/etc/fstab`, `/etc/default/grub`, `/etc/default/grub.d/`, `/boot/grub/grub.cfg` e o tema do GRUB.
- O **kernel e o initrd** em uso e mais um anterior. Se faltar espaço, o app guarda só o atual. O kernel pode
  também ser **baixado** pela recuperação: o pacote `linux-image` do repositório oficial, conferido pela
  assinatura do APT.
- Ela é atualizada sozinha, por um gatilho do APT, quando muda o kernel, o GRUB, o shim ou a partição EFI. Há
  também o botão "Atualizar agora".

## 3. O ambiente de recuperação (o que aparece ao iniciar por ela)
Um Linux mínimo que liga direto no **Gurim Recovery em modo recuperação**, em tela cheia e sem login, com:
- **Diagnóstico automático:** ele confere se a partição EFI existe, se o GRUB e o shim estão nela, se as
  entradas da placa-mãe apontam para arquivos que existem, se o `fstab` está certo, se o sistema monta e se o
  kernel e o initrd existem.
- **Consertar tudo (um botão)**, com cada passo mostrado antes de ser feito:
  - partição EFI **apagada**: recria no mesmo lugar, pela tabela guardada (ou num espaço livre), formata,
    devolve os arquivos da cópia e acerta o `fstab` com o UUID novo;
  - partição EFI **existe mas está vazia ou danificada**: restaura os arquivos da cópia, conferindo os hashes;
  - GRUB quebrado: reinstala pelo `chroot` (`grub-install` e `update-grub`). Se nem isso der, usa o
    shim e o GRUB guardados;
  - entradas da placa-mãe sumidas: registra de novo "Gurim OS" e "Gurim Recovery", com a ordem guardada;
  - kernel ou initrd faltando: copia da partição de recuperação ou baixa, e roda o `update-initramfs`.
- **Voltar um ponto de restauração** (Btrfs: troca o subvolume `@` pelo snapshot escolhido; ext4: rsync).
- **Reinstalar o Gurim OS** mantendo o `/home`, quando houver uma ISO ou internet (fase 2, com o servidor de
  reparo).
- Mais: terminal, montar discos, copiar arquivos para um pendrive, ver o registro e abrir o seletor do
  Nexus Boot.

## 4. O app no sistema (Gurim Recovery)
Barra lateral com as seções:
1. **Visão geral:** estado da proteção (partição de recuperação OK/desatualizada/ausente, última cópia do
   boot, último ponto de restauração) e o botão "Testar a recuperação" (agenda um boot único nela).
> **Decisão do mantenedor, 21/12/2026:** quem cria, lista, restaura e apaga snapshots é o **Gurim Update**, não o
> Recovery. O item 2 abaixo vale como requisito para o Gurim Update.

2. **Pontos de restauração:** criar, apagar, comentar, comparar e restaurar. Tem agenda (diária, semanal,
   antes de atualizar, que se liga ao Gurim Update) e limite por quantidade e por espaço. A implementação é
   própria em Btrfs (snapshots somente leitura de `@` e, se quiser, `@home`) e rsync com hardlinks em ext4.
   Ela substitui o Timeshift.
3. **Partição de recuperação:** criar (assistente com prévia do disco), atualizar, verificar os hashes e
   remover. Para criar espaço: usa um espaço livre, ou **encolhe o Btrfs com o sistema ligado** (o Btrfs
   encolhe sem desmontar) e depois a partição.
4. **Boot:** cópia de segurança do boot, entradas da placa-mãe (junto com a aba Boot do Gurim Segurança, sem
   duplicar o código), e as entradas "Gurim Recovery" no GRUB e na placa.
5. **Nexus Boot:** instalar ou atualizar o seletor na partição de recuperação, e importar as cópias que o
   Nexus já tem.
6. **Configurações e registro.**

Na instalação (Calamares), a partição de recuperação vem marcada por padrão, com 2 GiB no fim do disco.

## 5. Ordem de trabalho
1. Biblioteca de disco e boot (`gurim_recovery_disco.py`): leitura de GPT, partição EFI, efibootmgr e
   manifesto. Testes com discos virtuais (imagens `.img` com loop, em `testes/recovery/`).
2. Cópia de segurança do boot e verificação de hashes, mais o gatilho do APT.
3. Criação da partição (em disco virtual primeiro) e a entrada no GRUB e na placa.
4. Ambiente de recuperação: geração do `recovery.squashfs` e do initrd (`tools/gerar-recovery.sh`, no build).
5. Modo recuperação do app (diagnóstico e consertos), testado na VM: apagar a partição EFI da VM e ver a
   recuperação refazer.
6. App no sistema: pontos de restauração (Btrfs/ext4), visão geral e configurações.
7. Calamares (partição na instalação), prévias, testes, e o script `no-meu-sistema`.

**Nada é gravado no seu disco antes de você aprovar a prévia.** Todos os testes que mexem em partição rodam
em disco virtual ou na VM.

## Decisões para você
- **Tamanho da partição:** 2 GiB (recomendado; cabe um kernel atual + um anterior e o ambiente) ou 1 GiB
  (só um kernel, ambiente menor, sem o GTK completo).
- **No seu PC:** o `sda` não tem espaço livre. Para criar a partição, o Btrfs do `sda2` encolhe em 2 GiB com
  o sistema ligado e a partição nova vai para o fim do disco. Isso vale só depois da prévia e do teste na VM.
- **Secure Boot:** no seu PC está desligado. A recuperação usa shim e kernel assinados para funcionar também
  com ele ligado. O seletor do Nexus Boot (ainda sem assinatura) aparece como opção só quando o Secure Boot
  está desligado.
