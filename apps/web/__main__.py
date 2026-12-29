"""Administração local e servidor HTTPS do EvoHarness Web."""

import argparse
import getpass
import json
import time
from pathlib import Path
from urllib.parse import urlsplit

from cheroot.ssl.builtin import BuiltinSSLAdapter
from cheroot.wsgi import Server

from .server import add_user, connect, create_app, grant, revoke


def main():
    p = argparse.ArgumentParser(description="EvoHarness Web")
    p.add_argument("--home", type=Path, default=Path.home() / ".evoharness-web")
    p.add_argument("--origin", default="http://localhost:7443")
    sub = p.add_subparsers(dest="cmd")
    user = sub.add_parser("user")
    user.add_argument("name")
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
    serve.add_argument("--bind", default="127.0.0.1")
    serve.add_argument("--cert")
    serve.add_argument("--key")
    backup = sub.add_parser("backup")
    backup.add_argument("output", type=Path)
    clear = sub.add_parser("reconcile")
    clear.add_argument("run")
    clear.add_argument("--confirmed-inactive", required=True, action="store_true")
    args = p.parse_args()
    root = args.home.resolve()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    app = create_app(root / "web.sqlite", args.origin)
    if args.cmd == "user":
        add_user(app, args.name, getpass.getpass("Senha (mínimo de 12 caracteres): "))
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
        bind = getattr(args, "bind", "127.0.0.1")
        cert, key = getattr(args, "cert", None), getattr(args, "key", None)
        url = urlsplit(args.origin)
        if url.scheme == "http":
            if bind != "127.0.0.1" or cert or key:
                p.error(
                    "O modo de desenvolvimento somente aceita localhost sem certificado."
                )
            print(
                "Desenvolvimento local. Use HTTPS com certificado para acesso remoto."
            )
        elif not (cert and key):
            p.error("Informe --cert e --key para acesso remoto.")
        with connect(app) as db:
            if not db.execute("SELECT 1 FROM users").fetchone():
                add_user(
                    app,
                    input("Primeiro usuário: ").strip(),
                    getpass.getpass("Senha (mínimo de 12 caracteres): "),
                )
        server = Server((bind, url.port or 443), app, numthreads=8)
        if cert:
            server.ssl_adapter = BuiltinSSLAdapter(cert, key)
        server.prepare()
        try:
            with connect(app) as db:
                db.execute("UPDATE runs SET status='unknown' WHERE ended IS NULL")
                db.execute("DELETE FROM previews")
            print("EvoHarness Web", args.origin, flush=True)
            server.serve()
        finally:
            server.stop()


if __name__ == "__main__":
    main()
