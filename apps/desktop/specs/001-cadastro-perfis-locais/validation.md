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
- macOS. Execução nativa agendada para a última feature do Desktop (T040).

## Evidências por cenário

A tabela descreve os resultados observados no Windows. A seção Linux registra a
repetição das suítes e as verificações específicas dessa plataforma.

| Critério | Fonte | Resultado observado |
| --- | --- | --- |
| A01 | `cli_native_contract.rs`, `desktop.spec.ts` | Cadastro pela CLI 0.4.0 verificou configuração, manifesto e regra Git antes de abrir o projeto. Repetir inicialização preservou a configuração editada. |
| A02 | `desktop.spec.ts`, `onboarding.rs` | Caminho inexistente exibiu erro. Corrigir caminho e executável permitiu retomar a jornada sem cadastro prematuro. |
| A03 | `external_contract.rs`, `cli_native_contract.rs`, `desktop.spec.ts` | Windows distinguiu CLI atual, anterior, ausente e executável inválido. Timeout coberto por resposta controlada. A interface ofereceu instalação manual e permitiu reinspeção. Também verificado no Linux. Matriz macOS pendente. |
| A04 | `onboarding.rs`, `desktop.spec.ts` | Cadastro Skill persistiu sem criar `.harness`, com aviso e instruções. Reabertura recuperou a modalidade. |
| A05 | `external_contract.rs`, `project_lifecycle.rs` | Fonte controlada distinguiu atividade vigente, expiração, vínculo divergente e resultado histórico. Troca do perfil preservou modo Skill. |
| A06 | `project_lifecycle.rs`, `desktop.spec.ts` | Perfil local iniciou como cópia global. Dois projetos mantiveram escopos separados. Alternar e reabrir preservou alterações locais. |
| A07 | `storage_root.rs`, `storage_documents.rs`, `project_lifecycle.rs` | Raiz Windows, rejeição de sobreposição e junção, YAML versionado e vínculo pelo ID após movimentação confirmados. Raiz Linux verificada na execução abaixo. Raiz macOS pendente. |
| A08 | `storage_recovery.rs`, `storage_atomic.rs` | Fixture de migração preservou valores, introduziu padrão e guardou os bytes anteriores. O esquema publicado começa em 1. |
| A09 | `storage_recovery.rs`, `storage_atomic.rs`, `desktop.spec.ts` | Falhas injetadas preservaram documento completo. Original inválido e candidato rejeitado foram preservados. Versão futura ficou intacta. WebView exigiu escolha e confirmação para restaurar. |
| A10 | `storage_retention.rs`, `storage_atomic.rs` | Relógio controlado preservou dez de onze backups, a cópia protegida e os registros até 90 dias. Políticas desligadas preservaram os dados. |
| A11 | `desktop.spec.ts`, `project_lifecycle.rs` | Cadastro único acessível abriu após recarregar. Lista refletiu perda de acesso ao mover a pasta. Fixture demonstrou dois cadastros. |
| A12 | `project_path.rs`, `project_lifecycle.rs`, `desktop.spec.ts` | Movimento verificável preservou ID e perfil. Caminho de outro Git foi rejeitado e o vínculo anterior foi preservado. |
| A13 | `project_lifecycle.rs`, `desktop.spec.ts` | Cancelamento manteve o cadastro. Falha parcial em backup compartilhado permitiu retomar após reabrir; a retomada eliminou a referência e preservou o outro cadastro e o repositório. |
| A14 | `project_lifecycle.rs`, `desktop.spec.ts` | A janela abriu o segundo cadastro e listou ambos sem reiniciar o Desktop. |
| A15 | `profile_consent.rs`, `desktop.spec.ts` | Exportação omitiu o segredo por padrão. O cancelamento preservou o destino. Somente a confirmação destinada à exportação sensível gravou o valor. |
| A16 | `profile_consent.rs`, `storage_atomic.rs` | Importação válida exigiu revisão. YAML inválido e mudança de conteúdo preservaram perfil. Regravação passou pelo commit com backup. |
| A17 | `profile_consent.rs`, `cli_native_contract.rs` | Opção importada permaneceu armazenada e inativa. A capacidade `init-repo:1` autorizou apenas a inicialização sem flags de perfil. |
| A18 | `ipc_contract.rs`, `profile_consent.rs`, `desktop.spec.ts` | Sentinela ausente de projeções e prévias, de saída IPC pública e do texto da tela. O aviso apareceu antes da transferência com segredos. |
| A19 | `test_cli_capabilities.py`, `cli_native_contract.rs`, suíte Python | Dois projetos de tecnologias e agentes distintos foram tratados separadamente, e a CLI inicializou um novo projeto após encerrar o serviço Desktop. A CLI instalada 0.4.0 executou `--task` no projeto Python, `--tasks-file` no projeto Node e `--speckit` em ambos com o Desktop fechado. Os runners reais `unittest` e `node --test` aprovaram as tarefas. A execução preservou as edições locais em `specs/`, `.specs/` e `.specify/` byte a byte, com alteração restrita ao checkbox selecionado pelo Spec Kit. A fixture usa comando determinístico em vez de um agente com modelo. O uso independente da Skill com um agente real segue pendente. |
| A20 | `desktop.spec.ts`, `ipc_contract.rs`, `storage_root.rs`, `storage_atomic.rs` | Windows verificou localização, idioma padrão e inglês após recarga, ACL da janela e substituição de arquivo. Execução Linux verificada com WebKitGTK e Xvfb. Matriz macOS pendente. |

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

