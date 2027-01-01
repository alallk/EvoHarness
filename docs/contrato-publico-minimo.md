# CT01 — Contrato público mínimo

A CLI registra [classificações de entrega](fluxo-de-execucao.md#classificação-das-entregas) no plano de execução. O laboratório abaixo mantém seu próprio formato.

## Protocolo experimental v3

Desde a versão `0.28.0`, o laboratório permite comparar os fatos da tarefa com as decisões do planner. Use `--protocol v3` no [experimento CT05-05](avaliacao-de-contratos.md#procedimento-ct05-05). A CLI de produção continua independente do experimento.

- O executor salva `source` em `input.json` antes da chamada. A origem inclui `task_id`, `unit_id`, `objective`, `constraints`, os textos e linhas de cada critério em `criteria` e os caminhos da tarefa em `paths`. Cada valor booleano indica a presença de um arquivo na base. Um alvo sem arquivo pode ter `paths` vazio.
- O planner recebe o objetivo, as restrições, as obrigações por identificador e os arquivos públicos relevantes. Devolve a interação pública em `target`, um comportamento por critério em `behaviors` e dúvidas em `questions`. Ele não precisa repetir o caminho ou informar se a operação existe.
- Quando o formato permite revisão, o executor grava `source` e `proposal` separadamente em `contract.json`. O avaliador verifica a operação na base, registra sua conclusão à parte e confere se cada comportamento respeita a origem. O valor inicial `availability: unknown` nunca vira aprovação automática. Conflitos de conteúdo dependem da revisão. Campos extras que tentam substituir a origem são rejeitados.

## Proposta experimental v2

Na [CT05-02](avaliacao-de-contratos.md#resultado-ct05-02), o planner descreve o que o usuário consegue observar. O pedido admite telas, documentos, serviços e rotinas. A forma de acesso depende da tarefa. Por exemplo, uma tela pode ser identificada pelo caminho no menu. Para uma função pública, o projeto pode exigir a assinatura e o módulo.

| Campo enviado pelo agente | Conteúdo |
| --- | --- |
| `target` | Texto com o alvo, onde encontrá-lo, se já existe e como usá-lo. |
| `behaviors` | Objeto com exatamente os identificadores dos critérios originais. Cada valor descreve em texto condições, resultados, efeitos e erros aplicáveis. |
| `questions` | Lista de dúvidas essenciais ou lista vazia. |

O executor guarda a origem em `input.json` e acrescenta `task_id` e `unit_id` ao salvar `contract.json`. O leitor rejeita chaves duplicadas. O validador devolve `invalid` para formato inválido ou critério inventado, `missing` para ausência de critério, `unresolved` para dúvidas e `review` para revisão independente. Só o avaliador pode confirmar que o texto cumpre todas as obrigações da origem. O contrato e a entrada original devem ser lidos juntos.

## Referência experimental v1

O QA e o desenvolvedor devem conseguir responder às mesmas duas perguntas antes de escrever código. Qual operação o consumidor pode chamar? Qual resultado ele deve observar para cada entrada? O contrato registra essas respostas por unidade, sem escolher o algoritmo nem ensinar o agente a implementar.

Este é um formato experimental do [plano de avaliação](avaliacao-de-contratos.md). A versão 0.24.0 inclui a validação experimental em Python. O comando `evoharness run` continua usando o fluxo anterior. O primeiro [experimento local](plano-de-validacao-modelos-locais.md#experimento-de-contrato-compartilhado-em-14122026) mostrou dois riscos. Um nome de função compartilhado ainda permite exportações incompatíveis. Pedir o plano e o contrato em formatos concorrentes também dificultou a resposta do planner.

## Quem decide o quê

Na proposta, o EvoHarness identifica a tarefa e a unidade já planejada. Entrega ao planner os critérios originais com identificadores estáveis, restrições e interfaces existentes relevantes. Pede somente um objeto JSON para aquela unidade. O plano de decomposição continua separado. A avaliação futura deverá medir o custo de uma chamada adicional.

O planner preserva nomes e comportamentos já definidos. Pode escolher o nome de uma operação nova quando a tarefa deixa essa escolha livre. Deve explicitar dúvidas que mudem o comportamento. O EvoHarness confere a proposta contra os requisitos originais. O contrato aceito fica associado à tarefa, à unidade e a uma revisão. QA e desenvolvedor recebem o mesmo conteúdo em todas as tentativas dessa revisão.

| Campo obrigatório | Conteúdo |
|---|---|
| `task_id`, `unit_id` | Identificadores da tarefa e da unidade fornecidos pelo EvoHarness. |
| `interface` | Objeto com `target` para o ponto de entrada, `operation` para a operação pública, `access` para a forma de acesso e `availability` com `new` ou `existing`. |
| `inputs` | Lista de entradas públicas com nome, domínio e obrigatoriedade. Uma operação sem parâmetros usa lista vazia. |
| `cases` | Lista não vazia de condições observáveis. Cada caso indica o critério de origem em `criterion`, a condição em `when` e exatamente um resultado em `returns`, `effect` ou `error`. Um resultado pode descrever também os efeitos associados. |
| `constraints` | Restrições da unidade, inclusive comportamentos que devem permanecer compatíveis. |
| `questions` | Decisões indispensáveis ainda sem resposta. Cada pergunta identifica o critério afetado. |

Os identificadores e o texto dos critérios vêm da fonte da tarefa. O planner não pode apagar um critério para tornar a proposta válida. O EvoHarness controla a revisão fora da resposta do modelo. Uma alteração aceita requer nova revisão e revalidação das evidências afetadas. O contrato não concede permissões de edição nem contém comandos de execução.

## Exemplo utilizável

Para a conferência, dividimos a tarefa de pontuação em três obrigações. `C01` exige uma nova função pública com exportação nomeada em `src/score.js` no projeto ESM, que usa módulos JavaScript. `C02` limita uma pontuação numérica ao intervalo inclusivo de 0 a 100. `C03` exige `TypeError` para entradas não numéricas. O exemplo adota números reais finitos como domínio de pontuação. Valores especiais como `NaN` e infinito ficam fora desta conferência. O nome `scoreLimit` é uma escolha do planner no experimento anterior.

Os exemplos usam inglês nos dados enviados ao agente. A linguagem e o formato da interface dependem do projeto. Em uma API HTTP, por exemplo, o alvo seria uma rota e o acesso indicaria o método e o formato da requisição.

```json
{
  "task_id": "T01",
  "unit_id": "U01",
  "interface": {
    "target": "src/score.js",
    "operation": "scoreLimit",
    "access": "ESM named export, one positional argument",
    "availability": "new"
  },
  "inputs": [{"name": "score", "domain": "finite real number", "required": true}],
  "cases": [
    {"criterion": "C01", "when": "module is loaded", "effect": "the named export is callable"},
    {"criterion": "C02", "when": "score < 0", "returns": 0},
    {"criterion": "C02", "when": "0 <= score <= 100", "returns": "unchanged score"},
    {"criterion": "C02", "when": "score > 100", "returns": 100},
    {"criterion": "C03", "when": "score is not a number", "error": "TypeError"}
  ],
  "constraints": [],
  "questions": []
}
```

O QA verifica a exportação pública, os limites e a exceção. Não exige uma mensagem específica, pois `C03` define apenas o tipo do erro. O desenvolvedor usa a mesma assinatura e recebe também o teste de aceite validado. O campo `new` explica por que o módulo pode faltar na base. Uma falha de importação sozinha não confirma o comportamento. A [CT07](avaliacao-de-contratos.md) avaliará como tratar esse caso.

## Exemplo incompleto

A proposta abaixo omite a forma de acesso. Mesmo com o nome correto, QA e desenvolvedor poderiam escolher exportações diferentes. A decisão esperada é devolver ao planner para completar `C01` com a evidência do projeto antes de chamar o QA.

```json
{
  "task_id": "T01",
  "unit_id": "U01",
  "interface": {"target": "src/score.js", "operation": "scoreLimit", "availability": "new"},
  "inputs": [{"name": "score", "domain": "finite real number", "required": true}],
  "cases": [
    {"criterion": "C01", "when": "module is loaded", "effect": "the named export is callable"},
    {"criterion": "C02", "when": "score < 0", "returns": 0},
    {"criterion": "C02", "when": "0 <= score <= 100", "returns": "unchanged score"},
    {"criterion": "C02", "when": "score > 100", "returns": 100},
    {"criterion": "C03", "when": "score is not a number", "error": "TypeError"}
  ],
  "constraints": [],
  "questions": ["C01: Which module system and export style does this project use?"]
}
```

## Exemplo contraditório

Todos os campos estão presentes e a lista de dúvidas está vazia. Para a entrada 101, duas regras de `C02` exigem resultados diferentes. A decisão esperada é devolver ao planner as duas regras e a entrada que demonstra o conflito. O requisito original permite resolver a divergência sem perguntar ao usuário.

```json
{
  "task_id": "T01",
  "unit_id": "U01",
  "interface": {
    "target": "src/score.js",
    "operation": "scoreLimit",
    "access": "ESM named export, one positional argument",
    "availability": "new"
  },
  "inputs": [{"name": "score", "domain": "finite real number", "required": true}],
  "cases": [
    {"criterion": "C01", "when": "module is loaded", "effect": "the named export is callable"},
    {"criterion": "C02", "when": "score < 0", "returns": 0},
    {"criterion": "C02", "when": "0 <= score <= 100", "returns": "unchanged score"},
    {"criterion": "C02", "when": "score > 100", "returns": 100},
    {"criterion": "C02", "when": "score > 100", "error": "RangeError"},
    {"criterion": "C03", "when": "score is not a number", "error": "TypeError"}
  ],
  "constraints": [],
  "questions": []
}
```

## Como decidir se a unidade pode seguir

1. Conferir a identidade da unidade, os campos obrigatórios e as referências aos critérios originais.
2. Comparar o ponto de entrada com a tarefa e as convenções do projeto. Verificar cada requisito e procurar condições sobrepostas com resultados incompatíveis.
3. Se faltar uma decisão, devolver a pergunta específica ao planner. Se a fonte não permitir resolvê-la, registrar a pendência e manter o resultado inconclusivo.
4. Liberar para o QA apenas a revisão completa, sem dúvidas em aberto e compatível com a fonte. Se a compatibilidade não puder ser verificada, registrar a incerteza.

As condições são descrições para leitura humana e pelo agente. A CT01 não presume que um programa consiga detectar qualquer contradição em linguagem natural. A CT03 distingue verificações automáticas de casos que exigem avaliação adicional.

## Validação experimental em Python

A função [`validate_contract`](../core/contracts.py) confere uma proposta da unidade atual. O resultado tem `status` e uma sequência de diagnósticos em `issues`. O validador recebe o objeto já decodificado do JSON. Ele não invoca o modelo, não executa expressões de `when` e não autoriza edições.

O chamador fornece `task_id`, `unit_id`, a lista de identificadores originais em `criteria` e as restrições obrigatórias em `constraints`. Nunca extraia esses valores da proposta que está sendo avaliada. A referência opcional em `reference` é um contrato independente previamente conferido contra os requisitos. No laboratório, a referência fica fora da entrada do planner. A função não consegue comprovar a origem da referência. Devolver a própria proposta como referência invalidaria o experimento.

| Estado | O que significa | Decisão para a avaliação |
|---|---|---|
| `invalid` | Identidade errada, estrutura inválida, critério desconhecido ou campo obrigatório ausente. | Corrigir o campo indicado. |
| `missing` | Faltou um critério de origem, uma restrição exigida ou um caso da referência sem substituto no mesmo critério. | Repor a obrigação indicada. |
| `contradiction` | Há resultados incompatíveis para a mesma condição, na proposta ou na comparação com a referência. | Rever a condição e o resultado contra o requisito. |
| `review` | Há pergunta pendente, diferença que precisa de interpretação ou ausência de referência independente. | Manter inconclusivo até a revisão. |
| `valid` | A proposta passou pelas verificações e corresponde à referência fornecida. | Contabilizar o contrato na avaliação. A entrega ainda exige teste de aceite e regressão. |

Para uma pergunta use o formato `C01: Which export style?`. Cada entrada em `inputs` contém `name`, `domain` e `required` booleano. Cada caso tem exatamente um dos três resultados previstos. Um retorno admite valores JSON, inclusive `false`, `0` e `null`. Erros e efeitos exigem texto. Campos extras são rejeitados. A ordem das entradas é significativa. A ordem dos casos e das restrições não altera a decisão.

A comparação identifica condições pelo texto sem espaços nas extremidades. Detecta, por exemplo, um retorno e um erro para a mesma condição. Uma paráfrase, uma mudança de nome de operação ou a coexistência de efeito e retorno pode exigir revisão. A validação não resolve sobreposições arbitrárias de intervalos nem infere toda a semântica de texto livre. Uma referência incorreta pode levar a uma decisão incorreta. Se os dados de controle forem inválidos ou a referência falhar nas verificações internas, a função lança `ValueError` para que o avaliador corrija o experimento.

Para reproduzir os exemplos na raiz do EvoHarness, execute `python -m pytest -q tests/test_contract_validation.py`. Os testes leem os três exemplos deste documento, alteram um aspecto por vez e conferem a decisão usando a interface pública. A [avaliação CT03](avaliacao-de-contratos.md#ct03--hipótese-e-procedimento) registra a evidência obtida.

A [avaliação para produção](recuperacao-por-evidencia.md) segue a revisão independente de falhas.

## Orientação do teste de aceite na versão 1.46.0

Fora de uma etapa guiada por critério, o agente de testes recebe trechos de origem disponíveis separados dos critérios propostos e uma instrução para aceitar representações equivalentes. O limite é de 400 caracteres por trecho e 1.200 no conjunto. A origem não substitui a validação. Assinatura literal só é obrigação quando especificada. Em caso de conflito, o agente deve declarar informação insuficiente. O protocolo experimental continua fora do caminho de aprovação.

<a id="ct01-comportamento"></a>

## Teste do comportamento observável em produção

Desde a versão `1.52.3`, o agente recebe instruções para usar entradas concretas e verificar saídas ou efeitos. Se a tarefa exigir restauração de estado, o teste deve salvar o estado, avançar, restaurar e repetir a operação para comparar os resultados. Uma lista de operações por si só não exige uma exportação individual por operação.

Depois de executar o teste de aceite, o EvoHarness verifica se o plano contém uma entrega `value` ou `both` citada como chamada no objetivo ou em um critério. Para um único teste reconhecido em JavaScript ou Python, o adaptador procura sinais de leitura do código-fonte com asserções textuais e sem indicação de acesso à implementação. Quando identifica esse padrão em um teste que passou, falhou funcionalmente ou apontou contrato ausente, o EvoHarness marca `INVALID_TEST`. Com tentativas disponíveis, pede ao agente que corrija o teste preservado antes de implementar. Na reutilização, rejeita a candidata que depender desse teste quando o plano registrado contém a entrega.

A detecção é conservadora. Importações adicionais, funções auxiliares em vários arquivos, ausência de plano ou outros formatos podem impedir a classificação. A ausência de um alerta não comprova cobertura funcional. Tipos e declarações continuam sujeitos às verificações estruturais aplicáveis. O runner continua responsável pelo resultado da execução.

**Validação da CT01.** Em `tests/test_runtime_contract.py`, o teste funcional detectou um contador que restaurava a variável errada e passou após a correção. Em `tests/test_loop_decisions.py`, a segunda chamada de QA substituiu uma comparação textual por uma chamada à API antes de liberar a implementação. O registro da T017 foi conferido com a saída anterior simulada, sem executar o agente no Bomber. Ainda falta validar a qualidade do teste escrito pelo modelo real.
