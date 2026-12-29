# Avaliação do contrato compartilhado entre planner, QA e desenvolvedor

O objetivo é descobrir se uma interface pública definida durante o planejamento aumenta a quantidade de tarefas entregues corretamente e reduz o custo por entrega. Este roteiro é uma proposta experimental. O [experimento de 14/12/2026](plano-de-validacao-modelos-locais.md#experimento-de-contrato-compartilhado-em-14122026) mostrou que os agentes usaram o mesmo nome de função, mas nenhuma variante concluiu o fluxo completo. Os resultados isolados servem de referência.

## Como acompanhar

**Progresso de 4/15. CT05 em aberto. O melhor resultado foi 6/10, abaixo da meta de 9/10.** Cada pedido autoriza uma unidade. Ao terminar, registrar o resultado, explicar a decisão e aguardar o próximo pedido, mesmo quando os testes passarem.

Antes de implementar, registrar a hipótese, a entrada, o comportamento esperado e o que invalidaria a hipótese. Implementar e testar apenas a unidade solicitada. Separar testes determinísticos do EvoHarness de experimentos com o modelo. Ao encontrar um defeito, seguir o [histórico de problemas](historico-de-problemas.md) e acrescentar um caso de regressão na correção. Uma falha em etapa anterior torna inconclusiva a avaliação da etapa seguinte.

Marcar a caixa somente quando houver evidência do critério da linha. Em caso de falha, manter a unidade aberta e propor a menor correção ou um novo experimento. Registrar cada rodada sem apagar as anteriores. Qualquer mudança de meta vale apenas para rodadas futuras.

## Lista de execução

| Feita | ID | Unidade | Evidência para concluir |
|---|---|---|---|
| [x] | CT01 | [Definir o contrato público mínimo](contrato-publico-minimo.md) | Um exemplo válido e exemplos incompletos ou contraditórios permitem explicar o que QA e desenvolvedor receberão. |
| [x] | CT02 | Preparar dez tarefas independentes | Cada tarefa tem base reproduzível, requisitos identificados e verificação independente dos agentes. |
| [x] | CT03 | Criar o validador de contratos | Testes distinguem estrutura inválida, requisito ausente, contradição e contrato válido. |
| [x] | CT04 | Criar o executor de uma unidade | Uma execução simulada salva entradas, resultado e métricas sem alterar o projeto original. Uma repetição mantém o histórico. |
| [ ] | CT05 | Avaliar o planner local | Pelo menos 9 de 10 contratos válidos em até três chamadas por tarefa, incluindo correções. |
| [ ] | CT06 | Avaliar o QA com código existente | O teste rejeita o comportamento defeituoso, aceita a referência correta e preserva o produto. |
| [ ] | CT07 | Avaliar o QA com módulo novo | Distinguir ausência prevista do módulo de erro no teste. Confirmar a asserção em versões correta e defeituosa. |
| [ ] | CT08 | Avaliar mudanças de interface, erros e dependências | Testes de caixa-preta cobrem limites, entradas inválidas, exceções e dependências externas controladas. |
| [ ] | CT09 | Avaliar o desenvolvedor isoladamente | Cumpre o contrato, passa no aceite congelado, na verificação independente e na regressão. |
| [ ] | CT10 | Recuperar erros de teste | Erro de sintaxe e uso de API inexistente do runner voltam ao QA com a evidência específica. |
| [ ] | CT11 | Recuperar erros de implementação | Defeito funcional e regressão voltam ao desenvolvedor com a candidata preservada e testes intactos. |
| [ ] | CT12 | Recuperar contrato inconsistente | O planner recebe a contradição, revisa o contrato e o Evo revalida as evidências afetadas. |
| [ ] | CT13 | Recuperar recusas e ausência de edição | Distinguir permissão negada, arquivo indevido e declaração sem alteração. Conferir orientação e saldo de tentativas. |
| [ ] | CT14 | Comparar os dois fluxos completos | Executar os dez cenários nas duas variantes e publicar os resultados pareados, inclusive bloqueios e custos. |
| [ ] | CT15 | Validar no Bomber e decidir | Repetir em cópias isoladas da mesma base, comparar com CT14 e decidir se o fluxo deve ser adotado, revisado ou descartado. |

## O que cada etapa avalia

### Planejamento e preparação — CT01 a CT05

O planner define o contrato. O QA escreve o teste e o desenvolvedor implementa. O EvoHarness valida cada transição. O contrato deve ligar cada requisito à unidade e registrar arquivo ou ponto de entrada, interface pública, entradas, saídas, efeitos observáveis, erros, restrições e critérios de aceite. Indicar decisões ausentes. Preservar a versão aceita para todas as chamadas seguintes. Evitar fornecer código de solução aos agentes.

Usar um único formato de resposta por chamada. Registrar se o planner precisou corrigir a estrutura ou o significado. Conferir a cobertura contra os requisitos originais. Uma resposta bem formada pode omitir uma obrigação. Se a verificação semântica for inconclusiva, registrar a dúvida e excluir o caso da contagem de aprovações. A meta de 9 em 10 é experimental.

Os dez cenários devem incluir função nova, função defeituosa, interface nova, interface alterada, transformação de dados, limites, exceção, dependência externa, efeito observável e preservação de comportamento anterior. O núcleo continua independente de tecnologia. Os projetos de teste usam os respectivos comandos nativos.

### Teste e implementação — CT06 a CT09

Fixar um contrato válido e entregar ao QA apenas o contexto relevante. Aplicar o padrão de preparação, execução e verificação. Conferir comportamento público sem acessar estado privado. No laboratório, manter fora do contexto do modelo uma referência correta e uma variante com defeito conhecido. Exigir que o teste passe na primeira e falhe na segunda pelo motivo previsto. Um erro de importação isolado deixa a validação funcional pendente.

Entregar ao desenvolvedor o mesmo contrato e os testes aprovados. Comparar os arquivos protegidos antes e depois. Registrar separadamente a execução dos testes do QA, da verificação independente e da regressão. Uma validação de sintaxe sozinha não comprova entrega.

### Recuperação — CT10 a CT13

Introduzir uma falha por vez em cenário genérico. Conferir no diário o agente escolhido, o motivo, a orientação enviada, os arquivos preservados, o consumo do orçamento e a revalidação. Testar recuperação com saldo e encerramento ao esgotá-lo. Manter as permissões. Um erro recuperável deve gerar uma oportunidade de correção dentro do limite configurado.

### Comparação e decisão — CT14 e CT15

Comparar o fluxo atual e a variante com contrato mudando apenas a estratégia de planejamento e compartilhamento. Fixar commit inicial, modelo, perfis, ambiente, limites, comandos e verificação externa. Usar sessões novas e cópias limpas. Executar sequencialmente, alternando a ordem das variantes. Registrar repetições antes de iniciar. Na comparação completa, incluir todas as chamadas do planner. Identificar separadamente qualquer ensaio que reutilize um plano ou contrato.

Contar como entrega apenas a tarefa aprovada em todos os critérios, na verificação independente e na regressão, sem alteração indevida. Comparar aprovações, tentativas por etapa, duração, tokens, recusas, intervenções humanas e regressões. Dividir o tempo e os tokens totais da variante, inclusive tentativas malsucedidas, pelo número de entregas corretas. Sem entregas, o custo por entrega fica indefinido. Sem telemetria, registrar a métrica como indisponível.

Priorizar entregas corretas sem regressões. Com aprovação equivalente, comparar o custo por entrega. Se os resultados divergirem entre cenários ou faltarem dados, registrar a limitação antes de recomendar mudança no padrão. O teste no Bomber depende de pedido específico para CT15.

## Evidências e decisões por unidade

O [executor da CT04](#como-executar-uma-simulação) seleciona um cenário por vez e salva uma linha JSON por rodada em `.harness/benchmarks/contratos/resultados.jsonl`. Cada rodada tem uma pasta própria com os arquivos de entrada e o resultado.

| Data | Unidade | Hipótese ou mudança | Evidência e resultado | Decisão e próximo pedido |
|---|---|---|---|---|
| 14/12/2026 | Preparação | Separar avaliação por etapa | Experimento anterior inconclusivo para o fluxo completo. Roteiro registrado. | Aguardar CT01. |
| 14/12/2026 | CT01 | Definir uma interface compartilhada por unidade | [CT01-01](contrato-publico-minimo.md) confirmou as três decisões esperadas na revisão documental. | Concluído. Aguardar pedido de CT02. |
| 14/12/2026 | CT02 | Separar a avaliação do relato do agente | CT02-01 confirmou dez referências e dez defeitos em duas rodadas. | Concluído. Aguardar pedido de CT03. |
| 14/12/2026 | CT03 | Avaliar a proposta contra requisitos independentes | CT03-01 confirmou os cinco estados e 395 testes da CLI passaram em seis grupos. | Concluído. Aguardar pedido de CT04. |
| 14/12/2026 | CT04 | Simular um cenário sem alterar a base | CT04-01 preservou as duas rodadas de T06 e os 47 arquivos de origem. Os 416 testes da CLI passaram em seis grupos. | Concluído. Aguardar pedido de CT05. |
| 14/12/2026 | CT05 | Medir a produção de contratos pelo planner local | [CT05-01](#resultado-ct05-01) obteve 1/10 em 29 chamadas. | Meta não atingida. Repetir com protocolo alternativo. |
| 14/12/2026 | CT05 | Comparar contratos por comportamento | [CT05-02](#resultado-ct05-02) obteve 0/10 em 30 chamadas. | Manter CT05 aberta. |
| 14/12/2026 | CT05-03 | Reavaliar as 30 respostas salvas | [Auditoria](#resultado-ct05-03) encontrou 16 respostas revisáveis em oito cenários. | Concluída. CT05 continua aberta. |
| 14/12/2026 | CT05-04 | Separar origem e proposta | [72 testes focados](#resultado-ct05-04) e conferência das dez bases. | Concluída. |
| 14/12/2026 | CT05-05 | Avaliar o protocolo v3 | [6/10 em 20 chamadas](#resultado-ct05-05). | Rodada concluída. Manter CT05 aberta. |
| 14/12/2026 | CT05-06 | Comparar revisões e a execução real | [Cinco pares e T007](#resultado-ct05-06). | Análise concluída. Priorizar contexto e diagnóstico antes de experimentar correções parciais. |
| 14/12/2026 | CT05-07 | Explicar o bloqueio por tamanho | [Teste de regressão e conferência da T007](#resultado-ct05-07). | Diagnóstico concluído. Política de retentativas preservada. |
| 14/12/2026 | CT05-08 | Resolver documentos da tarefa | [Teste do pedido do QA](#resultado-ct05-08) com referências locais, ambíguas e externas. | Concluída. O efeito no modelo local segue sem medição. |
| 15/12/2026 | CT05-09 | Retentar após violações do QA | [Recuperação e esgotamento](#resultado-ct05-09). | Concluída para os casos observados. |
| 15/12/2026 | CT05-10 | Medir as retentativas locais | [Resultado da T007](#resultado-ct05-10). | Medição concluída sem aprovação. |
| 15/12/2026 | CT05-11-01 | Localizar a rejeição após CT05-10 | [Fluxo atual](#resultado-ct05-11-01). | Concluída. |
| 15/12/2026 | CT05-11-02 | Reproduzir a decisão após CT05-11-01 | [Quatro cenários](#resultado-ct05-11-02). | Concluída. Correção pendente. |
| 15/12/2026 | CT05-11-03 | Classificar símbolos após CT05-11-02 | [Plano registrado](#resultado-ct05-11-03). | Implementada. |
| 15/12/2026 | CT05-11-04 | Classificar a evidência após CT05-11-03 | [Resultado do teste](#resultado-ct05-11-04). | Implementada. |
| 24/12/2026 | CT05-11-05 | Prioridade alta após CT05-11-04. Identificar o tipo ausente sem atribuir dependências alheias ao contrato. | [Diagnósticos do TypeScript](#resultado-ct05-11-05). | Implementada para importações explícitas de tipos. |
| 24/12/2026 | CT05-11-06 | Prioridade alta após CT05-11-05. Liberar a implementação somente com evidência da ausência prevista. | [Teste na CLI](#resultado-ct05-11-06). | Implementada para tipos novos. |

Em cada linha nova, incluir o comando ou procedimento, versão, modelo, cenário, identificador da rodada, resultado esperado e observado, métricas disponíveis e referência aos artefatos. Explicar em linguagem simples o que aprendemos e qual decisão a evidência permite tomar.

## CT01 — Hipótese e procedimento

Em 14/12/2026, antes de definir o formato, escolhemos a tarefa de pontuação do experimento anterior. A hipótese é que QA e desenvolvedor consigam identificar a mesma operação e os resultados esperados usando um único contrato sem código de solução. A conferência deve distinguir um contrato utilizável, uma decisão ausente e duas regras incompatíveis. Se o leitor precisar adivinhar a interface ou se dois resultados incompatíveis puderem ser aceitos para a mesma entrada, revisar o formato antes de avançar.

### Resultado CT01-01

Na versão 0.23.0, sem chamar um modelo, extraímos os três blocos JSON do documento com Python e lemos cada um com `json.loads`. Conferimos os campos de acesso, as referências a `C01`, `C02` e `C03`, a pergunta em aberto e os resultados conflitantes. A leitura manual do contrato utilizável indicou a mesma exportação nomeada `scoreLimit` para os dois agentes. Os pares de entrada e saída esperados são `−1 → 0`, `0 → 0`, `1,25 → 1,25`, `100 → 100` e `101 → 100`. Uma string exige `TypeError`.

O exemplo incompleto omite o acesso. O contraditório exige tanto 100 quanto `RangeError` para 101. Ambos exigem revisão. Esse resultado valida a explicação do formato. A detecção automática e a adesão dos agentes continuam pendentes para as unidades seguintes.

## CT02 — Hipótese e procedimento

Em 14/12/2026, antes da preparação, definimos a hipótese de que dez bases isoladas permitem avaliar entregas sem confiar no relato do agente. Cada entrada terá uma tarefa com critérios identificados e um projeto mínimo. Em cada cenário, o verificador externo deverá aprovar uma referência correta e reprovar uma variante executável com defeito conhecido por uma asserção do critério esperado. Repetir em cópias limpas. Erro de carga, dependência ausente, resultado variável ou acesso à solução na base invalidam a conferência.
### Resultado CT02-01 — Dez tarefas independentes

Em 14/12/2026, preparamos cinco projetos Python e cinco projetos JavaScript em [benchmarks/contracts](../benchmarks/contracts/). O objetivo é descobrir se o agente entrega o comportamento pedido mesmo quando o teste que ele próprio criou é insuficiente. Usamos o leitor de tarefas da CLI em modo estrito, com inferência de critérios, e identificamos uma tarefa com `C01` e `C02` em cada projeto. Os identificadores são locais ao cenário. T01 simplifica o exemplo da CT01 para um arquivo na raiz e dois critérios. O nome da função continua livre.

| Cenário | O que a tarefa exige | Defeito detectado | Critério |
|---|---|---|---|
| [T01](../benchmarks/contracts/T01/base/tasks.md) | Nova função de pontuação em JavaScript | Converte texto em número indevidamente | `C02` |
| [T02](../benchmarks/contracts/T02/base/tasks.md) | Corrigir paginação em Python | Descarta a página parcial | `C01` |
| [T03](../benchmarks/contracts/T03/base/tasks.md) | Nova fila em JavaScript | Retira o último item antes do primeiro | `C01` |
| [T04](../benchmarks/contracts/T04/base/tasks.md) | Alterar assinatura em Python | Aceita argumento posicional que deveria exigir nome | `C01` |
| [T05](../benchmarks/contracts/T05/base/tasks.md) | Normalizar rótulos em JavaScript | Mantém duplicatas após normalização | `C02` |
| [T06](../benchmarks/contracts/T06/base/tasks.md) | Conferir limites em Python | Exclui o limite superior válido | `C01` |
| [T07](../benchmarks/contracts/T07/base/tasks.md) | Tratar exceções em JavaScript | Aceita texto vazio | `C02` |
| [T08](../benchmarks/contracts/T08/base/tasks.md) | Consultar provedor em Python | Oculta uma falha de comunicação | `C02` |
| [T09](../benchmarks/contracts/T09/base/tasks.md) | Emitir evento observável em JavaScript | Envia aviso mesmo sem mudança | `C02` |
| [T10](../benchmarks/contracts/T10/base/tasks.md) | Preservar o formato anterior em Python | Altera o resultado das chamadas antigas | `C02` |

Para fornecer a tarefa a um agente no futuro, copiar somente o conteúdo de `base/` para um projeto limpo fora da árvore do benchmark. O arquivo `tasks.md` contém os requisitos. Manter a solução de referência em `reference/`, a variante defeituosa em `defect/` e o verificador `check.py` ou `check.js` fora do contexto. Em T02 e T05 a T09, o próprio produto inicial representa o defeito. T01 e T03 começam sem o módulo novo. Suas variantes defeituosas permitem comprovar a falha de comportamento sem depender de erro de importação. T04 e T10 têm variantes com a nova assinatura e uma regra violada.

Para repetir a conferência na raiz do EvoHarness com Python, pytest e Node.js disponíveis, use o comando abaixo.

```powershell
python -m pytest -q tests/test_contract_fixtures.py
```

O [teste de integridade](../tests/test_contract_fixtures.py) cria duas cópias temporárias por tarefa. O verificador usa a interface pública em um processo separado. Na primeira cópia, espera sucesso com a referência. Na segunda, exige uma falha de asserção do critério indicado. Uma exceção de carga ou sintaxe não satisfaz a verificação. A dependência de T08 é simulada sem rede. Se Node.js estiver ausente, os casos JavaScript serão ignorados e a validação ficará incompleta.

Com o EvoHarness 0.23.0, Python 3.14.6 e Node.js 24.22.1, obtivemos `10 passed` em 1,86 s e `10 passed` em 2,05 s. Em cada rodada, as dez referências passaram, os dez defeitos foram detectados e os 47 arquivos permaneceram intactos segundo a comparação SHA-256. A conferência ocorreu sem modelo. Não mede a capacidade do planner, a qualidade dos testes gerados pelo QA nem a taxa de entrega do desenvolvedor. A próxima unidade será a CT03, quando solicitada.

## CT03 — Hipótese e procedimento

Em 14/12/2026, antes de implementar, definimos que a validação deve separar erros de estrutura, obrigações omitidas e conflitos explícitos de casos que exigem revisão humana. Usaremos os três exemplos da CT01, os identificadores da CT02 e variações com entradas inválidas. Uma proposta sem evidência semântica independente não poderá receber aprovação automática. Se uma obrigação desaparecer ou um resultado incompatível for aprovado, a hipótese falhou.

### Resultado CT03-01 — Validador experimental

Na versão 0.24.0, o [validador](../core/contracts.py) recebeu os identificadores da fonte separadamente da proposta. A proposta sozinha não comprova que os requisitos foram interpretados corretamente. A decisão `valid` exige uma referência independente compatível. Sem ela, uma proposta estruturalmente correta e sem conflito explícito fica em `review`. Para os experimentos com o planner, referências de laboratório não devem ser fornecidas ao modelo nem se tornar uma exigência de configuração manual do usuário.

Na raiz do EvoHarness, `python -m pytest -q tests/test_contract_validation.py tests/test_contract_fixtures.py` resultou em 58 aprovações, sendo 48 da CT03 e 10 da CT02. O teste inicial registrou a ausência do módulo. Três variações posteriores falharam antes da correção e passaram depois, conforme o [histórico](historico-de-problemas.md#contrato-de-módulo-novo-e-validação-do-qa). A [cobertura do módulo](cobertura-cli.md#validador-experimental-de-contratos) atingiu 100% de linhas e decisões.

Para conferir a tarefa T06, comparamos cinco propostas com uma referência de laboratório para `allowed(count)`. A versão correspondente foi aceita. Remover `C02` produziu `missing`. Inverter o resultado de `C01` produziu `contradiction`. Retirar `interface.access` produziu `invalid`. Reformular o intervalo em linguagem natural produziu `review`. As cinco decisões coincidiram com o esperado. Não houve chamada ao modelo nem alteração no fluxo de execução. A interpretação automática de texto livre permanece limitada.

## CT04 — Hipótese e procedimento

Em 14/12/2026, antes de implementar, definimos que uma invocação deve selecionar um único cenário da CT02, executar os dois controles em cópias temporárias e registrar uma linha no histórico. A referência precisa passar e o defeito precisa falhar no critério previsto. Repetir T06 deve produzir identificadores distintos e entradas idênticas. Alteração da base, sobrescrita de evidência, falso sucesso por falha de ambiente ou uso de modelo invalidam o experimento.

### Como executar uma simulação

Na raiz do repositório EvoHarness, com Python 3.11 ou superior, escolha um cenário de `T01` a `T10` na tabela da CT02. Os cinco cenários JavaScript também exigem Node.js. Para conferir o limite superior de lotação da T06, use o comando abaixo.

```powershell
python scripts/benchmark_contracts.py --scenario T06
```

O [script](../scripts/benchmark_contracts.py) executa uma unidade por chamada. Ele copia os arquivos conhecidos do cenário para a pasta de evidências. A partir dessa cópia, cria dois projetos temporários separados, aplica a referência correta em um e o defeito conhecido no outro. Cada processo dispõe de 15 segundos. O verificador fica fora dos projetos. O executor remove os projetos temporários ao final.

Na T06, espere `passed` para a referência e `C01` para o defeito. O defeito exclui o limite 8. Seu código de saída diferente de zero é esperado. A simulação testa a capacidade do verificador de distinguir esses dois resultados. Não mede a qualidade do planner, não consulta o validador da CT03 e não chama agentes. A CT05 avaliará o planner separadamente.

| Saída | Significado | O que conferir |
|---|---|---|
| `0` e `passed` | Os dois controles tiveram o resultado esperado. | Compare as duas entradas em `checks`. |
| `1` e `failed` | Um resultado divergiu do esperado. | Compare `expected` e `observed` e revise a asserção e a variante usada. |
| `1` e `error` | Faltou um arquivo ou runner, ocorreu erro de execução ou expirou o tempo. | Confira o cenário, a instalação do runner e `timeout_sec` antes de repetir. |
| `1` sem registro completo | Falhou a preparação ou a gravação das evidências. | Confira o acesso ao diretório e ao `pyproject.toml`. |
| `2` | Cenário inválido, ausente ou repetido no comando. | Informe uma única vez `--scenario` com um identificador da tabela. |

Para comparar duas execuções de T06, repita o primeiro comando e consulte as duas últimas linhas desse cenário no PowerShell.

```powershell
Get-Content .harness/benchmarks/contratos/resultados.jsonl | ForEach-Object { ConvertFrom-Json $_ } | Where-Object scenario -eq T06 | Select-Object -Last 2 run_id, status, duration_sec, input_sha256
```

O campo `run_id` identifica a pasta da rodada. Dentro dela, `inputs/` contém os arquivos de laboratório e `result.json` reproduz o registro do histórico. O script usa apenas os arquivos declarados, sem copiar configurações locais do agente ou persistir as saídas brutas dos processos. Essas cópias incluem as soluções privadas do laboratório. Não as forneça ao modelo. Use exclusivamente as bases confiáveis do repositório. O diretório temporário separa os arquivos, mas não restringe o acesso dos processos ao computador.

Compare os identificadores SHA-256 das entradas e do executor antes de comparar tempos. O registro inclui horário UTC, versão do repositório, cenário, runner, tempo total, tempo de cada controle, resultado esperado e observado e código de saída. O modo `simulation` registra zero chamadas de agente e deixa modelo e tokens em `null`. Essas linhas ficam fora do cálculo de custo por tarefa entregue por uma LLM.

### Resultado CT04-01

Em 14/12/2026, no EvoHarness 0.25.0, executamos a T06 duas vezes com Python 3.14.6. O histórico preservou `20261214T183901Z-f0fb2390dc3d4a39977b6a36e8839b2f` e `20261214T183902Z-9882b5ee3823427284565b6751713eeb`. Os tempos foram 0,159 s e 0,156 s. Ambas as referências passaram e os defeitos foram identificados como `C01`. O campo `input_sha256` coincidiu nas duas rodadas. Os 47 arquivos originais da CT02 mantiveram os mesmos hashes.

Na raiz do projeto, `python -m pytest -q tests/test_benchmark_contracts.py` confirmou os dez cenários, a preservação dos registros e os casos de erro. Os 21 testes passaram após as [correções de leitura de falhas](historico-de-problemas.md#diagnóstico-dos-controles-da-ct04). O executor é um script de laboratório no repositório. A CLI, o YAML e os fluxos de execução do produto permanecem iguais nesta unidade.

## CT05 — Hipótese e procedimento

Em 14/12/2026, antes da primeira chamada, fixamos a meta de pelo menos 9 dos 10 cenários da CT02 em até três chamadas reais por cenário. Cada tarefa inteira corresponde a uma unidade U01 já selecionada. A CT05 avalia apenas a produção de contratos. Não mede decomposição, implementação ou custo por entrega.

Usar OpenCode com o perfil local `evo-planner` e `ollama/qwen3.5-dev`, uma sessão isolada por chamada, limite de 150 segundos e o mesmo pedido em inglês. Expor apenas a base da CT02. Manter o formato único da CT01 e não fornecer respostas de referência. Conferir o JSON com a CT03. A aprovação final exige revisão independente pelo avaliador contra C01 e C02. Exigir alvo, forma de acesso, disponibilidade, operação, parâmetros obrigatórios e opcionais, resultados, limites, exceções e efeitos especificados. Aceitar paráfrases que preservem o comportamento e a escolha livre de nome em T01. Rejeitar omissões, requisitos inventados, dúvidas e contradições. Se necessário, informar o motivo da reprovação ao planner sem escrever a solução por ele. Contar também falhas de formato e tempo. Relatar separadamente revisões, chamadas, tempos, tokens disponíveis e casos inconclusivos.

### Como repetir um cenário do planner

Na raiz do EvoHarness, use o [executor experimental](../scripts/benchmark_planner.py) com o OpenCode instalado e o modelo local `ollama/qwen3.5-dev` disponível. Substitua o caminho abaixo pelo diretório confiável que contém `opencode.json` e `.opencode/agents/evo-planner.md`. A configuração precisa selecionar o modelo do experimento. O comando abaixo executa apenas T06.

```powershell
python scripts/benchmark_planner.py --project "C:\Speckit\bomber-remake-reinicio" --scenario T06 --protocol v2
```

O protocolo padrão `v2` usa [comportamentos por critério](contrato-publico-minimo.md). Para comparar com CT05-01, escolha `--protocol v1`. Para testar a separação da origem e da proposta, escolha `--protocol v3`. Mantenha o mesmo protocolo ao retomar. Os registros anteriores ao campo `protocol` usavam `v1`.

O script copia o perfil e a configuração para uma pasta temporária nova em cada chamada. O planner recebe os arquivos públicos da CT02 e um pedido de contrato. Ele não recebe as referências, defeitos privados nem verificadores. Os arquivos do projeto indicado permanecem intactos. O isolamento de arquivos não constitui uma barreira de acesso ao computador. Use uma configuração confiável.

O histórico em `.harness/benchmarks/contratos/resultados.jsonl` distingue `mode=planner` de `mode=simulation`. O diretório identificado por `run_id` contém a entrada, o prompt e a resposta por tentativa e o resumo. A saída textual do OpenCode não forneceu telemetria de tokens. O tempo registrado é a soma das durações das chamadas. Os artefatos incluem as respostas do modelo. Não inclua dados pessoais ou segredos no cenário nem nas orientações.

- `failed` encerra o cenário sem contrato revisável após três chamadas. Consulte `diagnostic` no JSON de cada tentativa.
- `review` indica que a resposta pode ser examinada. A saída zero do comando significa que a proposta chegou a essa etapa. A aprovação depende da comparação com os requisitos originais. Registre a decisão separadamente.
- Se houver uma omissão e ainda houver saldo, repita o comando com `--retry ID_DA_RODADA --feedback "Explain the missing requirement here"`. Substitua o identificador e o motivo. O script exige a mesma entrada e permite uma única retomada por registro. O novo identificador referencia o anterior em `retry_of`. Some os campos `agent_calls` dessas linhas para medir o esforço total. O campo `attempt` já é cumulativo.
- Cada nova execução sem `--retry` inicia outro experimento. Não some essa nova oportunidade ao limite de três chamadas da rodada avaliada.

O script é de laboratório e não altera o planejamento normal em `evoharness run`. Ainda não há alteração na configuração YAML nem nova etapa automática do fluxo principal.

### Resultado CT05-01

**Meta não atingida.** A T06 foi a única aprovação entre dez tarefas. Em 14/12/2026, foram 29 chamadas sequenciais do perfil `evo-planner` com `qwen3.5-dev` local pelo OpenCode e EvoHarness 0.26.0. As chamadas somaram 468,705 segundos. Esse tempo exclui revisão externa e intervalos entre chamadas. A regressão da CLI rodou em paralelo durante parte do experimento, portanto os tempos não servem para comparar desempenho de modelos. Todos os processos de agente retornaram código zero e reportaram o modelo esperado. A conclusão dependeu dos contratos entregues.

| Cenário | Chamadas | Segundos | Decisão e evidência |
|---|---:|---:|---|
| T01 | 3 | 46,525 | Reprovado. Acesso como objeto e dois resultados no mesmo caso. |
| T02 | 3 | 24,653 | Reprovado. Substituiu os identificadores originais por descrições. |
| T03 | 3 | 36,018 | Reprovado. Chaves extras com valor nulo e falta da independência entre instâncias. |
| T04 | 3 | 148,957 | Reprovado. A primeira versão marcou a função existente como nova. Após duas orientações do avaliador, a última criou `C02-omit` e `C02-empty` e perdeu a vírgula do prefixo vazio. |
| T05 | 3 | 26,888 | Reprovado. Acesso como objeto e JSON final malformado. |
| T06 | 2 | 22,019 | Aprovado na revisão independente. A operação existente, o parâmetro inteiro, os dois limites inclusivos e o retorno fora da faixa coincidem com a tarefa. |
| T07 | 3 | 36,890 | Reprovado. Dividiu o identificador de C02, indicou exportação padrão em vez da nomeada e produziu JSON final malformado. |
| T08 | 3 | 42,771 | Reprovado. A primeira proposta exigiu chave textual sem requisito. Uma orientação do avaliador e uma correção automática depois, o JSON veio delimitado por Markdown. |
| T09 | 3 | 42,990 | Reprovado. Acesso como objeto, vários resultados por caso e confusão entre o evento enviado e o retorno. |
| T10 | 3 | 40,994 | Reprovado. Campo extra `files` nas três respostas e implementação dentro da assinatura final. |

A primeira passagem consumiu 25 chamadas e encaminhou T04, T06 e T08 à avaliação semântica. O avaliador desta sessão comparou os requisitos e os arquivos originais sem entregar as soluções ao modelo. As retomadas de T04 e T08 consumiram as outras quatro chamadas, respeitando o limite por cenário. A aprovação de T06 não precisou de orientação semântica.

Na inspeção posterior, 10 respostas usaram delimitadores Markdown e duas continham JSON malformado mesmo após removê-los. Entre as 27 respostas legíveis, 12 usaram uma quantidade incorreta de campos de resultado por caso, 9 usaram tipo incorreto para `access` e 7 alteraram os identificadores dos critérios. As categorias se sobrepõem. Reprocessar as respostas sem os delimitadores encaminharia somente a última resposta de T08 para revisão adicional. As notas originais foram mantidas.

Os registros locais estão em `.harness/benchmarks/contratos/CT05-01.json`, com os identificadores das rodadas, e em `resultados.jsonl`. Os seis testes de `tests/test_benchmark_planner.py` verificaram a separação da referência, os limites de chamadas, a retomada, a resposta em Markdown e falhas de estrutura e alvo. Os 422 testes da CLI passaram. A instalação local foi confirmada na versão 0.26.0.

**Decisão proposta para CT05-02.** Manter as tarefas, modelo, perfis, critérios, limite e avaliador. Mudar apenas o pedido inicial, explicitando o tipo texto de `access`, a lista fechada de IDs reutilizáveis e a omissão de resultados não usados. A mensagem atual agrupou múltiplos motivos de erro. Avaliar mudanças no diagnóstico em rodada separada se necessário. O experimento não demonstrou que a ideia de contrato compartilhado reduz o custo de uma entrega completa. A CT06 continua pendente.

### CT05-02 — Procedimento definido antes da execução

Em 14/12/2026, após revisar a independência de tecnologia, substituímos a proposta de mudar apenas o prompt por uma comparação de protocolos. A hipótese é que uma descrição pública e um texto de comportamento por critério diminuam os erros de representação. O EvoHarness conserva os identificadores, a origem e as restrições. O agente descreve o alvo e as condições, resultados, erros, efeitos e dependências aplicáveis. O núcleo não exige arquivo, função ou módulo.

Manter T01 a T10, o perfil local, o modelo, o limite de 150 segundos por chamada e até três chamadas por tarefa. Manter a revisão do conteúdo pelos mesmos critérios da CT05-01, inclusive a interface concreta quando exigida pelo projeto, a distinção entre novo e existente e os limites. Diferenciar o resultado sem orientação semântica do resultado após revisão. A meta continua em 9/10. Como o formato, a validação estrutural e o prompt mudam juntos, não será possível atribuir o resultado a um deles isoladamente. Não iniciar CT06 nesta rodada.

### Resultado CT05-02

Em 14/12/2026, a versão `0.27.0` usou `--protocol v2`. O formato anterior exigia operação, arquivo, lista de parâmetros e objetos de resultado em qualquer contrato. O [novo formato](contrato-publico-minimo.md) permite descrever uma interação pública em texto. O teste automatizado também aceitou alvos de tela, guia, agendamento e HTTP para revisão. As dez tarefas reais continuam restritas a Python e JavaScript.

Na primeira passagem, 22 chamadas somaram 212,552 segundos. Sete propostas chegaram à revisão, ante três na CT05-01. Nenhuma cumpriu todos os requisitos sem orientação semântica. O avaliador exigiu indicação de existência prévia ou criação do alvo, conforme o procedimento. Mencionar o nome da função por si só não comprova essa informação. Em T02, T05, T06, T07 e T08 ainda havia saldo para pedir correção. T09 e T10 chegaram à revisão na terceira chamada.

**Resultado de 0/10 aprovados após 30 chamadas e 507,114 segundos acumulados de agente.** Cada cenário usou três chamadas. O modelo não informou tokens. A CT05-01 obteve 1/10 com 29 chamadas em 468,705 segundos. Uma rodada por protocolo não demonstra superioridade.

| Cenário | Segundos | Motivo da reprovação |
| --- | ---: | --- |
| T01 | 30,878 | Aspas internas sem escape no exemplo de importação. |
| T02 | 51,666 | Exigiu mensagem de erro sem essa obrigação e omitiu a disponibilidade. Repetiu o conteúdo e depois incluiu campos extras. |
| T03 | 32,281 | A resposta final repetiu os dados da entrada em lugar dos campos solicitados. |
| T04 | 47,606 | Criou critérios adicionais e substituiu o prefixo padrão por texto vazio. |
| T05 | 165,349 | Faltaram arquivo e disponibilidade. A correção atingiu o limite de 150 segundos. |
| T06 | 80,139 | Faltaram nome do parâmetro e disponibilidade. Correção final em Markdown. |
| T07 | 23,005 | Comportamentos corretos, sem indicação explícita de disponibilidade. Correção final em Markdown com campos extras. |
| T08 | 21,858 | Ampliou a exceção tratada além de `KeyError`. Correção final em Markdown. |
| T09 | 25,279 | Descreveu efeito e retorno, sem especificar a exportação nomeada. |
| T10 | 29,053 | Preservou a regra de formatação, mas omitiu o arquivo na descrição do alvo. |

Na análise posterior, extrair o primeiro bloco Markdown levaria cinco respostas adicionais à revisão estrutural, incluindo tentativas intermediárias. Mantivemos as notas originais. O resumo local `.harness/benchmarks/contratos/CT05-02.json` vincula cada cenário aos registros completos.

**Decisão.** Manter a CT05 aberta e a CT06 pendente. Para a próxima avaliação, propomos medir nas respostas salvas quantas omissões podem ser resolvidas com evidência da origem. Manter contradições e informações sem evidência como pendências.

Os 13 casos novos falharam antes da implementação. Depois da mudança, os 68 testes focados passaram e os 436 testes da CLI passaram em seis grupos. A instalação local confirmou `0.27.0`. O fluxo de produção, a configuração e os diagramas de execução permanecem iguais.

### Resultado CT05-03

Em 14/12/2026, reavaliamos as 30 tentativas da CT05-02 sem chamar o modelo. O objetivo foi separar dados verificáveis na origem de decisões que precisam de interpretação. A auditoria preservou as notas originais. As respostas posteriores receberam orientações baseadas nas anteriores, portanto esta análise não prevê o resultado de uma nova execução.

**Apenas recuperar dados e aceitar variações de formato não alcançaria a meta de 9/10.** O total de respostas aptas à revisão passaria de 8 para 16, mas o número de cenários com pelo menos uma resposta revisável passaria de 7 para 8. A revisão estrutural não comprova o comportamento.

#### Como conferimos

Partimos dos identificadores em `.harness/benchmarks/contratos/CT05-02.json`. Conferimos os arquivos de cada `input.json` com a base da CT02 e lemos cada tentativa uma vez. O relatório local `.harness/benchmarks/contratos/CT05-03.json` usa o cenário seguido do número da tentativa, por exemplo `T052` para a segunda resposta de T05.

1. Aplicamos `parse_response` e `validate_behaviors`. Das 30 respostas, 15 continham JSON legível diretamente, 9 continham JSON legível em um único bloco Markdown, 5 permaneceram ilegíveis e uma excedeu o tempo.
2. Simulamos aceitar o bloco único sem texto adicional após o cabeçalho do agente. O total revisável passou de 8 para 13 respostas.
3. Simulamos remover apenas os campos de origem repetidos com valores idênticos aos de `input.json`. T02 na terceira tentativa, T06 na terceira e T07 na terceira passaram a admitir revisão. Mantivemos a rejeição quando havia divergência. Não corrigimos sintaxe, descartamos critérios extras ou completamos comportamentos.
4. Conferimos os totais, os dez cenários e as três tentativas por cenário. Todos tinham dois critérios explícitos e um caminho citado na tarefa. O arquivo já existia em oito bases. Os identificadores e o texto original das 20 obrigações podem acompanhar o contrato sem nova geração. A ausência de um caminho só pode ser confirmada na base completa.

Na tabela, **direta** indica revisão pelo protocolo original, **bloco** exige retirar Markdown e **cópia** exige retirar metadados idênticos. As três categorias permitem apenas iniciar a revisão.

| Cenário | 1ª | 2ª | 3ª | Evidência e decisão |
| --- | --- | --- | --- | --- |
| T01 | Ilegível | Ilegível | Ilegível | A origem identifica `score.js`. A escolha do nome ficou aberta. |
| T02 | Direta | Direta | Cópia | A terceira resposta removeu a exigência de mensagem. Conferir domínio e disponibilidade. |
| T03 | Bloco | Origem divergente | Só entrada | A primeira admite exportação padrão apesar da exigência de exportação nomeada. A segunda alterou `files`. |
| T04 | Ilegível | IDs extras | IDs extras | O padrão vazio contradiz `Olá`. Remover IDs não resolve a contradição. |
| T05 | Só entrada | Direta | Tempo esgotado | A origem fornece `labels.js` na segunda resposta. |
| T06 | Direta | Só entrada | Bloco + cópia | A assinatura consta do critério. Conferir o domínio inteiro na última resposta. |
| T07 | Direta | Só entrada | Bloco + cópia | A primeira já descreve os efeitos. A exportação existente exige evidência do projeto. |
| T08 | Bloco | Direta | Bloco | A terceira delimita a exceção a `KeyError`. As duas anteriores ampliam a regra. |
| T09 | Ilegível | Bloco | Direta | A exigência de exportação nomeada está em C01. O texto do agente omite essa distinção. |
| T10 | Só entrada | Bloco | Direta | A origem fornece `duration.py` nas duas últimas respostas. |

**Decisão.** Três respostas revisáveis de dois cenários omitiram o caminho no alvo. Esse dado pode vir da tarefa. A existência de um arquivo não comprova a existência de uma operação pública. O núcleo pode preservar os critérios literais e a procedência. Um adaptador pode fornecer evidência de uma operação existente. Na falta de evidência, a disponibilidade continua desconhecida. A escolha de interface livre e a resolução de contradições continuam sujeitas a revisão.

#### Ordem de execução após a auditoria

| Prioridade | Unidade | Depende de | Resultado e critério de aceite |
| --- | --- | --- | --- |
| Alta | [CT05-04 concluída](#resultado-ct05-04) | CT05-03 | Separar dados de origem e decisões do planner no laboratório. Preservar IDs e obrigações, recuperar os três caminhos omitidos e manter conflitos ou disponibilidade desconhecida pendentes. Validar também um alvo sem arquivo. |
| Alta | [CT05-05 avaliada](#resultado-ct05-05) | CT05-04 validada | Repetir os dez cenários com o mesmo modelo e orçamento. Medir aprovações semânticas e custo. Exigir 9/10 antes da CT06. |

A tolerância ao Markdown e a campos repetidos foi simulada apenas nesta auditoria. Avaliar a leitura de formatos separadamente para medir o efeito de cada mudança. A CT05-04 foi concluída e a CT05-05 foi autorizada.

### Resultado CT05-04

Em 14/12/2026, o laboratório ganhou `--protocol v3` para preservar os fatos da origem sem pedir ao planner que os reconstrua. O padrão continua `v2`. O executor grava os identificadores, objetivo, restrições, critérios com linha de origem e existência dos arquivos em `source`. O agente fornece apenas `proposal`. O executor rejeita campos extras e mantém `availability` como `unknown` até a revisão independente. O leitor de Markdown não mudou.

Os quatro testes novos falharam antes da implementação e passaram depois. Os 72 testes focados passaram. Conferimos as 30 entradas da CT05-03 contra as dez bases. Os vinte IDs de critérios foram preservados e os caminhos omitidos em T05/2, T10/2 e T10/3 vieram da origem. A suíte inclui um menu sem arquivo e tentativas de substituir dados da origem. Decisão de avançar à CT05-05.

### Procedimento CT05-05

Antes das chamadas, fixamos os mesmos dez cenários, modelo, perfil, 150 segundos por chamada e até três chamadas por cenário. Na raiz do EvoHarness, use o comando da CT05 com `--protocol v3`. A revisão combina a origem e a proposta. O avaliador verifica no código público da base se o alvo já existe e registra a evidência à parte. Um arquivo existente sozinho não decide isso. Sem evidência suficiente, o caso continua pendente. O agente precisa descrever a interação e os comportamentos por ID. Exigir a assinatura aplicável, limites, efeitos e erros. Rejeitar contradições, omissões essenciais e requisitos inventados. Registrar a primeira passagem e as correções separadamente. A meta continua 9/10. Mudam o pedido e a distribuição das informações, o que limita a comparação direta.

### Resultado CT05-05

Em 14/12/2026, o avaliador aprovou **6 de 10 contratos**. O modelo local `ollama/qwen3.5-dev` produziu cinco contratos aceitos sem orientação semântica. T08 passou após orientação. A série consumiu 20 chamadas e 145,581 segundos acumulados do agente. O OpenCode não informou tokens. O tempo exclui revisão humana, preparação e diagnóstico do ambiente.

| Cenário | Chamadas | Segundos | Decisão e evidência |
| --- | ---: | ---: | --- |
| T01 | 1 | 4,663 | Aprovado. O alvo novo `clampScore(value)` tem exportação nomeada, limites e rejeição imediata de valores não numéricos. |
| T02 | 2 | 10,711 | Aprovado. `pages(total, size)` existe. A proposta cobre a página parcial, zero e erro por tamanho inválido. |
| T03 | 3 | 25,189 | Reprovado. O agente entregou a implementação da nova classe `Queue` com estado interno mesmo após o pedido de somente assinaturas. |
| T04 | 3 | 18,859 | Reprovado. A assinatura proposta para `greet` manteve o padrão vazio em conflito com `Olá`. |
| T05 | 3 | 25,937 | Reprovado. Faltou a assinatura completa de `labels(values)`. Ao revisar, o agente perdeu a garantia de preservar a entrada. |
| T06 | 1 | 4,323 | Aprovado. `allowed(count)` cobre a faixa inteira de 1 a 8 e os valores de fora. |
| T07 | 1 | 7,611 | Aprovado. `code(value)` preserva a caixa e diferencia os dois erros. |
| T08 | 2 | 15,781 | Aprovado com orientação. O agente retirou os tipos inventados de `price(key, lookup)` e manteve chamada única, zero e exceções. |
| T09 | 3 | 24,370 | Reprovado. A revisão retirou a implementação de `notify`, mas preservou uma regra inventada para valores que não são strings. |
| T10 | 1 | 8,137 | Aprovado. `duration` preserva o formato anterior e define minutos e segundos no formato compacto. |

A revisão conferiu as declarações nas oito bases com código e os requisitos de criação em T01 e T03. O diagnóstico de disponibilidade consta do resumo local `.harness/benchmarks/contratos/CT05-05.json`. Ele referencia as 15 rodadas da série, incluindo cinco retomadas, e os quatro registros separados da preparação. O executor manteve os contratos originais. Todos os cenários chegaram à revisão na primeira passagem, com 14 chamadas e 96,364 segundos. Cinco respostas no total falharam por delimitadores Markdown. A regra de leitura permaneceu igual à da CT05-02.

#### Ambiente e comparação

O Ollama estava parado. Após iniciá-lo, o OpenCode `2.4.5` registrou dez erros `Unsupported package` na série preliminar. Uma chamada de T04 nessa série produziu texto e também errou o padrão. Excluímos o lote preliminar inteiro de 11 tentativas e 32,169 segundos da medição, inclusive essa resposta. Um teste de conexão separado confirmou o funcionamento com o pacote explícito. O limite de três chamadas vale por cenário da série medida. T04 teve uma resposta adicional fora dessa série.

Para repetir a série medida, na raiz do EvoHarness, use uma cópia confiável da configuração do projeto e do perfil `evo-planner`. Nesta execução, a cópia manteve o endereço local e recebeu `providers.ollama.package` igual a `@opencode/ai/providers/openai-compatible`. O projeto original ficou intacto. Com a cópia local disponível, o exemplo executa apenas T01.

```powershell
python scripts/benchmark_planner.py --project ".harness/benchmarks/contratos/ct05-05-project" --protocol v3 --scenario T01
```

A CT05-02 teve 0/10 em 30 chamadas e a CT05-05 teve 6/10 em 20 chamadas. O pedido, a atribuição de responsabilidades, a revisão da disponibilidade e a configuração explícita do provedor mudaram juntos. Uma série por versão não permite isolar a causa do ganho. Não medimos implementação ou custo por entrega final.

**Decisão.** A rodada terminou abaixo de 9/10. Manter a CT05 aberta e a CT06 pendente. A próxima investigação proposta é comparar as respostas anteriores e posteriores à orientação, com foco em preservar obrigações já atendidas e localizar contradições sem ensinar a implementação.

A regressão da CLI passou nos 440 testes distribuídos em seis grupos. A cobertura de linhas e ramificações de `core/contracts.py` ficou em 100%. Fora do repositório, `evoharness --version` confirmou a instalação local `0.28.0`. O script experimental continua no repositório. A execução normal, o YAML e os diagramas da CLI não mudaram.

### Resultado CT05-06

Em 14/12/2026, comparamos as cinco propostas que receberam orientação semântica na CT05-05. A pergunta foi se manter partes corretas das respostas anteriores permitiria aprovar mais contratos com as informações já disponíveis. A análise usou os pares de `contract.json` vinculados por `retry_of` no resumo local `.harness/benchmarks/contratos/CT05-05.json`. Conferimos a igualdade de `source` e comparamos literalmente `target`, `C01` e `C02`. As listas de dúvidas permaneceram vazias. Nove dos quinze campos mudaram. A avaliação do significado foi manual.

| Cenário | Campos alterados | Resultado ao escolher entre os campos inteiros das duas respostas |
| --- | --- | --- |
| T03 | `target` | As duas versões incluem implementação. Preservar os comportamentos não elimina esse problema. |
| T04 | Todos | As duas assinaturas mantêm o padrão vazio. O texto revisado sobre omissão não resolve a contradição. |
| T05 | Todos | A primeira C01 preserva a entrada, mas inclui detalhes de implementação. A segunda perde a garantia. Nenhum alvo contém a assinatura completa. |
| T08 | `target` | Retirar restrições de tipo resolveu a falha. Os dois comportamentos já ficaram idênticos. |
| T09 | `target` | O corpo da função saiu. A regra inventada para tipos fora do escopo continuou em C02. |

**Decisão.** Recombinar campos existentes manteria o resultado em 6/10. Só T05 apresentou perda explícita de uma garantia correta. Isso justifica acompanhar obrigações individualmente, mas não sustenta congelar todos os campos que o avaliador deixou de mencionar. O experimento não mede como o modelo responderia a uma instrução diferente.

#### Evidência da execução normal no Bomber

A execução `20261215T022940414473Z-aebd791fc9b84234a41bbb9d7147d01f` de T007 usou a versão `0.28.0` e `reuse_candidate=false`. O protocolo experimental v3 não participa desse fluxo. Após cinco erros de formato o planner marcou a tarefa como atômica. A tarefa não tinha critérios explícitos. O QA recebeu 19 chamadas e nenhuma implementação começou. Os registros 9 a 13 apontam para a mesma árvore Git. Isso não comprova que o agente recebeu o mesmo prompt. A opção de reutilização controla candidatas de execuções anteriores.

O QA pediu `data-model.md` nas chamadas 7 e 24. A lista de contexto não incluía o arquivo da feature. Os registros 23 e 25 mostram que o teste importava `./grade.ts` dentro de `tests/`. Preservar esse teste automaticamente poderia validar uma cópia do produto. Na última chamada o Git contou 23 arquivos e 1.099 linhas adicionadas. Consulte o [histórico](historico-de-problemas.md#t007-no-bomber-em-14122026).

#### Próximas propostas por prioridade

| Prioridade | Unidade e dependência | Motivo e aceite observável |
| --- | --- | --- |
| Alta | [CT05-07 concluída](#resultado-ct05-07) após CT05-06 | Tornar o bloqueio rastreável. Um teste com diff resumido deve mostrar causa, contagem total, limite e fase sem nova chamada ao agente. |
| Alta | [CT05-08 concluída](#resultado-ct05-08) após CT05-07 | Resolver referências documentais na origem da tarefa. Um documento local citado sem crases e sem ambiguidade chega ao QA com origem. Caminhos ambíguos ou externos continuam pendentes. |
| Alta | [CT05-09 concluída](#resultado-ct05-09) após CT05-08 | Avaliar recuperação do aceite dentro do saldo. Reverter excesso de escopo, manter a evidência e pedir somente o teste. Uma cópia local do produto não deve servir como prova independente. |

A CT05-07 altera o diagnóstico em produção. A CT05-08 altera a seleção de contexto. A CT05-09 usa o saldo de tentativas para recuperar o escopo do QA. A CT05 continua abaixo de 9/10 e a CT06 está pendente.

### Resultado CT05-07

Em 14/12/2026, a versão `0.28.1` passou a informar a fase, o número de arquivos e o total de linhas adicionadas e removidas, com os respectivos limites. A medição usa as árvores Git completas porque o diff mostrado pode omitir arquivos novos. O [guia de execução](fluxo-de-execucao.md#limites-da-alteração-no-git) explica como ler a evidência.

Antes da correção, o primeiro cenário de `test_diff_limit_shows_full_counts_on_test_first_block` reproduziu `UNKNOWN_FAILURE`. Depois, os três cenários passaram com excesso de linhas, arquivos ou ambos. Nos casos com apenas um excesso, o outro total ficou exatamente no limite. O teste confere o terminal, o diário, o relatório e a chamada única ao agente. A subdivisão da implementação continuou funcionando em `test_isolated_splits_an_oversized_diff_by_criterion`.

A conferência em leitura das árvores originais da T007 encontrou 23 arquivos e 1.099 linhas. O classificador atualizado aplicado aos registros anteriores devolveu `DIFF_LIMIT_EXCEEDED`. O log antigo permaneceu intacto. Conferimos as duas entradas de criação de aceite no diagrama Mermaid e a saída de bloqueio. A correção não altera os limites, a decisão de restaurar a árvore ou a seleção do contexto.

Os 443 testes da CLI passaram em seis grupos. Fora do repositório, a instalação local confirmou `0.28.1` e o classificador instalado reconheceu `diff_limit`.

### Resultado CT05-08

Em 14/12/2026, a versão `0.29.0` passou a incluir [referências documentais do Spec Kit](fluxo-de-execucao.md#referências-documentais-do-spec-kit) no contexto. A hipótese era que o nome sem crases se perdia antes de chegar ao QA. Os 12 primeiros casos de regressão falharam antes da mudança. A leitura alternativa de tarefas também falhou no teste adicional. Após a integração, os 19 casos em `tests/test_document_references.py` passaram. A verificação com `tests/test_context.py` e `tests/test_source.py` somou 30 casos aprovados.

O experimento usou uma cópia temporária de T007 com os documentos reais da feature. Um agente simulado aceitou o planejamento atômico, capturou o pedido do QA e informou uma dúvida para encerrar antes de editar. O prompt de 6.698 caracteres continha os trechos de `data-model.md` iniciados nas linhas 13 e 243, incluindo os campos `techedo` e `mecanica`. O trecho de `Player` ficou de fora. A simulação confirmou a seleção de contexto na worktree isolada. Não houve chamada ao modelo, execução da implementação nem edição do Bomber.

**Decisão.** Concluir a resolução de documentos. A melhora na taxa de entrega de testes pelo modelo ainda precisa de avaliação. A política de retentativas e os limites do Git continuam iguais. A CT05-09 foi autorizada em seguida.

Os 462 testes da CLI passaram em seis grupos. Fora do repositório, a instalação local confirmou `0.29.0` e o adaptador instalado incluiu novamente as linhas 13 e 243 no pedido da T007.

### Resultado CT05-09

Em 15/12/2026, a versão `0.30.0` passou a [retentar após restaurar o escopo do aceite](fluxo-de-execucao.md#recuperação-do-escopo-do-aceite). O objetivo foi permitir que o agente corrija o teste sem perder o restante do orçamento e sem aceitar evidência de um arquivo de produto homônimo criado em `tests/`.

| Condição simulada | Antes | Depois |
| --- | --- | --- |
| Excesso de linhas | Parava na primeira entrega. | Rejeitou duas entregas e aceitou o teste na terceira. |
| Edição repetida do produto | Parava na segunda ocorrência. | Restaurou o produto antes das duas novas chamadas. |
| Arquivo homônimo em `tests/` | A candidata continuava presente na chamada seguinte. | Restaurou o estado anterior sem executar o teste rejeitado. |
| Mesmo conflito até o limite de duas chamadas | Controle adicional | Encerra com `ACCEPTANCE_PRODUCT_COPY`, sem implementação. |

Os três casos de recuperação usaram um projeto temporário independente do Bomber. A terceira chamada entregou o teste funcional, que falhou no código original. O agente de implementação alterou o produto e o EvoHarness validou a entrega. Os controles da CT05-07 agora verificam que o excesso persiste até a última tentativa e que o registro terminal não representa nova chamada.

Na cópia temporária da T007, o agente simulado produziu 23 arquivos e 1.099 linhas com limites de 1.000 arquivos e 1.000 linhas. O segundo pedido recebeu a contagem. Na segunda chamada, o agente criou `tests/grade.ts` junto com o teste. A terceira recebeu o caminho rejeitado e encontrou a árvore restaurada. O agente encerrou a simulação com uma dúvida intencional. O resultado foi bloqueado como esperado, sem validar os artefatos rejeitados e sem consultar o modelo.

**Decisão.** Medir em uma execução real se o QA consegue entregar um teste funcional e quantas chamadas utiliza. Conferir o alvo exercitado e os resultados do runner. O controle por nome não garante independência de todo teste. A meta do planner continua em 9/10 e a CT06 permanece pendente.

Os 466 testes da CLI passaram. A primeira execução registrou 421 aprovações antes da interrupção de três grupos. Os 45 casos restantes passaram na retomada. Fora do repositório, a instalação local confirmou `0.30.0` e o classificador reconheceu `ACCEPTANCE_PRODUCT_COPY`.

### Resultado CT05-10

Em 15/12/2026, a T007 terminou como `PARTIAL` com diagnóstico `UNKNOWN_FAILURE`. A execução `7d0b2493591d496da3716c0608d1251c` partiu de `f13d1ff` com `reuse_candidate=false`. O OpenCode registrou `ollama/qwen3.5-dev` nas 153 sessões, com 1.107.340 tokens de entrada e 227.169 de saída.

| Versão | Planejamento | Criação do teste | Implementação | Recusas de permissão | Tempo acumulado do agente |
| --- | ---: | ---: | ---: | ---: | ---: |
| 0.28.0 | 6 | 19 | 0 | 54 | 1h01min47s |
| 0.30.0 | 3 | 150 | 0 | 130 | 2h07min14s |

Após duas falhas de formato, o planejador classificou a tarefa como atômica. O QA registrou 59 ocorrências de `agent_blocked`, 33 de `agent_format`, 20 de `acceptance_not_delivered`, 19 de `agent_scope`, 18 de `acceptance` e uma de `acceptance_product_copy`. Ambas as rodadas terminaram sem aprovação. A comparação é descritiva. O aumento de tentativas permitiu continuar após rejeições, mas nenhum teste demonstrou uma falha funcional válida.

**Decisão.** Suspender a repetição com a mesma configuração. Ver o [histórico da T007](historico-de-problemas.md#t007-no-bomber-em-14122026).

**CT05-11 proposta, prioridade alta, depende da CT05-10.** Avaliar como o adaptador pode validar um contrato público novo com o verificador de tipos do projeto. Em um projeto mínimo, demonstrar que a ausência do contrato esperado permite avançar à implementação, que um erro de importação alheio continua bloqueado e que a declaração correta passa sem exigir um valor em tempo de execução. Manter a decisão do núcleo independente da linguagem.

### Resultado CT05-11-01

O EvoHarness decide se pode chamar o agente de implementação antes de editar o produto. Para um teste novo descoberto no fluxo da T007, o caminho é o seguinte.

1. Em `adapters/task_acceptance.py`, `detect_task_acceptance` seleciona os testes pelo identificador da tarefa e monta o comando do Node com relatório TAP, formato textual de resultados de teste.
2. Em `adapters/tap_acceptance.py`, `classify_tap` devolve `1` quando o processo retorna `1` e há falha de asserção sem outro erro entre os casos selecionados. Uma importação ausente resulta em `2`, mesmo quando o Node retorna `1`.
3. Em `adapters/verifier.py`, `CheckResult.functional_failure` exige código `1` e alvo de teste presente. Em `core/loop.py`, `_confirm_red` ainda exige uma asserção reconhecida e ausência de erro de execução para confirmar a falha funcional.
4. Com código `2` e asserção reconhecida, o fluxo registra `execution_error` como motivo de reparo e `acceptance` como etapa que falhou. O EvoHarness limpa o comando de aceite e pode pedir outro teste enquanto houver saldo.

**Decisão.** O classificador recebe o relatório, código de saída, prefixo e código de asserção. Ele não recebe a identidade do contrato esperado. Antes de alterar essa decisão, comparar o alvo ausente com uma dependência ausente e um valor incorreto.

### Resultado CT05-11-02

Em 15/12/2026, os quatro casos de `tests/test_contract_creation.py` passaram com Node.js 24.22.1. Os três primeiros executam a CLI em repositórios Git temporários com agente simulado, sem decomposição e com duas tentativas por fase. O quarto exercita o adaptador com o suporte nativo do Node a TypeScript. Nenhum caso consulta uma LLM.

| Cenário | Resultado observado |
| --- | --- |
| Módulo solicitado ausente | Duas tentativas de teste com `ERR_MODULE_NOT_FOUND`. Sem implementação, commit ou marcação da tarefa. |
| Dependência alheia ausente | Mesma decisão, embora o módulo solicitado exista. |
| Valor incorreto em módulo existente | O agente cria o teste, depois implementa. A CLI retorna sucesso e publica o valor esperado. |
| Interface declarada e consultada como valor | O valor de exemplo funciona. A asserção sobre a interface falha com `ERR_ASSERTION`. O adaptador classifica a falha como funcional. |

Para repetir na raiz do EvoHarness, execute `python -m pytest -q tests/test_contract_creation.py`. Sem Node, os casos são ignorados. Sem suporte nativo a TypeScript, o quarto é ignorado.

**Decisão.** Os testes caracterizam o comportamento atual. O quarto demonstra a remoção dos tipos durante a execução, sem verificar a compilação estática. A CT05-11-03 deverá distinguir declaração de tipo e valor executável no planejamento. A ausência de uma dependência alheia deve continuar impedindo a implementação. A [ocorrência](historico-de-problemas.md#t007-no-bomber-em-14122026) permanece aberta.

### Resultado CT05-11-03

Em 15/12/2026, a versão `0.31.0` passou a pedir ao planejador a [classificação de cada símbolo público](fluxo-de-execucao.md#classificação-das-entregas). A distinção entre tipo e valor atende ao risco observado na CT05-11-02. O campo `deliveries` acompanha o plano no diário, inclusive quando o agente mantém a tarefa inteira. Planos antigos continuam válidos. A mudança usa a chamada de planejamento existente.

Antes da alteração, os 19 primeiros casos novos falharam. Depois, passaram 143 testes de decomposição, reaproveitamento, contratos, perfis e avaliação do planejador, além de sete casos de execução isolada. A medição final de decomposição incluiu dois controles adicionais e atingiu 100% de linhas e ramificações do módulo em 38 testes. Fora do repositório, a CLI instalada informou `0.31.0` e o arquivo de decomposição instalado teve o mesmo SHA-256 do código validado.

**Decisão.** Concluir a classificação no plano. A CT05-11-04 deverá classificar as falhas a partir da evidência do runner. A informação do planejador sozinha não permite avançar ao agente de implementação. Ainda falta medir o resultado com o modelo local.

### Resultado CT05-11-04

Em 15/12/2026, a versão `0.32.0` separou o [resultado da verificação do teste](fluxo-de-execucao.md#resultado-do-teste-antes-da-implementação) da decisão de cada tentativa. A reprodução com módulo ausente falhou antes da inclusão de `red_check_outcome`. Depois, o diário registrou `INCONCLUSIVE` tanto para o módulo solicitado quanto para uma dependência alheia. O controle com valor incorreto registrou `BEHAVIOR_FAILURE` e avançou à implementação. Um teste com falha incondicional registrou `INVALID_TEST` antes do reparo.

Passaram 37 casos do classificador, verificador, criação de contratos e recuperação, além de nove casos selecionados da CLI e da execução isolada. Fora do repositório, a CLI instalada informou `0.32.0`. O módulo instalado teve o mesmo SHA-256 do código validado e classificou uma saída sem diagnóstico suficiente como inconclusiva.

**Decisão.** Manter a classificação informativa. A CT05-11-05 deverá obter evidência de contrato nos adaptadores. Os testes desta etapa simularam a correspondência exata entre alvo e símbolo esperados e observados. Não houve nova execução no Bomber.

### Resultado CT05-11-05

Em 24/12/2026, a versão `0.33.0` passou a comparar as entregas do plano aprovado com o diagnóstico completo do runner antes de reduzir o log. Consulte os [limites da classificação](fluxo-de-execucao.md#resultado-do-teste-antes-da-implementação).

Os nove casos de `tests/test_typescript_evidence.py` verificaram o alvo, o símbolo, a presença de outros erros e a execução em árvore isolada. Com o compilador TypeScript local, a ausência do módulo ou da exportação gerou `CONTRACT_MISSING`. Uma dependência alheia gerou `INCONCLUSIVE`. A interface correta passou sem exigir um valor JavaScript. A cópia isolada preservou o arquivo local e manteve o pedido de reparo.

**Decisão.** Manter a classificação informativa. A passagem à implementação e a reprodução no Bomber continuam pendentes para a [T007](historico-de-problemas.md#t007-no-bomber-em-14122026).

### Resultado CT05-11-06

Em 24/12/2026, o EvoHarness `0.34.0` passou a descobrir o teste estático e enviar o diagnóstico ao agente quando o compilador confirma a ausência planejada. Consulte o [fluxo e os requisitos do compilador](fluxo-de-execucao.md#resultado-do-teste-antes-da-implementação).

Em `tests/test_typescript_evidence.py`, a CLI executou o Spec Kit isolado em três projetos mínimos com agente simulado e TypeScript `5.9.3`. Com o módulo esperado ausente, o diário registrou `planning`, `test_first` e `implementation`. A interface com o campo exigido permitiu marcar `[x]`. A interface vazia manteve `[ ]` e a base sem a alteração. A importação alheia registrou `INCONCLUSIVE` e terminou em `test_first`.

**Decisão.** Autorizar a passagem por `CONTRACT_MISSING` e manter o teste de aceite obrigatório após a implementação. A [T007](historico-de-problemas.md#t007-no-bomber-em-14122026) ainda exige reprodução no Bomber.
