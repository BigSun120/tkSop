import { useEffect, useRef, useState } from "react";

import "../styles.css";
import { ProjectList } from "../features/projects/ProjectList";
import { ProjectWorkspace, type ImportMode, type ImportStatus } from "../features/projects/ProjectWorkspace";
import { SettingsPanel } from "../features/settings/SettingsPanel";
import { projectsApi, type Project, type ProjectDetail } from "../lib/api";

export default function App() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [selectedProject, setSelectedProject] = useState<ProjectDetail | null>(null);
  const [showCreateForm, setShowCreateForm] = useState(false);
  const [showSettings, setShowSettings] = useState(false);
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

  useEffect(() => { void refreshProjects(); }, []);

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
    await runImport(async () => {
      await projectsApi.uploadAsset(selectedProject.id, file, "copy");
      await refreshProjects(selectedProject.id);
    }, `已成功导入：${file.name}`);
  };

  const importLocalPath = async () => {
    if (!selectedProject || !localPath.trim()) return;
    const path = localPath.trim();
    await runImport(async () => {
      await projectsApi.importLocalPath(selectedProject.id, path, importMode);
      setLocalPath("");
      await refreshProjects(selectedProject.id);
    }, `已成功导入：${path}`);
  };

  return (
    <main className="app-shell">
      <a className="skip-link" href="#main-content">跳到主要内容</a>
      <aside className="side-nav" aria-label="主导航">
        <div className="brand">
          <div className="brand-mark" aria-hidden="true">K</div>
          <div><p className="brand-title">口播工作室</p><p className="brand-caption">让生产流程更顺手</p></div>
        </div>
        <nav className="nav-group" aria-label="工作台导航">
          <span className="nav-label">Workspace</span>
          <button className="nav-item is-active" type="button"><span className="nav-icon" aria-hidden="true">⌂</span><span>工作台</span></button>
          <button className="nav-item" type="button" onClick={() => setShowCreateForm(true)}><span className="nav-icon" aria-hidden="true">＋</span><span>新建项目</span></button>
          <button className="nav-item" type="button" onClick={() => setShowSettings(true)}><span className="nav-icon" aria-hidden="true">⚙</span><span>服务设置</span></button>
        </nav>
        <div className="side-footer">个人工作区<br />素材只保存在当前项目中</div>
      </aside>

      <section className="main-area" id="main-content" tabIndex={-1}>
        <header className="topbar">
          <div><p className="eyebrow">CONTENT STUDIO</p><h1 className="page-title">口播视频生产工作台</h1><p className="page-subtitle">从选题、文案到成片，把重复步骤交给工作流。</p></div>
          <button className="button secondary" type="button" onClick={() => setShowSettings(true)}>服务设置</button>
        </header>
        <div className="content-wrap">
          {error ? <p className="alert" role="alert">{error}</p> : null}
          {showCreateForm ? (
            <form className="card card-pad create-form" onSubmit={createProject}>
              <div className="section-heading"><div><h2>新建项目</h2><p>给这次内容生产起一个容易找到的名字。</p></div></div>
              <label className="field" htmlFor="new-project-name"><span>项目名称</span><input id="new-project-name" name="project-name" autoComplete="off" required value={name} onChange={(event) => setName(event.target.value)} placeholder="例如：八月女性成长选题…" /></label>
              <label className="field" htmlFor="new-project-description"><span>项目描述</span><textarea id="new-project-description" name="project-description" rows={3} value={description} onChange={(event) => setDescription(event.target.value)} placeholder="记录账号方向、内容系列或本次视频目标…" /></label>
              <div className="form-actions"><button className="button" type="submit">保存项目</button><button className="button secondary" type="button" onClick={() => setShowCreateForm(false)}>取消</button></div>
            </form>
          ) : null}
          <div className="content-grid">
            <ProjectList projects={projects} selectedProjectId={selectedProject?.id ?? null} onSelect={(projectId) => void refreshProjects(projectId)} onNewProject={() => setShowCreateForm(true)} />
            <ProjectWorkspace project={selectedProject} importing={importing} importStatus={importStatus} importMessage={importMessage} importMode={importMode} localPath={localPath} onImportModeChange={setImportMode} onLocalPathChange={setLocalPath} onImportLocalPath={() => void importLocalPath()} onDuplicate={reportDuplicate} onUpload={(file) => void uploadAsset(file)} />
          </div>
        </div>
      </section>
      {showSettings ? <SettingsPanel onClose={() => setShowSettings(false)} /> : null}
    </main>
  );
}
