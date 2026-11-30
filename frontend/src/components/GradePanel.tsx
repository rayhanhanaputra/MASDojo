import { useState } from "react";
import { api } from "../api/endpoints";
import { ApiError, authedFetch } from "../api/client";
import type { EvidenceItem, Submission } from "../api/types";
import { MentorMark, Panel, RichText, Spinner } from "./ui";
import { GradingConsole } from "./GradingConsole";

// Live grading verdict, with per-check evidence and an optional post-task
// AI review once the task passes.
export function GradePanel({
  submission,
  taskId,
  graderImplemented,
  issue = null,
  onResume,
}: {
  submission: Submission | null;
  taskId: string;
  graderImplemented: boolean;
  issue?: "stalled" | "lost" | null;
  onResume?: () => void;
}) {
  if (!submission) return null;
  const running = submission.status === "queued" || submission.status === "running";
  const passed = submission.status === "passed";
  const failed = submission.status === "failed";

  const passCount = submission.checks.filter((c) => c.passed).length;

  return (
    <Panel
      className={`animate-rise ${
        passed
          ? "border-phosphor/50"
          : failed
            ? "border-signal-red/50"
            : running
              ? "border-signal-cyan/30"
              : ""
      }`}
    >
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="label mb-0">Grading result</h2>
          <p className="font-mono text-2xs text-zinc-400">
            submission #{submission.id}
            {submission.ai_generated && (
              <span className="ml-2 inline-flex align-middle">
                <MentorMark>ai attempt</MentorMark>
              </span>
            )}
          </p>
        </div>
        <Verdict status={submission.status} score={submission.score} />
      </div>

      <GradingConsole submissionId={submission.id} />

      {running && !issue && (
        <div className="flex items-center gap-3 rounded-lg border border-signal-cyan/20 bg-signal-cyan/5 px-3 py-2.5">
          <Spinner
            label={
              submission.status === "queued"
                ? "queued for the emulator…"
                : "running on the emulator, live steps above"
            }
          />
        </div>
      )}

      {running && issue && (
        <div className="space-y-2 rounded-lg border border-signal-amber/30 bg-signal-amber/[0.06] px-3 py-2.5">
          <p className="font-mono text-xs leading-relaxed text-signal-amber">
            {issue === "stalled"
              ? "Grading hasn't started — the emulator runner looks offline, so your submission is still queued. It will grade once a runner is back; you can keep this page and check Submission history later."
              : "Lost contact with the grader while checking your submission."}
          </p>
          {onResume && (
            <button className="btn-ghost btn-sm" onClick={onResume}>
              Check again
            </button>
          )}
        </div>
      )}

      {submission.evidence && (
        <p className="panel-inset mt-3 px-3 py-2 font-mono text-xs leading-relaxed text-zinc-300">
          <span className="text-phosphor-dim">$ </span>
          {submission.evidence}
        </p>
      )}

      {submission.checks.length > 0 && (
        <div className="mt-4">
          <div className="mb-2 flex items-center justify-between">
            <span className="eyebrow">checks</span>
            <span className="font-mono text-2xs text-zinc-400">
              <span className={passCount === submission.checks.length ? "text-phosphor" : "text-zinc-200"}>
                {passCount}
              </span>
              /{submission.checks.length} passed
            </span>
          </div>
          <ul className="divide-y divide-ink-500/40 overflow-hidden rounded-lg border border-ink-500/60">
            {submission.checks.map((c, i) => (
              <li
                key={i}
                className={`flex items-start gap-3 px-3 py-2 text-sm ${
                  c.passed ? "bg-phosphor/[0.03]" : "bg-signal-red/[0.04]"
                }`}
              >
                <span
                  className={`mt-0.5 grid h-4 w-4 shrink-0 place-items-center rounded-sm font-mono text-2xs font-bold ${
                    c.passed ? "bg-phosphor text-ink-900" : "bg-signal-red text-ink-900"
                  }`}
                  aria-label={c.passed ? "passed" : "failed"}
                >
                  {c.passed ? "✓" : "✕"}
                </span>
                <span className="min-w-0 text-zinc-200">
                  {c.name}
                  {c.detail && <span className="text-zinc-400">{c.detail}</span>}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {submission.evidence_bundle?.length > 0 && (
        <EvidenceBundle items={submission.evidence_bundle} />
      )}

      {(passed || failed) && <ProofDownload submissionId={submission.id} taskId={taskId} />}

      {submission.error && (
        <p className="mt-3 rounded-md border border-signal-amber/30 bg-signal-amber/5 px-3 py-2 font-mono text-xs text-signal-amber">
          {submission.error}
        </p>
      )}

      {passed && graderImplemented && <ReviewBlock taskId={taskId} />}
    </Panel>
  );
}

// The evidence bundle: the structured artifacts (baseline vs hooked logcat,
// frida trace, timeline) that show the technique actually took effect — not
// just that a flag string matched.
function EvidenceBundle({ items }: { items: EvidenceItem[] }) {
  const [open, setOpen] = useState<number | null>(0);
  const icon: Record<string, string> = {
    log: "▤",
    trace: "↯",
    timeline: "⋮",
    note: "✎",
    network: "⇄",
  };
  return (
    <div className="mt-4 overflow-hidden rounded-lg border border-signal-cyan/30">
      <div className="flex items-center justify-between border-b border-signal-cyan/20 bg-signal-cyan/[0.06] px-3 py-1.5 font-mono text-2xs uppercase text-signal-cyan">
        <span>
          <span aria-hidden>▤ </span>evidence bundle · what the technique produced
        </span>
        <span className="text-signal-cyan/70">{items.length} artifacts</span>
      </div>
      <ul>
        {items.map((it, i) => {
          const isOpen = open === i;
          return (
            <li key={i} className="border-t border-ink-500/40 first:border-t-0">
              <button
                className={`flex w-full items-center gap-2 px-3 py-2 text-left font-mono text-xs transition-colors hover:bg-ink-700/60 ${
                  isOpen ? "text-phosphor" : "text-zinc-300"
                }`}
                onClick={() => setOpen(isOpen ? null : i)}
                aria-expanded={isOpen}
              >
                <span className="w-4 text-center text-signal-cyan" aria-hidden>
                  {icon[it.kind] ?? "•"}
                </span>
                <span className="flex-1 truncate">{it.label}</span>
                <span className="text-2xs uppercase text-zinc-400">{it.kind}</span>
                <span className="w-3 text-center text-zinc-400" aria-hidden>
                  {isOpen ? "−" : "+"}
                </span>
              </button>
              {isOpen && (
                <pre className="max-h-56 overflow-auto border-t border-ink-500/40 bg-ink-950 px-3 py-2 font-mono text-[10.5px] leading-relaxed text-zinc-300">
                  {it.content}
                </pre>
              )}
            </li>
          );
        })}
      </ul>
    </div>
  );
}

// Signed, portable proof: the verdict + evidence bundle, Ed25519-signed by this
// instance, verifiable offline (infra/verify_proof.py) or at POST /proof/verify.
function ProofDownload({ submissionId, taskId }: { submissionId: number; taskId: string }) {
  const [busy, setBusy] = useState(false);
  const [keyId, setKeyId] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  async function download() {
    setBusy(true);
    setErr(null);
    try {
      const resp = await authedFetch(`/submissions/${submissionId}/proof`);
      const doc = await resp.json();
      setKeyId(doc?.signature?.key_id ?? null);
      const blob = new Blob([JSON.stringify(doc, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `masdojo-proof-${taskId}-${submissionId}.json`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Could not download the proof");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mt-4 flex flex-wrap items-center gap-3 rounded-lg border border-ink-500/60 px-3 py-2">
      <button className="btn-ghost btn-sm" onClick={download} disabled={busy}>
        {busy ? <Spinner /> : <span aria-hidden>⤓</span>}
        Download signed proof
      </button>
      <span className="font-mono text-2xs text-zinc-400">
        Ed25519-signed verdict + evidence · verify offline:{" "}
        <code className="text-zinc-300">python infra/verify_proof.py &lt;file&gt;</code>
        {keyId && <> · key {keyId}</>}
      </span>
      {err && <span className="font-mono text-2xs text-signal-red">{err}</span>}
    </div>
  );
}

// Flat verdict badge: a glyph plus text, color-coded, no rotated stamp or glow.
function Verdict({ status, score }: { status: Submission["status"]; score: number }) {
  const base =
    "inline-flex items-center gap-2 rounded-md border px-3 py-1 font-mono text-sm font-semibold uppercase tracking-wide";
  if (status === "passed")
    return (
      <span className="flex items-center gap-3">
        <span className={`${base} border-phosphor/60 bg-phosphor/10 text-phosphor`} role="status">
          <span aria-hidden>✓</span>pass
        </span>
        <span className="font-mono text-sm text-zinc-300">
          <span className="text-xl font-bold text-phosphor">{score}</span> pts
        </span>
      </span>
    );
  if (status === "failed")
    return (
      <span className={`${base} border-signal-red/60 bg-signal-red/10 text-signal-red`} role="status">
        <span aria-hidden>✕</span>fail
      </span>
    );
  if (status === "error")
    return (
      <span className={`${base} border-signal-amber/60 bg-signal-amber/10 text-signal-amber`} role="status">
        <span aria-hidden>!</span>error
      </span>
    );
  return (
    <span className="chip border-signal-cyan/50 bg-signal-cyan/10 text-signal-cyan" role="status">
      <span aria-hidden className="h-1.5 w-1.5 rounded-full bg-signal-cyan" />
      {status}
    </span>
  );
}

function ReviewBlock({ taskId }: { taskId: string }) {
  const [review, setReview] = useState("");
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState("");

  async function getReview() {
    setBusy(true);
    setNote("");
    try {
      const r = await api.mentorReview(taskId);
      setReview(r.review);
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) {
        setNote("Add your AI key in Settings to get a remediation review.");
      } else {
        setNote(e instanceof Error ? e.message : "Review failed");
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mt-4 border-t border-ink-500/50 pt-4">
      {!review && (
        <button className="btn-ghost btn-sm border-signal-violet/40 text-signal-violet hover:border-signal-violet hover:bg-signal-violet/10 hover:text-signal-violet" onClick={getReview} disabled={busy}>
          <span aria-hidden>✦</span>
          {busy ? "mentor is thinking…" : "AI remediation review"}
        </button>
      )}
      {note && <p className="mt-2 font-mono text-xs text-signal-amber">{note}</p>}
      {review && (
        <div className="rounded-lg border border-signal-violet/25 bg-signal-violet/[0.04] p-4">
          <div className="mb-2">
            <MentorMark>remediation review</MentorMark>
          </div>
          <RichText text={review} />
        </div>
      )}
    </div>
  );
}
