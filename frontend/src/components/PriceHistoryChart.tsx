import React, { useCallback, useEffect, useId, useMemo, useRef, useState } from 'react';
import { ArrowDownRight, ArrowUpRight, Minus, Table } from 'lucide-react';
import { clsx } from 'clsx';
import { PricePoint } from '../types';
import { formatDate, formatDateShort, formatPct, formatPrice } from '../utils/priceFormat';

export type PriceRange = '30d' | '90d' | 'all';

const RANGE_DAYS: Record<PriceRange, number | null> = { '30d': 30, '90d': 90, all: null };
const DAY_MS = 86_400_000;
const MIN_POINTS_FOR_CHART = 4;

interface PriceHistoryChartProps {
  history: PricePoint[];
  currency: string;
  targetPrice?: number | null;
  range?: PriceRange;
}

const DEFAULT_W = 500;
const MIN_W = 260;
const MAX_W = 900;
const H = 190;
const PAD = { top: 16, right: 16, bottom: 28, left: 60 };
const CHART_H = H - PAD.top - PAD.bottom;
const BOTTOM = PAD.top + CHART_H;

export function ChangeIndicator({ pct, className }: { pct: number | null; className?: string }) {
  if (pct === null || pct === 0) {
    return (
      <span className={clsx('inline-flex items-center gap-1 text-text-secondary', className)}>
        <Minus className="w-3.5 h-3.5" aria-hidden="true" />
        No change
      </span>
    );
  }
  const down = pct < 0;
  const Icon = down ? ArrowDownRight : ArrowUpRight;
  return (
    <span
      className={clsx(
        'inline-flex items-center gap-1 font-medium',
        down ? 'text-goblin-700 dark:text-goblin-400' : 'text-red-700 dark:text-red-400',
        className
      )}
    >
      <Icon className="w-3.5 h-3.5" aria-hidden="true" />
      {down ? 'Down' : 'Up'} {formatPct(pct)}
    </span>
  );
}

function StatTile({ label, children, sub }: { label: string; children: React.ReactNode; sub?: string }) {
  return (
    <div className="bg-surface-overlay rounded-lg px-3 py-2">
      <p className="text-xs text-text-secondary mb-0.5">{label}</p>
      <p className="font-semibold text-text-primary text-sm tabular-nums">{children}</p>
      {sub && <p className="text-xs text-text-secondary mt-0.5">{sub}</p>}
    </div>
  );
}

