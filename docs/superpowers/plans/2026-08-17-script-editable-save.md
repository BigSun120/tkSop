# 文案可编辑与版本保存实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 为文案工作台增加可编辑文本框、手动保存新版本、历史版本切换，并让固定音色语音页默认载入最新保存的文案。

**Architecture:** 复用已有 `script_versions` 表和项目级递增版本逻辑，不增加草稿表或覆盖更新接口。后端新增一个纯保存版本的 service/API；前端在现有文案工作台维护当前版本、草稿和保存状态，语音工作台通过现有文案列表接口读取最新版本。

**Tech Stack:** FastAPI、Pydantic、SQLite、React 19、TypeScript、Vitest、React Testing Library、Playwright。

---

## 文件与职责

- Modify: `backend/app/schemas.py` — 增加手动保存文案的请求模型。
- Modify: `backend/app/services/scripts.py` — 校验内容并创建下一个文案版本。
- Modify: `backend/app/api/scripts.py` — 暴露 `POST /api/projects/{project_id}/scripts/versions`，返回 `201`。
- Modify: `backend/tests/test_scripts.py` — 覆盖 service 的版本递增、空内容和不存在项目行为。
- Create: `backend/tests/test_scripts_api.py` — 覆盖保存接口的成功、校验失败和不存在项目响应。
- Modify: `frontend/src/lib/api.ts` — 增加保存版本的类型和请求方法。
- Modify: `frontend/src/features/scripts/ScriptWorkbench.tsx` — 增加当前文案编辑器、版本切换、未保存提示和保存动作。
- Create: `frontend/src/features/scripts/ScriptWorkbench.test.tsx` — 覆盖文案加载、编辑、保存失败和切换版本确认。
- Modify: `frontend/src/features/voices/VoiceWorkbench.tsx` — 进入语音页时自动载入最新保存的文案，同时保留手动修改能力。
- Create: `frontend/src/features/voices/VoiceWorkbench.test.tsx` — 覆盖最新文案自动填充。
- Modify: `frontend/src/styles.css` — 为文案编辑区、版本历史和保存状态增加与当前工作台一致的样式。

不修改数据库迁移：`script_versions` 已经包含本次所需字段。

### Task 1: 为 service 写保存新版本的失败测试

**Files:**
- Modify: `backend/tests/test_scripts.py`

- [ ] **Step 1: 增加测试依赖和三个行为测试**

在现有导入中加入：

```python
import pytest

from app.models import Project, ScriptVersion
from app.services.scripts import ScriptNotFoundError, ScriptService, ScriptServiceError
```

保留现有的 `Project`、`ScriptService` 导入，避免重复导入。追加以下测试：

```python
def test_manual_script_save_creates_next_version_and_preserves_history(tmp_path: Path) -> None:
    storage = ProjectStorage(workspace_root=tmp_path, database_path=tmp_path / "db.sqlite3")
    project = storage.create(Project(name="Editable script"))
    first = storage.create(ScriptVersion(project_id=project.id, version=1, content="AI draft"))

    saved = ScriptService(storage).save_version(project.id, "  Human edited draft  ")

    assert saved.version == 2
    assert saved.content == "Human edited draft"
    assert [item.version for item in ScriptService(storage).list_versions(project.id)] == [2, 1]
    assert first.content == "AI draft"
    storage.close()


@pytest.mark.parametrize("content", ["", "   ", "\n\t"])
def test_manual_script_save_rejects_blank_content(tmp_path: Path, content: str) -> None:
    storage = ProjectStorage(workspace_root=tmp_path, database_path=tmp_path / "db.sqlite3")
    project = storage.create(Project(name="Editable script"))

    with pytest.raises(ScriptServiceError, match="content cannot be empty"):
        ScriptService(storage).save_version(project.id, content)

    assert ScriptService(storage).list_versions(project.id) == []
    storage.close()


def test_manual_script_save_rejects_unknown_project(tmp_path: Path) -> None:
    storage = ProjectStorage(workspace_root=tmp_path, database_path=tmp_path / "db.sqlite3")

    with pytest.raises(ScriptNotFoundError, match="project not found"):
        ScriptService(storage).save_version("missing", "draft")

    storage.close()
```

- [ ] **Step 2: 运行测试确认当前实现会失败**

运行：

