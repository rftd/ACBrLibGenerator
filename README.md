# ACBrLibGenerator

Automação para compilar **ACBrLibs**, **ACBrMonitor** e gerar os instaladores Windows do Monitor. Utiliza PascalInstall e ACBrInstall para preparar o ambiente, Docker para os builds Linux e um runner Windows com Inno Setup.

## Escopo inicial

| Perfil | Saídas |
|---|---|
| `linux64` | Bibliotecas x86-64 ST/MT (`.so`); Monitor somente no perfil Windows |
| `windows` | Bibliotecas x86/x64, Cdecl/StdCall, ST/MT (`.dll`), Monitor e instaladores x86/x64 |

Os projetos e modos são lidos dos arquivos `.lpi`. A seleção `all` inclui somente as 19 bibliotecas ativas de [config/release-libraries.json](config/release-libraries.json), extraídas dos projetos `.lpi` do FinalBuilder original, e informa as demais como ignoradas; uma seleção explícita incompatível retorna erro. Demos e projetos ConsoleMT separados não fazem parte desta primeira versão. BPe, ConsultaCPF e DIS estão desativados no FinalBuilder original e ficam registrados como tal na configuração. GAV, LCB e outros projetos fora dessa lista não são compilados nem publicados, inclusive quando solicitados explicitamente. O empacotamento exige um pacote para cada uma das 19 bibliotecas ativas.

Cada execução cria uma pasta própria com binários, ZIPs, `build.log`, `manifest.json` e `SHA256SUMS`. O manifesto registra comandos, revisão SVN, arquivos gerados e falhas. O processo não executa `svn revert`, commits ou publicação Git.

## Configuração

- [config/toolchain.json](config/toolchain.json): commit dos instaladores, versões FPC/Lazarus, revisão SVN ACBr, cross-compilers e Inno Setup com SHA256.
- [config/mirror.json](config/mirror.json): origem SVN, branch `svn/trunk` e primeira revisão importada.
- [config/sources.lock.json](config/sources.lock.json): seleção opcional de SHA Git e revisão SVN para uso avançado via CLI. Os workflows fixam os fontes automaticamente por execução.
- [config/builds.json](config/builds.json): bibliotecas, modos, Monitor e instaladores por perfil.

A imagem inicial usa FPC 3.2.2, Lazarus 4.6 e revisão ACBr 48919 como base de preparação. Nos builds do CI, os fontes são substituídos pelo commit Git selecionado do mirror em `/opt/acbr`; os pacotes são registrados e recompilados antes dos produtos. Atualizar os fontes não exige reconstruir o toolchain. Alterações no FPC/Lazarus ou cross-compilers exigem uma nova imagem.

A imagem usa as CLIs dos instaladores. Quando `--build-only` estiver disponível, dispensa adicionar OPM/designer e componentes à IDE; versões anteriores também configuram a IDE. Os compiladores são verificados com um programa de teste, incluindo cada alvo cross configurado.

O PascalInstall prepara o ambiente nativo. Os compiladores cross são construídos pelo `fpclazup` a partir desses mesmos fontes, sem repetir as opções de download que ele rejeita no modo cross. A sequência `FPCCleanOnly,FPCBuildOnly,LazarusBuildOnly` inicializa a detecção das ferramentas cross antes de compilar. Qualquer falha interrompe a preparação antes de compilar os produtos.

## Uso local

Requer Python 3.11 ou posterior e um ambiente Lazarus/ACBr preparado. Nesta versão, a pasta de saída não pode conter espaços; a pasta dos fontes pode.

```bash
# Inspecionar projetos e modos
python3 scripts/acbrbuild.py inspect --sources /caminho/ACBr

# Conferir comandos sem compilar nem gravar arquivos
python3 scripts/acbrbuild.py plan --sources /caminho/ACBr \
  --environment /caminho/lazarus_dev --libraries ACBrLibCEP --no-monitor

# Compilar a biblioteca nos modos ST e MT do perfil Linux
python3 scripts/acbrbuild.py build --sources /caminho/ACBr \
  --environment /caminho/lazarus_dev --libraries ACBrLibCEP --no-monitor --output dist
```

