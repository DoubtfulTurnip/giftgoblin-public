import { CalendarDays, PiggyBank, Pencil } from 'lucide-react';
import { clsx } from 'clsx';
import { Button } from '../../ui';
import { motionSafe } from '../santaForm';
import { EndEventButton } from './EndEventButton';
import { OpenMyPageButton } from './OpenMyPageButton';
import { STATUS_STYLE, STATUS_WORDS, budgetText, dateText } from './organiserShared';
import type { SantaEventSummary } from '../../../types/santa';

interface EventHeaderProps {
  groupId: number;
  event: SantaEventSummary;
  onEdit: () => void;
}

export function EventHeader({ groupId, event, onEdit }: EventHeaderProps) {
  const budget = budgetText(event);
  const draw = dateText(event.draw_date);
  const facts: { icon: React.ReactNode; text: string }[] = [];
  if (budget) facts.push({ icon: <PiggyBank className="h-4 w-4" aria-hidden="true" />, text: `Budget ${budget}` });
  if (event.auto_end_at) facts.push({ icon: <CalendarDays className="h-4 w-4" aria-hidden="true" />, text: 'Auto-end: 25 Dec ' + new Date(event.auto_end_at).getUTCFullYear() + ' (' + (event.auto_end_timezone || 'UTC') + ')' });
  if (event.ended_at) facts.push({ icon: <CalendarDays className="h-4 w-4" aria-hidden="true" />, text: 'Ended ' + dateText(event.ended_at) });
  if (draw) facts.push({ icon: <CalendarDays className="h-4 w-4" aria-hidden="true" />, text: `Draw on ${draw}` });

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <h1 className="font-display text-3xl leading-tight text-text-primary break-words">{event.name}</h1>
        <span
          className={clsx(
            'inline-flex items-center rounded-full border px-3 py-1 text-sm font-semibold',
            STATUS_STYLE[event.status]
          )}
        >
          <span className="sr-only">Status: </span>
          {STATUS_WORDS[event.status]}
        </span>
      </div>
      {facts.length > 0 && (
        <ul className="flex flex-wrap gap-x-5 gap-y-1 text-base text-text-secondary">
          {facts.map((f) => (
            <li key={f.text} className="inline-flex items-center gap-1.5">
              {f.icon}
              {f.text}
            </li>
          ))}
        </ul>
      )}
      {event.description && <p className="whitespace-pre-line break-words text-base text-text-secondary">{event.description}</p>}
      {event.status !== 'ended' && <div className="flex flex-wrap gap-2">
        <OpenMyPageButton groupId={groupId} eventId={event.id} eventName={event.name} />
        <Button type="button" variant="secondary" className={clsx('min-h-[44px] gap-2', motionSafe)} onClick={onEdit}>
          <Pencil className="h-4 w-4" aria-hidden="true" />
          Edit details
        </Button>
        <EndEventButton groupId={groupId} eventId={event.id} eventName={event.name} />
      </div>}
    </div>
  );
}
