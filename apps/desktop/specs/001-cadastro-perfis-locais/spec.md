# Especificação funcional da primeira entrega do EvoHarness Desktop

**Branch** `feat/app-visual`  
**Criada em** 2026-12-05  
**Status** Rascunho  
**Escopo** Cadastro e recuperação de projetos, modos CLI e Skill e persistência local de dados e perfis.

## Esclarecimentos

### Sessão 2026-12-05

- **YAML local** — Os documentos têm escopo global ou pertencem a um cadastro identificado de
  forma estável, inclusive após mudança de caminho. Cada documento tem versão de esquema própria,
  inicialmente 1, independente da versão do aplicativo.
- **Estado da Skill** — O app exige um registro reconhecido da Skill ou do EvoHarness que
  associe explicitamente o estado à execução e ao projeto. Sem confirmação atual de atividade,
  apresenta estado atual indisponível.
- **CLI em Windows e Linux** — O assistente verifica identidade, versão e suporte à inicialização
  no executável que consegue invocar. A instalação manual está disponível em Windows e Linux.
  A automática depende de um método validado para a plataforma e da escolha do usuário.
- **Remoção** — A confirmação abrange exclusivamente os dados próprios do app vinculados ao
  identificador do cadastro, inclusive cópias de segurança e arquivos de recuperação.

## Cenários de uso e testes

### História 1 · Configurar o primeiro projeto (P1)

Como usuário que abre o Desktop pela primeira vez, quero cadastrar um projeto e escolher
como uso o EvoHarness para acessar a configuração adequada ao meu ambiente.

**Prioridade** O cadastro permite usar os demais fluxos da entrega.

**Teste independente** Abrir o app com armazenamento vazio e usar projetos de teste nos dois
modos, variando a disponibilidade da CLI e a verificabilidade da Skill.

**Cenários de aceite**

1. **A01** Dado que há zero projetos, ao abrir o app, o assistente solicita o caminho e o modo.
   Com caminho válido e CLI utilizável, a CLI inicializa os arquivos do EvoHarness e a regra de
   exclusão do Git quando necessário. Após confirmar o resultado, o app cadastra e abre o projeto.
2. **A02** Se o caminho for inválido ou inacessível, ou se a inicialização falhar, o app explica
   o erro, permite corrigir ou cancelar e mantém o projeto fora dos cadastros concluídos.
3. **A03** Se a CLI estiver ausente ou inutilizável no modo CLI, o app oferece orientação manual
   e, quando suportada, instalação automática mediante escolha do usuário. O assistente só
   prossegue após verificar uma instalação utilizável. Em Windows e Linux, o teste
   distingue CLI compatível, ausente, não executável e incompatível. Em uma plataforma com
   instalação automática validada, concluir o instalador sem detectar uma CLI utilizável mantém
   o fluxo de instalação aberto. Se a instalação falhar ou for cancelada, o usuário pode tentar
   novamente ou seguir as instruções manuais. Sem método automático validado, oferece o manual.
4. **A04** No modo Skill, o projeto pode ser cadastrado e configurado mesmo se a Skill for
   impossível de verificar. O app mostra aviso persistente, oferece instruções de configuração
   nesse caso e mantém indisponível a execução de tarefas pela CLI. Ao reabrir o projeto, o
   modo selecionado e o aviso persistem.
5. **A05** Para um projeto em modo Skill, uma execução sustentada por evidência aparece com o
   estado verificado. Um resultado terminal verificável aparece no histórico da execução a que
   pertence. Arquivo de configuração presente, registro de outra execução, fonte inacessível
   ou registros conflitantes sem resolução pelo contrato resultam em estado atual indisponível.
   Um registro de início sem confirmação atual também resulta em estado atual indisponível.
   Alterar o perfil ativo preserva o modo, que pode ser alterado separadamente.

### História 2 · Usar perfis e preservar dados locais (P1)

Como usuário com projetos que compartilham configurações, quero reutilizar valores globais
e manter ajustes locais independentes, inclusive após reabertura ou atualização do app.

