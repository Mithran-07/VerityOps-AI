from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.concurrency import run_in_threadpool
from .core import Core
from .errors import CoreError
from .schemas import Settings


def create_app(settings: Settings | None = None):
    core = Core(settings or Settings())

    @asynccontextmanager
    async def lifespan(app):
        try:
            await run_in_threadpool(core.start)
        except CoreError:
            await run_in_threadpool(core.mark_unready)
        try:
            yield
        finally:
            await run_in_threadpool(core.close)

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.core = core
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=['127.0.0.1', 'localhost', 'testserver'])

    @app.get('/api/v1/health')
    def health():
        return JSONResponse({'service':'verityops-ai','ready':core.ready}, status_code=200 if core.ready else 503)

    return app
