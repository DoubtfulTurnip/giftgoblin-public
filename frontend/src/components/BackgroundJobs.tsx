import { useState, type FormEvent } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { isAxiosError } from 'axios';
import api from '../services/api';
import { Alert, Badge, Button } from './ui';

interface Job {
  name: string;
  title: string;
  description: string;
  schedule_text: string;
  can_start: boolean;
  active: boolean;
  status: string;
  overdue?: boolean;
  next_due?: number;
  last_start?: string;
  last_completion?: string;
  last_outcome?: string;
  last_success?: string;
  last_failure?: string;
  duration?: number;
}
interface Snapshot {
  scheduler_seen?: string;
  worker_seen?: string;
  scheduler_status: string;
  worker_status: string;
  observed_at: number;
  jobs: Job[];
  manual_price: Job;
}

type Tone = 'default' | 'success' | 'warning' | 'danger' | 'info';

const STATUS: Record<string, { label: string; tone: Tone }> = {
  running: { label: 'Running now', tone: 'info' },
  queued: { label: 'Waiting to start', tone: 'warning' },
  retrying: { label: 'Trying again', tone: 'warning' },
  completed: { label: 'Finished', tone: 'success' },
  skipped: { label: 'Nothing to do', tone: 'default' },
  failed: { label: 'Failed', tone: 'danger' },
  stopped: { label: 'Stopped', tone: 'default' },
  unknown: { label: 'Has not run yet', tone: 'default' },
};

const SERVICE: Record<string, { label: string; tone: Tone }> = {
  online: { label: 'Running', tone: 'success' },
  stale: { label: 'Not responding', tone: 'danger' },
  unknown: { label: 'Not seen yet', tone: 'warning' },
};

function seconds(value?: number | string) {
  return value ? Number(value) : null;
}

function timeAgo(value: number | string | undefined, now: number) {
  const then = seconds(value);
  if (!then) return 'never';
  const diff = Math.max(0, now - then);
  if (diff < 60) return 'just now';
  if (diff < 3600) return `${Math.floor(diff / 60)} min ago`;
  if (diff < 86400) return `${Math.floor(diff / 3600)} hours ago`;
  return `${Math.floor(diff / 86400)} days ago`;
}

function timeUntil(value: number | undefined, now: number) {
  if (!value) return 'not known yet';
  const diff = value - now;
  const when = new Date(value * 1000).toLocaleString([], { weekday: 'short', hour: 'numeric', minute: '2-digit' });
  if (diff <= 60) return `any moment now (${when})`;
  if (diff < 3600) return `in ${Math.ceil(diff / 60)} min (${when})`;
  if (diff < 86400) return `in ${Math.round(diff / 3600)} hours (${when})`;
  return when;
}

function length(value?: number) {
  if (value == null) return '';
  if (value < 1) return 'under a second';
  if (value < 60) return `${Math.round(value)} seconds`;
  return `${Math.floor(value / 60)} min ${Math.round(value % 60)} s`;
}

function errorText(error: unknown, fallback: string) {
  const detail = isAxiosError(error) && error.response?.data?.detail;
  return typeof detail === 'string' ? detail : fallback;
}

function RunSummary({ job, now }: { job: Job; now: number }) {
  if (job.status === 'unknown') return <p className="text-sm text-text-secondary">This job has not run since it was last set up.</p>;
  const finished = job.last_completion ? `finished ${timeAgo(job.last_completion, now)}` : '';
  const took = job.duration != null ? `, took ${length(job.duration)}` : '';
  return <ul className="space-y-1 text-sm text-text-secondary">
    {job.active
      ? <li>Started {timeAgo(job.last_start, now)}.</li>
      : <li>Last run {finished}{took}.</li>}
    {job.last_failure && job.last_outcome !== 'failed' && <li>Last failure: {timeAgo(job.last_failure, now)}.</li>}
  </ul>;
}

function JobCard({ job, now, busy, onAction }: {
  job: Job; now: number; busy: boolean; onAction: (job: Job, action: 'start' | 'stop' | 'restart') => void;
}) {
  const status = STATUS[job.status] ?? STATUS.unknown;
  return <article className="space-y-3 rounded-lg border border-border bg-surface-raised p-4">
    <div className="flex flex-wrap items-start justify-between gap-2">
      <div className="min-w-0">
        <h3 className="font-semibold">{job.title}</h3>
        <p className="text-sm text-text-secondary">{job.description}</p>
      </div>
      <Badge variant={status.tone}>{status.label}</Badge>
    </div>
    <p className="text-sm">Runs: {job.schedule_text || 'on a schedule'}. Next run {timeUntil(job.next_due, now)}.</p>
    {job.overdue && <Alert variant="warning">This job should have started already. Check that the scheduler is running.</Alert>}
    <RunSummary job={job} now={now} />
    <div className="flex flex-wrap gap-2">
      <Button size="sm" variant="secondary" disabled={busy || job.active || !job.can_start} onClick={() => onAction(job, 'start')}>Start now</Button>
      <Button size="sm" variant="secondary" disabled={busy || !job.active} onClick={() => onAction(job, 'stop')}>Stop</Button>
      <Button size="sm" variant="secondary" disabled={busy || !job.can_start} onClick={() => onAction(job, 'restart')}>Restart</Button>
    </div>
    <div className="flex flex-wrap gap-4 text-sm">
      {job.name === 'tasks.auto_backup' && <Link className="underline" to="?section=backups">Manage backups</Link>}
      {job.name.includes('price') && <Link className="underline" to="?section=fetch-failures">Fetch failures</Link>}
    </div>
  </article>;
}

