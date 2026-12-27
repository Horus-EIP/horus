"""Pydantic request/response schemas for the MAS service.

Field-level details are available through FastAPI's auto-generated
OpenAPI docs. See ``docs/architecture.md`` for the high-level
API contract.
"""

import re
from datetime import time
from enum import Enum
from typing import Any, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator
from pydantic_core import PydanticCustomError

from auth.permissions import Role
from db.models import AgentTypes
from db.models.agent_settings import ToneEnum

PASSWORD_POLICY = (
    "Password must be at least 10 characters and include uppercase, "
    "lowercase, number, and special character"
)


def check_password_policy(value: str) -> str:
    strong = (
        len(value) >= 10
        and re.search("[a-z]", value)
        and re.search("[A-Z]", value)
        and re.search("[0-9]", value)
        and re.search("[^a-zA-Z0-9]", value)
    )
    if not strong:
        raise PydanticCustomError("password_policy", PASSWORD_POLICY)
    return value


class RegistrationForm(BaseModel):
    """Agent registration payload (name, skills, description, type)."""

    name: str
    skills: list[str]
    description: str
    type: AgentTypes | None = None


TaskMode = Literal["auto", "specific_agent", "any_with_skill", "decompose"]


class KnowledgeStoreFileRef(BaseModel):
    """Reference to a file already stored in the knowledge-store service.

    The agent worker resolves ``filename`` via the knowledge-store
    ``/file/resolve`` endpoint when the task runs — no content is shipped
    through MAS or RabbitMQ for these refs.
    """

    filename: str
    doc_id: str | None = None


class InlineFile(BaseModel):
    """A one-shot file attached to a task without persisting to the KS.

    ``content_b64`` is base64-encoded file bytes. Capped at ~2 MB per file
    server-side to keep RabbitMQ messages bounded; larger files should go
    through the knowledge store instead.
    """

    filename: str
    mime: str | None = None
    content_b64: str


class TaskForm(BaseModel):
    """Task creation payload.

    The dispatcher honours ``mode``:

    - ``auto`` (default) — LLM router picks the agent; ``agent_id`` is ignored.
    - ``specific_agent`` — required ``agent_id`` is used verbatim; the dispatch
      will queue-on-busy if the worker is currently offline.
    - ``any_with_skill`` — first registered agent whose skills include
      ``skills_required[0]`` is selected (live agents preferred, seeded ones
      fall back).

    ``agent_id`` and ``mode`` are optional so older clients keep working.
    ``attached_files`` and ``inline_files`` are forwarded to the worker as a
    unified ``files`` array; both default to empty for backward compatibility.
    """

    demand: str
    conversation_id: int | None = None
    skills_required: list[str]
    agent_id: str | None = None
    mode: TaskMode | None = None
    attached_files: list[KnowledgeStoreFileRef] = []
    inline_files: list[InlineFile] = []


class TaskStepForm(BaseModel):
    """Agent-emitted "thought process" step.

    Steps are coarse phase boundaries fired by the agent worker as a task
    progresses (retrieval start/end, reasoning start/end, tool invocation,
    errors). They're broadcast over the chat WebSocket as ``task_step``
    events so the UI can render a live thought-process card.

    All fields except ``task_id``, ``agent_id``, and ``step_type`` are
    optional so older agents that ship a thinner step shape keep working.
    """

    task_id: str
    agent_id: str
    step_type: str
    title: str | None = None
    detail: str | None = None
    timestamp: str | None = None
    conversation_id: str | None = None
    agent_name: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class TaskResultStatus(str, Enum):
    COMPLETED = "completed"
    NOT_FOUND = "not_found"
    FAILED = "failed"


MAX_ANSWER_SOURCES = 100


class AnswerSource(BaseModel):
    doc_id: str | None = None
    chunk_id: str | None = None
    title: str | None = None
    page: int | None = None


class TaskResultForm(BaseModel):
    """Agent-submitted task result.

    ``agent_name`` and ``skill_used`` are optional metadata used by the chat UI
    to render an attribution chip (which agent answered, which skill ran).
    Older agents that don't send them still work.
    """

    result: str
    conversation_id: str | None = None
    agent_id: str
    task_id: str
    agent_name: str | None = None
    skill_used: str | None = None
    sources: list[AnswerSource] | None = Field(default=None, max_length=MAX_ANSWER_SOURCES)
    status: TaskResultStatus = TaskResultStatus.COMPLETED
    reason: str | None = Field(default=None, max_length=64)


