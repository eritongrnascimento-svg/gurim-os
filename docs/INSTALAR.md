# Instalar o Gurim OS

## 1. Baixar e conferir

Baixe a ISO e o arquivo `.sha256` (links no [README](../README.md#download); o Drive avisa que não verifica vírus em
arquivos grandes, é normal) e confira:

```bash
sha256sum -c gurim-os-0.3.1-alfa-amd64.iso.sha256
```

Tem que aparecer `OK`. Se não aparecer, baixe de novo.

## 2. Gravar no pendrive

Use um pendrive de 8 GB ou mais, com o **balenaEtcher**, o **Rufus** (modo DD), o **Ventoy** ou o `dd`.

> **Ventoy:** o sistema live lê a ISO direto do pendrive. Gravar arquivos nesse mesmo pendrive enquanto o live
> está aberto pode travar a sessão. Para copiar arquivos, use outro pendrive ou disco.

## 3. Iniciar e instalar

1. Inicie o computador pelo pendrive (UEFI é o recomendado; o Secure Boot pode ficar ligado).
2. O sistema live abre direto na área de trabalho. Teste à vontade: nada é gravado no disco.
3. Clique em **Instalar** nas boas-vindas, ou abra **Sistema de Instalação** no menu. O instalador é o Calamares. O instalador sugere **Btrfs** com compressão. Com Btrfs, a
   atualização para versões novas pode ser desfeita.
4. Com placa **NVIDIA** Turing ou mais nova (GTX 16xx, RTX 20xx em diante), o driver é instalado junto, sem
   internet. Placas mais antigas recebem o driver depois, pelo `gurim-gpu`, com internet.

## 4. Depois de instalar

### Repositório de apps do Gurim

Os apps do Gurim recebem atualizações pelo [repositório APT do Gurim OS](https://github.com/eritongrnascimento-svg/gurim-apt).
Para adicioná-lo:

```bash
curl -fsSL https://eritongrnascimento-svg.github.io/gurim-apt/instalar.sh | sudo bash
```

O passo a passo, sem script, está no README do repositório.

### Atualizações

Abra o **Gurim Update**. Ele mostra as atualizações do sistema, do Plasma, dos Flatpaks e dos apps do Gurim,
cada grupo com o seu risco. Kernel, NVIDIA e Plasma vêm desmarcados: atualize esses grupos quando tiver tempo
de reiniciar e testar. O botão **Simular** mostra o que mudaria sem instalar nada.

### Aparência

- **Boas-vindas**: navegador, apps, jogos e aparência.
- `gurim-tema escuro|claro|automatico` para o tema, e `gurim-tema vidro|fosco|opaco` para o acabamento.
- **Layout da área de trabalho**: Gurim Mac, Gurim Mac com Plank (sessão X11) ou Gurim 11.
- **Configurações > Ícones**: "Gurim Ícones" para os ícones em vidro.

## Problemas conhecidos (alfa)

- Com o OBS aberto, o desfoque das janelas é desligado de propósito, para a captura não piscar na NVIDIA.
- Live pelo Ventoy: veja o aviso no passo 2.
