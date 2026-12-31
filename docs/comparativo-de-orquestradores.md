# Onde o EvoHarness pode melhorar

Em 31/12/2026, a comparação com 40 projetos e o exame dos diários do Bomber apontam três prioridades. Primeiro, distinguir avanço de repetição. Depois, limitar o tempo gasto sem avanço. Por fim, explicar ao operador por que o EvoHarness decidiu insistir, mudar de etapa ou parar.

## Como ler a classificação

A referência é o EvoHarness `1.26.1`, commit `7c88bb4`. A ordem é uma avaliação qualitativa. Priorizei ferramentas que controlam a passagem entre implementação, teste, revisão e recuperação com agentes intercambiáveis. Em seguida considerei isolamento Git, estado persistente e intervenção humana. Uma ferramenta pode resolver melhor uma parte e ficar distante no conjunto. A posição não mede popularidade nem desempenho.

Cada nome remete à documentação ou ao repositório do projeto. Comparei capacidades publicadas, sem executar os concorrentes. O levantamento inclui produtos, bibliotecas, especificações e fluxos de trabalho com documentação pública. Não há inventário exaustivo do mercado. Agrupei nomes anteriores com o projeto correspondente. As recomendações da última coluna são propostas para o EvoHarness.

- **1 a 16** cobrem principalmente orquestração e execução autônoma.
- **17 a 30** cobrem principalmente revisão, ambientes de trabalho e delegação.
- **31 a 40** são agentes, métodos ou referências com sobreposição em partes do fluxo.

