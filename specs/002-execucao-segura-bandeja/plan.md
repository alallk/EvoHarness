# Plano técnico · Segunda entrega do EvoHarness Desktop

**Branch Git** `002-execucao-segura-bandeja` | **Data** 2026-12-06 | **Spec** [002](spec.md)

## Resumo

Implementar configuração e prévia da execução, execução com lock global, parada segura
delegada, retomada, bandeja do sistema e reconciliação na reabertura. O domínio Rust
resolve precedência, valida opções contra o contrato da CLI, delega a execução e a
parada ao EvoHarness e classifica o estado por evidência. O React apresenta o resumo
em camadas, a prévia com segredos ocultos, o acompanhamento, o diálogo de saída e
a bandeja. A continuidade usa a stack e os padrões da entrega 001 sem alterar seus
documentos já publicados.

## Contexto técnico

| Área | Decisão |
| --- | --- |
| Aplicativo | Tauri 2 e Rust estável. Reutilizar a estrutura, toolchain e dependências fixadas na entrega 001. |
| Interface | React, TypeScript e Vite. Recursos locais de tradução via i18next e react-i18next. Idioma inicial e fallback `pt-BR`, opção persistida `en`. |
| Persistência | Reutilizar a raiz local, escrita atômica, backup e migração da entrega 001. Novos documentos `execution-state.yaml` por projeto e extensão do perfil com opções de execução. |
| Preparação | Resolver precedência (parâmetros explícitos da execução > perfil local > perfil global > padrões internos). Estruturar em camadas: **Resumo** (todas as opções, marcando inativas), **Resumo encaminhado** (apenas compatíveis ativas) e **Prévia da invocação** (derivada do resumo encaminhado, segredos ocultos, sem alterar YAML). |
| Execução | Invocar a CLI como processo externo com os parâmetros resolvidos. Lock global de 1 execução ativa por vez entre todos os projetos. Preservar a identidade durável ao deixar rodando e verificar atividade da CLI e da Skill antes de iniciar. Acompanhar por evidência verificável do EvoHarness. |
| Parada segura | Delegar ao EvoHarness via sinal de interrupção (SIGINT) à árvore de processos. Aguardar resultado verificável distinto: chamada ativa (tarefa `INTERRUPTED`, código 130) vs. pausa entre tarefas (lote interrompido, sem nova tarefa, preservadas as concluídas, sem tarefa `INTERRUPTED`). |
| Bandeja | Fechar a janela mantém o app na bandeja do sistema. Encerrar o app é ação explícita via menu da bandeja ou diálogo de saída. |
| Reconciliação | Protocolo de verificação objetiva na abertura: classificar a execução anterior como ativa verificável, terminal verificável ou inconclusiva. Um registro terminal legível da rodada sustenta o resultado após reabertura mesmo sem código de saída. |
| Plataforma | Windows com WebView2 e Linux com WebKitGTK. Distribuição, assinatura e publicação permanecem fora do escopo. |
| Testes | Rust unitário e integração, contratos com CLI real, testes de interface com Vitest e fluxos nativos com WebdriverIO. Matriz Windows e Linux. |

## Constitution Check

**Portão de desenho antes da pesquisa e após o desenho** I–VI atendidos pelo desenho
abaixo, com delegação da execução e da parada ao EvoHarness, evidência verificável como
única fonte de estado e lock global de execução.

**Portão de aceite** cada linha aplicável exige a evidência indicada. Teste de regressão
genérico não substitui critério inconclusivo.

| Princípio | Decisão e evidência exigida |
| --- | --- |
| I · Independência | A CLI permanece utilizável por conta própria. O app não altera a lógica de execução do EvoHarness; delega início, parada e retomada. B07 e B12 comprovam que o app bloqueia sem invocar a CLI em condições incompatíveis. A CLI 0.4.0 com `capabilities --json` confirma o contrato. |
| II · Contratos | B04–B07 e B09–B10 comprovam detecção de flags, validação e bloqueio por compatibilidade. B13, B14, B15, B22–B24 comprovam que todo estado apresentado é sustentado por evidência verificável dos artefatos do EvoHarness (`run_log.json`, código de saída, estado da tarefa). Opções incompatíveis são preservadas e excluídas da invocação. |
| III · Continuidade | B12 comprovam o lock de 1 execução ativa. B14–B17 comprovam parada delegada com resultado verificável (chamada ativa e pausa). B18–B21 comprovam bandeja e diálogo de saída. B22–B24 comprovam reconciliação na reabertura. |
| IV · Preservação e consentimento | B01–B02 comprovam preservação de valores por escopo. B06 e B11 comprovam que opções incompatíveis permanecem no YAML como inativas. B08 e B19 comprovam ocultação de segredos na prévia, no acompanhamento e nos diagnósticos. O início exige confirmação explícita sobre a prévia. |
| V · Rastreabilidade | B13 e B23 comprovam que o acompanhamento e o histórico referenciam evidência verificável. A parada e a retomada registram o resultado do EvoHarness. (MEL-03.9 amplia a auditoria interativa.) |
| VI · Multiplataforma | B25/CS-07: testes dos contratos da CLI e dos fluxos críticos executados em builds nativos de Windows e Linux, incluindo parada segura, reconciliação, proteção de segredos e confirmação. Primeira abertura em pt-BR com opção de en. |

