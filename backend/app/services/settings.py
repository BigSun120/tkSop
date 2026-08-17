from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from ..config import settings
from .storage import ProjectStorage


@dataclass(frozen=True)
class ProviderDefinition:
    id: str
    label: str
    api_key_attr: str
    base_url_attr: str
    model_attr: str
    timeout_attr: str


PROVIDER_DEFINITIONS: tuple[ProviderDefinition, ...] = (
    ProviderDefinition("minimax", "MiniMax 语音", "minimax_api_key", "minimax_base_url", "minimax_model", "minimax_timeout_seconds"),
    ProviderDefinition("llm", "LLM 文案模型", "llm_api_key", "llm_base_url", "llm_model", "llm_timeout_seconds"),
    ProviderDefinition("image", "图片生成", "image_api_key", "image_base_url", "image_model", "image_timeout_seconds"),
    ProviderDefinition("stt", "语音识别", "stt_api_key", "stt_base_url", "stt_model", "stt_timeout_seconds"),
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _definition(provider_id: str) -> ProviderDefinition:
    for item in PROVIDER_DEFINITIONS:
        if item.id == provider_id:
            return item
    raise KeyError(f"unknown provider: {provider_id}")


def _stored(storage: ProjectStorage) -> dict[str, dict[str, Any]]:
    rows = storage.connection.execute(
        "SELECT provider_id, config_json FROM app_settings"
    ).fetchall()
    result: dict[str, dict[str, Any]] = {}
    for row in rows:
        try:
            payload = json.loads(row["config_json"])
        except (TypeError, json.JSONDecodeError):
            payload = {}
        if isinstance(payload, dict):
            result[row["provider_id"]] = payload
    return result


def effective_provider_config(storage: ProjectStorage, provider_id: str) -> dict[str, Any]:
    """Return raw runtime config; API keys from this function never go to the UI."""
    definition = _definition(provider_id)
    fallback = {
        "api_key": getattr(settings, definition.api_key_attr),
        "base_url": getattr(settings, definition.base_url_attr),
        "model": getattr(settings, definition.model_attr),
        "timeout_seconds": getattr(settings, definition.timeout_attr),
    }
    stored = _stored(storage).get(provider_id, {})
    result = {**fallback, **{key: value for key, value in stored.items() if value is not None}}
    return result


def mask_api_key(value: str | None) -> str | None:
    if not value:
        return None
    if len(value) <= 8:
        return "********"
    return f"{value[:4]}****{value[-4:]}"


def public_provider_configs(storage: ProjectStorage) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for definition in PROVIDER_DEFINITIONS:
        config = effective_provider_config(storage, definition.id)
        api_key = config.get("api_key")
        result.append(
            {
                "id": definition.id,
                "label": definition.label,
                "configured": bool(api_key),
                "masked_api_key": mask_api_key(api_key),
                "base_url": config.get("base_url", ""),
                "model": config.get("model", ""),
                "timeout_seconds": float(config.get("timeout_seconds", 120)),
            }
        )
    return result


def save_provider_configs(
    storage: ProjectStorage,
    payload: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    now = _now()
    for provider_id, values in payload.items():
        definition = _definition(provider_id)
        if not isinstance(values, dict):
            raise ValueError(f"settings for {provider_id} must be an object")
        current = _stored(storage).get(provider_id, {})
        config = effective_provider_config(storage, provider_id)
        api_key = values.get("api_key")
        if isinstance(api_key, str) and api_key.strip():
            config["api_key"] = api_key.strip()
        elif "api_key" in values and not isinstance(api_key, str):
            raise ValueError(f"api_key for {provider_id} must be a string")
        for field in ("base_url", "model", "timeout_seconds"):
            if field in values and values[field] is not None:
                value = values[field]
                if field == "timeout_seconds":
                    value = float(value)
                    if value <= 0:
                        raise ValueError("timeout_seconds must be greater than zero")
                elif not isinstance(value, str) or not value.strip():
                    raise ValueError(f"{field} for {provider_id} cannot be empty")
                config[field] = value
        # Keep only fields understood by the runtime. An empty api_key never
        # overwrites an existing stored key because config started with fallback
        # plus the current persisted values.
        stored_config = {
            "api_key": config.get("api_key"),
            "base_url": config["base_url"],
            "model": config["model"],
            "timeout_seconds": config["timeout_seconds"],
        }
        storage.connection.execute(
            """
            INSERT INTO app_settings(provider_id, config_json, created_at, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(provider_id) DO UPDATE SET
                config_json = excluded.config_json,
                updated_at = excluded.updated_at
            """,
            (provider_id, json.dumps(stored_config, ensure_ascii=False), now, now),
        )
    storage.connection.commit()
    return public_provider_configs(storage)
