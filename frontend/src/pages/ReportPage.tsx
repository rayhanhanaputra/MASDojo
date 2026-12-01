import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/endpoints";
import { authedFetch } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import type { ModuleInfo, SkillMap, SkillNode, Submission } from "../api/types";
import { ErrorText, Skeleton } from "../components/ui";

type Finding = { node: SkillNode; sub: Submission; ref: string };

const SETUP = new Set(["01-lab-setup-check"]);

/** The engagement write-up: every confirmed finding, phase by phase, with proof. */
export function ReportPage() {
  const { user } = useAuth();
  const [map, setMap] = useState<SkillMap | null>(null);
  const [subs, setSubs] = useState<Submission[] | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([api.skillMap(), api.listSubmissions()])
      .then(([m, s]) => {
        setMap(m);
        setSubs(s);
      })
      .catch((e) => setError(e.message));
  }, []);

  const phases = useMemo(() => {
    if (!map || !subs) return [];
    // The first passing submission per task is the finding's proof.
    const firstPass = new Map<string, Submission>();
    for (const s of [...subs].sort((a, b) => a.created_at.localeCompare(b.created_at))) {
      if (s.status === "passed" && !firstPass.has(s.task_id)) firstPass.set(s.task_id, s);
    }
    let n = 0;
    return map.modules.map((m) => {
      const rows = m.tasks
        .map((id) => map.nodes.find((x) => x.id === id))
        // The rig check proves readiness, not a weakness.
        .filter((x): x is SkillNode => !!x && !SETUP.has(x.id))
        .map((node) => {
          const sub = firstPass.get(node.id);
          return sub ? { node, sub, ref: `F-${String(++n).padStart(2, "0")}` } : { node, sub: null, ref: "" };
        });
      return { module: m, rows };
    });
  }, [map, subs]);

  if (error) return <ErrorText>{error}</ErrorText>;
  if (!map || !subs) {
    return (
      <div className="mx-auto max-w-4xl space-y-6" role="status" aria-label="loading report">
        <Skeleton className="h-10 w-2/3" />
        <Skeleton className="h-32 w-full" />
        <Skeleton className="h-64 w-full" />
      </div>
    );
  }

  const findings = phases.flatMap((p) => p.rows.filter((r): r is Finding => !!r.sub));
  const total = map.nodes.filter((x) => !SETUP.has(x.id)).length;
  const covered = phases.filter((p) => p.rows.some((r) => r.sub)).length;
  const masvs = [...new Set(findings.flatMap((f) => f.node.masvs))].sort();
  const done = findings.length === total;

  return (
    <article className="mx-auto max-w-4xl space-y-12 print:max-w-none print:space-y-8 print:text-black">
      <header className="space-y-6 border-b border-white/[0.07] pb-10 print:border-zinc-300">
        <div className="flex flex-wrap items-start justify-between gap-4 sm:gap-6">
          <div>
            <p className="text-xs text-phosphor/80 print:text-zinc-500">{map.engagement.title || "Assessment"}</p>
            <h1 className="mt-2 text-3xl font-semibold tracking-tight text-zinc-50 print:text-black">
              Mobile application security assessment
            </h1>
            <p className="mt-2 text-sm text-zinc-400 print:text-zinc-700">
              VaultBank Android app and staging API · prepared by {user?.display_name && user.display_name !== "You" ? user.display_name : "you"} ·{" "}
              {new Date().toLocaleDateString(undefined, { year: "numeric", month: "long", day: "numeric" })}
            </p>
          </div>
          <button className="btn-ghost btn-sm shrink-0 print:hidden" onClick={() => window.print()}>
            Print / PDF
          </button>
        </div>
        <div className="grid grid-cols-1 gap-px overflow-hidden rounded-xl sm:grid-cols-3 border border-white/[0.07] bg-white/[0.07] print:border-zinc-300 print:bg-zinc-300">
          <Stat label="Confirmed findings" value={`${findings.length}`} sub={`of ${total} test cases`} />
          <Stat label="Phases with findings" value={`${covered}`} sub={`of ${phases.length}`} />
          <Stat label="MASVS controls failed" value={`${masvs.length}`} sub={masvs.slice(0, 3).join(", ") + (masvs.length > 3 ? "…" : "")} />
        </div>
      </header>

      <section className="space-y-3">
        <h2 className="text-sm font-medium text-zinc-100 print:text-black">Summary</h2>
        <p className="text-[15px] leading-relaxed text-zinc-300 print:text-zinc-800">
          {findings.length === 0
            ? "Testing has not confirmed any findings yet. Each lab you solve adds its finding here, with the grader's evidence and a signed proof."
            : `${findings.length} of ${total} test cases confirmed a weakness in VaultBank, across ${covered} of ${phases.length} phases of the assessment. Every finding below was verified by the grader (on the device where the test needs one), and each comes with an Ed25519-signed proof that anyone can check offline.`}
          {!done && findings.length > 0 && ` ${total - findings.length} test cases are still open.`}
        </p>
        {map.engagement.story && <p className="text-sm leading-relaxed text-zinc-500 print:text-zinc-600">{map.engagement.story}</p>}
      </section>

      {phases.map(({ module, rows }) => (
        <Phase key={module.id} module={module} rows={rows} />
      ))}

      <footer className="border-t border-white/[0.07] pt-6 text-xs text-zinc-600 print:border-zinc-300">
        Generated by MASDojo. Findings map to OWASP MASVS; verdicts are produced by the platform's grader on a live device
        and signed. Proof files verify with <span className="font-mono">infra/verify_proof.py</span>.
      </footer>
    </article>
  );
}

