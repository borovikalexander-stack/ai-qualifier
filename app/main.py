"""Точка входа FastAPI-приложения."""
from fastapi import FastAPI
from fastapi.responses import PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.core.config import settings
from app.routers import admin, api_agents, api_knowledge, api_test_chat


LOCAL_ADMIN_HOSTS = {"127.0.0.1", "::1"}


class AdminLocalOnlyMiddleware:
    """Мини-защита админки от случайного внешнего доступа."""

    def __init__(self, app):
        self.app = app

    def __call__(self, scope, receive, send):
        if scope.get("type") != "http":
            return self.app(scope, receive, send)
        path = scope.get("path", "")
        client = scope.get("client") or ("", 0)
        client_host = client[0]
        is_admin_path = path == "/admin" or path.startswith("/admin/")
        if (
            is_admin_path
            and settings.APP_ENV != "development"
            and client_host not in LOCAL_ADMIN_HOSTS
        ):
            # TODO Этап 4+: заменить mini-защиту полноценной авторизацией админки.
            return PlainTextResponse("Доступ к админке запрещен.", status_code=403)(
                scope, receive, send
            )
        return self.app(scope, receive, send)


def create_app() -> FastAPI:
    """Фабрика приложения."""
    app = FastAPI(title=settings.APP_NAME)
    app.add_middleware(AdminLocalOnlyMiddleware)

    app.mount("/static", StaticFiles(directory="app/static"), name="static")

    app.include_router(admin.router)
    app.include_router(api_agents.router)
    app.include_router(api_knowledge.router)
    app.include_router(api_test_chat.router)

    @app.get("/", include_in_schema=False)
    def root() -> RedirectResponse:
        return RedirectResponse(url="/admin/agents")

    @app.get("/healthz", include_in_schema=False)
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
