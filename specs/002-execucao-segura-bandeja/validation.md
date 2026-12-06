# Validação da entrega 002

## Ambiente e execução

_Pendente de preenchimento após a execução das suítes._

- Windows: WebView2, Rust, Node.js.
- Linux: Debian 12, WebKitGTK, Xvfb.
- CLI de teste com capacidades completas (simulada).
- CLI 0.4.0 sem `auto-calibration` e `task-delay`.
- CLI com pausa entre tarefas (simulada).

## Evidências por cenário

_Pendente de preenchimento._

A tabela descreverá os resultados observados no Windows. A seção Linux registrará
a repetição das suítes e as verificações específicas dessa plataforma.

| Critério | Fonte | Resultado observado |
| --- | --- | --- |
| B01 | | |
| B02 | | |
| B03 | | |
| B04 | | |
| B05 | | |
| B06 | | |
| B07 | | |
| B08 | | |
| B09 | | |
| B10 | | |
| B11 | | |
| B12 | | |
| B13 | | |
| B14 | | |
| B15 | | |
| B16 | | |
| B17 | | |
| B18 | | |
| B19 | | |
| B20 | | |
| B21 | | |
| B22 | | |
| B23 | | |
| B24 | | |
| B25 | | |

## Execução Linux no Docker

_Pendente._

### Verificação parcial da base de execução

O EvoHarness aprovou T001–T004, T006–T008, T029 e T030 em Windows.
Em Debian 12, a imagem `evoharness-desktop-linux-validation:local` executou
os seguintes testes com Cargo e o lockfile do Desktop.

| Tarefa | Teste Rust | Resultado |
| --- | --- | --- |
| T001 | `execution_contract` | 6 casos passaram com a CLI simulada. O subprocesso auxiliar fica fora da coleta direta. |
| T002 | `execution_documents_b12` | 4 casos passaram, incluindo round trip do YAML, lock inválido e transições. |
| T003 | `execution_invoker` | 4 casos passaram, incluindo diretório de trabalho, código de saída, encerramento da árvore e timeout. |
| T004 | `execution_lock_b12` | 1 caso passou para continuidade da reserva e liberação pela rodada correspondente. |
| T006 | `cli_execution_capabilities` | 3 casos passaram com capacidades ausentes, presentes ou desconhecidas. |
| T007 | `execution_preparation_t007` | 3 casos passaram para precedência e perfis. |
| T008 | `execution_preparation_t008` | 5 casos passaram para parâmetros, dependências e compatibilidade. |
| T029 | `profile_migration_t029` | 3 casos passaram para migração, backup e recuperação. |
| T030 | `skill_execution_b12` | 1 caso passou para bloqueio entre Skill e CLI. |

O registro B01–B25 depende dos fluxos integrados por cenário e plataforma.

## Revisão constitucional

_Pendente. Conferir os seis princípios da Constituição 2.0.1 com evidência
individual por cenário em Windows e Linux._
