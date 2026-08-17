import { useEffect, useState } from "react";

import { settingsApi, type ProviderSettings } from "../../lib/api";

type SettingsPanelProps = { onClose: () => void };
type ProviderDraft = ProviderSettings & { api_key: string };

export function SettingsPanel({ onClose }: SettingsPanelProps) {
  const [providers, setProviders] = useState<ProviderDraft[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [feedback, setFeedback] = useState("");

  useEffect(() => {
    let active = true;
    void settingsApi.get().then(
      (result) => {
        if (!active) return;
        setProviders(result.providers.map((provider) => ({ ...provider, api_key: "" })));
        setLoading(false);
      },
      (error) => {
        if (!active) return;
        setFeedback(error instanceof Error ? error.message : "设置加载失败");
        setLoading(false);
      },
    );
    return () => { active = false; };
  }, []);

  useEffect(() => {
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    document.addEventListener("keydown", closeOnEscape);
    return () => document.removeEventListener("keydown", closeOnEscape);
  }, [onClose]);

  const updateDraft = (providerId: string, field: keyof ProviderDraft, value: string) => {
    setProviders((current) => current.map((provider) => provider.id === providerId ? { ...provider, [field]: field === "timeout_seconds" ? Number(value) : value } : provider));
  };

  const save = async () => {
    setSaving(true);
    setFeedback("");
    try {
      const result = await settingsApi.update(Object.fromEntries(providers.map((provider) => [provider.id, {
        api_key: provider.api_key,
        base_url: provider.base_url,
        model: provider.model,
        timeout_seconds: provider.timeout_seconds,
      }])));
      setProviders(result.providers.map((provider) => ({ ...provider, api_key: "" })));
      setFeedback("设置已保存。空白 API Key 会保留原配置。");
    } catch (error) {
      setFeedback(error instanceof Error ? error.message : "设置保存失败");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="modal-backdrop" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose(); }}>
      <section className="settings-panel" role="dialog" aria-modal="true" aria-labelledby="settings-title">
        <div className="settings-header">
          <div>
            <h2 id="settings-title">服务设置</h2>
            <p>在这里配置 API，不需要改代码。密钥只用于本地服务调用，读取时只显示掩码。</p>
          </div>
          <button className="close-button" type="button" aria-label="关闭设置" onClick={onClose}>×</button>
        </div>
        {loading ? <p className="muted">正在加载设置…</p> : (
          <div className="provider-grid">
            {providers.map((provider) => (
              <article className="provider-card" key={provider.id}>
                <div className="provider-card-header">
                  <h3>{provider.label}</h3>
                  <span className={`configured-badge${provider.configured ? "" : " is-empty"}`}>{provider.configured ? `已配置 ${provider.masked_api_key ?? ""}` : "未配置"}</span>
                </div>
                <div className="provider-fields">
                  <label className="field">
                    <span>API Key</span>
                    <input type="password" name={`${provider.id}-api-key`} autoComplete="off" spellCheck={false} value={provider.api_key} onChange={(event) => updateDraft(provider.id, "api_key", event.target.value)} placeholder={provider.masked_api_key ? "留空以保留当前密钥…" : "粘贴 API Key…"} />
                  </label>
                  <label className="field">
                    <span>Base URL</span>
                    <input type="url" name={`${provider.id}-base-url`} autoComplete="off" value={provider.base_url} onChange={(event) => updateDraft(provider.id, "base_url", event.target.value)} />
                  </label>
                  <label className="field">
                    <span>模型</span>
                    <input name={`${provider.id}-model`} autoComplete="off" value={provider.model} onChange={(event) => updateDraft(provider.id, "model", event.target.value)} />
                  </label>
                  <label className="field">
                    <span>超时（秒）</span>
                    <input type="number" name={`${provider.id}-timeout`} min="1" step="1" value={provider.timeout_seconds} onChange={(event) => updateDraft(provider.id, "timeout_seconds", event.target.value)} />
                  </label>
                </div>
              </article>
            ))}
          </div>
        )}
        <div className="settings-footer">
          <p className="settings-feedback" aria-live="polite">{feedback}</p>
          <button className="button" type="button" disabled={loading || saving} onClick={() => void save()}>{saving ? "保存中…" : "保存设置"}</button>
        </div>
      </section>
    </div>
  );
}
