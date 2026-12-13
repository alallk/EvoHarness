# Contrato Tauri IPC

Use comandos Tauri `invoke` assíncronos para operações nativas e eventos para avisos de
mudança. Declare DTOs Rust com Serde e gere tipos TypeScript com verificação de divergência
em teste. Use `camelCase` no JSON IPC e `snake_case` no YAML. Exponha comandos explícitos à
janela principal local com permissões declaradas. Chamadas de processo e arquivos ficam em
Rust. O frontend não recebe acesso genérico a shell ou sistema de arquivos.

| Comando | Entrada | Saída |
| --- | --- | --- |
| `get_app_state` | Sem entrada | Idioma, retenção, estado do armazenamento, contagem válida de cadastros e ação inicial |
| `save_settings` | Idioma, políticas, caminho opcional da CLI, revisão esperada | Configurações e revisão atualizadas |
| `list_projects` | Sem entrada | Projetos com ID, modo, caminho, acessibilidade e estado de execução verificado ou indisponível |
| `validate_project_path` | Caminho, finalidade cadastro ou mudança e ID quando aplicável | Validação tipada e descrição pública do vínculo verificado |
| `inspect_cli` | Caminho candidato opcional | Identidade, versão, capacidade de inicialização, classificação e opções de instalação disponíveis |
| `inspect_skill` | ID do projeto | Detecção da Skill e evidência sanitizada por execução, com estado atual distinto do último resultado |
| `install_cli` | ID do método automático ofertado | Resultado sanitizado e nova inspeção da CLI |
| `register_project` | Nome, modo, caminho | Cadastro após revalidar caminho e executar a inicialização aplicável |
| `update_project` | ID, mudança tipada de modo ou caminho, revisão esperada | Cadastro atualizado com o mesmo ID |
| `get_profile` | Escopo global ou ID do projeto | Revisão, valores públicos, indicadores de presença de segredos e opções inativas |
| `set_profile_scope` | ID, escopo desejado, revisão esperada | Escopo efetivo e perfil sanitizado |
| `save_profile` | Escopo, revisão e alterações tipadas | Perfil sanitizado e revisão. Para segredo use manter, substituir ou limpar |
| `preview_profile_import` | Arquivo escolhido, escopo de destino | Diferenças sanitizadas, campos incompatíveis e ID da proposta |
| `preview_profile_export` | Escopo e destino escolhidos, opção de incluir segredos | Versão, aviso de risco aplicável e ID da proposta |
| `preview_project_removal` | ID do projeto | Nome, categorias afetadas e ID da proposta |
| `list_recovery_options` | ID do problema de armazenamento | Backups válidos selecionáveis, com data e tipo |
| `preview_restore` | ID do problema e do backup escolhido | Escopo e ID da proposta validada |
| `confirm_operation` | ID da proposta | Resultado confirmado de importação, exportação, remoção ou restauração |
| `resume_project_removal` | ID em remoção pendente | Resultado e categorias ainda pendentes |

Resultado esperado por ausência de capacidade é estado tipado. Erros retornam
`{ code, messageKey, field?, retryable }`, com códigos estáveis para caminho inválido,
conflito de revisão, CLI inutilizável, documento inválido, versão futura e falha parcial.
A UI traduz as chaves. Exclua mensagens brutas de processo, conteúdo YAML, valores secretos
e argumentos sensíveis de erros e eventos. Segredos só entram no IPC para edição deliberada
por campo e nunca retornam em respostas. Prévia de diferença indica se o segredo muda sem
mostrar seu valor.

Propostas ficam no backend, identificadas por ID opaco e vinculadas à ação, ao destino,
à revisão ou conteúdo verificado e às escolhas apresentadas. Consuma o ID uma vez e
invalide após expiração, mudança de escopo ou revisão. Revalide antes da gravação. Fechar a
prévia ou cancelar jamais confirma. Habilitar exportação com segredos exige um aviso
distinto e confirmação explícita. Se o destino mudar ou já existir, a confirmação deve
cobrir a substituição desse arquivo. Em importação, vincule a proposta ao conteúdo lido
e validado para evitar trocar o arquivo entre a revisão e a aplicação.

Emita `desktop://state-changed` somente para a janela principal com
`{ kind, projectId?, revision }` após persistir uma alteração, inclusive estados de
remoção pendente. Valide o payload no listener TypeScript. O evento solicita nova consulta
via `invoke`; a resposta da consulta é a fonte de estado. Consulte ao abrir ou voltar
à listagem para recuperar revisões perdidas.
