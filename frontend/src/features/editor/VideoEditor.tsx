import { useEffect, useState } from "react";

import { editorApi, type EditorResponse, type MediaAsset } from "../../lib/api";

type VideoEditorProps = {
  projectId: string;
  videoAssets: MediaAsset[];
};

function formatSeconds(value: number): string {
  return `${value.toFixed(2)}s`;
}

export function VideoEditor({ projectId, videoAssets }: VideoEditorProps) {
  const videoAsset = videoAssets[0];
  const [decision, setDecision] = useState<EditorResponse | null>(null);
  const [playhead, setPlayhead] = useState(0);
  const [selectedSegmentId, setSelectedSegmentId] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState("Loading edit decision...");

  useEffect(() => {
    setDecision(null);
    setSelectedSegmentId(null);
    if (!videoAsset) return;
    let cancelled = false;
    void editorApi.get(projectId, videoAsset.id).then(
      (next) => {
        if (!cancelled) {
          setDecision(next);
          setPlayhead(0);
          setFeedback("");
        }
      },
      (error) => {
        if (!cancelled) setFeedback(error instanceof Error ? error.message : "Could not load edit decision");
      },
    );
    return () => { cancelled = true; };
  }, [projectId, videoAsset?.id]);

  const runAction = async (action: () => Promise<EditorResponse>, success: string) => {
    setBusy(true);
    try {
      setDecision(await action());
      setFeedback(success);
    } catch (error) {
      setFeedback(error instanceof Error ? error.message : "Edit operation failed");
    } finally {
      setBusy(false);
    }
  };

  if (!videoAsset) {
    return <p style={{ color: "#667085" }}>导入视频后可在这里进行简单、可撤销的剪辑。</p>;
  }

  const splitAtPlayhead = () => {
    if (!decision) return;
    if (!Number.isFinite(playhead) || playhead <= 0 || playhead >= decision.source_duration) {
      setFeedback(`Playhead must be between 0 and ${decision.source_duration} seconds`);
      return;
    }
    void runAction(() => editorApi.split(projectId, playhead, videoAsset.id), "Split completed");
  };

  const deleteSelected = () => {
    if (!selectedSegmentId) {
      setFeedback("Select a kept segment first");
      return;
    }
    void runAction(() => editorApi.delete(projectId, selectedSegmentId, videoAsset.id), "Segment deleted");
  };

  return (
    <section aria-labelledby="simple-editor-heading" style={{ borderTop: "1px solid #eaecf0", marginTop: 20, paddingTop: 18 }}>
      <div style={{ alignItems: "center", display: "flex", justifyContent: "space-between", gap: 12 }}>
        <div>
          <h4 id="simple-editor-heading" style={{ margin: 0 }}>简易剪辑</h4>
          <p style={{ color: "#667085", margin: "6px 0 0" }}>Source media remains unchanged; only edit decisions are saved.</p>
        </div>
        <button type="button" disabled={busy || !decision} onClick={() => void runAction(() => editorApi.restore(projectId, videoAsset.id), "Default edit restored")}>Restore default</button>
      </div>
      {decision ? (
        <>
          <label style={{ display: "grid", gap: 6, marginTop: 14, maxWidth: 420 }}>
            <span>Playhead time: <span>{`${formatSeconds(playhead)} / ${formatSeconds(decision.source_duration)}`}</span></span>
            <input aria-label="Playhead time (seconds)" type="range" min={0} max={decision.source_duration} step={0.01} value={playhead} disabled={busy} onChange={(event) => setPlayhead(Number(event.target.value))} />
          </label>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 8, margin: "14px 0" }}>
            <button type="button" disabled={busy} onClick={splitAtPlayhead}>Split at playhead</button>
            <button type="button" disabled={busy} onClick={deleteSelected}>Delete selected segment</button>
          </div>
          <ol aria-label="Edit segments" style={{ display: "grid", gap: 8, listStyle: "none", margin: 0, padding: 0 }}>
            {decision.segments.map((segment) => (
              <li key={segment.id}>
                <button data-testid={`segment-${segment.id}`} type="button" aria-pressed={selectedSegmentId === segment.id} disabled={busy || segment.deleted} onClick={() => setSelectedSegmentId(segment.id)} style={{ background: segment.deleted ? "#f2f4f7" : selectedSegmentId === segment.id ? "#eff8ff" : "#fff", border: "1px solid #d0d5dd", borderRadius: 8, color: "#1d2939", padding: "10px 12px", textAlign: "left", width: "100%" }}>
                  {segment.id}: {formatSeconds(segment.start)} – {formatSeconds(segment.end)}{segment.deleted ? " (deleted)" : ""}
                </button>
              </li>
            ))}
          </ol>
        </>
      ) : null}
      <p aria-live="polite" role="status" data-testid="editor-feedback" style={{ color: feedback.includes("failed") || feedback.includes("must") || feedback.includes("Select") || feedback.includes("unavailable") ? "#b42318" : "#027a48", minHeight: 22 }}>{feedback}</p>
    </section>
  );
}
