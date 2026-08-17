from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .models import TaskStatus


class InputSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ProviderSettingsResponse(InputSchema):
    id: str
    label: str
    configured: bool
    masked_api_key: str | None = None
    base_url: str
    model: str
    timeout_seconds: float


class SettingsResponse(InputSchema):
    providers: list[ProviderSettingsResponse]


class ProviderSettingsUpdate(InputSchema):
    api_key: str | None = None
    base_url: str | None = None
    model: str | None = None
    timeout_seconds: float | None = Field(default=None, gt=0)


class SettingsUpdate(InputSchema):
    providers: dict[str, ProviderSettingsUpdate]


class EntityResponse(InputSchema):
    id: str
    created_at: datetime
    updated_at: datetime


class ProjectCreate(InputSchema):
    name: str
    description: str = ""

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        normalized_name = value.strip()
        if not normalized_name:
            raise ValueError("Project name cannot be empty")
        return normalized_name


class ProjectUpdate(InputSchema):
    name: str | None = None
    description: str | None = None


class ProjectResponse(EntityResponse):
    name: str
    description: str = ""


class MediaAssetCreate(InputSchema):
    project_id: str
    filename: str
    storage_path: str
    source_path: str | None = None
    import_mode: Literal["copy", "reference"] = "copy"
    media_type: str = "application/octet-stream"
    size_bytes: int | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class MediaAssetResponse(EntityResponse):
    project_id: str
    filename: str
    storage_path: str
    source_path: str | None = None
    import_mode: Literal["copy", "reference"]
    media_type: str
    size_bytes: int | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class ProjectDetailResponse(ProjectResponse):
    assets: list[MediaAssetResponse] = Field(default_factory=list)


class EditorSegmentResponse(InputSchema):
    id: str
    start: float
    end: float
    deleted: bool = False


class EditorResponse(InputSchema):
    source_asset_id: str
    source_duration: float
    segments: list[EditorSegmentResponse]
    kept_time_ranges: list[tuple[float, float]]


class EditorSplitRequest(InputSchema):
    source_asset_id: str | None = None
    time: float


class EditorDeleteRequest(InputSchema):
    source_asset_id: str | None = None
    segment_id: str | None = None
    start: float | None = None
    end: float | None = None


class EditorResetRequest(InputSchema):
    source_asset_id: str | None = None


class ProviderCreate(InputSchema):
    name: str
    provider_type: str
    config: dict[str, Any] = Field(default_factory=dict)


class ProviderResponse(EntityResponse):
    name: str
    provider_type: str
    config: dict[str, Any] = Field(default_factory=dict)


class VoiceProfileCreate(InputSchema):
    project_id: str | None = None
    provider_id: str | None = None
    name: str
    voice_id: str
    settings: dict[str, Any] = Field(default_factory=dict)


class VoiceProfileResponse(EntityResponse):
    project_id: str | None = None
    provider_id: str | None = None
    name: str
    voice_id: str
    settings: dict[str, Any] = Field(default_factory=dict)


class VoiceProfileSummary(EntityResponse):
    project_id: str | None = None
    name: str
    voice_id: str
    provider: str
    model: str
    original_path: str | None = None


class VoiceCloneResponse(InputSchema):
    profile: VoiceProfileSummary


class VoiceSynthesizeRequest(InputSchema):
    text: str = Field(min_length=1, max_length=10000)
    project_id: str | None = None
    output_filename: str | None = Field(default=None, max_length=120)
    model: str | None = Field(default=None, max_length=120)
    speed: float = Field(default=1.0, ge=0.5, le=2.0)
    pitch: int = Field(default=0, ge=-12, le=12)
    volume: float = Field(default=1.0, ge=0.1, le=2.0)


class VoiceSynthesizeResponse(InputSchema):
    profile: VoiceProfileSummary
    output_path: str
    size_bytes: int


class ScriptGenerateRequest(InputSchema):
    topic: str = Field(default="", max_length=5000)
    instruction: str = Field(default="", max_length=5000)
    conversation_id: str | None = None
    model: str | None = Field(default=None, max_length=120)


class ScriptVersionSaveRequest(InputSchema):
    content: str = Field(min_length=1, max_length=30000)


class ConversationCreate(InputSchema):
    project_id: str
    title: str = ""
    messages: list[dict[str, Any]] = Field(default_factory=list)


class ConversationResponse(EntityResponse):
    project_id: str
    title: str = ""
    messages: list[dict[str, Any]] = Field(default_factory=list)


class ScriptVersionCreate(InputSchema):
    project_id: str
    version: int
    content: str


class ScriptVersionResponse(EntityResponse):
    project_id: str
    version: int
    content: str


class ScriptGenerateResponse(InputSchema):
    conversation_id: str
    version: ScriptVersionResponse


class CoverGenerateRequest(InputSchema):
    video_asset_id: str
    prompt: str = Field(min_length=1, max_length=3000)
    model: str | None = Field(default=None, max_length=120)


class CoverVersionCreate(InputSchema):
    project_id: str
    version: int
    image_path: str
    prompt: str = ""


class CoverVersionResponse(EntityResponse):
    project_id: str
    version: int
    image_path: str
    prompt: str = ""


class CoverGenerateResponse(InputSchema):
    version: CoverVersionResponse
    reference_path: str


class SubtitleGenerateRequest(InputSchema):
    audio_asset_id: str
    highlight_words: list[str] = Field(default_factory=list, max_length=50)
    model: str | None = Field(default=None, max_length=120)


class SubtitleGenerateResponse(InputSchema):
    subtitle_path: str
    style: str


class RenderTaskCreate(InputSchema):
    project_id: str
    task_type: str
    input_json: dict[str, Any] = Field(default_factory=dict)


class RenderTaskUpdate(InputSchema):
    status: TaskStatus | None = None
    progress: float | None = Field(default=None, ge=0, le=100)
    current_step: str | None = None
    error_message: str | None = None
    output_json: dict[str, Any] | None = None


class RenderTaskResponse(EntityResponse):
    project_id: str
    task_type: str
    status: TaskStatus
    progress: float
    current_step: str | None = None
    error_message: str | None = None
    input_json: dict[str, Any] = Field(default_factory=dict)
    output_json: dict[str, Any] = Field(default_factory=dict)


class AlignedRenderRequest(InputSchema):
    video_asset_id: str
    audio_asset_id: str
    output_filename: str = Field(default="aligned.mp4", min_length=1, max_length=120)
    tolerance: float = Field(default=0.5, ge=0, le=10)


class AlignedRenderResponse(InputSchema):
    task_id: str
    status: TaskStatus
    output_path: str | None = None
    target_duration: float | None = None
    strategy: str | None = None
    error_message: str | None = None