**Prioridade** A persistência e a recuperação protegem os dados dos outros fluxos.

**Teste independente** Usar dois projetos cadastrados e arquivos de teste de versões
diferentes, com cópias válidas, inválidas e ausentes.

**Cenários de aceite**

1. **A06** Projetos novos usam o perfil global. Ao ativar pela primeira vez o perfil local de
   um projeto, o app copia os valores globais vigentes. Mudanças posteriores em qualquer perfil
   ficam restritas ao seu escopo. Após alternar para global, reabrir o app e voltar ao perfil
   local, os valores locais anteriores reaparecem. A interface identifica o perfil em uso.
2. **A07** Após cadastrar e configurar projetos, todos os arquivos próprios do app estão
   fora dos repositórios em YAML com versão de esquema em cada documento. Após mover um projeto,
   seus documentos continuam associados ao mesmo identificador de cadastro. Em outra máquina,
   esses dados só aparecem se forem transferidos explicitamente.
3. **A08** Ao abrir um YAML de versão anterior suportada, o app cria backup antes da migração
   e valida o resultado antes de usá-lo. Os valores existentes permanecem e somente campos
   novos recebem os padrões definidos.
4. **A09** Se a gravação do backup falhar, a migração é interrompida e o original permanece
   intacto. Se o YAML estiver inválido ou o resultado migrado falhar na validação, o app
   preserva o arquivo problemático, explica o erro e oferece restauração de cópia válida.
   Ao confirmar a recuperação, usa o conteúdo validado. Sem cópia válida, informa a
   indisponibilidade dos dados afetados. Um documento de versão futura não suportada é
   preservado intacto e sinalizado como incompatível, sem conversão nem substituição automática.
5. **A10** Antes de gravar mudanças em uma configuração existente, o app cria uma cópia de
   segurança. Com a política padrão, ao aplicar a retenção a 11 cópias e a registros com 89 e
   91 dias, mantém as 10 cópias mais recentes e o registro de 89 dias. Alterar os limites muda
   a seleção. Desativar uma política impede a exclusão automática dos dados correspondentes.

### História 3 · Reabrir, localizar e remover projetos (P1)

Como usuário que alterna entre projetos ou move um repositório, quero recuperar o acesso
sem perder configurações e remover cadastros que já não uso.

**Prioridade** Caminhos mudam durante o uso normal e a remoção precisa proteger os repositórios.

**Teste independente** Abrir o app com um e depois vários cadastros, mover um projeto,
simular caminhos inacessíveis e testar o cancelamento e a confirmação da remoção.

**Cenários de aceite**

1. **A11** Com um cadastro acessível, o app abre o projeto automaticamente. Com vários, lista
   nome, modo, caminho, acessibilidade e estado de execução disponível. Ao exibir novamente a
   lista após um caminho se tornar inacessível, atualiza a indicação e mantém o cadastro.
   Se houver evidência de execução ativa, identifica o projeto correspondente. Quando a
   execução não puder ser verificada, indica estado indisponível.
2. **A12** Ao tentar abrir um projeto inacessível, inclusive se for o único, o usuário pode
   indicar outro caminho, remover o cadastro ou cancelar. Um novo caminho validado como
   correspondente ao projeto atualiza o cadastro existente, preservando perfil, histórico e
   backups. Caminho inválido, inacessível, de outro projeto ou sem correspondência verificável
   é rejeitado e o vínculo anterior é preservado.
3. **A13** Ao solicitar remoção, o usuário vê quais dados serão apagados. Cancelar preserva
   todos os dados. Confirmar remove apenas o cadastro, o perfil local, o histórico, os backups
   e os demais dados próprios enumerados em RF-08. O teste inclui um caminho inacessível,
   uma exportação salva pelo usuário e um backup compartilhado com outro cadastro. O projeto
   pode ser removido mesmo com o caminho inacessível. A exportação, os arquivos do projeto,
   os registros gerenciados pela CLI ou Skill e os dados de outros cadastros no backup são
   preservados. Uma falha parcial informa as categorias ainda pendentes e permite nova tentativa.
