import { useState } from 'react';
import type { FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { PiggyBank, Plus, RefreshCw, Settings2, Users } from 'lucide-react';
import { clsx } from 'clsx';
import api from '../services/api';
import { Layout, PageHeader } from '../components/Layout';
import { Button, Card, CardContent, Modal } from '../components/ui';
import { Field, inputClass, motionSafe, primaryClass } from '../components/santa/santaForm';
import { CreateSantaModal } from '../components/santa/organiser/CreateSantaModal';
import { EndEventButton } from '../components/santa/organiser/EndEventButton';
import { DeleteEventButton } from '../components/santa/organiser/DeleteEventModal';
import { OpenMyPageButton } from '../components/santa/organiser/OpenMyPageButton';
import { STATUS_STYLE, STATUS_WORDS, budgetText } from '../components/santa/organiser/organiserShared';
import { santaErrorMessage } from '../utils/santaErrors';
import type { SantaMyEvent } from '../types/santa';

const tag = 'inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-sm font-medium';

function EventCard({ event }: { event: SantaMyEvent }) {
  const budget = budgetText(event);
  return (
    <li>
      <Card>
        <CardContent className="space-y-3">
          <div className="space-y-1">
            <h2 className="font-display text-xl text-text-primary break-words">{event.name}</h2>
            <p className="flex items-center gap-1.5 text-base text-text-secondary">
              <Users className="h-4 w-4 shrink-0" aria-hidden="true" />
              <span className="min-w-0 break-words">{event.group.name}</span>
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <span className={clsx(tag, STATUS_STYLE[event.status])}>
              <span className="sr-only">Status: </span>
              {STATUS_WORDS[event.status]}
            </span>
            <span className={clsx(tag, 'border-border bg-surface-overlay text-text-secondary')}>
              {event.is_organiser ? 'Organiser' : 'Participant'}
            </span>
            {event.my_status === 'opted_out' && (
              <span className={clsx(tag, 'border-border bg-surface-overlay text-text-secondary')}>Opted out</span>
            )}
          </div>
          {budget && (
            <ul className="flex flex-wrap gap-x-5 gap-y-1 text-base text-text-secondary">
              {budget && (
                <li className="inline-flex items-center gap-1.5">
                  <PiggyBank className="h-4 w-4" aria-hidden="true" />
                  Budget {budget}
                </li>
              )}
            </ul>
          )}
          <div className="flex flex-wrap gap-2">
            {event.is_organiser && (
              <Link
                to={`/groups/${event.group.id}/secret-santa/${event.id}`}
                className={clsx(
                  'inline-flex min-h-[44px] items-center gap-2 rounded-lg border border-border bg-surface px-4 text-sm font-medium text-text-primary hover:bg-surface-overlay focus:outline-none focus-visible:ring-2 focus-visible:ring-goblin-500',
                  motionSafe
                )}
              >
                <Settings2 className="h-4 w-4" aria-hidden="true" />
                Manage<span className="sr-only"> {event.name}</span>
              </Link>
            )}
            {event.is_organiser && (
              <DeleteEventButton groupId={event.group.id} eventId={event.id} eventName={event.name} status={event.status} compact />
            )}
            {event.is_organiser && event.status !== 'ended' && <EndEventButton groupId={event.group.id} eventId={event.id} eventName={event.name} />}
            {event.is_member && event.status !== 'ended' && <OpenMyPageButton groupId={event.group.id} eventId={event.id} eventName={event.name} />}
          </div>
          {!event.is_member && !event.is_organiser && (
            <p className="text-sm text-text-secondary">Use the personal link you were sent to open this event.</p>
          )}
        </CardContent>
      </Card>
    </li>
  );
}

function GroupPickModal({
  isOpen,
  groups,
  onClose,
  onPick,
}: {
  isOpen: boolean;
  groups: { id: number; name: string }[];
  onClose: () => void;
  onPick: (id: number) => void;
}) {
  const [value, setValue] = useState('');
  const [error, setError] = useState('');
  const submit = (ev: FormEvent) => {
    ev.preventDefault();
    if (!value) {
      setError('Choose a group.');
      return;
    }
    onPick(Number(value));
  };
  return (
    <Modal isOpen={isOpen} onClose={onClose} title="New event">
      <form onSubmit={submit} noValidate className="space-y-4">
        <Field id="events-group" label="Which group is this for?" error={error}>
          {(d) => (
            <select
              id="events-group"
              value={value}
              onChange={(e) => {
                setValue(e.target.value);
                setError('');
              }}
              aria-invalid={error ? true : undefined}
              aria-describedby={d}
              className={clsx(inputClass, error ? 'border-red-600' : 'border-border')}
            >
              <option value="">Choose a group</option>
              {groups.map((g) => (
                <option key={g.id} value={g.id}>
                  {g.name}
                </option>
              ))}
            </select>
          )}
        </Field>
        <div className="flex flex-wrap justify-end gap-3">
          <Button type="button" variant="secondary" className={clsx('min-h-[44px]', motionSafe)} onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" className={clsx('min-h-[44px]', primaryClass, motionSafe)}>
            Continue
          </Button>
        </div>
      </form>
    </Modal>
  );
}

export function EventsPage() {
  const [picking, setPicking] = useState(false);
  const [creatingFor, setCreatingFor] = useState<number | null>(null);

  const events = useQuery({ queryKey: ['myEvents'], queryFn: () => api.getMyEvents() });
  const groups = useQuery({ queryKey: ['userGroups'], queryFn: () => api.getMyGroups() });
  const owned = (groups.data ?? []).filter((g) => g.is_owner);

  const newEvent = () => {
    if (owned.length === 1) setCreatingFor(owned[0].id);
    else setPicking(true);
  };

  const action = groups.isError ? <button className="underline" onClick={() => groups.refetch()}>Couldn’t load groups. Retry</button> : groups.isLoading ? null : owned.length === 0 ? (
    <Link
      to="/groups"
      className={clsx(
        'inline-flex min-h-[44px] items-center gap-2 rounded-lg border border-border bg-surface px-4 text-sm font-medium text-text-primary hover:bg-surface-overlay focus:outline-none focus-visible:ring-2 focus-visible:ring-goblin-500',
        motionSafe
      )}
    >
      <Users className="h-4 w-4" aria-hidden="true" />
      Create a group first
    </Link>
  ) : (
    <Button type="button" className={clsx('min-h-[44px] gap-2', primaryClass, motionSafe)} onClick={newEvent}>
      <Plus className="h-4 w-4" aria-hidden="true" />
      New event
    </Button>
  );

  return (
    <Layout>
      <PageHeader title="Events" action={action} />
      <div aria-busy={events.isLoading}>
        {events.isLoading ? (
          <div role="status">
            <span className="sr-only">Loading your events</span>
            <ul className="space-y-4" aria-hidden="true">
              {[0, 1].map((i) => (
                <li key={i} className="space-y-3 rounded-xl border border-border bg-surface-raised p-6">
                  <div className="h-6 w-1/2 animate-pulse rounded-lg bg-surface-overlay" />
                  <div className="h-4 w-1/3 animate-pulse rounded-lg bg-surface-overlay" />
                  <div className="h-8 w-40 animate-pulse rounded-full bg-surface-overlay" />
                  <div className="h-11 w-36 animate-pulse rounded-lg bg-surface-overlay" />
                </li>
              ))}
            </ul>
          </div>
        ) : events.isError ? (
          <div className="space-y-3">
            <p role="alert" className="rounded-lg border border-red-600/50 bg-red-50 p-3 text-base text-red-900 dark:bg-red-950/40 dark:text-red-200">
              {santaErrorMessage(events.error, 'We could not load your events. Please try again.')}
            </p>
            <Button type="button" className={clsx('min-h-[44px] gap-2', motionSafe)} onClick={() => events.refetch()} loading={events.isFetching}>
              <RefreshCw className="h-4 w-4" aria-hidden="true" />
              Retry
            </Button>
          </div>
        ) : (events.data ?? []).length === 0 ? (
          <p className="text-base text-text-secondary">You are not part of any events.</p>
        ) : (
          <ul className="space-y-4">
            {(events.data ?? []).map((e) => (
              <EventCard key={e.id} event={e} />
            ))}
          </ul>
        )}
      </div>

      <GroupPickModal
        key={String(picking)}
        isOpen={picking}
        groups={owned}
        onClose={() => setPicking(false)}
        onPick={(id) => {
          setPicking(false);
          setCreatingFor(id);
        }}
      />
      <CreateSantaModal isOpen={creatingFor !== null} groupId={creatingFor} onClose={() => setCreatingFor(null)} />
    </Layout>
  );
}
