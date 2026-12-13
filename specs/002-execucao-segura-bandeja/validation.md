# Validação da entrega 002

## Ambiente e execução

Na raiz do repositório, execute `python -m pytest -q` para validar a CLI. Depois execute `python -m pytest -q tests_desktop` para validar os aceites do Desktop. Para um cenário específico, passe o caminho do arquivo em `tests_desktop/`.

- **Windows** WebView2 158 com WebdriverIO, Rust e Node.js.
- **Linux** Debian 12 com WebKitGTK, Xvfb, Openbox e D-Bus.
- **Contrato externo** T025 foi executada nas duas plataformas com a CLI 0.5.0 instalada a partir deste repositório. A jornada nativa usa fixtures de CLI 0.5.0 com as capacidades de calibração e pausa e de CLI 0.4.0 com a capacidade de inicialização.
- **Runners** A jornada usa `npm run test:e2e -- --spec tests/e2e/execution.spec.ts` a partir de `apps/desktop`. Os envoltórios `tests_desktop/test_t025.py` e `tests_desktop/test_t026.py` chamam Cargo. O envoltório `tests_desktop/test_t027.py` registra uma propriedade JUnit por cenário e plataforma.

## Evidências por cenário

Origem dos critérios em [spec.md](spec.md). Evidência nativa coletada em 7 de dezembro de 2026. Cada linha referencia o teste que emite o resultado do seu cenário.

