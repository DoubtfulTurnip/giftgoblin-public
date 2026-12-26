import { publicOrigin } from '../utils/serverConnection';
import { useCallback, useEffect, useRef, useState } from 'react';
import { clsx } from 'clsx';
import { AlertCircle, CheckCircle2, RefreshCw } from 'lucide-react';
import { useParams } from 'react-router-dom';
import api from '../services/api';
import { useAuth } from '../context/AuthContext';
import { Button, Card, CardContent } from '../components/ui';
import { AboutMeCard } from '../components/santa/AboutMeCard';
import { EventInfoCard } from '../components/santa/EventInfoCard';
import { PendingCard } from '../components/santa/PendingCard';
import { PersonalLinkCard } from '../components/santa/PersonalLinkCard';
import { RevealCard } from '../components/santa/RevealCard';
import { RosterList } from '../components/santa/RosterList';
import { SantaMessage, SantaShell } from '../components/santa/SantaShell';
import { SantaSettings } from '../components/santa/SantaSettings';
import { SantaStepper } from '../components/santa/SantaStepper';
import { WishlistShareCard } from '../components/santa/WishlistShareCard';
import { motionSafe, statusOf } from '../components/santa/santaForm';
import { forgetPerson, rememberPerson } from '../utils/santaPeople';
import { santaErrorMessage } from '../utils/santaErrors';
import { useSantaPageMeta } from '../utils/useSantaPageMeta';
import type { SantaMe } from '../types/santa';

type LoadState = 'loading' | 'notfound' | 'error' | 'ready';

const POLL_MS = 30000;

function LoadingView() {
  return (
    <div role="status" aria-live="polite" className="space-y-4">
      <span className="sr-only">Loading your Secret Santa page</span>
      <p className="text-sm text-text-secondary" aria-hidden="true">
        Loading your Secret Santa page
      </p>
      <div className="space-y-3 rounded-xl border border-border bg-surface-raised p-5 animate-pulse motion-reduce:animate-none">
        <div className="h-7 w-3/4 rounded bg-surface-overlay" />
        <div className="h-4 w-1/2 rounded bg-surface-overlay" />
      </div>
      <div className="space-y-3 rounded-xl border border-border bg-surface-raised p-5 animate-pulse motion-reduce:animate-none">
        <div className="h-11 rounded bg-surface-overlay" />
        <div className="h-11 rounded bg-surface-overlay" />
        <div className="h-11 rounded bg-surface-overlay" />
      </div>
    </div>
  );
}

