# Pesquisa e decisões técnicas

## Execução de processo e árvore de processos

**Decisão** O app invoca a CLI como processo externo e monitora seu ciclo de vida.
A parada segura envia SIGINT à árvore de processos, replicando o comportamento de
Ctrl+C documentado no `docs/fluxo-de-execucao.md` (código 130, tarefa `INTERRUPTED`,
lote interrompido). No Windows, usar Job Object com `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`
para garantir que filhos do processo sejam encerrados junto. No Linux, criar um process
group (`setpgid`) e enviar o sinal ao grupo.

**Motivo** O fluxo de execução documenta que "a CLI encerra o comando ativo e seus
subprocessos, para o lote, grava o resumo e sai com código 130". O app não reimplementa
a lógica de interrupção; apenas dispara o sinal e aguarda o resultado. Sem Job Object
ou process group, filhos órfãos poderiam continuar após o encerramento.
[Job Objects (Windows)](https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects),
[Process groups (Linux)](https://man7.org/linux/man-pages/man2/setpgid.2.html),
[Rust std::process](https://doc.rust-lang.org/std/process/struct.Child.html).

## Lock global de execução

**Decisão** Manter um lock em memória no processo do app (mutex no estado compartilhado
Tauri) combinado com um arquivo de lock durável em `EvoHarness/Desktop/execution.lock`.
O lock durável contém o PID do processo do app, o ID do projeto e o ID da execução.
Na reabertura, se o lock durável existir, o protocolo de reconciliação o usa como
indicador de que uma execução estava ativa.

**Motivo** O lock em memória garante exclusão durante o ciclo de vida do processo.
O lock durável permite detectar na reabertura que uma execução estava em andamento
mesmo que o processo anterior tenha sido encerrado de forma inesperada. O arquivo é
removido ao concluir a execução ou ao encerrar o app com a decisão de deixar rodando.
A presença do lock sem processo vivo é um indicador de verificação inconclusiva (o
processo pode ter sido matado externamente).

## Evidência de execução

**Decisão** A evidência de execução vem exclusivamente dos artefatos produzidos pelo
EvoHarness no repositório do projeto:
- `.harness/run_log.json` — log da rodada com `criteria_results`, `attempts` e estado final.
- `.harness/runs/` — rodadas arquivadas.
- `.harness/state/` — estado do modo isolado (quando aplicável).
- Código de saída do processo (130 para interrupção, 0 para sucesso, outro para falha).
- Processo ainda vivo (PID verificável) para estado ativo.

**Motivo** O princípio II exige que "cada estado, progresso, resultado de aceite e
notificação deve ser sustentado por evidência verificável da CLI ou da Skill". O app
não mantém seu próprio registro de execução como fonte de verdade; lê os artefatos do
EvoHarness. A ausência de artefato ou a presença de dados ilegíveis resultam em
indisponibilidade.

**Limitação** Entre duas tarefas de um lote, o `run_log.json` pode não refletir a
tarefa em andamento se o EvoHarness ainda não escreveu. Nesse caso, o estado é
"ativo" (processo vivo) mas "etapa/tarefa atual" pode ser indisponível. O app mostra
o que a evidência sustenta e marca o resto como indisponível.

## Pausa entre tarefas e parada

**Decisão** A pausa entre tarefas (MEL-05) é implementada pela CLI. O app não
controla a pausa diretamente; apenas:
1. Na preparação: expõe a opção `task_delay_sec` se a CLI anunciar `task-delay:1`.
2. Na execução: se a parada for solicitada durante a pausa, o SIGINT interrompe a
   espera sem iniciar a próxima tarefa (comportamento documentado no backlog MEL-05).
3. Na verificação: o resultado verificável da parada durante pausa é o lote interrompido
   sem nova tarefa iniciada, preservando as concluídas, sem tarefa em `INTERRUPTED`.

**Motivo** O backlog MEL-05 documenta: "Informar a duração da espera no terminal e
permitir que uma solicitação de parada interrompa a espera sem iniciar a próxima tarefa."
O app não precisa distinguir ativamente entre "chamada ativa" e "pausa" para executar
a parada (o SIGINT é o mesmo); a distinção importa apenas para a interpretação do
resultado verificável.

## Capabilities e flags futuras

**Decisão** Estender a interpretação de `capabilities --json` para reconhecer os
identificadores `auto-calibration:1` e `task-delay:1` quando presentes na lista de
capacidades. Se ausentes, as opções correspondentes não são consideradas expostas.
O contrato atual (versão 1) anuncia `init-repo:1`. As capacidades futuras entram
sem quebrar o contrato: a lista é aberta e o app ignora identificadores desconhecidos.

**Motivo** O `docs/fluxo-de-execucao.md` documenta que "O contrato 1 identifica o
produto `evoharness` e anuncia `init-repo:1`". A especificação 002 define que a
exposição é confirmada pela presença do identificador na resposta. Isso permite que
a CLI adicione capacidades em versões futuras sem que o app precise de atualização
para não quebrar.

**Impacto na CLI** A CLI 0.4.0 atual não anuncia `auto-calibration:1` nem `task-delay:1`.
Essas capacidades serão anunciadas quando MEL-02.1 e MEL-05 forem implementadas no
núcleo. O plano de teste usa uma CLI simulada que anuncia as capacidades para
exercitar o caminho positivo.

## Bandeira do sistema

**Decisão** Usar a API `tauri::tray` nativa do Tauri 2. No Windows, a bandeja usa
o Notify Icon da Win32 API. No Linux, usa o StatusNotifierItem (SNI) ou AppIndicator
dependendo do compositor. O comportamento é:
- Fechar a janela (`window.close()`) → esconder a janela, manter o processo e a
  bandeja visível.
- Menu da bandeja: "Abrir janela" (mostra a janela), "Sair" (inicia o fluxo de
  encerramento).
- Se houver execução ativa ao escolher "Sair", abre o diálogo de saída.
- Se não houver execução ativa, o app encerra diretamente.

**Motivo** A especificação B18 e B19 exigem que fechar a janela mantenha o app e o
acompanhamento na bandeja. O Tauri 2 suporta tray nativo com ícone e menu. No Linux,
o suporte varia por compositor; o teste deve cobrir o comportamento em X11 e Wayland
(Xvfb para testes automatizados).
[Tauri Tray](https://v2.tauri.app/develop/tray/),
[StatusNotifierItem](https://specifications.freedesktop.org/status-notifier-spec/).

## Reconciliação na reabertura

**Decisão** O protocolo de verificação na abertura do app segue esta ordem:
1. **Lock durável presente?** Se não, não havia execução ativa conhecida.
2. **Processo vivo?** Verificar se o PID registrado no lock (ou o processo CLI
   correspondente) ainda está ativo no SO.
   - Se vivo → **ativa verificável** (origem = lock, vínculo = projeto, identidade =
     execução, estado = em execução, vigência = processo confirmado na consulta).
3. **Processo encerrado?** Ler o código de saída e os artefatos do EvoHarness.
   - Código 130 + estado `INTERRUPTED` em tarefa → **terminal verificável**
     (registro terminal legível da execução).
   - Código 0 + resultado aprovado → **terminal verificável**.
   - Outro código + resultado registrado → **terminal verificável** (falha).
   - Código de saída disponível mas artefatos ausentes ou ilegíveis → **inconclusiva**.
4. **Lock presente mas sem processo e sem artefatos legíveis** → **inconclusiva**.

**Motivo** A especificação B22–B24 e o princípio III exigem verificar "o estado real
disponível" antes de retomar. A ordem de verificação prioriza a prova mais forte
(processo vivo) e degrada para indisponibilidade quando a evidência não sustenta
classificação. O 001 RF-05 define: "Para estado atual, a evidência deve confirmar a
vigência na consulta. Um registro terminal só sustenta o resultado da execução
correspondente. Se qualquer condição faltar, mostrar o estado consultado como
indisponível."
