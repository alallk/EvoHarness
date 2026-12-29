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

Selecione **Atualizar**. Escolha o projeto, confira a configuração local e selecione **Revisar execução**. Verifique o lote antes de confirmar. A execução usa `--isolated --non-interactive`. Para `task` e `tasks-file`, confira se há comandos de aceite e agente configurados no projeto. O modo Skill mantém o início pela Web indisponível. A opção **Inicializar** chama `evoharness init` e pode criar arquivos no projeto. O navegador não permite editar comandos do agente.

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

## HTTPS e operação

Para homologar o acesso remoto, configure DNS, um certificado válido para o nome utilizado, a cadeia e a chave no servidor. Somente o processo do backend precisa ler a chave. Use uma conta do sistema com acesso apenas aos repositórios confiáveis da instalação. A separação das contas da Web protege recursos da API. Agentes e comandos locais executam com os privilégios do processo do servidor. Não use esta versão para hospedar projetos mutuamente hostis.

O exemplo abaixo inicia a mesma aplicação em uma interface de homologação. Substitua host, IP local, caminhos e porta. O domínio deve coincidir com a origem configurada. O modo remoto exige HTTPS. Não abra a porta na internet até concluir o aceite externo.

```powershell
python -m apps.web --origin https://evo.example.org:7443 serve --bind 192.0.2.10 --cert C:\tls\fullchain.pem --key C:\tls\privkey.pem
```

As sessões expiram em oito horas. O backend limita o corpo de cada pedido a 16 KiB e recusa novas tentativas de login por cinco minutos depois de dez falhas do mesmo endereço. A prévia vale cinco minutos. Use uma instância por banco. A reserva de execução é local ao banco e não coordena processos iniciados fora da Web.

O diretório padrão é `~/.evoharness-web`. Use `--home CAMINHO` antes do subcomando para mudar a localização. Proteja o diretório e as cópias de segurança. O banco inclui identificadores, fontes, sessões e registros de auditoria. Antes de atualizar, faça backup para um arquivo novo e verifique o comando.

```powershell
python -m apps.web backup C:\backup\evo-web.sqlite
```

Para ensaiar a restauração, copie o backup como `web.sqlite` em um diretório novo, inicie a versão anterior com `--home` apontando para esse diretório e verifique as contas, permissões e o histórico. Não opere duas instâncias sobre os mesmos projetos. O comando de backup exclui sessões e prévias da cópia. Antes de reutilizá-la, revise as autorizações revogadas desde o backup. Nunca substitua o banco ativo. O rollback da Web não restaura arquivos dos projetos.

## Validação

Na raiz, instale `python -m pip install -r apps/web/requirements-test.txt`. Execute `python -m pytest tests -q` antes de `python -m pytest tests_web -q`. Os aceites de navegador usam Chrome e Brave instalados no Windows, Python, Node.js, Git e repositórios temporários. Um caso ignorado por falta de dependência continua sem evidência nessa máquina.

Consulte as [tarefas](tasks.md) e o [contrato](contracts/v1.md) para avaliar o que está coberto.
