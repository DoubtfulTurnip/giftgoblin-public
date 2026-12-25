import { useCallback, useEffect, useState } from 'react';
import api from '../services/api';
import { Alert, Badge, Button, Input, LoadingSpinner } from './ui';

interface PriceWatchRow {
  id: number;
  title: string;
  url: string | null;
  owner: string | null;
  state: 'paused' | 'struggling';
  reason: string;
  reason_help: string;
  failures: number;
  failing_since: string | null;
  paused_at: string | null;
  last_checked: string | null;
  watchers: number;
}

interface PriceWatchData {
  settings: { warn_after: number; pause_after: number };
  paused: number;
  struggling: number;
  items: PriceWatchRow[];
}

const when = (value: string | null) => (value ? new Date(value).toLocaleString() : 'Never');

export function PriceWatchAdmin() {
  const [data, setData] = useState<PriceWatchData | null>(null);
  const [failed, setFailed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<{ type: 'success' | 'error'; text: string } | null>(null);
  const [warnAfter, setWarnAfter] = useState('');
  const [pauseAfter, setPauseAfter] = useState('');

  const load = useCallback(async () => {
    try {
      const response = await api.axios.get<PriceWatchData>('/api/admin/price-watch');
      setData(response.data);
      setWarnAfter(String(response.data.settings.warn_after));
      setPauseAfter(String(response.data.settings.pause_after));
      setFailed(false);
    } catch {
      setFailed(true);
    }
  }, []);

  useEffect(() => { void load(); }, [load]);

  async function run(action: () => Promise<string>) {
    setBusy(true);
    setNotice(null);
    try {
      setNotice({ type: 'success', text: await action() });
      await load();
    } catch (error: any) {
      setNotice({ type: 'error', text: error?.response?.data?.detail || 'That did not work. Please try again.' });
    } finally {
      setBusy(false);
    }
  }

  const clearOne = (row: PriceWatchRow) => run(async () => {
    await api.axios.post(`/api/admin/price-watch/${row.id}/clear`);
    return `Price checks restarted for ${row.title}.`;
  });

  const clearAll = () => {
    if (!window.confirm('Restart price checks for every paused item?')) return Promise.resolve();
    return run(async () => {
      const response = await api.axios.post<{ cleared: number }>('/api/admin/price-watch/clear-all');
      return `Price checks restarted for ${response.data.cleared} paused ${response.data.cleared === 1 ? 'item' : 'items'}.`;
    });
  };

  const saveSettings = () => run(async () => {
    await api.axios.put('/api/admin/price-watch/settings', {
      warn_after: Number(warnAfter),
      pause_after: Number(pauseAfter),
    });
    return 'Thresholds saved.';
  });

  if (failed && !data) {
    return <p role="alert" className="rounded-xl border border-border p-4 text-sm text-text-secondary">
      Couldn’t load price watching. <button className="min-h-11 font-medium underline" onClick={() => void load()}>Retry</button>
    </p>;
  }
  if (!data) return <LoadingSpinner />;

  return <section aria-labelledby="price-watch-heading" className="space-y-4">
    <div className="rounded-2xl border border-border bg-surface-raised p-4 sm:p-5">
      <h2 id="price-watch-heading" className="font-display text-2xl font-bold text-text-primary">Price watching</h2>
      <p className="mt-2 max-w-3xl text-sm text-text-secondary">
        Items where GiftGoblin could not read a price from the product page. This is separate from broken links,
        which is the weekly check that a link still opens and never reads prices.
      </p>
      <p className="mt-2 max-w-3xl text-sm text-text-secondary">
        After {data.settings.warn_after} failed checks in a row the people watching the item are warned.
        After {data.settings.pause_after} the item is paused, they are told, and admins get a separate email.
        A paused item restarts when someone clears it here or changes the item’s link.
      </p>
    </div>

    {notice && <Alert variant={notice.type === 'success' ? 'success' : 'error'}>{notice.text}</Alert>}

    <div className="rounded-2xl border border-border bg-surface-raised p-4 sm:p-5">
      <h3 className="font-semibold text-text-primary">When to warn and when to pause</h3>
      <div className="mt-3 flex flex-wrap items-end gap-3">
        <label className="text-sm text-text-secondary">Warn after (failed checks)
          <Input type="number" min={1} max={60} value={warnAfter} onChange={event => setWarnAfter(event.target.value)} />
        </label>
        <label className="text-sm text-text-secondary">Pause after (failed checks)
          <Input type="number" min={2} max={60} value={pauseAfter} onChange={event => setPauseAfter(event.target.value)} />
        </label>
        <Button type="button" size="sm" disabled={busy} onClick={() => void saveSettings()}>Save</Button>
      </div>
      <p className="mt-2 text-xs text-text-secondary">Price checks run once a day, so 7 failed checks is about a week.</p>
    </div>

    <div className="flex flex-wrap items-center gap-2">
      <p className="text-sm text-text-secondary">{data.paused} paused, {data.struggling} struggling</p>
      <Button type="button" size="sm" variant="secondary" disabled={busy} onClick={() => void load()}>Refresh</Button>
      {data.paused > 0 && <Button type="button" size="sm" variant="danger" disabled={busy} onClick={() => void clearAll()}>
        Clear all paused
      </Button>}
    </div>

    {data.items.length === 0 ? (
      <p className="rounded-xl border border-border p-4 text-sm text-text-secondary">No items are failing price checks right now.</p>
    ) : (
      <ul className="divide-y divide-border overflow-hidden rounded-2xl border border-border bg-surface-raised">
        {data.items.map(row => <li key={row.id} className="grid gap-2 px-4 py-3 text-sm sm:grid-cols-[minmax(0,1fr)_auto] sm:items-start">
          <div className="min-w-0 space-y-1">
            <p className="flex flex-wrap items-center gap-2">
              <span className="font-medium text-text-primary">{row.title}</span>
              <Badge variant={row.state === 'paused' ? 'danger' : 'warning'}>
                {row.state === 'paused' ? 'Paused' : 'Struggling'}
              </Badge>
            </p>
            <p className="text-text-primary">{row.reason}</p>
            <p className="text-xs text-text-secondary">{row.reason_help}</p>
            <p className="text-xs text-text-secondary">
              {row.failures} failed {row.failures === 1 ? 'check' : 'checks'} in a row since {when(row.failing_since)}
              {row.paused_at ? ` · paused ${when(row.paused_at)}` : ''}
              {' · '}last checked {when(row.last_checked)}
            </p>
            <p className="text-xs text-text-secondary">
              Owner {row.owner ?? 'unknown'} · {row.watchers} {row.watchers === 1 ? 'person' : 'people'} watching
            </p>
            {row.url && <p className="break-all text-xs text-text-secondary">{row.url}</p>}
          </div>
          {row.state === 'paused' && <div>
            <Button type="button" size="sm" variant="secondary" disabled={busy} onClick={() => void clearOne(row)}>
              Restart checks
            </Button>
          </div>}
        </li>)}
      </ul>
    )}
  </section>;
}
