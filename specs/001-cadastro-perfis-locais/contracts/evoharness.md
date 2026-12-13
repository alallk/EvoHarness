# Contrato externo do EvoHarness

## CLI

1. Descubra candidatos pelo caminho explícito ou pelo PATH disponível ao processo desktop.
   Resolva um executável com as convenções do SO e execute pelo caminho resolvido, com
   argumentos separados, tempo limite e captura limitada de saída. Evite shell e expansão
   de texto do usuário. Permita indicar manualmente a CLI quando a sessão gráfica tiver um
   PATH diferente do terminal.
2. A CLI 0.4.0 expõe `evoharness capabilities --json` como consulta somente leitura.
   A resposta contém `contract_version: 1`, `product: "evoharness"`, `version` semântica
   e uma lista de capacidades versionadas. `init-repo:1` identifica o contrato de
   inicialização. Valide o contrato antes de declarar a versão compatível.
   `.harness/version.json` registra a instalação que atuou no projeto. Ajuda textual
   e metadados desacoplados do binário são insuficientes para validar a versão atual.
3. Classifique como ausente se nenhum candidato for encontrado, erro de invocação para
   permissão, falha de processo ou timeout, incompatível se produto, formato, versão ou
   capacidade não forem aceitos e utilizável somente com todos os dados reconhecidos.
   `.harness/version.json` descreve uma instalação que atuou no projeto e não identifica
   o candidato atual. Ajuda textual por si só não comprova a versão.
4. Em modo CLI, valide o repositório e invoque `evoharness init --repo <caminho-absoluto>`
   mediante a ação do assistente. Opções adicionais precisam de contrato próprio e valores
   compatíveis. Preserve configuração existente e exclua `--force`. Confirme saída bem-sucedida
   e os artefatos esperados de inicialização do contrato, inclusive a regra Git aplicável,
   antes de concluir o cadastro. Uma tentativa repetida deve preservar a configuração
   existente. Nenhum comando de execução de tarefas é exposto nesta entrega.
5. Ofereça instruções manuais em Windows e Linux para instalar a partir de um checkout ou
   artefato aprovado que inclua o contrato, com Python e Git conforme o guia do núcleo.
   Para instalação automática, ofereça somente o método validado para o SO e a arquitetura,
   a partir de fonte explícita e aprovada. O catálogo inicial fica vazio até haver evidência
   do método por plataforma. Não assuma publicação em índice. Após instalação externa ou
   assistida, repita a mesma inspeção no contexto do Desktop.

## Skill

O Desktop não inicia a CLI para inspecionar ou operar um projeto em modo Skill.
O inspetor aceita somente fontes em leitura com contrato reconhecido. Valide a origem,
o vínculo com o projeto, o ID da execução e o estado explícito. Para estado atual,
exija prova de vigência segundo o contrato da fonte. Falta de campo, divergência não
resolvida, fonte ilegível ou dado antigo resultam em indisponibilidade. Resultado terminal
verificado fica vinculado à execução histórica correspondente. Identificar a instalação
da Skill é uma observação distinta de verificar a atividade.

O guia Markdown da Skill e os snapshots `.harness/run_log.json` e `.harness/runs/` atuais
não comprovam origem Skill nem vigência. Um arquivo `.harness/run.lock` presente também
não comprova atividade. Nesta entrega, sem fonte adicional reconhecida, mostre estado
atual indisponível e cubra o ramo positivo com fonte contratual de teste. Documente
essa limitação na interface e mantenha o cadastro e as instruções de configuração
disponíveis.

### Fonte de evidência 1

O leitor reconhece `.harness/desktop-skill-state.json` local ao repositório. O objeto
contém `contract_version: 1`, `source: "evoharness-skill"`, identidade nativa do
diretório Git em `repository: { volume, file }`, `run_id`, `state` e `observed_at`
em RFC 3339. O estado `running` exige `valid_until` posterior à consulta, com
janela máxima de cinco minutos desde a observação. `completed`, `failed` e
`interrupted` são resultados históricos. O guia atual não gera essa fonte.
