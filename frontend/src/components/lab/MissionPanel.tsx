import { useEffect, useMemo, useState } from "react";
import type { LabMission, LabStep, TaskDetail } from "../../api/types";
import { RichText } from "../ui";
import { StuckHelp } from "./StuckHelp";

export type Tool = "device" | "terminal" | "proxy" | "files";

const TOOL_LABEL: Record<Tool, string> = {
  device: "device",
  terminal: "terminal",
  proxy: "proxy",
  files: "files",
};

/** The step-by-step mission: what to do next, verified live where possible. */
export function MissionPanel({
  task,
  sessionId,
  mission,
  onPaste,
  onTool,
  children,
}: {
  task: TaskDetail;
  sessionId: number;
  mission: LabMission | null;
  onPaste: (cmd: string) => void;
  onTool: (t: Tool) => void;
  children?: React.ReactNode; // the submit box
}) {
  // Per lab session: a new session (e.g. a fresh demo) starts with nothing ticked.
  const storeKey = `masdojo.lab.${task.id}.${sessionId}.manual`;
  const [manual, setManual] = useState<Set<number>>(() => {
    try {
      return new Set(JSON.parse(localStorage.getItem(storeKey) || "[]"));
    } catch {
      return new Set();
    }
  });
  const [open, setOpen] = useState<number | null>(null);
  // Commands are help, not the instructions: hidden until the learner asks.
  const shownKey = `masdojo.lab.${task.id}.${sessionId}.shown`;
  const [shown, setShown] = useState<Set<number>>(() => {
    try {
      return new Set(JSON.parse(localStorage.getItem(shownKey) || "[]"));
    } catch {
      return new Set();
    }
  });
  useEffect(() => {
    localStorage.setItem(shownKey, JSON.stringify([...shown]));
  }, [shown, shownKey]);

  useEffect(() => {
    localStorage.setItem(storeKey, JSON.stringify([...manual]));
  }, [manual, storeKey]);

  const steps = mission?.steps ?? [];
  const done = useMemo(() => steps.map((s, i) => s.done || (!s.auto && manual.has(i))), [steps, manual]);
  const current = done.findIndex((d) => !d);
  const count = done.filter(Boolean).length;
  const expanded = open ?? (current === -1 ? null : current);
  // A step just got ticked: follow the learner to the next one.
  useEffect(() => setOpen(null), [current]);

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="px-4 pb-2 pt-4">
        <div className="flex items-center justify-between text-xs">
          <span className="font-medium text-zinc-300">Steps</span>
          {steps.length > 0 && (
            <span className="tabular-nums text-zinc-500">
              {count}/{steps.length}
            </span>
          )}
        </div>
        {steps.length > 0 && (
          <div className="mt-2 h-0.5 overflow-hidden rounded-full bg-ink-600">
            <div className="h-full bg-phosphor transition-all duration-500" style={{ width: `${(count / steps.length) * 100}%` }} />
          </div>
        )}
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto px-2 py-2">
        <Briefing chapter={mission?.chapter ?? null} text={mission?.briefing || task.objective} />

        <ol className="space-y-0.5">
          {steps.map((s, i) => (
            <StepCard
              key={i}
              n={i + 1}
              step={s}
              done={done[i]}
              current={i === current}
              expanded={expanded === i}
              onToggle={() => setOpen(expanded === i ? -1 : i)}
              onManual={(v) =>
                setManual((m) => {
                  const n = new Set(m);
                  if (v) n.add(i);
                  else n.delete(i);
                  return n;
                })
              }
              onPaste={onPaste}
              onTool={onTool}
              cmdShown={shown.has(i)}
              onShowCmd={() => setShown((x) => new Set(x).add(i))}
            />
          ))}
        </ol>

        {steps.length > 0 && task.hint_count > 0 && (
          <StuckHelp key={task.id} taskId={task.id} used={task.hint_tier_used ?? 0} available={task.hint_count} />
        )}
      </div>

      {/* Submit stays in reach, whatever step you're on. */}
      {children && <div className="shrink-0 border-t border-ink-500/60 bg-ink-900 p-3">{children}</div>}
    </div>
  );
}

