from typing import Literal

from pydantic import BaseModel, Field, field_validator

MAX_USER_MESSAGE_CHARS = 8000


class ChatMessage(BaseModel):
    """One message passed to a provider. No length cap here: assistant replies loaded from the database can be long."""
    role: Literal["user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    """Legacy request used by POST /api/chat until the client moves to conversations (Phase 4.6)."""
    messages: list[ChatMessage] = Field(min_length=1, max_length=100)
    # 'auto' lets Archon decide; 'simple' / 'complex' force the primary / secondary role first.
    mode: Literal["auto", "simple", "complex"] = "auto"

    @field_validator("messages")
    @classmethod
    def _limit_length(cls, messages: list[ChatMessage]) -> list[ChatMessage]:
        if any(len(m.content) > MAX_USER_MESSAGE_CHARS for m in messages):
            raise ValueError(f"each message must be at most {MAX_USER_MESSAGE_CHARS} characters")
        return messages


class ConversationCreate(BaseModel):
    title: str | None = Field(default=None, max_length=200)


class ConversationUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    archived: bool | None = None


class SendMessageRequest(BaseModel):
    # Idempotency key: sending the same client_id again never creates a second message.
    client_id: str | None = Field(default=None, min_length=1, max_length=100)
    content: str = Field(min_length=1, max_length=MAX_USER_MESSAGE_CHARS)
    mode: Literal["auto", "simple", "complex"] = "auto"


class PairRequest(BaseModel):
    code: str = Field(min_length=1, max_length=40)
    name: str = Field(default="Unnamed device", min_length=1, max_length=60)


# ---- Import of browser (localStorage) history, Phase 4.6 ------------------------------------
class ImportMessage(BaseModel):
    id: str | None = Field(default=None, max_length=100)  # the old browser id; kept as client_id ("ls:<id>")
    role: Literal["user", "assistant"]
    content: str = Field(default="", max_length=200_000)
    ts: float | str | None = None  # milliseconds since 1970 as the old client stored it; junk falls back to a default
    error: bool = False  # the old client flagged replies that were only an error


class ImportConversation(BaseModel):
    id: str | None = Field(default=None, max_length=100)
    title: str | None = None
    created_at: float | str | None = None  # milliseconds; junk falls back to a default
    messages: list[ImportMessage] = Field(max_length=5000)


class ImportRequest(BaseModel):
    conversations: list[ImportConversation] = Field(min_length=1, max_length=50)