Para compilar apenas o Monitor, use `--libraries "" --monitor`. `--lib-modes` e `--monitor-modes` substituem a seleção do perfil; `--incremental` desativa o `-B`. Consulte `--help` para caminhos personalizados de `lazbuild`, configuração Lazarus e Inno Setup.

No Windows, após preparar o ambiente:

```powershell
python scripts/acbrbuild.py build --profile windows --sources C:/acbr-src `
  --environment C:/acbr-env --libraries "" --monitor --installer `
  --iscc 'C:/Program Files (x86)/Inno Setup 6/ISCC.exe' --output dist
```

O instalador usa uma cópia do `.iss` oficial, adaptada para a arquitetura e o binário recém-compilado. Os arquivos originais são preservados. DLLs, schemas e demais arquivos do instalador vêm dos fontes ACBr; arquivos ausentes interrompem a geração.

## Docker

```bash
python3 scripts/docker_build.py --tag acbrlibgenerator:local
mkdir -p dist
docker run --rm --mount "type=bind,src=$PWD/dist,dst=/artifacts" \
  acbrlibgenerator:local build --profile linux64 --output /artifacts
```

O bind mount exige que a pasta exista no host do daemon Docker. Em Rancher Desktop/WSL ou daemons remotos, ajuste o compartilhamento de pastas ou use `docker cp` para transferir os resultados.

A construção inicial instala FPC/Lazarus e compila as dependências ACBr. É a etapa mais demorada; os builds seguintes reutilizam esse ambiente. Para verificar apenas os executáveis de preparação, use `--target base` no script de construção.

O ambiente contém os fontes ACBr na revisão configurada e as dependências resolvidas pelo catálogo OPM. O bootstrap do `fpclazup` e o catálogo OPM ainda são consultados pelos instaladores: fixar versões não torna duas reconstruções da imagem necessariamente idênticas. Para repetir um ambiente publicado, use a referência **por digest** da imagem, registrada pelo workflow.

## Mirror SVN e builds manuais

A branch `main` contém a automação. A branch `svn/trunk` recebe os commits do ACBr via `git svn`, preservando autor, mensagem e `git-svn-id`. O fluxo é unidirecional: não faz `dcommit`, merge com `main` nem push forçado.

A importação começa na revisão **48919**, configurável antes da primeira execução. O histórico anterior não é importado. A primeira sincronização pode demorar; as seguintes são incrementais. O cache de metadados é reutilizado, mas pode ser reconstruído a partir da branch publicada. Arquivos de 100 MiB ou mais interrompem a publicação com uma mensagem explícita; o script não os remove silenciosamente do histórico.

Para sincronizar localmente, instale `git-svn` e Subversion:

```bash
python3 scripts/sync_mirror.py --repository https://github.com/rftd/ACBrLibGenerator.git
# Após conferir o estado, publique somente a branch do mirror:
python3 scripts/sync_mirror.py --repository https://github.com/rftd/ACBrLibGenerator.git --push
```

No GitHub, **Sincronizar SVN** executa somente por acionamento manual. Consulta automaticamente a revisão mais recente do SVN. O push com `GITHUB_TOKEN` não é usado como gatilho implícito de outro workflow.

Para gerar os arquivos:

1. Abra **Actions → Gerar ACBrLib e Monitor → Run workflow**.
2. Execute sem preencher parâmetros e aguarde os jobs terminarem.
3. Em **Artifacts**, baixe **pacotes-acbr**, que contém os ZIPs finais das bibliotecas e os instaladores Windows do Monitor.
4. Compartilhe o link da execução para outras pessoas baixarem os arquivos. O resumo do job de empacotamento também oferece um link direto ao artefato.

