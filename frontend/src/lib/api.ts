export type Project = {
  id: string;
  name: string;
  description: string;
  created_at: string;
  updated_at: string;
};

export type MediaAsset = {
  id: string;
  project_id: string;
  filename: string;
  storage_path: string;
  media_type: string;
  size_bytes: number | null;
  metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
};

export type ProjectDetail = Project & {
  assets: MediaAsset[];
};

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "";

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, options);
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as { detail?: string } | null;
    throw new Error(body?.detail ?? `Request failed with status ${response.status}`);
  }
  return (await response.json()) as T;
}

export const projectsApi = {
  list(): Promise<Project[]> {
    return request<Project[]>("/api/projects");
  },

  create(payload: { name: string; description?: string }): Promise<Project> {
    return request<Project>("/api/projects", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },

  get(projectId: string): Promise<ProjectDetail> {
    return request<ProjectDetail>(`/api/projects/${projectId}`);
  },

  uploadAsset(projectId: string, file: File): Promise<MediaAsset> {
    const form = new FormData();
    form.append("file", file);
    return request<MediaAsset>(`/api/projects/${projectId}/assets`, {
      method: "POST",
      body: form,
    });
  },
};
