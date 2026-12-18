"""App FastAPI: API em /api, e (em produção) o site estático do Vite servido pela mesma app."""
from __future__ import annotations

import time
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.middleware.gzip import GZipMiddleware
from starlette.types import Scope

from .config import get_settings
from .db import init_engine
from .routers import account, admin, auth, card, days, devices, uploads
from .security.headers import SecurityHeaders

MAX_BODY = 64 * 1024  # pedidos de contas/site
DEVICE_MAX_BODY = 40 * 1024  # trackers: blocos de 32 KB + folga


class _TooLarge(HTTPException):
    """É um HTTPException para o FastAPI o deixar passar tal como está (e responder 413)
    em vez de o transformar num "400: erro a ler o corpo"."""


class BodyLimit:
    """Limite de tamanho dos pedidos, contado nos bytes que chegam de facto.

    Não chega olhar para o Content-Length: um pedido em "Transfer-Encoding: chunked" não o tem,
    e sem esta contagem a API lia o corpo inteiro para a memória (testado: 20 MB aceites).
    Aqui o corpo é contado à medida que chega e o pedido é cortado mal passe do limite.
    """

    def __init__(self, app) -> None:  # noqa: ANN001
        self.app = app

    async def __call__(self, scope, receive, send) -> None:  # noqa: ANN001
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        is_device = scope["path"].startswith("/api/devices/")
        limit = DEVICE_MAX_BODY if is_device else MAX_BODY
        too_large = JSONResponse({"detail": {"error": "too_large", "message": "Pedido demasiado grande."}} if is_device
                                 else {"detail": "Pedido demasiado grande."}, status_code=413)

        cl = dict(scope["headers"]).get(b"content-length")
        if cl is not None and (not cl.isdigit() or int(cl) > limit):
            await too_large(scope, receive, send)
            return

        received = 0

        async def limited_receive():  # noqa: ANN202
            nonlocal received
            msg = await receive()
            if msg["type"] == "http.request":
                received += len(msg.get("body", b""))
                if received > limit:
                    detail = {"error": "too_large", "message": "Pedido demasiado grande."} if is_device else "Pedido demasiado grande."
                    raise _TooLarge(413, detail)
            return msg

        started = False

        async def send_wrapper(msg) -> None:  # noqa: ANN001
            nonlocal started
            if msg["type"] == "http.response.start":
                started = True
                if is_device:
                    # hora do servidor em todas as respostas aos trackers: ajuda a perceber relógios desfasados
                    msg = {**msg, "headers": [*msg.get("headers", []), (b"x-server-time", str(int(time.time())).encode())]}
            await send(msg)

        try:
            await self.app(scope, limited_receive, send_wrapper)
        except _TooLarge:
            if not started:
                await too_large(scope, receive, send)


def create_app(*, init_db: bool = True) -> FastAPI:
    s = get_settings()
    if init_db:
        init_engine()
    app = FastAPI(
        title="Calssist API",
        # sem /docs nem /openapi.json em produção: não mostrar o mapa da API a quem passa
        docs_url=None if s.production else "/api/docs",
        redoc_url=None,
        openapi_url=None if s.production else "/api/openapi.json",
    )
    app.add_middleware(GZipMiddleware, minimum_size=1024)   # o percurso de um treino tem ~0,5 MB em JSON
    app.add_middleware(BodyLimit)
    app.add_middleware(SecurityHeaders)

    app.include_router(auth.router)
    app.include_router(admin.router)
    app.include_router(account.router)
    app.include_router(devices.device_router)
    app.include_router(devices.site_router)
    app.include_router(uploads.router)
    app.include_router(uploads.site_router)
    app.include_router(card.router)
    app.include_router(days.router)

    @app.get("/api/health", include_in_schema=False)
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.api_route("/api/{rest:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False)
    def api_404(rest: str) -> None:
        raise HTTPException(404, "Não encontrado.")

    if s.static_dir and s.static_dir.is_dir():
        _mount_site(app, s.static_dir.resolve())
    return app


def _mount_site(app: FastAPI, root: Path) -> None:
    """Landing em / e dashboard em /app/ (rotas do React: qualquer /app/... sem ficheiro devolve app/index.html)."""
    app_index = root / "app" / "index.html"

    @app.api_route("/app/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
    def spa(path: str) -> FileResponse:
        f = (root / "app" / path).resolve()
        # nunca sair da pasta do site (../../etc/passwd)
        if path and f.is_file() and f.is_relative_to(root):
            return FileResponse(f)
        return FileResponse(app_index, headers={"Cache-Control": "no-cache"})

    app.mount("/", _SiteFiles(directory=root, html=True), name="site")


class _SiteFiles(StaticFiles):
    """Ficheiros do site. Uma página que não existe (fora de /api e /app) manda para a página inicial
    em vez de dar 404: quem escreve mal um link vai parar à landing, e quem varre com uma wordlist
    recebe sempre o mesmo redirect. O /api continua a dar erros normais (o site e o tracker precisam deles)."""

    async def get_response(self, path: str, scope: Scope):  # noqa: ANN201
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as e:
            if e.status_code == 404 and scope["method"] in ("GET", "HEAD"):
                return RedirectResponse("/", status_code=302)
            raise


app = create_app()
