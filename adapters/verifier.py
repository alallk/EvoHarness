"""
<summary>
Adaptador de verificação determinística e controle de versão Git do EvoHarness.
Executa comandos de validação (fast_check, acceptance_cmd, verify_suite),
sanitiza logs extensos preservando cabeçalho e cauda do erro, e gerencia
checkpoints, diffs e rollbacks atômicos no repositório alvo.
</summary>
"""

from core import command_log
import os
import subprocess
import time
from dataclasses import dataclass
from hashlib import file_digest
from pathlib import Path
from tempfile import TemporaryDirectory

from adapters.process import run_shell
from adapters.protected_paths import PROTECTED_DIRECTORIES, WRITABLE_PATHSPEC, ProtectedPathError, preserve_specifications
from adapters.sandbox import sandbox_command
from adapters.task_acceptance import contract_evidence, failure_identity, failure_sites, registered_adapters
from core.redaction import redact
from core.validation_outcome import ContractEvidence


_GIT_PATHS = (*WRITABLE_PATHSPEC, ":(exclude,icase).harness", ":(exclude,glob,icase).harness/**")


@dataclass
class CheckResult:
    """
    <summary>
    Representa o resultado da execução de um comando determinístico de verificação.
    </summary>
    <param name="passed">Indica se o comando encerrou com exit code 0.</param>
    <param name="exit_code">Código de saída numérico do processo.</param>
    <param name="output">Saída combinada e sanitizada (stdout e stderr).</param>
    <param name="duration_sec">Tempo decorrido na execução em segundos.</param>
    """

    passed: bool
    exit_code: int
    output: str
    duration_sec: float
    missing_test_target: bool = False
    test_execution_error: bool = False
    environment_failure: bool = False
    contract_evidence: ContractEvidence | None = None
    failed_cases: tuple[str, ...] = ()
    failure_sites: tuple[str, ...] | None = None

    @property
    def functional_failure(self) -> bool:
        return self.exit_code == 1 and not self.missing_test_target


