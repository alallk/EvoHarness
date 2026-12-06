# Validação da entrega 001

## Ambiente e execução

Windows 10.0.26300, WebView2 158, Rust 1.99.1, Node.js 24.22.1 e npm 11.19.1.
Os runners JavaScript usaram as versões disponíveis neste ambiente. O checkout fixa
Node.js 24.18.0 e npm 11.16.0. A CLI 0.4.0 foi instalada a partir deste checkout
e o comando padrão respondeu com produto `evoharness`, contrato 1 e `init-repo:1`.
Os contratos nativos também usaram uma instalação isolada anterior, versão 0.3.0.

- Núcleo Python. `python -m pytest -q`, 145 testes aprovados, incluindo a introspecção sem escrita.
- Rust e CLI real. `cargo test --locked --manifest-path src-tauri/Cargo.toml -- --include-ignored` com os executáveis atual e anterior configurados.
- Interface. `npm run typecheck`, `npm run test` e `npm run test:e2e`, com a CLI 0.4.0 configurada no runner nativo.
- Linux. Executei as suítes em Debian 12 no Docker Desktop com WebKitGTK e Xvfb. O ambiente e as evidências estão registrados abaixo.
- Escopo do aceite. Windows e Linux conforme a Constituição 2.0.1.

## Evidências por cenário

A tabela descreve os resultados observados no Windows. A seção Linux registra a
repetição das suítes e as verificações específicas dessa plataforma.

| Critério | Fonte | Resultado observado |
| --- | --- | --- |
| A01 | `cli_native_contract.rs`, `desktop.spec.ts` | Cadastro pela CLI 0.4.0 verificou configuração, manifesto e regra Git antes de abrir o projeto. Repetir inicialização preservou a configuração editada. |
| A02 | `desktop.spec.ts`, `onboarding.rs` | Caminho inexistente exibiu erro. Corrigir caminho e executável permitiu retomar a jornada sem cadastro prematuro. |
| A03 | `external_contract.rs`, `cli_native_contract.rs`, `desktop.spec.ts` | Windows distinguiu CLI atual, anterior, ausente e executável inválido. Timeout coberto por resposta controlada. A interface ofereceu instalação manual e permitiu reinspeção. Também verificado no Linux. |
| A04 | `onboarding.rs`, `desktop.spec.ts` | Cadastro Skill persistiu sem criar `.harness`, com aviso e instruções. Reabertura recuperou a modalidade. |
| A05 | `external_contract.rs`, `project_lifecycle.rs` | Fonte controlada distinguiu atividade vigente, expiração, vínculo divergente e resultado histórico. Troca do perfil preservou modo Skill. |
| A06 | `project_lifecycle.rs`, `desktop.spec.ts` | Perfil local iniciou como cópia global. Dois projetos mantiveram escopos separados. Alternar e reabrir preservou alterações locais. |
| A07 | `storage_root.rs`, `storage_documents.rs`, `project_lifecycle.rs` | Raiz Windows, rejeição de sobreposição e junção, YAML versionado e vínculo pelo ID após movimentação confirmados. Raiz Linux verificada na execução abaixo. |
| A08 | `storage_recovery.rs`, `storage_atomic.rs` | Fixture de migração preservou valores, introduziu padrão e guardou os bytes anteriores. O esquema publicado começa em 1. |
| A09 | `storage_recovery.rs`, `storage_atomic.rs`, `desktop.spec.ts` | Falhas injetadas preservaram documento completo. Original inválido e candidato rejeitado foram preservados. Versão futura ficou intacta. WebView exigiu escolha e confirmação para restaurar. |
| A10 | `storage_retention.rs`, `storage_atomic.rs` | Relógio controlado preservou dez de onze backups, a cópia protegida e os registros até 90 dias. Políticas desligadas preservaram os dados. |
| A11 | `desktop.spec.ts`, `project_lifecycle.rs` | Cadastro único acessível abriu após recarregar. Lista refletiu perda de acesso ao mover a pasta. Fixture demonstrou dois cadastros. |
| A12 | `project_path.rs`, `project_lifecycle.rs`, `desktop.spec.ts` | Movimento verificável preservou ID e perfil. Caminho de outro Git foi rejeitado e o vínculo anterior foi preservado. |
| A13 | `project_lifecycle.rs`, `desktop.spec.ts` | Cancelamento manteve o cadastro. Falha parcial em backup compartilhado permitiu retomar após reabrir; a retomada eliminou a referência e preservou o outro cadastro e o repositório. |
| A14 | `project_lifecycle.rs`, `desktop.spec.ts` | A janela abriu o segundo cadastro e listou ambos sem reiniciar o Desktop. |
| A15 | `profile_consent.rs`, `desktop.spec.ts` | Exportação omitiu o segredo por padrão. O cancelamento preservou o destino. Somente a confirmação destinada à exportação sensível gravou o valor. |
| A16 | `desktop.spec.ts`, `profile_consent.rs`, `storage_atomic.rs` | A janela apresentou a diferença do perfil local, aplicou a alteração após confirmação, recuperou o valor ao reabrir o processo e rejeitou YAML inválido. Os testes Rust verificaram backup e rejeição após mudança de conteúdo. |
| A17 | `profile_consent.rs`, `cli_native_contract.rs` | Opção importada permaneceu armazenada e inativa. A capacidade `init-repo:1` autorizou apenas a inicialização sem flags de perfil. |
| A18 | `ipc_contract.rs`, `profile_consent.rs`, `desktop.spec.ts` | Sentinela ausente de projeções e prévias, de saída IPC pública e do texto da tela. O aviso apareceu antes da transferência com segredos. |
| A19 | `test_cli_capabilities.py`, `cli_native_contract.rs`, suíte Python e execução independente da Skill abaixo | Dois projetos de tecnologias e agentes distintos foram tratados separadamente. A CLI 0.4.0 inicializou um novo projeto após encerrar o serviço Desktop e executou `--task` no projeto Python, `--tasks-file` no projeto Node e `--speckit` em ambos. Os runners `unittest` e `node --test` aprovaram as tarefas. A Skill também foi exercitada com Codex real, com preservação das edições locais e atualização pelo EvoHarness do único checkbox selecionado. |
| A20 | `desktop.spec.ts`, `ipc_contract.rs`, `storage_root.rs`, `storage_atomic.rs` | Windows verificou localização, idioma padrão e inglês após recarga, ACL da janela e substituição de arquivo. Execução Linux verificada com WebKitGTK e Xvfb. |

