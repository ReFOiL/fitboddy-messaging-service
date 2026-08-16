from fastapi import APIRouter, Header, Query, Request, WebSocket, status

from presentation.http.schemas import (
    ConversationResponse,
    CreateConversationRequest,
    MessagePageResponse,
    MessageResponse,
    SendMessageRequest,
    UnreadCountResponse,
)


class MessageRoutes:
    def __init__(self) -> None:
        self.router = APIRouter(prefix="/api/v1/messages", tags=["messages"])
        self.router.add_api_route(
            "/conversations",
            self.list_conversations,
            methods=["GET"],
            response_model=list[ConversationResponse],
        )
        self.router.add_api_route(
            "/conversations",
            self.get_or_create_conversation,
            methods=["POST"],
            response_model=ConversationResponse,
            status_code=status.HTTP_200_OK,
        )
        self.router.add_api_route(
            "/conversations/{conversation_id}/messages",
            self.list_messages,
            methods=["GET"],
            response_model=MessagePageResponse,
        )
        self.router.add_api_route(
            "/conversations/{conversation_id}/messages",
            self.send_message,
            methods=["POST"],
            response_model=MessageResponse,
            status_code=status.HTTP_201_CREATED,
        )
        self.router.add_api_route(
            "/conversations/{conversation_id}/read",
            self.mark_read,
            methods=["POST"],
            response_model=ConversationResponse,
        )
        self.router.add_api_route(
            "/unread-count",
            self.unread_count,
            methods=["GET"],
            response_model=UnreadCountResponse,
        )
        self.router.add_api_websocket_route("/ws", self.websocket)

    @staticmethod
    def list_conversations(
        request: Request,
        authorization: str = Header(default="", alias="Authorization"),
    ) -> list[ConversationResponse]:
        return request.app.state.messaging_handler.list_conversations(authorization)

    @staticmethod
    def get_or_create_conversation(
        request: Request,
        payload: CreateConversationRequest,
        authorization: str = Header(default="", alias="Authorization"),
    ) -> ConversationResponse:
        return request.app.state.messaging_handler.get_or_create_conversation(authorization, payload)

    @staticmethod
    def list_messages(
        request: Request,
        conversation_id: str,
        cursor: str | None = Query(default=None),
        limit: int = Query(default=50, ge=1, le=100),
        authorization: str = Header(default="", alias="Authorization"),
    ) -> MessagePageResponse:
        return request.app.state.messaging_handler.list_messages(authorization, conversation_id, cursor, limit)

    @staticmethod
    def send_message(
        request: Request,
        conversation_id: str,
        payload: SendMessageRequest,
        authorization: str = Header(default="", alias="Authorization"),
    ) -> MessageResponse:
        return request.app.state.messaging_handler.send_message(authorization, conversation_id, payload)

    @staticmethod
    def mark_read(
        request: Request,
        conversation_id: str,
        authorization: str = Header(default="", alias="Authorization"),
    ) -> ConversationResponse:
        return request.app.state.messaging_handler.mark_read(authorization, conversation_id)

    @staticmethod
    def unread_count(
        request: Request,
        authorization: str = Header(default="", alias="Authorization"),
    ) -> UnreadCountResponse:
        return request.app.state.messaging_handler.unread_count(authorization)

    @staticmethod
    async def websocket(
        websocket: WebSocket,
        token: str | None = Query(default=None),
        authorization: str | None = Header(default=None, alias="Authorization"),
    ) -> None:
        await websocket.app.state.messaging_handler.websocket(websocket, token, authorization)
