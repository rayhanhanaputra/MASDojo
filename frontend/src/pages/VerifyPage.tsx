import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { api } from "../api/endpoints";
import { ApiError } from "../api/client";
import type { CertificateView } from "../api/types";
import { Skeleton, Wordmark } from "../components/ui";

function when(iso: string | null): string {
  if (!iso) return "Not recorded";
  return new Date(iso).toLocaleString(undefined, { dateStyle: "long", timeStyle: "short" });
}

function shortHash(h: string): string {
  return h.length > 24 ? `${h.slice(0, 12)}...${h.slice(-8)}` : h;
}

/** Public page behind a shared certificate link. No account needed: the server
 * re-verifies the stored, signed document against its own key on every visit. */
export function VerifyPage() {
  const { certificateId = "" } = useParams();
  const [cert, setCert] = useState<CertificateView | null>(null);
  const [missing, setMissing] = useState("");

  useEffect(() => {
    document.title = "Certificate | MASDojo";
    api
      .certificate(certificateId)
      .then(setCert)
      .catch((e) =>
        setMissing(
          e instanceof ApiError && (e.status === 404 || e.status === 422)
            ? "This certificate does not exist, or its owner revoked the link."
            : "The certificate could not be loaded. Check your connection and reload the page.",
        ),
      );
  }, [certificateId]);

  return (
    <div className="min-h-full bg-ink-950 px-4 py-10 sm:px-6 sm:py-16 print:bg-white print:p-0">
      <main className="mx-auto max-w-2xl print:max-w-none">
        <div className="flex items-center justify-between gap-4 print:mb-6">
          <Wordmark size="sm" />
          {cert && (
            <button className="btn-ghost btn-sm print:hidden" onClick={() => window.print()}>
              Print
            </button>
          )}
        </div>

        {missing && (
          <section className="mt-12 border-l-2 border-signal-red pl-5">
            <h1 className="text-2xl font-semibold text-zinc-50">Certificate not found</h1>
            <p className="mt-2 text-sm leading-relaxed text-zinc-400">{missing}</p>
          </section>
        )}

        {!missing && !cert && (
          <div className="mt-12 space-y-4" role="status" aria-label="Loading certificate">
            <Skeleton className="h-8 w-1/2" />
            <Skeleton className="h-24 w-full" />
            <Skeleton className="h-40 w-full" />
          </div>
        )}

        {cert && <Certificate cert={cert} />}
      </main>
    </div>
  );
}

function Certificate({ cert }: { cert: CertificateView }) {
  const ok = cert.valid && cert.passed;
  return (
    <article className="mt-10 print:mt-0 print:text-black">
      <section
        className={`border-l-2 pl-5 ${ok ? "border-phosphor" : "border-signal-red"} print:border-zinc-500`}
        aria-live="polite"
      >
        <h1 className={`text-3xl font-semibold tracking-tight ${ok ? "text-phosphor" : "text-signal-red"} print:text-black`}>
          {ok ? "Verified" : "Not valid"}
        </h1>
        <p className="mt-2 text-sm leading-relaxed text-zinc-400 print:text-zinc-700">
          {ok ? `${cert.reason} Checked just now.` : `${cert.reason} Do not rely on the details below.`}
        </p>
      </section>

      <section className="mt-12">
        <p className="text-sm text-zinc-500 print:text-zinc-600">This certifies that</p>
        <p className="mt-1 text-2xl font-semibold text-zinc-50 print:text-black">{cert.learner}</p>
        <p className="mt-5 text-sm text-zinc-500 print:text-zinc-600">completed and passed</p>
        <p className="mt-1 text-xl font-medium text-zinc-100 print:text-black">{cert.task.title}</p>
        {cert.task.masvs.length > 0 && (
          <p className="mt-3 flex flex-wrap gap-1.5">
            {cert.task.masvs.map((m) => (
              <span key={m} className="chip-masvs print:border-zinc-400 print:text-zinc-700">
                {m}
              </span>
            ))}
          </p>
        )}
      </section>

      <dl className="mt-10 grid grid-cols-1 gap-x-8 gap-y-4 border-t border-white/[0.07] pt-8 text-sm sm:grid-cols-[10rem_1fr] print:border-zinc-300">
        <Row label="How it was checked">{cert.task.method}</Row>
        <Row label="Graded">{when(cert.graded_at)}</Row>
        <Row label="Certified">{when(cert.issued_at)}</Row>
        <Row label="Certificate">
          <span className="break-all font-mono text-xs text-zinc-300 print:text-zinc-800">{cert.id}</span>
        </Row>
        <Row label="Signing key">
          <span className="font-mono text-xs text-zinc-300 print:text-zinc-800">{cert.key_id}</span>
        </Row>
      </dl>

      {cert.summary && (
        <p className="mt-8 text-sm leading-relaxed text-zinc-300 print:text-zinc-800">{cert.summary}</p>
      )}

      {cert.checks.length > 0 && (
        <section className="mt-10">
          <h2 className="text-sm font-medium text-zinc-100 print:text-black">Grader checks</h2>
          <ul className="mt-3 divide-y divide-white/[0.06] border-y border-white/[0.06] print:divide-zinc-200 print:border-zinc-200">
            {cert.checks.map((c, i) => (
              <li key={i} className="flex items-start justify-between gap-4 py-2.5 text-sm">
                <span className="text-zinc-300 print:text-zinc-800">{c.name}</span>
                <span className={`shrink-0 text-xs ${c.passed ? "text-phosphor" : "text-signal-red"} print:text-zinc-700`}>
                  {c.passed ? "Passed" : "Failed"}
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}

      {cert.evidence.length > 0 && (
        <section className="mt-10">
          <h2 className="text-sm font-medium text-zinc-100 print:text-black">Evidence on record</h2>
          <p className="mt-1 text-xs leading-relaxed text-zinc-500 print:text-zinc-600">
            The device logs stay private on this instance. Each one is fingerprinted, and the fingerprint is part of
            the signed record, so the evidence cannot be swapped after grading.
          </p>
          <ul className="mt-3 divide-y divide-white/[0.06] border-y border-white/[0.06] print:divide-zinc-200 print:border-zinc-200">
            {cert.evidence.map((e, i) => (
              <li key={i} className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 py-2.5 text-sm">
                <span className="text-zinc-300 print:text-zinc-800">{e.label}</span>
                <span className="font-mono text-xs text-zinc-500 print:text-zinc-600" title={`SHA-256 ${e.sha256}`}>
                  {shortHash(e.sha256)}
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}

      <footer className="mt-12 border-t border-white/[0.07] pt-6 text-xs leading-relaxed text-zinc-500 print:border-zinc-300 print:text-zinc-600">
        MASDojo grades Android security techniques on a real device and signs each verdict with this instance's
        Ed25519 key. Opening this page asks the instance to check that signature again, so an edited or forged record
        shows as not valid. The learner can revoke this link at any time.
      </footer>
    </article>
  );
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <>
      <dt className="text-zinc-500 print:text-zinc-600">{label}</dt>
      <dd className="text-zinc-200 print:text-black">{children}</dd>
    </>
  );
}
