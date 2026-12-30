# Constituição do EvoHarness Web

Esta constituição rege a interface web, o backend único e sua integração local com a CLI.
A [entrega 004](../../specs/004-evoharness-web/spec.md) descreve o produto e os critérios de aprovação.
A CLI, o núcleo e os adaptadores continuam sob as regras do [AGENTS.md](../../AGENTS.md).

## Princípios fundamentais

### I. EvoHarness independente e agnóstico

A Web é uma interface complementar. A CLI e a Skill devem continuar instaláveis e utilizáveis
por conta própria. A aplicação deve aceitar projetos de qualquer tecnologia, agente ou fonte de tarefas
suportados pelo EvoHarness, preservando o uso do runner nativo de cada projeto.

O EvoHarness é responsável por inicializar o projeto, executar tarefas, validar aceites,
registrar decisões de aprendizado e atualizar a fonte das tarefas. Com `--speckit`, somente o
EvoHarness marca a tarefa aprovada no `tasks.md` selecionado. Operações da aplicação devem preservar
documentos e alterações locais em `specs/`, `.specs/` e `.specify/`.

### II. Integração por contratos verificáveis

A aplicação deve oferecer opções cuja compatibilidade com a CLI instalada possa verificar, validar
parâmetros e encaminhar as operações pelos contratos do EvoHarness. Valores de opções incompatíveis
devem ser preservados no perfil como inativos e excluídos da invocação. No modo Skill, a execução de
tarefas pela CLI deve ficar indisponível, com indicação explícita na interface.

Cada estado, progresso, resultado de aceite e notificação deve ser sustentado por evidência
verificável da CLI ou da Skill. Dados ausentes ou impossíveis de verificar devem aparecer como
indisponíveis. A conclusão de uma tarefa exige evidência da origem correspondente.

### III. Execução por máquina e continuidade

A primeira entrega admite uma execução ativa por máquina entre os projetos cadastrados.
O backend deve verificar a ocupação da máquina antes de iniciar uma rodada. Ações simultâneas
em duas abas e reenvios do mesmo pedido devem produzir no máximo uma execução. A confirmação
de início deve corresponder à prévia validada. Uma alteração de parâmetros exige nova revisão.

Fechar a aba, sair da conta ou perder a conexão mantém a execução local. A parada exige
confirmação explícita e deve respeitar os pontos seguros do EvoHarness. Só a CLI confirma
o resultado da parada e determina se a execução pode ser retomada.

Sem conexão, a Web deve mostrar o horário da última evidência e bloquear novos comandos.
Ao reconectar, o backend deve consultar a CLI antes de liberar ações. Se o estado permanecer
inconclusivo, a Web deve indicar a indisponibilidade e impedir um início concorrente.
Pedidos vencidos ou enviados antes da desconexão não podem disparar uma nova execução.

### IV. Dados locais, preservação e consentimento

As preferências da Web devem ficar no servidor, fora dos repositórios, com exportação versionada.
A configuração de cada projeto continua no YAML administrado pela CLI. O perfil local deve partir dos valores globais na primeira ativação.
Depois disso, os perfis devem preservar seus próprios valores, inclusive ao alternar o perfil
ativo. Opções novas devem receber seus padrões sem sobrescrever valores existentes.

Toda migração deve criar uma cópia de segurança antes de alterar os dados e validar o resultado
antes de usá-lo. Em caso de erro, o backend deve preservar o arquivo problemático, sinalizar a falha
e permitir a recuperação a partir de uma cópia válida.

A interface deve informar que os arquivos YAML e seus backups podem conter segredos em texto
plano. As prévias, os logs, as notificações e os diagnósticos devem ocultar esses valores.

A exportação pela Web deve excluir segredos. O serviço recebe apenas dados necessários à
operação autorizada. Credenciais locais, arquivos de configuração brutos e conteúdo dos
repositórios permanecem na máquina do servidor.

Correções de configuração, remoções de dados e decisões de aprendizado exigem ação explícita do
usuário. A confirmação deve corresponder ao escopo apresentado. Correções aplicadas devem ser
validadas e a remoção deve se restringir aos dados próprios da aplicação abrangidos pela confirmação.

### V. Auditoria e aprendizado rastreáveis

A aplicação deve permitir auditar o histórico, consultar os registros que sustentam os achados, revisar
propostas, mantê-las pendentes, aprovar ou desativar orientações e acompanhar sua aplicação.
Deve distinguir sinais observados, propostas pendentes e orientações aprovadas ou desativadas.
A revisão deve identificar o conteúdo proposto, as etapas de aplicação e as rodadas de origem.

O EvoHarness detecta sinais, registra as decisões e aplica orientações aprovadas explicitamente
apenas nas etapas pertinentes, preservando a independência dos aceites. A aplicação deve confirmar cada
decisão pelo estado registrado e vincular a aplicação às tentativas correspondentes. Comparações
antes e depois devem usar rodadas equivalentes, indicar a base da comparação e informar quando
faltarem dados comparáveis. Recursos de auditoria e métricas devem refletir as capacidades
verificadas da integração, inclusive à medida que MEL-01 e MEL-02 evoluírem.

Cada ação remota aceita ou recusada deve gerar um registro de auditoria com ator, horário,
recurso, ação e resultado. O registro deve excluir credenciais e comandos brutos.

### VI. Validação da entrega remota

A primeira entrega deve oferecer português do Brasil por padrão e inglês como opção.
O plano deve identificar os navegadores e sistemas das máquinas do servidor que serão validados.
A aprovação exige evidência dos contratos da CLI e dos fluxos críticos em dois navegadores,
duas contas com projetos distintos, projetos de tecnologias diferentes e agentes diferentes.

