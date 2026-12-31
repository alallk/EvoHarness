# Diário de comandos

O EvoHarness associa início e resultado por identificador na versão 1 do diário. Uma operação sem fim registrado aparece como `incomplete`. Os horários usam UTC e a duração usa relógio monotônico.

Cada projeto tem uma pasta identificada pelo resumo do caminho em `~/.evoharness/commands/`. A cada início o EvoHarness mantém as 20 execuções mais recentes do projeto. Ao atingir 8 MiB, registra o limite e interrompe a coleta. A última entrada pode exceder o limite. A indisponibilidade do diário não impede a execução.

O EvoHarness mascara padrões conhecidos de segredo e caminhos absolutos, limita o texto e não copia o ambiente. Evite incluir dados sensíveis em tarefas, comandos ou mensagens livres. A filtragem não reconhece todo conteúdo confidencial. Proteja a pasta como os arquivos do projeto.
