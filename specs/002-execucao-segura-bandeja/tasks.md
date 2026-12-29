---
description: "Tarefas da segunda entrega do EvoHarness Desktop"
---

# Tarefas da feature 002 · Execução segura com bandeja

**Entradas** [Especificação](spec.md), [plano](plan.md), [modelo de dados](data-model.md),
[pesquisa](research.md), [IPC](contracts/ipc.md), [CLI e Skill](contracts/evoharness.md)
e [guia de validação](quickstart.md).

Os caminhos de código são relativos à raiz do repositório. `[P]` identifica tarefas em
arquivos distintos que podem ser feitas em paralelo após seus pré-requisitos. As
verificações B01–B25 vêm da especificação. Escreva os testes de contrato antes de
implementar suas interfaces. Na implementação de cada fluxo, reutilize o teste
funcional que reproduz a falha ou observe a falha esperada antes de corrigir.

> **Histórico do Desktop.** O trabalho futuro segue as [tarefas do EvoHarness Web](../004-evoharness-web/tasks.md). Os aceites abaixo se referem ao protótipo nativo.

## Fase 1 · Extensão do contrato e base de execução

- [x] T001 Criar casos de contrato para a execução em `apps/desktop/src-tauri/tests/execution_contract.rs`. Depende da entrega 001 concluída. **Aceite** Fixtures para: CLI com `auto-calibration:1` e `task-delay:1`, CLI 0.4.0 sem essas capacidades, processo que responde a SIGINT com código 130, processo que ignora SIGINT, processo que encerra antes do sinal, e CLI que aplica pausa entre tarefas. As asserções verificam saída sanitizada e ausência de segredos.
- [x] T002 Definir os DTOs de execução e o documento `execution-state.yaml` em `apps/desktop/src-tauri/src/storage/execution_documents.rs`. Depende de T001. Cite como restrições canônicas [data-model.md](data-model.md) para `ExecutionState.status`, `ExecutionState.lock`, `ExecutionState.started_at`, `ExecutionState.finished_at`, `ExecutionState.exit_code`, `ExecutionLock.app_pid`, `ExecutionLock.cli_pid`, `ExecutionLock.started_at` e `ExecutionLock.cli_started_at`. **Aceite B12** Testes de ida e volta preservam campos, identificam lock inválido, rejeitam mais de um lock ativo e validam transições de estado.
- [x] T003 Implementar o invoker de processo de execução com Job Object (Windows) e process group (Linux) em `apps/desktop/src-tauri/src/integrations/execution.rs`. Depende de T002. **Aceite** O processo é iniciado com working directory correto. A árvore de processos é encerrada ao fechar o handle. Timeout de encerramento é respeitado. Código de saída é capturado.
- [x] T004 [P] Implementar o lock global de execução em `apps/desktop/src-tauri/src/domain/execution_control.rs`. Depende de T002. **Aceite B12** Lock gravado ao iniciar e preservado ao deixar rodando. Antes de iniciar, verificar a identidade e a vigência da execução registrada. Remover a reserva após término confirmado e manter o índice para reconciliação.
- [x] T005 [P] Implementar a bandeja do sistema em `apps/desktop/src-tauri/src/domain/tray.rs`. Depende da entrega 001 concluída. **Aceite B18** Fechar a janela esconde a janela e mantém o processo e a bandeja. Menu da bandeja tem "Abrir janela" e "Sair". "Sair" sem execução ativa encerra o app. Testes nativos em Windows e Linux.
- [x] T006 [P] Estender o inspetor de capacidades para reconhecer `auto-calibration:1` e `task-delay:1` em `apps/desktop/src-tauri/src/integrations/cli.rs`. Depende de T001. **Aceite B04, B09, B10** CLI com os identificadores os expõe. CLI 0.4.0 sem eles não os expõe. Identificadores desconhecidos são ignorados sem erro.

- [x] T029 Migrar os perfis YAML da versão 1 para a 2 no armazenamento desktop. Aplicar [data-model.md](data-model.md) a `Profile.schema_version`, `Profile.scope`, `Profile.values.timeout_sec`, `Profile.values.extend_timeout_sec`, `Profile.values.auto_calibration` e `Profile.values.task_delay_sec`. **Aceite B01, B02, B06** Testar backup, preservação dos valores, novos campos nulos e recuperação após falha.

