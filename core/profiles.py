"""Configuração local dos agentes por etapa. Não invoca o modelo."""
import hashlib
import json
import re
import subprocess
from pathlib import Path

import yaml

from core.config_schema import validate_config_schema
from core.locale import DEFAULT_LOCALE, LANGUAGE_DEFAULTS, agent_languages, select_locale, tr
from core.redaction import redact
from core.validation_defaults import detect_verify_suite

PHASES = {"planning": "planning_agent_cmd", "test": "test_agent_cmd", "implementation": "agent_cmd"}
CONFIG = ".harness/config.yaml"


def read_config(repo):
    path = repo / CONFIG
    if path.resolve() != path:
        raise ValueError("Configuração fora do projeto")
    if not path.exists():
        return {}
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8-sig"))
    except yaml.YAMLError:
        raise ValueError("YAML inválido") from None
    if not isinstance(data, dict):
        raise ValueError("Configuração YAML inválida")
    validate_config_schema(data)
    return data


def display_command(cmd):
    if not cmd:
        return None
    if not isinstance(cmd, str):
        raise ValueError("Comando inválido")
    return redact(re.sub(r"(?i)(--?[\w-]*(?:token|key|pass\w*|secret|auth\w*)[\w-]*)(?:=|\s+)(?:\"[^\"]*\"|'[^']*'|\S+)", r"\1 [redigido]", cmd))


def inventory(repo, config=None):
    repo = Path(repo).resolve(strict=True)
    if not repo.is_dir():
        raise ValueError("Projeto inválido")
    root = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=repo,
                          capture_output=True, text=True, encoding="utf8")
    config = read_config(repo) if config is None else config
    phases = {}
    for role, key in PHASES.items():
        source = key if config.get(key) else "agent_cmd"
        cmd = display_command(config.get(source))
        def option(flag):
            found = re.search(rf"(?:^|\s)--{flag}(?:=|\s+)([A-Za-z0-9_./:-]+)(?:\s|$)", cmd or "")
            return found[1] if found else None
        phases[role] = dict(command=cmd, source=source if cmd else None,
                            model=option("model"), profile=option("agent"))
    for role, row in phases.items():
        # Um comando herdado com outro papel não equivale ao perfil da etapa.
        row["dedicated"] = bool(row["profile"]) and (row["source"] == PHASES[role] or
                                                       row["profile"] in (NAMES[role], NAMES[role]+"-local"))
    active = sum(row["dedicated"] for row in phases.values())
    folders = {}
    for key, candidates in (("test_dir", ("tests", "tests/acceptance", "tests/unit", "tests/integration")), ("product_dir", ("src","app","lib","server","public","packages"))):
        folders[key] = [folder for folder in candidates if (repo/folder).is_dir() and not (repo/folder).is_symlink()]
    return dict(repo=str(repo), active_profiles=active, folders=folders, git_root=root.stdout.strip() or None, config=str(repo / CONFIG),
                phases=phases, verify_suite=display_command(config.get("verify_suite")))


VERSION = 1
NAMES = {"planning": "evo-planner", "test": "evo-qa", "implementation": "evo-developer"}


def language_questions(config):
    current = agent_languages(config.get("agent_language", {}))
    current["locale"] = select_locale(config.get("locale", DEFAULT_LOCALE))
    labels = {
        "locale": (tr("Qual idioma usar com você?", "Which language should the CLI use?"),
                   tr("Define mensagens da CLI e explicações do agente.", "Sets CLI messages and agent explanations.")),
        "working": (tr("Qual idioma usar no trabalho técnico?", "Which technical working language?"),
                    tr("Orienta o planejamento e a análise. O modelo controla o raciocínio interno.",
                       "Guides planning and analysis. Internal reasoning depends on the model.")),
        "documentation": (tr("Qual idioma usar na documentação?", "Which documentation language?"),
                          tr("Orienta novos comentários e documentação.", "Guides new comments and documentation.")),
        "code": (tr("Como nomear novos identificadores?", "How should new identifiers be named?"),
                 tr("Vale apenas para nomes livres. Contratos explícitos prevalecem.",
                    "Only affects unspecified names. Explicit contracts take precedence.")),
    }
    result = []
    for key, (title, help_text) in labels.items():
        choices = {"pt-BR": tr("Usar português brasileiro", "Use Brazilian Portuguese"),
                   "en": tr("Usar inglês", "Use English")}
        if key in ("code", "documentation"):
            choices["project"] = tr("Seguir as convenções do projeto", "Follow project conventions")
        recommended = LANGUAGE_DEFAULTS.get(key, DEFAULT_LOCALE)
        result.append(dict(id=key, title=title, help=help_text + tr(
            f" Recomendado: {recommended}.", f" Recommended: {recommended}."), current=current[key],
            default=current[key], options=choices, when={}, validation="choice"))
    return result


