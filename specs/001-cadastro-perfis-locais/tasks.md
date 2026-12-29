---
description: "Tarefas da primeira entrega do EvoHarness Desktop"
---

# Tarefas da feature 001 · Cadastro e perfis locais

**Entradas** [Especificação](spec.md), [plano](plan.md), [modelo de dados](data-model.md),
[pesquisa](research.md), [IPC](contracts/ipc.md), [CLI e Skill](contracts/evoharness.md)
e [guia de validação](quickstart.md).

Os caminhos de código são relativos à raiz do repositório. `[P]` identifica tarefas em arquivos distintos que podem ser feitas
em paralelo após seus pré-requisitos. As verificações A01–A20 vêm da especificação.
Escreva os testes de contrato antes de implementar suas interfaces. Na implementação de
cada fluxo, reutilize o teste funcional que reproduz a falha ou observe a falha esperada
antes de corrigir. A última fase reúne a execução da matriz completa e suas evidências.

> **Histórico do Desktop.** O trabalho futuro segue as [tarefas do EvoHarness Web](../004-evoharness-web/tasks.md). Os aceites abaixo se referem ao protótipo nativo.

## Fase 1 · Preparação

- [X] T001 Preparar o projeto desktop com Tauri 2, Rust e React + TypeScript + Vite em `apps/desktop/src-tauri/Cargo.toml`, `apps/desktop/src-tauri/tauri.conf.json`, `apps/desktop/package.json` e `apps/desktop/vite.config.ts`, fixando versões e lockfiles. **Aceite** O projeto compila, a janela local abre em desenvolvimento e a compilação Vite alimenta a configuração Tauri.
- [X] T002 Preparar runners de verificação em `apps/desktop/package.json`, `apps/desktop/src-tauri/tests/support/mod.rs` e `apps/desktop/tests/e2e/wdio.conf.ts`. Depende de T001. **Aceite** Os comandos do guia executam verificação de tipos, Vitest, Cargo e WebdriverIO com dados isolados. O plugin de automação só entra no build de teste.

## Fase 2 · Fundação YAML e migrações

- [X] T003 Resolver e validar a raiz local em `apps/desktop/src-tauri/src/storage/root.rs`. Depende de T002. **Aceite A07, A20** Testes de integração confirmam a raiz local esperada por SO, erro de resolução e rejeição de sobreposição com repositório ou redirecionamento para fora da raiz autorizada.
- [X] T004 Definir os DTOs persistidos e validações em `apps/desktop/src-tauri/src/storage/documents.rs`. Depende de T003. Cite como restrições canônicas [data-model.md](data-model.md) para `Documento.kind`, `Documento.schema_version`, `Configurações.idioma`, `Configurações.retenção`, `Configurações.caminho_da_CLI`, `Catálogo.IDs`, `Catálogo.estado`, `Projeto.ID`, `Projeto.nome`, `Projeto.caminho`, `Projeto.vínculo`, `Projeto.modo`, `Projeto.escopo`, `Perfil.escopo`, `Perfil.valores`, `Histórico.data_UTC` e `Histórico.origem`. **Aceite A06–A08, A11, A20** Testes de ida e volta preservam escopos e valores, identificam versão inválida e futura, e rejeitam documentos de tipo ou campos incompatíveis com o esquema.
- [X] T005 Implementar bloqueio, revisão esperada e publicação atômica com backup em `apps/desktop/src-tauri/src/storage/atomic.rs`. Depende de T004. **Aceite A08–A10** Falha antes de publicar o backup ou o candidato preserva o original. Após interrupção, o destino contém o documento antigo ou o novo completo. Uma revisão concorrente desatualizada falha sem sobrescrever.
- [X] T006 Implementar migrações, quarentena e restauração validada em `apps/desktop/src-tauri/src/storage/recovery.rs`, conforme [data-model.md](data-model.md) para `Recuperação.tipo`, `Recuperação.escopo`, `Recuperação.original` e `Recuperação.motivo`. Depende de T005. **Aceite A08, A09** Fixture de versão anterior migra após backup, mantém valores existentes e aplica padrões novos. Original inválido fica preservado byte a byte. Versão futura permanece intacta. Restauração requer escolha e cópia válida revalidada.
- [X] T007 [P] Implementar a retenção configurável em `apps/desktop/src-tauri/src/storage/retention.rs`, conforme [data-model.md](data-model.md) para `Configurações.retenção` e `Histórico.data_UTC`. Depende de T005. **Aceite A10** Com relógio controlado, retém dez das onze cópias mais recentes por escopo e tipo, preserva o registro de 89 dias e expira o de 91. Desativar cada política preserva seus dados, e uma cópia necessária à recuperação em curso fica protegida.

