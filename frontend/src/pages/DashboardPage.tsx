import { useState } from 'react';
import { ArrowRight, CalendarDays, ChevronRight, Gift, Plus, Users, X } from 'lucide-react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { useAuth } from '../context/AuthContext';
import { Layout } from '../components/Layout';
import { Badge, ProgressBar } from '../components/ui';
import api from '../services/api';

const primaryLink = 'inline-flex min-h-11 items-center justify-center gap-2 rounded-lg bg-goblin-700 px-4 py-2 text-sm font-semibold text-white hover:bg-goblin-800 dark:bg-goblin-300 dark:text-goblin-950 dark:hover:bg-goblin-200';
const quietLink = 'inline-flex min-h-11 items-center gap-2 rounded-lg px-2 text-sm font-medium text-text-primary underline-offset-4 hover:underline';
const focusRing = 'focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-goblin-500';

type SectionRead = {
  isError: boolean;
  isFetching: boolean;
  dataUpdatedAt: number;
  refetch: () => Promise<unknown>;
};

function ReadStatus({ label, query }: { label: string; query: SectionRead }) {
  if (query.isError) {
    return <div role="alert" className="mb-3 rounded-lg border border-border bg-surface-raised px-3 text-sm text-text-secondary">
      Could not refresh {label}.{' '}
      {query.dataUpdatedAt > 0 && <>Last updated <time dateTime={new Date(query.dataUpdatedAt).toISOString()}>{new Date(query.dataUpdatedAt).toLocaleString()}</time>.{' '}</>}
      <button className="min-h-11 font-medium underline" onClick={() => void query.refetch()}>Retry <span className="sr-only">{label}</span></button>
    </div>;
  }
  if (query.isFetching && !query.dataUpdatedAt) {
    return <p role="status" className="py-3 text-sm text-text-secondary">Loading {label}…</p>;
  }
  return null;
}

function ideas(count: number) {
  return `${count} ${count === 1 ? 'idea' : 'ideas'}`;
}

