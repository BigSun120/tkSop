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
  source_path: string | null;
  import_mode: "copy" | "reference";
  media_type: string;
  size_bytes: number | null;
  metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
};

export type ProjectDetail = Project & {
  assets: MediaAsset[];
};

export type EditorSegment = {
  id: string;
  start: number;
  end: number;
  deleted: boolean;
};

export type EditorResponse = {
  source_asset_id: string;
  source_duration: number;
  segments: EditorSegment[];
  kept_time_ranges: [number, number][];
};

export type VoiceProfile = {
  id: string;
  name: string;
  voice_id: string;
  project_id: string | null;
  provider?: string;
  provider_id?: string | null;
  created_at: string;
  updated_at: string;
  // The backend may return these metadata fields, but the UI deliberately does not render settings.
  model?: string | null;
  original_path?: string | null;
  settings?: Record<string, unknown>;
};

export type VoiceSynthesisRequest = {
  text: string;
  project_id?: string;
  output_filename?: string;
  model?: string;
  speed?: number;
  pitch?: number;
  volume?: number;
};

export type VoiceSynthesisResponse = {
  output_path: string;
  size_bytes?: number;
  profile?: VoiceProfile;
  profile_id?: string;
  voice_id?: string;
};

export type ScriptVersion = {
  id: string;
  project_id: string;
  version: number;
  content: string;
  created_at: string;
  updated_at: string;
};

export type ScriptVersionSaveRequest = { content: string };

export type ScriptGenerateResponse = {
  conversation_id: string;
  version: ScriptVersion;
};

export type CoverVersion = {
  id: string;
  project_id: string;
  version: number;
  image_path: string;
  prompt: string;
  created_at: string;
  updated_at: string;
};

export type CoverGenerateResponse = { version: CoverVersion; reference_path: string };
export type SubtitleGenerateResponse = { subtitle_path: string; style: string };
export type RenderResponse = { task_id: string; status: string; output_path?: string | null; target_duration?: number | null; strategy?: string | null; error_message?: string | null };

export type ProviderSettings = {
  id: "minimax" | "llm" | "image" | "stt";
  label: string;
  configured: boolean;
  masked_api_key: string | null;
  base_url: string;
  model: string;
  timeout_seconds: number;
};

export type SettingsResponse = { providers: ProviderSettings[] };

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "";

async function responseError(response: Response): Promise<string> {
  const contentType = response.headers.get("content-type") ?? "";
  const body = await response.text();
  if (contentType.includes("application/json")) {
    try {
      const parsed = JSON.parse(body) as { detail?: string; message?: string };
      if (parsed.detail || parsed.message) return parsed.detail ?? parsed.message ?? "请求失败";
    } catch {
      // Fall through to the human-readable fallback below.
    }
  }
  if (body.trimStart().startsWith("<!doctype") || body.trimStart().startsWith("<html")) {
    return "后端服务没有正确响应。请确认后端已运行在 8000 端口，并检查前端 API 代理配置。";
  }
  return body.trim() || `请求失败（${response.status}）`;
}

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, options);
  } catch {
    throw new Error("无法连接后端服务。请先启动后端，再刷新页面。 ");
  }
  if (!response.ok) throw new Error(await responseError(response));
  const body = await response.text();
  if (!body) return undefined as T;
  try {
    return JSON.parse(body) as T;
  } catch {
    throw new Error("后端返回了无法解析的响应，请检查服务状态。 ");
  }
}

