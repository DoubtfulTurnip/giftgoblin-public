import { useEffect, useRef, useState } from 'react';
import { Link, Navigate, useNavigate, useParams } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { ArrowLeft, RefreshCw } from 'lucide-react';
import { clsx } from 'clsx';
import api from '../services/api';
import { Layout } from '../components/Layout';
import { Button, LoadingSpinner } from '../components/ui';
import { useToast } from '../context/ToastContext';
import { motionSafe, statusOf } from '../components/santa/santaForm';
import { EventHeader } from '../components/santa/organiser/EventHeader';
import { EditDetailsModal } from '../components/santa/organiser/EditDetailsModal';
import { OrganiserSteps } from '../components/santa/organiser/OrganiserSteps';
import { InviteCard } from '../components/santa/organiser/InviteCard';
import { PeopleCard } from '../components/santa/organiser/PeopleCard';
import { RulesCard } from '../components/santa/organiser/RulesCard';
import { DrawCard } from '../components/santa/organiser/DrawCard';
import { FollowUpCard } from '../components/santa/organiser/FollowUpCard';
import { DeleteEventArea } from '../components/santa/organiser/DeleteEventModal';
import { AnnounceContext, peopleIn, useAnnouncer } from '../components/santa/organiser/organiserShared';
import { santaErrorMessage } from '../utils/santaErrors';
import type { SantaOverview } from '../types/santa';

const POLL_MS = 30000;

function stepFor(overview: SantaOverview): { current: number; hint: string } {
  const { status } = overview.event;
  if (status === 'complete') return { current: 4, hint: 'Everyone has bought their gift.' };
  if (status === 'drawn') return { current: 3, hint: 'The names are drawn. Keep an eye on who still needs a nudge.' };
  if (peopleIn(overview.participants).length < 2) {
    return { current: 0, hint: 'Next: send the invite link to the family, or add people yourself. You need at least 2 people.' };
  }
  return { current: 2, hint: 'Next: when everyone is in, draw the names. Rules are optional.' };
}

export function SantaEventPage() {
  const params = useParams<{ groupId: string; eventId: string }>();
  const groupId = Number(params.groupId);
  const eventId = Number(params.eventId);
  const valid = Number.isInteger(groupId) && Number.isInteger(eventId) && groupId > 0 && eventId > 0;
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { addToast } = useToast();
  const [editing, setEditing] = useState(false);
  const [justDrawn, setJustDrawn] = useState(false);
  const redirected = useRef(false);
  const { message: statusMessage, announce } = useAnnouncer();

  const queryKey = ['santaOverview', groupId, eventId];
  const { data, error, isLoading, isFetching, refetch } = useQuery({
    queryKey,
    queryFn: () => api.getSantaOverview(groupId, eventId),
    enabled: valid,
    refetchInterval: () => (document.hidden ? false : POLL_MS),
    retry: (count, err) => ![403, 404].includes(statusOf(err) ?? 0) && count < 2,
  });

  const status = statusOf(error);
  const notAllowed = status === 403 || status === 404;

  useEffect(() => {
    if (notAllowed && !redirected.current) {
      redirected.current = true;
      addToast({
        message:
          status === 403
            ? 'That page is for the organiser. Your own Secret Santa page is under Events.'
            : 'We could not find that Secret Santa.',
      });
      navigate(status === 403 ? '/events' : '/groups', { replace: true });
    }
  }, [notAllowed, status, addToast, navigate]);

  if (!valid) return <Navigate to="/groups" replace />;

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey });
    void queryClient.invalidateQueries({ queryKey: ['secretSantas', groupId] });
    void queryClient.invalidateQueries({ queryKey: ['myEvents'] });
  };

  if (isLoading || notAllowed) {
    return (
      <Layout>
        <div className="flex justify-center py-12" role="status">
          <LoadingSpinner size="lg" />
          <span className="sr-only">Loading your Secret Santa</span>
        </div>
      </Layout>
    );
  }

  if (!data) {
    return (
      <Layout>
        <div className="mx-auto max-w-xl space-y-4 py-8">
          <h1 className="font-display text-2xl text-text-primary">We could not load this Secret Santa</h1>
          <p role="alert" className="text-base text-text-secondary">
            {santaErrorMessage(error, 'Something went wrong. Please try again.')}
          </p>
          <Button type="button" className={clsx('min-h-[44px] gap-2', motionSafe)} onClick={() => refetch()} loading={isFetching}>
            <RefreshCw className="h-4 w-4" aria-hidden="true" />
            Try again
          </Button>
        </div>
      </Layout>
    );
  }

  const { event } = data;
  const pending = event.status === 'pending';
  const { current, hint } = stepFor(data);

  const invite = <InviteCard groupId={groupId} overview={data} next={current === 0} onChanged={refresh} />;
  const people = <PeopleCard groupId={groupId} overview={data} onChanged={refresh} />;

  return (
    <Layout>
      <AnnounceContext.Provider value={announce}>
      <p role="status" aria-live="polite" className="sr-only">{statusMessage}</p>
      <div className="mx-auto max-w-5xl space-y-6">
        <Link
          to={`/groups?selected=${groupId}&tab=events`}
          className={clsx(
            'inline-flex min-h-[44px] items-center gap-2 rounded-lg text-base text-text-secondary hover:text-text-primary focus:outline-none focus-visible:ring-2 focus-visible:ring-goblin-500',
            motionSafe
          )}
        >
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          Back to my groups
        </Link>

        <EventHeader groupId={groupId} event={event} onEdit={() => setEditing(true)} />
        {event.status !== 'ended' && <OrganiserSteps current={current} rulesCount={data.exclusions.length} hint={hint} />}

        {event.status === 'ended' ? (
          <section className="rounded-lg border border-border bg-surface p-4 space-y-3">
            <h2 className="font-display text-xl text-text-primary">Event history</h2>
            <p className="text-text-secondary">This event has ended. No new joins, gift reveals or reminders are available.</p>
            <ul className="space-y-1 text-text-primary">{data.participants.map(p => <li key={p.id}>{p.display_name} · {p.status === 'in' ? 'Joined' : 'Opted out'}</li>)}</ul>
          </section>
        ) : pending ? (
          <div className="grid gap-5 lg:grid-cols-2 lg:items-start">
            <div className="space-y-5">
              {invite}
              {people}
            </div>
            <div className="space-y-5">
              <RulesCard groupId={groupId} overview={data} onChanged={refresh} />
              <DrawCard
                groupId={groupId}
                overview={data}
                next={current === 2}
                onDrawn={() => {
                  setJustDrawn(true);
                  addToast({ message: 'Names drawn. Everyone can now open their page.' });
                  announce('Names drawn. Everyone can now open their page.');
                  refresh();
                }}
              />
            </div>
          </div>
        ) : (
          <div className="grid gap-5 lg:grid-cols-2 lg:items-start">
            <FollowUpCard groupId={groupId} overview={data} focusOnMount={justDrawn} onSent={refresh} />
            <div className="space-y-5">
              {people}
              {invite}
            </div>
          </div>
        )}

        <DeleteEventArea groupId={groupId} eventId={eventId} eventName={event.name} status={event.status} overview={data} />
      </div>

      <EditDetailsModal isOpen={editing && event.status !== 'ended'} groupId={groupId} event={event} onClose={() => setEditing(false)} onSaved={refresh} />
      </AnnounceContext.Provider>
    </Layout>
  );
}
