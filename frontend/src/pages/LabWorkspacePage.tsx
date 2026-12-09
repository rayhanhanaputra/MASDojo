import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../api/endpoints";
import type { LabMission, LabStatus, SkillMap, Submission, TaskDetail } from "../api/types";
import { Spinner, Wordmark } from "../components/ui";
import { DeviceScreen } from "../components/lab/DeviceScreen";
import { TerminalPane, type TerminalHandle } from "../components/lab/TerminalPane";
import { ProxyPanel } from "../components/lab/ProxyPanel";
import { FilesPane } from "../components/lab/FilesPane";
import { MissionPanel } from "../components/lab/MissionPanel";
import { TargetAppCard } from "../components/TargetAppCard";
import { SubmitForm } from "../components/SubmitForm";
import { GraderPane } from "../components/lab/GraderPane";
import { MentorPane } from "../components/lab/MentorPane";

type Pane = "terminal" | "proxy" | "files" | "grader" | "mentor";
const DONE = new Set(["passed", "failed", "error"]);

/** A task is its lab: mission on the left, the live device in the middle, tools on the right. */
export function LabWorkspacePage() {
  const { taskId = "" } = useParams();
  const navigate = useNavigate();
  const [task, setTask] = useState<TaskDetail | null>(null);
  const [sessionId, setSessionId] = useState<number | null>(null);
  const [status, setStatus] = useState<LabStatus | null>(null);
  const [mission, setMission] = useState<LabMission | null>(null);
  const [pane, setPane] = useState<Pane>("terminal");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [counts, setCounts] = useState({ flows: 0, pending: 0, intercept: false });
  const [submission, setSubmission] = useState<Submission | null>(null);
  const [history, setHistory] = useState<Submission[]>([]);
  const termRef = useRef<TerminalHandle | null>(null);
  const pollRef = useRef<number | null>(null);
  const [map, setMap] = useState<SkillMap | null>(null);
  const [ended, setEnded] = useState(false);

  useEffect(() => {
    api.skillMap().then(setMap).catch(() => undefined);
  }, []);

  // Open the lab: reuse this task's session if one is live, else start and prepare one.
  useEffect(() => {
    let alive = true;
    setTask(null);
    setSessionId(null);
    setSubmission(null);
    (async () => {
      try {
        const [t, s] = await Promise.all([api.getTask(taskId), api.labStartSession(taskId, false)]);
        if (!alive) return;
        setTask(t);
        setSessionId(s.id);
        api.listSubmissions(taskId).then((h) => alive && setHistory(h)).catch(() => undefined);
        const st = await api.labStatus();
        if (!alive) return;
        setStatus(st);
        if (!st.prep || st.prep.state === "error") await api.labDevice("prepare");
      } catch (e) {
        if (alive) setError(e instanceof Error ? e.message : "could not open the lab");
      }
    })();
    return () => {
      alive = false;
    };
  }, [taskId]);

  useEffect(() => {
    if (!sessionId) return;
    let alive = true;
    let t: number;
    const tick = async () => {
      try {
        const st = await api.labStatus();
        if (alive) setStatus(st);
        t = window.setTimeout(tick, st.prep?.state === "ready" ? 5000 : 800);
      } catch {
        t = window.setTimeout(tick, 4000);
      }
    };
    tick();
    return () => {
      alive = false;
      window.clearTimeout(t);
    };
  }, [sessionId]);

  useEffect(() => {
    if (!sessionId) return;
    let alive = true;
    const tick = () => api.labSteps(taskId).then((m) => alive && setMission(m)).catch(() => undefined);
    tick();
    const t = window.setInterval(tick, 2500);
    return () => {
      alive = false;
      window.clearInterval(t);
    };
  }, [sessionId, taskId]);

  useEffect(
    () => () => {
      if (pollRef.current) window.clearInterval(pollRef.current);
    },
    [],
  );

  const paste = useCallback((cmd: string) => {
    setPane("terminal");
    setTimeout(() => termRef.current?.paste(cmd), 40);
  }, []);

  async function deviceAction(a: "relaunch" | "reset") {
    setBusy(a);
    try {
      await api.labDevice(a);
    } catch (e) {
      setError(e instanceof Error ? e.message : `${a} failed`);
    } finally {
      setBusy(null);
    }
  }

  function track(s: Submission) {
    setSubmission(s);
    setPane("grader");
    if (pollRef.current) window.clearInterval(pollRef.current);
    pollRef.current = window.setInterval(async () => {
      try {
        const cur = await api.getSubmission(s.id);
        setSubmission(cur);
        if (DONE.has(cur.status)) {
          window.clearInterval(pollRef.current!);
          pollRef.current = null;
          api.listSubmissions(taskId).then(setHistory).catch(() => undefined);
        }
      } catch {
        window.clearInterval(pollRef.current!);
        pollRef.current = null;
      }
    }, 1500);
  }

  async function endLab() {
    try {
      await api.labEndSession();
    } finally {
      navigate("/");
    }
  }

  if (error && !task) {
    return (
      <div className="grid h-screen place-items-center bg-ink-950 p-6">
        <div className="max-w-md text-center">
          <p className="text-sm text-signal-red">{error}</p>
          <Link to="/" className="btn-ghost mt-4 inline-flex">
            ← skill map
          </Link>
        </div>
      </div>
    );
  }
  if (!task || !sessionId) {
    return (
      <div className="grid h-screen place-items-center bg-ink-950">
        <div className="flex flex-col items-center gap-4">
          <Wordmark size="lg" />
          <Spinner label="opening your lab…" />
        </div>
      </div>
    );
  }

  const prep = status?.prep;
  const agent = status?.agent;
  const session = status?.session;
  // No phone is free: the learner waits in line and gets one automatically when
  // it frees. Nothing to stream, so the overlay explains instead of a blank.
  const queued = session?.status === "waiting";
  const ready = prep?.state === "ready" && !queued;
  const shown = submission ?? history[0] ?? null;
  const solved = mission?.solved || history.some((h) => h.status === "passed" && !h.ai_generated);
  // Previous / next lab in story order (tasks/curriculum.yaml).
  const order = map?.modules.flatMap((m) => m.tasks) ?? [];
  const at = order.indexOf(taskId);
  const titleOf = (id: string) => map?.nodes.find((n) => n.id === id)?.title ?? id;
  const prevId = at > 0 ? order[at - 1] : null;
  const nextId = at >= 0 && at < order.length - 1 ? order[at + 1] : null;
  const health = queued
    ? { ok: false, text: `Queued${session?.queue_position ? ` ${session.queue_position}` : ""}` }
    : !agent
    ? { ok: false, text: "Device offline" }
    : !ready
      ? { ok: false, text: prep?.state === "error" ? "Launch failed" : "Starting…" }
      : { ok: true, text: "Ready" };

  return (
    <div className="relative flex h-screen flex-col overflow-hidden bg-ink-950 text-zinc-200">
      {ended && <SessionEnded onRestart={() => window.location.reload()} />}
      <header className="flex items-center gap-3 border-b border-ink-500/60 bg-ink-900 px-4 py-2">
        <Link to="/" className="text-sm text-zinc-500 hover:text-zinc-100" title="Back to the skill map">
          ←
        </Link>
        <h1 className="min-w-0 truncate text-sm font-medium text-zinc-100">{task.title}</h1>
        {solved && <span className="text-xs text-phosphor">✓ Solved</span>}
        <div className="ml-auto flex items-center gap-4">
          {at >= 0 && (
            <nav className="flex items-center gap-1 text-xs" aria-label="Labs">
              <button
                className="rounded px-2 py-1 text-zinc-500 hover:bg-ink-700 hover:text-zinc-100 disabled:opacity-30 disabled:hover:bg-transparent"
                disabled={!prevId}
                title={prevId ? `Previous: ${titleOf(prevId)}` : undefined}
                onClick={() => prevId && navigate(`/tasks/${prevId}`)}
              >
                ‹
              </button>
              <span className="tabular-nums text-zinc-500">
                {at + 1}/{order.length}
              </span>
              {!nextId && solved && (
                <Link to="/report" className="btn-primary btn-sm ml-1">
                  Engagement done: open your report →
                </Link>
              )}
              {nextId && (
                <button
                  className={solved ? "btn-primary btn-sm ml-1" : "rounded px-2 py-1 text-zinc-400 hover:bg-ink-700 hover:text-zinc-100"}
                  title={`Next: ${titleOf(nextId)}`}
                  onClick={() => navigate(`/tasks/${nextId}`)}
                >
                  {solved ? (
                    <>
                      <span className="max-w-[240px] truncate">Next lab: {titleOf(nextId)}</span>→
                    </>
                  ) : (
                    "Next ›"
                  )}
                </button>
              )}
            </nav>
          )}
          <span
            className="flex items-center gap-1.5 text-xs text-zinc-400"
            title={agent ? `${agent.serial} · proxy :${agent.proxy_port}` : "start it with: make lab-host"}
          >
            <span
              aria-hidden
              className={`h-1.5 w-1.5 rounded-full ${health.ok ? "bg-phosphor" : "animate-pulse bg-signal-amber"}`}
            />
            {health.text}
          </span>
          <Countdown expires={status?.session.expires_at} onExpired={() => setEnded(true)} />
          <TargetAppCard compact />
          <button className="btn-ghost btn-sm" onClick={endLab}>
            End lab
          </button>
        </div>
      </header>

      {error && (
        <div className="flex items-center justify-between border-b border-signal-red/30 bg-signal-red/10 px-4 py-1.5 text-xs text-signal-red">
          {error}
          <button onClick={() => setError("")} aria-label="dismiss">
            ×
          </button>
        </div>
      )}

      <div className="grid min-h-0 flex-1 grid-cols-1 overflow-y-auto lg:grid-cols-[minmax(260px,320px)_minmax(280px,360px)_minmax(0,1fr)] lg:overflow-hidden xl:grid-cols-[minmax(300px,360px)_minmax(320px,440px)_minmax(0,1fr)]">
        <aside className="h-[75vh] min-h-0 border-b border-ink-500/60 bg-ink-900/60 lg:h-auto lg:border-b-0 lg:border-r">
          <MissionPanel key={sessionId} task={task} sessionId={sessionId} mission={mission} onPaste={paste}>
            <div>
              {task.success_type === "frida_assert" ? (
                <WorkspaceSubmit
                  ext="js"
                  what="hook"
                  empty="Save your hook as a .js file in Files, then submit it here."
                  onSubmit={async (path) => track(await api.submitScriptFromLab(taskId, path))}
                />
              ) : task.success_type === "patch_assert" ? (
                <WorkspaceSubmit
                  ext="apk"
                  what="build"
                  prefer="dist/vaultbank-patched.apk"
                  empty="Build and sign your APK in the terminal, then submit it here."
                  onSubmit={async (path) => track(await api.submitApkFromLab(taskId, path))}
                />
              ) : (
                <SubmitForm task={task} onSubmit={async (payload) => track(await api.submit(taskId, payload))} />
              )}
            </div>
          </MissionPanel>
        </aside>

        <section className="relative h-[680px] min-h-0 border-b border-ink-500/60 bg-[radial-gradient(ellipse_at_top,rgba(57,255,139,0.06),transparent_60%)] px-5 py-5 lg:h-auto lg:border-b-0 lg:border-r">
          <DeviceScreen sessionId={sessionId} onAction={deviceAction} busy={busy} />
          {!ready && (
            <LaunchOverlay
              status={status}
              onRetry={() => api.labDevice("prepare")}
            />
          )}
        </section>

        <section className="flex h-[75vh] min-h-0 flex-col bg-ink-900 lg:h-auto">
          <nav className="flex items-center gap-1 border-b border-ink-500/60 px-3 py-1.5">
            <TabBtn active={pane === "terminal"} onClick={() => setPane("terminal")}>
              Terminal
            </TabBtn>
            <TabBtn active={pane === "proxy"} onClick={() => setPane("proxy")}>
              Proxy
              {counts.flows > 0 && <span className="ml-1.5 text-zinc-500">{counts.flows}</span>}
              {counts.intercept && <span className="ml-1.5 h-1.5 w-1.5 rounded-full bg-signal-amber" title="intercept on" />}
              {counts.pending > 0 && (
                <span className="ml-1.5 rounded bg-signal-amber/20 px-1 text-signal-amber">{counts.pending} held</span>
              )}
            </TabBtn>
            <TabBtn active={pane === "files"} onClick={() => setPane("files")}>
              Files
            </TabBtn>
            <TabBtn active={pane === "grader"} onClick={() => setPane("grader")}>
              Grader
              {shown && (
                <span
                  className={`ml-1.5 h-1.5 w-1.5 rounded-full ${
                    shown.status === "passed" ? "bg-phosphor" : shown.status === "failed" ? "bg-signal-red" : shown.status === "error" ? "bg-signal-amber" : "animate-pulse bg-signal-cyan"
                  }`}
                />
              )}
            </TabBtn>
            <TabBtn active={pane === "mentor"} onClick={() => setPane("mentor")}>
              <span aria-hidden className="mr-1 text-signal-violet">✦</span>
              Mentor
            </TabBtn>
          </nav>
          <div className="min-h-0 flex-1">
            <TerminalPane ref={termRef} sessionId={sessionId} visible={pane === "terminal"} />
            <ProxyPanel visible={pane === "proxy"} onCounts={setCounts} />
            <FilesPane visible={pane === "files"} onPaste={paste} />
            {pane === "grader" && (
              <GraderPane current={shown} history={history} onSelect={setSubmission} taskId={taskId} />
            )}
            <MentorPane key={taskId} taskId={taskId} solved={solved} visible={pane === "mentor"} />
          </div>
        </section>
      </div>
    </div>
  );
}

