# Plano técnico · Primeira entrega do EvoHarness Desktop

**Branch Git** `feat/app-visual` | **Data** 2026-12-05 | **Spec** [001](spec.md)

## Resumo

Implementar armazenamento YAML, perfis, assistente e cadastro de projetos. O React
apresenta os fluxos. O domínio Rust valida decisões e coordena armazenamento, caminhos
e inspeção do EvoHarness. Comandos Tauri tipados ligam as camadas.

## Contexto técnico

| Área | Decisão |
| --- | --- |
| Aplicativo | Tauri 2 e Rust estável. Fixar toolchain e dependências na implementação. |
| Interface | React, TypeScript e Vite. Recursos locais de tradução via i18next e react-i18next. Idioma inicial e fallback `pt-BR`, opção persistida `en`. |
| Persistência | YAML com Serde, `schema_version`, raiz via `dirs::config_local_dir()` e publicação atômica por arquivo. |
| Integração | IPC tipado por `invoke` e eventos. CLI como processo externo e Skill como inspeção somente leitura. |
| Plataforma | Windows e Linux durante a implementação. A validação nativa macOS fica na última feature, antes do aceite da primeira versão. Distribuição pública, assinatura e publicação ficam para a entrega de distribuição. |
| Operação | Uso local sem sincronização. Consultas a disco e processos assíncronas para manter a interface responsiva. |
| Testes | Rust unitário e integração, contratos com CLI real, testes de interface com Vitest e fluxos nativos com WebdriverIO e plugin Tauri restrito ao build de teste. |

## Constitution Check

**Portão de desenho antes da pesquisa e após o desenho** I–VI atendidos pelo desenho abaixo,
com dependência explícita do contrato novo da CLI e estado indisponível na Skill sem evidência.
**Portão de aceite** cada linha aplicável exige a evidência indicada. Teste de regressão
genérico não substitui critério inconclusivo.

| Princípio | Decisão e evidência exigida |
| --- | --- |
| I · Independência | Só o EvoHarness inicializa. Desktop e núcleo permanecem separados. A01, A02 e A19 comprovam delegação, preservação de `specs/`, `.specs/` e `.specify/` dos projetos e independência em tecnologias e fontes distintas. |
| II · Contratos | A03–A05, A11 e A17 comprovam identificação do executável, tratamento de ausência, compatibilidade, bloqueio do modo Skill e proveniência do estado apresentado. CLI ainda sem contrato de capacidades impede aprovar a integração CLI. |
| III · Continuidade | A11 verifica estado ao reabrir. O contrato IPC 001 não oferece início, parada ou retomada de tarefa. O limite de uma execução e testes de parada segura e retomada serão exigidos na entrega que introduzir esses comandos. |
| IV · Preservação e consentimento | A06–A10, A12, A13 e A15–A18 cobrem isolamento, cópias, recuperação, retenção, consentimento e sigilo. Testar falhas e reabertura após interrupção. |
| V · Rastreabilidade | A05 e A11 exigem evidência atribuível ao projeto e execução. A entrega mantém o fluxo de auditoria e decisões de aprendizado sob responsabilidade do EvoHarness. A auditoria interativa e as comparações ficam para MEL-03.9. |
| VI · Multiplataforma | A20 e cenários críticos executados em builds nativos dos três sistemas, incluindo idiomas, contratos reais, armazenamento e recuperação. |

Siga o AGENTS.md ao alterar a CLI para o contrato novo. O conjunto dessa mudança inclui
revisão e testes, atualização de README, exemplos, guia e documentação e diagramas afetados,
incremento MINOR em `pyproject.toml` e reinstalação local com verificação do binário instalado.
Preserve as alterações locais de Spec Kit. Use o runner nativo. Para regressão sem cobertura,
primeiro reproduza com teste funcional. Registre resultado independente por cenário.
Tags e releases exigem solicitação explícita.

## Estrutura do projeto

Artefatos desta fase em `specs/001-cadastro-perfis-locais/`:

- [Pesquisa](research.md)
- [Modelo e armazenamento](data-model.md)
- [IPC](contracts/ipc.md) e [contrato externo](contracts/evoharness.md)
- [Guia de validação](quickstart.md)

Estrutura proposta de implementação, relativa a `apps/desktop/`:

```text
src/
  features/       # assistente, projetos, perfis e recuperação
  ipc/            # wrappers tipados e listeners
  locales/        # pt-BR e en
src-tauri/
  capabilities/
  src/
    ipc/          # comandos, DTOs, erros públicos e eventos
    domain/       # regras de perfil, cadastro, evidência e consentimento
    storage/      # YAML, migração, backups, quarentena, retenção
    integrations/ # Git/caminhos, CLI e fontes Skill
  tests/          # integração e contratos
tests/e2e/       # app e integrações nativas
```

## Fases de execução

Execute os testes em Windows e Linux durante as entregas funcionais. Reserve a
última feature para executar a matriz macOS em WKWebView e reunir o aceite das
três plataformas. As dependências estão no [plano de tarefas](tasks.md).

1. **Integração e base.** Fixar toolchains, definir o contrato de capacidades no núcleo
   e testar o executável instalado. Preparar Tauri, frontend, IPC, traduções e matriz nativa.
2. **Domínio e persistência.** Consolidar documentos YAML, gravação atômica,
   recuperação, política de retenção, escopos de perfil e confirmação de mutações.
3. **Jornadas.** Montar assistente, cadastro e listagem, recuperação de caminho,
   remoção retomável, troca de perfis e importação/exportação. O app abre o assistente
   apenas se o catálogo válido estiver vazio. Encaminhe corrupção à recuperação.
4. **Aceite.** Executar a matriz do guia de validação nos três sistemas e registrar a
   evidência de cada cenário, com revisão final dos seis princípios.

## Complexidade

A camada de domínio é testável sem WebView. A camada IPC converte dados e restringe
operações. Uma raiz local por usuário e documentos separados por escopo limitam o
impacto de corrupção e remoção. O desenho dispensa alterações na constituição.