| Ordem | Projeto e fonte | Em comum com o Evo | Prática de interesse e aplicação possível |
| ---: | --- | --- | --- |
| 1 | [Ralph Workflow](https://github.com/Ralph-Workflow/Ralph-Workflow) | Planeja, implementa, revisa e integra em cópias Git isoladas. | Rotas de sucesso, rejeição, retorno e falha são explícitas. Mostrar no diário a regra que escolheu a próxima etapa e o agente elegível. |
| 2 | [Hats (Ralph Orchestrator)](https://hats.sh/) | Alterna papéis de agentes e exige testes, análise estática e verificação de tipos. | Combina orçamento e custo por iteração. Somar tempo das chamadas, inclusive quando o custo em dinheiro é desconhecido. |
| 3 | [Fabro](https://github.com/fabro-sh/fabro) | Executa fluxos com testes e ciclos de correção. | Permite consultar eventos persistentes, saídas e conclusões por etapa. Ligar cada decisão do Evo à evidência que a motivou. |
| 4 | [GSD 2](https://github.com/gsd-build/gsd-2/blob/main/docs/user-docs/auto-mode.md) · [custos](https://github.com/gsd-build/gsd-2/blob/main/docs/user-docs/cost-management.md) | Executa unidades de trabalho com contexto novo e estado persistente. | Reconcilia o estado antes da próxima unidade e permite pausar por orçamento. Separar retomada de repetição. |
| 5 | [Correctless](https://github.com/joshft/correctless) | Separa especificação, teste, implementação e verificação. | O autor dos testes não recebe o plano da solução. Medir se ocultar detalhes da implementação reduz testes dependentes da sintaxe. |
| 6 | [Archon](https://github.com/coleam00/Archon) | Executa fluxos por repositório, comandos e aprovações em cópias isoladas. | Agrupa motivo, recomendação e opções numa decisão. Na MEL-40, explicar em qual evidência cada alternativa se apoia. |
| 7 | [Metaswarm](https://github.com/dsifry/metaswarm) | Implementa, valida e revisa cada unidade antes do commit. | Prevê revisão por outro modelo e revisão de integração. Permitir um segundo perfil só em recorrência e se já autorizado. |
| 8 | [Aperant (Auto-Claude)](https://github.com/AndyMik90/Aperant) | Planejamento, implementação, revisão de qualidade e ambientes Git isolados. | Mostra tarefas e progresso em quadro. Separar no painel trabalho ativo, espera, revisão e impedimento. |
| 9 | [Loop Harness](https://github.com/lSAAGl/loop-harness) | Isola trabalho e usa uma segunda sessão para verificar resultados. | Separa preparação de publicação e elimina eventos duplicados por identificador. Repetir a entrega de um resultado sem duplicar efeitos. |
| 10 | [Kilroy](https://github.com/danshapiro/kilroy) | Executa etapas condicionais com retentativas e pontos de recuperação. | Associa artefatos e estado Git a cada nó. Tornar explícita a relação entre tentativa, teste, candidata e resultado. |
| 11 | [Agent Orchestrator](https://github.com/ComposioHQ/agent-orchestrator) | Distribui tarefas e acompanha verificações por cópia Git. | Encaminha falhas de integração contínua e comentários ao responsável pela alteração. Associar o retorno ao commit que foi avaliado. |
| 12 | [OpenHands](https://docs.openhands.dev/sdk/arch/conversation) · [crítico](https://docs.openhands.dev/openhands/usage/agent-canvas/critic) | Executa agentes com estado e monitoramento de repetição. | Detecta padrões numa janela de ações. Comparar também resultados e critérios antes de concluir que o agente travou. |
| 13 | [Skilled Harness](https://github.com/MichelKerkmeester/skilled_harness-for-spec-driven-loops) | Mantém especificações, ciclos de agentes e memória no repositório. | Histórico legível em arquivos. Gerar um resumo comparável entre rodadas sem incluir segredos. |
| 14 | [Ralph for Claude Code](https://github.com/frankbria/ralph-claude-code) | Repete tarefas com detecção de saída e controle de frequência. | Simula a execução sem chamadas ao modelo e registra métricas por ciclo. Simular a política de retentativas com diários já gravados. |
| 15 | [OpenAI Symphony](https://github.com/openai/symphony/blob/main/SPEC.md) | Coordena tarefas externas, áreas de trabalho, filas e retomadas. | A especificação distingue reconciliação de estado e espera crescente para falhas transitórias. Aplicar espera apenas à infraestrutura. |
| 16 | [Ralph de snarktank](https://raw.githubusercontent.com/snarktank/ralph/main/README.md) | Trabalha uma história por vez com nova sessão e histórico persistido. | Registra aprendizados em um arquivo incremental. No Evo, exibir apenas a orientação aprovada e relevante para a etapa. |
| 17 | [Superpowers](https://github.com/obra/superpowers) | Passa do desenho ao plano, aos testes e à revisão por tarefa. | Revisão orientada ao plano em unidades pequenas. Mostrar quais obrigações de cada unidade ainda precisam de prova. |
| 18 | [AutoMaker](https://github.com/AutoMaker-Org/automaker) | Organiza agentes, execução e revisão de funcionalidades. | Quadro visual até a verificação. Permitir abrir a evidência diretamente do estado de uma tarefa. |
| 19 | [Open SWE](https://github.com/langchain-ai/open-swe) | Executa trabalho assíncrono de programação em ambiente isolado. | Permite configurar eventos de entrada e ambientes. Validar a capacidade real do ambiente antes de iniciar uma rodada cara. |
| 20 | [Vibe Kanban](https://github.com/BloopAI/vibe-kanban) | Coordena agentes e revisão de alterações. | A revisão do diff é central. Permitir comparar a melhor candidata com a última ao explicar uma regressão. |
| 21 | [CCPM](https://github.com/automazeio/ccpm) | Decompõe planejamento em tarefas vinculadas ao GitHub e a cópias Git. | Rastreia relação entre épico e subtarefas. Exibir qual subtarefa bloqueia cada critério sem exigir GitHub. |
| 22 | [Codex app](https://openai.com/index/introducing-the-codex-app/) | Executa tarefas separadas em worktrees e permite revisar resultados. | Organiza resultados de automações para revisão. Dar destaque às execuções que precisam de intervenção. |
| 23 | [GitHub Copilot cloud agent](https://docs.github.com/en/copilot/concepts/agents/cloud-agent/about-cloud-agent) | Planeja mudanças e permite revisão em pull requests. | Discussão junto da alteração. Conservar vínculo entre decisão, arquivo afetado e versão avaliada. |
| 24 | [Devin](https://docs.devin.ai/product-guides/creating-playbooks) | Retoma procedimentos de engenharia em novas sessões. | Playbooks descrevem passos de tarefas recorrentes. Propor procedimentos para aprovação humana com condições explícitas de uso. |
| 25 | [Cursor Cloud Agents](https://cursor.com/cloud) | Executa e verifica mudanças em ambiente remoto. | Demonstra o software em funcionamento. Permitir anexar evidência visual a critérios de interface sem substituir o teste automatizado. |
| 26 | [Kilo Code Agent Manager](https://kilo.ai/docs/automate/agent-manager) | Gerencia agentes e worktrees. | Mostra a situação do pull request junto da cópia de trabalho. Exibir publicação e aceite como estados distintos. |
| 27 | [Conductor](https://docs.conductor.build/) | Isola sessões e permite revisar, integrar e arquivar alterações. | Organiza o ciclo de vida da área de trabalho. Indicar quais cópias ainda contêm trabalho recuperável. |
| 28 | [Coder Agents](https://coder.com/docs/ai-coder/tasks) | Delega trabalho em ambientes com controle de acesso. | Vincula os privilégios ao solicitante. Mostrar a diferença entre autorização da conta Web e permissões reais do processo. |
| 29 | [SWE-agent](https://swe-agent.com/latest/usage/trajectories/) | Resolve problemas em repositórios e registra a execução. | Trajetórias por tarefa. Exportar uma sequência sanitizada de ações e observações para reproduzir falhas. |
| 30 | [Plandex](https://github.com/plandex-ai/plandex) | Planeja alterações e permite revisar um conjunto acumulado antes de aplicar. | Versiona alternativas de plano. Comparar as duas últimas hipóteses antes de aceitar novo replanejamento. |
| 31 | [Claude Code](https://code.claude.com/docs/en/sub-agents) | Permite delegar etapas a perfis com ferramentas restritas. | Explicita ferramentas por subagente. Mostrar na Web quais restrições o adaptador de fato aplicou. |
| 32 | [Aider](https://aider.chat/docs/usage/lint-test.html) | Executa testes e devolve erros ao agente. | Oferece comandos curtos para repetir a validação. Exibir uma ação autorizada para revalidar um critério específico. |
| 33 | [Cline](https://docs.cline.bot/core-workflows/checkpoints) | Guarda pontos de recuperação durante edições. | Permite restaurar uma versão ao revisar a conversa. Mostrar o que seria restaurado antes de confirmar. |
| 34 | [OpenCode](https://opencode.ai/docs/permissions/) | Configura permissões para operações de agentes. | Regras por ferramenta e caminho. Exibir a regra aplicável a uma recusa sem ampliá-la automaticamente. |
| 35 | [Kiro Specs](https://kiro.dev/docs/specs/) | Organiza requisitos, critérios e tarefas. | Possui fluxo próprio para correção de defeitos. Registrar comportamento observado, esperado e o que deve continuar funcionando. |
| 36 | [GitHub Spec Kit](https://github.github.com/spec-kit/) | Organiza especificação, plano e tarefas que o Evo já consome. | Distingue criação de funcionalidade e reparação de defeito. Preservar essa intenção na ficha da tarefa. |
| 37 | [OpenSpec](https://github.com/Fission-AI/OpenSpec) | Mantém propostas e especificações por mudança. | Explicita a motivação da mudança. Mostrar ao revisor quais requisitos foram modificados. |
| 38 | [BMAD Method](https://github.com/bmad-code-org/BMAD-METHOD) | Organiza papéis e fluxos de desenvolvimento. | Personalização por projeto. Explicar de onde veio cada orientação aplicada ao agente. |
| 39 | [Task Master](https://github.com/eyaltoledano/claude-task-master) | Planeja tarefas e dependências. | Expor dependências e caminho de desbloqueio antes de iniciar o agente. |
| 40 | [OpenClaw](https://docs.openclaw.ai/tools/loop-detection.md) | Monitora repetição de chamadas de ferramenta. | Distingue aviso de bloqueio. Tratar a repetição como sinal auxiliar, pois chamadas iguais podem ter resultados novos. |

## Três comparações que mudam a prioridade

| Problema | O que o Evo já faz | O que a referência acrescenta | Como verificar o ganho |
| --- | --- | --- | --- |
| Repetição sem avanço | Registra casos com falha, detecta algumas alternâncias e investiga novamente após a revisão na MEL-41. | [OpenHands](https://docs.openhands.dev/sdk/arch/conversation) observa uma janela de ações. [Ralph Workflow](https://github.com/Ralph-Workflow/Ralph-Workflow) explicita rotas distintas de retorno. Combinar o histórico recente com a evidência da asserção. | A correção parcial que revelou outra asserção deve avançar. A repetição sem mudança deve continuar limitada. |
| Consumo sem previsão | A CLI limita tentativas e duração das chamadas. | [Hats](https://hats.sh/) acompanha custo por iteração. [GSD 2](https://github.com/gsd-build/gsd-2/blob/main/docs/user-docs/cost-management.md) permite pausar por teto. Para um modelo local, medir primeiro tempo ativo. | Reproduzir o histórico com diferentes limites, medir interrupções indevidas e preservar a melhor candidata. |
| Decisão pouco informada | A MEL-40 oferece objetivo, hipótese anterior e dois rascunhos gerais. | [Archon](https://github.com/coleam00/Archon) apresenta uma recomendação com justificativa e escolhas. [Fabro](https://github.com/fabro-sh/fabro) mantém saídas e conclusões por etapa. | O usuário deve localizar o que mudou, a fonte e a consequência de cada alternativa. Nenhuma recomendação deve ser enviada automaticamente. |

A [especificação Attractor](https://github.com/strongdm/attractor/blob/main/attractor-spec.md) complementa Kilroy e Fabro com destinos de recuperação e limites por etapa. É uma referência de projeto, sem contar como outra implementação.

## O que preservar no EvoHarness

- **Controle do aceite pelo executor local.** O parecer de outro agente pode explicar a falha. A aprovação continua exigindo o resultado do comando e a evidência de cada critério. Um placar de confiança, como o do [crítico do OpenHands](https://docs.openhands.dev/openhands/usage/agent-canvas/critic), serviria apenas para priorizar a revisão.
- **Separação da candidata e do teste.** O EvoHarness verifica o teste na base e na candidata, protege os casos anteriores e usa controles de sensibilidade onde há suporte. Na T016, a remoção de um campo comprovou que o teste corrigido ainda detectava aquele defeito.
- **Independência de agente e tecnologia.** Os exemplos de revisão cruzada e limites de custo são opcionais. Não exigir um segundo provedor, execução em nuvem ou estimativas financeiras para usar um modelo local.

## O que o Bomber comprovou

A execução interrompida da T016 usou `1.21.1`. O diário local `92b75715a8424d61a6ffb7619b8a30d7.json` registrou 24 etapas. As etapas 13 a 24 eram chamadas de implementação. Somei `agent_duration_sec` apenas dessas 12 chamadas e contei `agent_exit_code == 124`. O conjunto de quatro casos com falha permaneceu igual em sete árvores Git distintas. Trocar arquivos por si só não demonstrou avanço.

| Indicador | Resultado |
| --- | ---: |
| Tempo acumulado do agente nas 12 chamadas | 6.772,652 s, cerca de 1 h 53 min |
| Chamadas que atingiram o limite | 7 de 12 |
| Tempo dessas sete chamadas | 4.623,351 s, cerca de 68% do tempo do agente |
| Teste de aceite original em cópia isolada | 14 de 18 passaram |
| Mesma candidata após direcionar a leitura ao objeto correto | 18 de 18 passaram |
| Mesmo experimento removendo o campo obrigatório `ts` | 17 de 18 passaram |

A causa confirmada foi a leitura do bloco errado pelo teste gerado. A investigação original e a revisão da [MEL-41](detalhes-das-melhorias.md#mel-41) estão no [histórico](historico-de-problemas.md#pergunta-aceite). O tempo observado não é uma estimativa de economia garantida. A nova execução `7446072e` com `1.26.1` ainda estava na criação do teste de aceite às 19h10 de Fortaleza. Ela não entrou nos totais.

## Problema reproduzido na versão 1.26.1

O EvoHarness pode encerrar a tarefa quando uma correção revela outra falha **dentro do mesmo caso**. O [leitor TAP](../adapters/tap_acceptance.py) ordena os nomes e mantém repetições. A ordem não explica a T016. Quando há nomes disponíveis, [`_failed_cases`](../core/loop.py) usa o critério e os nomes em preferência ao diagnóstico. Após atribuir a origem ao produto, o núcleo pode considerar a próxima reprovação do mesmo caso uma repetição e encerrar a etapa.

Verifiquei duas partes separadamente. Em um teste real do Node com o nome `total`, os valores 0 e 1 falharam em asserções diferentes e geraram a mesma identidade TAP. O valor 2 passou. Em um teste do núcleo com repositório Git temporário, simulei o executor e o diagnóstico de produto para observar a passagem de etapa com cinco tentativas disponíveis.

| Tentativa | Valor | Evidência | Decisão observada |
| ---: | ---: | --- | --- |
| 1 a 3 | −3, −2, −1 | Falha em `total > 0` | Três ocorrências e investigação atribuída ao produto |
| 4 | 1 | A primeira asserção passou. A falha mudou para `total == 2`. | O contador chegou a 4 e a etapa terminou. |
| 5 | 2 | Próximo valor programado no agente de teste | A chamada não ocorreu. |

Na raiz do EvoHarness, execute o caso abaixo. No commit `11d0a4a`, a opção `--runxfail` expõe a falha. Com a MEL-42.2, o mesmo teste deve passar na quinta tentativa e o marcador foi removido.

```powershell
python -m pytest tests/test_loop_decisions.py -k new_assertion_in_same_case --runxfail -q
```

A reprodução não demonstra que a T016 sofreu esse segundo problema. A [MEL-42](detalhes-das-melhorias.md#mel-42) mantém a correção da MEL-41 e acrescenta evidência para a comparação.

## Como testar as propostas sem depender do modelo

1. Reproduzir cenários fixos com o mesmo repositório, agente determinístico e orçamento. Incluir repetição real, segunda asserção, duração variável, perda de um caso, falha ambiental e revisão do teste.
2. Medir tarefas aprovadas corretamente, aprovações indevidas, interrupções prematuras, chamadas e tempo ativo. Separar respostas humanas e tempo parado.
3. Só então repetir os cenários com um modelo local. Comparar o mesmo estado inicial e preservar o resultado negativo quando uma proposta piorar a aprovação.

Em 31/12/2026, a seleção de decisões do núcleo registrou 63 testes aprovados e uma falha esperada, reproduzida também com `--runxfail`. Os 19 testes de referências documentais passaram.

O [SWE-bench](https://www.swebench.com/SWE-bench/guides/evaluation/) inspira a execução reproduzível de alterações contra testes reais. O [PIT](https://pitest.org/quickstart/basic_concepts/) distingue mutação sobrevivente de linha sem cobertura. O [mutmut](https://mutmut.readthedocs.io/en/latest/) reaproveita trabalho anterior. Essas três ferramentas especializadas orientam a avaliação e ficam fora da classificação de orquestradores. Os adaptadores do Evo devem continuar responsáveis pela linguagem e pelo formato do relatório. O núcleo deve continuar decidindo com evidência independente do agente.
