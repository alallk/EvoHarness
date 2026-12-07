# Contrato externo do EvoHarness · Entrega 002

## CLI — Extensões para execução

### Consulta de capacidades (estendido)

Reutilizar o contrato da entrega 001 (`evoharness capabilities --json`, contrato 1).
A lista de capacidades é aberta: o app reconhece os identificadores que conhece e
ignora os demais. Para esta entrega:

| Identificador | Significado | Efeito no app |
| --- | --- | --- |
| `init-repo:1` | Contrato de inicialização (entrega 001) | Habilita `init --repo` no assistente |
| `auto-calibration:1` | Calibração automática disponível (MEL-02.1) | App expõe a opção `auto_calibration` na configuração |
| `task-delay:1` | Pausa entre tarefas disponível (MEL-05) | App expõe a opção `task_delay_sec` na configuração |

Se `auto-calibration:1` ou `task-delay:1` não estiverem na resposta, as opções
correspondentes não são consideradas expostas, mesmo que o perfil armazenado tenha
valores. Os valores permanecem no YAML como inativos. O Desktop implementa
a detecção e o encaminhamento condicional. A CLI 0.5.0 deste repositório
anuncia apenas `init-repo:1`. Os testes das duas opções usam fixtures.

### Iniciar execução

O app invoca a CLI com os parâmetros resolvidos da precedência:

```
evoharness run --repo <caminho> [--timeout <sec>] [--extend-timeout <sec>]
  [--auto-calibration | --no-auto-calibration] [--task-delay <sec>]
  [--task <tarefa> | --tasks-file <arquivo> | --speckit]
```

**Regras:**
- Somente flags verificadas como compatíveis entram na invocação.
- `--timeout` ou `--extend-timeout` (inclusive `0`) suspende a calibração automática
  naquela rodada, se a opção estiver disponível.
- `--task-delay 0` desativa a pausa. Valores negativos são rejeitados na validação
  do app (não são encaminhados à CLI).
- O processo é iniciado com working directory no caminho do projeto.
- O Desktop envia o UUID da rodada em `EVOHARNESS_DESKTOP_RUN_ID`. A CLI 0.5.0
  valida o UUID e o grava em `desktop_run_id` na telemetria da rodada.
- No Windows: Job Object com `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`.
- No Linux: novo process group (`setpgid`).

### Parar execução

O app envia SIGINT ao grupo de processos no Linux e um evento de Ctrl+C
ao console dedicado da execução no Windows.

**Resultado esperado (documentado em `docs/fluxo-de-execucao.md`):**
- A CLI encerra o comando ativo e seus subprocessos.
- Para o lote.
- Grava o resumo em `.harness/run_log.json`.
- Sai com código 130.
- A tarefa ativa recebe estado `INTERRUPTED` e conta em `interrupted_tasks`.
- Aprovações anteriores continuam registradas.
- A tarefa interrompida permanece pendente.

**Durante pausa entre tarefas (MEL-05):**
- A espera é interrompida sem iniciar a próxima tarefa.
- Não há tarefa em `INTERRUPTED` (nenhuma estava ativa).
- O lote é marcado como interrompido.
- Tarefas concluídas antes da pausa permanecem aprovadas.
- Código de saída: 130.

### Verificar estado

O app verifica o estado da execução por:
1. **Atividade:** Confirmar identidade, vínculo com o projeto e vigência da rodada.
   Para a CLI iniciada pelo app, conferir PID e hora de criação do processo.
2. **Resultado terminal:** Usar registro terminal legível da rodada correspondente.
   O código de saída, quando disponível, complementa esse registro.
3. **Artefatos do EvoHarness:**
   - `.harness/run_log.json` — `criteria_results`, `attempts`, estado por tarefa.
   - `.harness/runs/` — rodadas arquivadas.
   - `.harness/state/` — estado do modo isolado (quando aplicável).

### Retomada

A retomada é delegada ao EvoHarness. O app invoca a CLI novamente com os mesmos
parâmetros do projeto. O EvoHarness lê a memória e o estado registrados e retoma
do ponto de trabalho (comportamento documentado em `docs/fluxo-de-execucao.md`,
seção "Retentativas e retomada").

**Evidência de retomada confirmada:** Processo vivo novamente + estado em
`run_log.json` mostrando continuidade (tentativas anteriores preservadas).

## Skill

Nesta entrega, o modo Skill mantém o mesmo comportamento da entrega 001:
- A execução de tarefas pela CLI permanece indisponível.
- Uma execução ativa verificável em modo Skill conta para o limite de 1 execução.
- Parada e retomada pelo app exigem contrato verificável com o EvoHarness.
- Sem contrato verificável, o app oferece apenas acompanhamento verificado.

A fonte de evidência da Skill permanece a mesma da entrega 001
(`.harness/desktop-skill-state.json`). Se o contrato for estendido para suportar
parada e retomada, a extensão será documentada nesta seção.

## Limitações e premissas

- A CLI 0.4.0 atual não anuncia `auto-calibration:1` nem `task-delay:1`.
  Esses identificadores entrarão quando MEL-02.1 e MEL-05 forem implementadas no
  núcleo. O plano de teste usa uma CLI simulada para o caminho positivo.
- O app não altera arquivos do EvoHarness. A execução, a parada e a retomada
  são operações da CLI. O app apenas invoca, monitora e verifica.
- O `run_log.json` pode não ser atualizado em tempo real entre tarefas. O app
  trata a ausência de dado como indisponibilidade, não como ausência de execução.
