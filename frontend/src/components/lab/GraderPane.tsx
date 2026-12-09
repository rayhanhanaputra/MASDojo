import { useEffect, useState } from "react";
import { api } from "../../api/endpoints";
import type { SessionReview, Submission } from "../../api/types";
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

type View = "result" | "session";

/** Grading results step by step, and a review of how the learner worked. */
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
  const [view, setView] = useState<View>(current ? "result" : "session");
  // A new submission: show its result.
  useEffect(() => {
    if (current) setView("result");
  }, [current?.id]); // eslint-disable-line react-hooks/exhaustive-deps
  const list = current && !history.some((h) => h.id === current.id) ? [current, ...history] : history;

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex shrink-0 items-center gap-1 border-b border-ink-500/60 px-3 py-1.5">
        {(["result", "session"] as const).map((v) => (
          <button
            key={v}
            onClick={() => setView(v)}
            className={`rounded-md px-2.5 py-1 text-xs ${view === v ? "bg-ink-700 text-zinc-100" : "text-zinc-500 hover:text-zinc-200"}`}
          >
            {v === "result" ? "Grading result" : "Your session"}
          </button>
        ))}
      </div>
      <div className="min-h-0 flex-1">
        {view === "result" ? (
          current ? (
            <div className="grid h-full min-h-0 grid-cols-[150px_minmax(0,1fr)]">
              <ul className="min-h-0 overflow-y-auto border-r border-ink-500/60 py-1">
                {list.map((s) => (
                  <li key={s.id}>
                    <button
                      onClick={() => onSelect(s)}
                      className={`flex w-full items-center gap-2 px-3 py-2 text-left text-xs ${
                        s.id === current.id ? "bg-ink-700 text-zinc-100" : "text-zinc-400 hover:bg-ink-800"
                      }`}
                    >
                      <span className={`h-2 w-2 shrink-0 rounded-full ${DOT[s.status] ?? "bg-ink-400"}`} />
                      <span className="flex-1">#{s.id}{s.ai_generated && <span className="ml-1 text-signal-violet" title="AI attempt, does not count">✦ AI</span>}</span>
                      <span className="tabular-nums text-zinc-500">{when(s).slice(0, 5)}</span>
                    </button>
                  </li>
                ))}
              </ul>
              <Verdict s={current} />
            </div>
          ) : (
            <div className="grid h-full place-items-center text-xs text-zinc-600">No submissions yet</div>
          )
        ) : (
          <Session taskId={taskId} />
        )}
      </div>
    </div>
  );
}

