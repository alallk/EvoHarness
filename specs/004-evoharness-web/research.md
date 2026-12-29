# Decisões da entrega 004

O serviço usa Flask, SQLite e uma interface sem etapa de compilação. O banco atende uma instância com baixo volume e transações curtas. A interface e a API compartilham origem e processo. A CLI roda no mesmo host. O navegador não precisa instalar componentes.

A CLI instalada informa `init-repo:1`, `reset-repo:1` e `configure-profiles:1`. A prévia de tarefas usa `run --plan-only`. A interrupção local usa o tratamento de `SIGINT` da CLI. A operação `learn` oferece aprovação e revogação de regras conhecidas. O contrato de dúvidas da MEL-07 ainda não está disponível.