export function PriceHistoryChart({ history, currency, targetPrice = null, range = 'all' }: PriceHistoryChartProps) {
  const gradId = useId().replace(/:/g, '');
  const tableId = useId();
  const svgRef = useRef<SVGSVGElement>(null);
  const [wrapEl, setWrapEl] = useState<HTMLDivElement | null>(null);
  const [W, setW] = useState(DEFAULT_W);
  const CHART_W = W - PAD.left - PAD.right;
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);
  const [showTable, setShowTable] = useState(false);

  useEffect(() => {
    const el = wrapEl;
    if (!el || typeof ResizeObserver === 'undefined') return;
    const observer = new ResizeObserver(entries => {
      const width = Math.round(entries[0].contentRect.width);
      if (width > 0) setW(Math.min(MAX_W, Math.max(MIN_W, width)));
    });
    observer.observe(el);
    return () => observer.disconnect();
  }, [wrapEl]);

  const view = useMemo(() => {
    const all = [...history]
      .map(p => ({ price: p.price, iso: p.recorded_at, t: new Date(p.recorded_at).getTime() }))
      .sort((a, b) => a.t - b.t);
    const days = RANGE_DAYS[range];
    let points = all;
    let carry: number | null = null;
    let cutoff: number | null = null;
    if (days !== null) {
      cutoff = Date.now() - days * DAY_MS;
      const before = all.filter(p => p.t < cutoff!);
      points = all.filter(p => p.t >= cutoff!);
      if (before.length && points.length) carry = before[before.length - 1].price;
    }
    return { all, points, carry, cutoff, days };
  }, [history, range]);

  const { points, carry } = view;

  const geometry = useMemo(() => {
    if (points.length < MIN_POINTS_FOR_CHART) return null;
    const tMin = carry !== null && view.cutoff !== null ? view.cutoff : points[0].t;
    const tMax = points[points.length - 1].t;
    const span = tMax - tMin || 1;

    const values = points.map(p => p.price);
    if (carry !== null) values.push(carry);
    if (targetPrice) values.push(targetPrice);
    const lo = Math.min(...values);
    const hi = Math.max(...values);
    const pad = (hi - lo || Math.max(hi * 0.1, 1)) * 0.1;
    const yMin = lo - pad;
    const yMax = hi + pad;

    const toX = (t: number) => PAD.left + ((t - tMin) / span) * CHART_W;
    const toY = (p: number) => PAD.top + CHART_H - ((p - yMin) / (yMax - yMin)) * CHART_H;

    const placed = points.map(p => ({ ...p, x: toX(p.t), y: toY(p.price) }));
    const startX = carry !== null ? PAD.left : placed[0].x;
    const startY = carry !== null ? toY(carry) : placed[0].y;
    let d = `M ${startX.toFixed(1)} ${startY.toFixed(1)}`;
    let prevY = startY;
    placed.forEach((p, i) => {
      if (i === 0 && carry === null) return;
      d += ` L ${p.x.toFixed(1)} ${prevY.toFixed(1)} L ${p.x.toFixed(1)} ${p.y.toFixed(1)}`;
      prevY = p.y;
    });
    const last = placed[placed.length - 1];
    const area = `${d} L ${last.x.toFixed(1)} ${BOTTOM} L ${startX.toFixed(1)} ${BOTTOM} Z`;

    let lowestIdx = 0;
    placed.forEach((p, i) => { if (p.price < placed[lowestIdx].price) lowestIdx = i; });

    const yTicks = [yMax - pad, (yMax + yMin) / 2, yMin + pad].map(v => ({ v, y: toY(v) }));
    const xTicks = [0, 1, 2, 3].map(i => {
      const t = tMin + (span * i) / 3;
      return { t, x: toX(t), anchor: i === 0 ? 'start' : i === 3 ? 'end' : 'middle' } as const;
    });

    return { tMin, tMax, span, toX, toY, placed, d, area, lowestIdx, yTicks, xTicks };
  }, [points, carry, view.cutoff, targetPrice, W, CHART_W]);

  const moveTo = useCallback((idx: number | null) => setHoverIdx(idx), []);

  const handlePointer = useCallback((e: React.PointerEvent<SVGRectElement>) => {
    if (!svgRef.current || !geometry) return;
    const rect = svgRef.current.getBoundingClientRect();
    const x = (e.clientX - rect.left) * (W / rect.width);
    const t = geometry.tMin + ((x - PAD.left) / CHART_W) * geometry.span;
    let best = 0;
    geometry.placed.forEach((p, i) => {
      if (Math.abs(p.t - t) < Math.abs(geometry.placed[best].t - t)) best = i;
    });
    setHoverIdx(best);
  }, [geometry, W, CHART_W]);

  const handleKeyDown = useCallback((e: React.KeyboardEvent) => {
    if (!geometry) return;
    const last = geometry.placed.length - 1;
    if (e.key === 'ArrowRight') setHoverIdx(i => (i === null ? 0 : Math.min(last, i + 1)));
    else if (e.key === 'ArrowLeft') setHoverIdx(i => (i === null ? last : Math.max(0, i - 1)));
    else if (e.key === 'Home') setHoverIdx(0);
    else if (e.key === 'End') setHoverIdx(last);
    else if (e.key === 'Escape') setHoverIdx(null);
    else return;
    e.preventDefault();
  }, [geometry]);

  if (history.length === 0) {
    return (
      <div className="flex flex-col items-center justify-center py-10 text-text-secondary text-sm">
        <p>No price history yet.</p>
        <p className="text-xs mt-1">Price checks will appear here once they run.</p>
      </div>
    );
  }

  if (points.length === 0) {
    return (
      <div className="text-center py-8 text-sm text-text-secondary">
        <p>No price checks in this period.</p>
        <p className="text-xs mt-1">Choose a longer range to see earlier checks.</p>
      </div>
    );
  }

  const current = points[points.length - 1].price;
  const base = carry ?? points[0].price;
  const pctChange = base ? ((current - base) / base) * 100 : null;
  const lowest = points.reduce((a, b) => (b.price < a.price ? b : a), points[0]);
  const periodLabel = range === 'all' ? 'Since first check' : `Last ${view.days} days`;

  const stats = (
    <div className="grid grid-cols-3 gap-3 mb-4">
      <StatTile label="Current">{formatPrice(current, currency)}</StatTile>
      <StatTile label="Lowest" sub={formatDateShort(lowest.iso)}>
        <span className="text-goblin-700 dark:text-goblin-400">{formatPrice(lowest.price, currency)}</span>
      </StatTile>
      <StatTile label={periodLabel}>
        <ChangeIndicator pct={pctChange === null ? null : Math.round(pctChange * 10) / 10} />
      </StatTile>
    </div>
  );

  if (!geometry) {
    return (
      <div>
        {stats}
        <p className="text-sm text-text-secondary mb-2">
          {points.length === 1 ? 'One price check' : `${points.length} price checks`} recorded.
          A chart appears once there are {MIN_POINTS_FOR_CHART} or more.
        </p>
        <ul className="divide-y divide-border-subtle text-sm">
          {[...points].reverse().map(p => (
            <li key={p.iso} className="flex justify-between py-1.5">
              <span className="text-text-secondary">{formatDate(p.iso)}</span>
              <span className="font-medium text-text-primary tabular-nums">{formatPrice(p.price, currency)}</span>
            </li>
          ))}
        </ul>
      </div>
    );
  }

  const active = hoverIdx !== null ? geometry.placed[hoverIdx] : null;
  const lowestPt = geometry.placed[geometry.lowestIdx];
  const lowestLabelBelow = lowestPt.y + 18 < BOTTOM;
  const lowestAnchor = lowestPt.x < PAD.left + 36 ? 'start' : lowestPt.x > W - PAD.right - 36 ? 'end' : 'middle';
  const summary =
    `Price history chart. ${points.length} checks from ${formatDate(points[0].iso)} to ${formatDate(points[points.length - 1].iso)}. ` +
    `Currently ${formatPrice(current, currency)}, lowest ${formatPrice(lowest.price, currency)}.` +
    (targetPrice ? ` Your target is ${formatPrice(targetPrice, currency)}.` : '') +
    ' Use the left and right arrow keys to step through checks.';

  const targetOnLeft = lowestPt.x > PAD.left + CHART_W / 2;
  const tooltipLeft = active ? active.x > W * 0.6 : false;

  return (
    <div>
      {stats}

      <div
        ref={setWrapEl}
        role="group"
        aria-roledescription="chart"
        aria-label={summary}
        tabIndex={0}
        onKeyDown={handleKeyDown}
        onBlur={() => moveTo(null)}
        className="rounded-lg focus:outline-none focus-visible:ring-2 focus-visible:ring-goblin-500"
      >
        <svg
          ref={svgRef}
          viewBox={`0 0 ${W} ${H}`}
          className="w-full block text-goblin-600 dark:text-goblin-400"
          style={{ touchAction: 'pan-y' }}
          aria-hidden="true"
        >
          <defs>
            <linearGradient id={gradId} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="currentColor" stopOpacity="0.28" />
              <stop offset="100%" stopColor="currentColor" stopOpacity="0.02" />
            </linearGradient>
          </defs>

          {geometry.yTicks.map(({ y }, i) => (
            <line key={i} x1={PAD.left} y1={y} x2={PAD.left + CHART_W} y2={y}
              className="stroke-border" strokeWidth="1" strokeDasharray="4 3" />
          ))}

          <path d={geometry.area} fill={`url(#${gradId})`} />
          <path d={geometry.d} fill="none" stroke="currentColor" strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" />

          {targetPrice ? (
            <g className="text-gift-600 dark:text-gift-400">
              <line x1={PAD.left} y1={geometry.toY(targetPrice)} x2={PAD.left + CHART_W} y2={geometry.toY(targetPrice)}
                stroke="currentColor" strokeWidth="1.5" strokeDasharray="6 4" />
              <text
                x={targetOnLeft ? PAD.left + 4 : PAD.left + CHART_W}
                y={geometry.toY(targetPrice) - 5}
                textAnchor={targetOnLeft ? 'start' : 'end'}
                fill="currentColor" style={{ fontSize: 11, fontWeight: 600 }}>
                Target {formatPrice(targetPrice, currency)}
              </text>
            </g>
          ) : null}

          {geometry.placed.length <= 24 && geometry.placed.map((p, i) => (
            <circle key={i} cx={p.x} cy={p.y} r="2.5" className="fill-surface" stroke="currentColor" strokeWidth="1.5" />
          ))}

          <circle cx={lowestPt.x} cy={lowestPt.y} r="5" fill="none" stroke="currentColor" strokeWidth="2" />
          <text
            x={lowestPt.x}
            y={lowestLabelBelow ? lowestPt.y + 17 : lowestPt.y - 10}
            textAnchor={lowestAnchor}
            className="fill-text-secondary"
            style={{ fontSize: 11, fontWeight: 600 }}
          >
            Lowest
          </text>

          {geometry.yTicks.map(({ v, y }, i) => (
            <text key={i} x={PAD.left - 6} y={y + 3.5} textAnchor="end" className="fill-text-secondary" style={{ fontSize: 11 }}>
              {formatPrice(v, currency)}
            </text>
          ))}
          {geometry.xTicks.map(({ t, x, anchor }, i) => (
            <text key={i} x={x} y={H - 8} textAnchor={anchor} className="fill-text-secondary" style={{ fontSize: 11 }}>
              {formatDateShort(new Date(t).toISOString())}
            </text>
          ))}

          <rect
            x={PAD.left} y={PAD.top} width={CHART_W} height={CHART_H}
            fill="transparent" style={{ cursor: 'crosshair' }}
            onPointerMove={handlePointer}
            onPointerDown={handlePointer}
            onPointerLeave={e => { if (e.pointerType === 'mouse') moveTo(null); }}
          />

          {active && (
            <g>
              <line x1={active.x} y1={PAD.top} x2={active.x} y2={BOTTOM}
                stroke="currentColor" strokeOpacity="0.5" strokeWidth="1" strokeDasharray="3 2" />
              <circle cx={active.x} cy={active.y} r="5" fill="currentColor" className="stroke-surface" strokeWidth="2" />
              <g transform={`translate(${tooltipLeft ? active.x - 116 : active.x + 10}, ${Math.min(Math.max(PAD.top, active.y - 18), BOTTOM - 38)})`}>
                <rect width="106" height="38" rx="6" className="fill-ink-800" opacity="0.95" />
                <text x="8" y="15" style={{ fontSize: 11 }} className="fill-ink-300">{formatDate(active.iso)}</text>
                <text x="8" y="30" style={{ fontSize: 12, fontWeight: 600 }} className="fill-ink-50">{formatPrice(active.price, currency)}</text>
              </g>
            </g>
          )}
        </svg>
      </div>

      <p className="sr-only" aria-live="polite">
        {active ? `${formatDate(active.iso)}: ${formatPrice(active.price, currency)}` : ''}
      </p>

      <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-xs text-text-secondary">
        <p>
          {points.length} price checks · since {formatDate(points[0].iso)}
        </p>
        <button
          type="button"
          onClick={() => setShowTable(v => !v)}
          aria-expanded={showTable}
          aria-controls={tableId}
          className="inline-flex items-center gap-1.5 min-h-[44px] sm:min-h-0 px-2 py-1 rounded-md font-medium text-text-secondary hover:text-text-primary hover:bg-surface-overlay transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-goblin-500"
        >
          <Table className="w-3.5 h-3.5" aria-hidden="true" />
          {showTable ? 'Hide table' : 'View as table'}
        </button>
      </div>

      {showTable && (
        <div id={tableId} className="mt-2 max-h-56 overflow-auto rounded-lg border border-border-subtle">
          <table className="w-full text-sm">
            <caption className="sr-only">Recorded prices, newest first</caption>
            <thead className="bg-surface-overlay text-left text-xs text-text-secondary">
              <tr>
                <th scope="col" className="px-3 py-1.5 font-medium">Date</th>
                <th scope="col" className="px-3 py-1.5 font-medium text-right">Price</th>
                <th scope="col" className="px-3 py-1.5 font-medium text-right">Change</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border-subtle">
              {[...points].reverse().map((p, i, arr) => {
                const prev = arr[i + 1];
                const delta = prev && prev.price ? ((p.price - prev.price) / prev.price) * 100 : null;
                return (
                  <tr key={p.iso}>
                    <td className="px-3 py-1.5 text-text-secondary">{formatDate(p.iso)}</td>
                    <td className="px-3 py-1.5 text-right font-medium text-text-primary tabular-nums">{formatPrice(p.price, currency)}</td>
                    <td className="px-3 py-1.5 text-right tabular-nums">
                      {delta === null
                        ? <span className="text-text-secondary">First check</span>
                        : <ChangeIndicator pct={Math.round(delta * 10) / 10} className="justify-end" />}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
