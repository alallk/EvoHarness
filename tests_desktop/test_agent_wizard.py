"""Contrato da MEL-20. Requer a CLI local atualizada e as dependências do Desktop."""
from pathlib import Path
import subprocess
from test_t018 import desktop_binaries


DESKTOP = Path(__file__).resolve().parents[1] / "apps" / "desktop"


def test_agent_wizard_navigation_and_preview():
    import shutil
    subprocess.run([shutil.which("npm"), "test", "--", "AgentWizard", "i18n"],
                   cwd=DESKTOP, check=True, timeout=120)


def test_desktop_agent_files_and_diagnostics_match_terminal():
    result = subprocess.run(
        ["cargo", "test", "--locked", "--lib", "agent_configuration_parity", "--", "--ignored"],
        cwd=DESKTOP / "src-tauri", check=True, timeout=600, stdout=subprocess.PIPE,
    )
    assert b"agent_configuration_parity ... ok" in result.stdout


def test_native_wizard_back_and_cancel(tmp_path, desktop_binaries):
    import os
    import shutil
    import socket
    from urllib.error import URLError
    from urllib.request import urlopen
    from test_t005 import wait_for
    from test_t018 import DesktopSession

    executable, _ = desktop_binaries
    repo = tmp_path / "project"
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    app = subprocess.Popen([str(executable)], env={
        **os.environ, "EVOHARNESS_DESKTOP_E2E_ROOT": str(tmp_path), "TAURI_WEBDRIVER_PORT": str(port)
    })
    try:
        def ready():
            try:
                with urlopen(f"http://127.0.0.1:{port}/status", timeout=1) as response:
                    return response.status == 200
            except URLError:
                return False
        wait_for(ready, "WebDriver indisponível")
        session = DesktopSession(port)
        wait_for(lambda: session.script("return !!document.querySelector('main h1')"), "Aplicativo indisponível")
        session.invoke("save_settings", input={"language":"pt-BR","cliPath":shutil.which("evoharness")})
        session.invoke("register_project",input={"name":"QA","path":str(repo),"mode":"cli"})
        wizard = '[data-testid="agent-wizard"]'
        def click(label, selector=wizard):
            wait_for(lambda: session.script("""
                const button = [...document.querySelectorAll(arguments[0]+' button')]
                  .find(b=>b.innerText.trim()===arguments[1] && !b.matches(':disabled'));
                if (!button) return false;
                button.click(); return true;
            """,selector,label),label)
        def text():
            return session.script("return document.querySelector(arguments[0])?.innerText || ''",wizard)
        def files():
            return {p.relative_to(repo):p.read_bytes() for p in repo.rglob("*") if p.is_file()
                    and ".git" not in p.relative_to(repo).parts}
        before=files()
        click("Projetos","header")
        click("Abrir","main")
        click("Configurar agentes por etapa")
        wait_for(lambda:"0/3" in text(),"Resumo de perfis ausente")
        def select(value):
            session.script("""
                const list=document.querySelector(arguments[0]+' select');
                list.value=arguments[1]; list.dispatchEvent(new Event('change',{bubbles:true}));
            """,wizard,value)
        select("custom")
        click("Avançar")
        wait_for(lambda:"Qual comando" in text(),"Comando personalizado ausente")
        click("Voltar")
        wait_for(lambda:"0/3" in text(),"Não voltou à ferramenta")
        assert session.script("return document.querySelector(arguments[0]+' select').value",wizard)=="custom"
        select("keep")
        click("Avançar")
        click("Revisar alterações")
        wait_for(lambda:"Sem alterações" in text(),"Prévia inválida")
        click("Cancelar")
        assert files()==before
        click("Configurar agentes por etapa")
        wait_for(lambda:"0/3" in text(),"Não reabriu o assistente")
        assert session.script("return document.querySelector(arguments[0]+' select').value",wizard)!="custom"
        click("Cancelar")
        assert files()==before
    finally:
        if app.poll() is None:
            app.terminate()
            app.wait(timeout=10)