- [x] T030 Integrar a atividade verificável em modo Skill à decisão de início e à consulta da execução ativa. Depende de T004. **Aceite B12** Vincular a evidência ao projeto e à rodada, testar bloqueio de início via CLI em outro projeto e exibir o acompanhamento da execução Skill. Evidência ambígua resulta em indisponibilidade conforme a especificação.

## Fase 2 · Preparação e prévia (US1)

**Teste independente** Usar um projeto de teste em modo CLI com a CLI instalada
(e uma variante sem as opções de calibração e de pausa), variando perfil ativo,
parâmetros inválidos, opções incompatíveis e segredos, sempre sem concluir o início.

- [x] T007 Implementar a resolução de precedência em `apps/desktop/src-tauri/src/domain/execution_preparation.rs`. Depende de T002, T006 e T029. **Aceite B01–B03** Precedência: parâmetros explícitos > perfil local > perfil global > padrões internos. O resumo mostra valor efetivo, origem e encaminhamento para cada opção. Perfil global como fonte em projetos novos. Cópia na primeira ativação local.
- [x] T008 [P] Implementar a validação de parâmetros e dependências em `apps/desktop/src-tauri/src/domain/execution_preparation.rs`. Depende de T007. **Aceite B05, B07** Parâmetro inválido, dependência ausente ou combinação incompatível produzem `block_reason` no `ExecutionPreparation`. CLI não utilizável bloqueia tudo. Nenhum parâmetro sem verificação é encaminhado.
- [x] T009 [P] Implementar a estruturação em camadas (resumo, resumo encaminhado, prévia) e a suspensão de calibração em `apps/desktop/src-tauri/src/domain/execution_preparation.rs`. Depende de T007. **Aceite B03, B06, B08, B09, B10, B11** Resumo lista todas as opções com marcação. Resumo encaminhado contém apenas ativas compatíveis. Prévia derivada do encaminhado com segredos ocultos. Tempo explícito suspende calibração. Opções incompatíveis fora do encaminhado e da prévia. Mudança de compatibilidade preserva valores.
- [x] T010 [P] Implementar os comandos IPC `prepare_execution` e conectar o DTO `ExecutionPreparation` em `apps/desktop/src-tauri/src/ipc/execution.rs` e `apps/desktop/src/ipc/client.ts`. Depende de T007, T008 e T009. **Aceite** Tipos conferidos contra o contrato. `preparation_id` vinculado ao projeto, parâmetros e revisão. Expiração e invalidez após mudança.
- [x] T011 Implementar a UI de preparação em `apps/desktop/src/features/execution/Preparation.tsx`. Depende de T010. **Aceite B01–B11** A UI mostra o resumo em camadas, indica o escopo, explica as flags, bloqueia com explicação, mostra a prévia com segredos ocultos e exige confirmação explícita. Opções inativas aparecem como não encaminhadas.

## Fase 3 · Execução, parada e retomada (US2)

**Teste independente** Usar dois projetos de teste e um lote com duas tarefas,
iniciar uma execução, tentar iniciar outra, parar em pontos diferentes (durante
chamada ao agente e durante a pausa entre tarefas) e retomar.

- [x] T012 Implementar `start_execution` com lock, invocação e gravação do estado em `apps/desktop/src-tauri/src/domain/execution_control.rs`. Depende de T003, T004, T009, T010 e T030. **Aceite B08, B12** Início só com `preparation_id` válido. Lock gravado. Processo iniciado com parâmetros resolvidos. Segundo início com lock ativo falha.
- [x] T013 Implementar `stop_execution` com envio de SIGINT e verificação do resultado em `apps/desktop/src-tauri/src/domain/execution_control.rs`. Depende de T003 e T012. **Aceite B14, B15, B16** SIGINT enviado à árvore de processos. Aguarda código de saída e lê artefatos. Distingue chamada ativa (tarefa `INTERRUPTED`) de pausa (sem `INTERRUPTED`, lote interrompido). Sem verificação, resultado `Unverified`. Timeout de espera respeitado.
- [x] T014 [P] Implementar `resume_execution` delegada ao EvoHarness em `apps/desktop/src-tauri/src/domain/execution_control.rs`. Depende de T012. **Aceite B17** Retomada invoca a CLI novamente. Confirmação pelo processo vivo e continuidade no `run_log.json`. Sem confirmação, não relata retomada.
- [x] T015 [P] Implementar o acompanhamento por evidência em `apps/desktop/src-tauri/src/integrations/execution.rs`. Depende de T003. **Aceite B13** Lê `run_log.json` e o estado do processo. Expose apenas dados com evidência. Sem evidência = indisponível. Evento `desktop://execution-state` e `desktop://execution-progress` ao detectar mudança.
- [x] T016 [P] Implementar `get_execution_status`, `get_active_execution` e `list_execution_history` no IPC em `apps/desktop/src-tauri/src/ipc/execution.rs`. Depende de T012, T013, T014 e T015. **Aceite** DTOs conferidos. Erros no formato padrão. Sem segredos em saída.
- [x] T017 Implementar a UI de controle em `apps/desktop/src/features/execution/Control.tsx`. Depende de T016 e T011. **Aceite B12–B17** Acompanhamento com evidência ou indisponível. Botão de parar delega ao EvoHarness. Confirmação de parada só após resultado verificável. Retomada com confirmação. Bloqueio de início com acesso ao acompanhamento ativo.