## Fase 3 · Contratos CLI/Skill e base IPC

- [X] T008 Criar casos de contrato para a introspecção sem escrita do EvoHarness em `tests/test_cli_capabilities.py`. Depende de T006 e T007. **Aceite** Os testes especificam JSON versionado, identidade, versão e capacidade de inicialização, e registram falha esperada na CLI que ainda não fornece o contrato.
- [X] T009 [P] Criar testes dos adaptadores em `apps/desktop/src-tauri/tests/external_contract.rs` e de DTOs, erros, permissões e eventos em `apps/desktop/src-tauri/tests/ipc_contract.rs`. Depende de T006 e T007. **Aceite** Há fixtures para CLI ausente, inválida, incompatível e com timeout, Skill com prova e sem vigência, e IPC com entradas válidas e inválidas. As asserções verificam também saída sanitizada.
- [X] T010 Implementar `evoharness capabilities --json` em `harness.py` com a identidade do pacote em `core/release.py`. Atualizar versão MINOR em `pyproject.toml`, revisar e atualizar `README.md`, `core/assets/config.example.yaml`, o guia `core/assets/skills/evoharness-orchestrator/SKILL.md` e os documentos e diagramas afetados sob `docs/`. Depende de T008. **Aceite A03, A20** Testes do núcleo passam, a consulta não altera o repositório e o comando instalado a partir do checkout informa o novo contrato e versão. Revisão confere documentação e diagramas com código e testes.
- [X] T011 Implementar descoberta, classificação da CLI, inicialização e instalação assistida em `apps/desktop/src-tauri/src/integrations/cli.rs`. Depende de T009 e T010. **Aceite A01–A03, A17, A20** PATH ou seleção explícita encontra o executável. Apenas contrato compatível habilita `init --repo`, sem `--force`. Valida as pós-condições. Oferece manual por plataforma e automático apenas para método aprovado e validado. Após instalação, repete a inspeção e não encaminha opções sem verificação.
- [X] T012 [P] Implementar o inspetor de Skill em `apps/desktop/src-tauri/src/integrations/skill.rs`. Depende de T009. **Aceite A04, A05, A11** Uma fonte reconhecida e vigente identifica projeto, execução e estado. Resultado terminal aparece como histórico. Fonte ausente, conflitante, obsoleta ou ilegível produz estado atual indisponível. Nenhuma consulta abre processo CLI no modo Skill.
- [X] T013 [P] Implementar inspeção de caminhos e identidade do projeto em `apps/desktop/src-tauri/src/integrations/project_path.rs`. Depende de T004. **Aceite A01, A02, A11, A12** Testes com Git temporário distinguem caminho acessível, alias duplicado, projeto movido com identidade verificável e repositório diferente ou sem prova de correspondência.
- [X] T014 Definir registro dos comandos, DTOs Serde, wrappers TypeScript, erros localizáveis e evento `desktop://state-changed` em `apps/desktop/src-tauri/src/ipc/mod.rs`, `apps/desktop/src-tauri/capabilities/main.json` e `apps/desktop/src/ipc/client.ts`. Depende de T009 e T011–T013. **Aceite** Tipos de entrada e saída são conferidos contra o contrato. Só a janela local autorizada invoca comandos declarados. Evento sanitizado após persistência faz o frontend reconsultar o estado.
- [X] T015 Implementar propostas e projeções sanitizadas em `apps/desktop/src-tauri/src/domain/consent.rs` e `apps/desktop/src-tauri/src/ipc/redaction.rs`. Depende de T014. **Aceite A13, A15–A18** Proposta vincula ação, conteúdo, destino e revisão, expira e é consumida uma vez. Cancelar ou trocar revisão ou destino impede gravação. O segredo sentinela não sai em DTOs, eventos, erros e diagnósticos.

## Fase 4 · US1 Configurar o primeiro projeto (P1)

**Teste independente** Abrir o app com catálogo vazio, repetir A01–A05 com CLI disponível,
ausente ou inválida e Skill com e sem evidência.

