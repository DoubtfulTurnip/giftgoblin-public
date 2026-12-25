import { useCallback, useEffect, useState } from 'react';
import api from '../services/api';
import { Alert, Badge, Button, Input, LoadingSpinner } from './ui';

interface FailureGroup {
  url: string;
  failures: number;
  first_seen: number;
  last_seen: number;
  sources: string[];
  reason_code: string | null;
  reason: string;
  reason_help: string;
  tried: string[];
  detail: string | null;
  history: { ts: number; reason_code: string | null; reason: string }[];
}

interface TierStatus {
  configured: boolean;
  state: 'ok' | 'paused' | 'limit_reached';
  reason: string | null;
  resume_at: number | null;
  calls_this_month: number;
  monthly_limit: number | null;
}

interface FailureData {
  total: number;
  urls: number;
  items: FailureGroup[];
}

const tiers: Record<string, string> = {
  shopify_json: 'Shopify API',
  curl_cffi: 'curl_cffi',
  byparr: 'Byparr',
  browserless: 'Browserless',
  firecrawl: 'Firecrawl',
  browserless_cloud: 'Browserless Cloud',
};

const sources: Record<string, string> = { product_details: 'Adding or editing an item', price_check: 'Price check' };

const when = (ts: number) => new Date(ts * 1000).toLocaleString();

