# Fluxo de execução de tarefas com modelos pequenos

Esta proposta define como o EvoHarness pode preparar, executar, corrigir e validar uma tarefa usando sessões curtas. O Evo mantém o estado e conduz as etapas. Cada chamada ao modelo recebe apenas o contexto necessário para a próxima ação.

## Escopo

O fluxo serve para tarefas avulsas, listas de tarefas e Spec Kit. O agente e o modelo são escolhidos pela configuração da execução. As verificações usam os comandos e as ferramentas nativas do projeto.

Com `--speckit`, o Evo assume a implementação e a validação. O agente padrão do usuário continua responsável pelas demais etapas do Spec Kit. Depois da aprovação, o Evo marca os checkboxes da tarefa no `tasks.md` da feature e preserva o restante do documento.

## Diagnóstico e interrupção na CLI atual

Quando um aceite inicial obrigatório e autorizado retorna erro de execução, o EvoHarness chama o agente uma vez com um prompt de diagnóstico. A etapa pode corrigir a preparação do ambiente, as dependências ou as fixtures e deve preservar os comandos e as asserções do teste. Em seguida, o EvoHarness repete o aceite e decide com base no resultado observado.

| Resultado da revalidação | Ação do EvoHarness |
| --- | --- |
| Aceite e demais verificações passam | Aprova a tarefa. |
| O teste roda e uma expectativa falha | Envia a falha funcional ao agente em um novo prompt de implementação. |
| O aceite obrigatório continua inconclusivo | Bloqueia a tarefa e conserva a evidência disponível. |

O arquivo `.harness/run_log.json` guarda a evidência inicial em `preflight_criteria_results`, a tentativa com fase `diagnostic` em `attempts` e o resultado final por critério em `criteria_results`. A causa registrada depende da saída do runner. Uma mensagem como `fetch failed` indica falha na requisição, mas por si só é insuficiente para identificar a origem.

Ao pressionar `Ctrl+C` durante o agente ou o teste, a CLI encerra o comando ativo e seus subprocessos, para o lote, grava o resumo e sai com código `130`. A tarefa ativa recebe o estado `INTERRUPTED` e conta em `interrupted_tasks`. Aprovações anteriores continuam registradas e a tarefa interrompida permanece pendente. As alterações locais ficam disponíveis para inspeção. No modo isolado, consulte a worktree e o registro em `.harness/state/`.

## Etapas e critérios de avanço

| Etapa | Resultado | Como o Evo valida |
| --- | --- | --- |
| 1. Levantar restrições | Regras da constituição, da especificação e do pedido do usuário, com fonte e escopo. | Cada regra aponta para sua origem. Conflitos que impedem a execução ficam explícitos. |
| 2. Levantar obrigações | Uma condição verificável por requisito da tarefa. | Cada requisito explícito tem cobertura. Suposições ficam identificadas e ambiguidades que afetam a entrega são resolvidas antes da implementação. |
| 3. Investigar o projeto | Inventário de arquivos, trechos, ocorrências e testes relevantes. | Arquivos e trechos existem. Quando o requisito envolve todas as ocorrências, uma busca confirma o inventário inicial. |
| 4. Gerar e revisar os passos | Uma ação por passo, ligada às obrigações, às restrições aplicáveis e à verificação. | Todas as obrigações têm cobertura. Cada passo tem um resultado observável e inclui as regras gerais e específicas aplicáveis. |
| 5. Preparar a verificação | Teste existente, teste novo ou outra evidência definida para a obrigação. | O Evo executa a checagem e distingue falha funcional, erro no teste e problema de ambiente. |
| 6. Executar e verificar um passo | Alteração pontual e evidência atualizada. | Uma sessão nova implementa o passo. O Evo confere os arquivos alterados e roda as verificações aplicáveis. |
| 7. Validar a tarefa completa | Evidências para todas as obrigações e resultado da regressão do projeto. | O Evo reexecuta os aceites específicos e a regressão. Se uma obrigação voltar a falhar, ela é reaberta. |
| 8. Registrar a conclusão | Resultado da tarefa e estado atualizado da fonte de tarefas, quando aplicável. | A aprovação exige evidência de cada obrigação. Em Spec Kit, apenas o Evo marca a tarefa aprovada no checklist. |

Quando a implementação existente já passa na verificação, o Evo registra a evidência e avança. Quando falta cobertura e um teste é viável, uma sessão escreve apenas o teste. O Evo confirma a falha funcional antes de iniciar a correção. Uma suíte genérica de regressão complementa os aceites específicos de cada obrigação.

```mermaid
flowchart TD
    A["Levantar restrições e obrigações"] --> B["Investigar o projeto"]
    B --> C["Gerar e validar o plano"]
    C --> D["Selecionar um passo e verificar"]
    D --> E{"Resultado da verificação"}
    E -->|"Falta cobertura"| F["Sessão nova para preparar o teste"]
    E -->|"Falha funcional"| G["Sessão nova para implementar ou corrigir"]
    E -->|"Falha de teste ou ambiente"| H["Diagnosticar a causa"]
    E -->|"Passou"| I{"Restam passos?"}
    E -->|"Limite atingido ou falta evidência essencial"| J["Registrar bloqueio"]
    F --> D
    G --> D
    H --> D
    I -->|"Sim"| D
    I -->|"Não"| K["Executar aceites e regressão"]
    K -->|"Falhou"| L["Reabrir o passo afetado ou diagnosticar a suíte"]
    L --> D
    K -->|"Passou"| M["Registrar aprovação"]
```

