# Compositor de opções da execução

Execute `evoharness capabilities --json --run-options` em qualquer pasta para consultar `run_options.version` e `options` sem abrir o projeto. A versão 1 distingue opções editáveis, fixas pelo servidor e locais. `sources` indica fontes compatíveis e `origin` indica onde buscar o valor antes de aplicar uma escolha explícita. `default` representa o padrão do compositor ou, para opções locais, o valor inicial do parser. O modo Skill não executa a CLI.

No PowerShell, na raiz do projeto, execute `'{"timeout":300,"extend":0}' | evoharness capabilities --json --preview-options task`. A CLI mostra os argumentos opcionais e valores sem gravar. A escolha explícita prevalece sobre perfil Web, projeto e padrão. O lote do perfil só vale para Spec Kit. Se a CLI do backend perder suporte ao lote, o valor é preservado e exige confirmação no perfil após o suporte voltar. A retomada conserva o estado original. A validação herda o tempo do agente mais a extensão se não tiver limite próprio.

Na Web, confira **Opções desta execução** antes de iniciar. Cada campo mostra valor, efeito, origem e se será enviado. Ajustar um campo bloqueia a confirmação até **Atualizar prévia**. Use **Desfazer escolha** para recuperar o valor herdado. Cancelar descarta a revisão. Os dados do perfil não mudam. O comando filtrado aparece em **Detalhes da CLI**.

## Como o EvoHarness recomenda o tempo

Na prévia Web, o backend compara as duas últimas execuções encerradas da mesma conta, projeto e fonte. Considera a primeira tarefa selecionada, a fase de implementação e o mesmo limite efetivo. Uma troca de modelo ou revisão do projeto pode alterar o tempo necessário. Confira as execuções indicadas antes de decidir.

Se todas as chamadas comparáveis nas duas execuções atingiram o limite, a Web sugere somar à extensão 25% do limite atual, arredondando para cima. Essa margem é uma heurística inicial. Ela aumenta a espera possível e pode ampliar o limite herdado da validação. O operador pode manter o valor atual, revisar a proposta ou editar os segundos. Nenhuma escolha é gravada no perfil.

Sem dados suficientes, com resultados divergentes ou sem tempo excedido, a orientação é manter a configuração. Uma extensão explícita, inclusive zero, prevalece. A retomada não oferece ajuste.

```mermaid
flowchart TD
  A[Selecionar fonte] --> B[Resolver opções e validar]
  B --> C[Exibir prévia e evidência disponível]
  C -->|Editar ou aceitar sugestão| B
  C -->|Confirmar| D{Prévia ainda válida?}
  D -->|Sim| E[Iniciar execução]
  D -->|Não| A
  C -->|Cancelar| F[Descartar sem executar]
```

A recomendação usa somente o histórico autorizado da Web. O backend não consulta modelos nem altera automaticamente o comando.

## Conferir uma parada

A Web exige código 130 e resultado de tarefa `INTERRUPTED` no diário da rodada. Sem essa confirmação, exibe `unverified`. Ao reiniciar, o backend recupera códigos terminais disponíveis. Sem fim da CLI, mantém `unknown` e bloqueia outro início até reconciliação.

Uma execução atualizada impede outro início na mesma máquina conforme o [escopo da reserva](fluxo-de-execucao.md).

O modo Skill bloqueia a execução por CLI apenas no projeto selecionado. Confira o modo de projetos existentes após atualizar, pois o backend preserva o último valor observado.

Para manter a identidade do projeto após uma mudança de pasta, siga o [guia da Web](../specs/004-evoharness-web/quickstart.md).

O administrador controla cópias e histórico pelo [guia de retenção](../specs/004-evoharness-web/quickstart.md).

## Limitar o tempo ativo de uma tarefa

Na CLI, em uma execução nova, acrescente `--active-limit 1800` para revisar a cada chamada se 30 minutos de trabalho já foram consumidos. No PowerShell, use `'{"active":1800}' | evoharness capabilities --json --preview-options task` para conferir o efeito sem executar. Escolha entre 1 e 999999 segundos. Sem opção, o EvoHarness continua sem limite acumulado. Na Web, **Tempo ativo por tarefa** pode ficar vazio. Revise a prévia ou cancele sem salvar.

A soma usa o tempo das chamadas do agente e das validações registradas nessa rodada da tarefa. Não inclui espera por resposta nem interrompe uma operação em andamento. Uma chamada pode ultrapassar o saldo. O limite individual de cada processo continua valendo. Ao esgotar o orçamento, o EvoHarness impede a próxima chamada e registra `ACTIVE_LIMIT`. A Web calcula o saldo pelos registros disponíveis. Chamadas internas sem linha própria podem causar diferença na estimativa.