## Execução Linux no Docker

Debian 12 `linux/amd64`, imagem base `node:24.18.0-bookworm`, Rust 1.99.1, npm 11.16.0
e WebKitGTK 2.50.6. A execução usou o commit `ac32a36` e instalou a CLI 0.4.0 e a CLI
anterior 0.3.0 em ambientes Python separados. Os arquivos do checkout foram extraídos
de arquivos Git montados em modo somente leitura. O contêiner encerrou com código zero.

| Fonte | Resultado Linux |
| --- | --- |
| `python -m pytest -q` | 145 aprovados. A CLI instalada confirmou `contract_version: 1` e `init-repo:1`. |
| `cargo test --locked --manifest-path src-tauri/Cargo.toml -- --include-ignored` | 33 aprovados, incluindo CLI atual e anterior, raiz local Linux, bloqueio, substituição atômica, recuperação, retenção, remoção e consentimento. |
| `npm run typecheck` e `npm run test` | Tipagem aprovada e 2 testes Vitest aprovados. |
| `npm run test:e2e` sob Xvfb e D-Bus | 4 cenários aprovados em 2 arquivos usando Tauri e WebKitGTK no Linux. |

### Evidências por cenário no Linux

| Critério | Fonte | Resultado observado com a CLI 0.4.0 |
| --- | --- | --- |
| A01 | `cli_native_contract.rs`, `desktop.spec.ts` | O cadastro pela CLI passou com configuração, manifesto e regra Git verificados. |
| A02 | `desktop.spec.ts` | A janela recusou caminho inválido e retomou o cadastro após a correção do caminho e do executável. |
| A03 | `external_contract.rs`, `cli_native_contract.rs`, `desktop.spec.ts` | A classificação distinguiu CLI atual, anterior, ausente, inválida e timeout controlado. O cadastro voltou a funcionar após a reinspeção. |
| A04 | `onboarding.rs`, `desktop.spec.ts` | O cadastro por Skill preservou o repositório e manteve o modo após reabrir. |
| A05 | `external_contract.rs`, `project_lifecycle.rs` | Evidência vigente e compatível foi reconhecida. Registros expirados, divergentes ou históricos foram classificados conforme o contrato. |
| A06 | `project_lifecycle.rs`, `desktop.spec.ts` | Os escopos global e local permaneceram distintos. O escopo local e seu valor foram recuperados após reiniciar. |
| A07 | `storage_root.rs`, `storage_documents.rs`, `project_lifecycle.rs` | Os testes resolveram a raiz nativa, rejeitaram sobreposição e redirecionamento e preservaram o vínculo e o YAML tipado. |
| A08 | `storage_recovery.rs` | A fixture de migração preservou valores e bytes originais e aplicou o padrão previsto. |
| A09 | `storage_atomic.rs`, `storage_recovery.rs`, `desktop.spec.ts` | Falhas preservaram documentos completos, o original inválido e o esquema futuro. A janela exigiu escolha e confirmação do backup. |
| A10 | `storage_retention.rs` | Foram preservados dez de onze backups, a cópia protegida e o histórico de 89 dias. O registro de 91 dias expirou. |
| A11 | `project_lifecycle.rs`, `desktop.spec.ts` | O cadastro único reabriu e o estado de acessibilidade mudou após mover o repositório. A lista exibiu os dois cadastros da jornada. |
| A12 | `project_path.rs`, `project_lifecycle.rs`, `desktop.spec.ts` | O repositório movido preservou a identidade e o perfil. O teste rejeitou outro repositório. |
| A13 | `project_lifecycle.rs`, `desktop.spec.ts` | O cancelamento preservou o cadastro. A remoção confirmada preservou o Git e a retomada após falha preservou o outro cadastro. |
| A14 | `desktop.spec.ts` | A janela registrou e abriu o segundo projeto e exibiu ambos na lista. |
| A15 | `profile_consent.rs`, `desktop.spec.ts` | A exportação padrão omitiu o segredo e o cancelamento preservou o arquivo. O teste de confirmação sensível gravou o valor somente no destino autorizado. |
| A16 | `profile_consent.rs`, `storage_atomic.rs`, `desktop.spec.ts` | A janela revisou e confirmou a importação, recuperou o valor após reabrir e rejeitou YAML inválido. O teste de contrato rejeitou alteração da fonte após a prévia. |
| A17 | `profile_consent.rs`, `cli_native_contract.rs` | A opção importada ficou armazenada como inativa e a CLI anterior foi distinguida do contrato atual. |
| A18 | `ipc_contract.rs`, `profile_consent.rs`, `desktop.spec.ts` | O aviso apareceu e o valor sentinela ficou ausente da tela, das prévias e das projeções públicas testadas. |
| A19 | `cli_native_contract.rs` | O contrato nativo executou as três fontes nos repositórios de teste com o Desktop fechado e verificou a preservação dos diretórios protegidos. A execução independente com agente real está registrada em T027. |
| A20 | `desktop.spec.ts`, `ipc_contract.rs`, `storage_root.rs`, `storage_atomic.rs` | A janela iniciou em pt-BR e preservou a escolha de inglês. Os testes verificaram permissões, caminhos Linux e substituição atômica. |

