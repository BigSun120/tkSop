from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from ..models import Conversation, ScriptVersion
from ..providers.llm import OpenAICompatibleClient
from .storage import ProjectStorage


class ScriptServiceError(ValueError):
    pass


class ScriptNotFoundError(ScriptServiceError):
    pass


def _conversation_from_row(row: Any) -> Conversation:
    return Conversation(
        id=row["id"],
        project_id=row["project_id"],
        title=row["title"],
        messages=json.loads(row["messages_json"]),
        created_at=datetime.fromisoformat(row["created_at"]),
        updated_at=datetime.fromisoformat(row["updated_at"]),
    )


def _script_from_row(row: Any) -> ScriptVersion:
    return ScriptVersion(
        id=row["id"],
        project_id=row["project_id"],
        version=row["version"],
        content=row["content"],
        created_at=datetime.fromisoformat(row["created_at"]),
        updated_at=datetime.fromisoformat(row["updated_at"]),
    )


class ScriptService:
    def __init__(self, storage: ProjectStorage) -> None:
        self.storage = storage

    def list_versions(self, project_id: str) -> list[ScriptVersion]:
        if self.storage.get_project(project_id) is None:
            raise ScriptNotFoundError("project not found")
        rows = self.storage.connection.execute(
            "SELECT * FROM script_versions WHERE project_id = ? ORDER BY version DESC",
            (project_id,),
        ).fetchall()
        return [_script_from_row(row) for row in rows]

    def save_version(self, project_id: str, content: str) -> ScriptVersion:
        if self.storage.get_project(project_id) is None:
            raise ScriptNotFoundError("project not found")
        normalized_content = content.strip()
        if not normalized_content:
            raise ScriptServiceError("content cannot be empty")
        latest = self.storage.connection.execute(
            "SELECT COALESCE(MAX(version), 0) FROM script_versions WHERE project_id = ?",
            (project_id,),
        ).fetchone()[0]
        return self.storage.create(
            ScriptVersion(
                project_id=project_id,
                version=int(latest) + 1,
                content=normalized_content,
            )
        )

    def generate(
        self,
        project_id: str,
        *,
        topic: str,
        instruction: str,
        conversation_id: str | None,
        client: OpenAICompatibleClient,
        model: str | None = None,
    ) -> tuple[Conversation, ScriptVersion]:
        if self.storage.get_project(project_id) is None:
            raise ScriptNotFoundError("project not found")
        topic = topic.strip()
        instruction = instruction.strip()
        if not topic and not conversation_id:
            raise ScriptServiceError("topic cannot be empty for a new script")
        if conversation_id:
            conversation = self.storage.get(Conversation, conversation_id)
            if conversation is None or conversation.project_id != project_id:
                raise ScriptNotFoundError("conversation not found")
        else:
            conversation = Conversation(project_id=project_id, title=topic[:80])
            self.storage.create(conversation)

        if not conversation.messages:
            system = (
                "你是中文短视频口播文案编辑。面向小红书和抖音，关注女性成长、女性社会议题与女性权利。"
                "输出要有清晰观点、具体场景和自然口语节奏，不编造事实，不使用夸张标题党。"
                "默认生成约60-90秒可朗读的中文稿件，只输出可直接口播的正文。"
            )
            conversation.messages.append({"role": "system", "content": system})
        user_content = f"主题或素材：{topic or '沿用上一次主题'}\n本轮修改要求：{instruction or '请优化表达，让它更适合口播。'}"
        conversation.messages.append({"role": "user", "content": user_content})
        answer = client.complete(conversation.messages, model=model)
        conversation.messages.append({"role": "assistant", "content": answer})
        self.storage.update(conversation)
        latest = self.storage.connection.execute(
            "SELECT COALESCE(MAX(version), 0) FROM script_versions WHERE project_id = ?",
            (project_id,),
        ).fetchone()[0]
        version = self.storage.create(ScriptVersion(project_id=project_id, version=int(latest) + 1, content=answer))
        return conversation, version
