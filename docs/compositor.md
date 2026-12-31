# Compositor de opções da execução

Execute `evoharness capabilities --json --run-options` em qualquer pasta para consultar `run_options.version` e `options` sem abrir o projeto. A versão 1 distingue opções editáveis, fixas pelo servidor e locais. `sources` indica fontes compatíveis e `origin` indica onde buscar o valor antes de aplicar uma escolha explícita. `default` representa o padrão do compositor ou, para opções locais, o valor inicial do parser. O modo Skill não executa a CLI.
