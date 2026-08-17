import { useState } from "react";

import { renderApi, type MediaAsset } from "../../lib/api";

type Props = { projectId: string; videoAssets: MediaAsset[]; audioAssets: MediaAsset[] };

export function RenderWorkbench({ projectId, videoAssets, audioAssets }: Props) {
  const [videoId, setVideoId] = useState(videoAssets[0]?.id ?? "");
  const [audioId, setAudioId] = useState(audioAssets[0]?.id ?? "");
  const [filename, setFilename] = useState("final.mp4");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  const render = async () => {
    if (!videoId || !audioId) return;
    setBusy(true);
    setMessage("");
    try {
      const result = await renderApi.aligned(projectId, { video_asset_id: videoId, audio_asset_id: audioId, output_filename: filename });
      setMessage(result.output_path ? `已导出：${result.output_path}` : `任务已完成：${result.task_id}`);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "视频合成失败");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div style={{ display: "grid", gap: 10, maxWidth: 760 }}>
      <label>视频素材<select aria-label="合成视频素材" value={videoId} onChange={(event) => setVideoId(event.target.value)} disabled={busy || videoAssets.length === 0}><option value="">请选择视频</option>{videoAssets.map((asset) => <option key={asset.id} value={asset.id}>{asset.filename}</option>)}</select></label>
      <label>配音素材<select aria-label="合成音频素材" value={audioId} onChange={(event) => setAudioId(event.target.value)} disabled={busy || audioAssets.length === 0}><option value="">请选择音频</option>{audioAssets.map((asset) => <option key={asset.id} value={asset.id}>{asset.filename}</option>)}</select></label>
      <label>导出文件名<input aria-label="导出文件名" value={filename} onChange={(event) => setFilename(event.target.value)} disabled={busy} /></label>
      <button type="button" onClick={() => void render()} disabled={busy || !videoId || !audioId}>高画质合成并导出</button>
      <p aria-live="polite" style={{ minHeight: 22, color: message.includes("失败") ? "#b42318" : "#027a48" }}>{message}</p>
    </div>
  );
}
