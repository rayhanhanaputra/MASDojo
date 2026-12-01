import { useEffect, useState } from "react";
import { api } from "../api/endpoints";
import { useAuth } from "../auth/AuthContext";
import type { InstanceConfig, LabSessionAdminView, Role, SystemCheckItem, UserAdminView } from "../api/types";
import { ErrorText, Modal, PageHeader, Skeleton } from "../components/ui";
import { StatsModal } from "../components/StatsModal";
import { Block, Field, Footer, Notice, Row, Section, Toggle } from "../components/settings";

const ROLES: Role[] = ["learner", "instructor", "admin"];
type Tab = "overview" | "users" | "instance";
const TABS: { id: Tab; label: string }[] = [
  { id: "overview", label: "Overview" },
  { id: "users", label: "Users" },
  { id: "instance", label: "Instance" },
];

const STATUS_STYLE: Record<SystemCheckItem["status"], { dot: string; text: string; label: string }> = {
  ok: { dot: "bg-phosphor", text: "text-phosphor", label: "OK" },
  warn: { dot: "bg-signal-amber", text: "text-signal-amber", label: "Warning" },
  down: { dot: "bg-signal-red", text: "text-signal-red", label: "Down" },
  disabled: { dot: "bg-zinc-600", text: "text-zinc-500", label: "Off" },
};

function componentName(c: string): string {
  const words = c.split("_").map((w) => (w === "ai" ? "AI" : w));
  const s = words.join(" ");
  return s.charAt(0).toUpperCase() + s.slice(1);
}

