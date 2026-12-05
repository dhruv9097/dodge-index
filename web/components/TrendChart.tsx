"use client";

import { useEffect, useRef, useState } from "react";

type Iv = { rate: number; lo: number; hi: number };
export type TrendPoint = { year: number; n?: number; main_no: Iv; evasive: Iv };

const SERIES = [
  { key: "main_no", label: "Main question not answered", color: "var(--main)", wash: "var(--main-wash)" },
  { key: "evasive", label: "Evasive (deflect or dodge)", color: "var(--evasive)", wash: "var(--evasive-wash)" },
] as const;

function useWidth<T extends HTMLElement>() {
  const ref = useRef<T>(null);
  const [w, setW] = useState(640);
  useEffect(() => {
    if (!ref.current) return;
    const ro = new ResizeObserver(([e]) => setW(Math.round(e.contentRect.width)));
    ro.observe(ref.current);
    return () => ro.disconnect();
  }, []);
  return [ref, w] as const;
}

const pct = (x: number) => `${(x * 100).toFixed(1)}%`;

/** Rate per year with 95% intervals, for both measures on one percentage axis. Optional grey
 *  reference lines (`overall`) show the all-ministry rate for comparison. */
export default function TrendChart({
  points,
  overall,
  height = 300,
  caption,
}: {
  points: TrendPoint[];
  overall?: Record<number, { main_no: number; evasive: number }>;
  height?: number;
  caption?: string;
}) {
  const [ref, width] = useWidth<HTMLDivElement>();
  const [hover, setHover] = useState<number | null>(null);
  const m = { top: 16, right: width < 520 ? 16 : 150, bottom: 28, left: 40 };
  const iw = Math.max(width - m.left - m.right, 100);
  const ih = height - m.top - m.bottom;
  const years = points.map((p) => p.year);
  const x0 = Math.min(...years);
  const x1 = Math.max(...years);
  const yMax = Math.max(0.1, ...points.map((p) => p.main_no.hi), ...points.map((p) => p.evasive.hi));
  const step = yMax > 0.3 ? 0.1 : 0.05;
  const top = Math.ceil(yMax / step) * step;
  const ticks = Array.from({ length: Math.round(top / step) + 1 }, (_, i) => i * step);
  const x = (yr: number) => m.left + (x1 === x0 ? iw / 2 : ((yr - x0) / (x1 - x0)) * iw);
  const y = (v: number) => m.top + ih - (v / top) * ih;
  const line = (k: "main_no" | "evasive") => points.map((p, i) => `${i ? "L" : "M"}${x(p.year)},${y(p[k].rate)}`).join("");
  const band = (k: "main_no" | "evasive") =>
    points.map((p, i) => `${i ? "L" : "M"}${x(p.year)},${y(p[k].hi)}`).join("") +
    [...points].reverse().map((p) => `L${x(p.year)},${y(p[k].lo)}`).join("") +
    "Z";
  const last = points[points.length - 1];
  const hp = hover === null ? null : points.find((p) => p.year === hover) ?? null;
  const labelEnds = width >= 520;

  function onMove(e: React.PointerEvent<SVGRectElement>) {
    const r = e.currentTarget.getBoundingClientRect();
    const px = e.clientX - r.left;
    const yr = x0 + Math.round((px / r.width) * (x1 - x0));
    setHover(Math.min(x1, Math.max(x0, yr)));
  }

  return (
    <figure>
      <div className="mb-3 flex flex-wrap gap-x-5 gap-y-1 text-sm text-ink-2" aria-hidden>
        {SERIES.map((s) => (
          <span key={s.key} className="flex items-center gap-2">
            <span className="inline-block h-0.5 w-4 rounded" style={{ background: s.color }} />
            {s.label}
          </span>
        ))}
        {overall && (
          <span className="flex items-center gap-2">
            <span className="inline-block h-px w-4 bg-ink-3" />
            All ministries
          </span>
        )}
      </div>
      <div ref={ref} className="relative">
        <svg width={width} height={height} role="img" aria-label={caption ?? "Rates by year"} className="block">
          {ticks.map((t) => (
            <g key={t}>
              <line x1={m.left} x2={m.left + iw} y1={y(t)} y2={y(t)} stroke={t === 0 ? "var(--axis)" : "var(--grid)"} />
              <text x={m.left - 8} y={y(t)} dy="0.32em" textAnchor="end" className="num fill-ink-3 text-[11px]">
                {Math.round(t * 100)}%
              </text>
            </g>
          ))}
          {years.map((yr, i) =>
            width < 520 && i % 2 && yr !== x1 ? null : (
              <text key={yr} x={x(yr)} y={height - 8} textAnchor="middle" className="num fill-ink-3 text-[11px]">
                {width < 520 ? `’${String(yr).slice(2)}` : yr}
              </text>
            ),
          )}
          {overall &&
            (["main_no", "evasive"] as const).map((k) => (
              <path
                key={k}
                d={points.map((p, i) => `${i ? "L" : "M"}${x(p.year)},${y(overall[p.year]?.[k] ?? 0)}`).join("")}
                fill="none"
                stroke="var(--ink-3)"
                strokeWidth={1}
              />
            ))}
          {SERIES.map((s) => (
            <g key={s.key}>
              <path d={band(s.key)} fill={s.wash} />
              <path d={line(s.key)} fill="none" stroke={s.color} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
              <circle cx={x(last.year)} cy={y(last[s.key].rate)} r={4} fill={s.color} stroke="var(--surface)" strokeWidth={2} />
              {labelEnds && (
                <text x={x(last.year) + 10} y={y(last[s.key].rate)} dy="0.32em" className="fill-ink text-[12px]">
                  <tspan className="num font-semibold">{pct(last[s.key].rate)}</tspan>
                  <tspan className="fill-ink-2"> {s.key === "main_no" ? "not answered" : "evasive"}</tspan>
                </text>
              )}
            </g>
          ))}
          {hp && (
            <g pointerEvents="none">
              <line x1={x(hp.year)} x2={x(hp.year)} y1={m.top} y2={m.top + ih} stroke="var(--axis)" />
              {SERIES.map((s) => (
                <circle key={s.key} cx={x(hp.year)} cy={y(hp[s.key].rate)} r={4} fill={s.color} stroke="var(--surface)" strokeWidth={2} />
              ))}
            </g>
          )}
          <rect
            x={m.left - 10}
            y={m.top}
            width={iw + 20}
            height={ih}
            fill="transparent"
            onPointerMove={onMove}
            onPointerLeave={() => setHover(null)}
          />
        </svg>
        {hp && (
          <div
            className="pointer-events-none absolute top-2 z-10 min-w-48 rounded-md border border-line bg-surface px-3 py-2 text-xs shadow-sm"
            style={x(hp.year) > width / 2 ? { right: width - x(hp.year) + 12 } : { left: x(hp.year) + 12 }}
          >
            <div className="mb-1 font-medium text-ink-2">
              {hp.year}
              {hp.n ? <span className="num text-ink-3"> · {hp.n.toLocaleString("en-IN")} answers</span> : null}
            </div>
            {SERIES.map((s) => (
              <div key={s.key} className="flex items-center gap-2 py-0.5">
                <span className="inline-block h-0.5 w-3 rounded" style={{ background: s.color }} />
                <span className="num font-semibold text-ink">{pct(hp[s.key].rate)}</span>
                <span className="num text-ink-3">
                  [{pct(hp[s.key].lo)}–{pct(hp[s.key].hi)}]
                </span>
              </div>
            ))}
            {overall?.[hp.year] && (
              <div className="mt-1 text-ink-3">
                All ministries: {pct(overall[hp.year].main_no)} / {pct(overall[hp.year].evasive)}
              </div>
            )}
          </div>
        )}
      </div>
      <details className="mt-3 text-sm text-ink-2">
        <summary className="cursor-pointer text-ink-3 hover:text-ink">Table view</summary>
        <table className="num mt-2 w-full text-left text-[13px]">
          <thead className="text-ink-3">
            <tr>
              <th className="py-1 font-medium">Year</th>
              {points[0].n !== undefined && <th className="py-1 font-medium">Answers</th>}
              <th className="py-1 font-medium">Not answered [95% CI]</th>
              <th className="py-1 font-medium">Evasive [95% CI]</th>
            </tr>
          </thead>
          <tbody>
            {points.map((p) => (
              <tr key={p.year} className="border-t border-line">
                <td className="py-1">{p.year}</td>
                {p.n !== undefined && <td className="py-1">{p.n.toLocaleString("en-IN")}</td>}
                <td className="py-1">
                  {pct(p.main_no.rate)} [{pct(p.main_no.lo)}–{pct(p.main_no.hi)}]
                </td>
                <td className="py-1">
                  {pct(p.evasive.rate)} [{pct(p.evasive.lo)}–{pct(p.evasive.hi)}]
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
      {caption && <figcaption className="mt-2 text-xs leading-relaxed text-ink-3">{caption}</figcaption>}
    </figure>
  );
}
