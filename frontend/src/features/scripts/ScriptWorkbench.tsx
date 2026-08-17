import { useEffect, useState } from "react";

import { scriptsApi, type ScriptVersion } from "../../lib/api";

type Props = { projectId: string };

export function ScriptWorkbench({ projectId }: Props) {
  const [topic, setTopic] = useState("");
  const [instruction, setInstruction] = useState("");
  const [conversationId, setConversationId] = useState<string>();
  const [versions, setVersions] = useState<ScriptVersion[]>([]);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");

  useEffect(() => {
    void scriptsApi.list(projectId).then(setVersions).catch(() => undefined);
  }, [projectId]);

  const generate = async () => {
    if (!topic.trim() && !conversationId) {
      setMessage("请先输入一个主题或粘贴你收集的热门素材");
      return;
    }
    setBusy(true);
    setMessage("");
    try {
      const result = await scriptsApi.generate(projectId, {
        topic,
        instruction,
        ...(conversationId ? { conversation_id: conversationId } : {}),
      });
      setConversationId(result.conversation_id);
      setVersions((current) => [result.version, ...current.filter((item) => item.id !== result.version.id)]);
      setTopic("");
      setInstruction("");
      setMessage(`已生成第 ${result.version.version} 版，可继续输入修改要求`);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "文案生成失败");
    } finally {
      setBusy(false);
    }
  };

  return (
    <section aria-labelledby="script-workbench-heading" style={{ border: "1px solid #d9dee8", borderRadius: 10, padding: 20 }}>
      <h3 id="script-workbench-heading" style={{ marginTop: 0 }}>选题与口播文案</h3>
      <p style={{ color: "#667085" }}>把你收集的热门话题或素材粘贴进来，生成后可继续多轮修改，每一版都会保留。</p>
      <div style={{ display: "grid", gap: 10, maxWidth: 760 }}>
        <label>主题或热门素材<textarea aria-label="主题或热门素材" rows={4} value={topic} onChange={(event) => setTopic(event.target.value)} disabled={busy} placeholder="例如：为什么女性总被要求证明自己不累" /></label>
        <label>本轮要求<textarea aria-label="本轮要求" rows={3} value={instruction} onChange={(event) => setInstruction(event.target.value)} disabled={busy} placeholder="例如：开头更抓人，加入一个具体场景，控制在90秒内" /></label>
        <div><button type="button" onClick={() => void generate()} disabled={busy}>{conversationId ? "继续修改文案" : "生成第一版文案"}</button>{conversationId && <button type="button" style={{ marginLeft: 8 }} onClick={() => { setConversationId(undefined); setMessage("已开始新的文案对话"); }} disabled={busy}>新建文案</button>}</div>
      </div>
      <p aria-live="polite" data-testid="script-feedback" style={{ minHeight: 22, color: message.includes("失败") || message.includes("请") ? "#b42318" : "#027a48" }}>{message}</p>
      <div style={{ display: "grid", gap: 12, marginTop: 12 }}>
        {versions.map((version) => <article key={version.id} style={{ border: "1px solid #eaecf0", borderRadius: 8, padding: 14 }}><strong>第 {version.version} 版</strong><pre style={{ font: "inherit", whiteSpace: "pre-wrap", marginBottom: 0 }}>{version.content}</pre></article>)}
      </div>
    </section>
  );
}
