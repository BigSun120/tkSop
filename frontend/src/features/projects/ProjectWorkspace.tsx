import { useState, type ChangeEvent } from "react";

import { VideoEditor } from "../editor/VideoEditor";
import { VoiceWorkbench } from "../voices/VoiceWorkbench";
import { ScriptWorkbench } from "../scripts/ScriptWorkbench";
import { CoverWorkbench } from "../covers/CoverWorkbench";
import { SubtitleWorkbench } from "../subtitles/SubtitleWorkbench";
import { RenderWorkbench } from "../render/RenderWorkbench";
import type { ProjectDetail } from "../../lib/api";

export type ImportMode = "copy" | "reference";
export type ImportStatus = "idle" | "uploading" | "success" | "error" | "duplicate";
type WorkflowStep = "overview" | "script" | "assets" | "voice" | "cover" | "subtitle" | "render";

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

const workflowSteps: Array<{ id: WorkflowStep; label: string }> = [
  { id: "overview", label: "概览" },
  { id: "script", label: "文案" },
  { id: "assets", label: "素材与剪辑" },
  { id: "voice", label: "音色" },
  { id: "cover", label: "封面" },
  { id: "subtitle", label: "字幕" },
  { id: "render", label: "合成" },
];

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
  const [activeStep, setActiveStep] = useState<WorkflowStep>("overview");

  if (!project) {
    return (
      <section className="card empty-state">
        <div>
          <div className="empty-orb" aria-hidden="true">✦</div>
          <h2>准备开始创作了吗？</h2>
          <p>从一个项目开始，把选题、口播文案、素材和最终视频放在同一条生产线上。</p>
        </div>
      </section>
    );
  }

  const videoAssets = project.assets.filter((asset) => asset.media_type.startsWith("video/") || asset.metadata.kind === "video");
  const audioAssets = project.assets.filter((asset) => asset.media_type.startsWith("audio/") || asset.metadata.kind === "audio");
  const isDuplicate = (filename: string) => project.assets.some((asset) => asset.filename.toLowerCase() === filename.toLowerCase());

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

  const importPanel = (
    <section className="import-panel" aria-labelledby="asset-import-heading">
      <div className="section-heading">
        <div>
          <h2 id="asset-import-heading">导入素材</h2>
          <p>支持文案、视频、音频和图片。导入后可以继续做手动剪辑。</p>
        </div>
        <label className="upload-button">
          <span aria-hidden="true">＋</span> 上传文件
          <input aria-label="上传文件" type="file" accept=".txt,.md,.docx,.mp4,.mov,.mkv,.mp3,.wav,.m4a,.png,.jpg,.webp" disabled={importing} onChange={handleFileChange} />
        </label>
      </div>
      <div className="field-row">
        <label className="field">
          <span>本地路径</span>
          <input aria-label="本地路径" value={localPath} onChange={(event) => onLocalPathChange(event.target.value)} placeholder="输入工作区内的文件路径…" disabled={importing} />
        </label>
        <button type="button" disabled={importing || !localPath.trim()} onClick={handleLocalImport}>导入路径</button>
      </div>
      <label className="field">
        <span>导入方式</span>
        <select aria-label="导入方式" value={importMode} disabled={importing} onChange={(event) => onImportModeChange(event.target.value as ImportMode)}>
          <option value="copy">复制到项目目录</option>
          <option value="reference">保留原路径引用</option>
        </select>
        <small>复制模式更适合长期整理项目；引用模式不会复制大文件。</small>
      </label>
      <p className={`status-message${importStatus === "error" ? " is-error" : ""}`} aria-live="polite" data-testid="import-status" role="status">
        {importStatus === "uploading" ? "正在导入…" : importMessage}
      </p>
      {project.assets.length === 0 ? (
        <div className="notice">还没有素材。先上传手机拍摄的视频或生成的音频，下一步就可以开始剪辑。</div>
      ) : (
        <div className="asset-list">
          {project.assets.map((asset) => (
            <article className="asset-card" key={asset.id}>
              <strong>{asset.filename}</strong>
              <div className="asset-meta">{asset.media_type} · {asset.size_bytes ?? 0} bytes · {asset.import_mode}</div>
              <div className="asset-meta">来源：{asset.source_path ?? "上传文件"}</div>
              <div className="asset-meta">存储：{asset.storage_path}</div>
              <pre>{JSON.stringify(asset.metadata, null, 2)}</pre>
            </article>
          ))}
        </div>
      )}
    </section>
  );

  const renderStep = () => {
    switch (activeStep) {
      case "script":
        return <ScriptWorkbench projectId={project.id} />;
      case "assets":
        return <>{importPanel}<VideoEditor projectId={project.id} videoAssets={videoAssets} /></>;
      case "voice":
        return <VoiceWorkbench projectId={project.id} />;
      case "cover":
        return <CoverWorkbench projectId={project.id} videoAssets={videoAssets} />;
      case "subtitle":
        return <SubtitleWorkbench projectId={project.id} audioAssets={audioAssets} />;
      case "render":
        return <RenderWorkbench projectId={project.id} videoAssets={videoAssets} audioAssets={audioAssets} />;
      case "overview":
      default:
        return (
          <div className="overview-panel">
            <div className="section-heading">
              <div>
                <h2>继续制作</h2>
                <p>按你的实际流程选择下一步，不需要一次填写所有内容。</p>
              </div>
            </div>
            <div className="stats-grid">
              <div className="stat-card"><span className="stat-label">已导入素材</span><span className="stat-value">{project.assets.length}</span></div>
              <div className="stat-card"><span className="stat-label">视频素材</span><span className="stat-value">{videoAssets.length}</span></div>
              <div className="stat-card"><span className="stat-label">音频素材</span><span className="stat-value">{audioAssets.length}</span></div>
            </div>
            <div className="action-row">
              <button className="button" type="button" onClick={() => setActiveStep(project.assets.length ? "assets" : "script")}>{project.assets.length ? "继续处理素材" : "先写一版文案"}</button>
              <button className="button secondary" type="button" onClick={() => setActiveStep("assets")}>导入素材</button>
            </div>
            {project.assets.length > 0 ? (
              <div className="asset-summary">
                {project.assets.slice(0, 4).map((asset) => <div className="asset-row" key={asset.id}><strong>{asset.filename}</strong><span>{asset.media_type}</span></div>)}
              </div>
            ) : null}
          </div>
        );
    }
  };

  return (
    <section>
      <header className="workspace-header">
        <div>
          <p className="eyebrow">当前项目</p>
          <h1>{project.name}</h1>
          <p>{project.description || "还没有填写项目描述"}</p>
        </div>
        <span className="muted">{project.assets.length} 个素材</span>
      </header>
      <nav className="workflow-tabs" aria-label="项目工作流">
        {workflowSteps.map((step) => (
          <button className={`workflow-tab${activeStep === step.id ? " is-active" : ""}`} key={step.id} type="button" aria-current={activeStep === step.id ? "step" : undefined} onClick={() => setActiveStep(step.id)}>
            {step.label}
          </button>
        ))}
      </nav>
      <div className="workbench-shell">{renderStep()}</div>
    </section>
  );
}