async function requestVoid(path: string, options?: RequestInit): Promise<void> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, options);
  } catch {
    throw new Error("无法连接后端服务。请先启动后端，再刷新页面。 ");
  }
  if (!response.ok) throw new Error(await responseError(response));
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

  update(projectId: string, payload: { name?: string; description?: string }): Promise<Project> {
    return request<Project>(`/api/projects/${projectId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },

  delete(projectId: string): Promise<void> {
    return requestVoid(`/api/projects/${projectId}`, { method: "DELETE" });
  },

  get(projectId: string): Promise<ProjectDetail> {
    return request<ProjectDetail>(`/api/projects/${projectId}`);
  },

  uploadAsset(
    projectId: string,
    file: File,
    importMode: "copy" = "copy",
  ): Promise<MediaAsset> {
    const form = new FormData();
    form.append("file", file);
    form.append("import_mode", importMode);
    return request<MediaAsset>(`/api/projects/${projectId}/assets`, {
      method: "POST",
      body: form,
    });
  },

  importLocalPath(
    projectId: string,
    localPath: string,
    importMode: "copy" | "reference" = "copy",
  ): Promise<MediaAsset> {
    const form = new FormData();
    form.append("local_path", localPath);
    form.append("import_mode", importMode);
    return request<MediaAsset>(`/api/projects/${projectId}/assets`, {
      method: "POST",
      body: form,
    });
  },
};

export const editorApi = {
  get(projectId: string, sourceAssetId?: string): Promise<EditorResponse> {
    const query = sourceAssetId ? `?asset_id=${encodeURIComponent(sourceAssetId)}` : "";
    return request<EditorResponse>(`/api/projects/${projectId}/editor${query}`);
  },

  split(projectId: string, time: number, sourceAssetId?: string): Promise<EditorResponse> {
    return request<EditorResponse>(`/api/projects/${projectId}/editor/split`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ time, ...(sourceAssetId ? { source_asset_id: sourceAssetId } : {}) }),
    });
  },

  delete(projectId: string, segmentId: string, sourceAssetId?: string): Promise<EditorResponse> {
    return request<EditorResponse>(`/api/projects/${projectId}/editor/delete`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        segment_id: segmentId,
        ...(sourceAssetId ? { source_asset_id: sourceAssetId } : {}),
      }),
    });
  },

  restore(projectId: string, sourceAssetId?: string): Promise<EditorResponse> {
    return request<EditorResponse>(`/api/projects/${projectId}/editor/restore`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(sourceAssetId ? { source_asset_id: sourceAssetId } : {}),
    });
  },
};

export const voicesApi = {
  list(): Promise<VoiceProfile[]> {
    return request<VoiceProfile[]>("/api/voices");
  },

  clone(payload: {
    name: string;
    voice_id: string;
    file: File;
    project_id?: string;
    model?: string;
    prompt_text?: string;
  }): Promise<{ profile: VoiceProfile }> {
    const form = new FormData();
    form.append("name", payload.name);
    form.append("voice_id", payload.voice_id);
    form.append("file", payload.file);
    if (payload.project_id) form.append("project_id", payload.project_id);
    if (payload.model) form.append("model", payload.model);
    if (payload.prompt_text) form.append("prompt_text", payload.prompt_text);
    return request<{ profile: VoiceProfile }>("/api/voices/clone", {
      method: "POST",
      body: form,
    });
  },

  synthesize(profileId: string, payload: VoiceSynthesisRequest): Promise<VoiceSynthesisResponse> {
    return request<VoiceSynthesisResponse>(`/api/voices/${encodeURIComponent(profileId)}/synthesize`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },
};

export const scriptsApi = {
  list(projectId: string): Promise<ScriptVersion[]> {
    return request<ScriptVersion[]>(`/api/projects/${encodeURIComponent(projectId)}/scripts`);
  },

  saveVersion(projectId: string, payload: ScriptVersionSaveRequest): Promise<ScriptVersion> {
    return request<ScriptVersion>(`/api/projects/${encodeURIComponent(projectId)}/scripts/versions`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },

  generate(projectId: string, payload: { topic: string; instruction: string; conversation_id?: string }): Promise<ScriptGenerateResponse> {
    return request<ScriptGenerateResponse>(`/api/projects/${encodeURIComponent(projectId)}/scripts/generate`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },
};

export const coversApi = {
  generate(projectId: string, payload: { video_asset_id: string; prompt: string; model?: string }): Promise<CoverGenerateResponse> {
    return request<CoverGenerateResponse>(`/api/projects/${encodeURIComponent(projectId)}/covers/generate`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },
};

export const subtitlesApi = {
  transcribe(projectId: string, payload: { audio_asset_id: string; highlight_words: string[] }): Promise<SubtitleGenerateResponse> {
    return request<SubtitleGenerateResponse>(`/api/projects/${encodeURIComponent(projectId)}/subtitles/transcribe`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },
};

export const renderApi = {
  aligned(projectId: string, payload: { video_asset_id: string; audio_asset_id: string; output_filename?: string }): Promise<RenderResponse> {
    return request<RenderResponse>(`/api/projects/${encodeURIComponent(projectId)}/render/aligned`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },
};

export const settingsApi = {
  get(): Promise<SettingsResponse> {
    return request<SettingsResponse>("/api/settings");
  },

  update(providers: Record<string, Partial<Pick<ProviderSettings, "base_url" | "model" | "timeout_seconds">> & { api_key?: string }>): Promise<SettingsResponse> {
    return request<SettingsResponse>("/api/settings", {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ providers }),
    });
  },
};