- [X] T016 [US1] Implementar o serviço de cadastro inicial e conectar `get_app_state`, `validate_project_path`, `inspect_cli`, `install_cli`, `inspect_skill` e `register_project` em `apps/desktop/src-tauri/src/domain/onboarding.rs` e `apps/desktop/src-tauri/src/ipc/onboarding.rs`. Depende de T014. **Aceite A01–A05** Catálogo vazio abre assistente, falhas não concluem cadastro, recuperação tem precedência sobre cadastro em catálogo inválido, e modo Skill é persistido sem invocar a CLI.
- [X] T017 [US1] Implementar a jornada do assistente em `apps/desktop/src/features/onboarding/Assistant.tsx` com seleção de modo, validação de caminho, tratamento da instalação e aviso Skill persistente. Depende de T016. **Aceite A01–A05** A UI permite corrigir e cancelar, exibe causas sanitizadas, pula instalação para CLI utilizável e abre o projeto cadastrado.

## Fase 5 · US2 Usar perfis e preservar dados locais (P1)

**Teste independente** Usar catálogo de teste com dois projetos e backups válidos e
inválidos. Verificar A06–A10 sem depender do cadastro pelo assistente.

- [X] T018 [P] [US2] Implementar serviço de perfis e preferências e ligar `get_profile`, `set_profile_scope`, `save_profile` e `save_settings` em `apps/desktop/src-tauri/src/domain/profiles.rs` e `apps/desktop/src-tauri/src/ipc/profiles.rs`. Depende de T015. **Aceite A06, A07, A10** Seleção de escopo copia o global só na primeira ativação, preserva o local inativo, mantém revisões e grava backup antes de substituir configurações existentes.
- [X] T019 [P] [US2] Ligar `list_recovery_options`, `preview_restore` e confirmação da restauração em `apps/desktop/src-tauri/src/ipc/recovery.rs` ao serviço de recuperação. Depende de T006 e T015. **Aceite A09** Apenas cópia válida do escopo esperado pode ser restaurada após confirmação. Sem cópia válida, dados afetados permanecem indisponíveis e o original é preservado.
- [X] T020 [US2] Implementar edição de perfis, preferências, seleção de cópia e recuperação em `apps/desktop/src/features/profiles/Profiles.tsx` e `apps/desktop/src/features/recovery/Recovery.tsx`. Depende de T018 e T019. **Aceite A06–A10, A18** A UI identifica o escopo, permite consultar versão e retenção, avisa sobre texto plano e não exibe valores secretos armazenados.

## Fase 6 · US3 Reabrir, localizar e remover projetos (P1)

**Teste independente** Usar um catálogo preparado, mover um repositório temporário e
testar A11–A14 com o caminho original inacessível.

- [X] T021 [P] [US3] Implementar listagem, abertura, modo e alteração de caminho em `apps/desktop/src-tauri/src/domain/projects.rs` e `apps/desktop/src-tauri/src/ipc/projects.rs`, ligando `list_projects` e `update_project`. Depende de T013 e T016. **Aceite A05, A11, A12, A14** Atualiza acessibilidade e evidência a cada consulta, preserva o ID na mudança validada e mantém o vínculo anterior se a prova faltar.
- [X] T022 [P] [US3] Implementar remoção pelo ID e retomada em `apps/desktop/src-tauri/src/domain/project_removal.rs` e `apps/desktop/src-tauri/src/ipc/project_removal.rs`. Depende de T015. **Aceite A13** Prévia enumera o escopo, cancelamento preserva arquivos, e confirmação apaga somente os dados autorizados, inclusive em backups compartilhados. Falha parcial é registrada e permite repetição idempotente após reabertura.
- [X] T023 [US3] Implementar listagem, abertura automática, cadastro adicional, correção de caminho e confirmação de remoção em `apps/desktop/src/features/projects/Projects.tsx`. Depende de T017, T021 e T022. **Aceite A11–A14** Um projeto acessível abre diretamente. Vários aparecem com estado verificável ou indisponível. Mudança, cancelamento e retomada de remoção aparecem com o resultado correspondente.

## Fase 7 · US4 Transferir perfis com controle sobre segredos (P2)

**Teste independente** Importar e exportar perfis de teste com segredo sentinela e
executar A15–A18 sem acesso à instalação real da CLI para os casos simulados.

