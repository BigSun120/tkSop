import { useEffect, useState, type ChangeEvent } from "react";

import { scriptsApi, voicesApi, type VoiceProfile } from "../../lib/api";

type Props = { projectId: string };

export function VoiceWorkbench({ projectId }: Props) {
  const [profiles, setProfiles] = useState<VoiceProfile[]>([]);
  const [selectedId, setSelectedId] = useState("");
  const [name, setName] = useState("");
  const [voiceId, setVoiceId] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");

  const loadProfiles = async () => {
    try {
      const next = await voicesApi.list();
      setProfiles(next);
      setSelectedId((current) => current || next[0]?.id || "");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "加载音色失败");
    }
  };

  useEffect(() => {
    void loadProfiles();
  }, []);

  useEffect(() => {
    void scriptsApi.list(projectId)
      .then((versions) => {
        if (versions[0]) setText(versions[0].content);
      })
      .catch(() => undefined);
  }, [projectId]);

  const clone = async () => {
    if (!name.trim() || !voiceId.trim() || !file) {
      setMessage("请填写音色名称、voice_id 并选择原始音频");
      return;
    }
    setBusy(true);
    setMessage("");
    try {
      const result = await voicesApi.clone({ name, voice_id: voiceId, file });
      setProfiles((current) => [result.profile, ...current]);
      setSelectedId(result.profile.id);
      setName("");
      setVoiceId("");
      setFile(null);
      setMessage("音色已保存，可在后续项目中重复使用");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "音色克隆失败");
    } finally {
      setBusy(false);
    }
  };

  const synthesize = async () => {
    if (!selectedId || !text.trim()) {
      setMessage("请选择音色并填写口播文案");
      return;
    }
    setBusy(true);
    setMessage("");
    try {
      const result = await voicesApi.synthesize(selectedId, { text, project_id: projectId });
      setMessage(`语音已生成：${result.output_path}`);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "语音生成失败");
    } finally {
      setBusy(false);
    }
  };

  return (
    <section aria-labelledby="voice-workbench-heading" style={{ borderTop: "1px solid #eaecf0", marginTop: 20, paddingTop: 18 }}>
      <h4 id="voice-workbench-heading" style={{ margin: 0 }}>固定音色语音</h4>
      <p style={{ color: "#667085", margin: "8px 0 14px" }}>原始音色只需上传克隆一次，之后直接生成口播语音。</p>
      <div style={{ display: "grid", gap: 10, maxWidth: 640 }}>
        <label>
          已保存音色
          <select aria-label="已保存音色" value={selectedId} onChange={(event) => setSelectedId(event.target.value)} disabled={busy}>
            <option value="">请选择音色</option>
            {profiles.map((profile) => <option key={profile.id} value={profile.id}>{profile.name}（{profile.voice_id}）</option>)}
          </select>
        </label>
        <label>口播文案<textarea aria-label="口播文案" value={text} onChange={(event) => setText(event.target.value)} rows={5} disabled={busy} placeholder="粘贴要生成语音的文案" /></label>
        <button type="button" onClick={() => void synthesize()} disabled={busy}>生成固定音色语音</button>
      </div>
      <details style={{ marginTop: 12 }}>
        <summary>新增本地音色</summary>
        <div style={{ display: "grid", gap: 10, marginTop: 10, maxWidth: 640 }}>
          <label>音色名称<input aria-label="音色名称" value={name} onChange={(event) => setName(event.target.value)} disabled={busy} /></label>
          <label>MiniMax voice_id<input aria-label="voice_id" value={voiceId} onChange={(event) => setVoiceId(event.target.value)} disabled={busy} placeholder="例如 voice123" /></label>
          <label>原始音频<input aria-label="原始音频" type="file" accept=".mp3,.m4a,.wav" disabled={busy} onChange={(event: ChangeEvent<HTMLInputElement>) => setFile(event.target.files?.[0] ?? null)} /></label>
          <button type="button" onClick={() => void clone()} disabled={busy}>上传并克隆音色</button>
        </div>
      </details>
      <p aria-live="polite" data-testid="voice-feedback" style={{ minHeight: 22, color: message.includes("失败") || message.includes("请") ? "#b42318" : "#027a48" }}>{message}</p>
    </section>
  );
}
