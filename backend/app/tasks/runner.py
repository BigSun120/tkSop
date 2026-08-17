from collections.abc import Callable
from typing import Any

from ..models import RenderTask, TaskStatus
from ..services.storage import ProjectStorage


class InvalidTaskTransition(ValueError):
    """Raised when a task lifecycle operation is not valid for its status."""


class TaskRunner:
    def __init__(self, storage: ProjectStorage, project_id: str | None = None) -> None:
        self.storage = storage
        self.project_id = project_id

    def create_task(
        self,
        task_type: str,
        input_json: dict[str, Any] | None = None,
        project_id: str | None = None,
    ) -> RenderTask:
        resolved_project_id = project_id or self.project_id
        if not resolved_project_id:
            raise ValueError("project_id is required to create a task")
        task = RenderTask(
            project_id=resolved_project_id,
            task_type=task_type,
            input_json={} if input_json is None else input_json,
        )
        return self.storage.create_task(task)

    def get_task(self, task_id: str) -> RenderTask:
        task = self.storage.get_task(task_id)
        if task is None:
            raise KeyError(f"task not found: {task_id}")
        return task

    def mark_running(
        self, task_id: str, current_step: str | None = None
    ) -> RenderTask:
        task = self._require_status(task_id, TaskStatus.QUEUED)
        task.status = TaskStatus.RUNNING
        task.current_step = current_step
        task.error_message = None
        return self.storage.update_task(task)

    def update_progress(
        self, task_id: str, progress: float, current_step: str | None = None
    ) -> RenderTask:
        task = self._require_status(task_id, TaskStatus.RUNNING)
        if not 0 <= progress <= 100:
            raise ValueError("progress must be between 0 and 100")
        task.progress = progress
        if current_step is not None:
            task.current_step = current_step
        return self.storage.update_task(task)

    def mark_succeeded(
        self, task_id: str, output_json: dict[str, Any] | None = None
    ) -> RenderTask:
        task = self._require_status(task_id, TaskStatus.RUNNING)
        task.status = TaskStatus.SUCCEEDED
        task.progress = 100
        task.current_step = "completed"
        task.error_message = None
        task.output_json = {} if output_json is None else output_json
        return self.storage.update_task(task)

    def mark_failed(self, task_id: str, error_message: str) -> RenderTask:
        task = self._require_status(task_id, TaskStatus.RUNNING)
        task.status = TaskStatus.FAILED
        task.error_message = error_message
        return self.storage.update_task(task)

    def retry_task(self, task_id: str) -> RenderTask:
        task = self._require_status(task_id, TaskStatus.FAILED)
        task.status = TaskStatus.QUEUED
        task.progress = 0
        task.current_step = None
        task.error_message = None
        task.output_json = {}
        return self.storage.update_task(task)

    def cancel_task(self, task_id: str) -> RenderTask:
        task = self.get_task(task_id)
        if task.status not in {TaskStatus.QUEUED, TaskStatus.RUNNING}:
            raise InvalidTaskTransition(
                f"cannot cancel task in status {task.status.value}"
            )
        task.status = TaskStatus.CANCELLED
        task.current_step = "cancelled"
        return self.storage.update_task(task)

    # Compatibility names retained for existing callers of the initial skeleton.
    def start_task(self, task_id: str, current_step: str | None = None) -> RenderTask:
        return self.mark_running(task_id, current_step)

    def succeed_task(
        self, task_id: str, output_json: dict[str, Any] | None = None
    ) -> RenderTask:
        return self.mark_succeeded(task_id, output_json)

    def fail_task(self, task_id: str, error_message: str) -> RenderTask:
        return self.mark_failed(task_id, error_message)

    def run(
        self,
        task_id: str,
        handler: Callable[[RenderTask], dict[str, Any] | None],
    ) -> RenderTask:
        task = self.mark_running(task_id)
        try:
            output_json = handler(task)
        except Exception as exc:
            return self.mark_failed(task_id, str(exc))
        return self.mark_succeeded(task_id, output_json)

    def _require_status(self, task_id: str, expected: TaskStatus) -> RenderTask:
        task = self.get_task(task_id)
        if task.status is not expected:
            raise InvalidTaskTransition(
                f"expected {expected.value}, got {task.status.value}"
            )
        return task
