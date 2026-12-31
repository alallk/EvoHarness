# Tarefas do EvoHarness Web

Use a [especificação de acesso remoto](spec.md) como contrato. As marcações indicam os resultados verificados na implementação local. Os identificadores pertencem à entrega 004. Cada tarefa indica dependências e resultado verificável. As fases 1 a 4 formam a primeira entrega remota. A fase 5 amplia a cobertura funcional da MEL-03.

## Fase 1 · Identidade, acesso e backend único · P0

- [x] T001 Definir o contrato v1 da API do backend único. Sem dependências. Documentar sessões, projetos, prévias com validade, execução e erros.
- [x] T002 Criar testes de isolamento após T001. Simular duas contas e projetos distintos, sessão ausente, expirada ou revogada e acesso cruzado.
- [x] T003 Implementar autenticação, HTTPS, proteção de origem e encerramento da sessão após T002. Aprovar os casos de sessão.
- [x] T004 Autorizar e revogar projetos localmente após T003. Uma conta só pode consultar e operar os próprios projetos.
- [x] T005 Servir a interface e a API no mesmo backend após T004. Exibir versão e capacidades da CLI. Recusar operações desconhecidas e acessos cruzados.

## Fase 2 · Projetos e preparação · P1

- [x] T006 Criar testes de cadastro após T005. Cobrir diretório autorizado, caminho externo, link que sai da raiz, projeto indisponível, projeto movido e remoção sem apagar o repositório.
- [x] T007 Implementar cadastro, seleção, reabertura e remoção confirmada após T006. Comprovar que a Web só lista diretórios autorizados localmente, preserva o histórico ao mover e delega a inicialização à CLI.
- [x] T008 Configurar perfis globais e locais, idiomas e modos CLI e Skill após T007. Usar os contratos da CLI, mascarar segredos, revisar diferenças, cancelar e rejeitar revisão desatualizada. Impedir edição remota de comandos locais e início pela CLI no modo Skill.
- [x] T009 Montar a prévia após T008. Testar as três fontes de tarefas e a ordem do plano da MEL-08. Conferir opções incompatíveis, origem dos valores, ausência de segredos e nenhuma execução antes da confirmação.

## Fase 3 · Executar e acompanhar · P1

- [x] T010 Criar testes de ciclo de vida após T009. Simular duas abas, início repetido, fechamento, saída da conta, perda do canal, cancelamento de sessão e retorno em outro dispositivo. Exigir uma única execução por máquina.
- [x] T011 Implementar início confirmado após T010. Revalidar permissões e compatibilidade na máquina. Vincular o pedido à prévia e à rodada. Uma repetição do mesmo pedido deve devolver o mesmo resultado sem iniciar outro processo.
- [x] T012 Exibir painel, histórico e eventos filtrados após T011. Mostrar tarefa, fase, horários, tentativas e evidência disponível. Recuperar eventos sem duplicação após recarregar a página. Bloquear eventos de outra conta mesmo com o identificador da execução.
- [x] T013 Implementar reconexão após T012. Fechar a aba ou sair da conta deve preservar o processo. Mostrar a última evidência datada enquanto a máquina estiver desconectada. Confirmar o estado pela CLI ao voltar e manter indisponível um resultado inconclusivo.
- [x] T014 Implementar parada confirmada e recuperação após T013. Delegar à CLI, conferir o resultado e explicar quando a retomada está indisponível conforme a MEL-15. Aprovar os cenários de T010 sem exigir uma LLM.

## Fase 4 · Validação antes de expor o serviço à internet · P0

- [x] T015 Auditar ações após T014. Registrar ator, horário, recurso, ação e resultado sem credenciais, comandos brutos ou conteúdo privado. Testar revogação durante a consulta de eventos, repetição de pedidos e tentativas de alterar o projeto de destino.
- [x] T016 Preparar implantação, atualização e recuperação após T015. Documentar o HTTPS no proxy, proteção de credenciais, limites de requisição, backup e restauração. Ensaiar reversão em ambiente de teste sem interromper a CLI.
- [ ] T017 Executar o aceite remoto após T016. Usar dois navegadores, duas contas, dois projetos de tecnologias distintas e agentes diferentes. Conferir isolamento, execução única, reconexão, parada e histórico contra a CLI. Registrar evidências e bloquear a publicação diante de acesso indevido ou operação duplicada.

## Fase 5 · Recursos complementares · P2

