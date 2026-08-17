import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import App from "../src/app/App";
import { ProjectWorkspace, type ImportMode, type ImportStatus } from "../src/features/projects/ProjectWorkspace";
import type { ProjectDetail } from "../src/lib/api";

afterEach(() => cleanup());

const project: ProjectDetail = {
  id: "project-1",
  name: "测试项目",
  description: "项目描述",
  created_at: "2026-01-01T00:00:00",
  updated_at: "2026-01-01T00:00:00",
  assets: [],
};

function renderWorkspace(overrides: Partial<Parameters<typeof ProjectWorkspace>[0]> = {}) {
  return render(
    <ProjectWorkspace
      project={project}
      importing={false}
      importStatus="idle"
      importMessage=""
      importMode="copy"
      localPath=""
      onImportModeChange={vi.fn()}
      onLocalPathChange={vi.fn()}
      onImportLocalPath={vi.fn()}
      onDuplicate={vi.fn()}
      onUpload={vi.fn()}
      {...overrides}
    />,
  );
}

describe("App", () => {
  it("renders the product name and new project action", () => {
    render(<App />);

    expect(screen.getByText("口播视频生产工作台")).toBeTruthy();
    expect(screen.getByRole("button", { name: "新建项目" })).toBeTruthy();
  });
});

describe("ProjectWorkspace", () => {
  it("renders the four workflow sections and import controls", () => {
    renderWorkspace();

    expect(screen.getByRole("heading", { name: "content" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "media/editing" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "cover" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "render" })).toBeTruthy();
    expect(screen.getByLabelText("上传文件（copy）")).toBeTruthy();
    expect(screen.getByRole("combobox", { name: "导入模式" })).toBeTruthy();
    expect(screen.getByTestId("import-status").getAttribute("aria-live")).toBe("polite");
  });

  it.each([
    ["success", "已成功导入 clip.txt"],
    ["error", "导入失败：文件类型不支持"],
    ["duplicate", "文件已存在：clip.txt"],
  ] as [ImportStatus, string][]) (
    "shows the %s import feedback in the live status region",
    (status, message) => {
      renderWorkspace({ importStatus: status, importMessage: message });

      expect(screen.getByRole("status").textContent).toContain(message);
    },
  );

  it("shows uploading feedback while import controls are disabled", () => {
    renderWorkspace({ importing: true, importStatus: "uploading" });

    expect(screen.getByRole("status").textContent).toContain("导入中");
    expect((screen.getByLabelText("上传文件（copy）") as HTMLInputElement).disabled).toBe(true);
    expect((screen.getByRole("combobox", { name: "导入模式" }) as HTMLSelectElement).disabled).toBe(true);
  });

  it("reports duplicate uploaded files without starting an upload", () => {
    const duplicateProject = { ...project, assets: [{
      id: "asset-1",
      project_id: project.id,
      filename: "clip.txt",
      storage_path: "source/clip.txt",
      source_path: null,
      import_mode: "copy" as const,
      media_type: "text/plain",
      size_bytes: 10,
      metadata: {},
      created_at: "2026-01-01T00:00:00",
      updated_at: "2026-01-01T00:00:00",
    }] };
    const onDuplicate = vi.fn();
    const onUpload = vi.fn();

    renderWorkspace({ project: duplicateProject, onDuplicate, onUpload });
    fireEvent.change(screen.getByLabelText("上传文件（copy）"), {
      target: { files: [new File(["content"], "clip.txt", { type: "text/plain" })] },
    });

    expect(onDuplicate).toHaveBeenCalledWith("clip.txt");
    expect(onUpload).not.toHaveBeenCalled();
  });

  it("supports selecting reference mode for a local path import", () => {
    const onImportModeChange = vi.fn<(mode: ImportMode) => void>();
    const onImportLocalPath = vi.fn();
    renderWorkspace({
      localPath: "source/voice.wav",
      onImportModeChange,
      onImportLocalPath,
    });

    fireEvent.change(screen.getByRole("combobox", { name: "导入模式" }), {
      target: { value: "reference" },
    });
    fireEvent.click(screen.getByRole("button", { name: "导入本地路径" }));

    expect(onImportModeChange).toHaveBeenCalledWith("reference");
    expect(onImportLocalPath).toHaveBeenCalledOnce();
  });
});
