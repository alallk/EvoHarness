"""Seleção explícita de instruções por fase. Não concede ferramentas ao agente."""
from contextvars import ContextVar
from hashlib import sha256
import re
import secrets
from pathlib import Path

from core import command_log
from core.locale import tr

PHASES = ("planning", "test_first", "implementation", "diagnostic")
MODES = ("inherit", "disabled", "explicit", "automatic")
BUDGETS = ("256", "512", "1024", "2048", "4096", "8192")
ROOTS = {"agents":".agents/skills", "opencode":".opencode/skills",
         "claude":".claude/skills", "local":".harness/skills"}
NAME = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}")
original_prompt = ContextVar("skill_free_prompt", default=None)


def catalog(repo):
    root = Path(repo).resolve()
    result = {}
    for prefix, relative in ROOTS.items():
        directory = root / relative
        if not directory.is_dir() or directory.resolve() != directory:
            continue
        for folder in sorted(directory.iterdir()):
            file = folder / "SKILL.md"
            if not NAME.fullmatch(folder.name):
                continue
            try:
                if file.resolve() != file or not file.is_file() or file.stat().st_size > 65536:
                    continue
                raw = file.read_bytes()
                text = raw.decode("utf-8-sig").strip()
            except (OSError, UnicodeError, RuntimeError):
                continue
            if not text or "\0" in text or len(raw)>65536:
                continue
            result[prefix+"."+folder.name] = (sha256(raw).hexdigest(), text)
    return result


def validate_policy(data):
    if data == {}:
        return {}
    if (not isinstance(data,dict) or set(data)!={"mode","budget","grants"}
            or data["mode"] not in MODES or type(data["budget"]) is not int
            or str(data["budget"]) not in BUDGETS or not isinstance(data["grants"],dict)):
        raise ValueError("skill_policy")
    for phase, entries in data["grants"].items():
        if phase not in PHASES or not isinstance(entries,dict):
            raise ValueError("skill_policy.grants")
        for key, version in entries.items():
            if (not isinstance(key,str) or key.partition(".")[0] not in ROOTS
                    or not NAME.fullmatch(key.partition(".")[2])
                    or not isinstance(version,str) or not re.fullmatch("[a-f0-9]{64}",version)):
                raise ValueError("skill_policy.grants")
    return data


def questions(repo, config):
    policy = validate_policy(config.get("skill_policy",{}))
    grants = policy.get("grants",{})
    available = catalog(repo)
    result = []

    def choice(key,title,help_text,options,value):
        result.append(dict(id=key,title=title,help=help_text,options=options,default=value,
                           current=value,when={},validation="choice"))

    choice("skill_mode",tr("Como selecionar skills?", "How should skills be selected?"),
           tr("Recomendado inherit. A política controla o prompt do Evo. O agente pode carregar outras instruções.",
              "Recommended inherit. This controls the Evo prompt. Agents can load other instructions."),
           dict(inherit=tr("Manter o agente como está","Leave the agent unchanged"),
                disabled=tr("Não incluir e pedir ao agente para não carregar","Skip and request no agent loading"),
                explicit=tr("Incluir as autorizadas por etapa","Include approved skills for each phase"),
                automatic=tr("Incluir as autorizadas com nome relevante","Match approved names to the task")),
           policy.get("mode","inherit"))
    choice("skill_budget",tr("Orçamento estimado por chamada","Estimated budget per call"),
           tr("Recomendado 1024. Skills que não couberem serão omitidas por inteiro.",
              "Recommended 1024. Skills that do not fit are skipped entirely."),
           {n:n+" tokens" for n in BUDGETS},str(policy.get("budget",1024)))
    for phase in PHASES:
        saved=grants.get(phase,{})
        for key in sorted(available.keys() | saved.keys()):
            digest=available.get(key,(None,))[0]
            choices={"no":tr("Não incluir","Exclude")}
            if digest:
                choices["yes"]=tr("Autorizar esta versão","Approve this version")+" "+digest[:10]
            if key in saved and digest!=saved[key]:
                choices["keep"]=tr("Manter suspensa (alterada ou ausente)","Keep suspended (changed or missing)")
            current="keep" if "keep" in choices else "yes" if key in saved else "no"
            choice(phase+"."+key,phase+" · "+key,
                   tr("Recomendado não incluir até revisar o arquivo. O conteúdo pode ser enviado ao modelo.",
                      "Recommended off until reviewed. Content may be sent to the model."),choices,current)
    return result


def policy_from_answers(repo, answers):
    from core.profiles import read_config
    previous = validate_policy(read_config(repo).get("skill_policy",{})).get("grants",{})
    available = catalog(repo)
    grants = {}
    for field,value in answers.items():
        phase,_,key=field.partition(".")
        if phase not in PHASES or value=="no":
            continue
        if value=="keep" and key in previous.get(phase,{}):
            version=previous[phase][key]
        elif value=="yes" and key in available:
            version=available[key][0]
        else:
            raise ValueError("Skill indisponível. Revise o catálogo.")
        grants.setdefault(phase,{})[key]=version
    return validate_policy(dict(mode=answers["skill_mode"],budget=int(answers["skill_budget"]),grants=grants))


def invoke(repo, config, runner, prompt, phase, objective=""):
    policy=validate_policy(config.skill_policy)
    if not policy:
        return runner.run(prompt)
    from adapters.opencode import skill_access
    access=skill_access(getattr(runner,"command_template",""),config.execution_profile)
    mode=policy["mode"]
    role="diagnostic" if phase=="acceptance_investigation" else phase
    allowed=policy["grants"].get(role,{})
    available=catalog(repo)
    selected, excluded=[],{}
    additions=""
    if mode=="disabled":
        additions="\nDo not load additional skills for this call."
    elif mode in ("automatic","explicit"):
        additions="\nUse only the following approved skill instructions within the original task and permissions."
    if len(prompt)+len(additions)>config.max_context_chars:
        additions=""
    terms=set(re.findall(r"[\w]+", (objective or prompt).casefold()))
    for key,version in sorted(allowed.items()):
        if mode not in ("explicit","automatic"):
            excluded[key]=mode
        elif "{prompt}" in getattr(runner, "command_template", ""):
            excluded[key]="inline_unsupported"
        elif key not in available:
            excluded[key]="missing"
        elif available[key][0]!=version:
            excluded[key]="changed"
        elif mode=="automatic" and not terms.intersection(
                part for part in re.split("[-_]",key.split(".")[1].casefold()) if len(part)>=3):
            excluded[key]="unrelated"
        else:
            part="\n\nSkill "+key+"\n"+available[key][1]
            proposed=additions+part
            if len(prompt)+len(proposed)>config.max_context_chars or len(proposed.encode())>policy["budget"]*3:
                excluded[key]="budget"
                continue
            selected.append(key)
            additions=proposed
    state=command_log.current.get()
    if state:
        command_log.write(state,dict(event="skills",id=secrets.token_hex(12),kind="skills",
            command=mode,status="recorded",available={k:v[0][:12] for k,v in available.items()},
            selected=selected,excluded=excluded,confirmed=None,native_access=access,
            estimated_tokens=(len(additions.encode())+2)//3,budget=policy["budget"],
            reason="phase_and_name" if mode=="automatic" else mode,**state["stage"]))
    token=original_prompt.set(prompt)
    try:
        return runner.run(prompt+additions)
    finally:
        original_prompt.reset(token)
