from fastapi import HTTPException, WebSocket, status

from application.errors import MessagingError
from application.runtime import MessagingApplicationRuntime
from domain.entities import AuthUser
from presentation.http.error_translator import ErrorTranslator
from presentation.http.request_factory import MessagingRequestFactory
from presentation.http.response_factory import MessagingResponseFactory
from presentation.http.schemas import (
    ConversationResponse,
    CreateConversationRequest,
    MessagePageResponse,
    MessageResponse,
    SendMessageRequest,
    UnreadCountResponse,
)


class MessagingHttpHandler:
    def __init__(
        self,
        runtime: MessagingApplicationRuntime,
        request_factory: MessagingRequestFactory,
        response_factory: MessagingResponseFactory,
        error_translator: ErrorTranslator,
    ) -> None:
        self._runtime = runtime
        self._request_factory = request_factory
        self._response_factory = response_factory
        self._error_translator = error_translator

    def health(self) -> dict[str, str]:
        return {"status": "ok"}

    def ready(self) -> dict[str, str]:
        self._runtime.check_ready()
        return {"status": "ready"}

    def list_conversations(self, authorization: str) -> list[ConversationResponse]:
        user = self._require_current_user(authorization)
        try:
            with self._runtime.messaging_service_scope() as messaging:
                conversations = messaging.list_conversations(self._request_factory.to_list_conversations_command(user))
                return [self._response_factory.from_conversation(item) for item in conversations]
        except MessagingError as exc:
            self._error_translator.raise_http_error(exc)
        raise AssertionError("unreachable")

    def get_or_create_conversation(self, authorization: str, payload: CreateConversationRequest) -> ConversationResponse:
        user = self._require_current_user(authorization)
        try:
            with self._runtime.messaging_service_scope() as messaging:
                conversation = messaging.get_or_create_conversation(
                    self._request_factory.to_get_or_create_command(user, payload)
                )
                return self._response_factory.from_conversation(conversation)
        except MessagingError as exc:
            self._error_translator.raise_http_error(exc)
        raise AssertionError("unreachable")

    def list_messages(
        self,
        authorization: str,
        conversation_id: str,
        cursor: str | None,
        limit: int,
    ) -> MessagePageResponse:
        user = self._require_current_user(authorization)
        try:
            with self._runtime.messaging_service_scope() as messaging:
                page = messaging.list_messages(
                    self._request_factory.to_list_messages_command(user, conversation_id, cursor, limit)
                )
                return self._response_factory.from_message_page(page)
        except MessagingError as exc:
            self._error_translator.raise_http_error(exc)
        raise AssertionError("unreachable")

    def send_message(
        self,
        authorization: str,
        conversation_id: str,
        payload: SendMessageRequest,
    ) -> MessageResponse:
        user = self._require_current_user(authorization)
        try:
            with self._runtime.messaging_service_scope() as messaging:
                message = messaging.send_message(
                    self._request_factory.to_send_message_command(user, conversation_id, payload)
                )
                return self._response_factory.from_message(message)
        except MessagingError as exc:
            self._error_translator.raise_http_error(exc)
        raise AssertionError("unreachable")

    def mark_read(self, authorization: str, conversation_id: str) -> ConversationResponse:
        user = self._require_current_user(authorization)
        try:
            with self._runtime.messaging_service_scope() as messaging:
                conversation = messaging.mark_read(self._request_factory.to_mark_read_command(user, conversation_id))
                return self._response_factory.from_conversation(conversation)
        except MessagingError as exc:
            self._error_translator.raise_http_error(exc)
        raise AssertionError("unreachable")

    def unread_count(self, authorization: str) -> UnreadCountResponse:
        user = self._require_current_user(authorization)
        try:
            with self._runtime.messaging_service_scope() as messaging:
                count = messaging.unread_count(self._request_factory.to_unread_count_command(user))
                return self._response_factory.from_unread_count(count)
        except MessagingError as exc:
            self._error_translator.raise_http_error(exc)
        raise AssertionError("unreachable")

    async def websocket(self, websocket: WebSocket, token: str | None, authorization: str | None) -> None:
        import asyncio
        from queue import Empty

        access_token = (token or "").strip() or (authorization or "").removeprefix("Bearer ").strip()
        if not access_token:
            await websocket.close(code=4401)
            return
        try:
            user = self._runtime.auth_gateway.get_current_user(access_token)
        except MessagingError:
            await websocket.close(code=4401)
            return

        await websocket.accept()
        try:
            with self._runtime.messaging_service_scope() as messaging:
                messaging.mark_user_delivered(user)
        except MessagingError:
            await websocket.close(code=1011)
            return

        queue = self._runtime.realtime.subscribe(user.user_id)
        try:
            while True:
                try:
                    item = await asyncio.to_thread(queue.get, True, 15.0)
                except Empty:
                    await websocket.send_json({"type": "ping"})
                    continue
                await websocket.send_json(item)
        except Exception:
            return
        finally:
            self._runtime.realtime.unsubscribe(user.user_id, queue)

    def _require_current_user(self, authorization: str) -> AuthUser:
        access_token = authorization.removeprefix("Bearer ").strip()
        if not access_token:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing Bearer token.")
        try:
            return self._runtime.auth_gateway.get_current_user(access_token)
        except MessagingError as exc:
            self._error_translator.raise_http_error(exc)
        raise AssertionError("unreachable")