- [x] T018 Implementar notificações internas após T012. Testar preferências e leitura por conta. Oferecer notificações do navegador mediante permissão, com alternativa interna e sem repetir eventos antigos.
- [x] T019 Integrar dúvidas bloqueantes após T018 e disponibilização do contrato da MEL-07. Responder pela Web uma única vez, preservar a pendência entre sessões e conferir o vínculo com a tarefa.
- [x] T020 Implementar transferência e migração dos perfis após T008. Testar importação com prévia, preservação de personalizações, backup e recuperação sem exportar segredos.
- [x] T021 Exibir diagnóstico e ajuda contextual após T016. Mostrar versões do backend e CLI, orientar a correção e verificar compatibilidade após atualização.
- [x] T022 Implementar auditoria e aprendizado após T012 e disponibilidade dos contratos da CLI. Confirmar que propostas ficam pendentes até aprovação explícita e que a aplicação respeita a etapa autorizada.

## Evidências e pendências

Em 29/12/2026, 16 testes de aceite passaram em `tests_web/`. Para reproduzir, consulte o [guia](quickstart.md). A primeira versão roda em um único processo de servidor e inicia a CLI local sob demanda.

| Tarefas | Evidência e decisão |
|---|---|
| T001 a T005 | [API v1](contracts/v1.md) e `test_service.py`. Sessões expiradas, origem inválida, acesso entre contas, revogação e rota desconhecida foram recusados. |
| T006 a T009 | `test_projects.py` cobre a raiz autorizada, link externo, projeto movido, remoção, modos, idiomas, revisão desatualizada e as três fontes. O plano respeitou a ordem das dependências e o novo tamanho de lote. A inicialização delega a `evoharness init`. |
| T010 a T013 | `test_runs.py` e `test_browser.py`. Duas sessões da mesma conta recuperaram a mesma rodada. A repetição não iniciou outra CLI. O navegador preservou a última leitura quando ficou desconectado e recuperou o estado após a reconexão. |
| T014 | O teste de parada real preservou o produto. A prévia recusa um registro interrompido. Em `test_recovery.py`, o painel separou o checklist local dos commits integrados e da candidata preservada. Detectou a mudança de base e evitou sugerir commit durante a possibilidade de retomada. |
| T015 e T016 | `test_operations.py` verificou auditoria, rejeição de HTTP remoto, origem HTTPS com proxy simulado e abertura de uma cópia recuperada com o serviço original ativo. A cópia preservou a conta e excluiu sessões. O guia documenta a reversão. |
| T017 | **Parcial.** Chrome e Brave no Windows, duas contas, repositórios Git descartáveis em Python e Node e agentes determinísticos distintos passaram com a CLI instalada. Em 31/12/2026, a matriz local com a CLI `1.18.1` cobriu `localhost` e HTTP direto em `127.0.0.1`. Os quatro relatórios da CLI confirmaram uma tarefa aprovada por execução. Em 31/12/2026, a versão `1.21.1` passou em 75 testes direcionados da CLI e nos 41 testes da Web. O usuário confirmou o acesso via Tailscale e a auditoria registrou login HTTP 200 em 30/12/2026 às 19h41min55s, com origem correspondente a outro dispositivo da VPN. A auditoria não demonstra execução, isolamento entre contas, reconexão, parada nem comparação do histórico por esse acesso. Falta concluir esses passos do [aceite remoto](quickstart.md#validar-a-t017-pela-vpn). O certificado do proxy é aplicável à publicação na internet. Publicação pendente. |
| T018 | `test_features.py` cobre leitura por conta e preferências. O painel oferece notificações nativas mediante permissão. A primeira leitura da página não dispara avisos retroativos. |
| T019 | **Concluída em 30/12/2026.** A CLI `1.2.0` anuncia `questions:1`. A Web `0.2.0` passou nos 28 testes. O Chrome abriu a tarefa pela notificação depois de recarregar a página. A integração confirmou o isolamento por conta, projeto e tarefa, uma resposta por dúvida, parada durante a espera e uma única tentativa até o aceite. |
| T020 a T022 | `test_features.py` verifica migração, recuperação e isolamento de perfis, rejeição de campos estranhos, revisão e revogação de orientações. O diagnóstico exibe versões e capacidades, com recusa de contrato incompatível no início do serviço. |

### Revisão local de 30/12/2026

A Web `0.1.4` passou nos 24 testes de `tests_web/`. A revisão de T003, T016 e da prévia inclui confirmação de senha, redefinição por conta, HTTP local atrás de proxy externo, seleção por projeto, descrições do Spec Kit e bloqueio por alterações locais. Veja o [histórico da reconstrução](../../docs/historico-de-problemas.md#execução-web-no-projeto-incorreto). O aceite externo da T017 permanece pendente.

A revisão seguinte, Web `0.1.5` e CLI `1.1.2`, passou em 25 testes Web, 110 testes direcionados da CLI e 19 verificações documentais. A regressão completa de 1.028 testes passou antes do ajuste na [gravação do diário](../../docs/fluxo-de-execucao.md#gravação-do-diário). Os testes com dois navegadores e com parada usaram a instalação local atualizada.