def questions(info, capabilities):
    result = []

    def ask(key, title, why, default, options=None, when=None, rule="text", current=None):
        result.append(dict(id=key, title=title, help=why, default=default, current=current,
                           options=options or {}, when=when or {}, validation=rule))

    enabled = capabilities["profiles"] is True
    tools = {"keep": tr("Manter comandos atuais", "Keep current commands"),
             "custom": tr("Usar comando próprio sem garantias de perfil", "Use custom command without profile guarantees")}
    if enabled:
        tools["opencode"] = tr("Gerenciar perfis OpenCode locais", "Manage local OpenCode profiles")
    existing = info["phases"]["implementation"]["command"]
    count = info["active_profiles"]
    missing = ", ".join(NAMES[k] for k,row in info["phases"].items() if not row["dedicated"])
    managed = enabled and (not existing or existing.startswith("opencode "))
    hint = tr(f"{count}/3 etapas com perfil explícito. keep preserva os comandos.",
              f"{count}/3 phases with an explicit profile. keep preserves existing commands.")
    if missing and managed:
        hint += tr(f" Escolha opencode para configurar {missing}.", f" Choose opencode to configure {missing}.")
    if not enabled:
        hint += tr(" Confira se OpenCode v2 está no PATH ou use custom.",
                   " Check OpenCode v2 is on PATH or use custom.")
    ask("tool", tr("Qual ferramenta vai chamar o modelo?", "Which tool will call the model?"),
        hint, "opencode" if managed and missing else "keep" if existing else "custom", tools, current=existing)
    ask("custom", tr("Qual comando deve implementar a tarefa?", "Which command implements the task?"),
        tr("Inclua {prompt_file}. As outras etapas herdam esse comando se não tiverem comando próprio.",
           "Include {prompt_file}. Other phases inherit it unless overridden."), "",
        when={"tool": "custom"}, rule="command")
    for role, name in NAMES.items():
        effect = {
            "planning": tr("Planejar sem editar arquivos", "Plan without editing files"),
            "test": tr("Criar testes sem editar o produto", "Write tests without editing the product"),
            "implementation": tr("Editar somente o produto autorizado", "Edit only authorized product files"),
        }[role]
        phase = info["phases"][role]
        ask(role, tr(f"Ativar {name}?", f"Enable {name}?"), effect,
            "keep" if phase["dedicated"] or (phase["command"] and not phase["command"].startswith("opencode ")) else "enable",
            {"enable": effect, "keep": tr("Usar o comando efetivo sem perfil novo", "Use effective command without a new profile")},
            {"tool": "opencode"}, current=phase["command"])
        ask(role + "_model", tr(f"Qual modelo para {name}?", f"Which model for {name}?"),
            tr("Use provedor/modelo ou deixe vazio para herdar o modelo. O provedor recebe o contexto da etapa. O identificador não confirma se a execução é local ou remota. Confira o endereço do provedor e a tarifa. Custo desconhecido.",
               "Enter provider/model or leave blank to inherit. The provider receives phase context. Local or remote execution and cost are unknown. Check the provider endpoint and price."),
            phase["model"] or "", when={role: "enable"}, rule="model", current=phase["model"])
        if local_path(Path(info["repo"]), profile_path(name)).exists():
            ask(role + "_collision", tr(f"Já existe {name}. Como proceder?", f"{name} already exists. What next?"),
                tr("A decisão vale se o conteúdo divergir.", "Applies if the contents differ."), "keep",
                {"keep":tr("Preservar perfil e comando", "Preserve profile and command"),
                 "rename":tr("Criar com sufixo -local", "Create with -local suffix"),
                 "replace":tr("Substituir com backup", "Replace with backup")}, when={role:"enable"})
    for key, role, folder in (("test_dir", "test", "tests"), ("product_dir", "implementation", "src")):
        detected = info["folders"][key]
        folder = detected[0] if detected else folder
        hint = tr("Pastas encontradas", "Detected folders") + " — " + (", ".join(detected) or "—")
        ask(key, tr(f"Onde {NAMES[role]} pode editar?", f"Where can {NAMES[role]} edit?"),
            hint + ". " + tr("Caminho relativo. A escrita fica restrita a essa pasta.", "Relative path. Writes are limited to this folder."),
            folder, when={role: "enable"}, rule=key)
    ask("suite", tr("Como validar a entrega?", "How should changes be verified?"),
        tr("O aceite verifica a tarefa. A regressão detecta quebras anteriores. Manter preserva o YAML e a descoberta automática.",
           "Acceptance checks the task. Regression detects breakage. Keep preserves YAML and automatic discovery."),
        "keep", {"keep": tr("Manter", "Keep"), "set": tr("Definir comando de regressão", "Set regression command")},
        current=info["verify_suite"])
    ask("verify_suite", tr("Qual comando de regressão?", "Which regression command?"),
        tr("Será executado durante a validação.", "Runs during validation."), "", when={"suite": "set"}, rule="required")
    return result