function StepCard({
  n,
  step,
  done,
  current,
  expanded,
  onToggle,
  onManual,
  onPaste,
  onTool,
  cmdShown,
  onShowCmd,
}: {
  n: number;
  step: LabStep;
  done: boolean;
  current: boolean;
  expanded: boolean;
  onToggle: () => void;
  onManual: (v: boolean) => void;
  onPaste: (cmd: string) => void;
  onTool: (t: Tool) => void;
  cmdShown: boolean;
  onShowCmd: () => void;
}) {
  const [copied, setCopied] = useState(false);
  return (
    <li className={`rounded-lg ${current ? "bg-ink-800/70" : ""}`}>
      <div className="flex items-start gap-3 px-2 py-2">
        <button
          aria-label={step.auto ? "checked automatically" : done ? "mark as not done" : "mark as done"}
          disabled={step.auto}
          onClick={() => onManual(!done)}
          className={`mt-0.5 grid h-5 w-5 shrink-0 place-items-center rounded-full border text-[10px] ${
            done
              ? "border-phosphor bg-phosphor text-ink-950"
              : current
                ? "border-phosphor text-phosphor"
                : "border-ink-300 text-zinc-500"
          } ${step.auto ? "cursor-default" : "hover:border-phosphor"}`}
        >
          {done ? "✓" : n}
        </button>
        <button className="flex-1 text-left" onClick={onToggle}>
          <span className={`text-sm ${done && !current ? "text-zinc-500" : "text-zinc-100"}`}>{step.title}</span>
        </button>
      </div>
      {expanded && (
        <div className="space-y-2.5 pb-3 pl-10 pr-2">
          {step.body && <RichText text={step.body} className="text-[13px] text-zinc-400" />}
          {step.cmd && !cmdShown && (
            <button
              type="button"
              className="inline-flex items-center gap-1.5 rounded-md border border-ink-400 px-2.5 py-1 text-xs text-zinc-300 transition-colors hover:border-phosphor/60 hover:text-phosphor"
              onClick={onShowCmd}
            >
              <span aria-hidden>›_</span> Show the command
            </button>
          )}
          {step.cmd && cmdShown && (
            <div className="group relative rounded-md bg-ink-950 ring-1 ring-ink-500/70">
              <pre className="whitespace-pre-wrap break-all px-3 py-2 pr-24 font-mono text-xs text-zinc-200">{step.cmd}</pre>
              <div className="absolute right-1.5 top-1.5 flex gap-1 text-xs">
                <button className="rounded px-2 py-0.5 text-phosphor hover:bg-phosphor/10" onClick={() => onPaste(step.cmd!)}>
                  Run
                </button>
                <button
                  className="rounded px-2 py-0.5 text-zinc-500 hover:text-zinc-200"
                  onClick={() => {
                    navigator.clipboard?.writeText(step.cmd!);
                    setCopied(true);
                    setTimeout(() => setCopied(false), 1200);
                  }}
                >
                  {copied ? "Copied" : "Copy"}
                </button>
              </div>
            </div>
          )}
          {step.tool && step.tool !== "device" && (
            <button className="text-xs text-signal-cyan hover:underline" onClick={() => onTool(step.tool!)}>
              Open {TOOL_LABEL[step.tool]}
            </button>
          )}
        </div>
      )}
    </li>
  );
}

function Briefing({ chapter, text }: { chapter: LabMission["chapter"]; text: string }) {
  const [open, setOpen] = useState(false);
  if (!chapter?.beat) {
    const long = text.length > 220;
    return (
      <div className="mb-4 px-2">
        <div className={long && !open ? "line-clamp-3" : ""}>
          <RichText text={text} className="text-[13px] text-zinc-400" />
        </div>
        {long && (
          <button className="mt-1 text-xs text-zinc-500 hover:text-zinc-200" onClick={() => setOpen((v) => !v)}>
            {open ? "Show less" : "Show more"}
          </button>
        )}
      </div>
    );
  }
  return (
    <div className="mb-4 px-2">
      <p className="text-xs text-phosphor/80">
        Phase {chapter.number} · {chapter.name}
      </p>
      <p className="mt-1.5 text-[13px] leading-relaxed text-zinc-200">{chapter.beat}</p>
      <button className="mt-2 text-xs text-zinc-500 hover:text-zinc-200" onClick={() => setOpen((v) => !v)}>
        {open ? "Hide the brief" : "Read the brief"}
      </button>
      {open && <RichText text={text} className="mt-2 text-[13px] text-zinc-400" />}
    </div>
  );
}
