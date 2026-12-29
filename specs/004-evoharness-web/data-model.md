# Dados no backend

SQLite armazena contas e sessões com validade, projetos concedidos a cada conta, fontes aprovadas localmente, prévias de uso único, execuções e auditoria. O processo da CLI é o único executor. A API resolve projetos pelo identificador e pela conta da sessão. A autorização é verificada novamente a cada consulta.

A execução passa de `running` para `passed`, `failed` ou `interrupted` conforme o resultado da CLI. Se o backend reiniciar sem confirmação do processo, o estado fica indisponível e exige reconciliação local.