def visible(q, values):
    return all(values.get(k) == v for k, v in q["when"].items())


def validate(q, value):
    key = q["id"]
    if not isinstance(value, str) or any(ord(c) < 32 for c in value):
        raise ValueError(key)
    rule = q["validation"]
    if q["options"] and value not in q["options"]:
        raise ValueError(f"{key}: {', '.join(q['options'])}")
    if rule == "model" and value and not re.fullmatch(r"[\w.-]+/[\w./:-]+", value, re.ASCII):
        raise ValueError(f"{key}: provider/model")
    if rule in ("test_dir", "product_dir"):
        parts = value.split("/")
        if (not all(re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_.-]*", s) and not s.endswith(".") for s in parts)
                or (rule == "test_dir") != (parts[0].lower() == "tests")
                or parts[0].lower() in {"specs","test","__tests__"}):
            raise ValueError(f"{key}: tests / src")
    if rule == "command" and "{prompt_file}" not in value:
        raise ValueError(key + ": {prompt_file}")
    if rule == "required" and not value.strip():
        raise ValueError(key)


def interview(schema, read=input, write=print, initial=None):
    answers = {}
    previous = dict(initial or {})
    stack = []
    index = 0
    while index < len(schema):
        q = schema[index]
        if not visible(q, answers):
            index += 1
            continue
        key = q["id"]
        write(q["title"] + "\n" + q["help"])
        write(tr("Atual", "Current") + " = " + str(q.get("current") or "—"))
        for option, effect in q["options"].items():
            write(f"  {option} — {effect}")
        default = previous.get(key, q["default"])
        try:
            raw = read(f"{key} [{display_command(default) or '—'}] (/back, /cancel) > ").strip()
        except EOFError:
            return None
        if raw == "/cancel":
            return None
        if raw == "/back":
            if stack:
                index = stack.pop()
                prev = schema[index]["id"]
                previous[prev] = answers.pop(prev)
            continue
        value = raw or default
        try:
            validate(q, value)
        except ValueError as exc:
            write(tr("Resposta inválida", "Invalid answer") + f" ({exc})")
            continue
        answers[key] = value
        write(q["options"].get(value) or display_command(value) or tr("Herdado", "Inherited"))
        stack.append(index)
        index += 1
    return answers