```powershell
python -m pytest backend/tests/test_scripts.py -q
```

预期：新增测试失败，错误为 `AttributeError`，因为 `ScriptService.save_version` 尚未存在；现有文案生成测试仍然通过。

- [ ] **Step 3: 提交失败测试**

```powershell
git add backend/tests/test_scripts.py
git commit -m "test: cover manual script version saving"
```

### Task 2: 实现 service 层的版本保存

**Files:**
- Modify: `backend/app/services/scripts.py:42-96`

- [ ] **Step 1: 添加最小的 `save_version` 方法**

在 `ScriptService.list_versions` 后加入：

```python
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
```

此方法只创建新版本，不更新或删除旧版本，也不修改 `Conversation`。

- [ ] **Step 2: 运行 service 测试确认通过**

运行：

```powershell
python -m pytest backend/tests/test_scripts.py -q
```

预期：该文件中的所有测试通过，新增保存版本测试验证版本 `2` 排在版本 `1` 前面。

- [ ] **Step 3: 提交 service 实现**

```powershell
git add backend/app/services/scripts.py
git commit -m "feat: save edited script as new version"
```

### Task 3: 增加保存版本的 API 合约和接口测试

**Files:**
- Modify: `backend/app/schemas.py:180-214`
- Modify: `backend/app/api/scripts.py:1-62`
- Create: `backend/tests/test_scripts_api.py`

- [ ] **Step 1: 写 API 失败测试和测试 fixture**

创建 `backend/tests/test_scripts_api.py`，使用项目接口已有的依赖覆盖模式：

```python
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.api.projects import get_project_storage
from app.main import app
from app.services.storage import ProjectStorage


@pytest.fixture
def scripts_client(tmp_path: Path) -> Iterator[TestClient]:
    workspace_root = tmp_path / "workspace"
    storage = ProjectStorage(
        workspace_root=workspace_root,
        database_path=workspace_root / "state.sqlite3",
    )
    app.dependency_overrides[get_project_storage] = lambda: storage
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()
        storage.close()


def create_project(client: TestClient) -> dict:
    response = client.post("/api/projects", json={"name": "Script project"})
    assert response.status_code == 201
    return response.json()


def test_save_script_version_returns_created_version(scripts_client: TestClient) -> None:
    project = create_project(scripts_client)

    response = scripts_client.post(
        f"/api/projects/{project['id']}/scripts/versions",
        json={"content": "  Edited script  "},
    )

    assert response.status_code == 201
    assert response.json()["project_id"] == project["id"]
    assert response.json()["version"] == 1
    assert response.json()["content"] == "Edited script"


@pytest.mark.parametrize("content", ["", "   "])
def test_save_script_version_rejects_blank_content(
    scripts_client: TestClient, content: str
) -> None:
    project = create_project(scripts_client)

    response = scripts_client.post(
        f"/api/projects/{project['id']}/scripts/versions",
        json={"content": content},
    )

    assert response.status_code == 422


def test_save_script_version_returns_404_for_unknown_project(
    scripts_client: TestClient,
) -> None:
    response = scripts_client.post(
        "/api/projects/missing/scripts/versions",
        json={"content": "Edited script"},
    )

    assert response.status_code == 404
```

- [ ] **Step 2: 运行 API 测试确认路由尚未存在**

运行：

```powershell
python -m pytest backend/tests/test_scripts_api.py -q
```

预期：保存接口测试失败，因为请求当前返回 `404`。

- [ ] **Step 3: 增加请求模型**

在 `backend/app/schemas.py` 的 `ScriptGenerateRequest` 后加入：

```python
class ScriptVersionSaveRequest(InputSchema):
    content: str = Field(min_length=1, max_length=30000)
```

`min_length` 防止完全空字符串，service 层继续负责空白字符串校验。

- [ ] **Step 4: 增加 `201` 保存路由**

把 `backend/app/api/scripts.py` 的导入改为：

```python
from fastapi import APIRouter, Depends, HTTPException, status

from ..schemas import (
    ScriptGenerateRequest,
    ScriptGenerateResponse,
    ScriptVersionResponse,
    ScriptVersionSaveRequest,
)
```

在 `list_scripts` 与 `generate_script` 之间加入：

