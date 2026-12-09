import { useEffect, useRef, useState } from "react";
import { api } from "../../api/endpoints";
import { ApiError } from "../../api/client";
import type { MentorCard, MentorTool, Submission } from "../../api/types";
import { MentorMark, RichText, Spinner } from "../ui";

const NO_KEY = "No AI key set. Add yours in Settings, or ask an admin to set the instance fallback.";
const DONE = new Set(["passed", "failed", "error"]);
const STALL_MS = 90_000;

interface Msg {
  role: "user" | "assistant";
  content: string;
  card?: MentorCard | null;
  readTerminal?: boolean;
  action?: MentorTool;
}

const PRESETS: { tool: MentorTool; label: string; blurb: string; needsPass?: boolean }[] = [
  { tool: "hint", label: "AI hint", blurb: "the next nudge, adapted to what you typed" },
  { tool: "explain", label: "Explain this", blurb: "paste code or an error in the box first" },
  { tool: "ai_attempt", label: "Let the AI try", blurb: "the grader judges its answer" },
  { tool: "review", label: "Remediation review", blurb: "how to fix it", needsPass: true },
];
const LABEL: Record<MentorTool, string> = {
  hint: "AI hint",
  explain: "Explain this",
  ai_attempt: "Let the AI try",
  review: "Remediation review",
};

/** What the model sees of an earlier turn: its text plus a short summary of any card it produced. */
function asHistory(m: Msg): { role: "user" | "assistant"; content: string } {
  if (m.role === "user") return { role: "user", content: m.action ? `[${LABEL[m.action]}] ${m.content}`.trim() : m.content };
  const c = m.card;
  const card = !c
    ? ""
    : c.type === "ai_attempt"
      ? `[ran ai_attempt: proposed "${c.candidate ?? ""}", sent to the grader]`
      : `[${c.type}${c.tier ? ` tier ${c.tier}` : ""}]\n${c.content}`;
  return { role: "assistant", content: [m.content, card].filter(Boolean).join("\n").slice(0, 16000) || "(no reply)" };
}

/** The AI mentor as a chat. Preset cards run an action directly; free text lets the mentor pick one. */
export function MentorPane({ taskId, solved, visible }: { taskId: string; solved: boolean; visible: boolean }) {
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const end = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" });
  }, [msgs, busy]);

  async function send(action?: MentorTool) {
    const text = input.trim();
    if (busy || (!action && !text)) return;
    if (action === "explain" && !text) {
      setErr("Paste the code or error into the box, then press Explain this.");
      return;
    }
    setErr("");
    const mine: Msg = { role: "user", content: text, action };
    const next = [...msgs, mine];
    setMsgs(next);
    setInput("");
    setBusy(true);
    try {
      const history = next.map(asHistory);
      const r = action
        ? await api.mentorChat(taskId, history, {
            tool: action,
            args: action === "explain" ? { snippet: text } : action === "hint" && text ? { attempt: text } : {},
          })
        : await api.mentorChat(taskId, history);
      setMsgs((m) => [...m, { role: "assistant", content: r.reply, card: r.card, readTerminal: r.read_terminal }]);
    } catch (e) {
      setMsgs(msgs);
      setInput(text);
      setErr(e instanceof ApiError && e.status === 409 ? NO_KEY : e instanceof Error ? e.message : "Mentor unavailable");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className={`${visible ? "flex" : "hidden"} h-full min-h-0 flex-col`}>
      <div className="min-h-0 flex-1 space-y-4 overflow-y-auto p-4">
        {msgs.length === 0 && (
          <div className="pb-2">
            <div className="flex items-center gap-2">
              <MentorMark />
              <span className="text-xs text-zinc-400">Ask anything about this lab, or start from a card.</span>
            </div>
            <p className="mt-1.5 text-[11px] leading-relaxed text-zinc-500">
              The mentor can give hints, explain code, read your terminal, let the AI attempt the task, and review
              your fix. It never sees the answer key.
            </p>
          </div>
        )}
        {msgs.map((m, i) => (m.role === "user" ? <UserBubble key={i} m={m} /> : <MentorBubble key={i} m={m} />))}
        {busy && (
          <div className="pl-1">
            <Spinner label="thinking…" />
          </div>
        )}
        <div ref={end} />
      </div>

      <div className="border-t border-ink-500/60 p-3">
        <div className="mb-2 grid grid-cols-2 gap-1.5 xl:grid-cols-4">
          {PRESETS.map((p) => {
            const locked = p.needsPass && !solved;
            return (
              <button
                key={p.tool}
                onClick={() => send(p.tool)}
                disabled={busy || locked}
                title={locked ? "Unlocks after you pass this task" : p.blurb}
                className="rounded-md border border-signal-violet/25 bg-signal-violet/[0.04] px-2.5 py-1.5 text-left transition-colors hover:border-signal-violet/60 hover:bg-signal-violet/10 disabled:opacity-40 disabled:hover:border-signal-violet/25 disabled:hover:bg-signal-violet/[0.04]"
              >
                <span className="block text-xs text-signal-violet">
                  <span aria-hidden>✦ </span>
                  {p.label}
                </span>
                <span className="block truncate text-[10px] text-zinc-500">{locked ? "after you pass" : p.blurb}</span>
              </button>
            );
          })}
        </div>
        {err && <p className="mb-2 font-mono text-xs text-signal-amber">{err}</p>}
        <form
          className="flex items-end gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            send();
          }}
        >
          <textarea
            className="input max-h-40 min-h-[40px] flex-1 resize-y font-mono text-xs"
            placeholder="Ask the mentor, or paste code/errors…"
            value={input}
            rows={2}
            spellCheck={false}
            maxLength={12000}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                send();
              }
            }}
            aria-label="message the mentor"
          />
          <button type="submit" className="btn-primary btn-sm" disabled={busy || !input.trim()}>
            Send
          </button>
        </form>
      </div>
    </div>
  );
}

