# Usar o EvoHarness Web

O backend serve a página e a API no mesmo endereço. Ele chama a CLI na máquina do projeto.
A versão atual é de desenvolvimento. A validação em uma rede externa permanece pendente.

## Primeiro acesso

No PowerShell, na raiz do EvoHarness, use o ambiente Python da CLI. Na primeira instalação, execute:

```powershell
python -m pip install . -r apps/web/requirements.txt
python -m apps.web
```

Se a CLI e os requisitos já estiverem instalados, basta `python -m apps.web`. O primeiro início pede usuário e senha com pelo menos 12 caracteres no terminal. Abra [o console local](http://localhost:7443) usando exatamente `localhost`. O modo de desenvolvimento atende apenas em `127.0.0.1`. O servidor precisa continuar rodando enquanto você usa o painel. A aba pode ser fechada.

## Redefinir a senha

Na máquina do servidor, execute `python -m apps.web reset-password NOME` na raiz do EvoHarness com o nome da conta. Use o mesmo `--home` do servidor antes do subcomando, se houver. Digite a senha de pelo menos 12 caracteres duas vezes. O terminal oculta a digitação. A criação da conta também exige a repetição. Senhas divergentes cancelam a operação. Após a troca, entre novamente. A Web invalida as sessões e prévias dessa conta.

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
python -m apps.web grant ana exemplo C:\projetos\exemplo C:\config\fontes.json
```

Selecione **Atualizar**. Escolha o projeto, confira a configuração local e selecione **Revisar execução**. Confira o nome do repositório autorizado, a fonte e as tarefas antes de confirmar. O projeto selecionado determina onde a CLI executa. Para trabalhar em outro repositório, cadastre um apelido próprio e selecione esse projeto. No Spec Kit, confira a ordem, a descrição e as dependências. Expanda **Detalhes da CLI** para revisar as opções.

A prévia permite alterações locais. Se a confirmação bloquear a execução, use `git status` na raiz do projeto selecionado no servidor. Revise as alterações e faça commit do trabalho que deseja manter ou use uma cópia limpa autorizada. Gere outra prévia. Esse bloqueio ocorre antes do início e dispensa `--resume`.

A execução usa `--isolated --non-interactive`. Para `task` e `tasks-file`, confira se há comandos de aceite e agente configurados no projeto. O modo Skill mantém o início pela Web indisponível. A opção **Inicializar** chama `evoharness init` e pode criar arquivos no projeto. O navegador não permite editar comandos do agente.

Repita `grant` com o mesmo usuário e apelido para atualizar as fontes ou corrigir o caminho de um projeto movido. Para criar outra conta ou revogar o acesso ao projeto, execute:

```powershell
python -m apps.web user outro
python -m apps.web revoke ana exemplo
```

Revogar o acesso preserva o histórico no servidor. **Remover** exclui o cadastro e os dados web do projeto após confirmação. Ambas as ações preservam o diretório do projeto.

## Acompanhar e recuperar

Selecione **Recuperação** para consultar a fase, o último critério aprovado, os commits, as marcações locais e os arquivos preservados no diário mais recente. A indicação de possível retomada ainda exige confirmação da CLI. O painel consulta a API a cada quatro segundos. Se perder a conexão, ele desabilita as ações e conserva a última leitura com horário. Depois de um reinício do servidor, uma execução sem desfecho conhecido bloqueia novos inícios. Confira o processo local e o diário em `.harness/state/`. Somente depois de confirmar que ele não está mais ativo, use o identificador web completo exibido no painel.

```powershell
python -m apps.web reconcile ID_WEB --confirmed-inactive
```

Essa ação registra resultado sem confirmação. Não aprova tarefas, encerra processos ou altera o Git. Se o diário indicar `interrupted` em `test_first`, preserve a cópia de trabalho e revise o checklist antes de preparar nova execução. A CLI recusa a retomada direta nesse estado.

## Acesso direto pela VPN

Na raiz do EvoHarness, pare a instância anterior antes de iniciar outra com o mesmo banco. Substitua o endereço pelo IP da interface Tailscale do servidor.

```powershell
python -m apps.web serve --vpn-ip 100.100.10.20 --port 7443
```

No dispositivo conectado à VPN, abra `http://100.100.10.20:7443` com o IP escolhido. A origem deve coincidir exatamente. O modo usa a faixa `100.64.0.0/10` por padrão. Em outra VPN privada, informe por exemplo `--vpn-ip 10.8.0.1 --vpn-network 10.8.0.0/24`. O endereço do servidor e o do cliente precisam pertencer à rede indicada.

Use somente o IP do túnel e restrinja a porta à interface VPN no firewall. O filtro de IP não comprova criptografia. Nesse modo o HTTP transmite a senha e o cookie de sessão sem TLS. O cookie `evo-vpn` usa `HttpOnly` e `SameSite=Strict`. O navegador pode limitar notificações nativas. Os avisos internos continuam disponíveis. Para acesso público, use HTTPS no proxy.

## Acesso por proxy reverso

Para acesso remoto, configure o domínio e o HTTPS no Caddy ou Nginx na mesma máquina. O proxy gerencia os certificados. Na raiz do EvoHarness, substitua o domínio pela origem pública exata e inicie o servidor HTTP interno.

```powershell
python -m apps.web --origin https://evo.example.org serve --port 7443
```

Encaminhe a página e a API para `http://127.0.0.1:7443`. Preserve o cabeçalho `Host` público e substitua `X-Forwarded-Proto` pelo protocolo da conexão externa. A Web exige o valor `https` na origem remota. Mantenha a porta interna em loopback. O backend recebe as conexões do proxy pelo mesmo endereço local, portanto o limite de tentativas de login é compartilhado. O aceite pela internet segue pendente.

Use uma conta do sistema com acesso apenas aos repositórios confiáveis da instalação. Agentes e comandos locais executam com os privilégios do processo do servidor.

As sessões expiram em oito horas. O backend limita o corpo de cada pedido a 16 KiB e recusa novas tentativas de login por cinco minutos depois de dez falhas do mesmo endereço. A prévia vale cinco minutos. Use uma instância por banco. A reserva de execução é local ao banco e não coordena processos iniciados fora da Web.

O diretório padrão é `~/.evoharness-web`. Use `--home CAMINHO` antes do subcomando para mudar a localização. Proteja o diretório e as cópias de segurança. O banco inclui identificadores, fontes, sessões e registros de auditoria. Antes de atualizar, faça backup para um arquivo novo e verifique o comando.

```powershell
python -m apps.web backup C:\backup\evo-web.sqlite
```

Para ensaiar a restauração, copie o backup como `web.sqlite` em um diretório novo, inicie a versão anterior com `--home` apontando para esse diretório e verifique as contas, permissões e o histórico. Não opere duas instâncias sobre os mesmos projetos. O comando de backup exclui sessões e prévias da cópia. Antes de reutilizá-la, revise as autorizações revogadas desde o backup. Nunca substitua o banco ativo. O rollback da Web não restaura arquivos dos projetos.

## Validação

Na raiz, instale `python -m pip install -r apps/web/requirements-test.txt`. Execute `python -m pytest tests -q` antes de `python -m pytest tests_web -q`. Os aceites de navegador usam Chrome e Brave instalados no Windows, Python, Node.js, Git e repositórios temporários. Um caso ignorado por falta de dependência continua sem evidência nessa máquina.

Consulte as [tarefas](tasks.md) e o [contrato](contracts/v1.md) para avaliar o que está coberto.

## Responder a uma dúvida

Com a CLI `1.2.0` e a Web `0.2.0`, a execução pode aguardar uma decisão durante a implementação. Se a revisão automática do teste ainda deixar o aceite reprovado, a CLI também pode solicitar orientação para a próxima tentativa. O aviso **Aguardando decisão** fica no painel mesmo se as notificações do navegador estiverem desativadas.

1. Abra o aviso. Confira o projeto, a tarefa, a etapa e a tentativa.
2. Leia a pergunta e o contexto. Escreva uma orientação de até 2.000 caracteres sem credenciais.
3. Selecione **Enviar decisão**. Apenas a primeira resposta é aceita. Se outra aba responder antes, atualize o painel.

Você pode fechar a aba ou sair da conta. A CLI continua aguardando e mantém a reserva da execução. Ao entrar novamente, o aviso reaparece até a resposta ou a parada. Se o backend reiniciar, a dúvida permanece disponível. Uma resposta só permite prosseguir se a CLI ainda estiver ativa. Caso o processo tenha terminado, confira o diário e siga a [recuperação](#acompanhar-e-recuperar). O painel não inicia outro processo ao responder.

Para um notificador adicional, inicie o backend com `python -m apps.web serve --question-hook '["python","C:/config/notificar.py"]'` e substitua o script por uma integração de confiança. Veja o [evento e o fluxo da CLI](../../docs/fluxo-de-execucao.md#dúvidas-de-implementação). Inclua o [arquivo de dúvidas](data-model.md#dúvidas-da-execução) na política de backup.