class Verifier:
    """
    <summary>
    Responsável por validar o estado do código após cada tentativa do agente
    e manter a integridade do repositório Git via checkpoints e rollbacks.
    </summary>
    <param name="repo_path">Caminho raiz do repositório alvo.</param>
    <param name="max_log_lines">Número máximo de linhas preservadas na sanitização de logs.</param>
    <param name="timeout_sec">Tempo limite máximo em segundos para cada comando de verificação.</param>
    """

    def __init__(
        self, repo_path: Path, max_log_lines: int = 120, timeout_sec: int = 180,
        *, allowed_commands: set[str] | None = None,
        sandbox: str = "",
    ):
        self.repo_path = Path(repo_path)
        self.max_log_lines = max_log_lines
        self.timeout_sec = timeout_sec
        self.allowed_commands = allowed_commands
        self.sandbox = sandbox

    def permit_discovered_command(self, command: str) -> str:
        if command and self.allowed_commands is not None:
            self.allowed_commands.add(command.strip())
        return command

    def permits_command(self, command: str) -> bool:
        return self.allowed_commands is None or command.strip() in self.allowed_commands

    def sanitize_output(self, raw_output: str) -> str:
        """
        <summary>
        Comprime saídas de log extensas mantendo o início e o final do stack trace,
        evitando estouro da janela de contexto do agente na tentativa seguinte.
        </summary>
        <param name="raw_output">Saída bruta capturada do comando de verificação.</param>
        <returns>Texto sanitizado dentro do limite configurado de linhas.</returns>
        """
        lines = redact(raw_output).strip().splitlines()
        if len(lines) <= self.max_log_lines:
            return "\n".join(lines)

        head_count = max(1, self.max_log_lines // 3)
        tail_count = max(1, self.max_log_lines - head_count)
        omitted = len(lines) - (head_count + tail_count)

        head = lines[:head_count]
        tail = lines[-tail_count:]
        marker = f"... [{omitted} linhas omitidas] ..."
        return "\n".join([*head, marker, *tail])

    def run_command(self, cmd: str, *, deliveries: list[dict] | None = None, tests: set[str] | None = None) -> CheckResult:
        """
        <summary>
        Executa um comando shell de validação no diretório do repositório alvo
        e retorna seu resultado estruturado com saída sanitizada.
        </summary>
        <param name="cmd">Comando de verificação a ser executado.</param>
        <returns>Objeto CheckResult contendo status, exit code, saída sanitizada e duração.</returns>
        """
        if not cmd or not cmd.strip():
            return CheckResult(passed=True, exit_code=0, output="", duration_sec=0.0)
        if not self.permits_command(cmd):
            command_log.finish(command_log.begin("validation", cmd, self.repo_path), None, status="blocked")
            return CheckResult(False, 2, "Comando de aceite ausente de allowed_commands.", 0.0)

        start = time.perf_counter()
        try:
            with preserve_specifications(self.repo_path):
                invocation = sandbox_command(self.sandbox, self.repo_path, cmd) if self.sandbox else cmd
                proc = run_shell(invocation, self.repo_path, self.timeout_sec)
            elapsed = round(time.perf_counter() - start, 3)
            exit_code = proc.returncode
            sandbox_failed = bool(self.sandbox and proc.stdout.lstrip().startswith("bwrap:"))
            if sandbox_failed:
                exit_code = 2
            report = redact(proc.stdout) if exit_code == 1 else ""
            return CheckResult(
                passed=(exit_code == 0),
                environment_failure=sandbox_failed,
                exit_code=exit_code,
                contract_evidence=contract_evidence(self.repo_path, proc.stdout, deliveries, tests)
                if deliveries and tests and exit_code == 2 and not sandbox_failed else None,
                output=self.sanitize_output(proc.stdout),
                failed_cases=failure_identity(report) if report else (),
                failure_sites=failure_sites(report) if report else (),
                duration_sec=elapsed,
                missing_test_target=exit_code == 1 and any(
                    a.missing_target and a.missing_target(cmd, proc.stdout) for a in registered_adapters()
                ),
                test_execution_error=exit_code == 1 and any(
                    a.execution_error and a.execution_error(cmd, proc.stdout) for a in registered_adapters()
                ),
            )
        except ProtectedPathError as exc:
            return CheckResult(False, 2, str(exc), round(time.perf_counter() - start, 3))
        except subprocess.TimeoutExpired as exc:
            elapsed = round(time.perf_counter() - start, 3)
            message = f"TIMEOUT: Comando '{cmd}' excedeu o limite de {self.timeout_sec}s."
            return CheckResult(
                passed=False,
                exit_code=124,
                environment_failure=True,
                output=self.sanitize_output(f"{message}\n{exc.output or ''}"),
                duration_sec=elapsed,
            )

    def checkout_line_endings(self, tree: str, paths: set[str]):
        """Isola uma única conversão de texto entre a candidata e o checkout."""
        files = sorted(paths)
        for name in files:
            path = self.repo_path / name
            if (not path.is_relative_to(self.repo_path) or path.resolve() != path
                    or not path.is_file() or path.stat().st_size > 1_048_576):
                return None
        difference = None
        with TemporaryDirectory() as directory:
            root = Path(directory)
            index = root / "index"
            checkout = root / "checkout"
            checkout.mkdir()
            self.git_output("read-tree", tree, index=index)
            self.git_output("checkout-index", f"--prefix={checkout.as_posix()}/", "-z", "--stdin",
                            index=index, path_input="\0".join(files) + "\0")
            for name in files:
                target = checkout / name
                if target.resolve() != target or not target.is_file():
                    return None
                source = (self.repo_path / name).read_bytes()
                actual = target.read_bytes()
                if source == actual:
                    continue
                lf = source.replace(b"\r\n", b"\n")
                crlf = lf.replace(b"\n", b"\r\n")
                if difference or b"\0" in lf or b"\r" in lf or {source, actual} != {lf, crlf}:
                    return None
                difference = (name, source, "LF" if source == lf else "CRLF")
        return difference

    def run_command_in_tree(self, cmd: str, tree: str, *, control: tuple[str, bytes] | None = None,
                            deliveries: list[dict] | None = None, tests: set[str] | None = None) -> CheckResult:
        """Execute validation with only the files recorded in a Git tree."""
        with TemporaryDirectory(prefix="evoharness-acceptance-") as directory:
            root = Path(directory)
            checkout = root / "checkout"
            checkout.mkdir()
            index = root / "index"
            self.git_output("read-tree", tree, index=index)
            self.git_output("checkout-index", "--all", f"--prefix={checkout.as_posix()}/", index=index)
            if control is not None:
                name, contents = control
                target = checkout / name
                if target.resolve() != target or not target.is_relative_to(checkout) or not target.is_file():
                    return CheckResult(False, 2, "Invalid control target", 0, test_execution_error=True)
                target.write_bytes(contents)
            verifier = Verifier(
                checkout, self.max_log_lines, self.timeout_sec,
                allowed_commands=self.allowed_commands, sandbox=self.sandbox,
            )
            return verifier.run_command(cmd, deliveries=deliveries, tests=tests)

    def has_changes(self) -> bool:
        """
        <summary>
        Verifica se existem alterações não commitadas ou arquivos não rastreados no working tree.
        </summary>
        <returns>True se houver alterações pendentes no repositório Git.</returns>
        """
        status = command_log.git(
            ["git", "status", "--porcelain", "--", *_GIT_PATHS],
            cwd=self.repo_path,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        return status.returncode == 0 and bool(status.stdout.strip())

    def get_diff(self) -> str:
        """
        <summary>
        Captura o diff atual das alterações não commitadas no repositório Git.
        </summary>
        <returns>Saída textual do git diff HEAD ou string vazia se indisponível.</returns>
        """
        proc = command_log.git(
            ["git", "diff", "HEAD"],
            cwd=self.repo_path,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        return proc.stdout.strip() if proc.returncode == 0 else ""

    def implementation_snapshot(self) -> dict[str, str]:
        """Registra arquivos fora de tests/ para verificar a etapa de teste primeiro."""
        result = command_log.git(
            ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
            cwd=self.repo_path, capture_output=True, encoding="utf-8", errors="surrogateescape",
        )
        if result.returncode == 0:
            paths = [self.repo_path / name for name in result.stdout.split("\0") if name]
        else:
            paths = []
            ignored = {".git", ".harness", ".venv", ".pytest_cache", "__pycache__", "node_modules"}
            for root, dirs, names in os.walk(self.repo_path):
                dirs[:] = [directory for directory in dirs if directory not in ignored]
                paths.extend(Path(root) / name for name in names)

        snapshot = {}
        for path in paths:
            relative = path.relative_to(self.repo_path)
            if relative.parts[0] in {"tests", ".harness"}:
                continue
            try:
                if path.is_symlink():
                    snapshot[relative.as_posix()] = "link:" + os.readlink(path)
                elif path.is_file():
                    with path.open("rb") as stream:
                        snapshot[relative.as_posix()] = file_digest(stream, "sha256").hexdigest()
            except FileNotFoundError:
                continue
        return snapshot

    def git_output(self, *args: str, index: Path | None = None, path_input: str | None = None) -> str:
        result = command_log.git(
            ["git", *args], cwd=self.repo_path, capture_output=True, encoding="utf-8", errors="replace",
            env={**os.environ, "GIT_INDEX_FILE": str(index)} if index is not None else None,
            input=path_input,
        )
        if result.returncode:
            raise RuntimeError(result.stderr.strip() or f"Falha em git {args[0]}.")
        return result.stdout

    def snapshot_tree(self) -> str:
        self.git_output("add", "-A")
        return self.git_output("write-tree").strip()

    def changed_paths(self, before: str, after: str) -> set[str]:
        return set(self.git_output("diff", "--no-renames", "--name-only", "-z", before, after).split("\0")[:-1])

    def changed_lines(self, before: str, after: str) -> int:
        numbers = self.git_output("diff", "--numstat", "-z", "--no-renames", before, after)
        total = 0
        for item in filter(None, numbers.split("\0")):
            added, removed, _ = item.split("\t", 2)
            if added == "-" or removed == "-":
                raise ValueError("Alteração binária sem verificação de escopo.")
            total += int(added) + int(removed)
        return total

    def restore_tree(self, tree: str) -> None:
        self.git_output("add", "-A")
        self.git_output("read-tree", "--reset", "-u", tree)

    def checkpoint(self, message: str) -> bool:
        """
        <summary>
        Registra um commit Git local com todas as alterações aprovadas da tarefa.
        Retorna False se não houver alterações pendentes no working tree.
        </summary>
        <param name="message">Mensagem descritiva do commit de checkpoint.</param>
        <returns>True se um novo commit foi criado com sucesso; False caso contrário.</returns>
        """
        status = self.git_output(
            "status", "--porcelain", "-z", "--no-renames", "--untracked-files=all", "--", *_GIT_PATHS,
        )
        paths = [f":(literal){line[3:]}" for line in status.split("\0") if line]
        if not paths:
            return False
        path_options = ["--pathspec-from-file=-", "--pathspec-file-nul"]
        path_input = "\0".join(paths) + "\0"

        add_res = command_log.git(
            ["git", "add", "-A", *path_options],
            cwd=self.repo_path,
            input=path_input,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if add_res.returncode != 0:
            return False

        with preserve_specifications(self.repo_path):
            commit_res = command_log.git(
                ["git", "commit", "--only", "-m", message, *path_options],
                cwd=self.repo_path,
                input=path_input,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
        return commit_res.returncode == 0

    def capture_rollback_point(self) -> tuple[str, str] | None:
        exists = command_log.git(
            ["git", "rev-parse", "--is-inside-work-tree"], cwd=self.repo_path, capture_output=True,
        )
        if exists.returncode:
            return None
        index_tree = self.git_output("write-tree").strip()
        with TemporaryDirectory(prefix="evoharness-index-") as directory:
            index = Path(directory) / "index"
            self.git_output("read-tree", index_tree, index=index)
            self._stage_writable(index)
            return index_tree, self.git_output("write-tree", index=index).strip()

    def _stage_writable(self, index: Path) -> None:
        listed = self.git_output(
            "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", *_GIT_PATHS, index=index,
        )
        paths = [f":(literal){path}" for path in listed.split("\0") if path]
        if paths:
            self.git_output(
                "add", "-A", "--pathspec-from-file=-", "--pathspec-file-nul",
                index=index, path_input="\0".join(paths) + "\0",
            )

    def rollback(self, point: tuple[str, str] | None = None) -> bool:
        """
        <summary>
        Reverte os caminhos graváveis até o último checkpoint e remove
        arquivos não rastreados fora dos documentos e do estado do EvoHarness.
        </summary>
        <returns>True se o rollback foi concluído com sucesso.</returns>
        """
        if point is not None:
            index_tree, working_tree = point
            try:
                current = self.git_output("write-tree").strip()
                with TemporaryDirectory(prefix="evoharness-index-") as directory:
                    index = Path(directory) / "index"
                    self.git_output("read-tree", current, index=index)
                    # Include files created by the task so restore can remove them.
                    self._stage_writable(index)
                    self.git_output(
                        "restore", f"--source={working_tree}", "--worktree", "--", *_GIT_PATHS, index=index,
                    )
                if current != index_tree:
                    self.git_output("restore", f"--source={index_tree}", "--staged", "--", *_GIT_PATHS)
                return True
            except RuntimeError:
                return False

        reset_res = command_log.git(
            ["git", "restore", "--source=HEAD", "--staged", "--worktree", "--", *_GIT_PATHS],
            cwd=self.repo_path,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        exclusions = [part for name in (*PROTECTED_DIRECTORIES, ".harness") for part in ("-e", name + "/")]
        clean_res = command_log.git(
            ["git", "clean", "-fd", *exclusions, "--", *_GIT_PATHS],
            cwd=self.repo_path,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        return reset_res.returncode == 0 and clean_res.returncode == 0
