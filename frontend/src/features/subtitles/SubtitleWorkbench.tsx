import { useState } from "react";

import { subtitlesApi, type MediaAsset } from "../../lib/api";

type Props = { projectId: string; audioAssets: MediaAsset[] };

export function SubtitleWorkbench({ projectId, audioAssets }: Props) {
  const [assetId, setAssetId] = useState(audioAssets[0]?.id ?? "");
  const [highlights, setHighlights] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  const transcribe = async () => {
    if (!assetId) return;
    setBusy(true);
    setMessage("");
    try {
      const result = await subtitlesApi.transcribe(projectId, { audio_asset_id: assetId, highlight_words: highlights.split(/[，,\s]+/).filter(Boolean) });
      setMessage(`字幕已生成：${result.subtitle_path}（${result.style}）`);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "字幕生成失败");
    } finally {
      setBusy(false);
    }
  };

  return (
    <section aria-labelledby="subtitle-workbench-heading" style={{ border: "1px solid #d9dee8", borderRadius: 10, padding: 20 }}>
      <h3 id="subtitle-workbench-heading" style={{ marginTop: 0 }}>字幕识别与样式</h3>
      <div style={{ display: "grid", gap: 10, maxWidth: 760 }}>
        <label>语音素材<select aria-label="字幕语音素材" value={assetId} onChange={(event) => setAssetId(event.target.value)} disabled={busy || audioAssets.length === 0}><option value="">请选择音频</option>{audioAssets.map((asset) => <option key={asset.id} value={asset.id}>{asset.filename}</option>)}</select></label>
        <label>重点词（用逗号分隔，将自动变红）<input aria-label="字幕重点词" value={highlights} onChange={(event) => setHighlights(event.target.value)} disabled={busy} placeholder="例如：女性权利,边界,成长" /></label>
        <button type="button" onClick={() => void transcribe()} disabled={busy || !assetId}>识别字幕并生成样式文件</button>
      </div>
      <p aria-live="polite" style={{ minHeight: 22, color: message.includes("失败") ? "#b42318" : "#027a48" }}>{message}</p>
    </section>
  );
}
