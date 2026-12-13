---
name: evoharness-orchestrator
description: Orchestrate autonomous, deterministic, Git-integrated software engineering tasks using EvoHarness (`evoharness run` and `evoharness audit`). Use whenever the user asks to execute Spec Kit tasks (`tasks.md`), run an automated coding backlog (`backlog.yaml`), execute an isolated coding task with deterministic verification and automatic rollback, audit `.harness/run_log.json` telemetry, or integrate EvoHarness into OpenCode, Claude Code, Codex, or repository `AGENTS.md` / `CLAUDE.md` rules.
---

# EvoHarness Orchestrator

Execute atomic software engineering tasks with deterministic validation, bounded context budgets, automatic Git checkpoints, clean rollbacks on failure, and empirical self-evolution via telemetry auditing.

EvoHarness is independent of agent CLI, task source, and implementation technology. Select the CLI through `agent_cmd` and keep Spec Kit, task files, and direct tasks at the input boundary. Put conventional discovery in adapters and run the target project's own acceptance command. Use a failing existing test or reproduce an uncovered behavior with a regression test; do not treat a broken test environment as a functional failure.

During test authoring, use file tools to write only under tests/. Leave command execution to EvoHarness. If an edit is denied, check the requested path and preserve product and specification files. For Node tests, use the exact task ID followed by a colon or a numeric case suffix and a colon, with native assertions.

For text configuration or documentation tasks, test the requested entries with native assertions. An isolated test that already passes can qualify if it tolerates an extra blank line and detects every required entry removed separately. Never force a failure.

In fresh isolated runs, EvoHarness first checks for a compatible checkpoint and revalidates it in a new worktree. Use `--no-reuse-candidate` for a clean comparison. Without a compatible candidate, isolated TDD runs plan each task before authoring tests. Review the numbered units in the log and the saved decomposition in the execution journal. Use `--no-decompose` only to compare the previous flow. `--plan-only` previews batch selection without invoking the agent.

## When to Use

- Executing pending tasks (`- [ ]`) from a GitHub Spec Kit `tasks.md` file (`--speckit`).
- Running an automated batch of tasks defined in a YAML backlog (`--tasks-file`).
- Executing a single isolated task with an explicit verification command (`--task` + `--verify`) or automatic test-first verification (`--task` + `--tdd`).
- Auditing past agent runs (`.harness/run_log.json`) to generate `.harness/improvements.md` and refine `AGENTS.md`, `CLAUDE.md`, or `constitution.md`.
- Reviewing cleanup with `evoharness clean` and applying it with `evoharness clean --apply`. The `keep_runs` setting limits the archived reports.
- Previewing a fresh project installation with `evoharness reset`. Only use `reset --apply` when the user explicitly requests discarding all local harness data, including custom YAML and unmerged worktrees. Integrated commits and task checkboxes remain intact.
- Reviewing recurrent failure patterns with `evoharness learn`. Apply guidance with `learn --approve` only when the user explicitly approves it.
- Configuring a target repository with `.harness/config.yaml` and `AGENTS.md` governance rules for OpenCode, Claude Code, or Codex CLI.

## Prerequisites & Repository Setup

Use `evoharness --version` to check the installed CLI version.

Before running `evoharness` inside a target repository, ensure:

1. The repository has Git initialized with at least one commit.
2. `.harness/` is listed in `.gitignore` so telemetry files never dirty the working tree during automatic checkpoints and rollbacks.
3. `.harness/config.yaml` exists in the repository root with calibrated limits:

```yaml
config_schema_version: 1
agent_cmd: 'opencode run --standalone < "{prompt_file}"'
fast_check: "python -m py_compile src/*.py"
verify_suite: "pytest -q"
max_retries: 9
max_restarts: 3
agent_restart: false
max_agent_restarts: 1
max_internal_tasks: 3
max_context_chars: 14000
max_log_lines: 120
timeout_sec: 180
extend_timeout_sec: 0
auto_commit: true
rollback_on_fail: true
rules_files:
  - "AGENTS.md"
  - "CLAUDE.md"
  - "constitution.md"
```

Set `max_context_chars` to `12000`-`16000` when running local models on 8 GB VRAM GPUs (e.g., Ollama on RTX 5070), or `32000`-`64000` for larger frontier context windows.