def show_plan(plan):
    print(tr("Projeto", "Project"), plan["repo"], plan["config"])
    for phase, row in plan["phases"].items():
        print(f"{phase} — {row['command'] or '—'} ({row['source'] or '—'})")
    print(tr("Regressão", "Regression"), plan.get("verify_suite") or plan.get("detected_suite") or plan.get("warning"))
    for role, folder in plan["permissions"].items():
        print(role, folder)
    print(tr("Revise e faça commit dos perfis antes de usar --isolated.", "Review and commit profiles before using --isolated."))
    for file in plan["files"]:
        print(file["action"], file["path"], json.dumps(file.get("fields", {}), ensure_ascii=False))


def configure(args):
    from adapters.opencode import capabilities

    repo = args.repo.resolve()
    if (args.metrics or args.check) and (args.apply or args.answers or args.revision or (args.metrics and args.check)):
        raise ValueError("Use --metrics ou --check separadamente.")
    if args.metrics:
        print(json.dumps(dict(contract_version=VERSION, groups=metrics(repo)),indent=2))
        return 0
    if args.check:
        print(json.dumps(dict(contract_version=VERSION, **diagnose(repo)), indent=2))
        return 0
    use_skills = getattr(args, "skills", False)
    if use_skills and args.languages:
        raise ValueError("Use --skills e --languages separadamente.")
    revision = snapshot(repo, use_skills)
    info = inventory(repo)
    caps = capabilities()
    if use_skills:
        from core.skill_policy import questions as skill_questions
        schema = skill_questions(repo, read_config(repo))
    else:
        schema = language_questions(read_config(repo)) if args.languages else questions(info, caps)
    if args.revision and args.revision != revision:
        raise ValueError("O projeto mudou. Refaça a prévia.")
    if args.json and args.apply and not args.revision:
        raise ValueError("Informe --revision com a revisão da prévia.")
    if args.json and not args.answers and not args.apply:
        print(json.dumps(dict(contract_version=VERSION, revision=revision, inventory=info,
                              capabilities=caps, questions=schema)))
        return 0
    if not args.json:
        print(tr("Raiz Git", "Git root"), info["git_root"] or "—", info["config"])
    if args.non_interactive or args.answers or args.json:
        import sys
        if not args.answers:
            raise ValueError(tr("Forneça --answers arquivo.json ou --answers -.", "Supply --answers file.json or --answers -."))
        supplied = json.load(getattr(sys.stdin, "buffer", sys.stdin)) if args.answers == "-" else json.loads(Path(args.answers).read_text(encoding="utf-8-sig"))
        answers = resolve(schema, supplied)
        plan = apply_plan(repo, answers, revision) if args.apply else preview(repo, answers)
        if args.json:
            print(json.dumps(dict(contract_version=VERSION, revision=revision, plan=plan)))
        else:
            show_plan(plan)
            if plan.get("backup"):
                print("Backup", plan["backup"])
        return 0
    initial = None
    while True:
        answers = interview(schema, initial=initial)
        if answers is None:
            return 0
        plan = preview(repo, answers)
        show_plan(plan)
        action = input(tr("Aplicar [yes], voltar [/back] ou cancelar [Enter]? ", "Apply [yes], back [/back] or cancel [Enter]? "))
        if action == "yes":
            result = apply_plan(repo, answers, revision)
            print(tr("Configuração aplicada", "Configuration applied"), result.get("backup", ""))
        if action != "/back":
            return 0
        initial = answers


def resolve(schema, supplied):
    if not isinstance(supplied, dict):
        raise ValueError("answers")
    values = {}
    for q in schema:
        if visible(q, values):
            key = q["id"]
            value = supplied.get(key, q["default"])
            validate(q, value)
            values[key] = value
    if supplied.keys() - values.keys():
        raise ValueError(tr("Há campos desconhecidos ou inativos.", "Unknown or inactive fields."))
    return values


