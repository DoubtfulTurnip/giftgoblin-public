import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import api from '../services/api';
import { Button } from './ui';

export const START_TOUR_EVENT = 'gg:start-tour';

interface TourStep {
  path: string;
  title: string;
  body: string;
}

const STEPS: TourStep[] = [
  { path: '/dashboard', title: 'Welcome to GiftGoblin', body: 'This is your home page. It shows what is coming up: birthdays, reservations ending soon and activity on lists you follow. This quick tour visits each section. You can skip it at any time.' },
  { path: '/wishlists', title: 'Wishlists', body: 'Create lists for yourself or someone else, add items by pasting a link, and share them with a link or with a group. Other people can reserve or buy items without you seeing who.' },
  { path: '/price-tracker', title: 'Price tracker', body: 'Watch items for price drops. GiftGoblin checks prices for you and tells you when something gets cheaper, or if a page stops working.' },
  { path: '/groups', title: 'Groups', body: 'Groups are for family and friends. Members can see each other’s shared lists. Group organisers can also set up a Secret Santa here.' },
  { path: '/events', title: 'Events', body: 'Birthdays and occasions in one place, so you know who to buy for and when.' },
  { path: '/achievements', title: 'Achievements', body: 'Earn badges for using GiftGoblin. Some are hidden until you find them.' },
  { path: '/settings', title: 'Settings', body: 'Change your profile, notifications, theme and security here. You can take this tour again from the bottom of this page.' },
];


let tourIndex: number | null = null;
let autoStarted = false;
const listeners = new Set<() => void>();
const setTourIndex = (value: number | null) => {
  tourIndex = value;
  listeners.forEach(listener => listener());
};
const subscribe = (listener: () => void) => {
  listeners.add(listener);
  return () => { listeners.delete(listener); };
};
const getTourIndex = () => tourIndex;

export function OnboardingTour() {
  const { user, refreshUser, isAuthenticated } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const current = useSyncExternalStore(subscribe, getTourIndex);
  const active = current !== null;
  const index = current ?? 0;
  const [busy, setBusy] = useState(false);
  const titleRef = useRef<HTMLHeadingElement>(null);

  const begin = useCallback(() => {
    setTourIndex(0);
    navigate(STEPS[0].path);
  }, [navigate]);

  useEffect(() => {
    if (!isAuthenticated || !user?.tour_pending || autoStarted) return;
    if (user.needs_location_setup) return;
    autoStarted = true;
    begin();
  }, [isAuthenticated, user?.tour_pending, user?.needs_location_setup, begin]);

  useEffect(() => {
    if (!isAuthenticated) autoStarted = false;
  }, [isAuthenticated]);

  useEffect(() => {
    const handler = () => begin();
    window.addEventListener(START_TOUR_EVENT, handler);
    return () => window.removeEventListener(START_TOUR_EVENT, handler);
  }, [begin]);

  useEffect(() => {
    if (active) titleRef.current?.focus();
  }, [active, index]);

  const finish = useCallback(async (completed: boolean) => {
    setTourIndex(null);
    setBusy(true);
    try {
      if (user?.tour_pending || completed) await api.finishTour(completed);
      await refreshUser();
    } catch {
      /* the tour is only a convenience, so a failed save must not block the app */
    } finally {
      setBusy(false);
      if (completed) navigate(STEPS[0].path);
    }
  }, [navigate, refreshUser, user?.tour_pending]);

  useEffect(() => {
    if (!active) return;
    const onKey = (event: KeyboardEvent) => { if (event.key === 'Escape') void finish(false); };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [active, finish]);

  if (!active) return null;

  const step = STEPS[index];
  const last = index === STEPS.length - 1;
  const go = (next: number) => {
    setTourIndex(next);
    if (location.pathname !== STEPS[next].path) navigate(STEPS[next].path);
  };

  return (
    <div
      role="dialog"
      aria-labelledby="tour-title"
      aria-describedby="tour-body"
      className="fixed inset-x-3 bottom-3 z-[60] mx-auto max-w-md rounded-2xl border-2 border-goblin-600 bg-surface-raised p-4 shadow-2xl sm:bottom-6"
    >
      <p className="text-xs font-semibold uppercase tracking-wide text-text-secondary">
        Step {index + 1} of {STEPS.length}
      </p>
      <h2 id="tour-title" ref={titleRef} tabIndex={-1} className="mt-1 font-display text-xl font-bold text-text-primary outline-none">
        {step.title}
      </h2>
      <p id="tour-body" className="mt-2 text-sm text-text-secondary">{step.body}</p>
      <div className="mt-4 flex flex-wrap items-center justify-between gap-2">
        <Button type="button" variant="ghost" size="sm" disabled={busy} onClick={() => void finish(false)}>
          Skip tour
        </Button>
        <div className="flex gap-2">
          {index > 0 && <Button type="button" variant="secondary" size="sm" onClick={() => go(index - 1)}>Back</Button>}
          <Button type="button" size="sm" disabled={busy} onClick={() => (last ? void finish(true) : go(index + 1))}>
            {last ? 'Finish' : 'Next'}
          </Button>
        </div>
      </div>
    </div>
  );
}
