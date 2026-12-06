# Guia de validação da entrega 002

## Preparação

Reutilizar o ambiente da entrega 001: Windows com WebView2 e Linux com WebKitGTK
e ambiente gráfico. Instale Rust, Node.js e npm conforme os arquivos de versões.
Prepare Python e Git compatíveis com o EvoHarness. Use repositórios temporários
sem credenciais reais e uma raiz de dados descartável.

Para a CLI de teste com capacidades futuras, criar um script que simula
`evoharness capabilities --json` anunciando `auto-calibration:1` e `task-delay:1`.
Para o caminho negativo, usar a CLI 0.4.0 atual (que anuncia apenas `init-repo:1`).

Após a implementação, execute de `apps/desktop`:

```sh
npm ci
npm run typecheck
npm run test
cargo test --locked --manifest-path src-tauri/Cargo.toml
npm run test:e2e
npm run tauri dev
```

## Contrato com executáveis

Configurar:
- `EVOHARNESS_DESKTOP_TEST_CLI` — CLI com capacidades completas (simulada ou real
  com MEL-02.1 e MEL-05).
- `EVOHARNESS_DESKTOP_TEST_LEGACY_CLI` — CLI 0.4.0 sem `auto-calibration` e
  `task-delay`.
- `EVOHARNESS_DESKTOP_TEST_PAUSE_CLI` — CLI que aplica pausa entre tarefas
  (para testar parada durante pausa).

```sh
cargo test --locked --manifest-path src-tauri/Cargo.toml --test execution_contract -- --ignored
npm run test:e2e
```

## Matriz de evidências

| Cenários | Camadas | Evidência esperada |
| --- | --- | --- |
| B01–B02 | Integração Rust e E2E | Perfil global como fonte inicial, cópia na primeira ativação local, valores independentes após alternar escopo e reabrir. |
| B03 | Unitário Rust e E2E | Resumo mostra valor efetivo, origem e encaminhamento para cada opção. Precedência explícita > local > global > padrão. |
| B04 | Integração Rust | Flags compatíveis detectadas e explicadas. Timeout, extend-timeout e, quando anunciados, calibração e pausa. |
| B05 | Unitário e E2E | Parâmetro inválido, dependência ausente ou combinação incompatível bloqueiam o início com explicação. Sem invocação da CLI. |
| B06 | Unitário e E2E | Opção incompatível preservada no YAML, sinalizada inativa, fora do resumo encaminhado e da prévia. |
| B07 | Integração Rust | CLI não utilizável ou compatibilidade não verificável: nenhuma opção sem verificação, início bloqueado. |
| B08 | E2E | Prévia com comando completo, segredos ocultos. Geração sem iniciar. Início só após confirmação explícita. |
| B09 | Unitário e E2E | Com `auto-calibration:1`: opção exposta, tempo explícito suspende calibração na prévia. Sem o identificador: sem controle, valores inativos. |
| B10 | Unitário e E2E | Com `task-delay:1`: opção com validações (inteiros, 0 desativa, negativos rejeitados). Prévia indica efeito no lote. |
| B11 | Integração Rust | Mudança de compatibilidade: incompatíveis ficam inativas com valores preservados, compatíveis continuam inativas até ação explícita. |
| B12 | Integração Rust e E2E | Execução ativa em um projeto bloqueia início em qualquer outro. Acesso direto ao acompanhamento. |
| B13 | Integração Rust e E2E | Acompanhamento mostra apenas dados com evidência. Sem evidência = indisponível. |
| B14 | Contrato nativo e E2E | Parada durante chamada ativa: tarefa `INTERRUPTED`, código 130, aprovações preservadas. App marca concluída só após verificação. |
| B15 | Integração Rust | Parada sem resultado verificável: app não marca concluída, mostra estado não verificado. |
| B16 | Contrato nativo e E2E | Parada durante pausa: lote interrompido, sem nova tarefa, concluídas preservadas, sem `INTERRUPTED`. |
| B17 | Contrato nativo e E2E | Retomada delegada ao EvoHarness. App confirma pelo resultado verificável. |
| B18 | E2E nativo | Fechar janela mantém app na bandeja. Reabrir retoma acompanhamento. |
| B19 | E2E nativo | Diálogo de saída com três escolhas. Cancelar mantém app aberto. |
| B20 | E2E nativo | "Deixar rodando" encerra o app, execução continua. |
| B21 | E2E nativo | "Parar e aguardar" sem verificação: não afirma sucesso, volta à escolha. |
| B22 | Integração Rust e E2E | Reabrir com execução ativa verificável: retoma acompanhamento. |
| B23 | Integração Rust e E2E | Reabrir com resultado terminal verificável: mostra no histórico. |
| B24 | Integração Rust e E2E | Reabrir com verificação inconclusiva: exibe indisponível. |
| B25 / CS-07 | Matriz nativa Windows + Linux | Fluxos críticos (parada, reconciliação, segredos, confirmação) em ambos os sistemas. Primeira abertura em pt-BR, opção en. |

## Registro de evidência

Registre por cenário: sistema operacional, versão da CLI, fonte da evidência
(teste, arquivo, saída), procedimento, resultado observado e referência à saída
sanitizada. Falha ambiental exige diagnóstico e repetição antes da aprovação.

## Critérios de bloqueio

- Qualquer cenário B14, B16, B22–B24 sem evidência em **ambas** as plataformas
  bloqueia a aprovação.
- A parada segura sem verificação (B15, B21) deve ser exercitada em pelo menos
  um cenário real (CLI que não responde ao sinal ou demora além do timeout).
- Em B12, testar o bloqueio entre Skill e CLI e após sair com "deixar rodando".
- Em B23, verificar o resultado vinculado à rodada após reabrir sem código de saída.
- Em B24, testar lock presente sem processo correspondente e sem artefatos legíveis.
