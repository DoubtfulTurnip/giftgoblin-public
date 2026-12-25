import { Check } from 'lucide-react';
import { clsx } from 'clsx';
import type { SantaEventStatus } from '../../types/santa';

interface SantaStepperProps {
  status: SantaEventStatus;
}

const STEPS = ['Joined', 'Waiting for the draw', 'Draw done', 'Find the perfect gift'];

function currentStep(status: SantaEventStatus): number {
  if (status === 'complete') return STEPS.length;
  if (status === 'drawn') return 3;
  return 1;
}

function sentence(status: SantaEventStatus): string {
  if (status === 'complete') return 'This Secret Santa is complete. Merry Christmas.';
  if (status === 'drawn') return 'The names are drawn. Find a gift they will love and keep it secret until the big day.';
  return 'You have joined. Waiting for the organiser to run the draw.';
}

export function SantaStepper({ status }: SantaStepperProps) {
  const current = currentStep(status);
  return (
    <div className="space-y-3">
      <ol className="space-y-2">
        {STEPS.map((step, index) => {
          const done = index < current;
          const isCurrent = index === current;
          return (
            <li key={step} className="flex min-h-[44px] items-center gap-3" aria-current={isCurrent ? 'step' : undefined}>
              <span
                className={clsx(
                  'flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-full border-2 text-sm font-semibold',
                  done && 'border-goblin-600 bg-goblin-600 text-white',
                  isCurrent && 'border-gift-600 bg-gift-300 text-neutral-900',
                  !done && !isCurrent && 'border-border bg-surface text-text-secondary'
                )}
              >
                {done ? <Check className="h-4 w-4" aria-hidden="true" /> : index + 1}
              </span>
              <span
                className={clsx(
                  'text-base',
                  isCurrent ? 'font-semibold text-text-primary' : done ? 'text-text-primary' : 'text-text-secondary'
                )}
              >
                {step}
                <span className="sr-only">{done ? ' (done)' : isCurrent ? ' (current step)' : ' (still to come)'}</span>
              </span>
            </li>
          );
        })}
      </ol>
      <p role="status" className="rounded-lg border border-border bg-surface-raised p-3 text-sm text-text-primary">
        {sentence(status)}
      </p>
    </div>
  );
}
