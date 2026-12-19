<p align="center">
  <img src="docs/logo.svg" width="112" alt="Logo do Gurim OS">
</p>

<h1 align="center">Gurim OS</h1>

<p align="center">
  Distribuição Linux em português, sobre <b>Linux Mint 27 / Ubuntu 26.04</b> com <b>KDE Plasma 6.6</b> (Wayland),<br>
  feita para jogos, criação de conteúdo e placas <b>NVIDIA</b>.
</p>

<p align="center">
  <b>Versão atual: Release BR 0.5.5</b> (dezembro de 2026) ·
  <a href="#download">Download</a> ·
  <a href="docs/GALERIA.md">Galeria</a> ·
  <a href="docs/INSTALAR.md">Instalar</a> ·
  <a href="https://github.com/eritongrnascimento-svg/gurim-apt">Repositório de apps</a> ·
  <a href="CHANGELOG.md">Novidades</a>
</p>

![Área de trabalho do Gurim OS](galeria/01-area-de-trabalho.webp)

> **Release BR 0.5.5:** build corrigida do Gurim OS, baseada na Release BR 0.5.4. Antes de instalar ou atualizar, faça backup dos seus
> arquivos.

## Destaques

- **KDE Plasma 6.6**, com sessão Wayland por padrão (X11 disponível).
- **Visual Gurim**: barra no topo e Dock em vidro, temas escuro e claro com troca automática dia/noite e três
  acabamentos (vidro, fosco e opaco). Inclui cursor próprio e o tema de ícones opcional *Gurim Ícones*.
- **Layouts**: Gurim Mac (barra no topo + Dock), Gurim Mac com Plank (X11) e Gurim 11. Ao voltar a um layout,
  o sistema oferece restaurar os seus ajustes.
- **NVIDIA sem tela preta**: o driver aberto, com módulos assinados (Secure Boot), vem dentro da ISO. O
  instalador o instala sem internet nas placas Turing ou mais novas.
- **Gurim Update**: um só lugar para as atualizações do sistema, do Plasma, dos Flatpaks e dos apps do Gurim.
  Cada grupo mostra o risco; kernel, NVIDIA e Plasma vêm desmarcados, e dá para simular antes de instalar.
- **Instalador Calamares** com Btrfs e compressão zstd.
- **Multimídia completa**: codecs de áudio, vídeo e imagem (HEIF, AVIF), Haruna como player de vídeo e Easy
  Effects e JamesDSP já na ISO.

## Apps do Gurim

| | |
|---|---|
| ![Gurim Store](galeria/05-loja.webp) **Gurim Store**: loja de apps (Flatpak e APT) | ![Gurim Update](galeria/06-gurim-update.webp) **Gurim Update**: atualizações com o risco de cada uma |
| ![Gurim Player](galeria/07-gurim-player.webp) **Gurim Player**: música, playlists e rádios, com letras e equalizador | ![Gurim Jogos](galeria/08-gurim-jogos.webp) **Gurim Jogos**: modo jogo, núcleos da CPU e placa de vídeo |
| ![Gurim Segurança](galeria/09-gurim-seguranca.webp) **Gurim Segurança**: firewall, saúde dos discos e temperaturas | ![Boas-vindas](galeria/04-boas-vindas.webp) **Boas-vindas**: navegador, apps, jogos e aparência |

Também vêm o **Gurim Teclado** (luz do teclado e atalhos de jogo), o configurador de layouts, `gurim-tema`,
`gurim-gpu` e os apps GPU-PRO e Nexus Boot. Mais imagens na [galeria](docs/GALERIA.md).

## Download

A ISO e as somas ficam na página oficial: **<https://gurimos.cloud/downloads/>** (a ISO tem mais de 2 GB, o
limite do GitHub, por isso não fica aqui). As versões antigas estão em [`releases.json`](releases.json).

Confira a ISO antes de gravar. O checksum assinado e a assinatura da ISO 0.5.5 são publicados junto aos arquivos no servidor oficial. A chave pública também está disponível no [site do Gurim OS](https://gurimos.cloud/assets/chave-versoes.asc):

```bash
base=https://dl.gurimos.cloud/gurim/versoes/0.5.5
curl -fsSLO "$base/gurim-os-0.5.5-amd64.iso"
curl -fsSLO "$base/SHA256SUMS-0.5.5"
curl -fsSLO "$base/SHA256SUMS-0.5.5.asc"
curl -fsSLO https://gurimos.cloud/assets/chave-versoes.asc
gpg --import chave-versoes.asc
gpg --verify SHA256SUMS-0.5.5.asc SHA256SUMS-0.5.5
# O manifesto assinado preserva o caminho da máquina de build; valide pelo nome local do arquivo.
sed 's#  .*#  gurim-os-0.5.5-amd64.iso#' SHA256SUMS-0.5.5 | sha256sum -c -
```

A impressão digital da chave tem que ser `BEDC89D70A28B88968CE73AA39DDA0BDBBB64621`, a assinatura tem que ser válida e a
última linha tem que terminar em `OK`. O aviso de que a chave não é certificada é normal.

Como gravar no pendrive, instalar e o que fazer depois: [docs/INSTALAR.md](docs/INSTALAR.md).

## Repositório de apps

Depois de instalar, adicione o [repositório APT do Gurim OS](https://github.com/eritongrnascimento-svg/gurim-apt)
para os apps do Gurim receberem atualizações pelo Gurim Update:

```bash
curl -fsSL https://eritongrnascimento-svg.github.io/gurim-apt/instalar.sh | sudo bash
```

## Requisitos

- PC 64 bits (amd64), UEFI recomendado (BIOS também funciona).
- Pendrive de 8 GB ou mais para gravar a ISO.
- Placa NVIDIA, AMD ou Intel. O vidro com desfoque precisa de aceleração 3D; sem ela, o sistema usa o
  acabamento sem desfoque sozinho.

## Segurança

Achou uma falha? Avise em particular: veja [SECURITY.md](SECURITY.md).

Os scripts de build da ISO e os limites das entradas necessárias estão documentados em [Compilação da ISO](docs/COMPILACAO-ISO.md).

## Licença e créditos

O código do Gurim OS é distribuído sob a **GPL-3.0** ([LICENSE](LICENSE)). O sistema usa o Linux Mint, o Ubuntu, o
KDE e vários projetos livres, listados com as licenças em [docs/CREDITOS.md](docs/CREDITOS.md). Linux Mint é marca
do projeto Linux Mint; o Gurim OS não é afiliado a ele.
