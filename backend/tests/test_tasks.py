from collections.abc import Iterator
from pathlib import Path

import pytest

from app.models import Project, TaskStatus
from app.services.storage import ProjectStorage
from app.tasks.runner import InvalidTaskTransition, TaskRunner


@pytest.fixture
def runner(tmp_path: Path) -> Iterator[TaskRunner]:
    workspace_root = tmp_path / "workspace"
    storage = ProjectStorage(
        workspace_root=workspace_root,
        database_path=workspace_root / "state.sqlite3",
    )
    try:
        project = storage.create(Project(name="Task project"))
        yield TaskRunner(storage, project.id)
    finally:
        storage.close()


def test_task_can_succeed_and_persists_json_input_and_output(
    runner: TaskRunner,
) -> None:
    task = runner.create_task(
        task_type="render",
        input_json={"source": {"asset_id": "asset-1"}, "options": ["fast"]},
    )
    runner.mark_running(task.id, current_step="prepare")
    runner.update_progress(task.id, progress=42.5, current_step="encode")
    runner.mark_succeeded(
        task.id, output_json={"file": "output/final.mp4", "duration": 12.3}
    )

    restored = runner.get_task(task.id)
    assert restored.status is TaskStatus.SUCCEEDED
    assert restored.progress == 100
    assert restored.current_step == "completed"
    assert restored.error_message is None
    assert restored.input_json == {
        "source": {"asset_id": "asset-1"},
        "options": ["fast"],
    }
    assert restored.output_json == {"file": "output/final.mp4", "duration": 12.3}


def test_failed_task_can_retry_without_losing_input(runner: TaskRunner) -> None:
    task = runner.create_task(task_type="render", input_json={"source": "source/a.mp4"})
    runner.mark_running(task.id, current_step="render")
    runner.mark_failed(task.id, error_message="encoder exited with code 1")

    failed = runner.get_task(task.id)
    assert failed.status is TaskStatus.FAILED
    assert failed.error_message == "encoder exited with code 1"
    assert failed.input_json == {"source": "source/a.mp4"}

    retried = runner.retry_task(task.id)
    assert retried.status is TaskStatus.QUEUED
    assert retried.progress == 0
    assert retried.current_step is None
    assert retried.error_message is None
    assert retried.output_json == {}
    assert retried.input_json == {"source": "source/a.mp4"}


def test_queued_task_can_be_cancelled_and_invalid_transition_is_rejected(
    runner: TaskRunner,
) -> None:
    task = runner.create_task(task_type="render", input_json={})

    cancelled = runner.cancel_task(task.id)

    assert cancelled.status is TaskStatus.CANCELLED
    with pytest.raises(InvalidTaskTransition):
        runner.mark_running(task.id)


def test_running_task_can_be_cancelled(runner: TaskRunner) -> None:
    task = runner.create_task(task_type="render")

    runner.mark_running(task.id, current_step="prepare")
    cancelled = runner.cancel_task(task.id)

    assert cancelled.status is TaskStatus.CANCELLED
    assert cancelled.current_step == "cancelled"