function TabBtn({ active, onClick, children }: { active: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button
      onClick={onClick}
      className={`flex items-center rounded-md px-3 py-1 text-xs transition-colors ${
        active ? "bg-ink-700 text-zinc-50" : "text-zinc-500 hover:text-zinc-300"
      }`}
    >
      {children}
    </button>
  );
}

function Countdown({ expires, onExpired }: { expires?: string; onExpired: () => void }) {
  const [now, setNow] = useState(Date.now());
  const [until, setUntil] = useState<string | undefined>(expires);
  const [busy, setBusy] = useState(false);
  useEffect(() => setUntil(expires), [expires]);
  useEffect(() => {
    const t = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(t);
  }, []);
  const left = until ? Math.max(0, new Date(until).getTime() - now) : null;
  useEffect(() => {
    if (left === 0) onExpired();
  }, [left === 0]); // eslint-disable-line react-hooks/exhaustive-deps
  if (left === null) return null;
  const m = Math.floor(left / 60000);
  const s = Math.floor((left % 60000) / 1000);
  const low = left < 10 * 60000;
  return (
    <span className="flex items-center gap-2">
      <span
        className={`font-mono text-xs tabular-nums ${low ? "text-signal-amber" : "text-zinc-500"}`}
        title="lab session time left"
      >
        {m}:{s.toString().padStart(2, "0")}
      </span>
      {low && left > 0 && (
        <button
          className="text-xs text-signal-amber hover:underline disabled:opacity-50"
          disabled={busy}
          onClick={async () => {
            setBusy(true);
            try {
              setUntil((await api.labExtendSession()).expires_at);
            } finally {
              setBusy(false);
            }
          }}
        >
          Extend
        </button>
      )}
    </span>
  );
}

