"""Authenticated AI Tutor API with server-sent token streaming."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Request, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator

from vepna.ai.errors import AiDisabledError
from vepna.ai.limits import acquire_ai_request_lease
from vepna.ai.service import AiStatus, TutorStreamEvent, get_ai_tutor_service
from vepna.auth_deps import CurrentPrincipal
from vepna.config import get_settings
from vepna.models import AiConversation, AiMessage
from vepna.policy import require_role

router = APIRouter(prefix="/ai", tags=["ai-tutor"])
_ALLOWED_ROLES = {"STUDENT", "TEACHER", "SCHOOL_ADMIN"}


class AiStatusResponse(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    state: str
    available: bool
    message: str
    provider: str | None = None
    model: str | None = None
    model_available: bool | None = None
    latency_ms: int | None = None
    last_success_at: datetime | None = None


class ConversationCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, max_length=160)
    assignment_id: UUID | None = None

    @field_validator("title")
    @classmethod
    def normalize_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None


class ConversationResponse(BaseModel):
    id: UUID
    title: str
    assignment_id: UUID | None
    status: str
    created_at: datetime
    updated_at: datetime


class TutorMessageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: str = Field(min_length=1, max_length=2000)

    @field_validator("content")
    @classmethod
    def normalize_content(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("content must not be blank")
        if any(ord(character) < 32 and character not in "\n\t" for character in normalized):
            raise ValueError("content contains unsupported control characters")
        return normalized


class TutorMessageResponse(BaseModel):
    id: UUID
    conversation_id: UUID
    role: str
    content: str
    created_at: datetime


def _conversation_response(conversation: AiConversation) -> ConversationResponse:
    return ConversationResponse(
        id=conversation.id,
        title=conversation.title,
        assignment_id=conversation.assignment_id,
        status=conversation.status,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
    )


def _message_response(message: AiMessage) -> TutorMessageResponse:
    return TutorMessageResponse(
        id=message.id,
        conversation_id=message.conversation_id,
        role=message.role,
        content=message.content,
        created_at=message.created_at,
    )


@router.get("/status", response_model=AiStatusResponse)
async def ai_status(principal: CurrentPrincipal) -> AiStatus:
    require_role(principal, _ALLOWED_ROLES)
    return await get_ai_tutor_service().status(include_diagnostics=principal.role == "SCHOOL_ADMIN")


@router.get("/conversations", response_model=list[ConversationResponse])
async def list_conversations(principal: CurrentPrincipal) -> list[ConversationResponse]:
    require_role(principal, _ALLOWED_ROLES)
    conversations = await get_ai_tutor_service().list_conversations(principal)
    return [_conversation_response(item) for item in conversations]


@router.post(
    "/conversations",
    response_model=ConversationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_conversation(
    payload: ConversationCreateRequest,
    principal: CurrentPrincipal,
) -> ConversationResponse:
    require_role(principal, _ALLOWED_ROLES)
    conversation = await get_ai_tutor_service().create_conversation(
        principal,
        title=payload.title,
        assignment_id=payload.assignment_id,
    )
    return _conversation_response(conversation)


@router.get(
    "/conversations/{conversation_id}/messages",
    response_model=list[TutorMessageResponse],
)
async def list_messages(
    conversation_id: UUID,
    principal: CurrentPrincipal,
) -> list[TutorMessageResponse]:
    require_role(principal, _ALLOWED_ROLES)
    messages = await get_ai_tutor_service().list_messages(principal, conversation_id)
    return [_message_response(item) for item in messages]


@router.post(
    "/conversations/{conversation_id}/messages",
    response_class=StreamingResponse,
    responses={
        200: {
            "content": {"text/event-stream": {}},
            "description": "Token, completion and safe error events.",
        }
    },
)
async def stream_message(
    conversation_id: UUID,
    payload: TutorMessageRequest,
    request: Request,
    principal: CurrentPrincipal,
) -> StreamingResponse:
    require_role(principal, _ALLOWED_ROLES)
    if not get_settings().ai_enabled:
        raise AiDisabledError()

    lease = await acquire_ai_request_lease(
        organization_id=principal.organization_id,
        user_id=principal.user_id,
    )
    try:
        turn = await get_ai_tutor_service().prepare_turn(
            principal,
            conversation_id=conversation_id,
            content=payload.content,
        )
    except Exception:
        await lease.release()
        raise

    async def events() -> AsyncIterator[str]:
        try:
            async for event in get_ai_tutor_service().stream_turn(turn):
                if await request.is_disconnected():
                    break
                yield _encode_sse(event)
        finally:
            await lease.release()

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-store",
            "X-Accel-Buffering": "no",
        },
    )


def _encode_sse(event: TutorStreamEvent) -> str:
    payload = json.dumps(event.data, ensure_ascii=False, separators=(",", ":"))
    return f"event: {event.event}\ndata: {payload}\n\n"