4. **A14** Com um projeto aberto, o usuário pode cadastrar outro projeto válido sem fechar o app.

### História 4 · Transferir perfis com controle sobre segredos (P2)

Como usuário que leva configurações a outra máquina, quero revisar o que vou substituir
e decidir explicitamente quando compartilhar credenciais.

**Prioridade** A transferência reutiliza dados locais e exige consentimento para expor segredos
ou substituir configurações.

**Teste independente** Exportar perfis global e local contendo valores secretos de teste e
importar arquivos válidos, inválidos e com opções incompatíveis.

**Cenários de aceite**

1. **A15** Ao exportar um perfil global ou local, o arquivo identifica a versão do esquema e
   omite os segredos por padrão. Incluir segredos requer confirmação do aviso sobre texto plano.
   Cancelar a confirmação impede a gravação de uma exportação com segredos.
2. **A16** Ao importar um YAML válido, o usuário escolhe o perfil global ou um projeto
   cadastrado. Se o destino já tem perfil, o app apresenta diferenças com valores secretos
   ocultos, cria backup antes de gravar e só substitui após confirmação explícita.
   Cancelar ou importar arquivo inválido preserva o perfil de destino.
3. **A17** Opções importadas incompatíveis com a CLI instalada são preservadas, sinalizadas
   como inativas e excluídas das operações encaminhadas à CLI. Se a compatibilidade estiver
   indisponível, nenhuma opção sem verificação é encaminhada.
4. **A18** Ao usar ou transferir perfis com segredos, a interface informa que YAML e backups
   podem conter valores legíveis. Um segredo de teste aparece somente nos arquivos locais
   que o armazenam e na exportação explicitamente autorizada. Prévias, telas comuns, logs,
   notificações e diagnósticos ocultam o valor, inclusive em erros de validação.

### Casos-limite

- Dados de cadastro indisponíveis por corrupção devem entrar no fluxo de recuperação. A
  abertura do assistente pressupõe que o app verificou a existência de zero cadastros.
- Se a CLI estiver presente e utilizável, o assistente pula a instalação. Se a CLI não
  confirmar a inicialização, o app só informa sucesso após obter evidência suficiente.
- Uma falha na exclusão ou na gravação deve ser apresentada como tal. A ação só é marcada
  como concluída quando o resultado correspondente puder ser verificado.

## Requisitos

### Requisitos funcionais