```python
@router.post(
    "/versions",
    response_model=ScriptVersionResponse,
    status_code=status.HTTP_201_CREATED,
)
def save_script_version(
    project_id: str,
    payload: ScriptVersionSaveRequest,
    storage: ProjectStorage = Depends(get_project_storage),
) -> ScriptVersionResponse:
    try:
        version = ScriptService(storage).save_version(project_id, payload.content)
    except ScriptNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ScriptServiceError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return ScriptVersionResponse.model_validate(version.__dict__)
```

- [ ] **Step 5: 运行 API 和完整后端测试确认通过**

运行：

```powershell
python -m pytest backend/tests/test_scripts_api.py backend/tests/test_scripts.py -q
python -m pytest -q
```

预期：新增 API 测试和全部后端测试通过。

- [ ] **Step 6: 提交 API 实现**

```powershell
git add backend/app/schemas.py backend/app/api/scripts.py backend/tests/test_scripts_api.py
git commit -m "feat: expose edited script version endpoint"
```

### Task 4: 增加前端保存 API 方法和文案工作台行为测试

**Files:**
- Modify: `frontend/src/lib/api.ts:287-299`
- Create: `frontend/src/features/scripts/ScriptWorkbench.test.tsx`

- [ ] **Step 1: 增加前端保存方法**

在 `ScriptVersion` 类型后增加：

```typescript
export type ScriptVersionSaveRequest = { content: string };
```

在 `scriptsApi` 中增加：

```typescript
  saveVersion(projectId: string, payload: ScriptVersionSaveRequest): Promise<ScriptVersion> {
    return request<ScriptVersion>(`/api/projects/${encodeURIComponent(projectId)}/scripts/versions`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },
```

- [ ] **Step 2: 写文案工作台行为测试**

创建 `frontend/src/features/scripts/ScriptWorkbench.test.tsx`：

```tsx
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ScriptWorkbench } from "./ScriptWorkbench";
import { scriptsApi, type ScriptVersion } from "../../lib/api";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

const versionOne: ScriptVersion = {
  id: "script-1",
  project_id: "project-1",
  version: 1,
  content: "第一版文案",
  created_at: "2026-01-01T00:00:00Z",
  updated_at: "2026-01-01T00:00:00Z",
};

const versionTwo: ScriptVersion = {
  ...versionOne,
  id: "script-2",
  version: 2,
  content: "第二版文案",
};

it("loads the latest version into an editable draft and saves a new version", async () => {
  vi.spyOn(scriptsApi, "list").mockResolvedValue([versionTwo, versionOne]);
  const saveVersion = vi.spyOn(scriptsApi, "saveVersion").mockResolvedValue({
    ...versionTwo,
    id: "script-3",
    version: 3,
    content: "人工修改后的文案",
  });
  render(<ScriptWorkbench projectId="project-1" />);

  const editor = await screen.findByRole("textbox", { name: "当前文案" });
  expect(editor).toHaveValue("第二版文案");
  fireEvent.change(editor, { target: { value: "人工修改后的文案" } });
  expect(screen.getByText("未保存修改")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "保存为新版本" }));

  await waitFor(() => expect(saveVersion).toHaveBeenCalledWith("project-1", { content: "人工修改后的文案" }));
  expect(await screen.findByText("已保存第 3 版")).toBeTruthy();
  expect(screen.getByText("第 3 版")).toBeTruthy();
});

it("keeps the draft when saving fails", async () => {
  vi.spyOn(scriptsApi, "list").mockResolvedValue([versionOne]);
  vi.spyOn(scriptsApi, "saveVersion").mockRejectedValue(new Error("保存服务不可用"));
  render(<ScriptWorkbench projectId="project-1" />);

  const editor = await screen.findByRole("textbox", { name: "当前文案" });
  fireEvent.change(editor, { target: { value: "仍要保留的修改" } });
  fireEvent.click(screen.getByRole("button", { name: "保存为新版本" }));

  await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("保存服务不可用"));
  expect(editor).toHaveValue("仍要保留的修改");
});

it("asks before discarding unsaved changes when switching versions", async () => {
  vi.spyOn(scriptsApi, "list").mockResolvedValue([versionTwo, versionOne]);
  vi.spyOn(window, "confirm").mockReturnValue(false);
  render(<ScriptWorkbench projectId="project-1" />);

  const editor = await screen.findByRole("textbox", { name: "当前文案" });
  fireEvent.change(editor, { target: { value: "未保存内容" } });
  fireEvent.click(screen.getByRole("button", { name: "编辑第 1 版" }));

  expect(window.confirm).toHaveBeenCalledOnce();
  expect(editor).toHaveValue("未保存内容");
});
```

