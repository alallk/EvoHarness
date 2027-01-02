# Auditoria da migração do Desktop para a Web

Em 31/12/2026, a versão `1.32.0` permite revisar o comando, mas ainda exige que o operador interprete a maioria das opções. A primeira entrega da [MEL-46](backlog-de-melhorias.md#mel-46) deve explicar a composição do comando antes da confirmação. A sugestão justificada amplia o escopo original de `B03` e `B04`.

Comparei os 38 requisitos funcionais das entregas [001](../specs/001-cadastro-perfis-locais/spec.md) e [002](../specs/002-execucao-segura-bandeja/spec.md) com a [constituição](../.specify/memory/constitution.md), a [especificação 004](../specs/004-evoharness-web/spec.md), suas [tarefas](../specs/004-evoharness-web/tasks.md), o código e os testes. Cada linha usa o número do requisito funcional (RF) dentro de sua entrega. A última coluna indica a tarefa proposta da MEL-46.

- **Atendido** indica comportamento coberto no escopo Web analisado.
- **Adaptado** indica mudança deliberada de arquitetura ou segurança.
- **Parcial** indica uma obrigação ainda descoberta ou sem prova suficiente. A evidência distingue os casos.
- **Ausente** indica fluxo não localizado na Web.
- **Condicional** depende de suporte futuro da CLI. Não bloqueia o compositor inicial.

O levantamento encontrou **7 atendidos, 6 adaptados, 19 parciais, 3 ausentes e 3 condicionais**. Os números contam requisitos, inclusive os repetidos entre entregas.

## 001 · Cadastro e perfis

Consulte [servidor](../apps/web/server.py), [projetos](../apps/web/projects.py), [interface](../apps/web/static/web.js) e testes de [projetos](../tests_web/test_projects.py) e [perfis](../tests_web/test_features.py).

| RF | Estado | Evidência e pendência | Tarefa |
| --- | --- | --- | --- |
| RF-01 | Adaptado | O operador usa `grant` localmente. O navegador só abre projetos concedidos. Não oferecer seleção livre de diretórios. | — |
| RF-02 | Atendido | `project_action` exige confirmação e `init-repo:1` e delega `init` à CLI. A preservação do repositório continua sob controle da CLI. | — |
| RF-03 | Parcial | `create_app` consulta `capabilities` e verifica o contrato. Falta comprovar orientação local distinta para ausência, incompatibilidade e erro de invocação nos dois sistemas. A instalação fica no servidor. | 8 |
| RF-04 | Parcial | `test_modes_and_settings` cobre bloqueio em Skill. `mode` integra o perfil e pode mudar ao alternar escopo ou atualizar o global. | 6 |
| RF-05 | Parcial | O painel consulta `runs` do backend. Não encontrei fonte de estado atual autenticada da Skill. Identificar a origem e indicar indisponibilidade. | 6 |
| RF-06 | Adaptado | `render` seleciona o projeto e lista a disponibilidade de cada cadastro. Autorizações adicionais entram pelo servidor. | — |
| RF-07 | Ausente | `grant` permite atualizar o caminho pelo mesmo identificador. A validação do diretório não demonstra que seja o projeto anterior. | 7 |
| RF-08 | Parcial | `remove` confirma exclusão e limpa registros em transação. A interface resume cadastro e histórico. Faltam discriminar categorias e verificar recuperação após falha. | 7 |
| RF-09 | Adaptado | SQLite guarda preferências no servidor por conta e projeto. A CLI conserva o YAML do projeto. O perfil portátil tem versão. | — |
| RF-10 | Atendido | `profile` copia o global na primeira ativação local e preserva o perfil inativo. `test_profile_backup_and_isolation` verifica alternância. | — |
| RF-11 | Parcial | `test_profile_file_migration` cobre importação portátil. Falta evidência de migração com backup e recusa intacta de versões futuras para toda a persistência Web. | 7 |
| RF-12 | Parcial | `profile` retém dez cópias por projeto. Não encontrei ajuste de retenção de cópias e histórico com desativação independente. | 7 |
| RF-13 | Atendido | `reviewProfile` envia o destino, apresenta diferenças e pede confirmação. O backend valida o formato portátil. | — |
| RF-14 | Adaptado | A exportação versionada restringe os campos a preferências permitidas. A Web não deve exportar credenciais. | — |
| RF-15 | Parcial | Há mascaramento e restrição dos campos exportados. Falta aviso contextual sobre segredos em arquivos locais e cópias. | 7 |
| RF-16 | Ausente | `options` rejeita chaves desconhecidas. Falta preservar opções conhecidas que perderam compatibilidade como inativas. | 2 |
| RF-17 | Atendido | A Web usa fontes cadastradas e delega a execução à CLI sem exigir um agente ou tecnologia. CLI e Skill seguem independentes. | — |
| RF-18 | Parcial | `t` oferece português e inglês. A matriz examinada não comprova a entrega completa em Linux e Windows. | 8 |

## 002 · Execução e continuidade

Consulte [processos](../apps/web/runs.py), [inicialização](../apps/web/__main__.py), [testes de execução](../tests_web/test_runs.py) e [navegadores](../tests_web/test_browser.py).

| RF | Estado | Evidência e pendência | Tarefa |
| --- | --- | --- | --- |
| RF-01 | Atendido | Mesmo fluxo de perfis de 001 RF-10. A interface indica o escopo ativo. | — |
| RF-02 | Parcial | `preview` mostra comando e padrão do lote. Falta indicar valor, origem e envio de cada opção, inclusive quando omitida. | 3 |
| RF-03 | Parcial | `source_plan` usa versão e lista fixa. A prévia explica lote, recuperação progressiva, contexto e formato compacto. Faltam catálogo e controles de tempo. | 1, 3 |
| RF-04 | Parcial | Há validação de tipo, fonte e lote. Não há matriz completa de dependências nem explicação específica para todas as recusas. | 2 |
| RF-05 | Ausente | Mesmo problema de 001 RF-16. Não há fluxo de reativação explícita após atualização. | 2 |
| RF-06 | Parcial | O backend verifica o contrato ao iniciar. A versão mínima usada para opções avançadas não prova suporte por opção. | 1, 2 |
| RF-07 | Atendido | `test_preview_flags_match_process` e `test_stale_preview` conferem argumentos e revisão da prévia. Caminhos e integrações ficam ocultos. | — |
| RF-08 | Implementado localmente | O compositor mostra quando o tempo explícito suspende a calibração, inclusive com extensão zero. | 9 |
| RF-09 | Implementado localmente | A prévia valida a pausa e mostra a espera do lote ou a ausência de espera. | 9 |
| RF-10 | Parcial | `one_active` e `test_reconnect_and_stop` protegem uma base compartilhada. Falta provar exclusão entre bases distintas e execuções locais na mesma máquina. | 5 |
| RF-11 | Atendido | `test_journal_events` e `test_run_guidance` verificam eventos e diagnóstico da execução Web. | — |
| RF-12 | Parcial | `test_real_stop` cobre interrupção real. O monitor usa código 130. Falta comprovar o resultado de cada tarefa em lote e as aprovações preservadas. | 5 |
| RF-13 | Parcial | Reiniciar sem confirmação produz `unknown`, mas o monitor converte 130 em `interrupted` mesmo sem consultar o estado terminal da tarefa. | 5 |
| RF-14 | Implementado localmente | Interromper a espera na CLI impede o início da próxima tarefa. O aceite remoto continua na T017. | 9 |
| RF-15 | Parcial | `source_plan` restringe `resume` a estados autorizados. `test_unavailable_resume` cobre recusa. Falta comprovar retomada positiva até o resultado na Web. | 5 |
| RF-16 | Adaptado | A execução pertence ao backend e sobrevive à aba. A bandeja ficou no Desktop. | — |
| RF-17 | Adaptado | Sair da conta mantém a execução. Parar exige ação separada e confirmada. | — |
| RF-18 | Parcial | A reconexão consulta o servidor. Após reinício do backend, execuções abertas ficam `unknown`. Falta reconciliação automática quando há evidência suficiente. | 5 |
| RF-19 | Parcial | O diário e a prévia filtram dados. Falta o aviso de 001 RF-15. | 7 |
| RF-20 | Parcial | Mesma lacuna de validação de 001 RF-18. | 8 |

## Evidência da auditoria

A revisão do código em `05d91dd` foi acompanhada de 17 testes aprovados da CLI em `test_cli_capabilities.py`, `test_web_commands.py` e `test_command_log.py`, seguidos por 21 testes aprovados da Web em `test_projects.py`, `test_features.py`, `test_runs.py` e `test_recovery.py`. A inspeção dos testes de navegador não repetiu a matriz remota da `T017`. Os testes existentes não comprovam as obrigações pendentes. A `T009` e a MEL-34 permanecem concluídas no escopo da prévia já entregue.

## Revisão após a implementação em 31/12/2026

As tabelas acima preservam o diagnóstico original da versão `1.32.0`. Consulte a [MEL-46](detalhes-das-melhorias.md#mel-46) para as evidências por tarefa até `1.42.0`.

| Requisitos | Resultado atual |
| --- | --- |
| 001 RF-16 e 002 RF-02 a RF-06 | O catálogo e o compositor permitem revisar as sete opções editáveis conforme a fonte. A recomendação inicial cobre extensão do tempo. O lote é a opção persistida no perfil. |
| 002 RF-10, RF-12, RF-13, RF-15 e RF-18 | Reserva compartilhada, confirmação por lote e recuperação do diário ao reiniciar. A prova positiva de retomada cobriu a etapa de limpeza. O teste de lote interrompido usou evidência simulada. |
| 001 RF-04 e RF-05 | Modo separado do perfil e aviso de indisponibilidade da Skill. A Web não recebeu uma fonte de telemetria da Skill. |
| 001 RF-07, RF-08, RF-11, RF-12, RF-15 e 002 RF-19 | Identidade da pasta no mesmo volume, categorias de exclusão, reversão transacional, migração e retenção revisável. A limpeza de histórico exige escolha explícita. |
| 001 RF-03, RF-18 e 002 RF-20 | Diagnóstico da CLI e validação local em Windows e Ubuntu via WSL. O navegador confirmou português e inglês no compositor. O acesso por outro dispositivo continua na T017. |
| 002 RF-08, RF-09 e RF-14 | Disponíveis localmente desde a entrega da MEL-46.9. A T017 continua pendente. |