| ID | Obrigação | Origem | Aceite |
| --- | --- | --- | --- |
| RF-01 | Abrir o assistente com zero cadastros, validar o caminho selecionado e cadastrar e abrir o primeiro projeto após a configuração aplicável. | MEL-03.1 | A01, A02 |
| RF-02 | Delegar à CLI a inicialização dos arquivos internos do EvoHarness e da regra de exclusão do Git quando necessária no modo CLI. Preservar documentos e alterações locais em `specs/`, `.specs/` e `.specify/`. | MEL-03.1, princípio I, AGENTS.md | A01, A02, A19 |
| RF-03 | Em Windows e Linux, procurar a CLI no ambiente disponível ao app e permitir indicar o executável quando a descoberta falhar. Considerar a CLI utilizável somente se o executável responder a uma verificação sem alterações com identidade e versão reconhecidas e suporte verificável à inicialização requerida. Distinguir ausência, falha de invocação e incompatibilidade. Oferecer instruções manuais por plataforma e opção automática somente com método validado para o sistema e a arquitetura e após escolha explícita. Repetir a verificação após qualquer instalação. | MEL-03.1, requisitos detalhados §§5 e 19, princípios II e VI | A03, A20 |
| RF-04 | Persistir e permitir alterar o modo CLI ou Skill por projeto, independentemente do escopo de perfil. No modo Skill, manter aviso persistente, bloquear a execução de tarefas pela CLI e permitir configurar o projeto mesmo sem verificar a Skill. | MEL-03.1, princípio II | A04, A05 |
| RF-05 | Apresentar estados de execução apenas quando verificáveis. No modo Skill, a fonte reconhecida pelo contrato deve permitir verificar origem, vínculo com o projeto, identidade da execução e estado explícito. Para estado atual, a evidência deve confirmar a vigência na consulta. Um registro terminal só sustenta o resultado da execução correspondente. Se qualquer condição faltar, mostrar o estado consultado como indisponível. | MEL-03.1, MEL-03.2, requisitos detalhados §§4.2 e 19, princípio II | A05, A11 |
| RF-06 | Abrir diretamente um projeto único acessível, listar vários projetos com verificação de acessibilidade a cada exibição e permitir cadastro adicional com o app aberto. | MEL-03.2 | A11, A14 |
| RF-07 | Atualizar o caminho de um projeto movido somente após validar sua correspondência, preservando a identidade do cadastro e os dados associados. | MEL-03.2 | A12 |
| RF-08 | Identificar o projeto e listar as categorias antes de pedir confirmação explícita. Remover o cadastro e os dados próprios do app vinculados ao seu identificador, incluindo perfil local ativo ou inativo, histórico, eventos, notificações, caches, índices, cópias de segurança e arquivos de recuperação, quando existirem. Em dados compartilhados, remover somente os registros desse cadastro, inclusive nas cópias locais. Preservar arquivos dos repositórios, dados gerenciados pelo EvoHarness, dados globais, dados de outros projetos e exportações gravadas pelo usuário. Informar falhas parciais e permitir concluir a remoção pendente. | MEL-03.2, requisitos detalhados §6.4, princípio IV | A13 |
| RF-09 | Persistir dados próprios do app em YAML fora dos repositórios, sem sincronização automática. Distinguir configurações, perfil global e catálogo de projetos dos registros vinculados a um projeto. Cada documento, inclusive de perfil exportado, declara seu tipo e sua versão de esquema. O vínculo de projeto usa o identificador estável do cadastro. | MEL-03.7, requisitos detalhados §§14 e 15, princípio IV | A07, A15 |
| RF-10 | Ativar o perfil global por padrão, copiar seus valores na primeira ativação local, identificar o escopo ativo e preservar valores independentes depois da cópia. | Requisitos detalhados §7, princípio IV | A06 |
| RF-11 | Iniciar cada tipo de documento na versão inteira 1 e incrementar a versão do tipo quando mudar seu esquema de persistência. Permitir consultar a versão, reservando sua alteração ao app. Migrar automaticamente versões antigas suportadas com backup prévio, validação e preservação dos valores. Versão ausente ou inválida segue o fluxo de arquivo inválido. Versão futura desconhecida fica intacta e indisponível para uso até haver suporte ou o usuário escolher restaurar uma cópia válida. | MEL-03.7, requisitos detalhados §14.4, princípio IV | A08, A09 |
| RF-12 | Criar backup antes de salvar configurações existentes e permitir consultar e alterar as políticas de retenção. Adotar 10 backups recentes e 90 dias de histórico como padrões, com exclusão automática desativável para cada política. | MEL-03.7, requisitos detalhados §14.5 | A10 |
| RF-13 | Validar importações e permitir escolher o destino. Exibir diferenças e exigir confirmação explícita para substituir um perfil existente. | MEL-03.7 | A16 |
| RF-14 | Permitir exportar perfis com versão de esquema e excluir segredos por padrão. Exigir confirmação explícita para incluí-los. | MEL-03.7, princípio IV | A15 |
| RF-15 | Avisar que YAML e backups podem conter segredos em texto plano e ocultar seus valores nas prévias, telas comuns, logs, notificações e diagnósticos. | MEL-03.7, princípio IV | A18 |
| RF-16 | Preservar opções incompatíveis armazenadas como inativas e encaminhar somente opções e parâmetros verificados para a CLI instalada. | Requisitos detalhados §§8.4 e 15.2, princípio II | A17 |
| RF-17 | Preservar o uso independente da CLI e da Skill e aceitar projetos de qualquer tecnologia, agente e fonte de tarefas suportados pelo EvoHarness. | Princípio I | A19 |
| RF-18 | Disponibilizar a entrega em Windows e Linux, com português do Brasil por padrão e opção de inglês. | Princípio VI | A20 |

