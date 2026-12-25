import { Check, MinusCircle } from 'lucide-react';
import { clsx } from 'clsx';
import type { SantaParticipantStatus } from '../../types/santa';

interface RosterPerson {
  display_name: string;
  status: SantaParticipantStatus;
}

interface RosterListProps {
  people: RosterPerson[];
}

export function RosterList({ people }: RosterListProps) {
  return (
    <ul className="divide-y divide-border rounded-lg border border-border bg-surface-raised">
      {people.map((person, index) => {
        const isIn = person.status === 'in';
        const label = isIn ? 'In' : person.status === 'opted_out' ? 'Opted out' : 'Not taking part';
        return (
          <li key={`${person.display_name}-${index}`} className="flex min-h-[44px] items-center justify-between gap-3 px-4 py-2">
            <span className={clsx('min-w-0 break-words text-base', isIn ? 'text-text-primary' : 'text-text-secondary')}>
              {person.display_name}
            </span>
            <span
              className={clsx(
                'inline-flex flex-shrink-0 items-center gap-1.5 rounded-full border px-2.5 py-1 text-sm font-medium',
                isIn
                  ? 'border-goblin-200 bg-goblin-100 text-goblin-800 dark:border-goblin-800/40 dark:bg-goblin-950/60 dark:text-goblin-300'
                  : 'border-border bg-surface-overlay text-text-secondary'
              )}
            >
              {isIn ? <Check className="h-4 w-4" aria-hidden="true" /> : <MinusCircle className="h-4 w-4" aria-hidden="true" />}
              {label}
            </span>
          </li>
        );
      })}
    </ul>
  );
}