## Fase 4 · Bandeja e saída (US3)

**Teste independente** Com uma execução ativa de teste, fechar a janela e reabri-la,
e sair do app exercitando as três escolhas, observando a continuidade do processo
e a evidência disponível.

- [x] T018 Implementar o diálogo de saída com as três escolhas em `apps/desktop/src/features/execution/ExitDialog.tsx` e `apps/desktop/src-tauri/src/domain/tray.rs`. Depende de T005 e T013. **Aceite B19, B20, B21** Diálogo com "deixar rodando", "parar e aguardar" e "cancelar". Cancelar mantém app aberto. Deixar rodando encerra o app, preserva o lock durável, execução continua. Parar e aguardar executa `stop_execution`; sem verificação, não afirma sucesso e volta à escolha.
- [x] T019 [P] Implementar o comportamento da janela: fechar → bandeja, "Sair" → diálogo ou encerramento em `apps/desktop/src-tauri/src/domain/tray.rs`. Depende de T005. **Aceite B18** `window.close()` esconde a janela. Menu da bandeja: abrir e sair. Sair sem execução encerra. Sair com execução abre diálogo. Reabrir retoma o acompanhamento.
- [x] T020 Implementar a integração da bandeja na UI e o evento `desktop://tray-state` em `apps/desktop/src/ipc/execution.rs` e `apps/desktop/src/features/execution/Control.tsx`. Depende de T018 e T019. **Aceite B18–B21** Evento de mudança de estado da bandeja. UI reage à reabertura. Teste nativo em Windows e Linux.

## Fase 5 · Reconciliação na reabertura (US4)

**Teste independente** Deixar uma execução de teste rodando ao sair do app (ou iniciar
uma execução fora do app) e reabri-lo nos três estados possíveis: ainda ativa e
verificável, resultado terminal verificável e verificação inconclusiva.

- [x] T021 Implementar o protocolo de reconciliação em `apps/desktop/src-tauri/src/domain/execution_reconciliation.rs`. Depende de T004, T015 e T016. **Aceite B22, B23, B24** Consulta o registro durável e a evidência da integração. Classifica como ativa com identidade da rodada e atividade vigente verificadas, terminal com registro legível vinculado à rodada mesmo sem código de saída, ou inconclusiva se faltar evidência. Exibe indisponibilidade no caso inconclusivo.
- [x] T022 [P] Implementar `check_execution_on_reopen` no IPC e conectar ao fluxo de abertura em `apps/desktop/src-tauri/src/ipc/execution.rs` e `apps/desktop/src-tauri/src/domain/tray.rs`. Depende de T021. **Aceite B22–B24** Comando executado na abertura do app após a inicialização. Resultado dirigido à UI de reconciliação.
- [x] T023 Implementar a UI de reconciliação em `apps/desktop/src/features/execution/Reconcile.tsx`. Depende de T022. **Aceite B22–B24** Ativa verificável: retoma acompanhamento. Terminal verificável: mostra resultado no histórico. Inconclusiva: exibe indisponível, retoma quando houver evidência.

## Fase 6 · Validação de contrato e fluxos críticos

Registre em [validation.md](validation.md) a evidência de cada cenário em Windows
e Linux, incluindo as três fontes de tarefas da CLI e a independência da Skill.
A evidência parcial da base de execução já está registrada nesse documento.