function usePolled<T>(fn: () => Promise<T>, ms: number) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  const load = () =>
    fn()
      .then((d) => {
        setData(d);
        setError("");
      })
      .catch((e) => setError(e.message));
  useEffect(() => {
    load();
    const t = window.setInterval(load, ms);
    return () => window.clearInterval(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  return { data, error, load };
}

// ── overview ────────────────────────────────────────────────────────────────

function Overview() {
  const health = usePolled(api.adminSystemCheck, 10000);
  const sessions = usePolled(api.adminLabSessions, 10000);
  const checks = health.data;
  const bad = checks?.filter((c) => c.status === "down" || c.status === "warn").length ?? 0;

  return (
    <div className="space-y-10">
      <Section
        title="System health"
        description={
          checks ? (
            bad ? (
              <span className="text-signal-amber">{bad === 1 ? "1 component needs" : `${bad} components need`} attention.</span>
            ) : (
              "Everything is running."
            )
          ) : (
            "Checking…"
          )
        }
      >
        {health.error && (
          <Block>
            <ErrorText>{health.error}</ErrorText>
          </Block>
        )}
        {!checks ? (
          <Block>
            <Skeleton className="h-24 w-full" />
          </Block>
        ) : (
          <div className="grid divide-white/[0.06] sm:grid-cols-2 sm:divide-x [&>*:nth-child(n+3)]:border-t [&>*:nth-child(n+3)]:border-white/[0.06] max-sm:divide-y">
            {checks.map((c) => {
              const s = STATUS_STYLE[c.status];
              return (
                <div key={c.component} className="flex items-start gap-3 px-5 py-3.5">
                  <span aria-hidden className={`mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full ${s.dot}`} />
                  <div className="min-w-0">
                    <p className="flex items-baseline gap-2 text-sm text-zinc-100">
                      {componentName(c.component)}
                      <span className={`text-xs normal-case ${s.text}`}>{s.label}</span>
                    </p>
                    <p className="truncate font-mono text-xs text-zinc-500" title={c.detail}>
                      {c.detail}
                    </p>
                    {c.hint && c.status !== "ok" && <p className="mt-1 text-xs text-zinc-400">{c.hint}</p>}
                  </div>
                </div>
              );
            })}
          </div>
        )}
        <Footer status={<span className="text-zinc-600">Refreshes every 10 s</span>}>
          <button className="btn-ghost btn-sm" onClick={health.load}>
            Refresh
          </button>
        </Footer>
      </Section>

      <Section title="Lab sessions" description="Labs open right now, one per learner.">
        {sessions.error && (
          <Block>
            <ErrorText>{sessions.error}</ErrorText>
          </Block>
        )}
        {!sessions.data ? (
          <Block>
            <Skeleton className="h-10 w-full" />
          </Block>
        ) : sessions.data.length === 0 ? (
          <Block className="text-sm text-zinc-500">No open labs.</Block>
        ) : (
          <table className="w-full text-sm">
            <thead className="text-left text-xs text-zinc-500">
              <tr>
                <th className="px-5 py-2.5 font-normal">Learner</th>
                <th className="px-5 py-2.5 font-normal">Lab</th>
                <th className="px-5 py-2.5 font-normal">Device</th>
                <th className="px-5 py-2.5 text-right font-normal">Ends</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.06]">
              {sessions.data.map((s: LabSessionAdminView) => (
                <tr key={s.id}>
                  <td className="px-5 py-2.5 text-zinc-200">{s.user_email}</td>
                  <td className="px-5 py-2.5 font-mono text-xs text-zinc-400">{s.task_id}</td>
                  <td className="px-5 py-2.5 font-mono text-xs text-phosphor">{s.device_serial ?? "none"}</td>
                  <td className="px-5 py-2.5 text-right tabular-nums text-xs text-zinc-500">
                    {new Date(s.expires_at).toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" })}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Section>
    </div>
  );
}

// ── users ───────────────────────────────────────────────────────────────────

function Users() {
  const { user: me } = useAuth();
  const [users, setUsers] = useState<UserAdminView[] | null>(null);
  const [error, setError] = useState("");
  const [busyId, setBusyId] = useState<number | null>(null);
  const [statsUserId, setStatsUserId] = useState<number | null>(null);
  const [query, setQuery] = useState("");

  const load = () => api.adminListUsers().then(setUsers).catch((e) => setError(e.message));
  useEffect(() => {
    load();
  }, []);

  async function run(id: number, fn: () => Promise<unknown>) {
    setError("");
    setBusyId(id);
    try {
      await fn();
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Action failed");
    } finally {
      setBusyId(null);
    }
  }

  const q = query.trim().toLowerCase();
  const shown = users?.filter((u) => !q || u.email.toLowerCase().includes(q) || u.display_name.toLowerCase().includes(q));

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <input className="input max-w-xs" placeholder="Search name or email" value={query} onChange={(e) => setQuery(e.target.value)} />
        <p className="text-xs text-zinc-500">
          {users ? `${users.length} account${users.length === 1 ? "" : "s"}` : ""} · your own role and the last admin are protected
        </p>
      </div>
      {error && <ErrorText>{error}</ErrorText>}
      <div className="overflow-x-auto rounded-xl border border-white/[0.07] bg-ink-900">
        {!shown ? (
          <div className="space-y-2 p-5">
            <Skeleton className="h-10 w-full" />
            <Skeleton className="h-10 w-full" />
          </div>
        ) : (
          <table className="w-full text-sm">
            <thead className="text-left text-xs text-zinc-500">
              <tr className="border-b border-white/[0.06]">
                <th className="px-5 py-3 font-normal">User</th>
                <th className="px-5 py-3 font-normal">Role</th>
                <th className="px-5 py-3 font-normal">Active</th>
                <th className="px-5 py-3 text-right font-normal" />
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.06]">
              {shown.map((u) => {
                const self = u.id === me?.id;
                const busy = busyId === u.id;
                return (
                  <tr key={u.id} className="hover:bg-white/[0.015]">
                    <td className="px-5 py-3">
                      <div className="flex items-center gap-3">
                        <span aria-hidden className="grid h-8 w-8 shrink-0 place-items-center rounded-full bg-ink-700 text-xs font-medium uppercase text-zinc-300">
                          {(u.display_name || u.email).slice(0, 1)}
                        </span>
                        <div className="min-w-0">
                          <p className="truncate text-zinc-100">
                            {u.display_name}
                            {self && <span className="ml-2 text-xs text-phosphor">you</span>}
                          </p>
                          <p className="truncate text-xs text-zinc-500">{u.email}</p>
                        </div>
                      </div>
                    </td>
                    <td className="px-5 py-3">
                      <select
                        className="input w-32 py-1 capitalize"
                        aria-label={`Role of ${u.display_name}`}
                        value={u.role}
                        disabled={busy || self}
                        title={self ? "Another admin has to change your role" : undefined}
                        onChange={(e) => run(u.id, () => api.adminSetRole(u.id, e.target.value as Role))}
                      >
                        {ROLES.map((r) => (
                          <option key={r} value={r}>
                            {r}
                          </option>
                        ))}
                      </select>
                    </td>
                    <td className="px-5 py-3">
                      <Toggle
                        on={u.is_active}
                        disabled={busy || self}
                        label={`${u.display_name} active`}
                        onChange={(v) => run(u.id, () => api.adminSetActive(u.id, v))}
                      />
                    </td>
                    <td className="px-5 py-3">
                      <div className="flex justify-end gap-1">
                        <button className="rounded-md px-2.5 py-1 text-xs text-zinc-400 hover:bg-ink-700 hover:text-zinc-100" onClick={() => setStatsUserId(u.id)}>
                          Stats
                        </button>
                        <button
                          className="rounded-md px-2.5 py-1 text-xs text-zinc-500 hover:bg-signal-red/10 hover:text-signal-red disabled:opacity-30 disabled:hover:bg-transparent disabled:hover:text-zinc-500"
                          disabled={busy || self}
                          onClick={() => window.confirm(`Delete ${u.email}? This cannot be undone.`) && run(u.id, () => api.adminDeleteUser(u.id))}
                        >
                          Delete
                        </button>
                      </div>
                    </td>
                  </tr>
                );
              })}
              {shown.length === 0 && (
                <tr>
                  <td colSpan={4} className="px-5 py-6 text-center text-sm text-zinc-500">
                    No matches
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        )}
      </div>
      {statsUserId !== null && <StatsModal userId={statsUserId} onClose={() => setStatsUserId(null)} />}
    </div>
  );
}

// ── instance ────────────────────────────────────────────────────────────────

function Instance() {
  const [cfg, setCfg] = useState<InstanceConfig | null>(null);
  const [error, setError] = useState("");
  const [ok, setOk] = useState<{ where: string; msg: string } | null>(null);
  const [busy, setBusy] = useState(false);
  // AI fallback form
  const [provider, setProvider] = useState<"anthropic" | "openai">("openai");
  const [key, setKey] = useState("");
  const [baseUrl, setBaseUrl] = useState("");
  const [model, setModel] = useState("");
  // mode switches
  const [showHostedForm, setShowHostedForm] = useState(false);
  const [showSoloConfirm, setShowSoloConfirm] = useState(false);
  const [adminEmail, setAdminEmail] = useState("");
  const [adminName, setAdminName] = useState("");
  const [adminPass, setAdminPass] = useState("");
  // device pool
  const [emuImage, setEmuImage] = useState("");
  const [emuSerial, setEmuSerial] = useState("");
  const [emuPort, setEmuPort] = useState(5037);
  const [emuTimeout, setEmuTimeout] = useState(180);
  // limits
  const [ttlMin, setTtlMin] = useState(60);
  const [memLimit, setMemLimit] = useState("512m");
  const [cpuLimit, setCpuLimit] = useState("1.5");
  const [pidsLimit, setPidsLimit] = useState(256);
  const [streamUrl, setStreamUrl] = useState("");
  const [gradeTimeout, setGradeTimeout] = useState(420);
  const [mentorRate, setMentorRate] = useState(30);

  function applyTuning(c: InstanceConfig) {
    setTtlMin(c.lab_session_ttl_min);
    setMemLimit(c.lab_mem_limit);
    setCpuLimit(c.lab_cpu_limit);
    setPidsLimit(c.lab_pids_limit);
    setStreamUrl(c.lab_stream_url);
    setGradeTimeout(c.grading_job_timeout_sec);
    setMentorRate(c.mentor_rate_limit_per_hour);
  }

  useEffect(() => {
    api
      .adminGetSettings()
      .then((c) => {
        setCfg(c);
        setEmuImage(c.lab_emulator_image);
        setEmuSerial(c.lab_emulator_serial);
        setEmuPort(c.lab_emulator_adb_port);
        setEmuTimeout(c.lab_emulator_boot_timeout_sec);
        applyTuning(c);
      })
      .catch((e) => setError(e.message));
  }, []);

  async function act(where: string, fn: () => Promise<InstanceConfig>, msg: string) {
    setError("");
    setOk(null);
    setBusy(true);
    try {
      const c = await fn();
      setCfg(c);
      setOk({ where, msg });
      return c;
    } catch (e) {
      setError(e instanceof Error ? e.message : "Action failed");
      setOk({ where, msg: "" });
      return null;
    } finally {
      setBusy(false);
    }
  }

  // Each form shows its own result in its footer.
  const result = (where: string) =>
    ok?.where === where ? ok.msg ? <Notice kind="ok">{ok.msg}</Notice> : error ? <Notice kind="error">{error}</Notice> : null : null;

  if (!cfg) return error ? <ErrorText>{error}</ErrorText> : <Skeleton className="h-64 w-full" />;

  const hosted = !cfg.solo_mode;

  return (
    <div className="space-y-10">
      <Section title="Mode and access" description="Who can use this instance and how they sign in.">
        <Row
          title="Operating mode"
          detail={cfg.solo_mode ? "Solo: one local profile, no login." : "Hosted: accounts, roles and login."}
        >
          <button className="btn-ghost btn-sm" disabled={busy} onClick={() => (cfg.solo_mode ? setShowHostedForm(true) : setShowSoloConfirm(true))}>
            {cfg.solo_mode ? "Switch to hosted" : "Switch to solo"}
          </button>
        </Row>
        {hosted && (
          <Row title="Open registration" detail={cfg.registration_open ? "Anyone can create an account." : "No new accounts."}>
            <Toggle
              label="Open registration"
              on={cfg.registration_open}
              disabled={busy}
              onChange={(v) => act("access", () => api.adminUpdateSettings({ registration_open: v }), "Saved")}
            />
          </Row>
        )}
        {ok?.where === "access" && <Footer status={result("access")}>{null}</Footer>}
      </Section>

      <Section
        title="Interactive lab"
        description={cfg.solo_mode ? "The lab drives the device on this machine." : "Labs run on the runner's device pool."}
      >
        <Row title="Interactive lab" detail={cfg.lab_enabled ? "Learners get a live device, terminal and proxy." : "Off: no live lab."}>
          <Toggle
            label="Interactive lab"
            on={cfg.lab_enabled}
            disabled={busy}
            onChange={(v) => act("lab", () => api.adminUpdateSettings({ lab_enabled: v }), "Saved")}
          />
        </Row>
        {hosted && (
          <Row
            title="Live devices for hosted learners"
            detail={
              cfg.lab_allow_device_hosted
                ? "Sessions get a device when the KVM pool has one, otherwise static only."
                : "Static analysis only: isolated, no device."
            }
          >
            <Toggle
              label="Live devices for hosted learners"
              on={cfg.lab_allow_device_hosted}
              disabled={busy}
              onChange={(v) => act("lab", () => api.adminUpdateSettings({ lab_allow_device_hosted: v }), "Saved")}
            />
          </Row>
        )}
        {hosted && cfg.lab_allow_device_hosted && (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              act(
                "pool",
                () =>
                  api.adminUpdateSettings({
                    lab_emulator_image: emuImage.trim(),
                    lab_emulator_serial: emuSerial.trim() || "emulator-5554",
                    lab_emulator_adb_port: emuPort,
                    lab_emulator_boot_timeout_sec: emuTimeout,
                  }),
                "Device pool saved",
              );
            }}
          >
            <Block className="space-y-4">
              <div>
                <p className="text-sm text-zinc-100">Device pool (KVM)</p>
                <p className="mt-0.5 text-xs text-zinc-500">Needs /dev/kvm. Each session boots its own emulator on a private network.</p>
              </div>
              <div className="grid gap-4 sm:grid-cols-[minmax(0,1fr)_140px_100px_100px]">
                <Field label="Emulator image" id="emu-image" hint="Empty turns the pool off.">
                  <input id="emu-image" className="input font-mono" placeholder="budtmo/docker-android:emulator_14.0" value={emuImage} onChange={(e) => setEmuImage(e.target.value)} />
                </Field>
                <Field label="Serial" id="emu-serial">
                  <input id="emu-serial" className="input font-mono" value={emuSerial} onChange={(e) => setEmuSerial(e.target.value)} />
                </Field>
                <Field label="adb port" id="emu-port">
                  <input id="emu-port" className="input font-mono" type="number" min={1} max={65535} value={emuPort} onChange={(e) => setEmuPort(Number(e.target.value))} />
                </Field>
                <Field label="Boot (s)" id="emu-timeout">
                  <input id="emu-timeout" className="input font-mono" type="number" min={10} max={1800} value={emuTimeout} onChange={(e) => setEmuTimeout(Number(e.target.value))} />
                </Field>
              </div>
            </Block>
            <Footer status={result("pool")}>
              <button className="btn-primary btn-sm" disabled={busy}>
                Save
              </button>
            </Footer>
          </form>
        )}
        {ok?.where === "lab" && <Footer status={result("lab")}>{null}</Footer>}
      </Section>

      <Section title="Limits" description="Session length, resource caps, grading timeout and mentor rate. Applied live, no redeploy.">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            act(
              "limits",
              () =>
                api.adminUpdateSettings({
                  lab_session_ttl_min: ttlMin,
                  lab_mem_limit: memLimit.trim() || "512m",
                  lab_cpu_limit: cpuLimit.trim() || "1.5",
                  lab_pids_limit: pidsLimit,
                  lab_stream_url: streamUrl.trim(),
                  grading_job_timeout_sec: gradeTimeout,
                  mentor_rate_limit_per_hour: mentorRate,
                }),
              "Limits saved",
            );
          }}
        >
          <Block className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-3">
              <Field label="Lab session (min)" id="tune-ttl">
                <input id="tune-ttl" className="input font-mono" type="number" min={1} max={1440} value={ttlMin} onChange={(e) => setTtlMin(Number(e.target.value))} />
              </Field>
              <Field label="Grading timeout (s)" id="tune-grade">
                <input id="tune-grade" className="input font-mono" type="number" min={30} max={3600} value={gradeTimeout} onChange={(e) => setGradeTimeout(Number(e.target.value))} />
              </Field>
              <Field label="Mentor requests / hour" id="tune-mentor">
                <input id="tune-mentor" className="input font-mono" type="number" min={1} max={100000} value={mentorRate} onChange={(e) => setMentorRate(Number(e.target.value))} />
              </Field>
              <Field label="Memory per lab" id="tune-mem">
                <input id="tune-mem" className="input font-mono" placeholder="512m" value={memLimit} onChange={(e) => setMemLimit(e.target.value)} />
              </Field>
              <Field label="CPUs per lab" id="tune-cpu">
                <input id="tune-cpu" className="input font-mono" placeholder="1.5" value={cpuLimit} onChange={(e) => setCpuLimit(e.target.value)} />
              </Field>
              <Field label="Processes per lab" id="tune-pids">
                <input id="tune-pids" className="input font-mono" type="number" min={16} max={8192} value={pidsLimit} onChange={(e) => setPidsLimit(Number(e.target.value))} />
              </Field>
            </div>
            <Field label="Visual stream URL" id="tune-stream" hint="Optional. %(serial)s is replaced with the device serial.">
              <input id="tune-stream" className="input font-mono" placeholder="https://stream.example/%(serial)s" value={streamUrl} onChange={(e) => setStreamUrl(e.target.value)} />
            </Field>
          </Block>
          <Footer status={result("limits")}>
            <button
              type="button"
              className="btn-ghost btn-sm"
              disabled={busy}
              onClick={async () => {
                const c = await act("limits", () => api.adminResetTuning(), "Reset to defaults");
                if (c) applyTuning(c);
              }}
            >
              Reset to defaults
            </button>
            <button className="btn-primary btn-sm" disabled={busy}>
              Save
            </button>
          </Footer>
        </form>
      </Section>

      <Section title="AI mentor fallback" description="A shared key for learners who don't bring their own. Without one, the mentor needs a personal key.">
        <Row
          title={cfg.ai_fallback_configured ? "Fallback key active" : "No fallback key"}
          detail={
            cfg.ai_fallback_configured ? (
              <span className="font-mono">
                {cfg.ai_fallback_provider} · {cfg.ai_fallback_masked} · {cfg.ai_fallback_model ?? "default model"}
              </span>
            ) : (
              "Learners must bring their own key."
            )
          }
        >
          {cfg.ai_fallback_configured && (
            <button
              className="btn-ghost btn-sm hover:border-signal-red/60 hover:bg-signal-red/5 hover:text-signal-red"
              disabled={busy}
              onClick={() => act("ai", () => api.adminClearFallback(), "Fallback removed")}
            >
              Remove
            </button>
          )}
        </Row>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            act("ai", () => api.adminSetFallback(provider, key.trim(), baseUrl.trim(), model.trim()), "Fallback checked and saved").then(
              (c) => c && setKey(""),
            );
          }}
        >
          <Block>
            <div className="grid gap-4 sm:grid-cols-[140px_minmax(0,1fr)]">
              <Field label="Provider" id="fb-provider">
                <select id="fb-provider" className="input" value={provider} onChange={(e) => setProvider(e.target.value as "anthropic" | "openai")}>
                  <option value="openai">OpenAI</option>
                  <option value="anthropic">Anthropic</option>
                </select>
              </Field>
              <Field label="API key" id="fb-key">
                <input id="fb-key" className="input font-mono" type="password" autoComplete="off" placeholder="sk-…" value={key} onChange={(e) => setKey(e.target.value)} />
              </Field>
              <Field label="Model" id="fb-model">
                <input id="fb-model" className="input font-mono" placeholder="default" value={model} onChange={(e) => setModel(e.target.value)} />
              </Field>
              <Field label="Base URL" id="fb-base" hint="Optional. Blank uses the official API.">
                <input id="fb-base" className="input font-mono" placeholder="https://host/v1" value={baseUrl} onChange={(e) => setBaseUrl(e.target.value)} />
              </Field>
            </div>
          </Block>
          <Footer status={result("ai")}>
            <button className="btn-primary btn-sm" disabled={busy || !key.trim()}>
              Check and save
            </button>
          </Footer>
        </form>
      </Section>

      {showHostedForm && (
        <Modal title="Switch to hosted mode" onClose={() => setShowHostedForm(false)}>
          <p className="text-sm text-zinc-400">
            Hosted mode needs a login. Create the admin account you will sign in with, or nobody could administer the instance.
          </p>
          <form
            className="space-y-3"
            onSubmit={(e) => {
              e.preventDefault();
              setError("");
              setBusy(true);
              // The mode change takes effect on a fresh bootstrap (re-reads /config),
              // and this session has no token for the now-hosted instance.
              api
                .adminSwitchToHosted(adminEmail.trim(), adminName.trim(), adminPass)
                .then(() => window.location.assign("/login"))
                .catch((err) => {
                  setError(err instanceof Error ? err.message : "Switch failed");
                  setBusy(false);
                });
            }}
          >
            <Field label="Admin email" id="adm-email">
              <input id="adm-email" className="input" type="email" required value={adminEmail} onChange={(e) => setAdminEmail(e.target.value)} />
            </Field>
            <Field label="Display name" id="adm-name">
              <input id="adm-name" className="input" required value={adminName} onChange={(e) => setAdminName(e.target.value)} />
            </Field>
            <Field label="Password" id="adm-pass" hint="At least 8 characters.">
              <input id="adm-pass" className="input font-mono" type="password" required minLength={8} value={adminPass} onChange={(e) => setAdminPass(e.target.value)} />
            </Field>
            {error && <ErrorText>{error}</ErrorText>}
            <button className="btn-primary w-full" disabled={busy}>
              {busy ? "Switching…" : "Create admin and switch"}
            </button>
          </form>
        </Modal>
      )}

      {showSoloConfirm && (
        <Modal title="Switch to solo mode" onClose={() => setShowSoloConfirm(false)}>
          <p className="text-sm text-zinc-400">
            Solo mode turns the app into one local profile with no login. Existing accounts stay in the database but aren't used.
          </p>
          {error && <ErrorText>{error}</ErrorText>}
          <div className="flex justify-end gap-2">
            <button className="btn-ghost btn-sm" onClick={() => setShowSoloConfirm(false)}>
              Cancel
            </button>
            <button
              className="btn-primary btn-sm"
              disabled={busy}
              onClick={() => {
                setError("");
                setBusy(true);
                api
                  .adminSwitchToSolo()
                  .then(() => window.location.assign("/"))
                  .catch((err) => {
                    setError(err instanceof Error ? err.message : "Switch failed");
                    setBusy(false);
                  });
              }}
            >
              Switch to solo
            </button>
          </div>
        </Modal>
      )}
    </div>
  );
}

// ── page ────────────────────────────────────────────────────────────────────

export function AdminPage() {
  const fromHash = (): Tab => {
    const h = window.location.hash.slice(1) as Tab;
    return TABS.some((t) => t.id === h) ? h : "overview";
  };
  const [tab, setTab] = useState<Tab>(fromHash);
  useEffect(() => {
    const on = () => setTab(fromHash());
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);

  function pick(t: Tab) {
    setTab(t);
    window.history.replaceState(null, "", `#${t}`);
  }

  return (
    <div className="mx-auto max-w-5xl space-y-8">
      <div className="space-y-5">
        <PageHeader title="Admin" />
        <nav className="flex gap-1 border-b border-white/[0.06]" role="tablist" aria-label="Admin sections">
          {TABS.map((t) => (
            <button
              key={t.id}
              role="tab"
              aria-selected={tab === t.id}
              onClick={() => pick(t.id)}
              className={`-mb-px border-b-2 px-3 pb-2.5 text-sm transition-colors ${
                tab === t.id ? "border-phosphor text-zinc-50" : "border-transparent text-zinc-500 hover:text-zinc-200"
              }`}
            >
              {t.label}
            </button>
          ))}
        </nav>
      </div>
      {tab === "overview" && <Overview />}
      {tab === "users" && <Users />}
      {tab === "instance" && <Instance />}
    </div>
  );
}
