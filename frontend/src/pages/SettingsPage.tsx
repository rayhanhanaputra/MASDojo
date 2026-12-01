import { useEffect, useState } from "react";
import { api } from "../api/endpoints";
import type { ApiKeyStatus, Provider } from "../api/types";
import { ErrorText, PageHeader, Skeleton } from "../components/ui";
import { Block, Field, Footer, Notice, Row, Section } from "../components/settings";

export function SettingsPage() {
  const [status, setStatus] = useState<ApiKeyStatus | null>(null);
  const [loadError, setLoadError] = useState("");
  const [provider, setProvider] = useState<Provider>("anthropic");
  const [key, setKey] = useState("");
  const [baseUrl, setBaseUrl] = useState("");
  const [model, setModel] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [ok, setOk] = useState("");

  useEffect(() => {
    api
      .getAiKey()
      .then((s) => {
        setStatus(s);
        if (s.provider) setProvider(s.provider);
        setBaseUrl(s.base_url ?? "");
        setModel(s.model ?? "");
      })
      .catch((e) => setLoadError(e.message));
  }, []);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setOk("");
    setBusy(true);
    try {
      setStatus(await api.setAiKey(provider, key.trim(), baseUrl.trim(), model.trim()));
      setKey("");
      setOk("Key checked and saved");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save the key");
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    setBusy(true);
    setError("");
    setOk("");
    try {
      await api.deleteAiKey();
      setStatus({ configured: false, provider: null, masked_key: null, base_url: null, model: null, last_validated_at: null });
      setBaseUrl("");
      setModel("");
      setOk("Key removed");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not remove the key");
    } finally {
      setBusy(false);
    }
  }

  if (loadError) return <ErrorText>{loadError}</ErrorText>;

  return (
    <div className="mx-auto max-w-5xl space-y-10">
      <PageHeader title="Settings" />

      <Section
        title="AI mentor"
        description={
          <>
            <p>Optional. With your own key, the mentor can give hints and review your attempts.</p>
            <p className="mt-2">Labs and grading work without it.</p>
            <ul className="mt-3 space-y-1 text-xs text-zinc-600">
              <li>· Checked before it is saved</li>
              <li>· Encrypted at rest, used only by the server</li>
              <li>· Never shown again; remove it any time</li>
            </ul>
          </>
        }
      >
        {!status ? (
          <Block className="space-y-3">
            <Skeleton className="h-4 w-48" />
            <Skeleton className="h-10 w-full" />
          </Block>
        ) : (
          <>
            <Row
              title={
                <span className="flex items-center gap-2">
                  <span
                    aria-hidden
                    className={`h-1.5 w-1.5 rounded-full ${status.configured ? "bg-phosphor" : "bg-zinc-600"}`}
                  />
                  {status.configured ? `${status.provider === "openai" ? "OpenAI" : "Anthropic"} key active` : "No key"}
                </span>
              }
              detail={
                status.configured ? (
                  <span className="font-mono">
                    {status.masked_key}
                    {status.model && ` · ${status.model}`}
                    {status.last_validated_at && ` · checked ${new Date(status.last_validated_at).toLocaleDateString()}`}
                  </span>
                ) : (
                  "The mentor is off."
                )
              }
            >
              {status.configured && (
                <button className="btn-ghost btn-sm hover:border-signal-red/60 hover:bg-signal-red/5 hover:text-signal-red" onClick={remove} disabled={busy}>
                  Remove
                </button>
              )}
            </Row>

            <form onSubmit={save}>
              <Block className="space-y-4">
                <div className="grid gap-4 sm:grid-cols-[160px_minmax(0,1fr)]">
                  <Field label="Provider" id="ai-provider">
                    <select id="ai-provider" className="input" value={provider} onChange={(e) => setProvider(e.target.value as Provider)}>
                      <option value="anthropic">Anthropic</option>
                      <option value="openai">OpenAI</option>
                    </select>
                  </Field>
                  <Field label={status.configured ? "Replace key" : "API key"} id="ai-key">
                    <input
                      id="ai-key"
                      className="input font-mono"
                      type="password"
                      autoComplete="off"
                      placeholder={provider === "anthropic" ? "sk-ant-…" : "sk-…"}
                      value={key}
                      onChange={(e) => setKey(e.target.value)}
                      required
                    />
                  </Field>
                </div>

                <details className="group">
                  <summary className="cursor-pointer list-none select-none text-xs text-zinc-400 hover:text-zinc-200 [&::-webkit-details-marker]:hidden">
                    <span className="inline-block transition-transform group-open:rotate-90">›</span> Custom endpoint
                  </summary>
                  <div className="mt-3 grid gap-4 sm:grid-cols-2">
                    <Field label="Base URL" id="ai-base-url" hint="Any OpenAI- or Anthropic-compatible gateway. Blank uses the official API.">
                      <input id="ai-base-url" className="input font-mono" type="url" autoComplete="off" placeholder="https://host/v1" value={baseUrl} onChange={(e) => setBaseUrl(e.target.value)} />
                    </Field>
                    <Field label="Model" id="ai-model" hint="Must be one the endpoint serves.">
                      <input id="ai-model" className="input font-mono" autoComplete="off" placeholder={provider === "anthropic" ? "claude-sonnet-5-5" : "gpt-4o"} value={model} onChange={(e) => setModel(e.target.value)} />
                    </Field>
                  </div>
                </details>
              </Block>
              <Footer status={error ? <Notice kind="error">{error}</Notice> : ok ? <Notice kind="ok">{ok}</Notice> : null}>
                <button className="btn-primary btn-sm" disabled={busy || !key.trim()}>
                  {busy ? "Checking…" : "Check and save"}
                </button>
              </Footer>
            </form>
          </>
        )}
      </Section>
    </div>
  );
}
