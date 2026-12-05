# Modelo de dados locais

Use `dirs::config_local_dir()` como base e acrescente `EvoHarness/Desktop`. A raiz típica é
`%LOCALAPPDATA%` no Windows, `$XDG_CONFIG_HOME` ou `~/.config` no Linux e
`~/Library/Application Support` no macOS. Se a raiz do SO estiver indisponível,
falhe com diagnóstico. Valide caminhos resolvidos e rejeite sobreposição com os
repositórios cadastrados ou redirecionamento para fora da raiz do app.

```text
EvoHarness/Desktop/
  settings.yaml
  global-profile.yaml
  catalog.yaml
  projects/<project-id>/
    project.yaml
    local-profile.yaml
    history.yaml
  backups/<escopo>/<tipo>/<data-utc>-<id>.yaml
  quarantine/<escopo>/<id>/
    recovery.yaml
    original.yaml
```

| Documento | Dados e invariantes |
| --- | --- |
| Configurações | Idioma `pt-BR` ou `en`, padrão `pt-BR`. Limites positivos de backup e prazo positivo de histórico, com opção independente de desativar cada expiração. Preferência opcional de caminho da CLI. |
| Catálogo | Índice de IDs estáveis e estado de cadastro ou remoção pendente. Cópias do índice contêm referências, sem valores de perfis. |
| Projeto | ID gerado pelo app, nome, caminho, vínculo verificável com o repositório, modo `cli\|skill`, escopo efetivo `global\|local`. Caminho é alterável e único entre cadastros equivalentes no SO. |
| Perfil | Escopo e valores tipados, inclusive segredos e opções preservadas como inativas. Na primeira ativação local, copie os valores globais. Reativação usa o documento local existente. Sinal de incompatibilidade é recalculado diante de mudança de CLI. |
| Histórico | Entradas próprias do app por projeto, com data UTC e referência à origem quando existente. Resultados externos são somente leitura. Outras categorias que a entrega não cria são removidas quando existirem sob o mesmo escopo. |
| Exportação | Perfil portável versionado, sem associação obrigatória com o ID ou caminho da máquina de origem. Segredos são campos opcionais omitidos por padrão. |
| Recuperação | Metadados com tipo esperado, escopo, referência ao original e motivo sanitizado. O original inválido permanece byte a byte, separado dos documentos utilizáveis. |

Todo documento válido contém `kind` e `schema_version` inteiro positivo, a partir de 1 por
tipo. A versão de um backup acompanha o documento copiado. O app valida tipo, versão e
invariantes antes de publicar ou usar dados. Versões futuras ficam intactas e indisponíveis.
Versões antigas suportadas passam por transformações ordenadas por tipo. Use uma versão
anterior sintética nos testes do mecanismo até existir uma versão anterior publicada.

## Escrita, recuperação e retenção

1. Serialize mutações sob bloqueio do armazenamento compartilhado pelo app e confira a
   revisão esperada. Prepare a escrita no mesmo volume e diretório do destino.
2. Salve os bytes anteriores em temporário, sincronize e publique o backup por operação
   atômica. Falha nesta etapa mantém o original intacto e aborta a alteração.
3. Transforme os dados em memória, valide o candidato e só então publique o YAML por
   substituição atômica específica da plataforma. Sincronize conteúdo e metadados quando
   suportado. Exercite interrupções antes e depois de cada publicação.
4. Para corrupção, preserve os bytes de origem em quarentena antes de qualquer restauração.
   Se a migração produzir candidato inválido, mantenha a origem e preserve o candidato para
   recuperação. Se preservar falhar, mantenha o original e informe o erro. A restauração
   exige escolha explícita de backup, revalidação e publicação atômica.
5. Aplique a retenção após publicar com sucesso e na abertura após recuperar operações
   pendentes. Mantenha por escopo e tipo os 10 backups mais recentes e retenha histórico
   por 90 dias, medidos em UTC. Remova entradas com idade superior ao limite. Os controles
   de expiração são independentes. Preserve a cópia necessária a uma recuperação em curso.

A remoção confirmada persiste no catálogo uma intenção vinculada ao ID antes da primeira
exclusão. Elimine dados do projeto por ID, sem usar o caminho do repositório como alvo.
Em documentos compartilhados, regrave apenas os registros permitidos pela confirmação,
inclusive backups do catálogo, sem gerar cópia nova com dados já autorizados para remoção.
Remova o cadastro ao concluir. Após falha ou reabertura, exponha as categorias pendentes e
permita concluir sob a autorização já registrada. Cada passo é idempotente. Caminho inacessível
do repositório não impede a limpeza da área de dados do app.