Os testes devem cobrir sucesso e falha no cadastro, na confirmação de alterações, na proteção
de segredos, na parada e na reconexão por outro dispositivo. Cada migração deve demonstrar
que preserva os valores anteriores e permite recuperar o YAML. Antes da publicação na internet,
a equipe deve validar o isolamento entre contas, a revogação durante o acompanhamento,
a prevenção de operações duplicadas e a recuperação do serviço em ambiente de teste.
Acesso indevido ou execução duplicada impede a publicação.

### VII. Autenticação e autorização remota

O acesso remoto público exige HTTPS. O operador pode habilitar HTTP dentro de uma VPN em um IPv4 privado específico com restrição de origem e rede. O modo de desenvolvimento com HTTP fica restrito a localhost
em 127.0.0.1. Todo acesso a recursos privados exige sessão autenticada. O serviço deve
verificar a autorização por conta, máquina, projeto e ação em cada pedido e assinatura de
eventos. Na primeira entrega, cada conta acessa somente os próprios recursos. Uma sessão
expirada ou revogada deve perder o acesso, inclusive aos fluxos de eventos já abertos.

Um único backend serve os arquivos da interface e a API na mesma origem. O operador deve
autorizar e revogar os projetos de cada conta localmente. Cada operação deve verificar o
acesso atual ao projeto, inclusive durante o acompanhamento de uma execução.

O usuário autoriza os diretórios na máquina. O backend deve rejeitar caminhos e links que
escapem das raízes permitidas. A Web só pode selecionar projetos e operações autorizados.
A API não deve oferecer terminal, comandos arbitrários ou edição remota de comandos executáveis.

## Decisões técnicas

O navegador acessa o serviço web. O backend local usa os contratos versionados
da CLI. Git, agentes de IA e testes executam na máquina do servidor. O planejamento deve
justificar as tecnologias da interface, do backend e da autenticação.
A escolha deve preservar a independência da CLI e permitir validar os princípios acima.

## Revisão e critérios de aceite

Toda revisão deve vincular os princípios aplicáveis a critérios de aceite e às respectivas
evidências de verificação. Cada critério explícito deve ter origem e resultado próprios.
Um critério inconclusivo exige verificação específica antes da aprovação.

Para correções, reutilize um teste funcional que reproduza a falha. Quando faltar cobertura,
crie o teste antes da correção, observe a falha esperada e execute-o novamente como regressão.
Quando a falha for de ambiente, diagnostique o ambiente antes de avaliar o aceite.

## Governança

Esta constituição orienta as especificações, os planos, a implementação e as revisões da Web,
em conjunto com o `AGENTS.md` do EvoHarness. Alterações no próprio EvoHarness devem passar por
revisão e testes. Quando afetarem comandos, opções ou comportamento, devem incluir a revisão
do README, dos exemplos, do guia aplicável, dos documentos e dos diagramas afetados.
A versão do pacote no `pyproject.toml` deve seguir o `AGENTS.md`. Após a validação, a instalação
local deve ser atualizada e o comando instalado deve ser verificado. Tags e releases exigem
solicitação explícita do usuário.

Alterações à constituição exigem proposta documentada, justificativa, análise de impacto sobre
especificações, planos, testes e documentação e aprovação explícita do responsável pelo projeto.
A proposta deve indicar a transição necessária quando mudar obrigações existentes. A revisão deve
verificar a conformidade com o `AGENTS.md` e registrar a versão e a data da emenda.

A constituição usa versionamento `MAJOR.MINOR.PATCH`. Incremente `MAJOR` para mudanças
incompatíveis nas obrigações, `MINOR` para novos princípios ou ampliação material das regras
e `PATCH` para esclarecimentos que preservem as obrigações.

### Emenda 2.0.0 · 2026-12-05

O responsável pelo projeto limitou a primeira versão a Windows e Linux. A mudança
ajusta a matriz obrigatória às plataformas priorizadas e deixa o macOS como expansão
opcional. A transição atualiza especificação, plano, contratos, guia e portão de
aceite. Os runners e as evidências existentes de Windows e Linux continuam aplicáveis.
A governança do núcleo permanece regida pelo AGENTS.md.

### Emenda 3.0.0 · 2026-12-07

O responsável pelo projeto priorizou Windows na primeira versão do Desktop e
adiou a continuidade do suporte ao Linux para a mesma entrega do macOS. A
alteração redefine a matriz obrigatória de aceite e se aplica aos próximos
aceites da primeira versão. Especificações, planos e tarefas elaborados ou
revisados para esses aceites devem declarar a matriz correspondente. Os
resultados já registrados continuam vinculados à matriz usada na sua aprovação,
incluindo os testes Linux da entrega 002.

### Emenda 4.0.0 · 2026-12-29

O responsável pelo projeto escolheu uma aplicação web com autenticação e acesso pela internet
em substituição ao aplicativo Desktop. A mudança exige autorização remota e continuidade
independente do navegador. O backend único serve a interface e a API e chama a CLI no mesmo host. A entrega 004 passa a orientar os planos e os novos aceites.
Os requisitos de Tauri, Rust, bandeja e instalador nativo ficam restritos ao histórico das
entregas 001 e 002. Os resultados anteriores conservam sua validade para o protótipo.
A interface visual continua fora dos critérios de liberação da CLI 1.0.

**Versão** 4.1.0 | **Ratificação** 2026-12-05 | **Última alteração** 2026-12-30
