import { useId } from 'react';

export function nextChristmasYear() {
  const now = new Date();
  return now.getFullYear() + (now.getMonth() === 11 && now.getDate() > 25 ? 1 : 0);
}

export function ChristmasEndField({ year, onChange }: { year: number | null; onChange: (year: number | null) => void }) {
  const id = useId();
  const first = nextChristmasYear();
  const years = [...new Set([...(year != null ? [year] : []), ...Array.from({ length: 6 }, (_, i) => first + i)])].sort();
  return (
    <fieldset className="space-y-2 rounded-lg border border-border p-3">
      <legend className="px-1 font-medium text-text-primary">Automatic ending</legend>
      <label className="flex min-h-[44px] items-center gap-3 text-text-primary">
        <input type="checkbox" checked={year != null} onChange={(e) => onChange(e.target.checked ? first : null)} />
        End automatically on Christmas Day
      </label>
      {year != null && (
        <label htmlFor={id} className="flex flex-wrap items-center gap-2 text-text-primary">
          Christmas year
          <select id={id} aria-label="Christmas year" className="min-h-[44px] rounded-lg border border-border bg-surface px-3"
            value={year} onChange={(e) => onChange(Number(e.target.value))}>
            {years.map((y) => <option key={y} value={y}>{y}</option>)}
          </select>
        </label>
      )}
      <p className="text-sm text-text-secondary">
        Ends at the end of 25 December in your profile timezone (UTC if unset). History is kept and private gift links close.
      </p>
    </fieldset>
  );
}
