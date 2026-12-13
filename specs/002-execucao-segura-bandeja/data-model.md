# Modelo de dados locais · Entrega 002

Reutilizar a raiz local, a escrita atômica, o backup e a migração definidos na
entrega 001. Os novos documentos estendem a estrutura sem alterar os já publicados.

## Novos documentos

### `projects/<project-id>/execution-state.yaml`

Estado da execução ativa ou mais recente de um projeto. Um por projeto.

```yaml
kind: execution-state
schema_version: 1
project_id: <string>
run_id: <string | null>          # ID da execução corrente (nulo se terminada e limpa)
status: active | completed | failed | interrupted | unknown
started_at: <RFC 3339 | null>
finished_at: <RFC 3339 | null>
exit_code: <int | null>          # código de saída do processo
lock:
  pid: <int | null>              # PID do processo do app que iniciou
  cli_pid: <int | null>          # PID do processo CLI
  cli_started_at: <RFC 3339 | null> # criação do processo, confirma identidade com cli_pid
  project_id: <string>
  run_id: <string>
  started_at: <RFC 3339>
```

**Invariantes:**
- `status: active` exige `lock` presente e `lock.pid` não nulo.
- `status: completed`, `failed` ou `interrupted` exige `finished_at` comprovado. `exit_code` é nulo quando indisponível.
- `status: unknown` é o estado inicial ou após falha de reconciliação.
- O documento é gravado por substituição atômica (mesmo padrão da entrega 001).
- O índice preserva a identidade da rodada ao encerrar o app com "deixar rodando".

### Extensão dos perfis (`global-profile.yaml` / `local-profile.yaml`)

Novos campos no esquema do perfil, adicionados na versão 2 do esquema de perfil:

```yaml
kind: profile
schema_version: 2
scope: global | local
values:
  # Campos existentes da versão 1 (preservados)
  agent_cmd: <string | null>
  agent_model: <string | null>
  # ... demais campos existentes ...
  # Novos campos de execução (versão 2)
  timeout_sec: <int | null>           # substitui o limite base; null = padrão da CLI
  extend_timeout_sec: <int | null>    # segundos adicionais; null = padrão da CLI
  auto_calibration: <bool | null>     # habilita calibração automática; null = padrão
  task_delay_sec: <int | null>        # pausa entre tarefas em segundos; null = padrão
```

**Regra de migração 1→2:** Campos novos recebem `null` (padrão). Valores existentes
são preservados. A opção inativa é determinada pelo recálculo de compatibilidade
diante da CLI instalada, não pelo valor armazenado.

### `execution.lock` (arquivo raiz)

Lock durável global, um por vez. Presença indica execução ativa conhecida.

```yaml
kind: execution-lock
schema_version: 1
app_pid: <int>
project_id: <string>
run_id: <string>
cli_pid: <int | null>
cli_started_at: <RFC 3339 | null>
started_at: <RFC 3339>
```

**Invariantes:**
- No máximo um arquivo `execution.lock` válido por instalação do app.
- Permanece ao sair com "deixar rodando". É liberado após evidência de que a
  execução deixou de estar ativa, preservando o índice para consulta posterior.
- `cli_pid` e `cli_started_at` são registrados juntos ao iniciar a CLI. A consulta
  confirma ambos antes de atribuir atividade ao processo, mesmo se o PID for reutilizado.
- Se o app for encerrado abruptamente (crash, matar processo), o lock permanece.
  Na reabertura, o protocolo de reconciliação o usa como indicador.
- Gravado por substituição atômica.

## Invariantes de execução

1. **Lock global:** Não há mais de um `execution.lock` válido. O comando
   `start_execution` falha diante de atividade verificável da rodada registrada ou
   de outro projeto em modo Skill.
2. **Preservação de valores:** O perfil nunca é alterado pela execução. Opções
   incompatíveis permanecem no YAML como inativas.
3. **Segredos:** Nenhum segredo aparece em `execution-state.yaml` ou `execution.lock`.
4. **Evidência:** O `execution-state.yaml` é um índice do app. A fonte de verdade do
   estado é o processo (vivo ou código de saída) e os artefatos do EvoHarness
   (`run_log.json`, `runs/`, `state/`).

## Versão de esquema

O documento de perfil sobe de `schema_version: 1` para `2` na primeira entrega que
introduz os novos campos. A migração 1→2 é simples: adicionar campos ausentes com
`null`. O documento `execution-state.yaml` e `execution.lock` começam em versão 1.

## Retenção

O `execution-state.yaml` é um documento de estado corrente (não histórico). A
histórico de execuções fica nos artefatos do EvoHarness (`runs/`), sob controle
do EvoHarness. O app não aplica retenção aos artefatos externos.