| Critério | Evidência individual | Comportamento observado | Windows | Linux |
| --- | --- | --- | --- | --- |
| B01 | [Jornada B01](../../apps/desktop/tests/e2e/execution.spec.ts#L299) | Copia os valores globais na primeira ativação local | Passou | Passou |
| B02 | [Jornada B02](../../apps/desktop/tests/e2e/execution.spec.ts#L311) | Restaura a configuração local independente depois de reabrir | Passou | Passou |
| B03 | [Jornada B03](../../apps/desktop/tests/e2e/execution.spec.ts#L325) | Mostra precedência, origem e encaminhamento no resumo | Passou | Passou |
| B04 | [Jornada B04](../../apps/desktop/tests/e2e/execution.spec.ts#L335) | Explica as quatro opções verificadas na cli | Passou | Passou |
| B05 | [Jornada B05](../../apps/desktop/tests/e2e/execution.spec.ts#L342) | Bloqueia valores inválidos e fonte ausente sem iniciar a cli | Passou | Passou |
| B06 | [Jornada B06](../../apps/desktop/tests/e2e/execution.spec.ts#L369) | Preserva a opção incompatível e a exclui dos parâmetros e da prévia | Passou | Passou |
| B07 | [Jornada B07](../../apps/desktop/tests/e2e/execution.spec.ts#L382) | Bloqueia uma cli ausente e não encaminha opções não verificadas | Passou | Passou |
| B08 | [Jornada B08](../../apps/desktop/tests/e2e/execution.spec.ts#L396) | Protege o segredo na prévia e só inicia com confirmação explícita | Passou | Passou |
| B09 | [Jornada B09](../../apps/desktop/tests/e2e/execution.spec.ts#L415) | Suspende a calibração com timeout ou extensão explícitos, inclusive zero | Passou | Passou |
| B10 | [Jornada B10](../../apps/desktop/tests/e2e/execution.spec.ts#L433) | Valida a pausa e explica o efeito no lote e na tarefa única | Passou | Passou |
| B11 | [Jornada B11](../../apps/desktop/tests/e2e/execution.spec.ts#L453) | Revalida a mudança de capacidades e exige nova confirmação | Passou | Passou |
| B12 | [Jornada B12](../../apps/desktop/tests/e2e/execution.spec.ts#L472) | Impede iniciar em outro projeto enquanto cli ou skill está ativa | Passou | Passou |
| B13 | [Jornada B13](../../apps/desktop/tests/e2e/execution.spec.ts#L510) | Mostra progresso e resultados apenas quando sustentados pela rodada | Passou | Passou |
| B14 | [Jornada B14](../../apps/desktop/tests/e2e/execution.spec.ts#L523) | Confirma a parada ativa com tarefa interrompida e aprovações preservadas | Passou | Passou |
| B15 | [Jornada B15](../../apps/desktop/tests/e2e/execution.spec.ts#L537) | Mantém a parada sem relatório como não verificada | Passou | Passou |
| B16 | [Jornada B16](../../apps/desktop/tests/e2e/execution.spec.ts#L549) | Para durante a pausa sem iniciar outra tarefa | Passou | Passou |
| B17 | [Jornada B17](../../apps/desktop/tests/e2e/execution.spec.ts#L562) | Delega a retomada e espera a evidência do avanço | Passou | Passou |
| B18 | [Jornada B18](../../apps/desktop/tests/e2e/execution.spec.ts#L581) | Fecha a janela nativa e a reabre pelo callback da bandeja | Passou | Passou |
| B19 | [Jornada B19](../../apps/desktop/tests/e2e/execution.spec.ts#L596) | Apresenta as três escolhas e cancelar preserva a execução | Passou | Passou |
| B20 | [Jornada B20](../../apps/desktop/tests/e2e/execution.spec.ts#L610) | Encerra o desktop e preserva a cli e a reserva para outros projetos | Passou | Passou |
| B21 | [Jornada B21](../../apps/desktop/tests/e2e/execution.spec.ts#L628) | Volta às escolhas quando o processo excede o prazo de parada | Passou | Passou |
| B22 | [Jornada B22](../../apps/desktop/tests/e2e/execution.spec.ts#L651) | Reabre e acompanha uma execução ainda ativa e verificável | Passou | Passou |
| B23 | [Jornada B23](../../apps/desktop/tests/e2e/execution.spec.ts#L663) | Vincula resultados terminais à rodada reaberta sem código de saída | Passou | Passou |
| B24 | [Jornada B24](../../apps/desktop/tests/e2e/execution.spec.ts#L684) | Exibe indisponibilidade com lock órfão até chegar um relatório válido | Passou | Passou |
| B25 | [Jornada B25](../../apps/desktop/tests/e2e/execution.spec.ts#L698) | Registra a plataforma nativa e valida pt-br e a opção de inglês | Passou | Passou |

## Evidência complementar

- T025 passou em Windows e Debian. A CLI instalada aceitou o comando gerado pelo Desktop com `run --repo`. O conjunto também exercitou capacidades, parada, retomada, bloqueio global e reconciliação.
- T026 passou em Windows e Debian. A suíte Cargo verificou B01–B24, incluindo as quatro verificações de ocultação de segredos de B08. A matriz acima registra separadamente o aceite nativo de cada cenário.
- Os 52 testes de CLI e telemetria (`tests/test_cli.py` e `tests/test_telemetry.py`) passaram em Windows, incluindo a validação do UUID e a remoção da variável de ambiente antes da chamada de outros processos. A CLI local foi reinstalada e `evoharness capabilities --json` retornou `0.5.0`. Uma execução real em um repositório descartável gravou o UUID do Desktop em `desktop_run_id`.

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

## Revisão constitucional

| Princípio | Evidência revisada |
| --- | --- |
| I · Independência e agnosticismo | A invocação do Desktop passou no parser da CLI instalada em T025. B12 verifica a coexistência com a Skill sem iniciar outra execução. A entrega 001 registra a execução independente da Skill. |
| II · Contratos verificáveis | B04–B07, B09–B11 e B13 verificam compatibilidade, bloqueios e apresentação de evidência. B22–B24 verificam as classificações na reabertura. |
| III · Execução e continuidade | B12, B14–B17 e B18–B24 verificam exclusão global, parada, retomada, bandeja e continuidade. |
| IV · Preservação e consentimento | B01, B02, B06, B08 e B11, com migração e recuperação em T029. A confirmação de início usa a preparação vinculada à revisão. |
| V · Auditoria rastreável | B13 e B22–B24 vinculam progresso e histórico à rodada. A CLI valida o identificador recebido antes de incluir `desktop_run_id` na telemetria. |
| VI · Qualidade multiplataforma | B25 exige a jornada nativa nos dois sistemas e verifica idioma inicial e troca para inglês. |

O portão foi validado com 25 aprovações em Windows e 25 em Linux. Os relatórios JUnit locais em `.harness/t027-windows.xml` e `.harness/t027-linux-latest.log` registram uma propriedade por cenário.

Para reproduzir essa evidência, execute a partir da raiz `python -m pytest -q --junitxml=<arquivo> tests_desktop/test_t027.py` em cada plataforma. Em Linux, use a sessão gráfica virtual descrita no guia de validação.
