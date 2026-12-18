"""Administração pela linha de comandos (na VM: docker compose exec calssist python -m app.cli ...).

  python -m app.cli create-admin --email tu@exemplo.pt --name "Sebas"
  python -m app.cli invite [--email x@y.pt] [--days 7] [--note "Amigo"]
  python -m app.cli users
  python -m app.cli set-password --email tu@exemplo.pt
  python -m app.cli deactivate --email x@y.pt
  python -m app.cli audit [--limit 50]
  python -m app.cli pair-code --email tu@exemplo.pt     código de 6 dígitos para emparelhar um tracker
  python -m app.cli devices                             lista os trackers
  python -m app.cli revoke-device --id trk-XXXXXXXX
  python -m app.cli gen-master-key                      gera um valor para CALSSIST_MASTER_KEY
  python -m app.cli recompute-metrics                   recalcula as métricas de todos os treinos (depois de mudar o cálculo)

As palavras-passe pedem-se sem eco (getpass), nunca como argumento: não ficam no histórico da shell.
"""
from __future__ import annotations

import argparse
import getpass
import sys

from sqlalchemy import select

from .db import session_scope
from .models import AuditLog, Device, User, utcnow
from .routers.admin import create_invite
from .routers.devices import create_pairing_code
from .security.passwords import hash_password, password_problems
from .security.sessions import revoke_all


def _ask_password(email: str, name: str) -> str:
    while True:
        p1 = getpass.getpass("Palavra-passe: ")
        problems = password_problems(p1, email=email, name=name)
        if problems:
            print("\n".join(f"  - {p}" for p in problems))
            continue
        if getpass.getpass("Repete: ") != p1:
            print("  - Não são iguais.")
            continue
        return p1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m app.cli")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("create-admin")
    a.add_argument("--email", required=True)
    a.add_argument("--name", required=True)
    i = sub.add_parser("invite")
    i.add_argument("--email")
    i.add_argument("--note")
    i.add_argument("--days", type=int, default=7)
    sub.add_parser("users")
    sp = sub.add_parser("set-password")
    sp.add_argument("--email", required=True)
    d = sub.add_parser("deactivate")
    d.add_argument("--email", required=True)
    au = sub.add_parser("audit")
    au.add_argument("--limit", type=int, default=50)
    pc = sub.add_parser("pair-code")
    pc.add_argument("--email", required=True)
    sub.add_parser("devices")
    rd = sub.add_parser("revoke-device")
    rd.add_argument("--id", required=True)
    sub.add_parser("gen-master-key")
    sub.add_parser("recompute-metrics")
    args = ap.parse_args(argv)

    if args.cmd == "gen-master-key":
        import base64
        import os

        print(base64.urlsafe_b64encode(os.urandom(32)).decode().rstrip("="))
        return 0

    db = session_scope()
    try:
        if args.cmd == "create-admin":
            email = args.email.strip().lower()
            if db.scalar(select(User).where(User.email == email)):
                print("Já existe uma conta com esse email.")
                return 1
            pw = _ask_password(email, args.name)
            db.add(User(email=email, name=args.name.strip(), password_hash=hash_password(pw), is_admin=True))
            db.add(AuditLog(event="admin_created_cli", detail=email))
            db.commit()
            print(f"Conta de administrador criada: {email}")
        elif args.cmd == "invite":
            inv, code = create_invite(db, created_by=None, email=args.email, note=args.note, days=args.days)
            db.add(AuditLog(event="invite_created_cli", detail=str(inv.id)))
            db.commit()
            print(f"Convite (válido {args.days} dias, só uma vez): {code}")
            print("Registo em: /app/registo?convite=" + code)
        elif args.cmd == "users":
            for u in db.scalars(select(User).order_by(User.id)).all():
                print(f"{u.id:>3}  {u.email:<35} {u.name:<20} {'admin' if u.is_admin else '':<6} {'ativo' if u.is_active else 'DESATIVADO'}")
        elif args.cmd == "set-password":
            u = db.scalar(select(User).where(User.email == args.email.strip().lower()))
            if not u:
                print("Conta não encontrada.")
                return 1
            u.password_hash = hash_password(_ask_password(u.email, u.name))
            u.password_changed_at = utcnow()
            n = revoke_all(db, u.id)
            db.add(AuditLog(event="password_reset_cli", user_id=u.id, detail=f"{n} sessões terminadas"))
            db.commit()
            print(f"Palavra-passe mudada; {n} sessões terminadas.")
        elif args.cmd == "deactivate":
            u = db.scalar(select(User).where(User.email == args.email.strip().lower()))
            if not u:
                print("Conta não encontrada.")
                return 1
            u.is_active = False
            n = revoke_all(db, u.id)
            db.add(AuditLog(event="deactivated_cli", user_id=u.id))
            db.commit()
            print(f"Conta desativada; {n} sessões terminadas.")
        elif args.cmd == "audit":
            rows = db.scalars(select(AuditLog).order_by(AuditLog.at.desc()).limit(args.limit)).all()
            for r in rows:
                print(f"{r.at:%Y-%m-%d %H:%M:%S}  {r.event:<24} user={r.user_id or '-':<4} ip={r.ip or '-':<16} {r.detail or ''}")
        elif args.cmd == "pair-code":
            u = db.scalar(select(User).where(User.email == args.email.strip().lower()))
            if not u:
                print("Conta não encontrada.")
                return 1
            code, p = create_pairing_code(db, u)
            db.add(AuditLog(event="pairing_code_created_cli", user_id=u.id))
            db.commit()
            print(f"Código de emparelhamento: {code}  (válido até {p.expires_at:%H:%M:%S} UTC, só uma vez)")
        elif args.cmd == "recompute-metrics":
            from .models import Training
            from .training_metrics import compute_and_store

            done = 0
            for t in db.scalars(select(Training).where(Training.state == "complete").order_by(Training.created_at)).all():
                if compute_and_store(db, t):
                    done += 1
            print(f"{done} treinos recalculados.")
        elif args.cmd == "devices":
            for d in db.scalars(select(Device).order_by(Device.paired_at)).all():
                seen = f"{d.last_seen_at:%Y-%m-%d %H:%M}" if d.last_seen_at else "-"
                print(f"{d.id}  user={d.user_id:<3} {d.name:<15} hw={d.hw or '-':<14} fw={d.fw or '-':<8} visto={seen}  {'REVOGADO' if d.revoked_at else 'ativo'}")
        elif args.cmd == "revoke-device":
            d = db.get(Device, args.id)
            if not d:
                print("Tracker não encontrado.")
                return 1
            d.revoked_at = d.revoked_at or utcnow()
            db.add(AuditLog(event="device_revoked_cli", user_id=d.user_id, detail=d.id))
            db.commit()
            print(f"{d.id} revogado.")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
