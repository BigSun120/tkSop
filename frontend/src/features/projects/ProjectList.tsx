import type { Project } from "../../lib/api";

type ProjectListProps = {
  projects: Project[];
  selectedProjectId: string | null;
  onSelect: (projectId: string) => void;
  onNewProject: () => void;
};

export function ProjectList({
  projects,
  selectedProjectId,
  onSelect,
  onNewProject,
}: ProjectListProps) {
  return (
    <aside aria-label="项目列表" style={{ borderRight: "1px solid #d9dee8", padding: 20 }}>
      <div style={{ alignItems: "center", display: "flex", justifyContent: "space-between" }}>
        <h2 style={{ margin: 0 }}>项目</h2>
        <button type="button" onClick={onNewProject}>
          新建项目
        </button>
      </div>
      <div style={{ display: "grid", gap: 8, marginTop: 20 }}>
        {projects.length === 0 ? (
          <p style={{ color: "#667085" }}>还没有项目。</p>
        ) : (
          projects.map((project) => (
            <button
              key={project.id}
              type="button"
              onClick={() => onSelect(project.id)}
              style={{
                background: selectedProjectId === project.id ? "#eef4ff" : "white",
                border: "1px solid #d9dee8",
                borderRadius: 8,
                padding: "12px 14px",
                textAlign: "left",
              }}
            >
              <strong>{project.name}</strong>
              <span style={{ color: "#667085", display: "block", fontSize: 13, marginTop: 4 }}>
                {project.description || "未填写描述"}
              </span>
            </button>
          ))
        )}
      </div>
    </aside>
  );
}