## Core Execution Workflow

### 1. Select the Task Source

- **GitHub Spec Kit (`tasks.md`):**
  ```bash
  evoharness run --speckit
  ```
- **Single Isolated Task (`--task`):**
  ```bash
  evoharness run --task "<objective>" --context "<file1,file2>" --verify "<test_command>"
  ```
- **Custom YAML Backlog (`backlog.yaml`):**
  ```bash
  evoharness run --tasks-file backlog.yaml
  ```

### 2. Verify Atomic Guarantees

Use `evoharness run --isolated` for a dedicated Git branch and worktree per task. Start from a clean Git tree. If the CLI blocks the run, use the reported Git status entries to identify which changes need a commit or stash. Configure the agent to end with the requested JSON envelope as its final message. The YAML setting `max_envelope_text_chars` sets the display limit per text field, with a default of 500. The summary is optional, and longer text is abbreviated for display. If required fields are missing or invalid, repair the envelope while preserving the in-scope diff. Format errors use the configured max_retries budget. A successful isolated implementation with in-scope changes and no readable envelope can run known mandatory acceptance checks. Inspect validated_without_envelope and the check results in the attempt record. Check the execution record under `.harness/state/` when integration is interrupted. Use `evoharness run --resume ID` to finish publishing a previously validated candidate.

In isolated Spec Kit runs, bind an existing task-specific acceptance command with `--verify`. If Node reports a missing test file, correct the path or include the test in the base commit before rerunning. When the task has no declared acceptance, the harness discovers tests from changes made during test authoring. With automatic acceptance for a grouped task, finish test authoring and implementation for the current criterion before advancing. If the test cannot run, correct the reported problem in the existing candidate test while preserving the product requirement. If only the response envelope is invalid, fix the JSON while keeping the existing test diff. A new isolated run loads the last recorded failure into the first prompt for the matching phase when task contract, source revision, branch, and base commit match. The new worktree starts from the base commit. When the isolated acceptance authoring step times out without a recognized assertion, use the timeout evidence to focus the next attempt on a minimal runnable assertion.

Use `--batch-policy skip-dependents` to keep processing independent tasks after a failure. Backlog YAML can declare prerequisites in `dependencies`, allowed diff paths in `allowed_paths`, and optional criteria with `required: false`.
Mark subjective criteria with `human_review: true` for an interactive isolated run. Use `audit --history` to inspect recurring failures across archived runs.
Use `--execution-profile sandbox` on Linux with Bubblewrap for offline agent and acceptance processes.
Use `audit --benchmark BASE.json CANDIDATE.json CHAOS.xml` to archive the outcome of a benchmark comparison before reviewing a policy or prompt change.

When asked to run a batch from an interactive agent session, launch one EvoHarness command and let it manage task selection, retries, and validation. Use its exit status and recorded task results to report completion. If the shell returns while the process is still in the background, report the run as active or unconfirmed until its final result is available. Avoid launching another run, calling a worker CLI directly, or implementing tasks alongside EvoHarness.

During `evoharness run`, enforce the following lifecycle for every task:

