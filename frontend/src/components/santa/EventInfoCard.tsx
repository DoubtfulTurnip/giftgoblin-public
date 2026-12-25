import { PiggyBank, UserRound } from 'lucide-react';
import { Card, CardContent } from '../ui';
import { formatPrice } from '../../utils/currency';
import type { SantaEventInfo } from '../../types/santa';

export function EventInfoCard({ event, hideBudget }: { event: SantaEventInfo; hideBudget?: boolean }) {
  const budget = !hideBudget && event.budget != null ? formatPrice(event.budget, event.currency || 'GBP') : null;
  if (!budget && !event.organiser_name && !event.description) return null;
  return (
    <Card>
      <CardContent className="space-y-3">
        <h2 className="font-display text-lg text-text-primary">About this Secret Santa</h2>
        <ul className="space-y-2 text-sm text-text-primary">
          {budget && (
            <li className="flex items-center gap-2">
              <PiggyBank className="h-4 w-4 shrink-0 text-goblin-600 dark:text-goblin-400" aria-hidden="true" />
              <span>Budget {budget}</span>
            </li>
          )}
          {event.organiser_name && (
            <li className="flex items-center gap-2">
              <UserRound className="h-4 w-4 shrink-0 text-goblin-600 dark:text-goblin-400" aria-hidden="true" />
              <span>Organised by {event.organiser_name}</span>
            </li>
          )}
        </ul>
        {event.description && (
          <p className="whitespace-pre-line rounded-lg bg-surface-overlay p-3 text-sm text-text-secondary">
            {event.description}
          </p>
        )}
      </CardContent>
    </Card>
  );
}
