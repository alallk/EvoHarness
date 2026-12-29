"""Perfis locais para OpenCode v2."""
import re

import yaml


def render(role, folder=None):
    instruction = {
        "planning": "Plan the supplied task. Read only. Return the requested structured plan. Do not edit files.",
        "test": "Write or repair only the requested black-box test. The harness runs validation. Do not modify production or specifications.",
        "implementation": "Implement the requested behavior only. Preserve tests, specification files and harness settings. Leave validation and Git to EvoHarness.",
    }[role]
    rules = [dict(action="*", resource="*", effect="deny")]
    rules.extend(dict(action=tool, resource="*", effect="allow") for tool in ("read","glob","grep"))
    for pattern in ("*.env", "*.env.*", ".env", ".env.*", "*.pem"):
        rules.append(dict(action="read", resource=pattern, effect="deny"))
    if role != "planning":
        parts = (folder or "").lower().split("/")
        if any(not re.fullmatch(r"[a-z0-9_][a-z0-9_.-]*", part) or part.endswith(".") for part in parts):
            raise ValueError("Invalid profile folder")
        if role == "implementation" and set(parts) & {"tests", "test", "__tests__", "specs"}:
            raise ValueError("Protected directory")
        if role == "test" and parts[0] != "tests":
            raise ValueError("Invalid test folder")
        rules.append(dict(action="edit", resource=f"{folder}/*", effect="allow"))
        for pattern in ("*.env", "*.env.*", "*.pem", "*/.git/*", "*/.harness/*", "*/specs/*", "*/.specify/*", "*/.specs/*"):
            rules.append(dict(action="edit", resource=pattern, effect="deny"))
        if role == "implementation":
            for pattern in ("*/tests/*","*/test/*","*/__tests__/*","*.test.*","*.spec.*","*/test_*","*_test.*"):
                rules.append(dict(action="edit", resource=pattern, effect="deny"))
    header = dict(description=instruction, mode="primary", permissions=rules)
    return "---\n" + yaml.safe_dump(header, sort_keys=False) + "---\n" + instruction + "\n"


def command(name, model=""):
    if not re.fullmatch(r"evo-[a-z0-9-]+", name) or (
        model and not re.fullmatch(r"[a-zA-Z0-9_][\w.-]*/[\w./:-]+", model, re.ASCII)
    ):
        raise ValueError("Invalid OpenCode profile or model")
    model_arg = f" --model {model}" if model else ""
    return f'opencode run --standalone --agent {name}{model_arg} < "{{prompt_file}}"'

def metadata(runner, output, session_id=""):
    import json
    import math
    def option(key):
        match = re.search(rf"(?:^|\s)--{key}(?:=|\s+)([a-zA-Z0-9_./:-]+)(?:\s|$)",getattr(runner,"command_template",""))
        return match[1] if match else None
    data = dict(agent_profile=option("agent"), configured_model=option("model"))
    evidence = denials(getattr(runner, "repo_path", None), data["agent_profile"], output or "", session_id)
    data["tool_activity"] = getattr(runner, "tool_activity", {})
    data.update(permission_events=evidence, permission_denials=len(evidence))
    for line in reversed((output or "").splitlines()):
        if '"usage"' not in line:
            continue
        try:
            usage = json.loads(line)["usage"]
            for key in ("tokens","cost"):
                value = usage[key] if isinstance(usage,dict) and key in usage else None
                if (type(value) is int or (key=="cost" and type(value) is float and math.isfinite(value))) and value>=0:
                    data[key]=value
            break
        except (ValueError, TypeError, KeyError, RecursionError):
            continue
    return data


def denials(repo, profile, output, session_id=""):
    from fnmatch import fnmatchcase
    from pathlib import Path
    from adapters.opencode import session_rejections

    events = []
    pending = None
    for line in output.splitlines():
        line = re.sub(r"\x1b\[[0-9;]*m", "", line).strip()
        failed = re.search(r"(?:^|✗\s+)(?:write|edit|read)\s+(.+?)\s+failed$", line, re.I)
        denied = re.search(r"permission denied:\s*([\w-]+)", line, re.I)
        if denied:
            events.append((denied[1].lower(), pending))
        pending = failed[1] if failed else None
    recorded = session_rejections(session_id)
    if recorded:
        events = recorded + events[len(recorded):]
    if not events:
        return []
    rules = []
    if repo and profile and re.fullmatch(r"[\w-]+",profile):
        file = Path(repo)/".opencode/agents"/(profile+".md")
        try:
            if file.resolve() == file and file.stat().st_size < 131072:
                header = yaml.safe_load(file.read_text(encoding="utf8").split("---",2)[1])
                if isinstance(header,dict) and isinstance(header.get("permissions"),list):
                    rules = header["permissions"]
        except (OSError, ValueError, IndexError, yaml.YAMLError):
            pass
    result = []
    for tool, path in events:
        action = "edit" if tool in ("write","patch") else str(tool)
        path = path.replace("\\","/") if isinstance(path,str) else None
        outside = False
        if path and repo:
            try:
                path = (Path(repo)/path).resolve().relative_to(Path(repo).resolve()).as_posix()
            except (ValueError, OSError, RuntimeError):
                outside = True
        match = None
        if path and not outside:
            for rule in rules:
                if (isinstance(rule,dict) and rule.get("action") in ("*", action)
                        and isinstance(rule.get("resource"),str)
                        and fnmatchcase(path,rule["resource"])):
                    match = {k:rule.get(k) for k in ("action","resource","effect")}
        if outside:
            guidance = "Use um caminho relativo dentro da worktree atual."
        elif not path:
            guidance = "Caminho indisponível. Confira a chamada da ferramenta no OpenCode."
        elif match and match["effect"]=="deny":
            allowed = [r["resource"] for r in rules if isinstance(r,dict) and r.get("action")==action
                       and r.get("effect")=="allow" and isinstance(r.get("resource"),str)]
            guidance = ("Confira o destino permitido " + ", ".join(allowed) + " e as exclusões."
                        if allowed else "Essa operação não está liberada neste perfil. Confira a etapa.")
        else:
            guidance = "A regra local não explica a recusa. Confira as permissões efetivas no OpenCode."
        result.append(dict(action=action,path=path,profile=profile,rule=match,guidance=guidance))
    return result