function Verdict({ s }: { s: Submission }) {
  const running = s.status === "queued" || s.status === "running";
  const passed = s.status === "passed";
  const [showLog, setShowLog] = useState(false);
  const [openEv, setOpenEv] = useState<number | null>(null);
  const title = running
    ? s.status === "queued"
      ? "Waiting for the device…"
      : "Grading on the device…"
    : passed
      ? "Passed"
      : s.status === "failed"
        ? "Not passed"
        : "Grading error";
  const color = running ? "text-signal-cyan" : passed ? "text-phosphor" : s.status === "failed" ? "text-signal-red" : "text-signal-amber";

  return (
    <div className="min-h-0 overflow-y-auto p-5">
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <h3 className={`text-xl font-semibold ${color}`}>{title}</h3>
        {s.ai_generated && (
          <span className="text-xs text-signal-violet">✦ AI attempt, does not count toward your progress</span>
        )}
        {passed && <span className="text-sm tabular-nums text-zinc-400">{s.score} pts</span>}
        <span className="ml-auto text-xs text-zinc-500">
          #{s.id} · {when(s)}
          {duration(s) && ` · ${duration(s)}`}
        </span>
      </div>
      {s.evidence && <p className="mt-2 text-sm text-zinc-400">{s.evidence}</p>}
      {s.error && <p className="mt-2 text-sm text-signal-amber">{s.error}</p>}

      {(running || s.checks.length > 0) && (
        <div className="mt-5">
          <p className="mb-2 text-xs text-zinc-500">Grading steps</p>
          {running && <GradingConsole submissionId={s.id} />}
          <ol className="space-y-2">
            {s.checks.map((c, i) => (
              <li
                key={i}
                className={`rounded-lg border px-3 py-2.5 ${
                  c.passed ? "border-phosphor/20 bg-phosphor/[0.03]" : "border-signal-red/25 bg-signal-red/[0.04]"
                }`}
              >
                <div className="flex items-start gap-2.5">
                  <span
                    className={`mt-px grid h-5 w-5 shrink-0 place-items-center rounded-full text-[11px] ${
                      c.passed ? "bg-phosphor text-ink-950" : "bg-signal-red text-ink-950"
                    }`}
                    aria-label={c.passed ? "passed" : "failed"}
                  >
                    {c.passed ? "✓" : "✕"}
                  </span>
                  <div className="min-w-0">
                    <p className="text-sm text-zinc-100">
                      <span className="mr-1.5 text-zinc-500">{i + 1}.</span>
                      {c.name}
                    </p>
                    {c.detail && (
                      <p className={`mt-0.5 text-xs ${c.passed ? "text-zinc-500" : "text-signal-red/90"}`}>
                        {c.passed ? "" : "Why: "}
                        {c.detail}
                      </p>
                    )}
                  </div>
                </div>
              </li>
            ))}
          </ol>
        </div>
      )}

      {s.evidence_bundle?.length > 0 && (
        <div className="mt-5">
          <p className="mb-1.5 text-xs text-zinc-500">What the grader saw</p>
          <ul className="overflow-hidden rounded-md ring-1 ring-ink-500/60">
            {s.evidence_bundle.map((it, i) => (
              <li key={i} className="border-t border-ink-500/40 first:border-t-0">
                <button
                  className="flex w-full items-center justify-between px-3 py-2 text-left text-xs text-zinc-300 hover:bg-ink-800"
                  onClick={() => setOpenEv(openEv === i ? null : i)}
                  aria-expanded={openEv === i}
                >
                  {it.label}
                  <span className="text-zinc-600">{openEv === i ? "−" : "+"}</span>
                </button>
                {openEv === i && (
                  <pre className="max-h-64 overflow-auto bg-ink-950 px-3 py-2 font-mono text-[11px] leading-relaxed text-zinc-400">
                    {it.content}
                  </pre>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}

      {!running && (
        <div className="mt-5 border-t border-ink-500/60 pt-3">
          <button className="text-xs text-zinc-500 hover:text-zinc-200" onClick={() => setShowLog((v) => !v)}>
            {showLog ? "Hide the grader log" : "Show the grader log"}
          </button>
          {showLog && (
            <div className="mt-3">
              <GradingConsole submissionId={s.id} />
            </div>
          )}
        </div>
      )}
    </div>
  );
}

const VERDICT: Record<string, { text: string; cls: string }> = {
  efficient: { text: "Efficient", cls: "border-phosphor/40 text-phosphor" },
  good: { text: "Good", cls: "border-signal-cyan/40 text-signal-cyan" },
  "needs work": { text: "Needs work", cls: "border-signal-amber/40 text-signal-amber" },
};

function Session({ taskId }: { taskId: string }) {
  const [r, setR] = useState<SessionReview | null>(null);
  const [open, setOpen] = useState<number | null>(null);

  useEffect(() => {
    let alive = true;
    const load = () => api.labReview(taskId).then((x) => alive && setR(x)).catch(() => undefined);
    load();
    const t = window.setInterval(load, 5000);
    return () => {
      alive = false;
      window.clearInterval(t);
    };
  }, [taskId]);

  if (!r) return <div className="p-5 text-xs text-zinc-600">Loading…</div>;
  const v = r.verdict ? VERDICT[r.verdict] : null;
  return (
    <div className="h-full min-h-0 overflow-y-auto p-5">
      <div className="flex flex-wrap items-center gap-2">
        {v && <span className={`rounded-md border px-2 py-0.5 text-xs font-medium ${v.cls}`}>{v.text}</span>}
        <Stat n={r.summary.commands} label="commands" />
        <Stat n={r.summary.failed} label="failed" warn={r.summary.failed > 0} />
        <Stat n={`${r.summary.steps_done}/${r.summary.steps_total}`} label="steps" />
        {r.summary.hints_used > 0 && <Stat n={r.summary.hints_used} label="hints" />}
      </div>

      {r.feedback.length > 0 && (
        <ul className="mt-4 space-y-2">
          {r.feedback.map((f, i) => (
            <li key={i} className="flex items-start gap-2.5 text-sm">
              <span aria-hidden className={f.kind === "good" ? "text-phosphor" : "text-signal-amber"}>
                {f.kind === "good" ? "✓" : "→"}
              </span>
              <span className={f.kind === "good" ? "text-zinc-300" : "text-zinc-200"}>
                <Code text={f.text} />
              </span>
            </li>
          ))}
        </ul>
      )}

      {r.commands.length > 0 && (
        <div className="mt-6">
          <p className="mb-2 text-xs text-zinc-500">Command history</p>
          <ol className="overflow-hidden rounded-md ring-1 ring-ink-500/60">
            {r.commands.map((c, i) => (
              <li key={i} className="border-t border-ink-500/40 first:border-t-0">
                <button
                  className="flex w-full items-start gap-2.5 px-3 py-2 text-left hover:bg-ink-800/60"
                  onClick={() => setOpen(open === i ? null : i)}
                  disabled={c.ok}
                >
                  <span className="w-6 shrink-0 pt-px text-right text-[11px] tabular-nums text-zinc-600">{i + 1}</span>
                  <span className={`shrink-0 pt-px text-xs ${c.ok ? "text-phosphor" : "text-signal-red"}`}>{c.ok ? "✓" : "✕"}</span>
                  <span className="min-w-0 flex-1">
                    <span className="block break-all font-mono text-xs text-zinc-200">{c.cmd}</span>
                    {!c.ok && <span className="mt-0.5 block text-[11px] text-signal-red/90">{c.reason}</span>}
                    {!c.ok && open === i && c.error && (
                      <span className="mt-1 block break-all font-mono text-[11px] text-zinc-500">{c.error}</span>
                    )}
                  </span>
                </button>
              </li>
            ))}
          </ol>
        </div>
      )}
    </div>
  );
}

function Stat({ n, label, warn }: { n: number | string; label: string; warn?: boolean }) {
  return (
    <span className="rounded-md bg-ink-800 px-2 py-0.5 text-xs text-zinc-400">
      <span className={`tabular-nums ${warn ? "text-signal-amber" : "text-zinc-100"}`}>{n}</span> {label}
    </span>
  );
}

/** Render `code` spans in feedback text. */
function Code({ text }: { text: string }) {
  return (
    <>
      {text.split(/(`[^`]+`)/).map((part, i) =>
        part.startsWith("`") ? (
          <code key={i} className="rounded bg-ink-800 px-1 font-mono text-[12px] text-zinc-200">
            {part.slice(1, -1)}
          </code>
        ) : (
          <span key={i}>{part}</span>
        ),
      )}
    </>
  );
}