- A01–A05, A14 e A17. Cadastro CLI e Skill, correção de caminho e CLI ausente,
  inicialização por contrato, segunda inscrição e confirmação de que a Skill
  preserva o repositório. Os testes Rust também exercitaram versões da CLI e
  evidência Skill vigente, expirada e histórica.
- A06–A13, A15, A16 e A18. Os testes Rust e a janela Linux repetiram perfis por
  escopo, movimentação e remoção, recuperação de YAML, exportação com sigilo e
  rejeição de importação inválida. Injeções de falha verificaram quarentena,
  migração, revisão esperada, retenção e restauração.
- A19–A20. A repetição do contrato ampliado no Docker passou nos dois testes
  nativos da CLI. `--task`, `--tasks-file` e `--speckit` rodaram com o Desktop
  fechado e preservaram as edições nos diretórios protegidos. A WebView confirmou pt-BR e persistência
  de inglês. A independência da Skill com as fontes de tarefas previstas segue
  pendente, bem como a execução macOS.

A WebView usou renderização por software e `WEBKIT_DISABLE_DMABUF_RENDERER=1`.
Como o Docker bloqueava os namespaces do Bubblewrap, o sandbox interno do WebKit
foi desativado somente no processo de teste do contêiner. Xvfb forneceu a sessão
gráfica virtual. A execução cobre os fluxos do aplicativo nesse ambiente.
O barramento de acessibilidade registrou aviso e ficou fora da cobertura.

## Portão constitucional

- I. A CLI inicializa o projeto e o Desktop armazena seus dados em raiz própria. A19 ainda requer execução independente da Skill com um agente real.
- II. O app exige o contrato da CLI ou evidência reconhecida da Skill antes de apresentar atividade verificável. A Skill distribuída ainda não produz a fonte controlada.
- III. A primeira entrega cobre reconsulta ao reabrir. Início, parada e retomada de execução ficam para a entrega que expuser esses comandos.
- IV. Backups, restauração, escopos, propostas e preservação de segredos foram exercitados no Windows.
- V. O estado da Skill exibido tem identidade de repositório e ID de execução. Auditoria e aprendizado interativos permanecem na etapa MEL-03.9.
- VI. Windows e Linux foram executados. A matriz macOS segue necessária para o aceite.

A revisão do núcleo conferiu `harness.py`, `core/release.py`, a configuração de exemplo,
o guia da Skill, o README e o diagrama do contrato com o teste e a CLI instalada.
T027 e T029 registram as verificações anteriores à etapa macOS. T040, T030 e T039 permanecem abertas para a validação final e o aceite completo.
