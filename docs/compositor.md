# Compositor de opções da execução

Execute `evoharness capabilities --json --run-options` em qualquer pasta para consultar `run_options.version` e `options` sem abrir o projeto. A versão 1 distingue opções editáveis, fixas pelo servidor e locais. `sources` indica fontes compatíveis e `origin` indica onde buscar o valor antes de aplicar uma escolha explícita. `default` representa o padrão do compositor ou, para opções locais, o valor inicial do parser. O modo Skill não executa a CLI.

No PowerShell, na raiz do projeto, execute `'{"timeout":300,"extend":0}' | evoharness capabilities --json --preview-options task`. A CLI mostra os argumentos opcionais e valores sem gravar. A escolha explícita prevalece sobre perfil Web, projeto e padrão. O lote do perfil só vale para Spec Kit. Se a CLI do backend perder suporte ao lote, o valor é preservado e exige confirmação no perfil após o suporte voltar. A retomada conserva o estado original. A validação herda o tempo do agente mais a extensão se não tiver limite próprio.

Na Web, confira **Opções desta execução** antes de iniciar. Cada campo mostra valor, efeito, origem e se será enviado. Ajustar um campo bloqueia a confirmação até **Atualizar prévia**. Use **Desfazer escolha** para recuperar o valor herdado. Cancelar descarta a revisão. Os dados do perfil não mudam. O comando filtrado aparece em **Detalhes da CLI**.
