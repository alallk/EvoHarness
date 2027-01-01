# Eventos de execução na CLI e na Web

O objetivo é permitir que o usuário descubra o que aconteceu, por que o EvoHarness tomou uma decisão e como continuar sem repetir trabalho. As entregas estão indicadas em cada seção. Etapas sem evidência permanecem propostas. A coluna de funcionalidades existentes no [backlog](backlog-de-melhorias.md#propostas) registra o ponto de partida.

## Ordem de entrega proposta

Priorize a base comum e a recuperação (P0). Depois, simplifique a leitura e a análise histórica (P1). A sequência abaixo indica a ordem sugerida. A coluna de dependências indica o que cada etapa realmente exige.

1. MEL-55, [MEL-54](diario-de-comandos.md#mel-54) e MEL-56 para registrar, acompanhar e recuperar eventos.
2. MEL-58 e MEL-62 para validar a retomada e a consistência entre interfaces.
3. MEL-57, MEL-59, MEL-60 e MEL-61 para agrupar, medir, reproduzir e comparar.

O núcleo mantém a autoridade sobre decisões e validação. Os adaptadores informam apenas os dados disponíveis. A CLI funciona sem a Web. O backend autoriza cada leitura e fluxo por usuário, projeto e execução. Os eventos devem ocultar segredos antes da gravação. A proposta preserva o armazenamento local e a independência de agente e tecnologia.

As referências de projeto são o [agrupamento de operações](https://github.com/BitterSecurity/Decepticon/blob/main/clients/tui/src/utils/groupEvents.ts), a [reconexão](https://github.com/BitterSecurity/Decepticon/blob/main/clients/tui/src/utils/streamRecovery.ts) e a [paridade entre interfaces](https://github.com/BitterSecurity/Decepticon/blob/main/docs/architecture/desktop-event-parity.md) do Decepticon.

<a id="mel-55"></a>

## MEL-55 · P0 · Unificar o contrato de eventos de execução

**Implementada em `1.53.0`.** Unifica o histórico ordenado da CLI. O comando `evoharness commands --run ID --events` consulta eventos com sequência, horário e vínculo à operação inicial. Os 12 testes do diário passaram, incluindo conclusão fora de ordem, sigilo e leitura de formato anterior.

Uma falha pode envolver vários comandos e decisões. O usuário precisa seguir essa cadeia mesmo quando os horários coincidem.

| Etapa | Depende de | Resultado e critério de aceite |
| --- | --- | --- |
| MEL-55.1 | MEL-45 e MEL-50 | Definir versão, identificador, sequência por execução, horário, tipo, operação de origem, tarefa, tentativa, etapa, duração, resultado e motivo quando aplicáveis. Verificar ordem e vínculos com duas operações simultâneas. |
| MEL-55.2 | MEL-55.1 | Persistir e consultar eventos de agente, validação, Git e decisão. Ler um diário anterior sem alterá-lo, sinalizar campos ausentes e confirmar que segredos de teste não aparecem no arquivo ou na consulta. |

<a id="mel-56"></a>

## MEL-56 · P0 · Recuperar eventos após desconexão

**Implementada em `1.55.0`.** Retoma a leitura pelo último evento recebido. A linha do tempo tenta novamente após queda de rede, sinaliza dados expirados e fecha quando o acesso é negado. Passaram 14 testes do diário e dois de navegador, incluindo falha entre páginas, retorno sem repetição e remoção após resposta 404.

Ao voltar ao celular após uma queda da VPN, o usuário precisa recuperar o acompanhamento sem reiniciar a tarefa.

| Etapa | Depende de | Resultado e critério de aceite |
| --- | --- | --- |
| MEL-56.1 | MEL-54 | Reconectar à mesma execução a partir do último evento confirmado. Simular perda de rede durante uma saída e comparar a sequência com a de um cliente conectado continuamente. Exigir zero duplicações e nenhuma nova chamada ao agente. |
| MEL-56.2 | MEL-56.1 | Testar histórico expirado, reinício do backend e acesso revogado. Indicar a lacuna, recuperar apenas eventos disponíveis e impedir leitura após revogação. |

<a id="mel-58"></a>

## MEL-58 · P0 · Validar recuperação e compatibilidade entre versões

**Implementada em `1.56.0`.** Valida registros de retomada e preserva o escopo do critério. Matriz testada com registros de versão 1, recusas de versão, publicação e orçamento. Passaram 73 cenários na primeira rodada. A falha de contexto guiado foi corrigida e os 12 testes de contexto e unidades planejadas passaram.

Uma atualização ou interrupção pode deixar uma candidata em andamento. O usuário precisa saber se é seguro continuar.

| Etapa | Depende de | Resultado e critério de aceite |
| --- | --- | --- |
| MEL-58.1 | MEL-55 | Interromper planejamento, criação de testes, implementação, validação e publicação em tarefas controladas. Conferir árvore, evidências e próxima ação em cada fase. Repetir a retomada sem duplicar commits ou apagar alterações locais. |
| MEL-58.2 | MEL-58.1 | Testar registros de versões anteriores e incompatíveis, pausa por orçamento da MEL-43 e falha ambiental. Documentar versão, cenário e resultado. Bloquear com orientação quando a retomada for insegura e preservar o original. |

### Matriz de recuperação em 1.56.0

| Interrupção simulada | Verificação e ação |
| --- | --- |
| Planejamento, criação de testes, implementação ou revalidação | `test_interrupted_phase_keeps_evidence_and_guides_review` lê o estado interrompido de cada fase sem editar a árvore ou a lista de tarefas. Revisar antes de iniciar nova rodada. |
| Publicação | `test_resume_before_fast_forward` recupera a integração e confere o mesmo commit. |
| Pausa de implementação por orçamento | `test_resume_guided_implementation_after_original_checkout_changed[budget]` preserva o teste e confere publicação única. |
| Serviço indisponível | `test_resume_runs_checks_only_until_service_recovers` repete apenas a validação até o retorno do serviço. |
| Versão do diário | O estado concluído em formato 1 permite repetir a leitura. Versão 2 desconhecida, versão ausente e cabeçalhos incompatíveis são recusados sem regravação. |

<a id="mel-62"></a>

## MEL-62 · P0 · Garantir paridade operacional entre CLI e Web

**Implementada em `1.57.0`.** Compartilha estados e ações entre CLI e Web. Os eventos de operações isoladas incluem etapa, tentativa, motivo filtrado e ação. Passaram 86 testes da CLI e três da Web, com comparação dos mesmos dados para pausa, revalidação, dúvida, bloqueio e conclusão.

O usuário precisa entender uma falha pela Web sem procurar informações adicionais no terminal.

| Etapa | Depende de | Resultado e critério de aceite |
| --- | --- | --- |
| MEL-62.1 | MEL-55 | Mapear estados, comandos, critérios, motivos, evidências e ações disponíveis na CLI para o contrato versionado. Identificar operações exclusivas da CLI e explicar cada restrição. |
| MEL-62.2 | MEL-62.1 | Comparar CLI e Web para sucesso, pausa, falha, dúvida e retomada da mesma execução. Verificar decisões e próximos passos equivalentes, respeitando permissões e sem oferecer comandos arbitrários. |

<a id="mel-57"></a>

## MEL-57 · P1 · Agrupar operações repetidas na linha do tempo

**Implementada em `1.58.0`.** Agrupa operações equivalentes na Web. A linha do tempo reúne operações consecutivas bem-sucedidas com mesmo comando, perfil, tarefa, fase, tentativa e critério. Falhas e decisões separam grupos. Expandir tudo restaura a sequência original. Passaram 20 testes da CLI e quatro da Web, incluindo filtros em 360 e 1200 px.

Muitas operações consecutivas dificultam localizar a primeira falha na tela do celular.

| Etapa | Depende de | Resultado e critério de aceite |
| --- | --- | --- |
| MEL-57.1 | MEL-54 | Agrupar operações consecutivas equivalentes da mesma tarefa, fase e tentativa. Preservar identificadores e ordem. Interromper o grupo diante de falha, decisão ou mudança de etapa. |
| MEL-57.2 | MEL-57.1 | Permitir expandir cada grupo e mostrar tudo. Comparar a lista expandida com a sequência original no computador e no celular, inclusive após aplicar filtros. |

<a id="mel-59"></a>

## MEL-59 · P1 · Exibir consumo e desempenho por etapa

**Implementada em `1.59.0`.** Mostra consumo por execução, tarefa e etapa. O painel mede o período entre eventos e une intervalos simultâneos por categoria. Exibe recorrências, contexto em caracteres, saldo da última tarefa com orçamento e somas dos tokens e custos disponíveis. Passaram 23 testes da CLI e cinco da Web com valores ausentes, zero, tempo sobreposto e saldo renovado.

Distinguir espera, validação e trabalho do agente ajuda a localizar desperdício e avaliar modelos locais.

| Etapa | Depende de | Resultado e critério de aceite |
| --- | --- | --- |
| MEL-59.1 | MEL-56 e saldo da MEL-43 | Reutilizar as métricas da MEL-01 conforme disponíveis. Separar tempo total, tempo de agente, validação, espera, chamadas e tentativas sem progresso. Validar intervalos simultâneos e retomadas sem contar eventos repetidos. |
| MEL-59.2 | MEL-59.1 | Mostrar saldo e percentual quando houver limite. Exibir tokens, contexto e custo apenas com dados do adaptador. Testar dados ausentes, consumo zero e estimativas identificadas. |

<a id="mel-60"></a>

## MEL-60 · P1 · Reproduzir visualmente uma execução histórica

**Implementada em `1.60.0`.** Reproduz os eventos disponíveis sem iniciar comandos. O controle de posição reconstrói apenas o trecho selecionado e permite avançar, pausar ou saltar à próxima falha. Passaram 21 testes da CLI e seis da Web, incluindo retorno à saída parcial sem revelar o resultado final.

Investigar uma regressão exige reconstruir o que já era conhecido no momento da decisão.

| Etapa | Depende de | Resultado e critério de aceite |
| --- | --- | --- |
| MEL-60.1 | MEL-57 | Reconstruir o estado até um evento escolhido. Confirmar que resultados posteriores ficam ocultos e que nenhuma chamada de agente, validação ou escrita no projeto ocorre. |
| MEL-60.2 | MEL-60.1 | Oferecer pausa, avanço, retorno e salto para a próxima falha. Verificar a mesma sequência na reprodução e no diário e sinalizar lacunas de retenção. |

<a id="mel-61"></a>

## MEL-61 · P1 · Comparar execuções, modelos e configurações

**Implementada em `1.61.0`.** Compara duas execuções autorizadas do projeto. A Web mostra base, parâmetros permitidos, modelo, decisões, critérios, consumo e vínculos para reprodução. Indica bases diferentes ou ausentes sem produzir classificação. Passaram 22 testes da CLI e sete do navegador, incluindo revogação e tela pequena.

O usuário precisa distinguir diferenças de modelo e configuração de mudanças na tarefa ou no código inicial.

| Etapa | Depende de | Resultado e critério de aceite |
| --- | --- | --- |
| MEL-61.1 | MEL-59 e MEL-60 | Selecionar duas execuções autorizadas e comparar revisão inicial, tarefas, critérios, modelo e configuração sem segredos. Sinalizar bases divergentes e dados ausentes. |
| MEL-61.2 | MEL-61.1 | Exibir lado a lado critérios aprovados, falhas, tentativas, tempo e consumo. Vincular diferenças aos eventos de origem. Verificar que bases incompatíveis não produzem ranking e que revogar o acesso interrompe a comparação. |
