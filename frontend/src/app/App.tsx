import { useEffect, useRef, useState } from "react";

import { ProjectList } from "../features/projects/ProjectList";
import {
  ProjectWorkspace,
  type ImportMode,
  type ImportStatus,
} from "../features/projects/ProjectWorkspace";
import { projectsApi, type Project, type ProjectDetail } from "../lib/api";

export default function App() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [selectedProject, setSelectedProject] = useState<ProjectDetail | null>(null);
  const [showCreateForm, setShowCreateForm] = useState(false);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [importing, setImporting] = useState(false);
  const [importStatus, setImportStatus] = useState<ImportStatus>("idle");
  const [importMessage, setImportMessage] = useState("");
  const [importMode, setImportMode] = useState<ImportMode>("copy");
  const [localPath, setLocalPath] = useState("");
  const refreshRequestRef = useRef(0);

  const refreshProjects = async (selectedId?: string) => {
    const requestId = ++refreshRequestRef.current;
    try {
      const nextProjects = await projectsApi.list();
      if (requestId !== refreshRequestRef.current) return;
      setProjects(nextProjects);
      const projectId = selectedId ?? nextProjects[0]?.id;
      if (!projectId) {
        setSelectedProject(null);
        return;
      }
      const detail = await projectsApi.get(projectId);
      if (requestId === refreshRequestRef.current) setSelectedProject(detail);
    } catch (requestError) {
      if (requestId !== refreshRequestRef.current) return;
      setError(requestError instanceof Error ? requestError.message : "项目加载失败");
    }
  };

  useEffect(() => {
    if (typeof fetch === "function") void refreshProjects();
  }, []);

  const createProject = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!name.trim()) return;
    try {
      const created = await projectsApi.create({ name: name.trim(), description: description.trim() });
      setName("");
      setDescription("");
      setShowCreateForm(false);
      setError(null);
      await refreshProjects(created.id);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "项目创建失败");
    }
  };

  const runImport = async (action: () => Promise<void>, successMessage: string) => {
    try {
      setImporting(true);
      setImportStatus("uploading");
      setImportMessage("");
      await action();
      setError(null);
      setImportStatus("success");
      setImportMessage(successMessage);
    } catch (requestError) {
      const message = requestError instanceof Error ? requestError.message : "素材导入失败";
      setError(message);
      setImportStatus("error");
      setImportMessage(`导入失败：${message}`);
    } finally {
      setImporting(false);
    }
  };

  const reportDuplicate = (filename: string) => {
    setError(null);
    setImportStatus("duplicate");
    setImportMessage(`文件已存在：${filename}`);
  };

  const uploadAsset = async (file: File) => {
    if (!selectedProject) return;
    await runImport(
      async () => {
        await projectsApi.uploadAsset(selectedProject.id, file, "copy");
        await refreshProjects(selectedProject.id);
      },
      `已成功导入 ${file.name}`,
    );
  };

  const importLocalPath = async () => {
    if (!selectedProject || !localPath.trim()) return;
    const path = localPath.trim();
    await runImport(
      async () => {
        await projectsApi.importLocalPath(selectedProject.id, path, importMode);
        setLocalPath("");
        await refreshProjects(selectedProject.id);
      },
      `已成功导入 ${path}`,
    );
  };

  return (
    <main style={{ color: "#1d2939", fontFamily: "system-ui, sans-serif", minHeight: "100vh" }}>
      <header style={{ borderBottom: "1px solid #d9dee8", padding: "20px 28px" }}>
        <h1 style={{ margin: 0 }}>口播视频生产工作台</h1>
      </header>
      {error && importStatus !== "error" && <p role="alert" style={{ color: "#b42318", padding: "0 28px" }}>{error}</p>}
      {showCreateForm && (
        <form onSubmit={createProject} style={{ borderBottom: "1px solid #d9dee8", display: "grid", gap: 8, padding: 20 }}>
          <label>
            项目名称
            <input required value={name} onChange={(event) => setName(event.target.value)} />
          </label>
          <label>
            项目描述
            <textarea value={description} onChange={(event) => setDescription(event.target.value)} />
          </label>
          <div>
            <button type="submit">保存项目</button>
            <button type="button" onClick={() => setShowCreateForm(false)}>取消</button>
          </div>
        </form>
      )}
      <div style={{ display: "grid", gridTemplateColumns: "280px 1fr", minHeight: "calc(100vh - 82px)" }}>
        <ProjectList
          projects={projects}
          selectedProjectId={selectedProject?.id ?? null}
          onSelect={(projectId) => void refreshProjects(projectId)}
          onNewProject={() => setShowCreateForm(true)}
        />
        <ProjectWorkspace
          project={selectedProject}
          importing={importing}
          importStatus={importStatus}
          importMessage={importMessage}
          importMode={importMode}
          localPath={localPath}
          onImportModeChange={setImportMode}
          onLocalPathChange={setLocalPath}
          onImportLocalPath={() => void importLocalPath()}
          onDuplicate={reportDuplicate}
          onUpload={(file) => void uploadAsset(file)}
        />
      </div>
    </main>
  );
}