- **Context Budget:** Inject project rule files (`rules_files`), target files, and sanitized previous error logs within `max_context_chars`.
- **Test first:** For a Spec Kit task without an existing acceptance, the agent authors the test in its own phase. The harness must observe a functional failure before delegating implementation. Reuse the same test across retries and keep it as a regression check.
- **Deterministic Validation:** Run `fast_check`, task-specific `acceptance_cmd` / `--verify`, and global `verify_suite`.
- **Run configuration:** Explicit CLI options override their YAML defaults for the current run. Preserve the project YAML when running tasks. The YAML locale (pt-BR or en) controls user-facing messages. Internal instructions to the agent stay in English, and project evidence stays in its original language. The agent limit is `timeout_sec + extend_timeout_sec`. Validation inherits it unless `validation_timeout_sec` or `--validation-timeout` sets an independent limit. Use `--timeout` to override the base and `--extend-timeout` to override the extra seconds.
- **CLI discovery:** Use `evoharness capabilities --json` to verify the executable version and the `init-repo:1` capability without modifying the project.
- **Configuration migration:** The CLI reports an outdated config schema when loading run options. Use `evoharness init --migrate-config` to add the schema version and missing defaults to a legacy YAML file while preserving local settings and comments. The configuration schema version is independent of the package version and Git commit recorded in `.harness/version.json`.
- **Acceptance execution errors:** If Node reports a missing test file during initial validation, block the task and report the path. For other execution errors in a required, authorized acceptance test, give the configured agent one diagnostic attempt. Preserve existing assertions and rerun the same acceptance checks. Continue to implementation on a functional failure and block if required evidence remains inconclusive.
- **Agent-requested restart:** When `agent_restart` is enabled, use `max_agent_restarts` as the per-task limit in stages that offer a restart. Start again at initial validation with the current files and record each accepted request in the run log.
- **Internal prerequisites:** Propose an internal task when a separate acceptance can establish a prerequisite for a required criterion. End the parent call before the internal task runs. Use the same `max_internal_tasks` budget for the full chain, and restart the parent at initial validation after the prerequisite passes.
- **CLI interruption:** Ctrl+C stops the active command tree and the batch, preserves unfinished work for inspection, and records an interrupted task in the run log. Treat exit code 130 as user cancellation.
- **Timeout recovery:** When a known acceptance applies, verify the candidate after an agent timeout. If validation of a changed isolated candidate times out, use `evoharness run --resume ID --validation-timeout SECONDS` to repeat validation on the preserved tree.
- **Checkpoint on Pass:** Automatically stage and commit approved implementation changes when configured (`feat(harness): [ID] Title`).
- **Spec Kit handoff:** Agents and validation commands must preserve `specs/`, `.specs/`, and `.specify/`. Only EvoHarness marks approved checkboxes in the selected checklist. Isolated runs include that change in the task commit before integration. The user's regular agent handles the other Spec Kit steps.
- **Rollback on Exhausted Retries:** Restore writable paths and the Git index to their state at task start in non-isolated mode. Keep specification directories and EvoHarness state out of rollback.

### 3. Audit & Evolve Rules (`evoharness audit`)

After any execution batch, analyze `.harness/run_log.json` to close the self-improvement loop:

- **Offline Heuristic Audit (instant, zero tokens):**
  ```bash
  evoharness audit
  ```
- **Deep LLM-Assisted Audit:**
  ```bash
  evoharness audit --agent-cmd 'opencode run --standalone < "{prompt_file}"'
  ```

Read `.harness/improvements.md` and update the target repository's `AGENTS.md`, `CLAUDE.md`, or `constitution.md` to eliminate recurring failure categories (`MISSING_CONTEXT_OR_DEPENDENCY`, `SYNTAX_OR_BUILD_ERROR`, `TIMEOUT_EXCEEDED`, `TEST_ASSERTION_FAILURE`).

## Integrating Inside Interactive Agents (`AGENTS.md`)

When embedding EvoHarness governance inside a repository's `AGENTS.md` or `CLAUDE.md` so interactive agents (OpenCode, Claude Code, Codex) delegate risky multi-file tasks safely, add:

```markdown
## Autonomous Execution & Verification (EvoHarness)

When executing Spec Kit tasks (`tasks.md`), YAML backlogs, or multi-file changes requiring atomic rollback:
1. Delegate execution to the global `evoharness` CLI:
   - Spec Kit: `evoharness run --speckit <path/to/tasks.md> --verify "<test_command>"`
   - Single task: `evoharness run --task "<objective>" --verify "<test_command>"`
2. Run `evoharness audit` after execution and review `.harness/improvements.md` whenever failures occur, updating project rules before retrying.
3. Keep `.harness/run_log.json` and `.harness/improvements.md` gitignored.
```

## Gotchas

- **Do not generate `backlog.yaml` unnecessarily:** If the repository already uses Spec Kit (`tasks.md`), pass `--speckit` directly. Use `--task` for one-off tasks, and reserve `backlog.yaml` for custom multi-task batches without Spec Kit that need per-task `acceptance_cmd` commands.
- **Windows `cmd.exe` nested quotes:** Avoid complex nested double-quoted inline scripts inside `acceptance_cmd` on Windows; prefer invoking a test runner (`pytest -q`, `dotnet test`) or a dedicated verification script file.
- **Python bytecode caching in sub-second retries:** Pass `-B` (`python -B ...`) when invoking short Python verification scripts in rapid retry loops so stale `.pyc` timestamps do not mask updated files.