def local_path(repo, name):
    path = repo / name
    if not path.is_relative_to(repo) or path.resolve() != path or path.is_symlink():
        raise ValueError(f"Caminho fora do projeto: {name}")
    return path


def updated_yaml(raw, changes):
    # Trocar somente os valores escalares para preservar comentários e comandos personalizados.
    text = raw.decode("utf8")
    if not text:
        return yaml.safe_dump({"config_schema_version": 1, **changes}, sort_keys=False, allow_unicode=True).encode()
    tree = yaml.compose(text, Loader=yaml.SafeLoader)
    if not isinstance(tree, yaml.MappingNode) or tree.flow_style:
        raise ValueError("Use YAML em bloco / Use block YAML")
    pending = dict(changes)
    patches = []
    for key, value in tree.value:
        if key.value == "skill_policy" and key.value in pending and isinstance(value,yaml.MappingNode):
            end = value.end_mark.index if value.flow_style else max(
                token.end_mark.index for token in yaml.scan(text)
                if value.start_mark.index <= token.start_mark.index < value.end_mark.index
                and not isinstance(token, yaml.BlockEndToken))
            patches.append((key.end_mark.index, end, ": " + json.dumps(pending.pop(key.value))))
            continue
        if key.value == "agent_language" and key.value in pending and isinstance(value, yaml.MappingNode):
            policy = pending.pop(key.value)
            if value.flow_style:
                patches.append((value.start_mark.index, value.end_mark.index, json.dumps(policy)))
                continue
            existing = set()
            for field, node in value.value:
                existing.add(field.value)
                patches.append((node.start_mark.index, node.end_mark.index, json.dumps(policy[field.value])))
            nl = "\r\n" if "\r\n" in text else "\n"
            extra = "".join(f"{' ' * value.start_mark.column}{k}: {v}{nl}" for k,v in policy.items() if k not in existing)
            if extra:
                pos = value.start_mark.index - value.start_mark.column
                patches.append((pos, pos, extra))
            continue
        if key.value in pending:
            if not isinstance(value, yaml.ScalarNode) or value.start_mark.line != value.end_mark.line:
                raise ValueError(key.value)
            patches.append((value.start_mark.index, value.end_mark.index, json.dumps(pending.pop(key.value))))
    for start, end, replacement in sorted(patches, reverse=True):
        text = text[:start] + replacement + text[end:]
    nl = "\r\n" if "\r\n" in text else "\n"
    for name, value in pending.items():
        if not text.endswith("\n"):
            text += nl
        text += f"{name}: {json.dumps(value)}{nl}"
    if yaml.safe_load(text) != {**yaml.safe_load(raw), **changes}:
        raise ValueError("YAML incompatível / Unsupported YAML")
    return text.encode()


def profile_path(name):
    return f".opencode/agents/{name}.md"