- [ ] **Step 3: 运行前端测试确认编辑器行为尚未实现**

运行：

```powershell
cd frontend
npm test -- --run src/features/scripts/ScriptWorkbench.test.tsx
```

预期：测试失败，因为当前工作台没有名为“当前文案”的可编辑文本框、保存按钮和版本切换按钮。

- [ ] **Step 4: 提交前端 API 方法与失败测试**

```powershell
git add frontend/src/lib/api.ts frontend/src/features/scripts/ScriptWorkbench.test.tsx
git commit -m "test: define editable script workbench behavior"
```

### Task 5: 实现文案编辑器、版本切换和保存反馈

**Files:**
- Modify: `frontend/src/features/scripts/ScriptWorkbench.tsx`
- Modify: `frontend/src/styles.css`

- [ ] **Step 1: 增加编辑器状态和版本初始化逻辑**

在 `ScriptWorkbench` 中使用以下状态和派生值：

```tsx
const [versions, setVersions] = useState<ScriptVersion[]>([]);
const [selectedVersionId, setSelectedVersionId] = useState<string>();
const [draftContent, setDraftContent] = useState("");
const [savedContent, setSavedContent] = useState("");
const [loadingVersions, setLoadingVersions] = useState(true);
const [saving, setSaving] = useState(false);
const hasUnsavedChanges = draftContent !== savedContent;
```

加载版本时将列表第一项（版本号最大）设为当前版本：

```tsx
useEffect(() => {
  let active = true;
  setLoadingVersions(true);
  void scriptsApi.list(projectId)
    .then((next) => {
      if (!active) return;
      const latest = next[0];
      setVersions(next);
      setSelectedVersionId(latest?.id);
      setDraftContent(latest?.content ?? "");
      setSavedContent(latest?.content ?? "");
    })
    .catch((error) => {
      if (active) setMessage(error instanceof Error ? error.message : "文案加载失败");
    })
    .finally(() => {
      if (active) setLoadingVersions(false);
    });
  return () => { active = false; };
}, [projectId]);
```

- [ ] **Step 2: 实现版本切换、保存和生成后的当前版本同步**

增加以下局部函数：

```tsx
const selectVersion = (version: ScriptVersion) => {
  if (hasUnsavedChanges && !window.confirm("当前修改还未保存，确定切换版本吗？")) return;
  setSelectedVersionId(version.id);
  setDraftContent(version.content);
  setSavedContent(version.content);
  setMessage(`已载入第 ${version.version} 版`);
};

const saveVersion = async () => {
  const content = draftContent.trim();
  if (!content) {
    setMessage("文案不能为空");
    return;
  }
  setSaving(true);
  setMessage("");
  try {
    const saved = await scriptsApi.saveVersion(projectId, { content });
    setVersions((current) => [saved, ...current.filter((item) => item.id !== saved.id)]);
    setSelectedVersionId(saved.id);
    setDraftContent(saved.content);
    setSavedContent(saved.content);
    setMessage(`已保存第 ${saved.version} 版`);
  } catch (error) {
    setMessage(error instanceof Error ? error.message : "文案保存失败");
  } finally {
    setSaving(false);
  }
};
```

生成新 AI 版本前，如果有未保存手动修改，先显示“请先保存当前修改”，不让生成操作覆盖编辑区；生成成功后将返回版本同步成当前版本：

```tsx
if (hasUnsavedChanges) {
  setMessage("请先保存当前修改，再继续生成文案");
  return;
}
// existing generate request...
setVersions((current) => [result.version, ...current.filter((item) => item.id !== result.version.id)]);
setSelectedVersionId(result.version.id);
setDraftContent(result.version.content);
setSavedContent(result.version.content);
```

- [ ] **Step 3: 替换只读版本列表为编辑器和历史操作**

保持主题、修改要求和 AI 生成控件；将现有 `pre` 版本展示改为以下结构：

