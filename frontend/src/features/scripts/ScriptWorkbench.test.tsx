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

describe("ScriptWorkbench", () => {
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
    expect((editor as HTMLTextAreaElement).value).toBe("第二版文案");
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

    await waitFor(() => expect(screen.getByRole("status").textContent).toContain("保存服务不可用"));
    expect((editor as HTMLTextAreaElement).value).toBe("仍要保留的修改");
  });

  it("asks before discarding unsaved changes when switching versions", async () => {
    vi.spyOn(scriptsApi, "list").mockResolvedValue([versionTwo, versionOne]);
    vi.spyOn(window, "confirm").mockReturnValue(false);
    render(<ScriptWorkbench projectId="project-1" />);

    const editor = await screen.findByRole("textbox", { name: "当前文案" });
    fireEvent.change(editor, { target: { value: "未保存内容" } });
    fireEvent.click(screen.getByRole("button", { name: "编辑第 1 版" }));

    expect(window.confirm).toHaveBeenCalledOnce();
    expect((editor as HTMLTextAreaElement).value).toBe("未保存内容");
  });
});
