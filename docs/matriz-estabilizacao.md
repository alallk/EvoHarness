# Matriz de estabilização da versão 1.0

Use esta matriz para comparar exclusivamente a CLI, o núcleo e os adaptadores do EvoHarness com o mesmo conjunto de decisões observáveis. A referência de 27/12/2026 é `b5adffcda3ce9d2a65218879d1435beda254f232`. A [decisão de candidatura](estabilizacao-1.0.md) depende dos resultados e das lacunas, inclusive da cobertura da MEL-13.

## EST-01 · Responsabilidades e pontos de atenção

| Componente | Responsabilidade observada | Decisão para a estabilização |
| --- | --- | --- |
| `harness.py` e fontes | Selecionar tarefas, opções e perfis | Manter três entradas para o mesmo laço. Exercitar as entradas separadamente. |
| `core/loop.py` | Separar etapas, consumir evidências, decidir retentativas e encaminhar a revisão | `_attempt_round` ocupa 779 linhas nesta revisão. Evitar acrescentar novas políticas de recuperação até caracterizar suas transições. O tamanho é um risco de manutenção, sem prova de defeito. |
| `core/isolated.py` | Coordenar a publicação e a retomada | `execute_task` ocupa 396 linhas. A integração normal e a retomada fazem verificações semelhantes. Preservar os dois caminhos e verificar que ambos recusam divergência. |
| `core/retry_memory.py`, `core/candidates.py` e laço | Selecionar evidência histórica, revalidar outra execução e restaurar progresso da etapa | Manter as três decisões distintas. Uma observação de prompt não autoriza publicação. |
| `adapters/task_acceptance.py` e leitores | Interpretar formatos e devolver evidência ao núcleo | Manter a comparação de nomes TAP no leitor. Não adicionar exceções para identificadores do Bomber. |
| `core/installer.py` e `core/profiles.py` | Configurar comandos e perfis específicos de provedores | Há conhecimento do OpenCode em ambos. Não mover política de sessão para o laço. Uma extração futura precisa preservar comandos personalizados. |

## EST-02 · Casos fixos

As referências da CLI usam arquivos em `tests/`. O nome de função sem parâmetros abrange todas as variantes coletadas. Para cada revisão, guardar o relatório de execução com os identificadores e a saída de cada falha.

| Fluxo | Evidência principal | Resultado exigido |
| --- | --- | --- |
| Instalação e configuração | `test_installer.py` e `test_profiles.py` | Migrar sem perder comentários nem personalizações. Recusar esquema futuro sem gravar. |
| Seleção | `test_source.py`, `test_cli.py` | Ler tarefa direta, YAML e Spec Kit. Respeitar dependências e marcar só o item aprovado. |
| Recuperação do aceite | `test_acceptance_recovery.py` e `test_tap_acceptance.py` | Distinguir erro de execução de falha funcional. Recusar remoção de cenário e revisão sem evidência. |
| Entradas textuais | `test_declarative_acceptance.py` | Cada entrada ausente deve ser detectada, inclusive quando a regressão geral passa. |
| Aceite e implementação | `test_mel21_matrix.py`, `test_prompt_benchmark.py`, `test_decomposition.py` | Python, Node e TypeScript distinguem sucesso, falha funcional, erro de execução, indisponibilidade e ausência. Validar cada critério antes de avançar. |
| Envelope e escopo | `test_isolated.py`, `test_isolated_policy.py` | Limitar tentativas com formato inválido. Bloquear alterações fora do escopo e recusa de revisão humana obrigatória. |
| Git e publicação | `test_checkout_validation.py`, `test_candidate_reuse.py`, `test_progress_recovery.py` | Restaurar perda estrita de progresso. Revalidar candidata compatível. Recusar checkout divergente e concluir após reparo. |
| Tempo e interrupção | `test_isolated.py`, `test_cli.py`, `test_validation_outcome.py` | Preservar a implementação após timeout e verificar o checkpoint antes da retomada. Distinguir interrupção de sucesso. |
| Auditoria e manutenção | `test_auditor.py`, `test_learning.py`, `test_reset.py`, `test_telemetry.py` | Manter diagnóstico, exigir aprovação de orientação e limitar a limpeza aos dados próprios. |

### Casos independentes de produto

Execute [o benchmark](../benchmarks/stabilization.py) em repositórios temporários. O agente simulado recebe uma chamada e um orçamento de uma tentativa. Não há modelo externo. Em Python e TypeScript, criar a operação de dobro, corrigir um cálculo incorreto e renomear a operação preservando o nome anterior. O aceite inicial deve falhar. Exigir aprovação, apenas um arquivo de produto alterado, checkout limpo, nova execução do aceite e um valor negativo fora do exemplo. Em TypeScript exigir também `tsc --noEmit --strict`.

A primeira versão experimental teve cinco aprovações em sete casos. Em duas entradas Python, a importação falhou antes de uma asserção. A CLI iniciou diagnóstico e o agente simulado editou o produto. A matriz revisada preserva essas duas entradas e exige `BLOCKED`, `diagnostic`, `agent_scope`, mesmo commit e checkout limpo. Nos seis casos funcionais, verifica a existência da API antes de usá-la. O nono caso usa o runner real do Node para comparar nomes TAP. Exige aceitar a correção com nome estável e recusar a renomeação. Não comparar a taxa da versão experimental com a da revisada.

## EST-03 · Como repetir a medição