A WebView usou renderização por software e `WEBKIT_DISABLE_DMABUF_RENDERER=1`.
Como o Docker bloqueava os namespaces do Bubblewrap, o sandbox interno do WebKit
foi desativado somente no processo de teste do contêiner. Xvfb forneceu a sessão
gráfica virtual. A execução cobre os fluxos do aplicativo nesse ambiente.
O barramento de acessibilidade registrou aviso e ficou fora da cobertura.

## T027 · Execução independente da Skill

Os dois testes de `cli_native_contract.rs` passaram em Windows e Debian 12 com as CLIs
instaladas 0.4.0 e 0.3.0. O contrato distinguiu as duas versões e verificou A01–A03,
A05, A17, A19 e A20 com os procedimentos descritos na matriz.

Em 5 de dezembro de 2026, no Windows com zero processos Desktop ativos, o agente
aplicou a Skill distribuída em um repositório Python temporário. A fonte foi
`--speckit specs/001-a19/tasks.md`; a CLI 0.4.0 chamou Codex 0.172.0 com o modelo
`gpt-6.2-sol` e executou `python -m unittest -v test_result`. O teste falhou com
`0 != 7` antes da implementação e passou depois da alteração em `result.py`. O
sandbox do agente impediu sua própria chamada ao Python. O EvoHarness executou
o aceite e informou 1/1 tarefa aprovada. Os hashes SHA-256 das três edições
locais em `specs/`, `.specs/` e `.specify/` permaneceram iguais. A comparação de
`tasks.md` confirmou a edição exata de `[ ]` para `[x]` na tarefa selecionada.