- [X] T024 [US4] Implementar importação e exportação em `apps/desktop/src-tauri/src/domain/transfer.rs` e `apps/desktop/src-tauri/src/ipc/transfer.rs`, conforme [data-model.md](data-model.md) para `Exportação.versão`, `Exportação.perfil` e `Exportação.segredos`. Depende de T011, T015 e T018. **Aceite A15–A18** Importação valida esquema, calcula diferenças sem segredos e preserva opções inativas. Substituição confirmada cria backup. Exportação omite segredos por padrão e exige consentimento distinto para incluí-los.
- [X] T025 [US4] Implementar escolha de arquivo e escopo, prévia de diferenças, avisos e confirmação em `apps/desktop/src/features/profiles/Transfer.tsx`. Depende de T024. **Aceite A15–A18** Arquivo inválido ou cancelamento preserva o perfil. A UI informa risco e destino antes de gravar com segredos e nunca mostra os valores em prévias ou erros.

## Fase 8 · Validação de contrato e fluxos críticos

As execuções no Windows e em Linux com WebKitGTK e Xvfb estão registradas em
[validation.md](validation.md). O contrato ampliado de T027 passou nos dois
sistemas para as três fontes de tarefas da CLI. A evidência de independência da
Skill segue nesta fase. Windows e Linux compõem o aceite da primeira versão.

- [X] T026 [P] Finalizar as traduções e a validação de chaves em `apps/desktop/src/locales/pt-BR.json`, `apps/desktop/src/locales/en.json` e `apps/desktop/src/locales/i18n.test.ts`. Depende de T017, T020, T023 e T025. **Aceite A20** Toda chave usada pelos fluxos está nos dois idiomas. Uma sessão nova abre em pt-BR e o inglês escolhido é preservado após reabertura.
- [x] T027 [P] Completar A19 e conferir os contratos de `apps/desktop/src-tauri/tests/cli_native_contract.rs` em Windows e Linux. Depende de T017, T021 e T024. **Aceite A01–A03, A05, A17, A19, A20** Reutilize a evidência da CLI atual e anterior, da inicialização e das três fontes de tarefas já registrada em [validation.md](validation.md). Com o Desktop fechado, execute a Skill distribuída por meio de um agente real em um repositório de teste. Colete agente, fonte, resultado e preservação byte a byte de `specs/`, `.specs/` e `.specify/`, ressalvada a atualização autorizada do checkbox pelo EvoHarness.
- [X] T028 [P] Consolidar testes de integração de armazenamento em `apps/desktop/src-tauri/tests/storage_recovery.rs` e de proteção de segredos em `apps/desktop/src-tauri/tests/profile_consent.rs`. Depende de T020, T022 e T024. **Aceite A06–A10, A13, A15–A18** Testes exercitam falhas de escrita, perda de validade da confirmação, retenção, recuperação, remoção parcial, troca de perfis e ausência do segredo sentinela nas superfícies protegidas.
- [x] T029 [P] Completar as jornadas de `apps/desktop/tests/e2e/desktop.spec.ts` em Windows e Linux conforme [quickstart.md](quickstart.md). Depende de T026 e T028. **Aceite A01–A18, A20** Cruze as jornadas existentes com [validation.md](validation.md) e cubra as lacunas da janela nativa. Inclua revisão e confirmação de importação válida, rejeição de YAML inválido e persistência após encerrar e reabrir o app. Use a fixture de versão anterior de `apps/desktop/src-tauri/tests/storage_recovery.rs` para A08. Colete evidência por cenário e plataforma.
- [x] T030 Revisar o portão constitucional em [validation.md](validation.md). Depende de T027 e T029. **Aceite** Consolidar A01–A20 por cenário com origem, plataforma, versão, resultado e evidência individual em Windows e Linux. Conferir os seis princípios da Constituição 2.0.1, a revisão do núcleo e da documentação afetada e a versão da CLI instalada. Manter aberto todo critério aplicável com evidência inconclusiva.

## Dependências e estratégia de entrega

```text
Preparação → YAML e migração → contratos CLI/Skill → base IPC
                                                     ├─ US1 Assistente ────┐
                                                     ├─ US2 Perfis ──────┐ │
                                                     ├─ US3 Projetos ←───┼─┘
                                                     └─ US4 Transferir ←─┘
                                                              ↓
                                              Matriz nativa e aceite final
```

- **US1** valida o primeiro incremento após T017. T012 e T013 podem avançar em paralelo
  com a implementação do adaptador CLI ao cumprir seus próprios pré-requisitos.
- **US2** pode avançar com fixtures após T015. T018 e T019 usam arquivos distintos.
- **US3** pode validar remoção em paralelo à listagem e mudança de caminho com T021 e T022.
  O cadastro adicional usa o assistente de US1.
- **US4** usa o serviço de perfil de US2 e o contrato já verificado da CLI. A validação de
  exportação e importação em T028 pode ocorrer em paralelo ao teste da CLI real em T027.
