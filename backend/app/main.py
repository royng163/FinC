from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.errors import install_error_handlers


def create_app() -> FastAPI:
    app = FastAPI(
        title="FinC API",
        description="Personal finance app - expense tracking + portfolio management",
        version="0.1.0",
    )

    install_error_handlers(app)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
