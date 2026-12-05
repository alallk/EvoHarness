# Pesquisa e decisões técnicas

## IPC e apresentação

**Decisão** Usar comandos Tauri tipados com validação no Rust e eventos sanitizados que
sinalizam nova consulta. React e TypeScript usam wrappers únicos e tipos sincronizados com
Serde. Vite usa porta estrita alinhada à configuração de desenvolvimento do Tauri. Sirva
a compilação local em produção. Traduções ficam empacotadas com o app.

**Motivo** O domínio mantém a autoridade sobre dados, arquivos e processos. O frontend
recebe projeções sanitizadas e chaves de tradução. Um servidor local permanente ou eventos
como fonte exclusiva de estado acrescentariam ciclo de vida e problemas de reconsulta.
[Comandos Tauri](https://v2.tauri.app/develop/calling-rust/),
[eventos Tauri](https://v2.tauri.app/develop/calling-frontend/),
[permissões Tauri](https://v2.tauri.app/security/capabilities/),
[guia Vite](https://v2.tauri.app/start/frontend/vite/),
[configuração do react-i18next](https://react.i18next.com/latest/using-with-hooks).

## Armazenamento e identidade de projeto

**Decisão** Usar `dirs::config_local_dir()` com subdiretório do aplicativo. No Windows
essa escolha aponta para LocalAppData. Separar documentos globais e por projeto.
Usar escrita atômica em mesmo volume com verificação nativa e cópia anterior durável
antes da publicação. Um único YAML concentraria recuperação e remoção em um arquivo.
A garantia de durabilidade depende do sistema de arquivos e deve ser verificada nos
testes, inclusive no Windows.
[dirs](https://docs.rs/dirs/latest/dirs/fn.config_local_dir.html),
[Rust fs::rename](https://doc.rust-lang.org/std/fs/fn.rename.html).

**Decisão** Validar acessibilidade e raiz Git pelo contrato Git, respeitando worktrees.
Normalize identidade conforme o sistema, considere aliases e links resolvidos e rejeite
cadastros duplicados. Na mudança de caminho, comprove continuidade por identidade nativa
do objeto de diretório Git persistida no cadastro quando suportada. Movimentos que
alterem essa identidade só podem ser aceitos se houver outro identificador estável
verificável do projeto. Quando a prova faltar, preserve o cadastro e informe a limitação.
Nome, remoto ou commits compartilhados isoladamente não identificam o mesmo cadastro.

## Capacidades observadas do EvoHarness

**Decisão** Introduzir um comando de introspecção somente leitura na CLI antes do
aceite da integração. No Windows, o binário instalado respondeu com código 0 a
`evoharness init --help` e 2 a `evoharness --version`. O checkout tem versão 0.3.0,
o que não comprova a versão do executável encontrado. A identidade de
`.harness/version.json` diz respeito à instalação que atuou no projeto. Ajuda textual
e metadados desacoplados do binário são insuficientes para validar versão. A rotina
de metadados do pacote em `core/release.py` pode ser reutilizada pelo núcleo.
[CLI](../../../../harness.py), [instalador](../../../../core/installer.py),
[guia do EvoHarness](../../../../README.md).

**Decisão** Manter instruções manuais nos três sistemas. Habilitar instalação automática
por plataforma e arquitetura somente após teste de uma fonte aprovada. O guia atual
documenta instalação a partir de checkout com Python e Git. A pesquisa não validou
método automático ou disponibilidade de releases para esses sistemas.

**Decisão** Expor indisponibilidade em modo Skill sem fonte reconhecida. A Skill do
repositório é um guia para agentes. A telemetria atual contém ID e dados da rodada,
mas não comprova origem Skill ou vigência. O leitor de Skill pode ser testado com
fontes contratuais controladas. Aceitar timestamps de arquivos ou a mera presença
de um lock produziria estados sem prova.
[Skill](../../../../core/assets/skills/evoharness-orchestrator/SKILL.md),
[telemetria](../../../../core/telemetry.py).

## Validação nativa

**Decisão** Rodar unitários e integração com Cargo e automatizar jornadas nativas com
WebdriverIO usando o serviço Tauri embutido no build de teste em Windows, Linux e macOS.
Validar também o binário real e a raiz de dados em cada plataforma. O driver Tauri
externo tem cobertura diferente no macOS. O plugin de testes fica ausente do binário
de produção.
[WebDriver no Tauri](https://v2.tauri.app/develop/tests/webdriver/),
[pré-requisitos por plataforma](https://v2.tauri.app/start/prerequisites/).

