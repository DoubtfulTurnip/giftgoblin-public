import { useEffect, useRef } from 'react';
import type { ReactNode } from 'react';
import { AlertCircle, ChevronDown } from 'lucide-react';
import { primaryStrongClass } from '../ui';

export const motionSafe = 'motion-reduce:transition-none motion-reduce:active:scale-100';

export const primaryClass = primaryStrongClass;

export const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export const inputClass =
  'block w-full min-h-[44px] rounded-lg border bg-surface-overlay px-3 py-2 text-base text-text-primary ' +
  'placeholder:text-text-muted focus:outline-none focus-visible:ring-2 focus-visible:ring-goblin-500';

export const linkButtonClass =
  'inline-flex min-h-[44px] items-center justify-center rounded-lg bg-goblin-700 px-4 py-2 text-base font-medium text-white ' +
  'hover:bg-goblin-600 focus:outline-none focus-visible:ring-2 focus-visible:ring-goblin-500 focus-visible:ring-offset-2 ' +
  'focus-visible:ring-offset-surface ' +
  motionSafe;

export function formatLongDate(value: string | null): string | null {
  if (!value) return null;
  const d = new Date(value.includes('T') ? value : `${value}T00:00:00`);
  if (Number.isNaN(d.getTime())) return null;
  return d.toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' });
}

export function statusOf(err: unknown): number | undefined {
  return (err as { response?: { status?: number } })?.response?.status;
}

interface FieldProps {
  id: string;
  label: string;
  helper?: string;
  error?: string;
  announce?: boolean;
  children: (describedBy: string | undefined) => ReactNode;
}

export function Field({ id, label, helper, error, announce = false, children }: FieldProps) {
  const helperId = `${id}-help`;
  const errorId = `${id}-error`;
  const describedBy = [helper ? helperId : '', error ? errorId : ''].filter(Boolean).join(' ') || undefined;
  return (
    <div className="space-y-1.5">
      <label htmlFor={id} className="block text-sm font-medium text-text-primary">
        {label}
      </label>
      {children(describedBy)}
      {helper && (
        <p id={helperId} className="text-sm text-text-secondary">
          {helper}
        </p>
      )}
      {error && (
        <p id={errorId} role={announce ? 'alert' : undefined} className="flex items-start gap-1.5 text-sm text-red-700 dark:text-red-400">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{error}</span>
        </p>
      )}
    </div>
  );
}

export interface SummaryEntry {
  id: string;
  text: string;
}

interface ErrorSummaryProps {
  entries: SummaryEntry[];
  focusTick: number;
}

export function ErrorSummary({ entries, focusTick }: ErrorSummaryProps) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (focusTick > 0 && entries.length > 0) ref.current?.focus();
    // Only a new failed submit should move focus.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [focusTick]);
  if (entries.length === 0) return null;
  return (
    <div
      ref={ref}
      tabIndex={-1}
      role="alert"
      className="rounded-lg border border-red-600/50 bg-red-50 p-4 text-sm text-red-900 focus:outline-none focus-visible:ring-2 focus-visible:ring-red-600 dark:bg-red-950/40 dark:text-red-200"
    >
      <p className="font-medium">{entries.length === 1 ? 'There is one thing to fix' : 'There are a few things to fix'}</p>
      <ul className="mt-1 list-disc space-y-1 pl-5">
        {entries.map((entry) => (
          <li key={entry.text}>
            {entry.id ? (
              <a
                href={`#${entry.id}`}
                className="underline"
                onClick={(ev) => {
                  ev.preventDefault();
                  document.getElementById(entry.id)?.focus();
                }}
              >
                {entry.text}
              </a>
            ) : (
              entry.text
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}

interface SectionProps {
  title: string;
  icon: ReactNode;
  children: ReactNode;
  defaultOpen?: boolean;
}

export function Section({ title, icon, children, defaultOpen }: SectionProps) {
  return (
    <details
      open={defaultOpen}
      className="group rounded-xl border border-border bg-surface-raised"
    >
      <summary className="flex min-h-[44px] cursor-pointer list-none items-center justify-between gap-2 rounded-xl px-4 py-2 text-text-primary focus:outline-none focus-visible:ring-2 focus-visible:ring-goblin-500 [&::-webkit-details-marker]:hidden">
        <h2 className="flex items-center gap-2 font-display text-lg font-normal">
          {icon}
          {title}
        </h2>
        <ChevronDown className="h-4 w-4 shrink-0 text-text-secondary transition-transform group-open:rotate-180 motion-reduce:transition-none" aria-hidden="true" />
      </summary>
      <div className="space-y-5 border-t border-border px-4 py-4">{children}</div>
    </details>
  );
}