export function FetchFailures() {
  const [data, setData] = useState<FailureData | null>(null);
  const [tier, setTier] = useState<TierStatus | null>(null);
  const [failed, setFailed] = useState(false);
  const [search, setSearch] = useState('');
  const [clearing, setClearing] = useState(false);

  const load = useCallback(async () => {
    try {
      setData(await api.getAdminFetchFailures());
      setFailed(false);
      try {
        setTier((await api.getAdminFetchTierStatus()).browserless_cloud ?? null);
      } catch {
        setTier(null);
      }
    } catch {
      setFailed(true);
    }
  }, []);

  useEffect(() => { void load(); }, [load]);

  async function clear() {
    if (!window.confirm('Clear the fetch failure history?')) return;
    setClearing(true);
    try {
      await api.clearAdminFetchFailures();
      await load();
    } finally {
      setClearing(false);
    }
  }

  if (failed && !data) {
    return <p role="alert" className="rounded-xl border border-border p-4 text-sm text-text-secondary">
      Couldn’t load fetch failures. <button className="min-h-11 font-medium underline" onClick={() => void load()}>Retry</button>
    </p>;
  }
  if (!data) return <LoadingSpinner />;

  const needle = search.trim().toLowerCase();
  const items = data.items.filter(item => !needle || item.url.toLowerCase().includes(needle));

  return <section aria-labelledby="fetch-failures-heading" className="space-y-4">
    {failed && <p role="alert" className="rounded-xl border border-border p-3 text-sm text-text-primary">
      The last refresh failed, so this list may be out of date. <button className="min-h-11 font-medium underline" onClick={() => void load()}>Try again</button>
    </p>}
    {tier?.configured && tier.state !== 'ok' && <Alert variant="warning">
      <p className="font-medium">
        {tier.state === 'paused' ? 'Browserless Cloud is paused' : 'Browserless Cloud has reached its monthly limit'}
      </p>
      <p className="mt-1">{tier.reason}</p>
      <p className="mt-1">
        {tier.state === 'paused' && tier.resume_at
          ? `It will be tried again around ${when(tier.resume_at)}. `
          : ''}
        Pages only this service can read fail to load meanwhile. That does not count against anyone’s price watch.
      </p>
    </Alert>}
    {tier?.configured && tier.state === 'ok' && tier.monthly_limit !== null && <p className="text-xs text-text-secondary">
      Browserless Cloud fetches this month: {tier.calls_this_month} of {tier.monthly_limit}
    </p>}
    <div className="rounded-2xl border border-border bg-surface-raised p-4 sm:p-5">
      <h2 id="fetch-failures-heading" className="font-display text-2xl font-bold text-text-primary">Fetch failures</h2>
      <p className="mt-2 max-w-3xl text-sm text-text-secondary">
        Pages GiftGoblin could not read at all, after every fetch tier had been tried. A single tier failing and the
        next one succeeding is not shown here. Open a page to see the likely cause.
      </p>
      <p className="mt-2 text-xs text-text-secondary">Last 7 days</p>
    </div>

    <div className="flex flex-wrap items-center gap-2">
      <p className="text-sm font-medium text-text-primary">
        {data.total} {data.total === 1 ? 'failure' : 'failures'} across {data.urls} {data.urls === 1 ? 'page' : 'pages'}
      </p>
      <div className="min-w-0 grow sm:max-w-xs">
        <Input aria-label="Search fetch failures" placeholder="Search by URL" value={search} onChange={event => setSearch(event.target.value)} />
      </div>
      <Button type="button" size="sm" variant="secondary" onClick={() => void load()}>Refresh</Button>
      {data.total > 0 && <Button type="button" size="sm" variant="danger" disabled={clearing} onClick={() => void clear()}>Clear history</Button>}
    </div>

    {items.length === 0 ? (
      <p className="rounded-xl border border-border p-4 text-sm text-text-secondary">
        {needle ? 'No pages match this search.' : 'No pages have failed in the last 7 days.'}
      </p>
    ) : (
      <ul className="space-y-3">
        {items.map(item => <li key={item.url} className="rounded-2xl border border-border bg-surface-raised">
          <details className="group">
            <summary className="flex min-h-11 cursor-pointer list-none flex-col gap-2 p-4 sm:flex-row sm:items-start sm:justify-between">
              <div className="min-w-0 space-y-1">
                <p className="break-all text-sm font-medium text-text-primary">{item.url}</p>
                <p className="text-sm text-text-secondary">{item.reason}</p>
                <p className="text-xs text-text-secondary">Last failed {when(item.last_seen)}</p>
              </div>
              <div className="flex shrink-0 items-center gap-2">
                <Badge variant="danger">Failed {item.failures} {item.failures === 1 ? 'time' : 'times'}</Badge>
                <span className="text-xs text-text-secondary underline group-open:hidden">Details</span>
                <span className="hidden text-xs text-text-secondary underline group-open:inline">Hide</span>
              </div>
            </summary>
            <div className="space-y-3 border-t border-border p-4 text-sm">
              <div>
                <p className="font-medium text-text-primary">Likely cause</p>
                <p className="text-text-secondary">{item.reason_help}</p>
              </div>
              <div>
                <p className="font-medium text-text-primary">Tiers tried on the last failure</p>
                <p className="text-text-secondary">
                  {item.tried.length ? item.tried.map(tier => tiers[tier] ?? tier).join(', ') : 'Not recorded'}
                </p>
              </div>
              {item.sources.length > 0 && <div>
                <p className="font-medium text-text-primary">Where it happened</p>
                <p className="text-text-secondary">{item.sources.map(source => sources[source] ?? source).join(', ')}</p>
              </div>}
              {item.detail && <div>
                <p className="font-medium text-text-primary">Technical detail</p>
                <p className="break-words text-text-secondary">{item.detail}</p>
              </div>}
              <div>
                <p className="font-medium text-text-primary">Recent failures</p>
                <ul className="mt-1 space-y-1 text-text-secondary">
                  {item.history.map((entry, index) => <li key={index}>
                    <time dateTime={new Date(entry.ts * 1000).toISOString()}>{when(entry.ts)}</time> · {entry.reason}
                  </li>)}
                </ul>
                <p className="mt-1 text-xs text-text-secondary">First seen {when(item.first_seen)}</p>
              </div>
            </div>
          </details>
        </li>)}
      </ul>
    )}
  </section>;
}
