from contextlib import asynccontextmanager

from fastapi import FastAPI

from application.config import Settings
from application.runtime import MessagingApplicationRuntime
from presentation.http.error_translator import ErrorTranslator
from presentation.http.handlers.messaging_handler import MessagingHttpHandler
from presentation.http.request_factory import MessagingRequestFactory
from presentation.http.response_factory import MessagingResponseFactory
from presentation.http.routes.message_routes import MessageRoutes
from presentation.http.routes.system_routes import SystemRoutes


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = Settings()
    runtime = MessagingApplicationRuntime(settings)
    app.state.messaging_handler = MessagingHttpHandler(
        runtime=runtime,
        request_factory=MessagingRequestFactory(),
        response_factory=MessagingResponseFactory(),
        error_translator=ErrorTranslator(),
    )
    try:
        yield
    finally:
        runtime.shutdown()


app = FastAPI(title="messaging-service", version="0.1.0", lifespan=lifespan)
app.include_router(SystemRoutes().router)
app.include_router(MessageRoutes().router)