function Stat({ label, value, sub }: { label: string; value: string; sub: string }) {
  return (
    <div className="bg-ink-900 px-5 py-4 print:bg-white">
      <p className="text-xs text-zinc-500">{label}</p>
      <p className="mt-1 text-2xl font-semibold tabular-nums text-zinc-50 print:text-black">{value}</p>
      <p className="mt-0.5 truncate text-xs text-zinc-500">{sub}</p>
    </div>
  );
}

function Phase({
  module,
  rows,
}: {
  module: ModuleInfo;
  rows: { node: SkillNode; sub: Submission | null; ref: string }[];
}) {
  const found = rows.filter((r) => r.sub).length;
  return (
    <section className="space-y-4 break-inside-avoid-page">
      <div className="flex items-baseline justify-between gap-4">
        <h2 className="text-lg font-medium text-zinc-100 print:text-black">
          <span className="mr-2 font-mono text-sm text-zinc-500">{module.id.padStart(2, "0")}</span>
          {module.name}
        </h2>
        <span className="text-xs tabular-nums text-zinc-500">
          {found}/{rows.length} confirmed
        </span>
      </div>
      <div className="space-y-3">
        {rows.map(({ node, sub, ref }) =>
          sub ? (
            <FindingCard key={node.id} node={node} sub={sub} refId={ref} beat={module.beats?.[node.id]} />
          ) : (
            <div
              key={node.id}
              className="flex items-center justify-between gap-4 rounded-lg border border-dashed border-white/[0.07] px-4 py-3 text-sm print:border-zinc-300"
            >
              <span className="text-zinc-500">{node.title}</span>
              <span className="flex items-center gap-3 text-xs text-zinc-600">
                Not tested yet
                <Link to={`/tasks/${node.id}`} className="text-phosphor hover:underline print:hidden">
                  Open lab
                </Link>
              </span>
            </div>
          ),
        )}
      </div>
    </section>
  );
}

function FindingCard({ node, sub, refId, beat }: { node: SkillNode; sub: Submission; refId: string; beat?: string }) {
  const [busy, setBusy] = useState(false);
  async function proof() {
    setBusy(true);
    try {
      const doc = await (await authedFetch(`/submissions/${sub.id}/proof`)).json();
      const a = document.createElement("a");
      a.href = URL.createObjectURL(new Blob([JSON.stringify(doc, null, 2)], { type: "application/json" }));
      a.download = `masdojo-proof-${node.id}-${sub.id}.json`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 2000);
    } finally {
      setBusy(false);
    }
  }
  const passedChecks = sub.checks.filter((c) => c.passed);
  return (
    <div className="break-inside-avoid rounded-xl border border-white/[0.07] bg-ink-900 p-5 print:border-zinc-300 print:bg-white">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="font-mono text-xs text-phosphor print:text-zinc-500">{refId}</p>
          <h3 className="mt-0.5 text-[15px] font-medium text-zinc-50 print:text-black">{node.title}</h3>
        </div>
        <div className="flex flex-wrap gap-1.5">
          {node.masvs.map((m) => (
            <span key={m} className="rounded border border-white/10 px-1.5 py-0.5 font-mono text-[10px] text-zinc-400 print:border-zinc-300 print:text-zinc-700">
              {m}
            </span>
          ))}
        </div>
      </div>
      {beat && <p className="mt-3 text-sm leading-relaxed text-zinc-400 print:text-zinc-700">{beat}</p>}
      {sub.evidence && (
        <p className="mt-3 border-l-2 border-phosphor/50 pl-3 text-sm text-zinc-300 print:border-zinc-400 print:text-zinc-800">
          {sub.evidence}
        </p>
      )}
      {passedChecks.length > 0 && (
        <ul className="mt-3 space-y-1 text-xs text-zinc-500 print:text-zinc-700">
          {passedChecks.map((c, i) => (
            <li key={i}>✓ {c.name}</li>
          ))}
        </ul>
      )}
      <div className="mt-4 flex flex-wrap items-center justify-between gap-3 text-xs text-zinc-600">
        <span>
          Verified by the grader {new Date(sub.created_at).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })} · submission #{sub.id}
        </span>
        <button className="text-phosphor hover:underline disabled:opacity-50 print:hidden" onClick={proof} disabled={busy}>
          {busy ? "Preparing…" : "Signed proof"}
        </button>
      </div>
    </div>
  );
}
