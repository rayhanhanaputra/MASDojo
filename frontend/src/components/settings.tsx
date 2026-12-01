import type { ReactNode } from "react";

/** A settings group: what it is on the left, its controls in a card on the right. */
export function Section({
  title,
  description,
  children,
}: {
  title: string;
  description?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className="grid gap-4 border-t border-white/[0.06] pt-8 first:border-t-0 first:pt-0 md:grid-cols-[240px_minmax(0,1fr)] md:gap-10">
      <div>
        <h2 className="text-sm font-medium text-zinc-100">{title}</h2>
        {description && <div className="mt-1.5 text-[13px] leading-relaxed text-zinc-500">{description}</div>}
      </div>
      <div className="divide-y divide-white/[0.06] overflow-hidden rounded-xl border border-white/[0.07] bg-ink-900">
        {children}
      </div>
    </section>
  );
}

/** One line in a Section card: a label and detail, with its control on the right. */
export function Row({ title, detail, children }: { title: ReactNode; detail?: ReactNode; children?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3 px-5 py-4">
      <div className="min-w-0">
        <p className="text-sm text-zinc-100">{title}</p>
        {detail && <p className="mt-0.5 text-xs text-zinc-500">{detail}</p>}
      </div>
      {children && <div className="flex shrink-0 items-center gap-2">{children}</div>}
    </div>
  );
}

/** A free-form block inside a Section card (forms, tables). */
export function Block({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <div className={`px-5 py-4 ${className}`}>{children}</div>;
}

/** The bottom of a form block: status on the left, actions on the right. */
export function Footer({ status, children }: { status?: ReactNode; children: ReactNode }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 bg-ink-800/60 px-5 py-3">
      <div className="min-w-0 text-xs">{status}</div>
      <div className="flex items-center gap-2">{children}</div>
    </div>
  );
}

export function Field({
  label,
  id,
  hint,
  children,
  className = "",
}: {
  label: string;
  id: string;
  hint?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <div className={className}>
      <label className="label" htmlFor={id}>
        {label}
      </label>
      {children}
      {hint && <p className="mt-1 text-2xs normal-case tracking-normal text-zinc-600">{hint}</p>}
    </div>
  );
}

/** A two-state switch with an accessible label. */
export function Toggle({
  on,
  onChange,
  disabled,
  label,
}: {
  on: boolean;
  onChange: (v: boolean) => void;
  disabled?: boolean;
  label: string;
}) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={on}
      aria-label={label}
      disabled={disabled}
      onClick={() => onChange(!on)}
      className={`relative h-5 w-9 shrink-0 rounded-full transition-colors disabled:opacity-50 ${
        on ? "bg-phosphor-dim" : "bg-ink-400"
      }`}
    >
      <span
        className={`absolute left-0 top-0.5 h-4 w-4 rounded-full bg-zinc-100 shadow transition-transform ${
          on ? "translate-x-[18px]" : "translate-x-0.5"
        }`}
      />
    </button>
  );
}

export function Notice({ kind, children }: { kind: "ok" | "error"; children: ReactNode }) {
  return (
    <span role={kind === "ok" ? "status" : "alert"} className={kind === "ok" ? "text-phosphor" : "text-signal-red"}>
      {kind === "ok" ? "✓ " : ""}
      {children}
    </span>
  );
}