export function SantaPersonPage() {
  useSantaPageMeta();
  const { token = '' } = useParams<{ token: string }>();
  const { isAuthenticated } = useAuth();

  const [state, setState] = useState<LoadState>('loading');
  const [data, setData] = useState<SantaMe | null>(null);
  const [loadError, setLoadError] = useState('');
  const [retrying, setRetrying] = useState(false);
  const inFlight = useRef(false);
  const mounted = useRef(true);
  const stopped = useRef(false);
  const epoch = useRef(0);
  const [linkConfirmed, setLinkConfirmed] = useState(false);
  const linkNoteRef = useRef<HTMLParagraphElement>(null);
  const queued = useRef(false);

  const load = useCallback(async () => {
    if (inFlight.current || stopped.current) return;
    inFlight.current = true;
    const startEpoch = epoch.current;
    try {
      const result = await api.santaGetMe(token);
      if (!mounted.current || startEpoch !== epoch.current) return;
      setData(result);
      setState('ready');
      setLoadError('');
      rememberPerson({
        eventId: result.event.id,
        name: result.me.display_name,
        token,
        eventName: result.event.name,
      });
    } catch (err) {
      if (!mounted.current) return;
      if (statusOf(err) === 404) {
        stopped.current = true;
        forgetPerson(token);
        setState('notfound');
        return;
      }
      setLoadError(santaErrorMessage(err, 'We could not load your page. Please try again.'));
      setState((s) => (s === 'ready' ? s : 'error'));
    } finally {
      inFlight.current = false;
      if (queued.current && mounted.current) {
        queued.current = false;
        void load();
      }
    }
  }, [token]);

  useEffect(() => {
    if (linkConfirmed) linkNoteRef.current?.focus();
  }, [linkConfirmed]);

  const reload = useCallback(() => {
    if (inFlight.current) queued.current = true;
    else void load();
  }, [load]);

  useEffect(() => {
    mounted.current = true;
    stopped.current = false;
    inFlight.current = false;
    queued.current = false;
    epoch.current = 0;
    setState('loading');
    setData(null);
    setLinkConfirmed(false);
    void load();

    const tick = () => {
      if (!document.hidden) void load();
    };
    const timer = window.setInterval(tick, POLL_MS);
    const onVisibility = () => {
      if (!document.hidden) void load();
    };
    document.addEventListener('visibilitychange', onVisibility);
    return () => {
      mounted.current = false;
      window.clearInterval(timer);
      document.removeEventListener('visibilitychange', onVisibility);
    };
  }, [load]);

  const retry = async () => {
    setRetrying(true);
    await load();
    if (mounted.current) setRetrying(false);
  };

  if (state === 'loading') {
    return (
      <SantaShell>
        <LoadingView />
      </SantaShell>
    );
  }

  if (state === 'notfound') {
    return (
      <SantaShell>
        <SantaMessage title="This link has been replaced. Ask the organiser for a new one." />
      </SantaShell>
    );
  }

  if (state === 'error' || !data) {
    return (
      <SantaShell>
        <SantaMessage
          title="We could not load your page"
          action={
            <Button type="button" className={clsx('min-h-[44px] gap-2', motionSafe)} onClick={retry} loading={retrying}>
              <RefreshCw className="h-4 w-4" aria-hidden="true" />
              Retry
            </Button>
          }
        >
          <p role="alert">{loadError}</p>
        </SantaMessage>
      </SantaShell>
    );
  }

  const { event, me, roster, assignment } = data;
  if (event.status === 'ended') return (
    <SantaShell>
      <h1 className="font-display text-2xl text-text-primary">{event.name}</h1>
      <Card><CardContent className="space-y-2"><h2 className="font-display text-lg text-text-primary">This Secret Santa has ended.</h2><p className="text-text-secondary">Gift reveals and sharing have closed. Your history is kept.</p></CardContent></Card>
      <EventInfoCard event={event} />
    </SantaShell>
  );
  const optedOut = me.status === 'opted_out';
  const pending = event.status === 'pending';
  const notInDraw = !pending && assignment.state === 'none';
  const showStepper = pending ? !optedOut : !notInDraw;

  return (
    <SantaShell>
      <div className="space-y-1">
        <h1 className="font-display text-2xl leading-tight text-text-primary break-words">{event.name}</h1>
        <p className="text-base text-text-secondary">You are {me.display_name}</p>
      </div>

      {loadError && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-red-600/50 bg-red-50 p-3 text-sm text-red-900 dark:bg-red-950/40 dark:text-red-200">
          <p role="alert" className="flex items-start gap-2">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{loadError} Showing what we had last time.</span>
          </p>
          <Button type="button" variant="secondary" size="sm" className="min-h-[44px] gap-2" onClick={retry} loading={retrying}>
            <RefreshCw className="h-4 w-4" aria-hidden="true" />
            Retry
          </Button>
        </div>
      )}

      {(!me.link_saved || linkConfirmed) && (
        <div className="space-y-2">
          {linkConfirmed ? (
            <p
              ref={linkNoteRef}
              role="status"
              tabIndex={-1}
              className="flex items-start gap-2 rounded-lg border border-goblin-600/40 bg-goblin-50 p-3 text-sm text-goblin-900 focus:outline-none focus-visible:ring-2 focus-visible:ring-goblin-500 dark:bg-goblin-950/40 dark:text-goblin-200"
            >
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              Saved. Open this page from your bookmarks to come back.
            </p>
          ) : (
            <>
              <h2 className="font-display text-lg text-text-primary">Save this page so you can come back</h2>
              <PersonalLinkCard
                url={publicOrigin() + window.location.pathname + window.location.search + window.location.hash}
                onSaved={async () => {
                  try {
                    await api.santaLinkSaved(token);
                  } catch {
                    // Best effort: nothing the person can do about it.
                  }
                  setLinkConfirmed(true);
                  reload();
                }}
              />
            </>
          )}
        </div>
      )}

      {showStepper && <SantaStepper status={event.status} />}

      {pending && (
        <PendingCard
          token={token}
          roster={roster}
          drawDate={event.draw_date}
          optedOut={Boolean(optedOut)}
          onChanged={reload}
        />
      )}

      {notInDraw && (
        <Card>
          <CardContent className="space-y-4">
            <h2 className="font-display text-lg text-text-primary">You are not part of this draw.</h2>
            <RosterList people={roster} />
          </CardContent>
        </Card>
      )}

      {event.status === 'drawn' && assignment.state !== 'none' && (
        <div className="space-y-4">
          <h2 className="font-display text-xl text-text-primary">Your draw is ready.</h2>
          <RevealCard
            state={assignment.state}
            onReveal={(pin) => api.santaReveal(token, pin)}
          />
        </div>
      )}

      <EventInfoCard event={event} />

      <AboutMeCard token={token} about={me.about} />

      {me.can_share_wishlist && isAuthenticated && <WishlistShareCard token={token} wishlistIds={me.wishlist_ids ?? []} />}

      <SantaSettings token={token} me={me} onChanged={reload} />
    </SantaShell>
  );
}