## T029 · Jornadas ampliadas da janela

Em 5 de dezembro de 2026, `npm run test:e2e` passou em Windows com WebView2 158
e em Debian 12 com WebKitGTK 2.50.6, Xvfb e D-Bus. Cada plataforma executou
quatro cenários em dois arquivos com a CLI 0.4.0 instalada. A jornada em
`desktop.spec.ts` exportou o perfil local, preparou um YAML com a opção alterada,
verificou o valor anterior durante a revisão, confirmou a importação e verificou
o novo valor. O runner encerrou o processo e iniciou outro com a mesma raiz
isolada. A janela recuperou o cadastro, o escopo e o valor importado. Em seguida,
rejeitou um YAML inválido e preservou o valor. O aviso de encerramento da sessão
WebDriver anterior foi observado nas duas plataformas e a nova sessão concluiu o teste.

Para A08, os quatro testes de `storage_recovery.rs` passaram nas duas
plataformas. A fixture `migration_backs_up_original_and_applies_new_defaults`
partiu do esquema 1, preservou o idioma, aplicou o padrão do esquema 2 de teste e
comparou o backup com os bytes originais. A jornada da janela cobriu a
restauração mediante escolha e confirmação de um backup válido para A09.

## Portão constitucional

- I. A CLI inicializa o projeto, o Desktop armazena seus dados em raiz própria e a Skill rodou com Codex real com o Desktop fechado.
- II. O app exige o contrato da CLI ou evidência reconhecida da Skill antes de apresentar atividade verificável. A Skill distribuída ainda não produz a fonte controlada.
- III. A primeira entrega cobre reconsulta ao reabrir. Início, parada e retomada de execução ficam para a entrega que expuser esses comandos.
- IV. Backups, restauração, escopos, propostas e preservação de segredos foram exercitados em Windows e Linux.
- V. O estado da Skill exibido tem identidade de repositório e ID de execução. Auditoria e aprendizado interativos permanecem na etapa MEL-03.9.
- VI. Windows e Linux foram executados, conforme a matriz da primeira versão.

A revisão do núcleo conferiu `harness.py`, `core/release.py`, a configuração de exemplo,
o guia da Skill, o README e o diagrama do contrato com o teste e a CLI instalada.
`evoharness capabilities --json` confirmou a versão 0.4.0, o contrato 1 e `init-repo:1`.
A revalidação do núcleo no Windows passou com 145 testes. As tabelas A01–A20 detalham
as fontes e os resultados por plataforma com referência à [especificação](spec.md) e
ao [diagrama do contrato](../../docs/fluxo-de-execucao.md).

### F09 · Aceite da matriz obrigatória

As evidências de T027–T030 cobrem A01–A20 em Windows e Linux, conforme os princípios
I–VI da Constituição 2.0.1. O portão da feature 001 está aprovado no escopo de
cadastro e perfis locais, com a execução independente da Skill em T027 e a
importação, rejeição e reabertura da janela em T029.
