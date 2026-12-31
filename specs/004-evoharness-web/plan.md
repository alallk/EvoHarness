# Plano de implementação da entrega 004

A Web permite operar uma instalação local autorizada pelo navegador. Consulte a [especificação](spec.md), as [tarefas](tasks.md) e a [constituição](../../.specify/memory/constitution.md).

## Arquitetura e sequência

1. Em `apps/web`, implementar serviço Python com Flask e SQLite, contas provisionadas pelo operador, sessões revogáveis, interface na mesma origem e contrato [v1](contracts/v1.md).
2. No backend, aceitar somente projetos e fontes aprovados localmente. O navegador escolhe identificadores. A CLI determina capacidades e ordem das tarefas.
3. Serializar solicitações por máquina e associar eventos ao pedido. A interface usa HTML, CSS e JavaScript, consulta periódica e textos em português e inglês. A queda do navegador preserva o processo.
4. Validar isolamento, expiração, reconexão, revogação e execução em ambiente de teste antes de qualquer exposição externa. Fazer cópias consistentes do banco e ensaiar recuperação.
5. Adicionar notificações e integração com recursos disponíveis na CLI. A T019 usa `questions:1`, um banco separado e a reserva da execução ativa. Recursos sem contrato verificável ficam indisponíveis.

## Verificação constitucional

A CLI mantém dependências e execução independentes. O acesso privado pela VPN usa HTTP direto por IPv4. Para exposição pública, o proxy externo recebe HTTPS e encaminha ao backend em `127.0.0.1`. Os comandos e repositórios ficam no servidor. A verificação inicial usa Windows com Chrome e Brave. A matriz remota exige duas contas e projetos independentes. Executar a regressão da CLI antes de `tests_web/`. Registrar evidência por tarefa, distinguindo testes simulados de acesso real pela internet.