## Memória estruturada da tarefa

A memória é um registro versionado, mantido pelo Evo durante a execução. Campos e estados são previsíveis. IDs estáveis ligam as regras, as obrigações, os passos e as verificações mesmo quando o plano muda.

| Campo | Conteúdo |
| --- | --- |
| Tarefa | ID, objetivo original e origem do pedido. |
| Restrições | ID, texto, origem, escopo e método de verificação quando disponível. |
| Obrigações | ID, condição observável, fonte, estado e evidências associadas. |
| Inventário | Caminho, trecho ou referência, motivo da inclusão e decisão sobre cada ocorrência relevante. |
| Passos | Ação, arquivos relevantes, obrigações atendidas, restrições aplicáveis e verificações. |
| Verificações | Comando ou procedimento, resultado esperado e vínculo com a obrigação ou com a regra. |
| Evidências | Resultado observado, revisão do código verificada e referência ao log. |
| Próxima ação | Passo selecionado, motivo, última falha relevante e condição para avançar. |

O Evo distingue fatos observados, hipóteses e decisões. O modelo pode sugerir ações e testes. O Evo registra o estado das obrigações a partir dos resultados obtidos. Evidências afetadas por uma mudança posterior são revalidadas antes da aprovação.

### Restrições em cada passo

O Evo mantém as regras gerais no registro da tarefa e as inclui em cada cartão aplicável. O agente que gera os passos também identifica as regras específicas do trecho em que vai trabalhar. Uma regra geral continua aplicável se o plano esquecer de citá-la.

Cada regra essencial precisa de uma forma de verificação. Quando houver um comando capaz de testá-la, o Evo registra a saída como evidência. Quando a regra exigir revisão, o resultado dessa revisão precisa ser registrado antes da aprovação. Se faltar evidência essencial, a tarefa fica bloqueada.

Por exemplo, uma checagem do manifesto e do arquivo de dependências pode detectar que o Bomber ganhou um pacote proibido. Para impedir o download durante a execução, é preciso controlar o ambiente em que o agente roda.

### Cartão entregue ao modelo

O Evo gera um cartão de texto a partir da memória. O cartão tem campos em ordem fixa e um teto de contexto por chamada. Se a ação não couber com as restrições e os trechos essenciais, ela é dividida em passos menores.

```text
Etapa: corrigir implementação
Tarefa: trocar “Nome Antigo” por “Nome Novo” nas referências públicas
Passo P02: atualizar o título da página
Obrigação O01: o título deve mostrar “Nome Novo”
Arquivo: public/index.html, elemento <title>
Trecho atual: <title>Nome Antigo</title>
Ação: trocar o título para “Nome Novo”
Restrições:
- R01, constituição: não introduzir dependências externas
- R02, pedido do usuário: preservar identificadores internos
Última falha: a checagem V03 ainda encontrou “Nome Antigo” no título
Verificação: executar V03 e a checagem de dependências
Resultado esperado: novo título presente e nenhuma dependência adicionada
```

O cartão carrega uma decisão por vez. A memória mantém o inventário completo e as saídas extensas. Em uma tarefa de renomeação, a busca final é comparada com o inventário. Cada ocorrência deve ter sido alterada ou ter uma justificativa registrada para ser preservada.

## Retentativas e retomada

- **Plano incompleto.** Voltar à investigação ou à geração dos passos para cobrir a obrigação ausente. Preservar as regras e as evidências válidas.
- **Falha funcional.** Abrir uma sessão nova com o passo afetado, o resultado esperado e a saída relevante do teste.
- **Teste quebrado ou ambiente indisponível.** Diagnosticar o teste ou o ambiente antes de editar a implementação.
- **Regressão em obrigação aprovada.** Reabrir a obrigação afetada e registrar a verificação que voltou a falhar.
- **Mesma falha sem mudança relevante.** Exigir uma nova hipótese ou registrar o bloqueio ao atingir o limite. O registro inclui o passo, a evidência disponível e o que falta para avançar.

Em uma retomada, o Evo lê a memória, confere se as fontes da tarefa mudaram e reaproveita as evidências que ainda se aplicam. Cada sessão recebe um cartão novo, com os trechos atuais e a falha relevante.

## Primeira validação da proposta

Usar a calculadora CLI para exercitar o ciclo com uma implementação incompleta, um teste quebrado e uma tarefa já atendida. Conferir se o Evo escolhe, respectivamente, corrigir a implementação, diagnosticar o teste e aprovar com evidência existente. Medir também o tamanho de cada cartão e verificar que nenhuma obrigação ou restrição essencial fica de fora.
