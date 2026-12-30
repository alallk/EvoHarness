# Decisões da entrega 004

O serviço usa Flask, SQLite e uma interface sem etapa de compilação. O banco atende uma instância com baixo volume e transações curtas. A interface e a API compartilham origem e processo. A CLI roda no mesmo host. O navegador não precisa instalar componentes.

A CLI instalada informa `init-repo:1`, `reset-repo:1` e `configure-profiles:1`. A prévia de tarefas usa `run --plan-only`. A interrupção local usa o tratamento de `SIGINT` da CLI. A operação `learn` oferece aprovação e revogação de regras conhecidas. A CLI `1.2.0` também anuncia `questions:1` para as dúvidas de implementação da MEL-07.