```tsx
<section className="script-editor-panel" aria-labelledby="current-script-heading">
  <div className="section-heading">
    <div>
      <p className="eyebrow">当前版本</p>
      <h3 id="current-script-heading">编辑口播文案</h3>
      <p>AI 只负责起稿，最终内容以你保存的版本为准。</p>
    </div>
    {hasUnsavedChanges ? <span className="unsaved-badge">未保存修改</span> : null}
  </div>
  <label className="field" htmlFor="current-script-editor">
    <span>当前文案</span>
    <textarea
      id="current-script-editor"
      name="current-script-editor"
      aria-label="当前文案"
      value={draftContent}
      onChange={(event) => setDraftContent(event.target.value)}
      disabled={loadingVersions || saving}
      rows={14}
      placeholder="生成或载入一个版本后，在这里修改口播文案…"
    />
  </label>
  <div className="form-actions">
    <button type="button" onClick={() => void saveVersion()} disabled={saving || loadingVersions || !hasUnsavedChanges}>
      {saving ? "保存中…" : "保存为新版本"}
    </button>
    <span className="muted">保存后会产生新的版本号，原版本不会被覆盖。</span>
  </div>
</section>

<section className="script-history" aria-labelledby="script-history-heading">
  <div className="section-heading">
    <div><h3 id="script-history-heading">版本历史</h3><p>选择任意版本继续修改。</p></div>
  </div>
  {versions.map((version) => (
    <article className={`script-history-item${selectedVersionId === version.id ? " is-current" : ""}`} key={version.id}>
      <div>
        <strong>第 {version.version} 版</strong>
        <p>{version.content.slice(0, 120)}{version.content.length > 120 ? "…" : ""}</p>
      </div>
      <button type="button" onClick={() => selectVersion(version)} disabled={saving}>
        {selectedVersionId === version.id ? "当前版本" : `编辑第 ${version.version} 版`}
      </button>
    </article>
  ))}
</section>
```

列表为空时显示“还没有文案版本，先生成一版”；加载失败时在 `role="status"` 区域显示错误。

- [ ] **Step 4: 添加工作台样式并通过前端行为测试**

在 `frontend/src/styles.css` 末尾追加与现有变量一致的样式：

```css
.script-workbench { display: grid; gap: 18px; }
.script-editor-panel, .script-history { border: 1px solid var(--line); border-radius: 18px; background: var(--surface); padding: 22px; }
.script-editor-panel textarea { min-height: 320px; resize: vertical; line-height: 1.8; }
.unsaved-badge { border-radius: 999px; background: #fff3d6; color: #9a6700; padding: 6px 10px; font-size: 12px; font-weight: 700; }
.script-history { display: grid; gap: 10px; }
.script-history-item { display: flex; align-items: flex-start; justify-content: space-between; gap: 16px; border: 1px solid var(--line); border-radius: 14px; padding: 14px; }
.script-history-item.is-current { border-color: #e7ad9d; background: var(--accent-soft); }
.script-history-item p { margin: 6px 0 0; color: var(--muted); line-height: 1.6; white-space: pre-wrap; }
@media (max-width: 680px) { .script-history-item { display: grid; } }
```

给最外层 section 添加 `className="script-workbench"`，移除这部分旧的内联边框样式。

运行：

```powershell
cd frontend
npm test -- --run src/features/scripts/ScriptWorkbench.test.tsx
npm run build
```

预期：文案工作台测试全部通过，构建通过。

- [ ] **Step 5: 提交文案编辑器实现**

```powershell
git add frontend/src/features/scripts/ScriptWorkbench.tsx frontend/src/styles.css
git commit -m "feat: add editable script version workbench"
```

### Task 6: 让语音工作台默认载入当前文案

**Files:**
- Modify: `frontend/src/features/voices/VoiceWorkbench.tsx`
- Create: `frontend/src/features/voices/VoiceWorkbench.test.tsx`

- [ ] **Step 1: 写语音页自动填充测试**

创建测试，mock `voicesApi.list` 返回一个音色，mock `scriptsApi.list` 返回版本 `2` 和版本 `1`，渲染 `VoiceWorkbench` 后断言口播文本框内容为版本 `2`：

