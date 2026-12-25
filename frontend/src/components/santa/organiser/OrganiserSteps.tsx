import { Check } from 'lucide-react';
import { clsx } from 'clsx';

const STEPS = [
  { label: 'Invite', optional: false },
  { label: 'Rules', optional: true },
  { label: 'Draw', optional: false },
  { label: 'Follow up', optional: false },
];

interface OrganiserStepsProps {
  /** Index of the step the event is at: 0 Invite, 2 Draw, 3 Follow up, 4 everything done. */
  current: number;
  /** Rules are optional, so they only count as done when there is at least one. */
  rulesCount: number;
  hint: string;
}

export function OrganiserSteps({ current, rulesCount, hint }: OrganiserStepsProps) {
  return (
    <nav aria-label="Progress" className="space-y-3">
      <ol className="grid grid-cols-4 gap-1">
        {STEPS.map((step, index) => {
          const passed = index < current;
          const done = passed && (!step.optional || rulesCount > 0);
          const skipped = passed && !done;
          const isCurrent = index === current;
          const state = done ? ' (done)' : skipped ? ' (optional, skipped)' : isCurrent ? ' (you are here)' : step.optional ? ' (optional, still to come)' : ' (still to come)';
          return (
            <li
              key={step.label}
              aria-current={isCurrent ? 'step' : undefined}
              className="flex flex-col items-center gap-1 text-center"
            >
              <span
                className={clsx(
                  'flex h-8 w-8 items-center justify-center rounded-full border-2 text-sm font-semibold',
                  done && 'border-goblin-600 bg-goblin-600 text-white',
                  isCurrent && 'border-gift-600 bg-gift-300 text-neutral-900',
                  !done && !isCurrent && 'border-border bg-surface text-text-secondary',
                  step.optional && !done && !isCurrent && 'border-dashed'
                )}
              >
                {done ? <Check className="h-4 w-4" aria-hidden="true" /> : index + 1}
              </span>
              <span className={clsx('text-sm', isCurrent ? 'font-semibold text-text-primary' : done ? 'text-text-primary' : 'text-text-secondary')}>
                {step.label}
                <span className="sr-only">{state}</span>
              </span>
              {step.optional && !done && (
                <span aria-hidden="true" className="-mt-1 text-sm text-text-secondary">
                  optional
                </span>
              )}
            </li>
          );
        })}
      </ol>
      <p className="rounded-lg border border-border bg-surface-raised p-3 text-sm text-text-primary">{hint}</p>
    </nav>
  );
}