export function BackgroundJobs() {
  const [itemId, setItemId] = useState('');
  const [sending, setSending] = useState(false);
  const [acting, setActing] = useState(false);
  const [message, setMessage] = useState('');
  const query = useQuery({
    queryKey: ['admin', 'background-jobs'],
    queryFn: async () => (await api.axios.get<Snapshot>('/api/admin/jobs')).data,
    refetchInterval: 5000,
    refetchIntervalInBackground: false,
    refetchOnWindowFocus: 'always',
  });

  async function recheck(event: FormEvent) {
    event.preventDefault();
    if (sending) return;
    setSending(true);
    setMessage('');
    try {
      await api.axios.post(`/api/admin/jobs/price-recheck/${itemId}`);
      setMessage(`Price recheck queued for item ${itemId}.`);
      await query.refetch();
    } catch (error) {
      setMessage(errorText(error, 'Could not confirm the recheck. Refresh job status.'));
    } finally {
      setSending(false);
    }
  }

  async function act(job: Job, action: 'start' | 'stop' | 'restart') {
    const question = {
      start: `Start "${job.title}" now?`,
      stop: `Stop "${job.title}"? Work already done is kept, but the current run ends early.`,
      restart: `Restart "${job.title}"? Any current run is stopped and a new one starts.`,
    }[action];
    if (acting || !window.confirm(question)) return;
    setActing(true);
    setMessage('');
    try {
      await api.axios.post(`/api/admin/jobs/${job.name}/${action}`);
      const done = { start: 'queued to start', stop: 'stopped', restart: 'restarted' }[action];
      setMessage(`"${job.title}" ${done}.`);
      await query.refetch();
    } catch (error) {
      setMessage(errorText(error, `Could not ${action} the job. Refresh job status.`));
    } finally {
      setActing(false);
    }
  }

  const data = query.data;
  const now = data?.observed_at ?? Date.now() / 1000;
  const scheduler = data && (SERVICE[data.scheduler_status] ?? SERVICE.unknown);
  const worker = data && (SERVICE[data.worker_status] ?? SERVICE.unknown);
  return <section className="space-y-4">
    <h2 className="font-display text-2xl">Background jobs</h2>
    <p className="text-sm text-text-secondary">These jobs run on their own in the background. You can start one early, stop it, or restart it here. Times are shown in your local time.</p>
    {query.isError && <p role="alert">Status unavailable. {data && 'Showing the last successful refresh.'} <button className="underline" onClick={() => query.refetch()}>Retry</button></p>}
    {query.isLoading && <p>Loading job status…</p>}
    {message && <p role="status" className="rounded-lg border border-border p-3 text-sm">{message}</p>}
    {data && scheduler && worker && <>
      <div className="grid gap-3 sm:grid-cols-2">
        <div className="rounded-lg border border-border p-3 text-sm">
          <p className="font-medium">Scheduler <Badge variant={scheduler.tone}>{scheduler.label}</Badge></p>
          <p className="text-text-secondary">Starts jobs at the right time. Last seen {timeAgo(data.scheduler_seen, now)}.</p>
        </div>
        <div className="rounded-lg border border-border p-3 text-sm">
          <p className="font-medium">Worker <Badge variant={worker.tone}>{worker.label}</Badge></p>
          <p className="text-text-secondary">Does the work. Last seen {timeAgo(data.worker_seen, now)}.</p>
        </div>
      </div>
      {!data.jobs.length && <p>Waiting for the scheduler to report its jobs.</p>}
      {data.jobs.map(job => <JobCard key={job.name} job={job} now={now} busy={acting} onAction={act} />)}
      <form onSubmit={recheck} className="space-y-2 rounded-lg border border-border p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="font-semibold">Recheck one item's price</h3>
          <Badge variant={(STATUS[data.manual_price.status] ?? STATUS.unknown).tone}>{(STATUS[data.manual_price.status] ?? STATUS.unknown).label}</Badge>
        </div>
        <label className="text-sm">Item ID <input className="rounded border bg-surface px-2" type="number" min="1" step="1" required
          value={itemId} onChange={event => setItemId(event.target.value)} /></label>{' '}
        <Button size="sm" variant="secondary" disabled={sending || !itemId}>{sending ? 'Queuing…' : 'Recheck price'}</Button>
        <p className="text-sm text-text-secondary">This check runs quietly. Each item can be requested once an hour.</p>
        {data.manual_price.status !== 'unknown' && <RunSummary job={data.manual_price} now={now} />}
        <Link className="text-sm underline" to="?section=fetch-failures">Fetch failures</Link>
      </form>
    </>}
  </section>;
}
