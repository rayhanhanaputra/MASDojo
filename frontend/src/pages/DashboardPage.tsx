import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/endpoints";
import type { SkillMap, SkillNode, SuccessType } from "../api/types";
import { domainName, ErrorText, Skeleton } from "../components/ui";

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

  const passed = map.nodes.filter((n) => n.state === "passed").length;
  const total = map.nodes.length;
  const next = map.nodes.find((n) => n.id === map.recommended_task_id) ?? null;

  return (
    <div className="space-y-8">
      <div className="flex items-end justify-between gap-6">
        <h1 className="text-xl font-semibold text-zinc-50">Skill map</h1>
        <div className="w-48">
          <div className="flex justify-between text-xs text-zinc-500">
            <span>Progress</span>
            <span className="tabular-nums">
              <span className="text-zinc-200">{passed}</span> / {total}
            </span>
          </div>
          <div className="mt-1.5 h-1 overflow-hidden rounded-full bg-ink-600">
            <div className="h-full bg-phosphor transition-all duration-500" style={{ width: `${total ? (passed / total) * 100 : 0}%` }} />
          </div>
        </div>
      </div>

      {next && (
        <Link
          to={`/tasks/${next.id}`}
          className="group flex items-center justify-between gap-4 rounded-lg border border-phosphor/30 bg-ink-900 px-5 py-4 transition-colors hover:border-phosphor/60"
        >
          <div className="min-w-0">
            <p className="text-xs text-zinc-500">{passed ? "Continue" : "Start here"}</p>
            <p className="mt-0.5 truncate text-base font-medium text-zinc-50">{next.title}</p>
          </div>
          <span className="btn-primary shrink-0">Open lab</span>
        </Link>
      )}

      <div className="space-y-6">
        {modules.map(([moduleId, nodes]) => (
          <Module key={moduleId} moduleId={moduleId} nodes={nodes} nextId={map.recommended_task_id} />
        ))}
      </div>
    </div>
  );
}

function Module({ moduleId, nodes, nextId }: { moduleId: string; nodes: SkillNode[]; nextId: string | null }) {
  const cleared = nodes.filter((n) => n.state === "passed").length;
  return (
    <section aria-labelledby={`module-${moduleId}`}>
      <div className="mb-2 flex items-baseline justify-between px-1">
        <h2 id={`module-${moduleId}`} className="text-sm text-zinc-300">
          <span className="mr-2 tabular-nums text-zinc-600">{moduleId.padStart(2, "0")}</span>
          {domainName(nodes[0]?.domain ?? "")}
        </h2>
        <span className="text-xs tabular-nums text-zinc-600">
          {cleared}/{nodes.length}
        </span>
      </div>
      <ul className="overflow-hidden rounded-lg border border-ink-500/60 bg-ink-900">
        {nodes.map((n) => (
          <Row key={n.id} node={n} isNext={n.id === nextId} />
        ))}
      </ul>
    </section>
  );
}

function Row({ node, isNext }: { node: SkillNode; isNext: boolean }) {
  const passed = node.state === "passed";
  return (
    <li className="border-t border-ink-500/40 first:border-t-0">
      <Link
        to={`/tasks/${node.id}`}
        className="group flex items-center gap-3 px-4 py-2.5 transition-colors hover:bg-ink-800"
      >
        <span
          aria-label={passed ? "solved" : "not solved"}
          className={`grid h-4 w-4 shrink-0 place-items-center rounded-full border text-[9px] ${
            passed ? "border-phosphor bg-phosphor text-ink-950" : isNext ? "border-phosphor" : "border-ink-300"
          }`}
        >
          {passed ? "✓" : ""}
        </span>
        <span className={`min-w-0 flex-1 truncate text-sm ${passed ? "text-zinc-400" : "text-zinc-100"}`}>
          {node.title}
        </span>
        {isNext && <span className="text-xs text-phosphor">Next</span>}
        <span className="w-16 text-right text-xs text-zinc-500">{KIND[node.success_type]}</span>
        <span className="w-14 text-right text-xs tabular-nums">
          {passed ? (
            <span className="text-phosphor">{node.best_score} pts</span>
          ) : (
            <span className="text-zinc-600 transition-colors group-hover:text-zinc-300">→</span>
          )}
        </span>
      </Link>
    </li>
  );
}

function DashboardSkeleton() {
  return (
    <div className="space-y-8" role="status" aria-label="loading skill map">
      <div className="flex items-end justify-between">
        <Skeleton className="h-6 w-32" />
        <Skeleton className="h-4 w-48" />
      </div>
      <Skeleton className="h-16 w-full" />
      {[0, 1].map((i) => (
        <div key={i} className="space-y-2">
          <Skeleton className="h-3.5 w-40" />
          <Skeleton className="h-28 w-full" />
        </div>
      ))}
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
