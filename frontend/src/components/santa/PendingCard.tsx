import { useRef, useState } from 'react';
import { clsx } from 'clsx';
import { CalendarClock, UserCheck, UserMinus } from 'lucide-react';
import api from '../../services/api';
import { Button, Card, CardContent, ConfirmModal } from '../ui';
import { RosterList } from './RosterList';
import { santaErrorMessage } from '../../utils/santaErrors';
import type { SantaRosterEntry } from '../../types/santa';
import { formatLongDate, motionSafe } from './santaForm';

interface PendingCardProps {
  token: string;
  roster: SantaRosterEntry[];
  drawDate: string | null;
  optedOut: boolean;
  onChanged: () => void;
}

export function PendingCard({ token, roster, drawDate, optedOut, onChanged }: PendingCardProps) {
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const headingRef = useRef<HTMLHeadingElement>(null);
  const optOutRef = useRef<HTMLDivElement>(null);
  const inCount = roster.filter((r) => r.status === 'in').length;
  const draw = formatLongDate(drawDate);

  const change = async (action: 'out' | 'in') => {
    if (busy) return;
    setBusy(true);
    setError('');
    try {
      if (action === 'out') await api.santaOptOut(token);
      else await api.santaOptIn(token);
      setConfirming(false);
      onChanged();
      headingRef.current?.focus();
    } catch (err) {
      setConfirming(false);
      setError(santaErrorMessage(err, 'We could not update that. Please try again.'));
      onChanged();
      window.setTimeout(() => (optOutRef.current?.querySelector('button') ?? headingRef.current)?.focus(), 0);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card>
      <CardContent className="space-y-4">
        {optedOut && (
          <div className="space-y-3 rounded-lg border border-border bg-surface-overlay p-4">
            <p className="flex items-center gap-2 font-medium text-text-primary">
              <UserMinus className="h-5 w-5 shrink-0" aria-hidden="true" />
              You have opted out of this Secret Santa.
            </p>
            <Button
              type="button"
              className={clsx('min-h-[44px] gap-2', motionSafe)}
              onClick={() => change('in')}
              loading={busy}
            >
              <UserCheck className="h-4 w-4" aria-hidden="true" />
              Opt back in
            </Button>
          </div>
        )}
        <div className="space-y-1">
          <h2 ref={headingRef} tabIndex={-1} className="font-display text-lg text-text-primary focus:outline-none">
            {inCount} {inCount === 1 ? 'person is' : 'people are'} in so far.
          </h2>
          {draw && (
            <p className="flex items-center gap-2 text-sm text-text-secondary">
              <CalendarClock className="h-4 w-4 shrink-0" aria-hidden="true" />
              Draw planned for {draw}
            </p>
          )}
        </div>
        <RosterList people={roster} />
        {!optedOut && (
          <div ref={optOutRef}>
            <Button
                      type="button"
              variant="ghost"
              className={clsx('min-h-[44px] text-text-secondary', motionSafe)}
              onClick={() => setConfirming(true)}
            >
              Opt out
            </Button>
          </div>
        )}
        {error && (
          <p role="alert" className="text-sm text-red-700 dark:text-red-400">
            {error}
          </p>
        )}
      </CardContent>
      <ConfirmModal
        isOpen={confirming}
        onClose={() => {
          setConfirming(false);
          window.setTimeout(() => optOutRef.current?.querySelector('button')?.focus(), 0);
        }}
        onConfirm={() => change('out')}
        title="Opt out of this Secret Santa?"
        message="You will not be included in the draw. You can opt back in until the draw happens."
        confirmLabel="Opt out"
        loading={busy}
      />
    </Card>
  );
}