Cada execução consulta a revisão mais recente do SVN e seleciona um único SHA para os builds Linux e Windows. Não é necessário atualizar `main`, criar uma tag ou editar o lock a cada compilação. O mirror `svn/trunk` é atualizado automaticamente. O `source-lock.json` acompanha os pacotes para identificar os fontes usados.

Os downloads de artefatos exigem login no GitHub e acesso de leitura ao repositório. Os arquivos expiram conforme a retenção configurada no repositório; consulte a [documentação de downloads do GitHub](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/download-workflow-artifacts).

## GitHub Actions

| Workflow | Gatilho | Responsabilidade |
|---|---|---|
| [ci.yml](.github/workflows/ci.yml) | Manual ou chamado pelo build | Testes, integração com SVN temporário e verificação Docker |
| [mirror.yml](.github/workflows/mirror.yml) | Manual | Sincronizar `svn/trunk` na revisão mais recente |
| [image.yml](.github/workflows/image.yml) | Manual ou chamado pelo build | Reconstruir e publicar o toolchain Linux no GHCR |
| [build.yml](.github/workflows/build.yml) | Manual | Validar, preparar fontes e ambiente, compilar e disponibilizar os pacotes nos artefatos |

Todos os workflows são iniciados manualmente, sem parâmetros. O build completo prepara a imagem, compila as bibliotecas selecionadas no FinalBuilder nas duas plataformas, gera o Monitor e seus instaladores Windows e reúne os arquivos em **pacotes-acbr**. Os outros artefatos contêm resultados intermediários e logs de diagnóstico. Não há disparo nem publicação por release. Para seleções personalizadas, use a CLI local.

Cada build completo reconstrói a imagem Linux sem cache de camadas, com uma tag exclusiva por execução/tentativa, além das tags `sha-<commit>` e `toolchain-v1`. FPC, Lazarus e pacotes são preparados novamente. O build recebe a referência por digest e o resumo registra esse valor. No Windows, o runner prepara um ambiente novo e compila os instaladores sem restaurar o cache Cargo. Os projetos são compilados com `-B --recursive`, incluindo a reconstrução dos pacotes dependentes. Esse processo aumenta o tempo de compilação. A CLI local continua permitindo `--incremental`; uma imagem explicitamente informada ao workflow reutilizável também continua sendo respeitada.

O mirror importa os arquivos por git-svn sem conversão de texto e desativa filtros, expansão de identificadores, conversão de fim de linha e `working-tree-encoding` no checkout privado. Antes de publicar, compara os blobs de arquivos críticos listados em `config/mirror.json` com `svn cat --ignore-keywords` na mesma revisão, em bytes, e registra seus SHA-256 em `mirror-state.json`. Uma divergência interrompe a publicação. O cache do mirror guarda o histórico de importação, não produtos de compilação. Os checkouts usados para compilar e empacotar também são materializados diretamente dos blobs, preservando ANSI, UTF-8, BOM e quebras de linha. Para auditar codificação pela API do GitHub, use os blobs Git e valide o hash; a API de conteúdo pode retornar texto recodificado.

O checkout verificado recebe uma adaptação de compatibilidade para revisões em que a ACBrLibDIS ainda chama os métodos antigos de conversão de strings. O gerador usa `ConverterStringEntrada`/`ConverterStringSaida` da classe base e registra o arquivo e seus hashes no `environment.json`. A adaptação preserva a codificação dos arquivos, é dispensada quando os métodos antigos ainda existem e não altera o SVN nem a branch do mirror.

Ao encerrar o contêiner, mesmo com falha de compilação, o gerador devolve a propriedade dos artefatos ao usuário do runner. Isso permite anexar manifestos e logs privados ao workflow para diagnóstico.

