# EvoHarness

- O EvoHarness é agnóstico de tecnologia. O núcleo coordena tarefas, comandos de aceite, retentativas e telemetria. Os adaptadores descobrem o comando nativo do projeto e reutilizam leitores por formato de relatório, como TAP.
- O EvoHarness também é independente de agente e da fonte de tarefas. `--task`, `--tasks-file` e `--speckit` alimentam o mesmo loop. O agente é escolhido pelo projeto ou pela execução via `agent_cmd`. Integrações com fornecedores, CLIs e Spec Kit ficam nas bordas do núcleo.
- Monte um prompt novo por chamada ao agente. Se a CLI configurada retomar uma sessão, essa política pertence à integração da CLI. Use o runner nativo do projeto e apenas o contexto relevante para a etapa. `--tdd` habilita a descoberta e criação de aceite em qualquer fonte de tarefas.
- Agentes, testes, checkpoints e rollback devem preservar os documentos e alterações locais em `specs/`, `.specs/` e `.specify/`. Na execução com `--speckit`, só o EvoHarness troca os checkboxes da tarefa aprovada de `[ ]` para `[x]` no `tasks.md` selecionado. As demais etapas do Spec Kit ficam com o agente escolhido pelo usuário.
- Reuse um teste funcional que já reproduz a falha. Quando faltar cobertura, peça ao agente somente o teste, observe a falha e então implemente. Uma falha de ambiente pede diagnóstico. Preserve o teste como regressão e execute-o antes de aprovar a tarefa.
- Trate critérios explícitos como obrigações independentes. Preserve a origem e a evidência de cada um. Um comando genérico de regressão não substitui a evidência de um critério inconclusivo.
- Use o histórico para identificar padrões de falha e propor ajustes de contexto, granularidade ou validação. Alterações no próprio EvoHarness passam por revisão e testes.
- Aplique orientações aprendidas após aprovação explícita e apenas à etapa relevante. Use o histórico como evidência e mantenha as verificações de aceite independentes.
- Atualize o README, os exemplos de configuração e o guia aplicável quando mudar comandos, opções ou comportamento do EvoHarness.
- Depois de validar mudanças no EvoHarness, atualize a instalação local a partir deste repositório e verifique que o comando `evoharness` instalado usa o código atualizado.
