import { useMemo } from "react";

/** Contour lines around a soft, off-centre blob: deterministic, so the
 * backdrop is identical on every render. */
function contours(count: number, cx: number, cy: number, base: number, step: number): string[] {
  const out: string[] = [];
  for (let k = 0; k < count; k++) {
    const r = base + k * step;
    const pts: string[] = [];
    const n = 120;
    for (let i = 0; i <= n; i++) {
      const a = (i / n) * Math.PI * 2;
      const wobble =
        1 +
        0.09 * Math.sin(3 * a + k * 0.35) +
        0.05 * Math.sin(5 * a - k * 0.2) +
        0.03 * Math.cos(7 * a + k * 0.5);
      const x = cx + Math.cos(a) * r * 1.35 * wobble;
      const y = cy + Math.sin(a) * r * wobble;
      pts.push(`${i ? "L" : "M"}${x.toFixed(1)} ${y.toFixed(1)}`);
    }
    out.push(pts.join(" ") + "Z");
  }
  return out;
}

/** The app's abstract background: two soft light pools and fading contour lines. */
export function Backdrop() {
  const lines = useMemo(() => contours(22, 1180, 120, 40, 26), []);
  return (
    <div aria-hidden className="pointer-events-none fixed inset-0 -z-10 overflow-hidden">
      <div className="absolute -top-40 right-[-10%] h-[520px] w-[720px] rounded-full bg-phosphor/[0.07] blur-[120px]" />
      <div className="absolute -top-24 left-[-15%] h-[420px] w-[560px] rounded-full bg-signal-cyan/[0.05] blur-[120px]" />
      <svg
        className="absolute inset-0 h-full w-full"
        viewBox="0 0 1440 900"
        preserveAspectRatio="xMaxYMin slice"
        style={{
          maskImage: "radial-gradient(ellipse 60% 70% at 82% 10%, black 0%, transparent 75%)",
          WebkitMaskImage: "radial-gradient(ellipse 60% 70% at 82% 10%, black 0%, transparent 75%)",
        }}
      >
        {lines.map((d, i) => (
          <path key={i} d={d} fill="none" stroke="#39ff8b" strokeOpacity={0.05 + (i % 5 === 0 ? 0.05 : 0)} strokeWidth={1} />
        ))}
      </svg>
    </div>
  );
}