export function DashboardPage() {
  const { user } = useAuth();
  const lists = useQuery({ queryKey: ['wishlists', user?.id, 'home'], enabled: !!user, queryFn: () => api.getMyWishlists() });
  const shared = useQuery({ queryKey: ['sharedWishlists', user?.id, 'home'], enabled: !!user, queryFn: () => api.getSharedWishlists() });
  const points = useQuery({ queryKey: ['achievementStats', user?.id], enabled: !!user, queryFn: () => api.getAchievementStats() });
  const badges = useQuery({ queryKey: ['achievements', user?.id], enabled: !!user, queryFn: () => api.getAchievements() });
  const wishlists = lists.data ?? [];
  const sharedWishlists = shared.data ?? [];
  const achievementStats = points.data;
  const next = (badges.data ?? [])
    .filter(a => !a.is_completed && a.requirement_value && a.requirement_value > 0)
    .sort((a, b) => (b.progress / b.requirement_value!) - (a.progress / a.requirement_value!))[0];
  const [sessionActivity, setSessionActivity] = useState<{ items_added?: number; wishlists_created?: number } | null>(() => {
    try {
      return JSON.parse(sessionStorage.getItem('gg_session') ?? 'null');
    } catch {
      return null;
    }
  });
  const activity = [
    sessionActivity?.wishlists_created && `Created ${sessionActivity.wishlists_created} ${sessionActivity.wishlists_created === 1 ? 'wishlist' : 'wishlists'}`,
    sessionActivity?.items_added && `Added ${ideas(sessionActivity.items_added)}`,
  ].filter(Boolean).join(' · ');

  return (
    <Layout>
      <header className="relative isolate mb-8 overflow-hidden rounded-3xl border border-goblin-300/60 bg-goblin-50 px-5 py-7 dark:border-goblin-700/70 dark:bg-goblin-950 sm:px-9 sm:py-10">
        <Gift className="pointer-events-none absolute -bottom-12 -right-6 -z-10 h-52 w-52 -rotate-12 text-goblin-700/10 dark:text-goblin-300/15 sm:right-2 sm:h-64 sm:w-64" strokeWidth={0.75} aria-hidden="true" />
        <h1 className="max-w-2xl break-words font-display text-3xl font-bold leading-tight tracking-tight text-text-primary sm:text-5xl">
          Good to see you, {user?.full_name || user?.username}
        </h1>
        <div className="mt-5 flex flex-wrap items-center gap-x-3 gap-y-1">
          <Link to="/wishlists?create=1" className={`${primaryLink} ${focusRing}`}><Plus size={18} aria-hidden="true" /> Create wishlist</Link>
          <Link to="/groups" className={`${quietLink} ${focusRing}`}><Users size={17} aria-hidden="true" /> Groups</Link>
          <Link to="/events" className={`${quietLink} ${focusRing}`}><CalendarDays size={17} aria-hidden="true" /> Events</Link>
        </div>
      </header>

      <div className="grid gap-8 lg:grid-cols-[minmax(0,3fr)_minmax(16rem,2fr)]">
        <section aria-labelledby="home-my-lists">
          <div className="mb-2 flex items-center justify-between gap-2">
            <h2 id="home-my-lists" className="font-display text-2xl font-bold text-text-primary">My wishlists</h2>
            <Link to="/wishlists" className={`${quietLink} ${focusRing}`} aria-label="View all my wishlists">View all <ArrowRight size={15} aria-hidden="true" /></Link>
          </div>
          <ReadStatus query={lists} label="your wishlists" />
          {lists.data && (wishlists.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-border bg-surface-raised p-5 text-sm text-text-secondary">
              No wishlists yet. Create one to start collecting gift ideas.
            </div>
          ) : (
            <ul className="grid gap-3 sm:grid-cols-2">
              {wishlists.slice(0, 6).map(wishlist => (
                <li key={wishlist.id} className="min-w-0">
                  <Link to={`/wishlists/${wishlist.id}`} className={`group flex h-full min-h-28 flex-col justify-between gap-3 rounded-2xl border border-border bg-surface-raised p-4 transition-colors hover:border-goblin-500 ${focusRing}`}>
                    <div className="flex items-center justify-between gap-2">
                      <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-goblin-100 text-xl dark:bg-goblin-900" aria-hidden="true">{wishlist.icon || '📋'}</span>
                      {wishlist.is_public && <Badge variant="success">Public</Badge>}
                    </div>
                    <div>
                      <h3 className="break-words font-semibold text-text-primary">{wishlist.name}</h3>
                      {wishlist.managed_for_name && <p className="break-words text-xs text-text-secondary">Managed for {wishlist.managed_for_name}</p>}
                      <p className="mt-1 flex items-center justify-between text-xs text-text-secondary">
                        {wishlist.item_count == null ? null : ideas(wishlist.item_count)}
                        <ChevronRight size={16} className="text-text-muted group-hover:text-text-primary" aria-hidden="true" />
                      </p>
                    </div>
                  </Link>
                </li>
              ))}
            </ul>
          ))}
        </section>

        <section aria-labelledby="home-shared-lists">
          <div className="mb-2 flex items-center justify-between gap-2">
            <h2 id="home-shared-lists" className="font-display text-2xl font-bold text-text-primary">Shared with me</h2>
            <Link to="/wishlists?tab=shared" className={`${quietLink} ${focusRing}`} aria-label="View all shared wishlists">View all <ArrowRight size={15} aria-hidden="true" /></Link>
          </div>
          <ReadStatus query={shared} label="shared wishlists" />
          {shared.data && (sharedWishlists.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-border bg-surface-raised p-5 text-sm text-text-secondary">No wishlists have been shared with you yet.</div>
          ) : (
            <ul className="divide-y divide-border rounded-2xl border border-border bg-surface-raised px-3">
              {sharedWishlists.slice(0, 4).map(wishlist => (
                <li key={wishlist.id}>
                  <Link to={`/wishlists/${wishlist.id}`} className={`my-1 flex min-h-14 items-center justify-between gap-3 rounded-lg px-2 py-2 hover:bg-surface-overlay ${focusRing}`}>
                    <div className="min-w-0">
                      <p className="break-words font-medium text-text-primary">{wishlist.name}</p>
                      <p className="break-words text-xs text-text-secondary">From {wishlist.owner}</p>
                    </div>
                    <ChevronRight size={16} className="shrink-0 text-text-muted" aria-hidden="true" />
                  </Link>
                </li>
              ))}
            </ul>
          ))}
        </section>
      </div>

      <section aria-labelledby="home-progress" className="mt-8 border-t border-border pt-3">
        <div className="flex items-center justify-between gap-2">
          <h2 id="home-progress" className="font-display text-lg font-bold text-text-primary">Achievement progress</h2>
          <Link to="/achievements" className={`${quietLink} ${focusRing}`}>Achievements <ArrowRight size={15} aria-hidden="true" /></Link>
        </div>
        <ReadStatus query={points} label="achievement progress" />
        <ReadStatus query={badges} label="achievements" />
        {achievementStats && <div className="max-w-md text-sm text-text-secondary">
          <p className="mb-2">{achievementStats.completed_achievements} / {achievementStats.total_achievements} unlocked · {achievementStats.earned_points} pts</p>
          <ProgressBar value={achievementStats.completion_percentage} />
        </div>}
        {next && <p className="mt-3 text-sm text-text-secondary">{Math.max(0, next.requirement_value! - next.progress)} steps to {next.name} · +{next.points} pts</p>}
      </section>

      {activity && <div className="mt-5 flex items-center justify-between gap-2 rounded-xl bg-surface-overlay px-3 text-sm text-text-secondary">
        <p>{activity}</p>
        <button aria-label="Dismiss session activity" className={`grid h-11 w-11 shrink-0 place-items-center rounded-lg ${focusRing}`} onClick={() => {
          sessionStorage.removeItem('gg_session');
          setSessionActivity(null);
        }}><X size={18} aria-hidden="true" /></button>
      </div>}
    </Layout>
  );
}