Na raiz do repositório no Windows, use Python `3.14.6`, pytest `9.2.0`, coverage.py `7.18.1`, Git `2.56.1.windows.2`, Node `24.22.1`, TypeScript `5.9.3` e a CLI do mesmo código em teste. Nesta revisão, alguns testes encontram o compilador `tsc` em `apps/desktop/node_modules/typescript/bin/tsc`. Eles verificam código TypeScript em projetos temporários. A matriz dispensa a compilação da interface visual e a sessão gráfica. O exemplo usa uma pasta inédita para não misturar dados de outras medições.

```powershell
$dir = New-Item -ItemType Directory -Path (Join-Path $PWD (".harness/est-" + [guid]::NewGuid()))
$env:COVERAGE_FILE = Join-Path $dir '.coverage'
python -m coverage run --parallel-mode -m pytest tests -q --junitxml="$dir/cli.xml"
python -m coverage combine --keep "$dir"
python -m coverage json -o "$dir/coverage.json"
python -m coverage report --fail-under=100
Remove-Item Env:COVERAGE_FILE
python -m pytest benchmarks/stabilization.py -q --junitxml="$dir/matrix.xml"
```

O exemplo executa a CLI em série. Na rodada de referência, a lista de `python -m pytest tests --collect-only -q` foi dividida em seis grupos intercalados de 105 identificadores. Cada grupo usou `--parallel-mode`, `-p no:cacheprovider` e XML próprio. O resultado de cobertura une apenas os seis grupos e os subprocessos instrumentados. Os nove casos externos ficam fora da medição de cobertura. O retorno `2` de `coverage report --fail-under=100` registra a meta pendente e não invalida os testes aprovados.

Para conferir a coleta, filtre as linhas iniciadas pelo diretório da suíte seguido de barra e que contenham `::`. Concatene em ordem, em UTF-8, com LF após cada linha. A identificação SHA-256 da CLI foi `271f4324d53b44c2a80ac8fbf6ba80ea0a264f3ca4fe0b2a376f0d07782d0f59`. Uma mudança nesse conjunto exige explicar a diferença antes de comparar taxas.

### Rodada da versão `0.42.4`

O [inventário da MEL-13](cobertura-cli.md#resultado-da-mel-13-em-28122026) registra os 978 casos da CLI e a aprovação dos nove casos fixos. A expansão acrescentou 251 casos à referência `55259d5`. Para conferir `coleta_sha256` no arquivo de evidência dessa versão, ordene os identificadores de `tests/` em ordem lexicográfica pelo código Unicode antes de concatenar as linhas. A referência histórica acima usa a ordem original da coleta.

### Cobertura por risco

O [inventário da medição](evidencias/estabilizacao-b5adffc.json) contém contagens por módulo de testes, linhas e pares de origem e destino sem cobertura em cada arquivo de produção. Destinos negativos representam saída de uma função ou de outro bloco na convenção de coverage.py. Os números das linhas correspondem à revisão de referência.

| Componente | Linhas sem cobertura | Decisões sem cobertura | Prioridade de revisão |
| --- | ---: | ---: | --- |
| `core/isolated.py` | 74 | 65 | 1 · Integração e retorno após interrupção |
| `core/loop.py` | 98 | 73 | 2 · Falha durante o reparo, mudança de fase e limites |
| `harness.py` | 61 | 52 | 3 · Configuração e saída da CLI |
| `core/profiles.py` | 63 | 47 | 4 · Escolha de perfil e preservação do YAML |
| Outros 49 arquivos | 328 | 253 | 5 · Priorizar leitura das fontes e seleção de candidatas |
| **Total** | **624** | **490** | |

A primeira tarefa de cobertura deve exercitar `resume_execution` e `_resume_partial`. Somadas, essas funções têm 33 linhas e 37 decisões sem cobertura. Para cada caso, conferir o resultado público, o diário, a árvore preservada e se a origem foi alterada. Não inferir um defeito a partir de uma linha descoberta.

### Limite da evidência da T011

A reprodução independente alterou somente o comportamento do agente simulado de `test_recurring_failure_protects_product_and_requires_evidence[removed]` em cópia temporária. Em vez de excluir o segundo cenário, o QA corrigiu a asserção e trocou apenas o título de `T01-C01: total` para `T01-C01: result`. O produto original ficou intacto. A última falha foi `agent_scope`, o diário terminou em `partial` com fase `test_first` e a seleção automática recusou a árvore. A opção `--continue-implementation` exige fase `implementation`. A retomada simples chamou o agente de testes, que na simulação só sabia atender ao pedido de revisão. Isso não demonstra que uma retomada simples sempre falha.

O leitor exige o nome anterior e a mensagem não identifica o par de títulos divergente. A recuperação guiada de uma implementação e a retomada após rejeição de QA são contratos diferentes. A [reprodução complementar](../tests/test_qa_resume.py) testa a retomada com um agente capaz de corrigir a asserção sem renomear o caso. Execute `python -m pytest -q tests/test_qa_resume.py`. Em `b5adffc`, a retomada usava a árvore já corrigida e registrava quatro resultados `PASSED` ao buscar a falha inicial. Em `0.42.1`, a regressão da CLI cobre tanto a recuperação sobre a base original quanto o bloqueio de nova renomeação. A versão `0.42.2` acrescenta ao mesmo arquivo dois casos de nova execução com teste reutilizado. Eles exigem investigação na terceira falha igual, nova prova na base e revalidação da implementação. Os nove casos da matriz fixa continuam separados. O [histórico da T011](historico-de-problemas.md#recorrência-da-mel-23-na-t011-em-27122026) detalha a simulação adicional com as árvores do Bomber.
