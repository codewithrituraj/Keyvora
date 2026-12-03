"""Pydantic schemas, message validation, and display-name sanitization for 1v1 Typing Battle."""

from __future__ import annotations

import json
import re
import secrets
from typing import Annotated, Literal, Union
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator

from app.config import ALLOWED_DEV_LANGUAGES

MAX_WS_MESSAGE_BYTES = 4096
ROOM_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
ROOM_CODE_LENGTH = 6

_UNSAFE_CHARS_RE = re.compile(r"[<>\"'&\x00-\x1f\x7f]")
_MULTI_SPACE_RE = re.compile(r"\s+")
_VALID_CODE_RE = re.compile(r"^[A-HJ-NP-Z2-9]{6}$")


def sanitize_display_name(raw: str | None) -> str:
    """Strip HTML/control chars, collapse whitespace, cap to 24 chars, or return Guest-XXXX."""
    cleaned = _UNSAFE_CHARS_RE.sub("", raw or "")
    cleaned = _MULTI_SPACE_RE.sub(" ", cleaned).strip()
    if not cleaned:
        return f"Guest-{secrets.randbelow(9000) + 1000}"
    return cleaned[:24]


def normalize_room_code(raw: str | None) -> str:
    """Normalize a user-entered room code to uppercase stripped string."""
    return (raw or "").strip().upper()


def is_valid_room_code_format(code: str) -> bool:
    """Return True if `code` matches the 6-char unambiguous uppercase/digit format."""
    return bool(_VALID_CODE_RE.match(code))


class CreateRoomRequest(BaseModel):
    """REST payload to create a private 1v1 battle room."""

    model_config = ConfigDict(extra="forbid")

    mode: Literal["race", "timed"] = "race"
    level: Literal["beginner", "learner", "master", "developer"] = "beginner"
    language: str | None = Field(default=None, max_length=24)
    duration: Literal[30, 60] | None = None
    display_name: str | None = Field(default=None, max_length=32)

    @model_validator(mode="after")
    def validate_mode_and_language(self) -> "CreateRoomRequest":
        if self.mode == "race":
            self.duration = None
        elif self.duration is None:
            self.duration = 60

        if self.level == "developer":
            lang = (self.language or "python").strip().lower()
            if lang not in ALLOWED_DEV_LANGUAGES:
                raise ValueError(f"Unsupported developer language: {lang}")
            self.language = lang
        else:
            self.language = None
        return self


class WSReadyMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: Literal["ready"]
    ready: bool


class WSProgressMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: Literal["progress"]
    typed_chars: int = Field(..., ge=0, le=20000)
    correct_chars: int = Field(..., ge=0, le=20000)
    error_chars: int = Field(..., ge=0, le=20000)


class WSRematchMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: Literal["rematch"]
    accept: bool = True


class WSLeaveMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: Literal["leave"]


class WSPingMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: Literal["ping"]
    ts: float | None = None


class WSPongMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: Literal["pong"]
    ts: float | None = None


WSIncomingMessage = Annotated[
    Union[
        WSReadyMessage,
        WSProgressMessage,
        WSRematchMessage,
        WSLeaveMessage,
        WSPingMessage,
        WSPongMessage,
    ],
    Field(discriminator="type"),
]

_ws_message_adapter = TypeAdapter(WSIncomingMessage)


def parse_ws_message(raw_text: str) -> WSIncomingMessage:
    """Enforce max message byte size, parse JSON, and validate against Pydantic WS schemas."""
    if len(raw_text.encode("utf-8")) > MAX_WS_MESSAGE_BYTES:
        raise ValueError("Message exceeds maximum allowed size.")
    data = json.loads(raw_text)
    return _ws_message_adapter.validate_python(data)