```tsx
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { VoiceWorkbench } from "./VoiceWorkbench";
import { scriptsApi, voicesApi } from "../../lib/api";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("VoiceWorkbench", () => {
  it("loads the latest saved script into the speech text box", async () => {
    vi.spyOn(voicesApi, "list").mockResolvedValue([]);
    vi.spyOn(scriptsApi, "list").mockResolvedValue([
      { id: "script-2", project_id: "project-1", version: 2, content: "最新保存文案", created_at: "2026-01-01T00:00:00Z", updated_at: "2026-01-01T00:00:00Z" },
      { id: "script-1", project_id: "project-1", version: 1, content: "旧文案", created_at: "2026-01-01T00:00:00Z", updated_at: "2026-01-01T00:00:00Z" },
    ]);

    render(<VoiceWorkbench projectId="project-1" />);

    expect(await screen.findByDisplayValue("最新保存文案")).toBeTruthy();
  });
});
```

- [ ] **Step 2: 运行测试确认自动填充尚未实现**

运行：

```powershell
cd frontend
npm test -- --run src/features/voices/VoiceWorkbench.test.tsx
```

预期：测试失败，因为当前 VoiceWorkbench 不会读取 `scriptsApi.list`。

- [ ] **Step 3: 在语音页加载最新文案但保留手动编辑**

在 `VoiceWorkbench.tsx` 增加导入和 effect：

```tsx
import { voicesApi, scriptsApi, type VoiceProfile } from "../../lib/api";

useEffect(() => {
  void scriptsApi.list(projectId)
    .then((versions) => {
      if (versions[0]) setText(versions[0].content);
    })
    .catch(() => undefined);
}, [projectId]);
```

这个 effect 只在进入项目语音页时初始化文本；用户之后仍可直接编辑文本框，保存后的文案不会被语音页操作覆盖。

- [ ] **Step 4: 运行语音测试和完整前端测试**

运行：

```powershell
cd frontend
npm test -- --run src/features/voices/VoiceWorkbench.test.tsx src/features/scripts/ScriptWorkbench.test.tsx
npm test -- --run
npm run build
```

预期：新增测试、原有测试和构建全部通过。

- [ ] **Step 5: 提交语音页联动**

```powershell
git add frontend/src/features/voices/VoiceWorkbench.tsx frontend/src/features/voices/VoiceWorkbench.test.tsx
git commit -m "feat: preload latest script for voice synthesis"
```

### Task 7: 完成回归检查、浏览器确认和推送

**Files:**
- No additional source files; only inspect the changes from Tasks 1–6.

- [ ] **Step 1: 运行完整后端测试**

```powershell
python -m pytest -q
```

预期：全部后端测试通过。

- [ ] **Step 2: 运行完整前端测试和构建**

```powershell
cd frontend
npm test -- --run
npm run build
```

预期：Vitest 全部通过，TypeScript 检查和 Vite 构建通过。

- [ ] **Step 3: 检查补丁格式和用户未跟踪文件**

```powershell
cd ..
git diff --check
git status --short
```

确认只把本功能相关文件加入提交；保留已有的 `.superpowers/` 和 `docs/superpowers/plans/2026-08-17-reversible-editor-panel.md`，不修改、不暂存。

- [ ] **Step 4: 浏览器确认完整用户流程**

打开 `http://localhost:5173`，进入一个已有项目的“文案”页，确认：

1. 已有最新版本出现在“当前文案”文本框中。
2. 修改文本后出现“未保存修改”。
3. 点击“保存为新版本”后版本号递增，原版本仍在历史列表中。
4. 刷新页面后新版本仍然是当前文案。
5. 修改后点击历史版本会先询问，取消询问不会丢失输入内容。
6. 进入“音色”页后，口播文案文本框自动出现最新保存版本，但仍可继续手动修改。

- [ ] **Step 5: 推送已验证实现**

```powershell
git push origin main
```

预期：本地 `main` 成功推送到 `origin/main`，工作区只剩用户原有未跟踪文件。

## 计划自检

- 设计文档中的版本化保存、空内容校验、历史切换、保存失败保留草稿、语音页默认载入和回归测试均有对应任务。
- 未增加数据库迁移、自动保存、版本删除或 AI 会话改写，和已确认的范围一致。
- 前后端类型均使用 `ScriptVersion`，保存 API 的请求体统一为 `{ content: string }`，返回统一为 `ScriptVersion`。
- 未使用未定义的接口、文件或组件；所有新测试路径和导入路径均对应现有项目结构。