Siga o AGENTS.md ao alterar a CLI para o contrato novo. O conjunto dessa mudança inclui
revisão e testes, atualização de README, exemplos, guia e documentação e diagramas afetados,
incremento MINOR em `pyproject.toml` e reinstalação local com verificação do binário instalado.
Preserve as alterações locais de Spec Kit. Use o runner nativo. Para regressão sem cobertura,
primeiro reproduza com teste funcional. Registre resultado independente por cenário.
Tags e releases exigem solicitação explícita.

## Estrutura do projeto

Artefatos desta fase em `specs/002-execucao-segura-bandeja/`:

- [Pesquisa](research.md)
- [Modelo e armazenamento](data-model.md)
- [IPC](contracts/ipc.md) e [contrato externo](contracts/evoharness.md)
- [Guia de validação](quickstart.md)

Estrutura proposta de implementação, relativa a `apps/desktop/`:

```text
src/
  features/
    onboarding/        # (001) assistente e cadastro
    projects/          # (001) listagem e remoção
    profiles/          # (001) perfis e transferência
    recovery/          # (001) recuperação
    execution/         # (002) preparação, prévia e controle
      Preparation.tsx  # resumo em camadas, validação e prévia
      Control.tsx      # acompanhar, parar e retomar
      ExitDialog.tsx   # diálogo de saída com execução ativa
      Reconcile.tsx    # estado ao reabrir
    tray/              # (002) bandeja do sistema
  ipc/                 # wrappers tipados e listeners
  locales/             # pt-BR e en
src-tauri/
  capabilities/
  src/
    ipc/               # comandos, DTOs, erros públicos e eventos
    domain/
      execution_preparation.rs  # precedência, validação e camadas do resumo
      execution_control.rs      # lock, início, parada, retomada
      execution_reconciliation.rs # verificação na reabertura
      tray.rs                   # bandeja e ciclo de vida da janela
    storage/           # YAML, migração, backups, retenção (001)
    integrations/
      cli.rs           # (001) descoberta e classificação
      skill.rs         # (001) inspetor Skill
      project_path.rs  # (001) caminhos
      execution.rs     # (002) processo de execução e evidência
  tests/               # integração e contratos
tests/e2e/             # app e integrações nativas
```

## Fases de execução

Execute os testes em Windows e Linux durante as entregas funcionais e reúna
as evidências dos dois sistemas no aceite. As dependências estão no
[plano de tarefas](tasks.md).

1. **Extensão do contrato e base de execução.** Estender o contrato da CLI para
   capacidades `auto-calibration:1` e `task-delay:1` quando disponíveis. Definir o
   documento `execution-state.yaml`. Implementar o lock global e o invoker de
   processo de execução. Preparar a bandeja do sistema.

2. **Preparação e prévia.** Resolver precedência, estruturar o resumo em camadas,
   validar parâmetros e dependências, indicar suspensão de calibração e gerar a
   prévia com segredos ocultos. Conectar a UI de preparação.

3. **Execução, parada e retomada.** Implementar acompanhamento por evidência,
   parada segura delegada (chamada ativa e pausa), retomada e lock global.
   Conectar a UI de controle.

4. **Bandeja e saída.** Implementar fechar janela para bandeja, encerrar app
   explicitamente, diálogo de saída com as três escolhas e comportamento da
   bandeja com e sem execução ativa.

5. **Reconciliação na reabertura.** Implementar o protocolo de verificação
   objetiva classificando a execução anterior e retomar, exibir terminal ou
   apresentar indisponibilidade.

6. **Aceite.** Executar a matriz do guia de validação em Windows e Linux e
   registrar a evidência de cada cenário, com revisão final dos seis princípios.

## Complexidade

A camada de domínio é testável sem WebView: precedência, validação, lock e
classificação de estado são funções puras sobre os DTOs. A integração com a CLI
introduz o ciclo de vida de processo (início, monitoramento, interrupção) que
exige cuidado com a árvore de processos no Windows (Job Object) e no Linux
(process group). A bandeja depende de API nativa diferente por plataforma.
A reconciliação na reabertura lida com o caso em que o processo ainda está
vivo, morreu com código 130, ou terminou por outra causa — cada ramo exige
evidência distinta dos artefatos do EvoHarness.
