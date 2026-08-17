import { useMemo, type ChangeEvent } from "react";

import { VideoEditor } from "../editor/VideoEditor";
import { VoiceWorkbench } from "../voices/VoiceWorkbench";
import { ScriptWorkbench } from "../scripts/ScriptWorkbench";
import { CoverWorkbench } from "../covers/CoverWorkbench";
import { SubtitleWorkbench } from "../subtitles/SubtitleWorkbench";
import { RenderWorkbench } from "../render/RenderWorkbench";
import type { ProjectDetail } from "../../lib/api";

export type ImportMode = "copy" | "reference";
export type ImportStatus = "idle" | "uploading" | "success" | "error" | "duplicate";

type ProjectWorkspaceProps = {
  project: ProjectDetail | null;
  importing: boolean;
  importStatus: ImportStatus;
  importMessage: string;
  importMode: ImportMode;
  localPath: string;
  onImportModeChange: (mode: ImportMode) => void;
  onLocalPathChange: (path: string) => void;
  onImportLocalPath: () => void;
  onDuplicate: (filename: string) => void;
  onUpload: (file: File) => void;
};

const sectionStyle = {
  border: "1px solid #d9dee8",
  borderRadius: 10,
  padding: 20,
};

function filenameFromPath(path: string): string {
  return path.trim().split(/[\\/]/).pop() ?? "";
}

export function ProjectWorkspace({
  project,
  importing,
  importStatus,
  importMessage,
  importMode,
  localPath,
  onImportModeChange,
  onLocalPathChange,
  onImportLocalPath,
  onDuplicate,
  onUpload,
}: ProjectWorkspaceProps) {
  if (!project) {
    return (
      <section style={{ padding: 32 }}>
        <h2>项目工作区</h2>
        <p>从左侧选择项目，或新建一个项目开始。</p>
      </section>
    );
  }

  const isDuplicate = (filename: string) =>
    project.assets.some((asset) => asset.filename.toLowerCase() === filename.toLowerCase());

  const videoAssets = useMemo(
    () => project.assets.filter(
      (asset) => asset.media_type.startsWith("video/") || asset.metadata.kind === "video",
    ),
    [project.assets],
  );
  const audioAssets = useMemo(
    () => project.assets.filter((asset) => asset.media_type.startsWith("audio/") || asset.metadata.kind === "audio"),
    [project.assets],
  );

  const handleFileChange = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    if (isDuplicate(file.name)) {
      onDuplicate(file.name);
      return;
    }
    onUpload(file);
  };

  const handleLocalImport = () => {
    const filename = filenameFromPath(localPath);
    if (filename && isDuplicate(filename)) {
      onDuplicate(filename);
      return;
    }
    onImportLocalPath();
  };

  return (
    <section style={{ display: "grid", gap: 18, padding: 32 }}>
      <header>
        <p style={{ color: "#667085", margin: 0 }}>项目工作区</p>
        <h2 style={{ margin: "6px 0" }}>{project.name}</h2>
        <p>{project.description || "未填写描述"}</p>
      </header>

      <section aria-labelledby="content-section" style={sectionStyle}>
        <h3 id="content-section">content</h3>
        <p style={{ color: "#667085", marginBottom: 0 }}>脚本、话题和文案版本将在此继续扩展。</p>
        <ScriptWorkbench projectId={project.id} />
      </section>

      <section aria-labelledby="media-editing-section" style={sectionStyle}>
        <div style={{ alignItems: "center", display: "flex", justifyContent: "space-between", gap: 16 }}>
          <div>
            <h3 id="media-editing-section" style={{ margin: 0 }}>media/editing</h3>
            <p style={{ color: "#667085", marginBottom: 0 }}>导入素材并保留非破坏式编辑入口。</p>
          </div>
          <label>
            上传文件（copy）
            <input
              type="file"
              accept=".txt,.md,.docx,.mp4,.mov,.mkv,.mp3,.wav,.m4a,.png,.jpg,.webp"
              disabled={importing}
              onChange={handleFileChange}
            />
          </label>
        </div>

        <div style={{ display: "grid", gap: 8, marginTop: 16, maxWidth: 640 }}>
          <label>
            本地路径
            <input
              aria-label="本地路径"
              value={localPath}
              onChange={(event) => onLocalPathChange(event.target.value)}
              placeholder="输入工作区内的文件路径"
              disabled={importing}
            />
          </label>
          <label>
            导入模式
            <select
              aria-label="导入模式"
              value={importMode}
              disabled={importing}
              onChange={(event) => onImportModeChange(event.target.value as ImportMode)}
            >
              <option value="copy">复制到项目目录（copy）</option>
              <option value="reference">保留原路径引用（reference）</option>
            </select>
          </label>
          <button type="button" disabled={importing || !localPath.trim()} onClick={handleLocalImport}>
            导入本地路径
          </button>
        </div>

        <p aria-live="polite" data-testid="import-status" role="status" style={{ minHeight: 22 }}>
          {importStatus === "uploading" ? "导入中…" : importMessage}
        </p>

        {project.assets.length === 0 ? (
          <p style={{ color: "#667085" }}>导入文本、图片、视频或音频素材。</p>
        ) : (
          <div style={{ display: "grid", gap: 10 }}>
            {project.assets.map((asset) => (
              <article key={asset.id} style={{ border: "1px solid #d9dee8", borderRadius: 8, padding: 14 }}>
                <strong>{asset.filename}</strong>
                <div style={{ color: "#667085", fontSize: 13, marginTop: 6 }}>
                  {asset.media_type} · {asset.size_bytes ?? 0} bytes · {asset.import_mode}
                </div>
                <div style={{ fontSize: 13, marginTop: 6 }}>来源：{asset.source_path ?? "上传文件"}</div>
                <div style={{ fontSize: 13 }}>存储：{asset.storage_path}</div>
                <pre style={{ fontSize: 12, overflowX: "auto" }}>
                  {JSON.stringify(asset.metadata, null, 2)}
                </pre>
              </article>
            ))}
          </div>
        )}

        <VideoEditor projectId={project.id} videoAssets={videoAssets} />
        <VoiceWorkbench projectId={project.id} />
      </section>

      <section aria-labelledby="cover-section" style={sectionStyle}>
        <h3 id="cover-section">cover</h3>
        <p style={{ color: "#667085", marginBottom: 0 }}>首帧封面和候选封面将在此继续扩展。</p>
        <CoverWorkbench projectId={project.id} videoAssets={videoAssets} />
      </section>

      <section aria-labelledby="render-section" style={sectionStyle}>
        <h3 id="render-section">render</h3>
        <p style={{ color: "#667085", marginBottom: 0 }}>合成、任务状态和导出结果将在此继续扩展。</p>
        <RenderWorkbench projectId={project.id} videoAssets={videoAssets} audioAssets={audioAssets} />
      </section>
      <SubtitleWorkbench projectId={project.id} audioAssets={audioAssets} />
    </section>
  );
}
