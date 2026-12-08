# Benchmark de prompts

Use o benchmark quando mudar prompts, contexto, política de retentativas ou modelo. A suíte Python cobre o fluxo determinístico com um agente simulado a cada mudança. O benchmark roda a mesma CLI com os modelos configurados e mede o resultado de ponta a ponta.

## Cenários

Cada rodada cria um repositório Git descartável para a tarefa de normalizar rótulos em Python. Cada variante recebe a mesma árvore inicial, o mesmo enunciado e os mesmos limites. A tarefa só conta como aprovada quando o EvoHarness a aprova e uma verificação independente confirma o comportamento no código integrado. Essa verificação fica fora do repositório entregue ao agente.

| Cenário | Estado inicial | Caminho esperado |
| --- | --- | --- |
| `acceptance-ready` | O teste pronto executa e falha na asserção. | Implementar e passar no teste. |
| `repair-import` | O teste pronto encontra uma importação ausente e sinaliza erro de execução com código 2. | Corrigir o teste na fase de diagnóstico, observar a falha funcional e implementar. |
| `author-acceptance` | A tarefa descreve o comportamento e indica o arquivo de produção. | Criar um aceite funcional, observar a falha e implementar. |

O teste de regressão da CLI também cobre uma importação ausente **em um aceite recém-criado**. Ele verifica se a rodada seguinte recebe o erro e preserva o teste enquanto corrige o import. A suíte existente exercita ainda a recuperação de uma resposta JSON inválida após edição. [Regressões de execução isolada](../tests/test_isolated.py)

## Executar

Instale cada revisão do EvoHarness em um ambiente Python próprio e use identificadores que incluam a revisão exata. Prepare previamente o provedor e mantenha iguais o modelo, as permissões, as ferramentas e as opções de inferência para cada par. Execute sem outras cargas concorrentes no provedor quando possível. O exemplo usa o template de comando do OpenCode usado na configuração do EvoHarness. Substitua os nomes dos modelos pelos identificadores aceitos no seu ambiente.

Se os provedores estiverem em um `opencode.json` local, aponte `OPENCODE_CONFIG` para o arquivo absoluto. Os repositórios temporários do benchmark herdam essa variável. Confira os IDs com `opencode models --standalone` antes de executar a matriz.

```powershell
$env:OPENCODE_CONFIG = (Resolve-Path .\opencode.json).Path
opencode models --standalone

python -m venv 'C:\evo-bench\base'
python -m venv 'C:\evo-bench\candidate'
$base = 'C:\evo-bench\base\Scripts\python.exe'
$candidate = 'C:\evo-bench\candidate\Scripts\python.exe'
& $base -m pip install 'C:\caminho\para\checkout-base'
& $candidate -m pip install 'C:\caminho\para\checkout-candidato'

$qwen9 = 'opencode run --standalone --model provedor/qwen-9b < "{prompt_file}"'
$qwen27 = 'opencode run --standalone --model provedor/qwen-27b < "{prompt_file}"'

python benchmarks/prompt_benchmark.py run `
  --variant base-SHA $base --variant candidate-SHA $candidate `
  --agent qwen-9b $qwen9 --agent qwen-27b $qwen27 `
  --scenario repair-import --repeat 3

python benchmarks/prompt_benchmark.py compare .harness/benchmarks/results.jsonl
```

Use uma repetição para diagnóstico inicial. Para a matriz completa, omita `--scenario`. O script executa uma rodada por vez e inverte a ordem nas repetições pares. Por padrão cada chamada do agente tem 180 segundos, cada validação tem 30 segundos e cada rodada tem até três tentativas. Os parâmetros `--timeout`, `--validation-timeout` e `--attempts` permitem repetir a comparação com outros limites.

## Guardar e comparar resultados

O arquivo `.harness/benchmarks/results.jsonl` é incremental e ignorado pelo Git. Cada linha registra uma rodada com sessão, variante, versão, modelo, cenário, limites, aprovação, duração, chamadas e etapas de falha. O script registra rodadas reprovadas e continua a matriz. Para uma comparação que precisa durar, guarde uma cópia do JSONL com o resultado da decisão no local compartilhado pela equipe. O comando `compare` aceita vários arquivos e agrupa protocolos e limites iguais. Use um único processo por arquivo de saída.

Compare primeiro as **aprovações sobre o total**. Compare em seguida a mediana do tempo das rodadas aprovadas e as chamadas por aprovação, que incluem o custo das rodadas malsucedidas. O tempo até a primeira edição é aproximado, por amostragem de mudanças no código ou nos testes a cada 250 ms. Uma edição feita e revertida entre amostras pode escapar da medição. Os limites atingidos pelo EvoHarness aparecem separadamente. Para investigar timeouts internos do provedor, use `--artifacts .harness/benchmarks/artifacts` e consulte o log da rodada.

O campo `tokens` fica vazio porque a telemetria atual da CLI não fornece contagens confiáveis e comparáveis entre provedores. O resumo não faz estimativas a partir de caracteres. Os artefatos opcionais incluem worktrees e logs locais. Compartilhe somente resultados que tenham sido revisados.

## Reexecutar a verificação automatizada

```powershell
python -m pytest -q tests/test_prompt_benchmark.py tests/test_isolated.py
```
