from __future__ import annotations

from contextlib import contextmanager

from sqlalchemy import text

from application.config import Settings
from application.db import DatabaseManager
from application.gateways import AuthGateway, TenantGateway
from application.rate_limit import SlidingWindowRateLimiter
from application.realtime import RealtimeBroker, build_realtime_broker
from application.use_cases import MessagingService


class MessagingApplicationRuntime:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._db_manager = DatabaseManager(settings.database_url)
        self._auth_gateway = AuthGateway(settings.auth_service_url, settings.http_timeout_seconds)
        self._tenant_gateway = TenantGateway(
            settings.tenant_service_url,
            settings.internal_service_token,
            settings.http_timeout_seconds,
            settings.relation_access_cache_ttl_seconds,
        )
        self._realtime = build_realtime_broker(settings)
        self._rate_limiter = SlidingWindowRateLimiter(settings.rate_limit_per_minute)

    @property
    def auth_gateway(self) -> AuthGateway:
        return self._auth_gateway

    @property
    def realtime(self) -> RealtimeBroker:
        return self._realtime

    @contextmanager
    def messaging_service_scope(self):
        session = self._db_manager.create_session()
        try:
            yield MessagingService(
                session=session,
                tenant_gateway=self._tenant_gateway,
                realtime=self._realtime,
                rate_limiter=self._rate_limiter,
                message_max_length=self._settings.message_max_length,
            )
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def check_ready(self) -> bool:
        with self._db_manager.engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return True

    def shutdown(self) -> None:
        self._realtime.close()
        self._db_manager.dispose()
