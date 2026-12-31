"""Política local de retenção. A Web recebe somente valores revisados."""
import hashlib
import json
from pathlib import Path
import time

from core.harness_files import write_snapshot


def validate(policy):
    if (not isinstance(policy, dict) or set(policy) != {"version", "days", "backups"}
            or any(type(n) is not int or not 0 <= n <= 1000000 for n in policy.values())
            or policy["version"] != 1):
        raise ValueError("Política inválida. Use valores inteiros de 0 a 1000000.")
    return policy


def read(file):
    try:
        return validate(json.loads(file.read_text(encoding="utf8")))
    except FileNotFoundError:
        return {"version": 1, "backups": 10, "days": 0}


def configure(args):
    file = args.home.resolve() / "retention.json"
    current = read(file)
    proposed = validate({**current, **{k: getattr(args, k) for k in ("days", "backups")
                                      if getattr(args, k) is not None}})
    revision = hashlib.sha256(json.dumps([current, proposed], sort_keys=True).encode()).hexdigest()
    if args.apply:
        if args.apply != revision:
            raise ValueError("A política ou a proposta mudou. Revise novamente.")
        file.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        write_snapshot(file, json.dumps(proposed))
    print(json.dumps(dict(version=1, current=current, proposed=proposed, revision=revision,
                          applied=bool(args.apply), recommended=dict(days=90, backups=10),
                          effect="Todos os projetos. Após cada execução, remova histórico encerrado além dos dias. "
                                 "Ao salvar perfil, remova as cópias excedentes. Zero desativa cada limpeza. "
                                 "Revise alterando os valores. Sem --apply nada muda.")))


def policy(app):
    try:
        return read(Path(app.config["DATABASE"]).with_name("retention.json"))
    except (ValueError, OSError):
        return dict(version=1, backups=0, days=0, invalid=True)


def prune(app, db):
    days = policy(app)["days"]
    if not days:
        return
    cutoff = time.time() - days * 86400
    db.execute("ATTACH DATABASE ? AS inbox", (app.config["QUESTIONS"],))
    db.execute("DELETE FROM inbox.questions_v1 WHERE run IN (SELECT id FROM runs WHERE ended < ?)", (cutoff,))
    db.execute("DELETE FROM timelines WHERE run IN (SELECT id FROM runs WHERE ended < ?)", (cutoff,))
    db.execute("DELETE FROM runs WHERE ended < ?", (cutoff,))
