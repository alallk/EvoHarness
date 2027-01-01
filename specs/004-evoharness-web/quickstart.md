# Usar o EvoHarness Web

O backend serve a página e a API no mesmo endereço. Ele chama a CLI na máquina do projeto.
A versão atual é de desenvolvimento. A validação em uma rede externa permanece pendente.

## Primeiro acesso

No PowerShell, na raiz do EvoHarness, use o ambiente Python da CLI. Na primeira instalação, execute:

```powershell
python -m pip install .
evoharness serve
```

O pacote inclui o backend, a interface e as dependências. Use `evoharness serve --help` para consultar as opções e `evoharness web --help` para administrar o serviço. O comando anterior `python -m apps.web` continua disponível.

Se a CLI e os requisitos já estiverem instalados, basta `evoharness serve`. O primeiro início pede usuário e senha com pelo menos 12 caracteres no terminal. Abra [o console local](http://localhost:7443) ou use o IPv4 da máquina na rede desejada. O servidor precisa continuar rodando enquanto você usa o painel. A aba pode ser fechada.

## Redefinir a senha

Na máquina do servidor, execute `evoharness web reset-password NOME` com o nome da conta. Se usar um banco personalizado, mantenha o caminho nas duas chamadas. Por exemplo, use `evoharness serve --home C:\dados\evo` e `evoharness web --home C:\dados\evo reset-password ana`. Se omitir o nome em `user` ou `reset-password`, a CLI solicita o usuário. Digite a senha de pelo menos 12 caracteres duas vezes. O terminal oculta a digitação. A criação da conta também exige a repetição. Senhas divergentes cancelam a operação. Após a troca, entre novamente. A Web invalida as sessões e prévias dessa conta.

## Autorizar um projeto

No servidor, crie um arquivo `fontes.json` fora do repositório que será executado. Cada chave dá um nome a uma fonte previamente aprovada pelo operador. Inclua apenas entradas que existam no projeto. Por exemplo:

```json
{
  "proxima": ["speckit", "specs/001-exemplo/tasks.md"],
  "fila": ["tasks-file", "tarefas.yaml"],
  "unica": ["task", "Atualizar a mensagem inicial"]
}
```

Uma entrada `resume` exige o identificador de 32 caracteres da execução local. A CLI verifica se a retomada é válida. O identificador exibido no painel identifica o pedido web e pode diferir do identificador da CLI. Na raiz do EvoHarness, em outro terminal, substitua os exemplos pela conta criada, apelido do projeto, raiz de um repositório Git confiável e catálogo.

```powershell
evoharness web grant ana exemplo C:\projetos\exemplo C:\config\fontes.json
```

Selecione **Atualizar**. Escolha o projeto, confira a configuração local e selecione **Revisar execução**. Confira o nome do repositório autorizado, a fonte e as tarefas antes de confirmar. O projeto selecionado determina onde a CLI executa. Para trabalhar em outro repositório, cadastre um apelido próprio e selecione esse projeto. No Spec Kit, confira a ordem, a descrição e as dependências. Expanda **Detalhes da CLI** para revisar as opções.

A prévia permite alterações locais. Se a confirmação bloquear a execução, use `git status` na raiz do projeto selecionado no servidor. Revise as alterações e faça commit do trabalho que deseja manter ou use uma cópia limpa autorizada. Gere outra prévia. Esse bloqueio ocorre antes do início e dispensa `--resume`.

A execução usa `--isolated --non-interactive`. Para `task` e `tasks-file`, confira se há comandos de aceite e agente configurados no projeto. O modo Skill mantém o início pela Web indisponível. A opção **Inicializar** chama `evoharness init` e pode criar arquivos no projeto. O navegador não permite editar comandos do agente.

Repita `grant` com o mesmo usuário e apelido para atualizar as fontes ou corrigir o caminho de um projeto movido. Para criar outra conta ou revogar o acesso ao projeto, execute:

```powershell
evoharness web user outro
evoharness web revoke ana exemplo
```

Revogar o acesso preserva o histórico no servidor. **Remover** exclui o cadastro e os dados web do projeto após confirmação. Ambas as ações preservam o diretório do projeto.

## Acompanhar e recuperar

Selecione **Recuperação** para consultar a fase, o último critério aprovado, os commits, as marcações locais e os arquivos preservados no diário mais recente. A indicação de possível retomada ainda exige confirmação da CLI. O painel consulta a API a cada quatro segundos. Se perder a conexão, ele desabilita as ações e conserva a última leitura com horário. Depois de um reinício do servidor, uma execução sem desfecho conhecido bloqueia novos inícios. Confira o processo local e o diário em `.harness/state/`. Somente depois de confirmar que ele não está mais ativo, use o identificador web completo exibido no painel.

```powershell
evoharness web reconcile ID_WEB --confirmed-inactive
```

Essa ação registra resultado sem confirmação. Não aprova tarefas, encerra processos ou altera o Git. Se o diário indicar `interrupted` em `test_first`, preserve a cópia de trabalho e revise o checklist antes de preparar nova execução. A CLI recusa a retomada direta nesse estado.

## Acesso direto pela VPN

Em qualquer diretório, execute `evoharness serve`. O backend escuta em `0.0.0.0:7443` sem filtrar a rede do cliente. Abra `http://localhost:7443` na própria máquina. Em outro dispositivo, use o endereço IPv4 da máquina no Wi-Fi ou na VPN. Cada origem exige login próprio.

| Objetivo | Comando |
|---|---|
| Trocar apenas a porta | `evoharness serve --port 8080` |
| Restringir à própria máquina | `evoharness serve --bind 127.0.0.1` |
| Escolher interface e porta | `evoharness serve --bind 10.8.0.1 --port 8080` |

Substitua o IP pelo endereço atribuído à interface do servidor. Use portas de 1 a 65535. A opção `--bind` substitui `--vpn-ip` e `--vpn-network` foi removida. Reinicie o backend para aplicar as mudanças.

O HTTP direto por IP transmite credenciais e sessão sem TLS. Restrinja a porta às redes de confiança no firewall e prefira o túnel VPN. O navegador pode limitar notificações nativas em HTTP. Para exposição pública, configure o proxy com HTTPS.

## Acesso por proxy reverso

Para exposição pública, configure o domínio e o HTTPS no Caddy ou Nginx na mesma máquina. O proxy gerencia os certificados. Na raiz do EvoHarness, substitua o domínio pela origem pública exata e inicie o servidor HTTP interno.

```powershell
evoharness serve --origin https://evo.example.org --port 7443
```

Encaminhe a página e a API para `http://127.0.0.1:7443`. Preserve o cabeçalho `Host` público e substitua `X-Forwarded-Proto` pelo protocolo da conexão externa. A Web exige o valor `https` na origem remota. Mantenha a porta interna em loopback. O backend recebe as conexões do proxy pelo mesmo endereço local, portanto o limite de tentativas de login é compartilhado. O aceite pela internet segue pendente.

Use uma conta do sistema com acesso apenas aos repositórios confiáveis da instalação. Agentes e comandos locais executam com os privilégios do processo do servidor.

As sessões expiram em oito horas. O backend limita o corpo de cada pedido a 16 KiB e recusa novas tentativas de login por cinco minutos depois de dez falhas do mesmo endereço. A prévia vale cinco minutos. Use uma instância por banco. A reserva de execução é local ao banco e não coordena processos iniciados fora da Web.

O diretório padrão é `~/.evoharness-web`. Use `--home CAMINHO` antes do subcomando para mudar a localização. Proteja o diretório e as cópias de segurança. O banco inclui identificadores, fontes, sessões e registros de auditoria. Antes de atualizar, faça backup para um arquivo novo e verifique o comando.

```powershell
evoharness web backup C:\backup\evo-web.sqlite
```

Para ensaiar a restauração, copie o backup como `web.sqlite` em um diretório novo, inicie a versão anterior com `--home` apontando para esse diretório e verifique as contas, permissões e o histórico. Não opere duas instâncias sobre os mesmos projetos. O comando de backup exclui sessões e prévias da cópia. Antes de reutilizá-la, revise as autorizações revogadas desde o backup. Nunca substitua o banco ativo. O rollback da Web não restaura arquivos dos projetos.

## Validação

Na raiz, instale `python -m pip install -r apps/web/requirements-test.txt`. Execute `python -m pytest tests -q` antes de `python -m pytest tests_web -q`. Os aceites de navegador usam Chrome e Brave instalados no Windows, Python, Node.js, Git e repositórios temporários. Um caso ignorado por falta de dependência continua sem evidência nessa máquina.

Consulte as [tarefas](tasks.md) e o [contrato](contracts/v1.md) para avaliar o que está coberto.

## Responder a uma dúvida

O EvoHarness pode pedir outra revisão do teste antes de solicitar uma decisão. Quando surgir o aviso, abra a pergunta. Quando o teste de aceite continua falhando após revisão, compare o objetivo e os critérios. **Já falhava antes da revisão** indica que o caso tinha o mesmo nome na lista de falhas do mesmo critério. A hipótese anterior pode estar superada.

Selecione **Usar como rascunho** para copiar uma sugestão. Edite o texto ou escreva sua própria orientação. **Substituir rascunho** troca o texto atual. Só **Enviar decisão** encaminha a resposta. O agente recebe a orientação na próxima tentativa e o EvoHarness mantém a validação. Perguntas antigas podem exibir apenas o contexto registrado na origem.

Com a CLI `1.2.0` e a Web `0.2.0`, a execução pode aguardar uma decisão durante a implementação. Se a revisão automática do teste ainda deixar o aceite reprovado, a CLI também pode solicitar orientação para a próxima tentativa. O aviso **Aguardando decisão** fica no painel mesmo se as notificações do navegador estiverem desativadas.

1. Abra o aviso. Confira o projeto, a tarefa, a etapa e a tentativa.
2. Leia a pergunta e o contexto. Escreva uma orientação de até 2.000 caracteres sem credenciais.
3. Selecione **Enviar decisão**. Apenas a primeira resposta é aceita. Se outra aba responder antes, atualize o painel.

Você pode fechar a aba ou sair da conta. A CLI continua aguardando e mantém a reserva da execução. Ao entrar novamente, o aviso reaparece até a resposta ou a parada. Se o backend reiniciar, a dúvida permanece disponível. Uma resposta só permite prosseguir se a CLI ainda estiver ativa. Caso o processo tenha terminado, confira o diário e siga a [recuperação](#acompanhar-e-recuperar). O painel não inicia outro processo ao responder.

Para um notificador adicional, inicie o backend com `evoharness serve --question-hook '["python","C:/config/notificar.py"]'` e substitua o script por uma integração de confiança. Veja o [evento e o fluxo da CLI](../../docs/fluxo-de-execucao.md#dúvidas-de-implementação). Inclua o [arquivo de dúvidas](data-model.md#dúvidas-da-execução) na política de backup.

## Revisar a execução

Em **Detalhes da CLI**, confira o comando com identificadores no lugar de caminhos privados. Altere as opções e clique em **Atualizar prévia** para conferir o novo lote. Cancele para sair sem executar. As escolhas valem só para essa execução. A retomada usa a configuração original.

Em **Execuções**, abra **Eventos** e filtre por etapa. A Web mostra o tempo total e até 100 tentativas com horário, duração e limite quando registrados. A primeira abertura de uma base anterior cria uma cópia ao lado dela antes de adicionar a tabela de eventos. Proteja essa cópia como a base original.

Se o Git bloquear o início, revise `git status` no projeto. Se a execução falhar, confira a última tentativa e use **Ver último diário**. Compare tarefa e horários antes de concluir que o trabalho foi preservado. O diário mais recente pode pertencer a outra execução. A Web exige uma fonte de retomada cadastrada e valida o estado antes de confirmar. A CLI decide se pode retomar.

## Acompanhar a execução

Abra o projeto ativo para ver a etapa, o horário do último registro, a duração e o limite por chamada quando disponível. O resumo separa os aceites aprovados do resultado da suíte. Abra **Eventos** para filtrar por etapa, em ordem do mais recente ao mais antigo. O total de ocorrências conta resultados do mesmo tipo na tarefa e não confirma que todas as causas são iguais.

Para a execução mais recente de cada projeto sem eventos armazenados, a Web procura um único diário modificado no intervalo da execução. A tarefa e a quantidade de tentativas precisam coincidir. A Web identifica a reconstrução na tela. Se houver ambiguidade, permanece apenas o resumo. O painel mostra evidência estruturada e omite saídas brutas.

## Corrigir a prévia do Spec Kit

Em **Revisar execução**, confira a fonte, o motivo, a linha e os IDs disponíveis. Se todas as tarefas já estiverem concluídas, escolha outra fonte. Se nenhuma tarefa foi reconhecida, confira o formato `- [ ] T001 Descrição`. Corrija duplicações ou dependências no checklist do servidor e reabra a prévia. A Web não altera o arquivo nessa etapa.

## Validar a T017 pela VPN

Use um segundo dispositivo conectado à VPN e acesse o IPv4 do servidor com a porta escolhida. No servidor, execute `evoharness serve --port 8080` quando o serviço ainda estiver parado. O indicador de conexão deve aparecer após a autenticação. O teste local em `127.0.0.1` cobre a aplicação e deixa o transporte entre os dispositivos pendente.

1. Em dois navegadores, use contas distintas com projetos descartáveis de tecnologias e agentes diferentes. Confira que cada conta vê apenas seus projetos, eventos e histórico.
2. Inicie uma tarefa e tente iniciar outra simultaneamente. Confira no servidor que apenas um processo de execução começou.
3. Desconecte e reconecte a VPN. Confira que a mesma execução reaparece sem duplicação. Solicite a parada e compare o estado com o diário da CLI.
4. Conclua uma execução por conta e compare o histórico com os relatórios em `.harness/runs/`. Registre versão, data e resultado de cada verificação sem credenciais. Mantenha a T017 aberta diante de acesso indevido, duplicação ou evidência incompleta.

O cenário de internet pública exige validação própria com HTTPS no proxy externo. O cenário privado pela VPN dispensa certificado no backend.

Se a execução aparecer como **Parcial** com **Teste de aceite insuficiente**, confira os alvos indicados. A suíte pode passar mesmo quando o teste não detecta a ausência de um campo obrigatório ou rejeita uma representação equivalente. O aviso de preservação descreve o checkpoint registrado. Confira a cópia no servidor antes de retomar.

## Acompanhar pelo celular

Selecione o projeto. Confira o estado da execução atual ou mais recente e leia a orientação antes de abrir o formulário de configuração. Em caso de desconexão, os dados exibidos são da última consulta. Use **Atualizar** e aguarde a reconexão antes de agir. O horário do evento corresponde à tentativa registrada. O horário da conexão indica quando a Web consultou o servidor.

Abra **Ver evento da tentativa** para conferir a última tentativa concluída. Use **Voltar** ou `Esc` para retornar ao botão do evento e manter o projeto e o filtro selecionados. Em **Eventos**, compare os resultados por etapa. Se faltar evidência da causa, confira o diário correspondente no servidor.

Na tela estreita, toque no nome do projeto ou use o seletor **Projeto** quando houver três ou mais. Na revisão, role o conteúdo entre o título e os botões. Confira o comando em **Detalhes da CLI** antes de confirmar. **Cancelar** fecha a revisão sem iniciar a execução.

Em **Execuções**, abra **Comandos e resultados** para [consultar uma chamada e comparar tentativas](../../docs/diario-de-comandos.md).

Em **Iniciar execução**, ajuste as [opções desta execução](../../docs/compositor.md). Use **Atualizar prévia** e confira **Detalhes da CLI** antes de confirmar.

Em **Recomendação para esta execução**, confira a justificativa. **Usar sugestão na prévia** recalcula a configuração e ainda exige confirmar o início. **Manter configuração** descarta a proposta.

Após reiniciar o servidor, confira o [resultado da parada](../../docs/compositor.md). A Web mantém a execução bloqueada se faltar um resultado terminal verificável.

Quando a máquina estiver ocupada, aguarde a execução e atualize a prévia. A [reserva](../../docs/fluxo-de-execucao.md) também cobre outra base do backend e a CLI atualizada.

Em **Perfil**, escolha **Modo deste projeto**. A mudança entre CLI e Skill vale só para o projeto selecionado. O modo não acompanha exportação, importação ou troca de perfil. No modo Skill o histórico visível pertence à CLI. Sem evidência da Skill, o estado aparece indisponível.

## Atualizar um cadastro movido

Antes de atualizar, confira os caminhos cadastrados. Na primeira abertura da base antiga, o backend usa os diretórios disponíveis como referência, cria uma cópia `web.sqlite.before-v1-*` e verifica a integridade do banco. Proteja a cópia como a base principal. Um esquema futuro bloqueia a abertura.

Para uma pasta renomeada, repita `grant` no servidor com a mesma conta e identificador e o novo caminho. A Web compara o volume e o identificador da pasta. Cópias para outro volume ou diretórios indisponíveis durante a migração não têm correspondência verificável. Use outro cadastro nesses casos. A identificação depende da estabilidade dos identificadores do sistema de arquivos. O histórico Web acompanha o cadastro. O diário de comandos da CLI continua associado ao caminho original.

## Controlar a retenção do servidor

No servidor, execute `evoharness web retention` para consultar os valores atuais. Se você usa outra pasta, informe `web --home PASTA retention`. A resposta em JSON versão 1 inclui valores atuais, propostos e recomendados. A Web exibe a política em **Perfil**.

Execute `evoharness web retention --days 90 --backups 10` para revisar a proposta. Troque um valor e repita para voltar ou ajustar. Para cancelar, encerre sem aplicar. Para gravar, repita o comando com `--apply REVISAO`, substituindo `REVISAO` por `revision` da mesma proposta. A operação não exige interação nem acesso à Web.

A política em `retention.json` vale para todos os projetos e contas da base. Cada valor zero desativa sua limpeza. Por padrão o servidor guarda dez cópias de perfil por projeto e mantém o histórico sem prazo até a primeira escolha explícita. A recomendação de 90 dias limita o crescimento do histórico. Salvar um perfil elimina cópias acima do limite. Após uma execução, o servidor exclui registros encerrados que ultrapassaram o prazo, inclusive eventos e perguntas. A política não exclui auditoria, cópias integrais do banco, exportações ou diários da CLI. Uma política inválida suspende as duas limpezas.

## Diagnosticar a CLI antes de abrir a Web

Na conta que executa o servidor, use `Get-Command evoharness` no Windows ou `command -v evoharness` no Linux. Se não houver caminho, ajuste o `PATH` ou instale o pacote no ambiente do serviço. Execute `evoharness capabilities --json`. Uma falha de invocação pede revisão de permissões e do ambiente. Uma resposta incompatível exige conferir o produto, a versão, o contrato `1` e a capacidade `init-repo:1`. A Web verifica a CLI antes de abrir a base.

Ao responder uma dúvida sobre o aceite, compare os estados anteriores e atuais e a consequência de cada alternativa. O saldo aparece quando houver orçamento registrado. Escolha um rascunho ou escreva a orientação. A resposta só é enviada ao confirmar.