class TaskClaimForm(BaseModel):
    agent_id: str
    worker_id: str = Field(min_length=1, max_length=200)
    run_id: str = Field(min_length=1, max_length=200)


class WorkerRunForm(BaseModel):
    worker_id: str = Field(min_length=1, max_length=200)
    run_id: str = Field(min_length=1, max_length=200)


class CreateUserRequest(BaseModel):
    """User registration payload. Password is bcrypt-hashed before storage."""

    username: str
    password: str

    @field_validator("password")
    @classmethod
    def password_policy(cls, value: str) -> str:
        return check_password_policy(value)


class UserPublic(BaseModel):
    id: int
    username: str
    role: str
    is_active: bool

    model_config = ConfigDict(from_attributes=True)


class UserActiveStatusUpdate(BaseModel):
    """Request to activate or suspend an existing user account."""

    is_active: bool = Field(
        description="True to reactivate, false to suspend the account.",
        examples=[False, True],
    )


class Token(BaseModel):
    """JWT access token response. Use as ``Authorization: Bearer <token>``."""

    access_token: str
    token_type: str


class ConversationCreation(BaseModel):
    """Conversation creation payload (``name`` only)."""

    name: str


class UserPasswordModification(BaseModel):
    old_password: str
    new_password: str

    @field_validator("new_password")
    @classmethod
    def password_policy(cls, value: str) -> str:
        return check_password_policy(value)


class UpdateRole(BaseModel):
    user_id: str
    new_role: Role


class SubTask(BaseModel):
    id: str
    agent_type: str
    description: str
    depends_on: list[str] = []
    status: str


class CollaborativeTask(BaseModel):
    sub_tasks: list[SubTask]


class QuietHours(BaseModel):
    start: time = Field(..., examples=["22:00"])
    end: time = Field(..., examples=["08:00"])

    @field_validator("start", "end", mode="before")
    @classmethod
    def validate_quiet_hours_time(cls, value: Any) -> time:
        if isinstance(value, time):
            parsed_value = value
        elif isinstance(value, str):
            try:
                parsed_value = time.fromisoformat(value)
            except ValueError:
                raise PydanticCustomError(
                    "invalid_quiet_hours_time",
                    "Quiet hours must use valid local times.",
                )
        else:
            raise PydanticCustomError(
                "invalid_quiet_hours_time",
                "Quiet hours must use valid local times.",
            )

        if parsed_value.tzinfo is not None:
            raise PydanticCustomError(
                "invalid_quiet_hours_timezone",
                "Quiet hours must not include a timezone.",
            )

        return parsed_value


class CreateAgentSettings(BaseModel):
    enabled: bool
    allowed_sources: list[str] = Field(default_factory=list)
    schedule_time: time = Field(default=time(9, 0), examples=["09:00:00"])
    timezone: str = Field(default="UTC", examples=["Europe/Paris"])
    tone: ToneEnum
    quiet_hours: QuietHours | None = None

    @field_validator("allowed_sources")
    @classmethod
    def validate_allowed_sources(cls, value: list[str]) -> list[str]:
        valid_sources = {"tasks", "conversations", "knowledge_store"}

        if any(source not in valid_sources for source in value):
            raise PydanticCustomError(
                "invalid_source",
                "Unknown source. Use tasks, conversations or knowledge_store.",
            )

        return value

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError):
            raise PydanticCustomError(
                "invalid_timezone",
                "Choose a valid IANA timezone.",
            )
        return value

    @field_validator("schedule_time", mode="before")
    @classmethod
    def validate_schedule_time(cls, value: Any) -> time:
        if isinstance(value, time):
            parsed_value = value
        elif isinstance(value, str):
            try:
                parsed_value = time.fromisoformat(value)
            except ValueError:
                raise PydanticCustomError(
                    "invalid_schedule_time",
                    "Schedule time must be a valid time.",
                )
        else:
            raise PydanticCustomError(
                "invalid_schedule_time",
                "Schedule time must be a valid time.",
            )

        if parsed_value.tzinfo is not None:
            raise PydanticCustomError(
                "invalid_schedule_time_timezone",
                "Schedule time must not include a timezone.",
            )

        return parsed_value


class AgentSettingsResponse(BaseModel):
    enabled: bool
    allowed_sources: list[str]
    schedule_time: time
    timezone: str
    quiet_hours: QuietHours | None
    tone: ToneEnum
