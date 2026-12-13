# EvoHarness

- Sempre que identificar um problema, registre-o em `docs/historico-de-problemas.md`, mesmo que a correção fique pendente. Inclua data, contexto, evidência, impacto e estado. Diferencie causas confirmadas de hipóteses. Se o problema já estiver documentado, acrescente a nova ocorrência ao registro existente.
- Sempre que implementar uma mudança, registre no mesmo conjunto de alterações o que foi implementado, por que foi necessário e como foi validado. Use o documento correspondente em `docs/` e vincule a implementação ao registro do problema ou da melhoria, quando houver.

- O agente escreve os testes e implementa o comportamento em etapas separadas. O EvoHarness identifica o runner, controla o escopo, executa os comandos e decide a passagem de etapa com base na evidência.

- O EvoHarness é agnóstico de tecnologia. O núcleo coordena tarefas, comandos de aceite, retentativas e telemetria. Os adaptadores descobrem o comando nativo do projeto e reutilizam leitores por formato de relatório, como TAP.
- O EvoHarness também é independente de agente e da fonte de tarefas. `--task`, `--tasks-file` e `--speckit` alimentam o mesmo loop. O agente é escolhido pelo projeto ou pela execução via `agent_cmd`. Integrações com fornecedores, CLIs e Spec Kit ficam nas bordas do núcleo.
- Monte um prompt novo por chamada ao agente. Se a CLI configurada retomar uma sessão, essa política pertence à integração da CLI. Use o runner nativo do projeto e apenas o contexto relevante para a etapa. `--tdd` habilita a descoberta e criação de aceite em qualquer fonte de tarefas.
- Agentes, testes, checkpoints e rollback devem preservar os documentos e alterações locais em `specs/`, `.specs/` e `.specify/`. Na execução com `--speckit`, só o EvoHarness troca os checkboxes da tarefa aprovada de `[ ]` para `[x]` no `tasks.md` selecionado. As demais etapas do Spec Kit ficam com o agente escolhido pelo usuário.
- Para validar uma tarefa orquestrada no projeto-alvo, reuse um teste funcional que já reproduza a falha. Quando faltar cobertura, peça ao agente somente o teste, observe a falha e então implemente. Uma falha de ambiente pede diagnóstico. Preserve o teste como regressão e execute-o antes de aprovar a tarefa.
- Para cada defeito novo da CLI ou do núcleo Python do EvoHarness identificado durante uma execução, acrescente pelo menos um novo caso de regressão à suíte Python do EvoHarness, mesmo quando um teste existente ajudar no diagnóstico. O novo caso pode entrar em um arquivo de testes existente. Registre a evidência da execução, reproduza a falha ou simule a condição externa de forma determinística e confirme que o caso falha antes da correção e passa depois. Inclua o caso no mesmo conjunto de alterações da correção.
- Ao corrigir falhas de orquestração observadas em um projeto, reproduza o problema com uma tarefa pequena e independente do domínio. Teste a decisão do núcleo pelo resultado do runner, pela sequência de fases e pelo estado produzido. Reserve verificações de sintaxe e formatos de relatório para os adaptadores.
- Trate critérios explícitos como obrigações independentes. Preserve a origem e a evidência de cada um. Um comando genérico de regressão não substitui a evidência de um critério inconclusivo.
- Mantenha a regressão da CLI em `tests/` e os aceites do Desktop em `tests_desktop/`. A coleta padrão executa a regressão da CLI. Para validar o Desktop, execute primeiro a regressão da CLI e depois os aceites do Desktop.
- Para a meta de cobertura da CLI Python, use o escopo de produção `harness.py`, `core/` e `adapters/`. Meça linhas e decisões e vincule os casos e fluxos especificados a testes com asserções observáveis. O critério de conclusão é 100% em ambas as medições e evidência para todos os casos inventariados.
- Use o histórico para identificar padrões de falha e propor ajustes de contexto, granularidade ou validação. Alterações no próprio EvoHarness passam por revisão e testes.
- Ao concluir uma melhoria registrada em `docs/backlog-de-melhorias.md`, confirme os critérios de conclusão e atualize o estado do item na tabela para **Implementada** no mesmo conjunto de alterações. Se a entrega for parcial, registre o que foi implementado e o que falta. Inclua na descrição do item a evidência de validação disponível.
- Aplique orientações aprendidas após aprovação explícita e apenas à etapa relevante. Use o histórico como evidência e mantenha as verificações de aceite independentes.
- Quando mudar comandos, opções ou comportamento do EvoHarness, revise no mesmo conjunto de alterações o README, os exemplos de configuração, o guia aplicável e os documentos em `docs/`. Atualize os diagramas afetados, incluindo os Mermaid, e confira suas etapas, decisões e estados contra o código e os testes antes de concluir. Em documentos que também descrevem propostas, identifique o que já está implementado.
- Atualize a versão do pacote em `pyproject.toml` no mesmo conjunto de alterações do EvoHarness. Use o formato `MAJOR.MINOR.PATCH`.
  - **MINOR:** ao adicionar uma funcionalidade ou fazer uma mudança significativa, incremente `MINOR` e redefina `PATCH` para zero. Exemplo `0.3.0` → `0.4.0`.
  - **PATCH:** ao corrigir um bug ou fazer um pequeno ajuste em uma funcionalidade existente, incremente `PATCH`. Exemplo `0.3.1` → `0.3.2`.
- Crie tags de release e crie ou publique uma release somente mediante solicitação explícita do usuário. Alterar a versão em `pyproject.toml` ou criar um commit, por si só, não autoriza uma release.
- Depois de validar mudanças no EvoHarness, atualize a instalação local a partir deste repositório e verifique que o comando `evoharness` instalado usa o código atualizado.

## Escrita da documentação

- Escreva em português do Brasil. Use o nome exato de comandos, opções, campos, caminhos e estados em código inline.
- Comece cada seção pelo que o leitor consegue fazer ou pelo comportamento que ele precisa entender. Em um procedimento, indique onde executar o comando, quando usá-lo e qual resultado esperar.
- Explique termos técnicos e identificadores na primeira ocorrência. Use o mesmo termo para o mesmo conceito. Escreva `validação inicial` para a checagem anterior à chamada do agente e `teste de aceite` para o teste que comprova um critério.
- Diga quem executa cada ação. Use `EvoHarness` para o orquestrador, `agente` para quem escreve o teste ou a implementação e `Desktop` para o aplicativo. Prefira frases curtas em voz ativa.
- Organize decisões na ordem em que acontecem. Para cada bloqueio, informe a causa, a evidência disponível e a ação possível. Use tabelas ou diagramas quando houver caminhos alternativos.
- Identifique propostas como propostas. Confira exemplos, mensagens e diagramas com o código e mantenha a explicação principal em um lugar, com links nas demais páginas.
