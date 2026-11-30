import { useState } from "react";
import { authedFetch } from "../../api/client";
import type { Submission } from "../../api/types";
import { GradingConsole } from "../GradingConsole";

function when(s: Submission): string {
  return new Date(s.created_at).toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

function duration(s: Submission): string | null {
  if (!s.completed_at) return null;
  const ms = new Date(s.completed_at).getTime() - new Date(s.created_at).getTime();
  return ms > 0 ? `${(ms / 1000).toFixed(0)}s` : null;
}

const DOT: Record<string, string> = {
  passed: "bg-phosphor",
  failed: "bg-signal-red",
  error: "bg-signal-amber",
  queued: "bg-signal-cyan animate-pulse",
  running: "bg-signal-cyan animate-pulse",
};

/** Submissions for this task: history on the left, the selected verdict on the right. */
export function GraderPane({
  current,
  history,
  onSelect,
  taskId,
}: {
  current: Submission | null;
  history: Submission[];
  onSelect: (s: Submission) => void;
  taskId: string;
}) {
  const list = current && !history.some((h) => h.id === current.id) ? [current, ...history] : history;
  if (!current) {
    return <div className="grid h-full place-items-center text-xs text-zinc-600">No submissions yet</div>;
  }
  return (
    <div className="grid h-full min-h-0 grid-cols-[200px_minmax(0,1fr)]">
      <ul className="min-h-0 overflow-y-auto border-r border-ink-500/60 py-1">
        {list.map((s) => (
          <li key={s.id}>
            <button
              onClick={() => onSelect(s)}
              className={`flex w-full items-center gap-2.5 px-3 py-2 text-left text-xs ${
                s.id === current.id ? "bg-ink-700 text-zinc-100" : "text-zinc-400 hover:bg-ink-800"
              }`}
            >
              <span className={`h-2 w-2 shrink-0 rounded-full ${DOT[s.status] ?? "bg-ink-400"}`} />
              <span className="flex-1">#{s.id}</span>
              <span className="tabular-nums text-zinc-500">{when(s)}</span>
            </button>
          </li>
        ))}
      </ul>
      <Verdict s={current} taskId={taskId} />
    </div>
  );
}

function Verdict({ s, taskId }: { s: Submission; taskId: string }) {
  const running = s.status === "queued" || s.status === "running";
  const passed = s.status === "passed";
  const [showLog, setShowLog] = useState(false);
  const title = running
    ? s.status === "queued"
      ? "Waiting for the device…"
      : "Grading on the device…"
    : passed
      ? "Passed"
      : s.status === "failed"
        ? "Failed"
        : "Error";
  const color = running ? "text-signal-cyan" : passed ? "text-phosphor" : s.status === "failed" ? "text-signal-red" : "text-signal-amber";

  return (
    <div className="min-h-0 overflow-y-auto p-5">
      <div className="flex items-baseline gap-3">
        <h3 className={`text-xl font-semibold ${color}`}>{title}</h3>
        {passed && <span className="text-sm tabular-nums text-zinc-400">{s.score} pts</span>}
        <span className="ml-auto text-xs text-zinc-500">
          #{s.id} · {when(s)}
          {duration(s) && ` · ${duration(s)}`}
        </span>
      </div>
      {s.evidence && <p className="mt-2 text-sm text-zinc-400">{s.evidence}</p>}
      {s.error && <p className="mt-2 text-sm text-signal-amber">{s.error}</p>}

      {(running || showLog) && (
        <div className="mt-4">
          <GradingConsole submissionId={s.id} />
        </div>
      )}

      {s.checks.length > 0 && (
        <ul className="mt-5 space-y-1.5">
          {s.checks.map((c, i) => (
            <li key={i} className="flex items-start gap-2.5 text-sm">
              <span className={`mt-px ${c.passed ? "text-phosphor" : "text-signal-red"}`} aria-label={c.passed ? "passed" : "failed"}>
                {c.passed ? "✓" : "✕"}
              </span>
              <span className="min-w-0">
                <span className="text-zinc-200">{c.name}</span>
                {c.detail && <span className="block text-xs text-zinc-500">{c.detail}</span>}
              </span>
            </li>
          ))}
        </ul>
      )}

      {s.evidence_bundle?.length > 0 && <Evidence items={s.evidence_bundle} />}

      {!running && (
        <div className="mt-6 flex items-center gap-4 border-t border-ink-500/60 pt-4 text-xs">
          <ProofButton submissionId={s.id} taskId={taskId} />
          <button className="text-zinc-500 hover:text-zinc-200" onClick={() => setShowLog((v) => !v)}>
            {showLog ? "Hide log" : "Show log"}
          </button>
        </div>
      )}
    </div>
  );
}

function Evidence({ items }: { items: Submission["evidence_bundle"] }) {
  const [open, setOpen] = useState<number | null>(null);
  return (
    <div className="mt-5">
      <p className="mb-1.5 text-xs text-zinc-500">Evidence</p>
      <ul className="overflow-hidden rounded-md ring-1 ring-ink-500/60">
        {items.map((it, i) => (
          <li key={i} className="border-t border-ink-500/40 first:border-t-0">
            <button
              className="flex w-full items-center justify-between px-3 py-2 text-left text-xs text-zinc-300 hover:bg-ink-800"
              onClick={() => setOpen(open === i ? null : i)}
              aria-expanded={open === i}
            >
              {it.label}
              <span className="text-zinc-600">{open === i ? "−" : "+"}</span>
            </button>
            {open === i && (
              <pre className="max-h-64 overflow-auto bg-ink-950 px-3 py-2 font-mono text-[11px] leading-relaxed text-zinc-400">
                {it.content}
              </pre>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}

function ProofButton({ submissionId, taskId }: { submissionId: number; taskId: string }) {
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  async function download() {
    setBusy(true);
    setErr("");
    try {
      const doc = await (await authedFetch(`/submissions/${submissionId}/proof`)).json();
      const a = document.createElement("a");
      a.href = URL.createObjectURL(new Blob([JSON.stringify(doc, null, 2)], { type: "application/json" }));
      a.download = `masdojo-proof-${taskId}-${submissionId}.json`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 2000);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "failed");
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <button className="btn-ghost btn-sm" onClick={download} disabled={busy} title="Ed25519-signed verdict and evidence, verifiable offline">
        {busy ? "Preparing…" : "Download signed proof"}
      </button>
      {err && <span className="text-signal-red">{err}</span>}
    </>
  );
}