def prepare(repo, answers):
    from adapters.profile_files import command, render
    repo = Path(repo).resolve()
    config = read_config(repo)
    changes, files, permissions = {}, {}, {}
    if "skill_mode" in answers:
        from core.skill_policy import policy_from_answers
        changes["skill_policy"] = policy_from_answers(repo, answers)
        answers = {"tool":"keep","suite":"keep"}
    if "working" in answers:
        changes["locale"] = select_locale(answers["locale"])
        changes["agent_language"] = agent_languages({k: answers[k] for k in LANGUAGE_DEFAULTS})
        answers = {"tool": "keep", "suite": "keep"}
    if answers["tool"] == "custom":
        changes["agent_cmd"] = answers["custom"]
    if answers["suite"] == "set":
        changes["verify_suite"] = answers["verify_suite"]
    if answers["tool"] == "opencode":
        for role, key in PHASES.items():
            if answers.get(role) != "enable":
                continue
            folder = answers.get({"test":"test_dir","implementation":"product_dir"}.get(role))
            name = NAMES[role]
            content = render(role, folder).encode()
            target = profile_path(name)
            path = local_path(repo, target)
            if path.exists() and path.read_bytes() != content:
                decision = answers.get(role + "_collision", "keep")
                if decision == "keep":
                    continue
                if decision == "rename":
                    name += "-local"
                    target = profile_path(name)
                    path = local_path(repo, target)
                    if path.exists() and path.read_bytes() != content:
                        raise ValueError(f"Perfil existente: {target}")
                elif decision != "replace":
                    raise ValueError(target)
            files[target] = content
            permissions[role] = folder or "read-only"
            changes[key] = command(name, answers[role + "_model"])
        if "agent_cmd" in changes:
            for key in ("planning_agent_cmd", "test_agent_cmd"):
                if key not in changes and not config.get(key):
                    changes[key] = config.get("agent_cmd") or 'opencode run --standalone < "{prompt_file}"'
    effective = {**config, **changes}
    if not effective.get("agent_cmd") and not {"agent_language","skill_policy"}.intersection(changes):
        raise ValueError(tr("Escolha um comando de implementação.", "Choose an implementation command."))
    info = inventory(repo, effective)
    info["permissions"] = permissions
    if not info["verify_suite"]:
        cmd, warning = detect_verify_suite(repo)
        info.update(detected_suite=display_command(cmd), warning=warning)
    changes = {k:v for k,v in changes.items() if v != config.get(k)}
    fields = {k: dict(before=config.get(k), after=v) if k in ("agent_language","skill_policy")
              else dict(before=display_command(config.get(k)), after=display_command(v)) for k,v in changes.items()}
    if changes:
        cfg = local_path(repo, CONFIG)
        files[CONFIG] = updated_yaml(cfg.read_bytes() if cfg.exists() else b"", changes)
    info["files"] = []
    writes = {}
    for name, content in files.items():
        path = local_path(repo, name)
        before = path.read_bytes() if path.exists() else None
        if before != content:
            writes[path] = (before, content)
            info["files"].append(dict(path=name, action="update" if before is not None else "create",
                                      fields=fields if name == CONFIG else {}))
    return info, writes


def preview(repo, answers):
    return prepare(repo, answers)[0]




def snapshot(repo, skills=False):
    result = {}
    if skills:
        from core.skill_policy import catalog
        result["skills"] = {key:item[0] for key,item in catalog(repo).items()}
    for key in [CONFIG, *(profile_path(name + suffix) for name in NAMES.values() for suffix in ("","-local"))]:
        path = local_path(repo, key)
        result[key] = hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None
    return hashlib.sha256(json.dumps([str(repo),result], sort_keys=True).encode()).hexdigest()


def apply_plan(repo, answers, revision=None):
    from core.harness_files import write_snapshot, project_run_lock
    from uuid import uuid4
    repo = Path(repo).resolve()
    use_skills = "skill_mode" in answers
    expected = revision or snapshot(repo, use_skills)
    info, writes = prepare(repo, answers)
    if not writes and snapshot(repo, use_skills) == expected:
        return info
    backup = ".harness/backups/" + uuid4().hex
    saved = []
    with project_run_lock(repo):
        if snapshot(repo, use_skills) != expected:
            raise ValueError(tr("O projeto mudou. Refaça a prévia.", "Project changed. Preview again."))
        try:
            for path, (before, content) in writes.items():
                key = path.relative_to(repo).as_posix()
                local_path(repo, key)
                if before is not None:
                    copy = local_path(repo, backup + "/" + key)
                    copy.parent.mkdir(parents=True, exist_ok=True)
                    write_snapshot(copy, before)
                    info["backup"] = backup
                path.parent.mkdir(parents=True, exist_ok=True)
                if (path.read_bytes() if path.exists() else None) != before:
                    raise ValueError(tr("Arquivo alterado", "Changed file") + f": {key}")
                write_snapshot(path, content)
                saved.append((path, before, content))
        except BaseException:
            for path, before, content in reversed(saved):
                if path.resolve() == path and path.is_file() and path.read_bytes() == content:
                    if before is None:
                        path.unlink()
                    else:
                        write_snapshot(path, before)
            raise
    return info

