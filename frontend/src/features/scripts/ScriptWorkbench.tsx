import { useEffect, useState } from "react";

import { scriptsApi, type ScriptVersion } from "../../lib/api";

type Props = { projectId: string };

function isErrorMessage(message: string): boolean {
  return /失败|请先|不能为空|不可用|无法|错误/.test(message);
}

export function ScriptWorkbench({ projectId }: Props) {
  const [topic, setTopic] = useState("");
  const [instruction, setInstruction] = useState("");
  const [conversationId, setConversationId] = useState<string>();
  const [versions, setVersions] = useState<ScriptVersion[]>([]);
  const [selectedVersionId, setSelectedVersionId] = useState<string>();
  const [draftContent, setDraftContent] = useState("");
  const [savedContent, setSavedContent] = useState("");
  const [loadingVersions, setLoadingVersions] = useState(true);
  const [busy, setBusy] = useState(false);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState("");
  const hasUnsavedChanges = draftContent !== savedContent;

  useEffect(() => {
    let active = true;
    setLoadingVersions(true);
    setVersions([]);
    setSelectedVersionId(undefined);
    setDraftContent("");
    setSavedContent("");
    setConversationId(undefined);
    setMessage("");

    void scriptsApi.list(projectId)
      .then((next) => {
        if (!active) return;
        const latest = next[0];
        setVersions(next);
        setSelectedVersionId(latest?.id);
        setDraftContent(latest?.content ?? "");
        setSavedContent(latest?.content ?? "");
      })
      .catch((error) => {
        if (active) setMessage(error instanceof Error ? error.message : "文案加载失败");
      })
      .finally(() => {
        if (active) setLoadingVersions(false);
      });

    return () => {
      active = false;
    };
  }, [projectId]);

  const selectVersion = (version: ScriptVersion) => {
    if (hasUnsavedChanges && !window.confirm("当前修改还未保存，确定切换版本吗？")) return;
    setSelectedVersionId(version.id);
    setDraftContent(version.content);
    setSavedContent(version.content);
    setMessage(`已载入第 ${version.version} 版`);
  };

  const saveVersion = async () => {
    const content = draftContent.trim();
    if (!content) {
      setMessage("文案不能为空");
      return;
    }
    setSaving(true);
    setMessage("");
    try {
      const saved = await scriptsApi.saveVersion(projectId, { content });
      setVersions((current) => [saved, ...current.filter((item) => item.id !== saved.id)]);
      setSelectedVersionId(saved.id);
      setDraftContent(saved.content);
      setSavedContent(saved.content);
      setMessage(`已保存第 ${saved.version} 版`);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "文案保存失败");
    } finally {
      setSaving(false);
    }
  };

  const generate = async () => {
    if (hasUnsavedChanges) {
      setMessage("请先保存当前修改，再继续生成文案");
      return;
    }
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
      setSelectedVersionId(result.version.id);
      setDraftContent(result.version.content);
      setSavedContent(result.version.content);
      setTopic("");
      setInstruction("");
      setMessage(`已生成第 ${result.version.version} 版，可以继续编辑或保存为新版本`);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "文案生成失败");
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="script-workbench" aria-labelledby="script-workbench-heading">
      <section className="script-ai-panel card-soft">
        <div className="section-heading">
          <div>
            <p className="eyebrow">AI 起稿</p>
            <h2 id="script-workbench-heading">选题与口播文案</h2>
            <p>先让 AI 起一版，再在下面直接修改成你真正要说的话。</p>
          </div>
        </div>
        <div className="script-ai-fields">
          <label className="field" htmlFor="script-topic">
            <span>主题或热门素材</span>
            <textarea id="script-topic" name="script-topic" aria-label="主题或热门素材" rows={4} value={topic} onChange={(event) => setTopic(event.target.value)} disabled={busy || saving} placeholder="例如：为什么女性总被要求证明自己不累…" />
          </label>
          <label className="field" htmlFor="script-instruction">
            <span>本轮要求</span>
            <textarea id="script-instruction" name="script-instruction" aria-label="本轮要求" rows={3} value={instruction} onChange={(event) => setInstruction(event.target.value)} disabled={busy || saving} placeholder="例如：开头更抓人，加入一个具体场景，控制在 90 秒内…" />
          </label>
          <div className="form-actions">
            <button type="button" onClick={() => void generate()} disabled={busy || saving}>{busy ? "生成中…" : conversationId ? "继续修改文案" : "生成第一版文案"}</button>
            {conversationId ? <button className="button secondary" type="button" onClick={() => { setConversationId(undefined); setMessage("已开始新的文案对话"); }} disabled={busy || saving}>新建文案</button> : null}
          </div>
        </div>
      </section>

      <section className="script-editor-panel" aria-labelledby="current-script-heading">
        <div className="section-heading">
          <div>
            <p className="eyebrow">当前版本</p>
            <h3 id="current-script-heading">编辑口播文案</h3>
            <p>AI 只负责起稿，最终内容以你保存的版本为准。</p>
          </div>
          {hasUnsavedChanges ? <span className="unsaved-badge">未保存修改</span> : null}
        </div>
        <label className="field" htmlFor="current-script-editor">
          <span>当前文案</span>
          <textarea id="current-script-editor" name="current-script-editor" aria-label="当前文案" value={draftContent} onChange={(event) => setDraftContent(event.target.value)} disabled={loadingVersions || saving} rows={14} placeholder="生成或载入一个版本后，在这里修改口播文案…" />
        </label>
        <div className="form-actions">
          <button type="button" onClick={() => void saveVersion()} disabled={saving || loadingVersions || !hasUnsavedChanges}>{saving ? "保存中…" : "保存为新版本"}</button>
          <span className="muted">保存后会产生新的版本号，原版本不会被覆盖。</span>
        </div>
      </section>

      <section className="script-history" aria-labelledby="script-history-heading">
        <div className="section-heading">
          <div>
            <p className="eyebrow">可回看</p>
            <h3 id="script-history-heading">版本历史</h3>
            <p>选择任意版本继续修改，原始内容始终保留。</p>
          </div>
        </div>
        {loadingVersions ? <div className="notice">正在加载文案版本…</div> : null}
        {!loadingVersions && versions.length === 0 ? <div className="notice">还没有文案版本，先生成或粘贴一版文案。</div> : null}
        {!loadingVersions ? versions.map((version) => (
          <article className={`script-history-item${selectedVersionId === version.id ? " is-current" : ""}`} key={version.id}>
            <div>
              <strong>第 {version.version} 版</strong>
              <p>{version.content.slice(0, 120)}{version.content.length > 120 ? "…" : ""}</p>
            </div>
            <button className="button secondary" type="button" onClick={() => selectVersion(version)} disabled={saving}>
              {selectedVersionId === version.id ? "当前版本" : `编辑第 ${version.version} 版`}
            </button>
          </article>
        )) : null}
      </section>

      <p className={`status-message${isErrorMessage(message) ? " is-error" : ""}`} aria-live="polite" data-testid="script-feedback" role="status">{message}</p>
    </section>
  );
}
