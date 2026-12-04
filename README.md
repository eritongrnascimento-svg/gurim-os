<p align="center">
  <img src="docs/logo.svg" width="112" alt="Logo do Gurim OS">
</p>

<h1 align="center">Gurim OS</h1>

<p align="center">
  Distribuição Linux em português, sobre <b>Linux Mint 27 / Ubuntu 26.04</b> com <b>KDE Plasma 6.6</b> (Wayland),<br>
  feita para jogos, criação de conteúdo e placas <b>NVIDIA</b>.
</p>

<p align="center">
  <b>Versão atual: 0.3.1-alfa</b> (dezembro de 2026) ·
  <a href="#download">Download</a> ·
  <a href="docs/GALERIA.md">Galeria</a> ·
  <a href="docs/INSTALAR.md">Instalar</a> ·
  <a href="https://github.com/eritongrnascimento-svg/gurim-apt">Repositório de apps</a> ·
  <a href="CHANGELOG.md">Novidades</a>
</p>

![Área de trabalho do Gurim OS](galeria/01-area-de-trabalho.webp)

> **Alfa:** use em máquina de teste ou com backup dos seus arquivos.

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

| Versão | Arquivo | Tamanho | SHA-256 |
|---|---|---|---|
| 0.3.1-alfa | [**gurim-os-0.3.1-alfa-amd64.iso**](https://drive.google.com/file/d/1fII6Zk9kmlF5y_mzAWXYGyGSsB2siQW3/view?usp=sharing) · [.sha256](https://drive.google.com/file/d/1E-KjBMr3m7K_6fwhx-ydKlwwOqiesS4i/view?usp=sharing) | 4,0 GB | `92626e8e3c74948a3ce7ed6eb1f20f3bee3d23b22457cc219df3e480ffe55975` |

A ISO fica no Google Drive, porque tem 4 GB e o GitHub aceita no máximo 2 GB por arquivo. Por ser grande, o Drive
avisa que não consegue verificar vírus antes de baixar: é normal; clique em "Fazer o download assim mesmo" e confira o
SHA-256 depois. Os links de cada versão também estão em [`releases.json`](releases.json). Para conferir a ISO baixada:

```bash
sha256sum -c gurim-os-0.3.1-alfa-amd64.iso.sha256
```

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

## Licença e créditos

O código do Gurim OS é distribuído sob a **GPL-3.0** ([LICENSE](LICENSE)). O sistema usa o Linux Mint, o Ubuntu, o
KDE e vários projetos livres, listados com as licenças em [docs/CREDITOS.md](docs/CREDITOS.md). Linux Mint é marca
do projeto Linux Mint; o Gurim OS não é afiliado a ele.
