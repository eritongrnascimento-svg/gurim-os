# Scripts de compilação da ISO

Este repositório publica `build.sh`, `construir-iso.sh`, os hooks e os arquivos de integração usados para montar a ISO. A publicação permite revisar as alterações do sistema e acompanhar o processo de build.

## Limites desta publicação

Os scripts não tornam a ISO 0.5.5 integralmente reproduzível por si só. A compilação depende de uma ISO base, pacotes de entrada, fontes de projetos mantidos em repositórios próprios e dependências dos repositórios Ubuntu/Mint/KDE. `dist/`, `pacotes-prontos/`, `pacotes-compilados/` e `terceiros/` são entradas ou saídas locais e não são versionados aqui. Os pacotes precisam ser obtidos e validados pelas instruções de seus repositórios antes de uma build.

Fontes mantidas separadamente:

- [Gurim Shell / Ilha](https://github.com/eritongrnascimento-svg/gurim-shell)
- [GPU-PRO](https://github.com/eritongrnascimento-svg/GPU-PRO)
- [repositório APT Gurim](https://github.com/eritongrnascimento-svg/gurim-apt)

Para produzir uma build, use checkouts previamente revisados dessas fontes e defina `ILHA_SRC` e `GPU_PRO_SRC`. Registre os commits usados junto ao artefato da build. Esta documentação não afirma que uma versão do código corresponde a um pacote binário específico sem uma comparação de hashes e manifests.

## Execução

Use um ambiente descartável amd64 com Ubuntu/Mint compatível, espaço livre suficiente e rootfs em um sistema de arquivos Linux. O script requer privilégios de root para montar o chroot e usar ferramentas de imagem. `TRABALHO` deve apontar para uma pasta dedicada; as subpastas `iso`, `rootfs` e `original` são removidas ao iniciar a etapa `extrair`.

Exemplo, adaptando os caminhos às entradas verificadas:

```sh
sudo env \
  ISO_BASE=/caminho/para/iso-base-amd64.iso \
  ILHA_SRC=/caminho/para/ilha-gurim \
  GPU_PRO_SRC=/caminho/para/GPU-PRO \
  TRABALHO=/var/lib/gurim-build \
  SAIDA="$PWD/dist" \
  bash construir-iso.sh
```

`build.sh` também aceita as etapas `extrair`, `chroot`, `empacotar` e `iso`, nessa ordem. `SO_HOOKS` restringe os hooks para builds incrementais; use-o apenas quando a ISO base já tiver as etapas anteriores aplicadas. `tools/verificar-scripts.sh` verifica os scripts do projeto antes da build.

## Verificação de releases

Cada ISO publicada precisa ter SHA-256 e assinatura verificáveis com a chave pública de versões publicada no site. A comparação com fontes deve registrar a versão da ISO base, os commits externos e os hashes dos pacotes usados. A assinatura da ISO comprova a origem do artefato; não substitui uma build reproduzível.
