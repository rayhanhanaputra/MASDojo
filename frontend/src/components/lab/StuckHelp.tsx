import { useEffect, useState } from "react";
import { api } from "../../api/endpoints";
import { RichText } from "../ui";

// Points a lab's score loses at each hint level (runner/results.py).
const COST = [10, 20, 35];

/** Tiered nudges for a learner who is stuck: one at a time, each costs points. */
export function StuckHelp({ taskId, used, available }: { taskId: string; used: number; available: number }) {
  const [hints, setHints] = useState<string[]>([]);
  // Hints already revealed come back without asking (and without a charge).
  useEffect(() => {
    if (!used) return;
    let alive = true;
    api
      .revealedHints(taskId)
      .then((hs) => alive && setHints(hs.map((h) => h.content)))
      .catch(() => undefined);
    return () => {
      alive = false;
    };
  }, [taskId, used]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [asking, setAsking] = useState(false);
  const next = hints.length + 1;

  async function reveal() {
    setBusy(true);
    setError("");
    try {
      const h = await api.revealHint(taskId, next);
      setHints((x) => [...x, h.content]);
      setAsking(false);
    } catch (e) {
      setError(e instanceof Error ? e.message : "no hint available");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mx-2 mt-4 rounded-lg border border-white/[0.06] px-3 py-2.5">
      {hints.map((h, i) => (
        <div key={i} className="mb-3 border-l-2 border-signal-amber/60 pl-3">
          <p className="mb-1 text-[11px] text-signal-amber">Hint {i + 1}</p>
          <RichText text={h} className="text-[13px] text-zinc-300" />
        </div>
      ))}
      {next <= Math.min(3, available) &&
        (asking ? (
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span className="text-zinc-400">
              {hints.length ? "A bigger hint" : "A nudge"} costs {COST[next - 1] - (COST[next - 2] ?? 0)} points off this lab.
            </span>
            <button className="text-signal-amber hover:underline disabled:opacity-50" disabled={busy} onClick={reveal}>
              {busy ? "…" : "Show it"}
            </button>
            <button className="text-zinc-500 hover:text-zinc-200" onClick={() => setAsking(false)}>
              Not yet
            </button>
          </div>
        ) : (
          <button className="text-xs text-zinc-500 hover:text-zinc-200" onClick={() => setAsking(true)}>
            {hints.length ? "Still stuck? Another hint" : "Stuck? Get a nudge"}
          </button>
        ))}
      {error && <p className="mt-1 text-xs text-signal-red">{error}</p>}
    </div>
  );
}
