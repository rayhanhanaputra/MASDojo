import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/endpoints";
import type { ModuleInfo, SkillMap, SkillNode, SuccessType } from "../api/types";
import { domainName, ErrorText, Skeleton } from "../components/ui";
import { TargetAppCard } from "../components/TargetAppCard";

const KIND: Record<SuccessType, string> = {
  flag: "Flag",
  static_assert: "Static",
  frida_assert: "Frida",
  network_assert: "Network",
  patch_assert: "Patch",
};

export function DashboardPage() {
  const [map, setMap] = useState<SkillMap | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api.skillMap().then(setMap).catch((e) => setError(e.message));
  }, []);

  const modules = useMemo(() => groupByModule(map?.nodes ?? []), [map]);

  if (error) return <ErrorText>{error}</ErrorText>;
  if (!map) return <DashboardSkeleton />;

  const solved = map.nodes.filter((n) => n.state === "passed");
  const total = map.nodes.length;
  const points = solved.reduce((s, n) => s + n.best_score, 0);
  const modulesDone = modules.filter(([, ns]) => ns.every((n) => n.state === "passed")).length;
  const next = map.nodes.find((n) => n.id === map.recommended_task_id) ?? null;

  return (
    <div className="space-y-16">
      {/* hero */}
      <section className="grid items-center gap-10 pt-4 md:grid-cols-[minmax(0,1fr)_auto]">
        <div className="max-w-xl">
          <p className="text-xs tracking-wide text-phosphor/80">{map.engagement.title || "OWASP MASVS · MASTG"}</p>
          <h1 className="mt-3 text-4xl font-semibold leading-[1.1] tracking-tight text-zinc-50 sm:text-5xl">
            Break real Android apps.
          </h1>
          <p className="mt-4 text-base leading-relaxed text-zinc-400">
            {map.engagement.story ||
              `${total} hands-on labs on a live device, with a terminal and an intercepting proxy.`}
          </p>
          {next && (
            <div className="mt-8 flex flex-wrap items-center gap-3">
              <Link to={`/tasks/${next.id}`} className="btn-primary px-5 py-2.5">
                {solved.length ? "Continue" : "Start"}: {next.title}
              </Link>
              <a href="#curriculum" className="rounded-md px-4 py-2.5 text-sm text-zinc-400 transition-colors hover:text-zinc-100">
                See the plan ↓
              </a>
              {solved.length > 0 && (
                <Link to="/report" className="rounded-md px-4 py-2.5 text-sm text-zinc-400 transition-colors hover:text-zinc-100">
                  Your report ({solved.length})
                </Link>
              )}
            </div>
          )}
        </div>

        <div className="flex items-center gap-8 md:flex-col md:items-end md:gap-6">
          <Ring value={solved.length} total={total} />
          <dl className="grid grid-cols-2 gap-x-8 gap-y-1 text-right">
            <dt className="text-xs text-zinc-500">Points</dt>
            <dt className="text-xs text-zinc-500">Phases</dt>
            <dd className="text-lg tabular-nums text-zinc-100">{points}</dd>
            <dd className="text-lg tabular-nums text-zinc-100">
              {modulesDone}
              <span className="text-zinc-600">/{modules.length}</span>
            </dd>
          </dl>
        </div>
      </section>

      {/* the vulnerable target itself, for working outside the lab */}
      <section aria-label="Practice target">
        <TargetAppCard />
      </section>

      {/* the engagement, chapter by chapter */}
      <section id="curriculum" className="scroll-mt-20">
        <div className="mb-6 flex items-baseline justify-between">
          <h2 className="text-sm font-medium text-zinc-300">The assessment</h2>
          <span className="text-xs text-zinc-600">{modules.length} phases</span>
        </div>
        <ol className="space-y-3">
          {modules.map(([id, nodes]) => (
            <Chapter
              key={id}
              info={map.modules.find((m) => m.id === String(Number(id)))}
              id={id}
              nodes={nodes}
              nextId={map.recommended_task_id}
            />
          ))}
        </ol>
      </section>
    </div>
  );
}

