import type { ProjectDetail } from "../../lib/api";

type ProjectWorkspaceProps = {
  project: ProjectDetail | null;
  uploading: boolean;
  onUpload: (file: File) => void;
};

export function ProjectWorkspace({ project, uploading, onUpload }: ProjectWorkspaceProps) {
  if (!project) {
    return (
      <section style={{ padding: 32 }}>
        <h2>项目工作区</h2>
        <p>从左侧选择项目，或新建一个项目开始。</p>
      </section>
    );
  }

  return (
    <section style={{ display: "grid", gap: 24, padding: 32 }}>
      <header>
        <p style={{ color: "#667085", margin: 0 }}>项目工作区</p>
        <h2 style={{ margin: "6px 0" }}>{project.name}</h2>
        <p>{project.description || "未填写描述"}</p>
      </header>

      <section>
        <div style={{ alignItems: "center", display: "flex", justifyContent: "space-between" }}>
          <h3>素材</h3>
          <label>
            <span className="sr-only">导入素材</span>
            <input
              type="file"
              accept=".txt,.md,.docx,.mp4,.mov,.mkv,.mp3,.wav,.m4a,.png,.jpg,.webp"
              disabled={uploading}
              onChange={(event) => {
                const file = event.target.files?.[0];
                if (file) onUpload(file);
                event.target.value = "";
              }}
            />
          </label>
        </div>
        {project.assets.length === 0 ? (
          <p style={{ color: "#667085" }}>导入文本、图片、视频或音频素材。</p>
        ) : (
          <div style={{ display: "grid", gap: 10 }}>
            {project.assets.map((asset) => (
              <article key={asset.id} style={{ border: "1px solid #d9dee8", borderRadius: 8, padding: 14 }}>
                <strong>{asset.filename}</strong>
                <div style={{ color: "#667085", fontSize: 13, marginTop: 6 }}>
                  {asset.media_type} · {asset.size_bytes ?? 0} bytes
                </div>
                <pre style={{ fontSize: 12, overflowX: "auto" }}>
                  {JSON.stringify(asset.metadata, null, 2)}
                </pre>
              </article>
            ))}
          </div>
        )}
      </section>

      <section style={{ background: "#f8f9fb", borderRadius: 10, padding: 20 }}>
        <h3>工作流</h3>
        <p style={{ color: "#667085", marginBottom: 0 }}>
          脚本、配音、封面和渲染流程将在后续任务中接入。
        </p>
      </section>
    </section>
  );
}