- **Aceite.** T027 e T029 podem coletar evidências em paralelo. T030 consolida os
  resultados no registro de validação antes de T039.

O MVP demonstrável é o assistente de US1 com a fundação YAML e os contratos. A entrega
001 completa inclui as quatro histórias e o portão multiplataforma. O modo Skill mantém
o estado indisponível quando as fontes existentes não sustentam a verificação. A
instalação automática só é habilitada por plataforma após comprovar seu método.

| Verificação final | Cenários registrados individualmente |
| --- | --- |
| Assistente e modos | A01, A02, A03, A04, A05 |
| Perfis, armazenamento e recuperação | A06, A07, A08, A09, A10 |
| Abertura, caminhos e remoção | A11, A12, A13, A14 |
| Transferência e segredos | A15, A16, A17, A18 |
| Independência e execução nativa | A19, A20 |


## Fase 9 · Convergência

As tarefas abaixo registram as lacunas observadas após a implementação da fase 1. Execute as tarefas de origem nas fases e na ordem de dependências já definidas. Reaproveite seus resultados e evidências para verificar o fechamento de cada achado.

- [X] T031 **CRITICAL · F01** Concluir T003–T007 e demonstrar a persistência YAML versionada fora dos repositórios, a gravação atômica com backup, a migração e recuperação validadas e a retenção configurável. Evidência em [validation.md](validation.md). Origem: RF-09, RF-11, RF-12, A07–A10, Constituição IV e decisão de persistência do plano (missing).
- [X] T032 **CRITICAL · F02** Concluir T008–T013 e verificar a consulta de capacidades sem escrita na CLI instalada, a descoberta e inicialização validadas, as instruções de instalação, a inspeção somente leitura da Skill e a identidade verificável de caminhos. Evidência em [validation.md](validation.md). Origem: RF-02–RF-05, RF-07, RF-16, A01–A05, A12, A17, A19 e Constituição I–II (missing).
- [X] T033 **CRITICAL · F03** Concluir T014–T015 e demonstrar o IPC tipado restrito à janela local, o evento sanitizado após persistência e as confirmações vinculadas à ação, ao escopo, ao destino e à revisão. Evidência em [validation.md](validation.md). Origem: decisão de IPC do plano, RF-08, RF-13–RF-15, A13, A15–A18 e Constituição IV (missing).
- [X] T034 **CRITICAL · F04** Concluir T016–T017 e verificar o assistente com catálogo vazio, falhas corrigíveis, recuperação com precedência sobre cadastro, delegação à CLI e configuração em modo Skill com aviso persistente. Evidência em [validation.md](validation.md). Origem: RF-01–RF-05, A01–A05 e CS-01 (missing).
- [X] T035 **CRITICAL · F05** Concluir T018–T020 e verificar os escopos de perfil, a cópia global na primeira ativação local, a preservação após reabertura, a consulta e edição da retenção e a restauração de cópia válida mediante confirmação. Evidência em [validation.md](validation.md). Origem: RF-10–RF-12, RF-15, A06–A10, A18 e CS-02 (missing).
- [X] T036 **CRITICAL · F06** Concluir T021–T023 e verificar abertura direta, listagem com estado atualizado, cadastro adicional, atualização de caminho com identidade preservada e remoção confirmada e retomável, inclusive com backup compartilhado. Evidência em [validation.md](validation.md). Origem: RF-05–RF-08, A11–A14, CS-03 e Constituição IV–V (missing).
- [X] T037 **HIGH · F07** Concluir T024–T025 e verificar importação para o escopo escolhido com prévia sanitizada e backup, exportação com exclusão padrão de segredos e consentimento distinto para incluí-los, e preservação de opções incompatíveis como inativas. Evidência em [validation.md](validation.md). Origem: RF-13–RF-16, A15–A18 e CS-04 (missing).
- [X] T038 **HIGH · F08** Concluir T026 e integrar `i18next` e `react-i18next` com recursos locais, padrão e fallback `pt-BR`, preferência `en` persistida e teste de paridade das chaves. Evidência em [validation.md](validation.md). Origem: RF-18, A20, CS-06 e decisão de interface do plano (missing).
- [x] T039 Fechar F09 em [validation.md](validation.md) após T030. **Aceite** Verificar que as evidências reunidas por T027–T030 cobrem A01–A20 em Windows e Linux conforme a matriz obrigatória. Origem em RF-17–RF-18, CS-01–CS-06 e Constituição I–VI.
