# Guia de validação da entrega 001

## Preparação

Use Windows com WebView2, Linux com WebKitGTK e ambiente gráfico e macOS com
WKWebView e ferramentas de compilação. Instale Rust, Node.js e npm conforme os
arquivos de versões da implementação. Prepare Python e Git compatíveis com o
EvoHarness. Use repositórios temporários sem credenciais reais e uma raiz de dados
descartável, injetada somente no build de teste.

Após a implementação, execute de `apps/desktop`:

```sh
npm ci
npm run typecheck
npm run test
cargo test --locked --manifest-path src-tauri/Cargo.toml
npm run test:e2e
npm run tauri dev
```

Os nomes dos scripts acima são as entradas a criar durante a implementação.
Execute os testes nativos em cada sistema, com sessão gráfica no E2E. Para validar
o contrato real, instale o EvoHarness atualizado do checkout em ambiente Python
isolado e aponte o app para esse executável. Repita com a versão anterior sem o
contrato, PATH vazio, candidato inválido e timeout injetado. Use a CLI real para
validar as pós-condições de `init`. Reserve simuladores para falhas controladas.

## Matriz de evidências

| Cenários | Camadas | Evidência esperada |
| --- | --- | --- |
| A01–A03 | Contrato em Rust e E2E | Assistente com catálogo vazio. Confirme `init`, arquivos e regra do Git. Em falhas, verifique ausência de cadastro concluído. Teste descoberta pelo PATH e caminho explícito, saída inválida, incompatibilidade, instalação cancelada e nova detecção. Valide instalação manual em cada SO e automático somente nas plataformas habilitadas. |
| A04–A05 | Unitário e E2E | Verifique ausência de chamadas à CLI no modo Skill, aviso persistente, estado indisponível no contrato atual e classificação positiva e negativa com fontes controladas. |
| A06–A07 | Integração Rust e E2E | Troque perfis em dois cadastros, reinicie, compare por escopo e confira o conteúdo local e a ausência de arquivos próprios dentro dos projetos. |
| A08–A10 | Unitário e integração Rust | Teste migração, defaults, versão futura, backup falho, escrita interrompida, YAML inválido, preservação byte a byte e restauração. Use relógio de teste para 11 backups e registros com 89 e 91 dias. |
| A11–A14 | Integração Rust e E2E | Verifique abertura única, listagem, atividade disponível ou indisponível, mudanças de caminho, cadastro adicional, cancelamento e exclusão confirmada. Interrompa a remoção e confira a retomada sem atingir arquivos externos ou outros cadastros. |
| A15–A18 | Unitário, integração e E2E | Compare exportações, revise diferenças e simule perda de validade da confirmação. Use segredo sentinela e procure o valor em IPC de saída, logs, eventos, diagnósticos e prévias. Verifique inclusão somente em armazenamento previsto e exportação expressamente confirmada. |
| A19 | Contrato nativo | Com app fechado use CLI e Skill separadamente. Com app aberto configure dois projetos de tecnologias, fontes e agentes distintos. Compare os documentos protegidos antes e depois. |
| A20 | Matriz nativa | Valide inicialização em pt-BR, troca e persistência de en, caminhos típicos do SO, permissões, substituição de arquivo e integração com a CLI real nos três sistemas. |

Registre por cenário o sistema, versão da CLI, fonte da evidência, procedimento,
resultado observado e referência à saída sanitizada. Falha ambiental exige diagnóstico
e repetição antes da aprovação. Os testes de parada segura e retomada entram no portão
da entrega que introduzir execução de tarefas.