- [x] T024 [P] Finalizar as traduções e a validação de chaves em `apps/desktop/src/locales/pt-BR.json`, `apps/desktop/src/locales/en.json` e `apps/desktop/src/locales/i18n.test.ts`. Depende de T011, T017, T020 e T023. **Aceite B25** Toda chave usada pelos fluxos desta entrega está nos dois idiomas. Novos termos (pausa, calibração, parada segura, reconciliação) traduzidos.
- [x] T025 [P] Completar os testes de contrato de execução em `apps/desktop/src-tauri/tests/execution_contract.rs` e `apps/desktop/src-tauri/tests/cli_native_contract.rs` em Windows e Linux. Depende de T012, T013, T014 e T015. **Aceite B04, B07, B09, B10, B12–B17, B22–B24** CLI com e sem capacidades futuras. Parada em chamada ativa e em pausa. Lock global, inclusive bloqueio entre Skill e CLI. Reconciliação nos três estados, inclusive resultado terminal sem código de saída após reabertura. Códigos de saída. Artefatos legíveis e ilegíveis.
- [x] T026 [P] Consolidar testes de integração de execução em `apps/desktop/src-tauri/tests/execution_integration.rs`. Depende de T017, T020 e T023. **Aceite B01–B24** Testes exercitam: precedência, inativas na prévia, lock, parada (chamada e pausa), retomada, lock após saída, reconciliação, bandeja, segredos ausentes em todas as superfícies.
- [x] T027 [P] Completar as jornadas de `apps/desktop/tests/e2e/execution.spec.ts` em Windows e Linux conforme [quickstart.md](quickstart.md). Depende de T024 e T026. **Aceite B01–B25** Fluxos completos: preparação → início → acompanhamento → parada → retomada. Bandeira: fechar, reabrir, sair. Reconciliação: três estados. Coletar evidência por cenário e plataforma.
- [x] T028 Revisar o portão constitucional em [validation.md](validation.md). Depende de T025, T026 e T027. **Aceite** Consolidar B01–B25 por cenário com origem, plataforma, versão, resultado e evidência individual em Windows e Linux. Conferir os seis princípios da Constituição 2.0.1, a revisão do núcleo (se aplicável) e a versão da CLI instalada. Manter aberto todo critério aplicável com evidência inconclusiva.

## Dependências e estratégia de entrega

O EvoHarness lê as dependências no bloco abaixo, com os pré-requisitos à
esquerda e a tarefa dependente à direita.

```text
T001 → T002
T002 → T003
T002 → T004
T001 → T006
T004 → T030
T002, T006, T029 → T007
T007 → T008
T007 → T009
T007, T008, T009 → T010
T010 → T011
T003, T004, T009, T010, T030 → T012
T003, T012 → T013
T012 → T014
T003 → T015
T012, T013, T014, T015 → T016
T016, T011 → T017
T005, T013 → T018
T005 → T019
T018, T019 → T020
T004, T015, T016 → T021
T021 → T022
T022 → T023
T011, T017, T020, T023 → T024
T012, T013, T014, T015 → T025
T017, T020, T023 → T026
T024, T026 → T027
T025, T026, T027 → T028
```

- **Fase 1** é o pré-requisito de tudo. T003, T004, T005 e T006 podem avançar em
  paralelo após T002.
- **Fase 2** depende da base de execução (T002), das capacidades (T006) e da migração (T029). T008 e
  T009 usam o mesmo arquivo mas partes distintas; sequenciar para evitar conflito.
- **Fase 3** depende da preparação (T009) para os parâmetros e da base (T003, T004).
  T014 e T015 podem avançar em paralelo.
- **Fase 4** depende da parada (T013) e da bandeja (T005). T018 e T019 podem
  avançar em paralelo.
- **Fase 5** depende do lock (T004), da evidência (T015) e do IPC (T016).
- **Fase 6** é a convergência. T024–T027 podem coletar evidências em paralelo.
  T028 consolida.

O MVP demonstrável é a preparação com prévia e a execução com lock. A entrega
002 completa inclui as quatro histórias e o portão multiplataforma. A parada
segura e a reconciliação exigem a CLI com comportamento documentado.

| Verificação final | Cenários registrados individualmente |
| --- | --- |
| Preparação e prévia | B01, B02, B03, B04, B05, B06, B07, B08, B09, B10, B11 |
| Execução, parada e retomada | B12, B13, B14, B15, B16, B17 |
| Bandeira e saída | B18, B19, B20, B21 |
| Reconciliação | B22, B23, B24 |
| Multiplataforma | B25 |