Confira o diário antes de continuar. Uma tarefa isolada com arquivos modificados pode ficar parcial. O limite não torna uma candidata elegível para publicação. A continuação guiada depende de um ponto de recuperação válido, da conferência da CLI e de uma nova janela de orçamento. Não existe retomada universal para todas as etapas.

Se uma implementação isolada por critério parar com `ACTIVE_LIMIT` após uma falha de aceite ou regressão, confira a candidata. No repositório, use `evoharness run --resume ID` com o identificador do diário. A retomada pode chamar o agente e publicar após a aprovação. O EvoHarness confere a árvore preservada, mantém o histórico e inicia outra janela com o mesmo limite. A Web mostra apenas o consumo dessa janela.

## Contexto por linhas

Na raiz do projeto, acrescente `--slice-context` ao comando `run` ou ative **Contexto por linhas** na Web. Por padrão o EvoHarness usa a montagem original. A opção prioriza locais como `src/item:80` ou `src/item#L80` em arquivos de contexto da tarefa. Mostra até quatro linhas de cada lado, com identificador de oito caracteres. Sem localização, começa no cabeçalho. O EvoHarness reserva espaço para as obrigações, depois para os alvos, referências auxiliares e por último a saída da falha. O recurso não modifica os arquivos nem altera os testes.

Na execução isolada, mesmo sem arquivos modificados, uma pausa por `ACTIVE_LIMIT` conserva a árvore. Use `evoharness run --resume ID` no projeto para abrir outra janela. O EvoHarness confere o plano aprovado pelo resumo criptográfico. Se o plano foi rejeitado, o agente deve planejar novamente.

## Pausa entre tarefas

Com `--tasks-file` ou `--speckit`, confira **Pausa entre tarefas** na prévia. O padrão de 30 segundos reduz a sobreposição de chamadas. O YAML aceita `task_delay_sec`. Para esta execução, escolha de 0 a 999999 segundos com `--task-delay`. Zero desativa a espera. O EvoHarness espera somente antes da próxima tarefa executável. A prévia e as retentativas não aguardam. Na CLI, Ctrl+C durante a pausa encerra o lote antes da próxima chamada.

Se a Web apresentar `invalid_tasks_yaml`, confira a sintaxe e a lista `tasks` em `--tasks-file`. Para um checklist Markdown, selecione a fonte Spec Kit.

## Calibração do tempo

Na CLI, acrescente `--auto-calibration` ou `--no-auto-calibration` para substituir `auto_calibration` do YAML na rodada. Na Web, revise **Calibrar tempo do agente**. Mantenha desligada para usar tempos fixos. Um valor explícito de `--timeout` ou `--extend-timeout`, inclusive zero na extensão, suspende o ajuste.

O EvoHarness considera até dez rodadas do mesmo contrato. Para uma tarefa avulsa com objetivo e comando de aceite explícitos, título e ID podem variar. Mudanças de recorte, orçamento de contexto, política de skills ou tempo de validação separam as amostras. A primeira rodada com essa chave inicia uma nova amostra. Exige pelo menos cinco rodadas com chamadas na fase, um único modelo identificado, quatro chamadas aprovadas sem timeout e duas rodadas com timeout na fase, tentativa aprovada e tarefa aprovada. Se o percentil 90 dessas durações atingir 90% do tempo base de pelo menos dez segundos, acrescenta até 10% sem acumular aumentos. Uma falha de ambiente identificada ou uma tarefa sem aprovação após ajuste faz voltar ao tempo base. Cada fase mantém seu próprio limite. O teste de aceite permanece obrigatório e os limites das verificações não mudam.

Consulte `config.calibration` em `.harness/run_log.json` para ver os identificadores das rodadas, a mediana, o percentil 90 e o motivo. Nenhum ajuste reescreve o YAML.

Após uma pausa entre critérios, a retomada descobre novamente os comandos e comprova a falha original dos testes preservados. O EvoHarness repete as verificações antes de chamar o agente para o próximo trabalho pendente. Se o teste mudou ou a falha original não puder ser confirmada, confira o diário e a árvore preservada.

A Web calcula a espera máxima planejada entre tarefas multiplicando o intervalo pelo número de transições no lote. Uma única tarefa não espera. A calibração só aparece quando a CLI permite ativar e desativar a opção.
