import React, { useEffect, useId, useRef, useState } from 'react';
import { Check } from 'lucide-react';
import { currencySymbol, formatPrice } from '../utils/priceFormat';

interface TargetPriceFieldProps {
  currency: string;
  value: number | null;
  onSave: (value: number | null) => Promise<void>;
}

export function TargetPriceField({ currency, value, onSave }: TargetPriceFieldProps) {
  const id = useId();
  const [text, setText] = useState(value === null ? '' : String(value));
  const [error, setError] = useState<string | null>(null);
  const [state, setState] = useState<'idle' | 'saving' | 'saved'>('idle');
  const timer = useRef<ReturnType<typeof setTimeout>>();

  useEffect(() => {
    setText(value === null ? '' : String(value));
  }, [value]);

  useEffect(() => () => clearTimeout(timer.current), []);

  const commit = async () => {
    const trimmed = text.trim();
    let next: number | null = null;
    if (trimmed !== '') {
      next = Number(trimmed.replace(/[,\s]/g, '').replace(/^[^\d.-]+/, ''));
      if (!Number.isFinite(next) || next <= 0) {
        setError('Enter a price above zero, or leave blank to clear it.');
        return;
      }
    }
    setError(null);
    if (next === value) return;
    setState('saving');
    try {
      await onSave(next);
      setState('saved');
      clearTimeout(timer.current);
      timer.current = setTimeout(() => setState('idle'), 2000);
    } catch {
      setState('idle');
      setError('Could not save the target. Try again.');
    }
  };

  const describedBy = `${id}-help${error ? ` ${id}-error` : ''}`;

  return (
    <div>
      <label htmlFor={id} className="block text-xs font-medium text-text-secondary uppercase tracking-wide mb-1.5">
        Alert me at or below
      </label>
      <div className="flex items-center gap-2">
        <div className="relative w-40">
          <span
            className="pointer-events-none absolute inset-y-0 left-3 flex items-center text-sm text-text-secondary"
            aria-hidden="true"
          >
            {currencySymbol(currency)}
          </span>
          <input
            id={id}
            type="text"
            inputMode="decimal"
            autoComplete="off"
            value={text}
            placeholder="No target"
            onChange={e => { setText(e.target.value); if (error) setError(null); }}
            onBlur={commit}
            onKeyDown={e => { if (e.key === 'Enter') { e.preventDefault(); commit(); } }}
            aria-invalid={!!error}
            aria-describedby={describedBy}
            className={
              'block w-full rounded-lg border bg-surface-overlay pl-8 pr-3 py-2 min-h-[44px] sm:min-h-0 text-text-primary tabular-nums ' +
              'placeholder:text-text-secondary focus:outline-none focus:ring-1 transition-colors duration-150 ' +
              (error
                ? 'border-red-500 focus:border-red-500 focus:ring-red-500'
                : 'border-border focus:border-goblin-500 focus:ring-goblin-500')
            }
          />
        </div>
        <span className="text-sm text-text-secondary min-w-[4.5rem]" aria-live="polite">
          {state === 'saving' && 'Saving…'}
          {state === 'saved' && (
            <span className="inline-flex items-center gap-1 text-goblin-700 dark:text-goblin-400">
              <Check className="w-4 h-4" aria-hidden="true" /> Saved
            </span>
          )}
        </span>
      </div>
      {error && (
        <p id={`${id}-error`} className="mt-1.5 text-sm text-red-700 dark:text-red-400" role="alert">{error}</p>
      )}
      <p id={`${id}-help`} className="mt-1.5 text-xs text-text-secondary">
        {value !== null
          ? `We'll email you when the price drops to ${formatPrice(value, currency)} or lower.`
          : "Leave blank to be told about every price drop. Set a price to only hear about the one you want."}
      </p>
    </div>
  );
}