def diagnose(repo):
    from adapters.opencode import capabilities
    info = inventory(repo)
    info["capabilities"] = caps = capabilities()
    info["last_refusals"] = []
    history = local_path(Path(repo).resolve(), ".harness/run_log.json")
    if history.is_file():
        try:
            run = json.loads(history.read_text(encoding="utf-8-sig"))
            for result in run["results"]:
                for attempt in result["attempts"]:
                    events = attempt.get("permission_events", [])
                    if not events and attempt.get("permission_denials"):
                        events = [dict(path=None, rule=None, action="edit", profile=attempt.get("agent_profile"),
                                       guidance="Registro antigo sem caminho ou regra.", count=attempt["permission_denials"])]
                    for event in events:
                        info["last_refusals"].append(dict(event, task=result.get("task_id"),
                            phase=attempt.get("phase"), attempt=attempt.get("attempt")))
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            info["history_warning"] = "Histórico indisponível."

    for role, row in info["phases"].items():
        name = row["profile"]
        row["issues"] = issues = []
        if not row["command"]:
            issues.append("Configure agent_cmd.")
        if not (row["command"] or "").startswith("opencode "):
            row["verification"] = "external"
            continue
        if not caps["profiles"]:
            issues.append("Confira a instalação do OpenCode v2 no PATH.")
        if not name:
            issues.append(f"Sem perfil explícito. Use configure para escolher {NAMES[role]}.")
            continue
        if not row["dedicated"]:
            issues.append(f"Perfil herdado de agent_cmd. Confira se a etapa requer {NAMES[role]}.")
        if not re.fullmatch(r"[\w-]+", name):
            issues.append("Confira o nome do perfil local.")
            continue
        row["path"] = key = profile_path(name)
        path = local_path(repo,key)
        if not path.is_file():
            issues.append(f"Perfil ausente em {key}. Revise a configuração local.")
            continue
        try:
            header = yaml.safe_load(path.read_text(encoding="utf8").split("---",2)[1])
            rules = header["permissions"]
            if not isinstance(rules,list) or not all(isinstance(rule,dict) for rule in rules):
                raise ValueError()
        except (IndexError, TypeError, KeyError, ValueError, yaml.YAMLError):
            issues.append("Permissões desconhecidas. Confira o cabeçalho do perfil.")
            continue
        row["rules"] = [dict(action=r.get("action"), resource=r.get("resource"), effect=r.get("effect"),
                             guidance="Confira a etapa e o caminho antes de rever a regra." if r.get("effect")=="deny" else "")
                        for r in rules]
        if info["git_root"] and subprocess.run(["git","status","--porcelain","--ignored","--",key],
                                                cwd=repo,capture_output=True).stdout:
            issues.append("Revise e faça commit do perfil antes de usar --isolated.")
    return info


def metrics(repo):
    groups = {}
    for path in sorted((repo/".harness/runs").glob("*.json")):
        for task in json.loads(path.read_text(encoding="utf8"))["results"]:
            calls = [a for a in task["attempts"] if a.get("agent_called",True)]
            if not calls:
                continue
            key = tuple(sorted(set((a["phase"],a.get("agent_profile") or "?",
                                    a.get("reported_model") or a.get("configured_model") or "?") for a in calls)))
            row = groups.setdefault(key,dict(phases=key,approved=0,tasks=0,calls=0,duration_sec=0,tokens=0,cost=0))
            row["tasks"] += 1
            row["approved"] += task["status"]=="PASSED"
            row["calls"] += len(calls)
            for a in calls:
                for field in ("duration_sec","tokens","cost"):
                    if row[field] is not None:
                        row[field] = None if a.get(field) is None else row[field]+a[field]
    for row in groups.values():
        row["per_approval"] = {k:row[k]/row["approved"] if row["approved"] and row[k] is not None else None
                               for k in ("duration_sec","calls","tokens","cost")}
    return list(groups.values())
