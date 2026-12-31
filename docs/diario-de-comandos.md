# Diário de comandos

O EvoHarness associa início e resultado por identificador na versão 1 do diário. Uma operação sem fim registrado aparece como `incomplete`. Os horários usam UTC e a duração usa relógio monotônico.

Cada projeto tem uma pasta identificada pelo resumo do caminho em `~/.evoharness/commands/`. A cada início o EvoHarness mantém as 20 execuções mais recentes do projeto. Ao atingir 8 MiB, registra o limite e interrompe a coleta. A última entrada pode exceder o limite. A indisponibilidade do diário não impede a execução.

O EvoHarness mascara padrões conhecidos de segredo e caminhos absolutos, limita o texto e não copia o ambiente. Evite incluir dados sensíveis em tarefas, comandos ou mensagens livres. A filtragem não reconhece todo conteúdo confidencial. Proteja a pasta como os arquivos do projeto.

## O que entra no diário

A execução de `evoharness run` registra a entrada da CLI, as chamadas do agente, as validações e as operações Git do verificador e do isolamento. A prévia da Web continua separada e não inicializa uma execução. A lista de comandos autorizados continua valendo. A recusa aparece como `blocked`, sem código de saída.

A chamada registra o comando após a montagem, com caminhos mascarados e marcadores `{prompt}` ou `{prompt_file}`. O texto sanitizado da instrução aparece separadamente. O identificador compara o conteúdo sanitizado sem depender do caminho do arquivo temporário. A etapa distingue planejamento, escrita de testes, investigação e implementação. Comandos internos de ferramentas do agente não são inferidos. Saídas Git extensas como conteúdo de arquivos e diferenças são omitidas.
