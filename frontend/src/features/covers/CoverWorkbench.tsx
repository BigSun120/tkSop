import { useState } from "react";

import { coversApi, type MediaAsset } from "../../lib/api";

type Props = { projectId: string; videoAssets: MediaAsset[] };

export function CoverWorkbench({ projectId, videoAssets }: Props) {
  const [assetId, setAssetId] = useState(videoAssets[0]?.id ?? "");
  const [prompt, setPrompt] = useState("");
  const [result, setResult] = useState("");
  const [busy, setBusy] = useState(false);

  const generate = async () => {
    if (!assetId || !prompt.trim()) return;
    setBusy(true);
    setResult("");
    try {
      const response = await coversApi.generate(projectId, { video_asset_id: assetId, prompt });
      setResult(`第 ${response.version.version} 版封面已生成：${response.version.image_path}`);
    } catch (error) {
      setResult(error instanceof Error ? error.message : "封面生成失败");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div style={{ display: "grid", gap: 10, maxWidth: 760 }}>
      <label>参考视频
        <select aria-label="封面参考视频" value={assetId} onChange={(event) => setAssetId(event.target.value)} disabled={busy || videoAssets.length === 0}>
          <option value="">请选择视频</option>
          {videoAssets.map((asset) => <option key={asset.id} value={asset.id}>{asset.filename}</option>)}
        </select>
      </label>
      <label>封面提示词<textarea aria-label="封面提示词" rows={3} value={prompt} onChange={(event) => setPrompt(event.target.value)} disabled={busy} placeholder="例如：保留人物主体，做成有力量感的女性成长短视频封面" /></label>
      <button type="button" onClick={() => void generate()} disabled={busy || !assetId || !prompt.trim()}>截取首帧并生成封面</button>
      <p aria-live="polite" style={{ minHeight: 22, color: result.includes("失败") || result.includes("请") ? "#b42318" : "#027a48" }}>{result}</p>
    </div>
  );
}
