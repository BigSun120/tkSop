from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import StrEnum
from typing import Any, TypedDict
from uuid import uuid4


JSONDict = dict[str, Any]


class ConversationMessage(TypedDict, total=False):
    role: str
    content: str


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(kw_only=True)
class Entity:
    id: str = field(default_factory=lambda: str(uuid4()))
    created_at: datetime = field(default_factory=utc_now)
    updated_at: datetime = field(default_factory=utc_now)


@dataclass
class Project(Entity):
    name: str
    description: str = ""


@dataclass
class MediaAsset(Entity):
    project_id: str
    filename: str
    storage_path: str
    source_path: str | None = None
    import_mode: str = "copy"
    media_type: str = "application/octet-stream"
    size_bytes: int | None = None
    metadata: JSONDict = field(default_factory=dict)


@dataclass
class Provider(Entity):
    name: str
    provider_type: str
    config: JSONDict = field(default_factory=dict)


@dataclass
class VoiceProfile(Entity):
    name: str
    voice_id: str
    project_id: str | None = None
    provider_id: str | None = None
    settings: JSONDict = field(default_factory=dict)


@dataclass
class Conversation(Entity):
    project_id: str
    title: str = ""
    messages: list[ConversationMessage] = field(default_factory=list)


@dataclass
class ScriptVersion(Entity):
    project_id: str
    version: int
    content: str


@dataclass
class CoverVersion(Entity):
    project_id: str
    version: int
    image_path: str
    prompt: str = ""


class TaskStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass
class RenderTask(Entity):
    project_id: str
    task_type: str
    status: TaskStatus = TaskStatus.QUEUED
    progress: float = 0
    current_step: str | None = None
    error_message: str | None = None
    input_json: JSONDict = field(default_factory=dict)
    output_json: JSONDict = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.status, TaskStatus):
            try:
                self.status = TaskStatus(self.status)
            except ValueError as exc:
                raise ValueError(f"invalid task status: {self.status!r}") from exc
        if not 0 <= self.progress <= 100:
            raise ValueError("progress must be between 0 and 100")