function UserBubble({ m }: { m: Msg }) {
  return (
    <div className="flex justify-end">
      <div className="max-w-[85%] rounded-lg bg-ink-700 px-3 py-2 text-xs text-zinc-100">
        {m.action && <div className="mb-1 text-[10px] uppercase tracking-wide text-signal-violet">✦ {LABEL[m.action]}</div>}
        {m.content && <pre className="whitespace-pre-wrap break-words font-mono">{m.content}</pre>}
      </div>
    </div>
  );
}

function MentorBubble({ m }: { m: Msg }) {
  return (
    <div className="max-w-[92%] space-y-2">
      {m.readTerminal && <div className="font-mono text-[10px] text-zinc-500">▸ read your terminal</div>}
      {m.content && (
        <div className="text-xs leading-relaxed text-zinc-200">
          <RichText text={m.content} />
        </div>
      )}
      {m.card && <CardView card={m.card} />}
    </div>
  );
}

function CardView({ card }: { card: MentorCard }) {
  if (card.type === "ai_attempt") return <AttemptCard card={card} />;
  if (card.type === "notice") return <p className="font-mono text-xs text-signal-amber">{card.content}</p>;
  const title =
    card.type === "hint" ? `mentor · tier ${card.tier ?? "?"}` : card.type === "review" ? "remediation review" : "explain";
  return (
    <div
      className={`animate-rise rounded-lg border px-3 py-2.5 ${
        card.is_solution ? "border-signal-amber/40 bg-signal-amber/5" : "border-signal-violet/30 bg-signal-violet/[0.04]"
      }`}
    >
      <div className="mb-1.5 flex items-center gap-2">
        <MentorMark>{title}</MentorMark>
        {card.is_solution && <span className="chip-flag">solution</span>}
      </div>
      <RichText text={card.content} />
    </div>
  );
}

/** The AI's proposed answer next to the real grader's verdict, polled until it lands. */
function AttemptCard({ card }: { card: MentorCard }) {
  const [sub, setSub] = useState<Submission | null>(null);
  const [stalled, setStalled] = useState("");

  useEffect(() => {
    if (!card.submission_id) return;
    let alive = true;
    const started = Date.now();
    let t: number;
    const tick = async () => {
      try {
        const s = await api.getSubmission(card.submission_id!);
        if (!alive) return;
        setSub(s);
        if (DONE.has(s.status)) return;
        if (Date.now() - started > STALL_MS) {
          setStalled("Grading hasn't started. The runner may be offline (Admin → System).");
          return;
        }
      } catch {
        if (alive) setStalled("Lost contact with the grader while checking the AI's answer.");
        return;
      }
      t = window.setTimeout(tick, 1500);
    };
    tick();
    return () => {
      alive = false;
      window.clearTimeout(t);
    };
  }, [card.submission_id]);

  const verdict = sub && DONE.has(sub.status) ? sub.status : null;
  return (
    <div className="animate-rise space-y-2">
      <div className="overflow-hidden rounded-lg border border-ink-500/60">
        <div className="flex items-center justify-between border-b border-ink-500/60 bg-signal-violet/[0.06] px-3 py-1.5 font-mono text-2xs uppercase">
          <span className="text-signal-violet">✦ AI proposed</span>
          <span className="text-zinc-500">{card.field}</span>
        </div>
        <pre className="max-h-32 overflow-auto whitespace-pre-wrap break-all bg-ink-950 px-3 py-2 font-mono text-xs text-zinc-200">
          {card.candidate}
        </pre>
        <div
          className={`flex items-center justify-between gap-2 border-t px-3 py-2 ${
            verdict === "passed"
              ? "border-phosphor/40 bg-phosphor/[0.06]"
              : verdict === "failed"
                ? "border-signal-red/40 bg-signal-red/[0.06]"
                : verdict === "error"
                  ? "border-signal-amber/40 bg-signal-amber/[0.06]"
                  : "border-ink-500/60 bg-ink-800"
          }`}
        >
          <span className="font-mono text-2xs uppercase text-zinc-400">grader verdict</span>
          {!verdict && !stalled && <Spinner label="grading…" />}
          {verdict === "passed" && <span className="font-mono text-xs font-bold text-phosphor">✓ AI was right, verified</span>}
          {verdict === "failed" && (
            <span className="font-mono text-xs font-bold text-signal-red">✕ AI was wrong, don't trust it unverified</span>
          )}
          {verdict === "error" && <span className="font-mono text-xs font-bold text-signal-amber">! grader error</span>}
        </div>
      </div>
      {stalled && <p className="font-mono text-xs text-signal-amber">{stalled}</p>}
      {verdict && sub?.evidence && (
        <p className="panel-inset px-3 py-2 font-mono text-xs leading-relaxed text-zinc-300">
          <span className="text-phosphor-dim">$ </span>
          {sub.evidence}
        </p>
      )}
      <p className="text-[11px] leading-relaxed text-zinc-500">{card.content}</p>
    </div>
  );
}