function SessionEnded({ onRestart }: { onRestart: () => void }) {
  return (
    <div className="absolute inset-0 z-30 grid place-items-center bg-ink-950/95 p-6">
      <div className="max-w-sm text-center">
        <h2 className="text-lg font-medium text-zinc-50">Lab session ended</h2>
        <p className="mt-2 text-sm text-zinc-400">
          The time ran out and the device was released. Your files are still in your workspace; the lab starts again
          from a fresh device.
        </p>
        <div className="mt-5 flex justify-center gap-3">
          <Link to="/" className="btn-ghost btn-sm">
            Skill map
          </Link>
          <button className="btn-primary btn-sm" onClick={onRestart}>
            Start again
          </button>
        </div>
      </div>
    </div>
  );
}

function LaunchOverlay({ status, onRetry }: { status: LabStatus | null; onRetry: () => void }) {
  const agent = status?.agent;
  const prep = status?.prep;
  return (
    <div className="absolute inset-0 z-20 grid place-items-center bg-ink-950/95 p-5">
      <div className="w-full max-w-[260px]">
        <p className="mb-3 text-sm text-zinc-300">Starting the lab</p>
        {status?.session?.status === "waiting" ? (
          <div className="rounded-lg border border-signal-amber/40 bg-signal-amber/5 p-3 text-xs text-zinc-300">
            <p className="font-medium text-signal-amber">Every device is in use</p>
            <p className="mt-1 text-zinc-400">
              {status.session.queue_position
                ? `You are number ${status.session.queue_position} in line.`
                : "You are in line."}{" "}
              This lab starts by itself as soon as one frees up, and your place is kept while this page is open.
            </p>
          </div>
        ) : !agent ? (
          <div className="rounded-lg border border-signal-amber/40 bg-signal-amber/5 p-3 text-xs text-zinc-300">
            <p className="font-medium text-signal-amber">The device agent is not running</p>
            <p className="mt-1 text-zinc-400">On the machine with the emulator:</p>
            <pre className="mt-2 rounded bg-ink-950 px-2 py-1.5 font-mono text-2xs text-zinc-200">make avd-up{"\n"}make lab-host</pre>
          </div>
        ) : (
          <ol className="space-y-2.5">
            {(prep?.stages?.length ? prep.stages : [{ key: "q", label: "Starting…", state: "running", detail: "" }]).map((s) => (
              <li key={s.key} className="flex items-start gap-2.5">
                <span className="mt-0.5 grid h-4 w-4 shrink-0 place-items-center">
                  {s.state === "done" ? (
                    <span className="text-xs text-phosphor">✓</span>
                  ) : s.state === "running" ? (
                    <span className="h-3 w-3 animate-spin rounded-full border-2 border-ink-400 border-t-phosphor" />
                  ) : s.state === "error" ? (
                    <span className="text-xs text-signal-red">✕</span>
                  ) : (
                    <span className="h-1.5 w-1.5 rounded-full bg-ink-400" />
                  )}
                </span>
                <span className="min-w-0">
                  <span className={`block text-xs ${s.state === "todo" ? "text-zinc-500" : "text-zinc-200"}`}>{s.label}</span>
                  {s.state === "error" && s.detail && (
                    <span className="block font-mono text-2xs text-signal-red">{s.detail}</span>
                  )}
                </span>
              </li>
            ))}
          </ol>
        )}
        {prep?.state === "error" && (
          <button className="btn-primary btn-sm mt-4 w-full justify-center" onClick={onRetry}>
            Retry
          </button>
        )}
      </div>
    </div>
  );
}

