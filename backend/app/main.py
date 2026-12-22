from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.router import router as auth_router
from app.core.config import settings
from app.core.database import get_db
from app.core.errors import error_response, install_error_handlers
from app.ledger.accounts.categories_router import router as categories_router
from app.ledger.accounts.router import router as accounts_router
from app.ledger.balances.router import router as balances_router
from app.ledger.books.router import router as books_router
from app.ledger.fx.router import router as fx_router
from app.ledger.tags.router import router as tags_router
from app.ledger.transactions.router import router as transactions_router


def create_app() -> FastAPI:
    """Build the application and register middleware, handlers, and routers."""
    app = FastAPI(
        title=settings.PROJECT_NAME,
        description="Personal finance app - expense tracking + portfolio management",
        version="0.1.0",
    )

    install_error_handlers(app)

    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_credentials=False,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    app.include_router(auth_router)
    app.include_router(books_router)
    app.include_router(accounts_router)
    app.include_router(balances_router)
    app.include_router(categories_router)
    app.include_router(transactions_router)
    app.include_router(tags_router)
    app.include_router(fx_router)

    @app.get("/health", tags=["system"])
    async def health() -> dict[str, str]:
        """Report process liveness."""
        return {"status": "ok"}

    @app.get("/ready", tags=["system"])
    async def ready(db: AsyncSession = Depends(get_db)) -> JSONResponse:
        """Report readiness by checking the database connection."""
        try:
            await db.execute(text("SELECT 1"))
        except (SQLAlchemyError, OSError):
            return error_response(503, "system.not_ready", "Database unavailable")
        return JSONResponse(status_code=200, content={"status": "ok"})

    return app


app = create_app()
