import { useEffect, useState } from "react";

import { ProjectList } from "../features/projects/ProjectList";
import { ProjectWorkspace } from "../features/projects/ProjectWorkspace";
import { projectsApi, type Project, type ProjectDetail } from "../lib/api";

export default function App() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [selectedProject, setSelectedProject] = useState<ProjectDetail | null>(null);
  const [showCreateForm, setShowCreateForm] = useState(false);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);

  const refreshProjects = async (selectedId?: string) => {
    try {
      const nextProjects = await projectsApi.list();
      setProjects(nextProjects);
      const projectId = selectedId ?? nextProjects[0]?.id;
      if (projectId) setSelectedProject(await projectsApi.get(projectId));
      else setSelectedProject(null);
    } catch (requestError) {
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

  const uploadAsset = async (file: File) => {
    if (!selectedProject) return;
    try {
      setUploading(true);
      await projectsApi.uploadAsset(selectedProject.id, file);
      setError(null);
      await refreshProjects(selectedProject.id);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "素材导入失败");
    } finally {
      setUploading(false);
    }
  };

  return (
    <main style={{ color: "#1d2939", fontFamily: "system-ui, sans-serif", minHeight: "100vh" }}>
      <header style={{ borderBottom: "1px solid #d9dee8", padding: "20px 28px" }}>
        <h1 style={{ margin: 0 }}>口播视频生产工作台</h1>
      </header>
      {error && <p role="alert" style={{ color: "#b42318", padding: "0 28px" }}>{error}</p>}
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
        <ProjectWorkspace project={selectedProject} uploading={uploading} onUpload={uploadAsset} />
      </div>
    </main>
  );
}