São usadas as permissões `contents: write` para atualizar o mirror e `packages: write` para publicar a imagem. Credenciais não são gravadas no cache SVN/Git. A primeira publicação dos arquivos locais e a autorização de acesso ao repositório privado, se houver, são necessárias antes de executar os workflows.

## Desenvolvimento e validação

```bash
bash scripts/install_git_svn.sh  # versões compatíveis no Ubuntu/CI
python3 -m unittest discover -s tests -v
python3 -m compileall -q acbrlibgenerator scripts
docker build --check -f docker/Dockerfile .
```

Os testes usam projetos temporários e compiladores simulados para verificar seleção, isolamento de ST/MT, propagação de falhas, arquivos ausentes, checksums e adaptação do script Inno Setup. Uma compilação real exige os fontes e as ferramentas correspondentes; os testes não substituem a validação dos binários gerados.

Validação inicial concluída no Linux: ACBrLibCEP ST/MT e ACBrMonitor compilados tanto no ambiente local quanto dentro da imagem `acbrlibgenerator:local`. Os artefatos de verificação estão em `dist/validation-linux`, `dist/docker-validation` e `dist/docker-monitor-validation` (ignorados pelo Git). A geração dos instaladores Windows ainda precisa de validação no runner Windows.

## Pacotes para download

Os gatilhos externos são exclusivamente manuais. O build chama os workflows de verificação e imagem internamente. Não há gatilhos de push, pull request ou agendamento.

A pasta [ACBrLib](ACBrLib/README.md), versionada em `main`, contém os modelos de distribuição importados: PDFs, INIs, schemas, logos e dependências de terceiros. Binários ACBr antigos e logs não são versionados nessa pasta. Os mapeamentos de [config/distribution.json](config/distribution.json) regeneram os logs, schemas, logos e INIs a partir da revisão selecionada. Os binários usados nos pacotes são sempre os da execução atual. `Build.bat` é preservado como referência, mas excluído dos ZIPs, como no FinalBuilder.

O artefato **pacotes-acbr** reúne os arquivos finais com os nomes originais:

- `ACBrLibCEP 1.0.2.362.zip`: um ZIP por biblioteca, contendo suas variantes Windows e Linux disponíveis em `bin/`, além de `dep/`, `log/` e `LEIA-ME.pdf`.
- `ACBrMonitorPLUS-<versão>-x86-Instalador.exe` e `ACBrMonitorPLUS-<versão>-x64-Instalador.exe`: incluídos no artefato; não há build nem publicação do Monitor Linux neste fluxo.
- `source-lock.json`, `release-manifest.json` e `SHA256SUMS`: revisão dos fontes e integridade dos arquivos disponibilizados.

A versão de cada ZIP vem do recurso **FileVersion da DLL Windows compilada**, em quatro números, como no FinalBuilder; não usa `ProductVersion`, a versão do gerador ou a tag da release. Os ZIPs dos jobs são intermediários: a etapa final reúne as variantes por biblioteca e disponibiliza os arquivos completos no artefato **pacotes-acbr**. Builds incompletos, versões Windows inconsistentes, arquivos ausentes ou checksums inválidos interrompem o empacotamento.

O gerador não baixa FastReport nem inclui integrações pagas por padrão. macOS, Linux i386 e bibliotecas ARM não fazem parte dos perfis iniciais. O fluxo de distribuição do Monitor está limitado ao Windows.

## Créditos e licença

Autor: **Rafael Teno DIas**. Código do gerador sob [licença MIT](LICENSE). Os fontes ACBr, bibliotecas, ferramentas e recursos de terceiros mantêm suas próprias licenças.

Referências: [ACBrInstall/PascalInstall](https://github.com/rftd/ACBrInstall), [Projeto ACBr](https://www.projetoacbr.com.br/), [Inno Setup](https://jrsoftware.org/). O fluxo foi baseado no projeto FinalBuilder `ACbr Builder.fbp8` e nos arquivos de build dos fontes ACBr; o banco de logs `.fbl8` não é necessário.
