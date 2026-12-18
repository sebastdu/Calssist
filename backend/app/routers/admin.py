"""Convites (só admin)."""
from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import audit, client_ip, csrf, require_admin, DbId
from ..models import Invite, User, utcnow
from ..schemas import InviteCreated, InviteIn, InviteOut
from ..security.sessions import aware
from ..security.tokens import new_invite_code, normalize_invite, sha256_hex

router = APIRouter(prefix="/api/admin", tags=["admin"])


def invite_status(inv: Invite) -> str:
    if inv.used_at:
        return "usado"
    if inv.revoked_at:
        return "cancelado"
    if aware(inv.expires_at) <= utcnow():
        return "expirado"
    return "ativo"


def _out(inv: Invite) -> InviteOut:
    return InviteOut(
        id=inv.id, email=inv.email, note=inv.note, created_at=aware(inv.created_at), expires_at=aware(inv.expires_at),
        used_at=aware(inv.used_at) if inv.used_at else None, revoked_at=aware(inv.revoked_at) if inv.revoked_at else None,
        status=invite_status(inv),
    )


def create_invite(db: Session, *, created_by: int | None, email: str | None, note: str | None, days: int) -> tuple[Invite, str]:
    code = new_invite_code()
    inv = Invite(
        code_hash=sha256_hex(normalize_invite(code)),
        email=email.lower() if email else None,
        note=note,
        created_by=created_by,
        expires_at=utcnow() + timedelta(days=days),
    )
    db.add(inv)
    db.flush()
    return inv, code


@router.get("/invites", response_model=list[InviteOut])
def list_invites(_: User = Depends(require_admin), db: Session = Depends(get_db)) -> list[InviteOut]:
    return [_out(i) for i in db.scalars(select(Invite).order_by(Invite.created_at.desc())).all()]


@router.post("/invites", response_model=InviteCreated, status_code=201, dependencies=[Depends(csrf)])
def new_invite(body: InviteIn, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)) -> InviteCreated:
    inv, code = create_invite(db, created_by=admin.id, email=body.email, note=body.note, days=body.days)
    audit(db, "invite_created", user_id=admin.id, ip=client_ip(request), detail=str(inv.id))
    db.commit()
    return InviteCreated(**_out(inv).model_dump(), code=code)


@router.delete("/invites/{invite_id}", status_code=204, dependencies=[Depends(csrf)])
def cancel_invite(invite_id: DbId, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)) -> None:
    inv = db.get(Invite, invite_id)
    if inv is None:
        raise HTTPException(404, "Convite não encontrado.")
    if inv.revoked_at is None and inv.used_at is None:
        inv.revoked_at = utcnow()
        audit(db, "invite_revoked", user_id=admin.id, ip=client_ip(request), detail=str(inv.id))
        db.commit()
