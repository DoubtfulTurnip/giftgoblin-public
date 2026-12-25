import React from 'react';
import { clsx } from 'clsx';
import { PricePoint } from '../types';

interface SparklineProps {
  points: PricePoint[];
  trend: 'down' | 'up' | 'flat';
  label: string;
  targetPrice?: number | null;
  className?: string;
}

const W = 144;
const H = 48;
const PAD_X = 4;
const PAD_Y = 6;
const MIN_SPAN_PCT = 0.12;

const TREND_COLOUR = {
  down: 'text-goblin-600 dark:text-goblin-400',
  up: 'text-red-600 dark:text-red-400',
  flat: 'text-text-secondary',
};

export function Sparkline({ points, trend, label, targetPrice, className }: SparklineProps) {
  if (points.length < 2) {
    return (
      <svg viewBox={`0 0 ${W} ${H}`} className={clsx('block text-text-secondary', className)} role="img" aria-label={label}>
        <line x1={PAD_X} y1={H / 2} x2={W - PAD_X} y2={H / 2} stroke="currentColor" strokeWidth="1.5" strokeDasharray="3 3" opacity="0.6" />
      </svg>
    );
  }

  const times = points.map(p => new Date(p.recorded_at).getTime());
  const tMin = times[0];
  const span = times[times.length - 1] - tMin || 1;
  const prices = points.map(p => p.price);
  const last = prices[prices.length - 1];
  const dataLo = Math.min(...prices);
  const dataHi = Math.max(...prices);

  let lo = dataLo;
  let hi = dataHi;
  const showTarget = targetPrice != null && targetPrice > 0 && targetPrice >= dataLo * 0.75 && targetPrice <= dataHi * 1.25;
  if (showTarget) {
    lo = Math.min(lo, targetPrice as number);
    hi = Math.max(hi, targetPrice as number);
  }
  const minSpan = Math.max(dataHi, 1) * MIN_SPAN_PCT;
  if (hi - lo < minSpan) {
    const mid = (hi + lo) / 2;
    lo = mid - minSpan / 2;
    hi = mid + minSpan / 2;
  }
  const range = hi - lo;

  const toX = (t: number) => PAD_X + ((t - tMin) / span) * (W - PAD_X * 2);
  const toY = (p: number) => H - PAD_Y - ((p - lo) / range) * (H - PAD_Y * 2);

  let d = `M ${toX(times[0]).toFixed(1)} ${toY(prices[0]).toFixed(1)}`;
  let prevY = toY(prices[0]);
  for (let i = 1; i < points.length; i++) {
    const x = toX(times[i]).toFixed(1);
    d += ` L ${x} ${prevY.toFixed(1)} L ${x} ${toY(prices[i]).toFixed(1)}`;
    prevY = toY(prices[i]);
  }
  const area = `${d} L ${toX(times[times.length - 1]).toFixed(1)} ${H - 1} L ${toX(times[0]).toFixed(1)} ${H - 1} Z`;

  const lowIndex = prices.indexOf(dataLo);
  const showLow = dataLo < last && lowIndex >= 0 && lowIndex < prices.length - 1;

  return (
    <svg viewBox={`0 0 ${W} ${H}`} className={clsx('block', TREND_COLOUR[trend], className)} role="img" aria-label={label}>
      {showTarget && (
        <line
          x1={PAD_X}
          x2={W - PAD_X}
          y1={toY(targetPrice as number)}
          y2={toY(targetPrice as number)}
          stroke="currentColor"
          className="text-gift-500"
          strokeWidth="1"
          strokeDasharray="4 3"
        />
      )}
      <path d={area} fill="currentColor" opacity="0.1" />
      <path d={d} fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinejoin="round" strokeLinecap="round" />
      {showLow && (
        <circle cx={toX(times[lowIndex])} cy={toY(dataLo)} r="2.5" fill="none" stroke="currentColor" strokeWidth="1.25" />
      )}
      <circle cx={toX(times[times.length - 1])} cy={prevY} r="2.75" fill="currentColor" />
    </svg>
  );
}