### Entidades principais

- **Projeto cadastrado** · Identidade do cadastro, nome, caminho, modo, escopo de perfil e
  dados próprios associados, incluindo o histórico.
- **Perfil** · Valores globais ou locais a um projeto, incluindo opções inativas e segredos.
- **Arquivo local** · Dados próprios do app e respectiva versão de esquema.
- **Cópia de segurança** · Versão preservada de um conjunto de dados, candidata a recuperação
  após validação.
- **Política de retenção** · Limite de backups e prazo de histórico, com controle independente
  da exclusão automática.
- **Evidência de execução** · Informação verificável que sustenta o estado apresentado para
  um projeto.

## Critérios de sucesso

- **CS-01** Os cinco cenários do primeiro cadastro passam, incluindo CLI ausente, caminho
  inválido e Skill sem verificação.
- **CS-02** Com dois projetos, a mudança de escopo e a reabertura preservam os valores
  independentes. Os testes de persistência, migração e retenção passam nos cenários A06 a A10.
- **CS-03** Os quatro cenários de cadastro e recuperação passam. A troca de caminho mantém
  o cadastro e seus dados, e a remoção confirmada atinge apenas o projeto selecionado.
- **CS-04** Os quatro cenários de transferência passam, sem exposição do segredo de teste
  nas superfícies protegidas e com confirmação registrada no teste da exportação com segredos.
- **CS-05 (A19)** A CLI e a Skill são usadas separadamente com o Desktop fechado. O cadastro e
  a configuração são verificados em pelo menos dois projetos de tecnologias distintas, com
  agentes e fontes de tarefas suportados distintos. A verificação comprova a preservação dos
  documentos e das alterações locais nos três diretórios protegidos e a delegação da
  inicialização à CLI.
- **CS-06 (A20)** Nos dois sistemas, a primeira abertura usa português do Brasil e permite
  selecionar inglês. A aprovação exige resultados dos testes de contrato da CLI e das
  integrações nativas aplicáveis em Windows e Linux, com cobertura dos fluxos críticos
  desta entrega e evidência por cenário.

## Premissas e limites

- O macOS é uma expansão futura opcional, com escopo e aceite próprios quando for priorizado.

- A inicialização do EvoHarness e da regra do Git é uma operação da CLI no modo CLI. No modo
  Skill, o assistente registra o projeto e orienta o usuário a configurar a Skill quando
  necessário. O plano deve identificar as fontes verificáveis da Skill e os métodos de
  instalação da CLI que possam ser validados por plataforma. Se nenhum contrato da Skill
  confirmar atividade atual, o estado fica indisponível. O plano define também os nomes,
  a divisão física e a localização dos arquivos YAML.
- A retenção se aplica aos dados próprios do app. Os limites de exclusão automática são
  aplicados pela política escolhida pelo usuário. O histórico do EvoHarness permanece sob
  controle do EvoHarness.
- A entrega cobre o cadastro, a indicação de atividade e a recuperação de dados. A execução
  guiada de tarefas, parada segura, retomada de execução, bandeja, painel de acompanhamento,
  canais de notificações e ciclo de auditoria pertencem às demais entregas de MEL-03.
  As exigências constitucionais de teste desses fluxos se aplicam quando forem entregues.
- Biblioteca de interface, protocolo interno, layout e empacotamento serão definidos no plano.

## Fontes

- `EvoHarness-App-Requisitos-Detalhados.md`, versão 1.0, §§4–7, 8.4 e 14–16.
- [Backlog do EvoHarness](../../../../docs/backlog-de-melhorias.md), MEL-03.1, MEL-03.2 e MEL-03.7.
- [AGENTS.md](../../../../AGENTS.md).
- [Constituição do EvoHarness Desktop](../../.specify/memory/constitution.md), princípios I, II, IV e VI.
