import type { Project } from "../../lib/api";

type ProjectListProps = {
  projects: Project[];
  selectedProjectId: string | null;
  onSelect: (projectId: string) => void;
  onNewProject: () => void;
};

export function ProjectList({ projects, selectedProjectId, onSelect, onNewProject }: ProjectListProps) {
  return (
    <aside className="card card-pad" aria-label="项目列表">
      <div className="project-list-head">
        <h2>项目</h2>
        <button className="button small" type="button" onClick={onNewProject}>新建项目</button>
      </div>
      <div className="project-list">
        {projects.length === 0 ? (
          <div className="project-empty">还没有项目。新建一个项目，把选题、素材和成片都收在一起。</div>
        ) : (
          projects.map((project) => (
            <button
              className={`project-item${selectedProjectId === project.id ? " is-selected" : ""}`}
              key={project.id}
              type="button"
              onClick={() => onSelect(project.id)}
              aria-pressed={selectedProjectId === project.id}
            >
              <strong>{project.name}</strong>
              <span>{project.description || "还没有填写项目描述"}</span>
            </button>
          ))
        )}
      </div>
    </aside>
  );
}
