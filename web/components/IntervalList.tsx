import Link from "next/link";

export type IntervalRow = {
  key: string;
  label: string;
  href?: string;
  rate: number;
  lo: number;
  hi: number;
  note?: string; // e.g. "higher" / "lower" than overall
  sub?: string; // small text under the label
};

const pct = (x: number) => `${(x * 100).toFixed(1)}%`;

/** Ranked rows: a dot for the rate and a line for its 95% interval, on a shared scale, with the
 *  overall rate as a vertical reference. Values are printed in each row, so nothing hides in a tooltip. */
export default function IntervalList({
  rows,
  overall,
  color,
  max,
}: {
  rows: IntervalRow[];
  overall: number;
  color: string;
  max?: number;
}) {
  const top = max ?? Math.ceil((Math.max(...rows.map((r) => r.hi)) * 100) / 5) * 0.05;
  const at = (v: number) => `${Math.min(100, (v / top) * 100)}%`;
  return (
    <div role="table" className="text-sm">
      <div role="row" className="grid grid-cols-[minmax(0,1fr)_7.5rem] gap-x-3 pb-1 text-xs text-ink-3 sm:grid-cols-[minmax(0,17rem)_minmax(0,1fr)_7.5rem]">
        <span role="columnheader" />
        <span role="columnheader" className="relative hidden h-4 sm:block">
          <span className="absolute -translate-x-1/2 whitespace-nowrap" style={{ left: at(overall) }}>
            all {pct(overall)}
          </span>
        </span>
        <span role="columnheader" className="text-right">
          rate [95% CI]
        </span>
      </div>
      {rows.map((r) => (
        <div
          role="row"
          key={r.key}
          className="group grid grid-cols-[minmax(0,1fr)_7.5rem] items-center gap-x-3 border-t border-line py-1.5 hover:bg-grid/40 sm:grid-cols-[minmax(0,17rem)_minmax(0,1fr)_7.5rem]"
        >
          <span role="cell" className="min-w-0">
            {r.href ? (
              <Link href={r.href} className="block truncate group-hover:underline">
                {r.label}
              </Link>
            ) : (
              <span className="block truncate">{r.label}</span>
            )}
            {r.sub && <span className="block truncate text-xs text-ink-3">{r.sub}</span>}
          </span>
          <span role="cell" className="relative col-span-2 row-start-2 h-4 sm:col-span-1 sm:row-start-auto" aria-hidden>
            <span className="absolute inset-y-0 w-px bg-[var(--axis)]" style={{ left: at(overall) }} />
            <span
              className="absolute top-1/2 h-0.5 -translate-y-1/2 rounded"
              style={{ left: at(r.lo), width: `calc(${at(r.hi)} - ${at(r.lo)})`, background: color, opacity: 0.45 }}
            />
            <span
              className="absolute top-1/2 h-2.5 w-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full ring-2 ring-[var(--surface)]"
              style={{ left: at(r.rate), background: color }}
            />
          </span>
          <span role="cell" className="num text-right">
            <span className="font-semibold">{pct(r.rate)}</span>{" "}
            <span className="text-xs text-ink-3">
              {pct(r.lo).replace("%", "")}–{pct(r.hi)}
            </span>
            {r.note && (
              <span className={`block text-[11px] ${r.note === "higher" ? "text-higher" : "text-lower"}`}>
                {r.note === "higher" ? "▲ above average" : "▼ below average"}
              </span>
            )}
          </span>
        </div>
      ))}
    </div>
  );
}
