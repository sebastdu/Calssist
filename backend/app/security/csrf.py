"""Proteção CSRF em duas camadas (além do SameSite=Strict do cookie de sessão):

1. Origin: pedidos que alteram dados (POST/PUT/PATCH/DELETE) têm de vir do próprio site.
2. Double-submit: o site lê o cookie CSRF (não é HttpOnly) e manda o valor no header X-CSRF-Token.
   Outro site não consegue ler o cookie, logo não consegue pôr o header certo.
"""
from __future__ import annotations

from fastapi import HTTPException, Request, Response

from ..config import get_settings
from .tokens import equal, new_token

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
HEADER = "X-CSRF-Token"


def ensure_csrf_cookie(request: Request, resp: Response) -> str:
    s = get_settings()
    token = request.cookies.get(s.csrf_cookie)
    if not token or len(token) > 100:
        token = new_token(24)
        resp.set_cookie(s.csrf_cookie, token, path="/", secure=s.cookie_secure, httponly=False, samesite="strict")
    return token


def check_csrf(request: Request) -> None:
    if request.method in SAFE_METHODS:
        return
    s = get_settings()
    origin = request.headers.get("origin")
    if origin is not None and origin.rstrip("/") != s.public_origin.rstrip("/"):
        raise HTTPException(403, "Origem do pedido não permitida.")
    cookie = request.cookies.get(s.csrf_cookie)
    header = request.headers.get(HEADER)
    if not cookie or not header or not equal(cookie, header):
        raise HTTPException(403, "Token CSRF em falta ou inválido. Recarrega a página.")
