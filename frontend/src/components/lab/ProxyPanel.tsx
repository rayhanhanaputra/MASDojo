import { useEffect, useMemo, useRef, useState } from "react";
import { api } from "../../api/endpoints";
import type { ProxyFlow, ProxyFlowSummary } from "../../api/types";

type Sub = "history" | "intercept" | "repeater";
type RepeaterTab = { id: number; scheme: string; host: string; port: number; raw: string; resp?: string; ms?: number; err?: string; sending?: boolean };

export function rawRequest(f: ProxyFlow): string {
  const head = [`${f.method} ${f.path} ${f.http_version || "HTTP/1.1"}`, ...f.req_headers.map(([k, v]) => `${k}: ${v}`)];
  return head.join("\n") + "\n\n" + (f.req_body || "");
}

function rawResponse(f: ProxyFlow): string {
  if (f.state === "tunnel") return `HTTP/1.1 200 ${f.reason || "Connection established"}\n\n<encrypted TLS tunnel: the proxy has no CA on the device, so it can't read this>`;
  if (f.status == null) return f.error ? `<no response: ${f.error}>` : f.state === "dropped" ? "<dropped by you>" : "<waiting for response…>";
  const head = [`${f.http_version || "HTTP/1.1"} ${f.status} ${f.reason || ""}`, ...(f.resp_headers || []).map(([k, v]) => `${k}: ${v}`)];
  return head.join("\n") + "\n\n" + (f.resp_body || "");
}

function statusClass(s: ProxyFlowSummary): string {
  if (s.state === "tunnel") return "text-zinc-500";
  if (s.state === "dropped" || s.state === "error") return "text-signal-red";
  if (s.state === "intercepted") return "text-signal-amber";
  if (!s.status) return "text-zinc-500";
  if (s.status >= 500) return "text-signal-red";
  if (s.status >= 400) return "text-signal-amber";
  return "text-phosphor";
}

export function ProxyPanel({
  visible,
  onCounts,
}: {
  visible: boolean;
  onCounts?: (c: { flows: number; pending: number; intercept: boolean }) => void;
}) {
  const [sub, setSub] = useState<Sub>("history");
  const [flows, setFlows] = useState<ProxyFlowSummary[]>([]);
  const [intercept, setIntercept] = useState(false);
  const [pendingCount, setPendingCount] = useState(0);
  const lastId = useRef(0);
  const [tabs, setTabs] = useState<RepeaterTab[]>([]);
  const [activeTab, setActiveTab] = useState<number | null>(null);
  const nextTab = useRef(1);

  // Poll the proxy history (new flows + state changes of recent ones).
  useEffect(() => {
    let alive = true;
    async function tick() {
      try {
        const res = await api.proxyFlows(Math.max(0, lastId.current - 40));
        if (!alive) return;
        setIntercept(res.intercept);
        setPendingCount(res.pending);
        if (res.flows.length) {
          lastId.current = Math.max(lastId.current, ...res.flows.map((f) => f.id));
          setFlows((prev) => {
            const map = new Map(prev.map((f) => [f.id, f]));
            for (const f of res.flows) map.set(f.id, f);
            return [...map.values()].sort((a, b) => a.id - b.id).slice(-500);
          });
        }
      } catch {
        /* session gone; parent handles */
      }
    }
    tick();
    const t = window.setInterval(tick, 1000);
    return () => {
      alive = false;
      window.clearInterval(t);
    };
  }, []);

  useEffect(() => {
    onCounts?.({ flows: flows.length, pending: pendingCount, intercept });
  }, [flows.length, pendingCount, intercept, onCounts]);

  function toRepeater(f: ProxyFlow) {
    const id = nextTab.current++;
    setTabs((t) => [...t, { id, scheme: f.scheme === "https" ? "http" : f.scheme, host: f.host, port: f.port, raw: rawRequest(f) }]);
    setActiveTab(id);
    setSub("repeater");
  }

  async function clear() {
    await api.proxyClear();
    setFlows([]);
    lastId.current = 0;
  }

  return (
    <div className={`flex h-full min-h-0 flex-col ${visible ? "" : "hidden"}`}>
      <div className="flex items-center gap-1 border-b border-ink-500/60 px-3 py-1.5">
        {(
          [
            ["history", "History"],
            ["intercept", pendingCount ? `Intercept (${pendingCount})` : "Intercept"],
            ["repeater", "Repeater"],
          ] as [Sub, string][]
        ).map(([k, label]) => (
          <button
            key={k}
            onClick={() => setSub(k)}
            className={`rounded-md px-2.5 py-1 text-xs transition-colors ${
              sub === k ? "bg-ink-700 text-zinc-50" : "text-zinc-500 hover:text-zinc-300"
            } ${k === "intercept" && pendingCount ? "text-signal-amber" : ""}`}
          >
            {label}
          </button>
        ))}
        <div className="ml-auto flex items-center gap-2">
          <button
            onClick={async () => setIntercept((await api.proxySetIntercept(!intercept)).on)}
            className={`rounded-md border px-2.5 py-1 text-xs transition-colors ${
              intercept
                ? "border-signal-amber/60 bg-signal-amber/10 text-signal-amber"
                : "border-ink-400 text-zinc-400 hover:text-zinc-200"
            }`}
          >
            Intercept {intercept ? "on" : "off"}
          </button>
        </div>
      </div>

      <div className="min-h-0 flex-1">
        {sub === "history" && <History flows={flows} onRepeater={toRepeater} onClear={clear} />}
        {sub === "intercept" && <Intercept on={intercept} />}
        {sub === "repeater" && (
          <Repeater tabs={tabs} setTabs={setTabs} active={activeTab} setActive={setActiveTab} newTab={() => {
            const id = nextTab.current++;
            setTabs((t) => [...t, { id, scheme: "http", host: "10.0.2.2", port: 8091, raw: "GET / HTTP/1.1\nHost: 10.0.2.2:8091\n\n" }]);
            setActiveTab(id);
          }} />
        )}
      </div>
    </div>
  );
}

