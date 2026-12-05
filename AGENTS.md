# EvoHarness

- O EvoHarness é agnóstico de tecnologia. O núcleo coordena tarefas, comandos de aceite, retentativas e telemetria. Os adaptadores descobrem o comando nativo do projeto e reutilizam leitores por formato de relatório, como TAP.
- O EvoHarness também é independente de agente e da fonte de tarefas. `--task`, `--tasks-file` e `--speckit` alimentam o mesmo loop. O agente é escolhido pelo projeto ou pela execução via `agent_cmd`. Integrações com fornecedores, CLIs e Spec Kit ficam nas bordas do núcleo.
- Monte um prompt novo por chamada ao agente. Se a CLI configurada retomar uma sessão, essa política pertence à integração da CLI. Use o runner nativo do projeto e apenas o contexto relevante para a etapa. `--tdd` habilita a descoberta e criação de aceite em qualquer fonte de tarefas.
- Agentes, testes, checkpoints e rollback devem preservar os documentos e alterações locais em `specs/`, `.specs/` e `.specify/`. Na execução com `--speckit`, só o EvoHarness troca os checkboxes da tarefa aprovada de `[ ]` para `[x]` no `tasks.md` selecionado. As demais etapas do Spec Kit ficam com o agente escolhido pelo usuário.
- Reuse um teste funcional que já reproduz a falha. Quando faltar cobertura, peça ao agente somente o teste, observe a falha e então implemente. Uma falha de ambiente pede diagnóstico. Preserve o teste como regressão e execute-o antes de aprovar a tarefa.
- Trate critérios explícitos como obrigações independentes. Preserve a origem e a evidência de cada um. Um comando genérico de regressão não substitui a evidência de um critério inconclusivo.
- Use o histórico para identificar padrões de falha e propor ajustes de contexto, granularidade ou validação. Alterações no próprio EvoHarness passam por revisão e testes.
- Aplique orientações aprendidas após aprovação explícita e apenas à etapa relevante. Use o histórico como evidência e mantenha as verificações de aceite independentes.
- Quando mudar comandos, opções ou comportamento do EvoHarness, revise no mesmo conjunto de alterações o README, os exemplos de configuração, o guia aplicável e os documentos em `docs/`. Atualize os diagramas afetados, incluindo os Mermaid, e confira suas etapas, decisões e estados contra o código e os testes antes de concluir. Em documentos que também descrevem propostas, identifique o que já está implementado.
- Atualize a versão do pacote em `pyproject.toml` no mesmo conjunto de alterações do EvoHarness. Use o formato `MAJOR.MINOR.PATCH`.
  - **MINOR:** ao adicionar uma funcionalidade ou fazer uma mudança significativa, incremente `MINOR` e redefina `PATCH` para zero. Exemplo `0.3.0` → `0.4.0`.
  - **PATCH:** ao corrigir um bug ou fazer um pequeno ajuste em uma funcionalidade existente, incremente `PATCH`. Exemplo `0.3.1` → `0.3.2`.
- Crie tags de release e crie ou publique uma release somente mediante solicitação explícita do usuário. Alterar a versão em `pyproject.toml` ou criar um commit, por si só, não autoriza uma release.
- Depois de validar mudanças no EvoHarness, atualize a instalação local a partir deste repositório e verifique que o comando `evoharness` instalado usa o código atualizado.