/** Submit a file the learner made in the lab (their hook, their build): the
 * grader reads it from the workspace, nothing is pasted. */
function WorkspaceSubmit({
  ext,
  what,
  prefer,
  empty,
  onSubmit,
}: {
  ext: string;
  what: string;
  prefer?: string;
  empty: string;
  onSubmit: (path: string) => Promise<void>;
}) {
  const [files, setFiles] = useState<string[] | null>(null);
  const [path, setPath] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  const refresh = useCallback(async () => {
    try {
      const r = await api.labFindFiles(ext);
      const list = r.files.map((f) => f.path);
      setFiles(list);
      setPath((cur) => (cur && list.includes(cur) ? cur : prefer && list.includes(prefer) ? prefer : list[0] ?? ""));
    } catch {
      setFiles([]);
    }
  }, [ext, prefer]);

  useEffect(() => {
    refresh();
    const t = window.setInterval(refresh, 5000);
    return () => window.clearInterval(t);
  }, [refresh]);

  if (files === null) return <div className="h-10" />;
  if (!files.length) return <p className="py-2 text-center text-xs text-zinc-500">{empty}</p>;
  return (
    <div className="space-y-1.5">
      <div className="flex gap-2">
        <select
          aria-label={`your ${what}`}
          className="input h-10 min-w-0 flex-1 py-0 font-mono text-xs"
          value={path}
          onChange={(e) => setPath(e.target.value)}
        >
          {files.map((f) => (
            <option key={f} value={f}>
              {f}
            </option>
          ))}
        </select>
        <button
          className="btn-primary h-10 shrink-0"
          disabled={busy || !path}
          onClick={async () => {
            setBusy(true);
            setErr("");
            try {
              await onSubmit(path);
            } catch (e) {
              setErr(e instanceof Error ? e.message : "failed");
            } finally {
              setBusy(false);
            }
          }}
        >
          {busy ? "Submitting…" : "Submit"}
        </button>
      </div>
      {err && <p className="text-xs text-signal-red">{err}</p>}
    </div>
  );
}