// ── HTTP history ─────────────────────────────────────────────────────────────

function History({ flows, onRepeater, onClear }: { flows: ProxyFlowSummary[]; onRepeater: (f: ProxyFlow) => void; onClear: () => void }) {
  const [sel, setSel] = useState<number | null>(null);
  const [detail, setDetail] = useState<ProxyFlow | null>(null);
  const [filter, setFilter] = useState("");
  const [hideTls, setHideTls] = useState(false);

  const shown = useMemo(() => {
    const q = filter.toLowerCase();
    return flows
      .filter((f) => !hideTls || f.state !== "tunnel")
      .filter((f) => !q || `${f.method} ${f.host}${f.path} ${f.status ?? ""}`.toLowerCase().includes(q))
      .slice()
      .reverse();
  }, [flows, filter, hideTls]);

  const selSummary = flows.find((f) => f.id === sel);
  useEffect(() => {
    if (sel == null) return setDetail(null);
    api.proxyFlow(sel).then(setDetail).catch(() => setDetail(null));
  }, [sel, selSummary?.state, selSummary?.status]);

  return (
    <div className="grid h-full min-h-0 grid-rows-[minmax(0,1fr)_minmax(0,1.3fr)]">
      <div className="flex min-h-0 flex-col border-b border-ink-500/60">
        <div className="flex items-center gap-2 px-3 py-1.5">
          <input
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            placeholder="Filter"
            className="input h-7 flex-1 py-0 font-mono text-xs"
          />
          <label className="flex items-center gap-1.5 text-xs text-zinc-500">
            <input type="checkbox" checked={hideTls} onChange={(e) => setHideTls(e.target.checked)} /> Hide TLS
          </label>
          <button className="text-xs text-zinc-500 hover:text-signal-red" onClick={onClear}>
            Clear
          </button>
        </div>
        <div className="min-h-0 flex-1 overflow-auto">
          {shown.length === 0 ? (
            <div className="grid h-full place-items-center p-6 text-center">
              <p className="text-xs text-zinc-500">No requests yet. Use the app on the phone.</p>
            </div>
          ) : (
            <table className="w-full border-collapse font-mono text-xs">
              <thead className="sticky top-0 bg-ink-800 text-left text-xs text-zinc-500">
                <tr>
                  <th className="px-2 py-1 font-normal">#</th>
                  <th className="px-2 py-1 font-normal">method</th>
                  <th className="px-2 py-1 font-normal">host</th>
                  <th className="px-2 py-1 font-normal">path</th>
                  <th className="px-2 py-1 font-normal">status</th>
                  <th className="px-2 py-1 text-right font-normal">len</th>
                </tr>
              </thead>
              <tbody>
                {shown.map((f) => (
                  <tr
                    key={f.id}
                    onClick={() => setSel(f.id)}
                    className={`cursor-pointer border-t border-ink-600/40 ${
                      sel === f.id ? "bg-signal-cyan/10" : "hover:bg-ink-700/60"
                    } ${f.state === "dropped" ? "line-through opacity-60" : ""}`}
                  >
                    <td className="px-2 py-1 text-zinc-500">{f.id}</td>
                    <td className="px-2 py-1 text-zinc-200">
                      {f.method}
                      {f.source === "repeater" && <span className="ml-1 text-signal-violet">↻</span>}
                      {f.edited && <span className="ml-1 text-signal-amber">✎</span>}
                    </td>
                    <td className="max-w-[12rem] truncate px-2 py-1 text-zinc-300">
                      {f.host}
                      {f.port && f.port !== 80 && f.port !== 443 ? `:${f.port}` : ""}
                    </td>
                    <td className="max-w-[18rem] truncate px-2 py-1 text-zinc-300">
                      {f.state === "tunnel" ? <span className="italic text-zinc-500">TLS tunnel</span> : f.path}
                    </td>
                    <td className={`px-2 py-1 ${statusClass(f)}`}>
                      {f.state === "intercepted" ? "held" : f.state === "tunnel" ? "TLS" : f.status ?? (f.state === "error" ? "err" : "…")}
                    </td>
                    <td className="px-2 py-1 text-right text-zinc-500">{f.size ?? ""}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>

      <div className="grid min-h-0 grid-cols-2">
        {detail ? (
          <>
            <RawView
              title="Request"
              text={rawRequest(detail)}
              action={
                detail.state !== "tunnel" ? (
                  <button className="text-xs text-signal-cyan hover:underline" onClick={() => onRepeater(detail)}>
                    Send to Repeater
                  </button>
                ) : null
              }
            />
            <RawView title="Response" text={rawResponse(detail)} border />
          </>
        ) : (
          <div className="col-span-2 grid place-items-center text-xs text-zinc-600">Select a request</div>
        )}
      </div>
    </div>
  );
}

function RawView({ title, text, action, border }: { title: string; text: string; action?: React.ReactNode; border?: boolean }) {
  const [first, ...rest] = text.split("\n");
  return (
    <div className={`flex min-h-0 flex-col ${border ? "border-l border-ink-500/60" : ""}`}>
      <div className="flex items-center justify-between px-3 py-1.5">
        <span className="text-xs text-zinc-500">{title}</span>
        {action}
      </div>
      <pre className="min-h-0 flex-1 overflow-auto whitespace-pre-wrap break-all px-3 pb-3 font-mono text-xs leading-relaxed text-zinc-300">
        <span className="text-signal-cyan">{first}</span>
        {"\n"}
        {rest.join("\n")}
      </pre>
    </div>
  );
}

// ── Intercept ────────────────────────────────────────────────────────────────

function Intercept({ on }: { on: boolean }) {
  const [pending, setPending] = useState<ProxyFlow[]>([]);
  const [edit, setEdit] = useState<{ id: number; raw: string } | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let alive = true;
    async function tick() {
      try {
        const r = await api.proxyIntercept();
        if (alive) setPending(r.pending);
      } catch {
        /* ignore */
      }
    }
    tick();
    const t = window.setInterval(tick, 700);
    return () => {
      alive = false;
      window.clearInterval(t);
    };
  }, []);

  const head = pending[0];
  useEffect(() => {
    if (head && edit?.id !== head.id) setEdit({ id: head.id, raw: rawRequest(head) });
    if (!head) setEdit(null);
  }, [head?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  async function decide(action: "forward" | "drop") {
    if (!head || !edit) return;
    setBusy(true);
    try {
      const original = rawRequest(head);
      await api.proxyDecide(head.id, action, action === "forward" && edit.raw !== original ? edit.raw : undefined);
      setPending((p) => p.slice(1));
    } finally {
      setBusy(false);
    }
  }

  if (!on && !head) {
    return (
      <div className="grid h-full place-items-center p-6 text-center">
        <div className="max-w-sm">
          <p className="text-sm text-zinc-300">Intercept is off</p>
          <p className="mt-1 text-xs text-zinc-500">Turn it on to hold the app's next request here.</p>
        </div>
      </div>
    );
  }
  if (!head) {
    return (
      <div className="grid h-full place-items-center p-6 text-center">
        <p className="text-xs text-signal-amber">Waiting for a request…</p>
      </div>
    );
  }
  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex items-center gap-2 border-b border-ink-500/60 px-3 py-2">
        <span className="font-mono text-xs text-signal-amber">
          held #{head.id} · {head.method} {head.host}
          {head.port !== 80 ? `:${head.port}` : ""}
        </span>
        {pending.length > 1 && <span className="font-mono text-2xs text-zinc-500">+{pending.length - 1} queued</span>}
        <div className="ml-auto flex gap-2">
          <button className="btn-primary btn-sm" disabled={busy} onClick={() => decide("forward")}>
            Forward
          </button>
          <button className="btn-ghost btn-sm text-signal-red" disabled={busy} onClick={() => decide("drop")}>
            Drop
          </button>
        </div>
      </div>
      <textarea
        value={edit?.raw ?? ""}
        onChange={(e) => setEdit({ id: head.id, raw: e.target.value })}
        spellCheck={false}
        className="min-h-0 flex-1 resize-none bg-transparent p-3 font-mono text-xs leading-relaxed text-zinc-200 outline-none"
      />
    </div>
  );
}

// ── Repeater ─────────────────────────────────────────────────────────────────

function Repeater({
  tabs,
  setTabs,
  active,
  setActive,
  newTab,
}: {
  tabs: RepeaterTab[];
  setTabs: React.Dispatch<React.SetStateAction<RepeaterTab[]>>;
  active: number | null;
  setActive: (id: number | null) => void;
  newTab: () => void;
}) {
  const tab = tabs.find((t) => t.id === active) ?? tabs[tabs.length - 1];
  const update = (patch: Partial<RepeaterTab>) =>
    tab && setTabs((ts) => ts.map((t) => (t.id === tab.id ? { ...t, ...patch } : t)));

  async function send() {
    if (!tab) return;
    update({ sending: true, err: undefined });
    try {
      const r = await api.proxyRepeat({ raw: tab.raw, scheme: tab.scheme, host: tab.host, port: tab.port });
      update({ resp: r.response, ms: r.ms, sending: false });
    } catch (e) {
      update({ err: e instanceof Error ? e.message : "failed", sending: false });
    }
  }

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex items-center gap-1 overflow-x-auto border-b border-ink-500/60 px-3 py-1.5">
        {tabs.map((t) => (
          <span
            key={t.id}
            className={`flex items-center gap-1 rounded-md px-2 py-0.5 font-mono text-2xs ${
              tab?.id === t.id ? "bg-ink-700 text-signal-violet" : "text-zinc-500"
            }`}
          >
            <button onClick={() => setActive(t.id)}>#{t.id}</button>
            <button
              aria-label="close tab"
              className="text-zinc-600 hover:text-signal-red"
              onClick={() => setTabs((ts) => ts.filter((x) => x.id !== t.id))}
            >
              ×
            </button>
          </span>
        ))}
        <button className="rounded-md px-2 py-0.5 font-mono text-2xs text-zinc-500 hover:text-zinc-200" onClick={newTab}>
          + New
        </button>
      </div>
      {!tab ? (
        <div className="grid flex-1 place-items-center p-6 text-center text-xs text-zinc-500">
          Send a request here from History.
        </div>
      ) : (
        <>
          <div className="flex items-center gap-2 border-b border-ink-500/60 px-3 py-1.5 font-mono text-xs">
            <span className="text-zinc-500">Target</span>
            <span className="text-zinc-400">{tab.scheme}://</span>
            <input className="input h-7 w-40 py-0 font-mono text-xs" value={tab.host} onChange={(e) => update({ host: e.target.value })} />
            <span className="text-zinc-500">:</span>
            <input
              className="input h-7 w-20 py-0 font-mono text-xs"
              value={tab.port}
              onChange={(e) => update({ port: Number(e.target.value) || 80 })}
            />
            <button className="btn-primary btn-sm ml-auto" disabled={tab.sending} onClick={send}>
              {tab.sending ? "sending…" : "Send"}
            </button>
          </div>
          <div className="grid min-h-0 flex-1 grid-cols-2">
            <textarea
              value={tab.raw}
              onChange={(e) => update({ raw: e.target.value })}
              onKeyDown={(e) => {
                if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) {
                  e.preventDefault();
                  send();
                }
              }}
              spellCheck={false}
              className="min-h-0 resize-none bg-transparent p-3 font-mono text-xs leading-relaxed text-zinc-200 outline-none"
            />
            <div className="flex min-h-0 flex-col border-l border-ink-500/60">
              <div className="flex items-center justify-between px-3 py-1.5">
                <span className="text-xs text-zinc-500">Response</span>
                {tab.ms != null && <span className="font-mono text-2xs text-zinc-500">{tab.ms} ms</span>}
              </div>
              <pre className="min-h-0 flex-1 overflow-auto whitespace-pre-wrap break-all px-3 pb-3 font-mono text-xs leading-relaxed text-zinc-300">
                {tab.err ? <span className="text-signal-red">{tab.err}</span> : tab.resp ?? <span className="text-zinc-600">⌘/Ctrl+Enter</span>}
              </pre>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
