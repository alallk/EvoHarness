# Constituição do EvoHarness Desktop

## Princípios fundamentais

### I. EvoHarness independente e agnóstico

O Desktop é uma ferramenta complementar. A CLI e a Skill devem continuar instaláveis e utilizáveis
por conta própria. O app deve aceitar projetos de qualquer tecnologia, agente ou fonte de tarefas
suportados pelo EvoHarness, preservando o uso do runner nativo de cada projeto.

O EvoHarness é responsável por inicializar o projeto, executar tarefas, validar aceites,
registrar decisões de aprendizado e atualizar a fonte das tarefas. Com `--speckit`, somente o
EvoHarness marca a tarefa aprovada no `tasks.md` selecionado. Operações do app devem preservar
documentos e alterações locais em `specs/`, `.specs/` e `.specify/`.

### II. Integração por contratos verificáveis

O app deve oferecer opções cuja compatibilidade com a CLI instalada possa verificar, validar
parâmetros e encaminhar as operações pelos contratos do EvoHarness. Valores de opções incompatíveis
devem ser preservados no perfil como inativos e excluídos da invocação. No modo Skill, a execução de
tarefas pela CLI deve ficar indisponível, com indicação explícita na interface.

Cada estado, progresso, resultado de aceite e notificação deve ser sustentado por evidência
verificável da CLI ou da Skill. Dados ausentes ou impossíveis de verificar devem aparecer como
indisponíveis. A conclusão de uma tarefa exige evidência da origem correspondente.

### III. Execução segura e continuidade

A primeira versão deve admitir uma execução ativa por vez entre todos os projetos cadastrados.
Enquanto houver uma execução ativa, o app deve impedir o início de outra. A parada deve respeitar
os pontos seguros do EvoHarness. O app deve aguardar o resultado verificável da solicitação e
delegar ao EvoHarness a retomada do ponto de trabalho.

Se o usuário encerrar o app e optar por deixar a execução rodando, o app deve verificar o estado
disponível ao reabrir antes de retomar o acompanhamento. Se a verificação for inconclusiva, deve
exibir a indisponibilidade do estado.

### IV. Dados locais, preservação e consentimento

Os dados próprios do app devem permanecer em armazenamento local fora dos repositórios, em YAML
com versão de esquema. O perfil local deve partir dos valores globais na primeira ativação.
Depois disso, os perfis devem preservar seus próprios valores, inclusive ao alternar o perfil
ativo. Opções novas devem receber seus padrões sem sobrescrever valores existentes.

Toda migração deve criar uma cópia de segurança antes de alterar os dados e validar o resultado
antes de usá-lo. Em caso de erro, o app deve preservar o arquivo problemático, sinalizar a falha
e permitir a recuperação a partir de uma cópia válida.

A interface deve informar que os arquivos YAML e seus backups podem conter segredos em texto
plano. As prévias, os logs, as notificações e os diagnósticos devem ocultar esses valores.
Exportações devem omitir segredos por padrão. Incluí-los exige confirmação explícita.

Correções de configuração, remoções de dados e decisões de aprendizado exigem ação explícita do
usuário. A confirmação deve corresponder ao escopo apresentado. Correções aplicadas devem ser
validadas e a remoção deve se restringir aos dados próprios do app abrangidos pela confirmação.

### V. Auditoria e aprendizado rastreáveis

O app deve permitir auditar o histórico, consultar os registros que sustentam os achados, revisar
propostas, mantê-las pendentes, aprovar ou desativar orientações e acompanhar sua aplicação.
Deve distinguir sinais observados, propostas pendentes e orientações aprovadas ou desativadas.
A revisão deve identificar o conteúdo proposto, as etapas de aplicação e as rodadas de origem.

O EvoHarness detecta sinais, registra as decisões e aplica orientações aprovadas explicitamente
apenas nas etapas pertinentes, preservando a independência dos aceites. O app deve confirmar cada
decisão pelo estado registrado e vincular a aplicação às tentativas correspondentes. Comparações
antes e depois devem usar rodadas equivalentes, indicar a base da comparação e informar quando
faltarem dados comparáveis. Recursos de auditoria e métricas devem refletir as capacidades
verificadas da integração, inclusive à medida que MEL-01 e MEL-02 evoluírem.

### VI. Qualidade multiplataforma

A primeira versão do EvoHarness Desktop tem Windows como plataforma obrigatória.
Valide no Windows as integrações nativas previstas no plano para aprovar a primeira
versão. O idioma padrão é português do Brasil, com opção de inglês.

A continuidade do suporte ao Linux e a implementação do suporte ao macOS ficam
para uma mesma entrega futura. Essa entrega deve definir o escopo e validar
nativamente os contratos e fluxos críticos em cada sistema antes de aprovar o
suporte. A evidência Linux já coletada serve de referência para a retomada.

A aprovação da primeira versão e de mudanças que afetem esses fluxos exige testes dos contratos
com a CLI e dos fluxos críticos. A cobertura deve incluir parada segura, recuperação após
reabertura, migração e recuperação de YAML, proteção de segredos e confirmação de alterações,
com casos de sucesso e falha.

## Decisões técnicas

O aplicativo desktop deve usar Tauri 2 e Rust. A escolha da biblioteca de interface, do protocolo
interno e do empacotamento cabe ao planejamento. A especificação e o plano devem detalhar telas,
configuração, retenção e distribuição conforme os requisitos do produto e os contratos
verificados do EvoHarness.

## Revisão e critérios de aceite

Toda revisão deve vincular os princípios aplicáveis a critérios de aceite e às respectivas
evidências de verificação. Cada critério explícito deve ter origem e resultado próprios.
Um critério inconclusivo exige verificação específica antes da aprovação.

Para correções, reutilize um teste funcional que reproduza a falha. Quando faltar cobertura,
crie o teste antes da correção, observe a falha esperada e execute-o novamente como regressão.
Quando a falha for de ambiente, diagnostique o ambiente antes de avaliar o aceite.

## Governança

Esta constituição orienta as especificações, os planos, a implementação e as revisões do Desktop,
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

**Versão** 3.0.0 | **Ratificação** 2026-12-05 | **Última alteração** 2026-12-07