function Ring({ value, total }: { value: number; total: number }) {
  const r = 52;
  const c = 2 * Math.PI * r;
  const pct = total ? value / total : 0;
  return (
    <div className="relative h-36 w-36 shrink-0" role="img" aria-label={`${value} of ${total} labs solved`}>
      <svg viewBox="0 0 120 120" className="h-full w-full -rotate-90">
        <circle cx="60" cy="60" r={r} fill="none" stroke="rgba(255,255,255,0.06)" strokeWidth="6" />
        <circle
          cx="60"
          cy="60"
          r={r}
          fill="none"
          stroke="#39ff8b"
          strokeWidth="6"
          strokeLinecap="round"
          strokeDasharray={`${c * pct} ${c}`}
          className="transition-[stroke-dasharray] duration-700"
        />
      </svg>
      <div className="absolute inset-0 grid place-items-center text-center">
        <div>
          <p className="text-3xl font-semibold tabular-nums text-zinc-50">{value}</p>
          <p className="text-xs text-zinc-500">of {total} solved</p>
        </div>
      </div>
    </div>
  );
}

function Chapter({
  info,
  id,
  nodes,
  nextId,
}: {
  info?: ModuleInfo;
  id: string;
  nodes: SkillNode[];
  nextId: string | null;
}) {
  const done = nodes.filter((n) => n.state === "passed").length;
  const complete = done === nodes.length;
  const current = nodes.some((n) => n.id === nextId);
  return (
    <li
      className={`grid grid-cols-[minmax(0,1fr)] gap-x-8 gap-y-3 rounded-xl border p-4 sm:p-5 md:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] ${
        current ? "border-phosphor/30 bg-ink-900" : "border-white/[0.06] bg-ink-900/90"
      }`}
    >
      <div>
        <div className="flex items-center gap-3">
          <span
            className={`grid h-7 w-7 shrink-0 place-items-center rounded-full border font-mono text-xs ${
              complete
                ? "border-phosphor bg-phosphor text-ink-950"
                : current
                  ? "border-phosphor text-phosphor"
                  : "border-white/10 text-zinc-500"
            }`}
          >
            {complete ? "✓" : Number(id)}
          </span>
          <h3 className="text-[15px] font-medium text-zinc-100">{info?.name ?? domainName(nodes[0]?.domain ?? "")}</h3>
          <span className="ml-auto text-xs tabular-nums text-zinc-600 md:hidden">
            {done}/{nodes.length}
          </span>
        </div>
        {info?.story && <p className="mt-2.5 pl-10 text-[13px] leading-relaxed text-zinc-500">{info.story}</p>}
      </div>
      <ul className="md:border-l md:border-white/[0.06] md:pl-6">
        {nodes.map((n) => {
          const passed = n.state === "passed";
          const isNext = n.id === nextId;
          return (
            <li key={n.id}>
              <Link
                to={`/tasks/${n.id}`}
                className="group -mx-2 flex items-center gap-3 rounded-md px-2 py-1.5 transition-colors hover:bg-white/[0.03]"
              >
                <span
                  aria-label={passed ? "solved" : isNext ? "next" : "not solved"}
                  className={`h-1.5 w-1.5 shrink-0 rounded-full ${
                    passed ? "bg-phosphor" : isNext ? "animate-pulse bg-phosphor/70" : "bg-zinc-700"
                  }`}
                />
                <span
                  className={`min-w-0 flex-1 truncate text-[13px] ${
                    passed ? "text-zinc-500" : isNext ? "text-zinc-50" : "text-zinc-300 group-hover:text-zinc-50"
                  }`}
                >
                  {n.title}
                </span>
                {isNext && <span className="text-[11px] text-phosphor">Next</span>}
                <span className="w-14 text-right text-[11px] text-zinc-600 group-hover:text-zinc-400">
                  {passed ? `${n.best_score} pts` : KIND[n.success_type]}
                </span>
              </Link>
            </li>
          );
        })}
      </ul>
    </li>
  );
}

function DashboardSkeleton() {
  return (
    <div className="space-y-16 pt-4" role="status" aria-label="loading">
      <div className="flex justify-between gap-10">
        <div className="w-full max-w-xl space-y-4">
          <Skeleton className="h-3 w-32" />
          <Skeleton className="h-12 w-4/5" />
          <Skeleton className="h-4 w-full" />
          <Skeleton className="h-10 w-64" />
        </div>
        <Skeleton className="hidden h-36 w-36 rounded-full md:block" />
      </div>
      <div className="space-y-3">
        {[0, 1, 2].map((i) => (
          <Skeleton key={i} className="h-32 w-full rounded-xl" />
        ))}
      </div>
    </div>
  );
}

function groupByModule(nodes: SkillNode[]): [string, SkillNode[]][] {
  const groups = new Map<string, SkillNode[]>();
  for (const n of nodes) {
    if (!groups.has(n.module)) groups.set(n.module, []);
    groups.get(n.module)!.push(n);
  }
  return Array.from(groups.entries()).sort((a, b) => Number(a[0]) - Number(b[0]));
}
