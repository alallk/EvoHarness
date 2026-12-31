# EvoHarness Web com acesso remoto

O usuário já pode configurar projetos e acompanhar o EvoHarness pelo navegador em [ambiente local](quickstart.md). O acesso externo ainda exige homologação. A CLI continua independente e a publicação da versão 1.0 não depende da Web.

As [tarefas da Web](tasks.md) substituem o planejamento visual das entregas [001](../001-cadastro-perfis-locais/tasks.md) e [002](../002-execucao-segura-bandeja/tasks.md). As 69 tarefas concluídas, o protótipo em `apps/desktop/` e seus testes documentam o comportamento anterior. Não comprovam aceites da Web. Os requisitos de Tauri, comunicação entre processos do Desktop, bandeja e instalador nativo ficam restritos ao protótipo.

## Como funciona o acesso remoto

Um único backend serve a interface e a API na mesma origem. Ele executa a CLI na própria máquina e mantém sessões e histórico em SQLite. Na VPN, o navegador pode usar HTTP direto pelo IPv4 e porta do servidor. Para exposição pública, o navegador usa HTTPS até o proxy reverso, que gerencia os certificados e encaminha HTTP ao backend local. O operador autoriza projetos e fontes de tarefas localmente.

```mermaid
flowchart LR
    VPN["Navegador na rede ou VPN"] -->|"HTTP direto em IPv4"| W
    B["Navegador remoto"] -->|"HTTPS"| P["Proxy reverso externo"]
    P -->|"HTTP em loopback"| W["Backend único com interface e API"]
    W --> A{"Sessão válida e projeto autorizado?"}
    A -->|"Não"| D["Negar e registrar"]
    A -->|"Sim"| V{"Operação permitida e confirmada?"}
    V -->|"Sim"| C["CLI local"]
    V -->|"Não"| D
    C -->|"Evidência filtrada"| W
    C -->|"Pergunta de implementação"| Q["Banco de dúvidas"]
    Q -->|"Pendência da conta e do projeto"| W
    W -->|"Resposta única confirmada"| Q
    Q -->|"Decisão para a próxima chamada"| C
```

## Decisões de produto propostas

- Cada conta acessa apenas os próprios projetos na primeira entrega. Compartilhamento entre contas fica fora deste primeiro recorte. O operador concede e revoga acesso localmente.
- O usuário autoriza diretórios na máquina. A Web seleciona projetos por identificador. A API não oferece terminal, execução de comandos livres, alteração remota de comandos executáveis nem navegação irrestrita pelo disco. Perfis remotos referenciam comandos previamente autorizados na máquina.
- O backend consulta os contratos versionados da CLI. O núcleo continua independente de navegador, tecnologia, provedor de IA e fonte de tarefas. A Web não muda critérios de aprovação, permissões, Git ou publicação.
- A primeira entrega mantém uma execução ativa por máquina entre os projetos cadastrados. Fechar a aba, sair da conta ou perder a conexão não solicita parada. O usuário interrompe uma execução por ação explícita e confirmada.
- Quando a máquina estiver desconectada, a Web mostra a última evidência com horário e bloqueia novos comandos. Reconectar exige consultar o estado real antes de liberar ações. Uma solicitação antiga não inicia uma execução atrasada.
- Interromper uma sessão impede novas ações daquela sessão. Revogar o acesso impede novas operações sobre o projeto. O usuário ainda pode consultar e controlar a execução localmente pela CLI.

## Como validar a primeira entrega

Use duas contas, dois projetos autorizados separadamente, duas abas e repositórios descartáveis. A segunda conta não pode inferir projetos, acessar eventos ou enviar ações da primeira. Na primeira conta, inicie uma tarefa, feche o navegador e reconecte por outro dispositivo. Confira o mesmo identificador, a continuidade da execução e o resultado comprovado pela CLI. Repita com perda de conexão, tentativa de início duplicada, revogação e erro de autenticação.

A primeira publicação na internet depende dos testes de acesso, isolamento, recuperação e operação da fase 4. A [MEL-03](../../docs/detalhes-das-melhorias.md#mel-03) mantém os requisitos funcionais complementares.
