from __future__ import annotations

from pathlib import Path

import httpx

from app.models import Project
from app.providers.llm import OpenAICompatibleClient
from app.services.scripts import ScriptService
from app.services.storage import ProjectStorage


def test_script_generation_keeps_versions_and_conversation(tmp_path: Path) -> None:
    storage = ProjectStorage(workspace_root=tmp_path, database_path=tmp_path / "db.sqlite3")
    project = storage.create(Project(name="文案项目"))
    calls: list[list[dict[str, str]]] = []

    class FakeLLM:
        def complete(self, messages: list[dict[str, str]], *, model: str | None = None) -> str:
            calls.append(messages)
            return f"第{len(calls)}版口播稿"

    service = ScriptService(storage)
    conversation, first = service.generate(
        project.id,
        topic="职场女性不必证明自己很累",
        instruction="先给出有共鸣的第一版",
        conversation_id=None,
        client=FakeLLM(),  # type: ignore[arg-type]
    )
    _, second = service.generate(
        project.id,
        topic="",
        instruction="语气更坚定，开头更抓人",
        conversation_id=conversation.id,
        client=FakeLLM(),  # type: ignore[arg-type]
    )
    assert first.version == 1
    assert second.version == 2
    assert len(calls[1]) > len(calls[0])
    assert [item.version for item in service.list_versions(project.id)] == [2, 1]
    storage.close()


def test_openai_compatible_client_extracts_completion_and_hides_key() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/chat/completions"
        return httpx.Response(200, json={"choices": [{"message": {"content": "  好的稿子  "}}]})

    http_client = httpx.Client(transport=httpx.MockTransport(handler))
    client = OpenAICompatibleClient(
        "secret-key",
        base_url="https://example.test/v1",
        model="model-a",
        client=http_client,
    )
    assert client.complete([{"role": "user", "content": "写一版"}]) == "好的稿子"
    client.close()
