import React, { memo, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { clsx } from 'clsx';
import {
  AlertTriangle, BellOff, Check, ChevronDown, Clock, ExternalLink, ImageOff, ListChecks, RefreshCw, TrendingDown, Undo,
} from 'lucide-react';
import { Layout, PageHeader, EmptyState } from '../components/Layout';
import { Badge, Button, Card, LoadingSpinner } from '../components/ui';
import { PriceTrackerSkeleton } from '../components/Skeleton';
import { PriceHistoryChart, PriceRange, ChangeIndicator } from '../components/PriceHistoryChart';
import { Sparkline } from '../components/Sparkline';
import { TargetPriceField } from '../components/TargetPriceField';
import { useToast } from '../context/ToastContext';
import api from '../services/api';
import { PricePoint, WatchedItem } from '../types';
import { formatDate, formatPct, formatPrice, formatRelative } from '../utils/priceFormat';

type SortKey = 'drop' | 'target' | 'checked' | 'name';
type FilterKey = 'all' | 'dropped' | 'lowest' | 'target' | 'failing';

const SORTS: { value: SortKey; label: string }[] = [
  { value: 'drop', label: 'Biggest drop' },
  { value: 'target', label: 'Closest to target' },
  { value: 'checked', label: 'Recently checked' },
  { value: 'name', label: 'Name' },
];

const FILTERS: { value: FilterKey; label: string; test: (i: WatchedItem) => boolean }[] = [
  { value: 'all', label: 'All', test: () => true },
  { value: 'dropped', label: 'Dropped this week', test: i => i.recent_drop },
  { value: 'lowest', label: 'At or near lowest', test: i => i.near_lowest },
  { value: 'target', label: 'Has target', test: i => i.target_price !== null },
  { value: 'failing', label: 'Check failing', test: i => !!i.scraping_error },
];

const RANGES: { value: PriceRange; label: string }[] = [
  { value: '30d', label: '30 days' },
  { value: '90d', label: '90 days' },
  { value: 'all', label: 'All time' },
];

const UNDO_WINDOW_MS = 5000;

const primaryLinkClasses = [
  'inline-flex items-center justify-center font-medium rounded-lg px-4 py-2 text-base',
  'bg-goblin-600 text-white hover:bg-goblin-500 transition-colors duration-150',
  'focus:outline-none focus-visible:ring-2 focus-visible:ring-goblin-500 focus-visible:ring-offset-2 focus-visible:ring-offset-surface',
].join(' ');

const focusRing = 'focus:outline-none focus-visible:ring-2 focus-visible:ring-goblin-500';

function sortItems(items: WatchedItem[], sort: SortKey): WatchedItem[] {
  const list = [...items];
  switch (sort) {
    case 'drop':
      return list.sort((a, b) => (a.last_change_pct ?? 0) - (b.last_change_pct ?? 0));
    case 'target': {
      const gap = (i: WatchedItem) =>
        i.target_price && i.price !== null ? (i.price - i.target_price) / i.target_price : Number.POSITIVE_INFINITY;
      return list.sort((a, b) => gap(a) - gap(b));
    }
    case 'checked':
      return list.sort((a, b) => (b.last_price_check ?? '').localeCompare(a.last_price_check ?? ''));
    case 'name':
      return list.sort((a, b) => a.title.localeCompare(b.title));
  }
}

function trendOf(item: WatchedItem): 'down' | 'up' | 'flat' {
  const first = item.sparkline[0]?.price;
  const last = item.sparkline[item.sparkline.length - 1]?.price;
  if (first === undefined || last === undefined || first === last) return 'flat';
  return last < first ? 'down' : 'up';
}

function windowCaption(item: WatchedItem): string {
  const pts = item.sparkline;
  if (pts.length === 0) return '';
  const days = Math.max(1, Math.round((new Date(pts[pts.length - 1].recorded_at).getTime() - new Date(pts[0].recorded_at).getTime()) / 86400000));
  const first = pts[0].price;
  const last = pts[pts.length - 1].price;
  const span = days >= 2 ? `${days}d` : 'today';
  if (pts.length < 2) return 'Tracking started';
  if (pts.every(p => p.price === first)) return `No change in ${span}`;
  if (first === last) return `No net change in ${span}`;
  return `${formatPrice(first, item.currency)} \u2192 ${formatPrice(last, item.currency)} \u00b7 ${span}`;
}

function StatTile({ value, label }: { value: number; label: string }) {
  return (
    <div className="bg-surface-raised border border-border rounded-xl px-4 py-3">
      <p className="text-2xl font-semibold text-text-primary tabular-nums">{value}</p>
      <p className="text-xs text-text-secondary mt-0.5">{label}</p>
    </div>
  );
}

function TargetProgress({ item }: { item: WatchedItem }) {
  if (item.target_price === null || item.price === null) return null;
  if (item.target_reached) {
    return (
      <p className="mt-2 inline-flex items-center gap-1.5 text-xs font-medium text-goblin-700 dark:text-goblin-400">
        <Check className="w-3.5 h-3.5" aria-hidden="true" />
        Target of {formatPrice(item.target_price, item.currency)} reached
      </p>
    );
  }
  const start = Math.max(item.highest_price ?? item.price, item.price);
  const total = start - item.target_price;
  const done = total > 0 ? Math.min(Math.max((start - item.price) / total, 0), 1) : 0;
  return (
    <div className="mt-2">
      <p className="text-xs text-text-secondary">
        <span className="font-medium text-text-primary tabular-nums">{formatPrice(item.price - item.target_price, item.currency)}</span>
        {' '}to go until your {formatPrice(item.target_price, item.currency)} target
      </p>
      <div className="mt-1 h-1.5 w-full rounded-full bg-surface-overlay" aria-hidden="true">
        <div className="h-1.5 rounded-full bg-gift-500" style={{ width: `${Math.round(done * 100)}%` }} />
      </div>
    </div>
  );
}

interface PriceRowProps {
  item: WatchedItem;
  expanded: boolean;
  onToggle: (id: number) => void;
  onSaveTarget: (id: number, value: number | null) => Promise<void>;
  onUnwatch: (id: number) => void;
}

const PriceRow = memo(function PriceRow({ item, expanded, onToggle, onSaveTarget, onUnwatch }: PriceRowProps) {
  const [range, setRange] = useState<PriceRange>('90d');
  const [history, setHistory] = useState<PricePoint[] | null>(null);
  const [historyState, setHistoryState] = useState<'idle' | 'loading' | 'error'>('idle');
  const panelId = `price-panel-${item.item_id}`;

  const loadHistory = useCallback(async () => {
    setHistoryState('loading');
    try {
      const data = await api.getPriceHistory(item.item_id);
      setHistory(data.history);
      setHistoryState('idle');
    } catch {
      setHistoryState('error');
    }
  }, [item.item_id]);

  useEffect(() => {
    if (expanded && history === null && historyState === 'idle') loadHistory();
  }, [expanded, history, historyState, loadHistory]);

  const trend = trendOf(item);
  const trendLabel = item.last_change_pct === null
    ? '90 day price trend: no changes yet'
    : `90 day price trend: ${item.last_change_pct < 0 ? 'down' : 'up'} ${formatPct(item.last_change_pct)}`;
  const awaitingFirstCheck = item.price === null && item.check_count === 0;
  const subtitle = [item.wishlist_name, item.is_owner ? null : item.owner_name].filter(Boolean).join(' · ');

  return (
    <Card className="overflow-hidden">
      <button
        type="button"
        onClick={() => onToggle(item.item_id)}
        aria-expanded={expanded}
        aria-controls={panelId}
        className={clsx('w-full text-left p-4 hover:bg-surface-overlay/50 transition-colors duration-150', focusRing, 'focus-visible:ring-inset')}
      >
        <div className="flex items-start gap-3">
          <div className="w-14 h-14 flex-shrink-0 rounded-lg bg-surface-overlay border border-border-subtle overflow-hidden flex items-center justify-center">
            {item.image_url ? (
              <img src={item.image_url} alt="" loading="lazy" className="w-full h-full object-cover" />
            ) : (
              <ImageOff className="w-5 h-5 text-text-secondary" aria-hidden="true" />
            )}
          </div>
          <div className="min-w-0 flex-1">
            <h3 className="text-base font-semibold text-text-primary leading-snug line-clamp-2">{item.title}</h3>
            <p className="mt-0.5 text-xs text-text-secondary truncate">{subtitle}</p>
            <div className="mt-1.5 flex flex-wrap gap-1.5">
              {item.is_lowest && (
                <Badge variant="success"><TrendingDown className="w-3 h-3 mr-1" aria-hidden="true" />Lowest yet</Badge>
              )}
              {item.target_reached && (
                <Badge variant="success"><Check className="w-3 h-3 mr-1" aria-hidden="true" />Target reached</Badge>
              )}
              {item.scraping_error && (
                <Badge variant="warning"><AlertTriangle className="w-3 h-3 mr-1" aria-hidden="true" />Check failing</Badge>
              )}
              {awaitingFirstCheck && (
                <Badge><Clock className="w-3 h-3 mr-1" aria-hidden="true" />First check pending</Badge>
              )}
            </div>
          </div>
          <ChevronDown
            className={clsx('w-5 h-5 mt-1 flex-shrink-0 text-text-secondary transition-transform duration-200 motion-reduce:transition-none', expanded && 'rotate-180')}
            aria-hidden="true"
          />
        </div>

        <div className="mt-4 flex items-end justify-between gap-4">
          <div className="min-w-0">
            <p className="text-2xl font-semibold text-text-primary tabular-nums leading-none">
              {item.price !== null ? formatPrice(item.price, item.currency) : item.scraping_error ? 'Price unavailable' : 'No price yet'}
            </p>
            <p className="mt-1.5 text-sm">
              {item.last_change_pct !== null ? (
                <span className="inline-flex flex-wrap items-center gap-x-2">
                  <ChangeIndicator pct={item.last_change_pct} />
                  {item.last_change_at && <span className="text-xs text-text-secondary">{formatRelative(item.last_change_at)}</span>}
                </span>
              ) : (
                <span className="text-text-secondary">No price changes yet</span>
              )}
            </p>
            {item.lowest_price !== null && item.check_count > 1 && (
              <p className="mt-0.5 text-xs text-text-secondary">
                Lowest <span className="tabular-nums">{formatPrice(item.lowest_price, item.currency)}</span>
              </p>
            )}
          </div>
          <div className="flex-shrink-0 w-36">
            <Sparkline points={item.sparkline} trend={trend} label={trendLabel} targetPrice={item.target_price} className="w-full h-12" />
            <p className="mt-0.5 text-right text-[11px] leading-tight text-text-secondary tabular-nums">{windowCaption(item)}</p>
          </div>
        </div>

        <TargetProgress item={item} />
      </button>

      <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 px-4 pb-3 pt-1 border-t border-border-subtle bg-surface">
        <p className="text-xs text-text-secondary py-2">
          {item.scraping_error ? (
            <>
              {item.price !== null ? 'Showing the last known price' : 'Price check failed'}
              {item.last_recorded_at && ` · Recorded ${formatRelative(item.last_recorded_at)}`}
              {item.last_price_check && ` · Last attempt ${formatRelative(item.last_price_check)}`}
            </>
          ) : item.last_price_check ? `Checked ${formatRelative(item.last_price_check)}` : 'Not checked yet'}
        </p>
        <div className="flex gap-2">
          <Link
            to={`/wishlists/${item.wishlist_id}?item=${item.item_id}`}
            className={clsx('inline-flex items-center gap-1.5 px-3 min-h-[44px] rounded-lg text-sm font-medium text-text-secondary hover:text-text-primary hover:bg-surface-overlay transition-colors', focusRing)}
          >
            <ListChecks className="w-4 h-4" aria-hidden="true" />
            View wishlist
            <span className="sr-only"> for {item.title}</span>
          </Link>
          {item.url && (
            <a
              href={item.url}
              target="_blank"
              rel="noopener noreferrer"
              className={clsx('inline-flex items-center gap-1.5 px-3 min-h-[44px] rounded-lg text-sm font-medium text-text-secondary hover:text-text-primary hover:bg-surface-overlay transition-colors', focusRing)}
            >
              <ExternalLink className="w-4 h-4" aria-hidden="true" />
              View on site
              <span className="sr-only"> (opens in a new tab)</span>
            </a>
          )}
          <button
            type="button"
            onClick={() => onUnwatch(item.item_id)}
            className={clsx('inline-flex items-center gap-1.5 px-3 min-h-[44px] rounded-lg text-sm font-medium text-text-secondary hover:text-text-primary hover:bg-surface-overlay transition-colors', focusRing)}
          >
            <BellOff className="w-4 h-4" aria-hidden="true" />
            Stop watching
            <span className="sr-only"> {item.title}</span>
          </button>
        </div>
      </div>

      {expanded && (
        <div
          id={panelId}
          role="region"
          aria-label={`Price history for ${item.title}`}
          className="border-t border-border px-4 py-4 space-y-5 motion-safe:animate-fade-in"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-xs font-medium uppercase tracking-wide text-text-secondary" id={`${panelId}-range`}>Time range</p>
            <div role="group" aria-labelledby={`${panelId}-range`} className="inline-flex rounded-lg border border-border overflow-hidden">
              {RANGES.map(r => (
                <button
                  key={r.value}
                  type="button"
                  aria-pressed={range === r.value}
                  onClick={() => setRange(r.value)}
                  className={clsx(
                    'px-3 min-h-[44px] sm:min-h-[36px] text-sm font-medium transition-colors',
                    focusRing, 'focus-visible:ring-inset',
                    range === r.value
                      ? 'bg-goblin-600 text-white'
                      : 'bg-surface-overlay text-text-secondary hover:text-text-primary'
                  )}
                >
                  {r.label}
                </button>
              ))}
            </div>
          </div>

          <div className="min-h-[260px]">
            {historyState === 'loading' || (history === null && historyState === 'idle') ? (
              <div className="flex justify-center items-center py-16" role="status">
                <LoadingSpinner size="lg" />
                <span className="sr-only">Loading price history</span>
              </div>
            ) : historyState === 'error' ? (
              <div className="flex flex-col items-center gap-3 py-12 text-center" role="alert">
                <p className="text-sm text-text-secondary">We could not load the price history.</p>
                <Button variant="secondary" size="sm" onClick={loadHistory}>
                  <RefreshCw className="w-4 h-4 mr-1.5" aria-hidden="true" />
                  Try again
                </Button>
              </div>
            ) : (
              <PriceHistoryChart history={history ?? []} currency={item.currency} targetPrice={item.target_price} range={range} />
            )}
          </div>

          <TargetPriceField
            currency={item.currency}
            value={item.target_price}
            onSave={value => onSaveTarget(item.item_id, value)}
          />

          {item.scraping_error && (
            <p className="flex items-start gap-2 text-sm text-amber-800 dark:text-amber-300">
              <AlertTriangle className="w-4 h-4 mt-0.5 flex-shrink-0" aria-hidden="true" />
              <span>
                The last price check failed ({item.scraping_error}). This usually fixes itself. If it keeps happening, the
                shop may be blocking price checks.
              </span>
            </p>
          )}

          {item.watched_since && (
            <p className="text-xs text-text-secondary">Watching since {formatDate(item.watched_since)}</p>
          )}
        </div>
      )}
    </Card>
  );
});

function UndoRow({ title, onUndo }: { title: string; onUndo: () => void }) {
  return (
    <Card className="px-4 py-2 flex items-center justify-between gap-3" role="status">
      <p className="text-sm text-text-secondary min-w-0 truncate">
        Stopped watching <span className="font-medium text-text-primary">{title}</span>
      </p>
      <button
        type="button"
        onClick={onUndo}
        className={clsx('inline-flex items-center gap-1.5 px-3 min-h-[44px] rounded-lg text-sm font-medium text-goblin-700 dark:text-goblin-400 hover:bg-surface-overlay transition-colors flex-shrink-0', focusRing)}
      >
        <Undo className="w-4 h-4" aria-hidden="true" />
        Undo
      </button>
    </Card>
  );
}

export function PriceTrackerPage() {
  const { addToast } = useToast();
  const [searchParams, setSearchParams] = useSearchParams();
  const [items, setItems] = useState<WatchedItem[]>([]);
  const [status, setStatus] = useState<'loading' | 'error' | 'ready'>('loading');
  const [pending, setPending] = useState<Set<number>>(new Set());
  const timers = useRef<Map<number, ReturnType<typeof setTimeout>>>(new Map());
  const scrolledTo = useRef<number | null>(null);

  const sortParam = searchParams.get('sort') as SortKey | null;
  const sort: SortKey = SORTS.some(s => s.value === sortParam) ? (sortParam as SortKey) : 'drop';
  const filterParam = searchParams.get('filter') as FilterKey | null;
  const filter: FilterKey = FILTERS.some(f => f.value === filterParam) ? (filterParam as FilterKey) : 'all';
  const openId = Number(searchParams.get('item')) || null;

  const setParam = useCallback((key: string, value: string | null) => {
    setSearchParams(prev => {
      const next = new URLSearchParams(prev);
      if (value === null) next.delete(key); else next.set(key, value);
      return next;
    }, { replace: true });
  }, [setSearchParams]);

  const load = useCallback(async () => {
    setStatus('loading');
    try {
      const data = await api.getWatchedItems();
      setItems(data.items);
      setStatus('ready');
    } catch {
      setStatus('error');
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const notify = useRef(addToast);
  notify.current = addToast;
  useEffect(() => {
    const pendingTimers = timers.current;
    return () => {
      pendingTimers.forEach((timer, id) => {
        clearTimeout(timer);
        void api.unwatchItem(id).catch(() => notify.current({icon: '!', message: 'Could not stop watching the item. It is still in your price tracker.'}));
      });
      pendingTimers.clear();
    };
  }, []);

  useEffect(() => {
    if (status !== 'ready' || !openId || scrolledTo.current === openId) return;
    scrolledTo.current = openId;
    const el = document.getElementById(`price-row-${openId}`);
    if (el) {
      const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
      el.scrollIntoView({ behavior: reduce ? 'auto' : 'smooth', block: 'start' });
    }
  }, [status, openId]);

  const liveItems = useMemo(() => items.filter(i => !pending.has(i.item_id)), [items, pending]);

  const filtered = useMemo(() => {
    const test = FILTERS.find(f => f.value === filter)!.test;
    return sortItems(items.filter(i => pending.has(i.item_id) || test(i)), sort);
  }, [items, pending, filter, sort]);

  const counts = useMemo(
    () => Object.fromEntries(FILTERS.map(f => [f.value, liveItems.filter(f.test).length])) as Record<FilterKey, number>,
    [liveItems]
  );

  const handleToggle = useCallback((id: number) => {
    setParam('item', openId === id ? null : String(id));
  }, [openId, setParam]);

  const handleSaveTarget = useCallback(async (id: number, value: number | null) => {
    await api.setWatchTarget(id, value);
    setItems(prev => prev.map(i => {
      if (i.item_id !== id) return i;
      return { ...i, target_price: value, target_reached: value !== null && i.price !== null && i.price <= value };
    }));
  }, []);

  const handleUnwatch = useCallback((id: number) => {
    setPending(prev => new Set(prev).add(id));
    const timer = setTimeout(async () => {
      timers.current.delete(id);
      try {
        await api.unwatchItem(id);
        setItems(prev => prev.filter(i => i.item_id !== id));
      } catch {
        addToast({ icon: '⚠️', message: 'Could not stop watching that item. It is back in your list.' });
      } finally {
        setPending(prev => { const next = new Set(prev); next.delete(id); return next; });
      }
    }, UNDO_WINDOW_MS);
    timers.current.set(id, timer);
  }, [addToast]);

  const handleUndo = useCallback((id: number) => {
    const timer = timers.current.get(id);
    if (timer) clearTimeout(timer);
    timers.current.delete(id);
    setPending(prev => { const next = new Set(prev); next.delete(id); return next; });
  }, []);

  const dropsThisWeek = liveItems.filter(i => i.recent_drop).length;
  const nearLowest = liveItems.filter(i => i.near_lowest).length;

  return (
    <Layout>
      <div className="max-w-4xl">
        <PageHeader
          title="Price tracker"
          subtitle={
            status === 'ready' && liveItems.length > 0
              ? `Watching ${liveItems.length} ${liveItems.length === 1 ? 'item' : 'items'} for price drops`
              : 'Every item you are watching, with its price history'
          }
        />

        {status === 'loading' && <PriceTrackerSkeleton />}

        {status === 'error' && (
          <Card className="p-8 text-center" role="alert">
            <AlertTriangle className="w-8 h-8 mx-auto text-amber-600 dark:text-amber-400" aria-hidden="true" />
            <h2 className="mt-3 text-base font-semibold text-text-primary">We could not load your watched items</h2>
            <p className="mt-1 text-sm text-text-secondary">Check your connection and try again.</p>
            <Button className="mt-5" variant="secondary" onClick={load}>
              <RefreshCw className="w-4 h-4 mr-1.5" aria-hidden="true" />
              Try again
            </Button>
          </Card>
        )}

        {status === 'ready' && items.length === 0 && (
          <EmptyState
            icon={<TrendingDown className="w-8 h-8 text-text-secondary" aria-hidden="true" />}
            title="You are not watching anything yet"
            description="Open a wishlist and tap Watch on an item with a link. Its price history and any drops will show up here."
            action={<Link to="/wishlists" className={primaryLinkClasses}>Browse wishlists</Link>}
          />
        )}

        {status === 'ready' && items.length > 0 && (
          <div className="space-y-5">
            <div className="grid grid-cols-3 gap-3">
              <StatTile value={liveItems.length} label="Watching" />
              <StatTile value={dropsThisWeek} label="Drops this week" />
              <StatTile value={nearLowest} label="At or near lowest" />
            </div>

            <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
              <div role="group" aria-label="Filter watched items" className="flex flex-wrap gap-2">
                {FILTERS.map(f => (
                  <button
                    key={f.value}
                    type="button"
                    aria-pressed={filter === f.value}
                    onClick={() => setParam('filter', f.value === 'all' ? null : f.value)}
                    className={clsx(
                      'inline-flex items-center gap-1.5 px-3 min-h-[44px] sm:min-h-[36px] rounded-full border text-sm font-medium transition-colors',
                      focusRing,
                      filter === f.value
                        ? 'bg-goblin-600 border-goblin-600 text-white'
                        : 'bg-surface-raised border-border text-text-secondary hover:text-text-primary hover:bg-surface-overlay'
                    )}
                  >
                    {f.label}
                    <span className={clsx('tabular-nums text-xs', filter === f.value ? 'text-white/90' : 'text-text-secondary')}>{counts[f.value]}</span>
                  </button>
                ))}
              </div>
              <div className="sm:w-48">
                <label htmlFor="price-sort" className="block text-xs font-medium text-text-secondary uppercase tracking-wide mb-1.5">Sort by</label>
                <select
                  id="price-sort"
                  value={sort}
                  onChange={e => setParam('sort', e.target.value === 'drop' ? null : e.target.value)}
                  className="block w-full rounded-lg border border-border bg-surface-overlay px-3 py-2 min-h-[44px] sm:min-h-0 text-text-primary focus:border-goblin-500 focus:outline-none focus:ring-1 focus:ring-goblin-500"
                >
                  {SORTS.map(s => <option key={s.value} value={s.value}>{s.label}</option>)}
                </select>
              </div>
            </div>

            {filtered.length === 0 ? (
              <Card className="p-8 text-center">
                <p className="text-sm text-text-secondary">No watched items match this filter.</p>
                <Button className="mt-4" variant="secondary" size="sm" onClick={() => setParam('filter', null)}>
                  Show all items
                </Button>
              </Card>
            ) : (
              <ul className="space-y-3">
                {filtered.map(item => (
                  <li key={item.item_id} id={`price-row-${item.item_id}`} className="scroll-mt-20">
                    {pending.has(item.item_id) ? (
                      <UndoRow title={item.title} onUndo={() => handleUndo(item.item_id)} />
                    ) : (
                      <PriceRow
                        item={item}
                        expanded={openId === item.item_id}
                        onToggle={handleToggle}
                        onSaveTarget={handleSaveTarget}
                        onUnwatch={handleUnwatch}
                      />
                    )}
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
      </div>
    </Layout>
  );
}
