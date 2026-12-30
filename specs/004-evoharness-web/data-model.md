# Dados no backend

SQLite armazena contas e sessões com validade, projetos concedidos a cada conta, fontes aprovadas localmente, prévias de uso único, execuções e auditoria. O processo da CLI é o único executor. A API resolve projetos pelo identificador e pela conta da sessão. A autorização é verificada novamente a cada consulta.

A execução passa de `running` para `passed`, `failed` ou `interrupted` conforme o resultado da CLI. Se o backend reiniciar sem confirmação do processo, o estado fica indisponível e exige reconciliação local.

## Dúvidas da execução

A CLI mantém `questions_v1` no arquivo `web.sqlite.questions`, ao lado do banco da aplicação. Cada registro guarda a execução, o identificador derivado do caminho do projeto, a tarefa, o evento, o estado de entrega e a resposta. A gravação condicional de uma resposta só aceita uma linha com `answer` nulo. O servidor confirma a conta e o projeto consultando `runs` na mesma transação. Remover o projeto também remove as dúvidas de suas execuções. Revogar o acesso preserva os dados e impede a consulta pela conta.

O backup do banco principal não inclui o arquivo de dúvidas. Proteja ambos e copie o arquivo de dúvidas separadamente com a aplicação e os processos de execução parados. Uma restauração do banco não reativa processos.
