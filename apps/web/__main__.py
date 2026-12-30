"""Administração local e servidor HTTP local do EvoHarness Web."""

import argparse
import getpass
import json
import time
from pathlib import Path
from urllib.parse import urlsplit

from cheroot.wsgi import Server

from core.questions import parse_hook

from .server import add_user, connect, create_app, grant, reset_password, revoke


def read_password():
    password = getpass.getpass("Senha (mínimo de 12 caracteres): ")
    if len(password) < 12:
        raise ValueError("A senha precisa de pelo menos 12 caracteres.")
    if password != getpass.getpass("Repita a senha: "):
        raise ValueError("As senhas não coincidem. Nenhuma alteração foi gravada.")
    return password


def main():
    p = argparse.ArgumentParser(description="EvoHarness Web")
    p.add_argument("--home", type=Path, default=Path.home() / ".evoharness-web")
    p.add_argument("--origin", help="Origem HTTPS do proxy ou HTTP local")
    sub = p.add_subparsers(dest="cmd")
    for command in ("user", "reset-password"):
        sub.add_parser(command).add_argument("name")
    for name in ("grant", "revoke"):
        reg = sub.add_parser(name)
        reg.add_argument("user")
        reg.add_argument("project")
        if name == "grant":
            reg.add_argument("root", type=Path)
            reg.add_argument(
                "sources", type=Path, help="Catálogo JSON de fontes permitidas"
            )
    serve = sub.add_parser("serve")
    for parser in (p, serve):
        parser.add_argument(
            "--bind",
            default=argparse.SUPPRESS,
            help="IPv4 de escuta. Padrão 0.0.0.0 (todas as interfaces).",
        )
        parser.add_argument(
            "--port",
            default=argparse.SUPPRESS,
            type=int,
            help="Porta HTTP de 1 a 65535 (padrão 7443).",
        )
    serve.add_argument(
        "--question-hook",
        help="Notificador local adicional. Lista JSON de argumentos, evento v1 pela entrada padrão.",
    )
    backup = sub.add_parser("backup")
    backup.add_argument("output", type=Path)
    clear = sub.add_parser("reconcile")
    clear.add_argument("run")
    clear.add_argument("--confirmed-inactive", required=True, action="store_true")
    args = p.parse_args()
    if hasattr(args, "port") and not 1 <= args.port <= 65535:
        p.error("--port deve estar entre 1 e 65535.")
    root = args.home.resolve()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    bind = getattr(args, "bind", "0.0.0.0")
    if args.origin:
        if bind not in ("0.0.0.0", "127.0.0.1"):
            p.error("Use --bind sem --origin para acesso direto.")
        bind = "127.0.0.1"
        direct = None
    else:
        direct = bind
        port = getattr(args, "port", None)
        args.origin = (
            "http://localhost"
            if port == 80
            else f"http://localhost:{7443 if port is None else port}"
        )
    try:
        app = create_app(root / "web.sqlite", args.origin, bind=direct)
    except ValueError as exc:
        p.error(str(exc))
    if args.cmd in ("user", "reset-password"):
        action = add_user if args.cmd == "user" else reset_password
        try:
            action(app, args.name, read_password())
        except ValueError as exc:
            p.error(str(exc))
    elif args.cmd == "grant":
        grant(
            app,
            args.user,
            args.project,
            args.root,
            json.loads(args.sources.read_text(encoding="utf-8-sig")),
        )
    elif args.cmd == "revoke":
        revoke(app, args.user, args.project)
    elif args.cmd == "backup":
        import sqlite3

        args.output.touch(mode=0o600, exist_ok=False)
        with connect(app) as src, sqlite3.connect(args.output) as dst:
            src.backup(dst)
            dst.execute("DELETE FROM sessions")
            dst.execute("DELETE FROM previews")
            assert dst.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    elif args.cmd == "reconcile":
        with connect(app) as db:
            if not db.execute(
                "UPDATE runs SET status='unverified',ended=? WHERE id=? AND status='unknown'",
                (time.time(), args.run),
            ).rowcount:
                p.error("Rodada indisponível para reconciliação.")
    else:
        app.config["QUESTION_HOOK"] = getattr(args, "question_hook", None)
        try:
            parse_hook(app.config["QUESTION_HOOK"])
        except ValueError as exc:
            p.error(str(exc))
        url = urlsplit(args.origin)
        port = getattr(args, "port", None)
        if port is None:
            port = (url.port or 80) if url.scheme == "http" else 7443
        if not 1 <= port <= 65535 or (
            url.scheme == "http" and port != (url.port or 80)
        ):
            p.error("Confira a porta interna e a origem local.")
        with connect(app) as db:
            if not db.execute("SELECT 1 FROM users").fetchone():
                try:
                    add_user(app, input("Primeiro usuário: ").strip(), read_password())
                except ValueError as exc:
                    p.error(str(exc))
        server = Server((bind, port), app, numthreads=8)
        server.prepare()
        try:
            with connect(app) as db:
                db.execute("UPDATE runs SET status='unknown' WHERE ended IS NULL")
                db.execute("DELETE FROM previews")
            print(
                "EvoHarness Web",
                args.origin if direct is None else f"http://{bind}:{port}",
                flush=True,
            )
            server.serve()
        finally:
            server.stop()


if __name__ == "__main__":
    main()
