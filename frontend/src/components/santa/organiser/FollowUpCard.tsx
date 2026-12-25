import { useEffect, useRef, useState } from 'react';
import { clsx } from 'clsx';
import { Bell, Gift, Mail } from 'lucide-react';
import api from '../../../services/api';
import { Button } from '../../ui';
import { motionSafe, primaryClass, statusOf } from '../santaForm';
import { CopyButton, ErrorLine, useAnnounce, SectionCard, budgetText, listNames, peopleIn, plural } from './organiserShared';
import { santaErrorMessage } from '../../../utils/santaErrors';
import type { SantaNudgeKind, SantaOverview } from '../../../types/santa';

interface FollowUpCardProps {
  groupId: number;
  overview: SantaOverview;
  focusOnMount: boolean;
  onSent: () => void;
}

function resultText(sent: number, skipped: number): string {
  if (sent === 0 && skipped === 0) return 'Nobody needed that.';
  return `${sent} sent, ${skipped} have no email address.`;
}

export function FollowUpCard({ groupId, overview, focusOnMount, onSent }: FollowUpCardProps) {
  const { event, progress } = overview;
  const complete = event.status === 'complete';
  const inPeople = peopleIn(overview.participants);
  const notOpened = inPeople.filter((p) => !p.opened).map((p) => p.display_name);
  const notSeen = inPeople.filter((p) => !p.revealed).map((p) => p.display_name);
  const [busy, setBusy] = useState<SantaNudgeKind | null>(null);
  const [result, setResult] = useState('');
  const [error, setError] = useState('');
  const headingRef = useRef<HTMLHeadingElement>(null);
  const announce = useAnnounce();

  useEffect(() => {
    if (focusOnMount) headingRef.current?.focus();
    // Only on first show after the draw.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const nudge = async (kind: SantaNudgeKind) => {
    setBusy(kind);
    setResult('');
    setError('');
    try {
      const { sent, skipped } = await api.nudgeSanta(groupId, event.id, kind);
      const text = resultText(sent, skipped);
      setResult(text);
      announce(text);
      onSent();
    } catch (err) {
      const status = statusOf(err);
      const fallback =
        status === 429
          ? 'You have sent a lot of reminders. Wait a bit before sending more.'
          : 'We could not send that. Please try again.';
      setError(santaErrorMessage(err, fallback));
    } finally {
      setBusy(null);
    }
  };

  const budget = budgetText(event);
  const reminder = [
    'Quick reminder about our Secret Santa: please open your personal page and check who you are buying for.',
    budget ? `Remember the budget is ${budget}.` : '',
    'Keep it a secret and have fun finding something they will love.',
  ]
    .filter(Boolean)
    .join('\n');
  const reminderRef = useRef<HTMLTextAreaElement>(null);

  return (
    <SectionCard
      ref={headingRef}
      title="Follow up"
      intro={complete ? 'This Secret Santa is complete. Merry Christmas.' : 'The names are drawn. Here is how everyone is getting on.'}
    >
      <ul className="space-y-1 text-base text-text-primary">
        <li>{progress.opened_count} of {progress.in_count} people have opened their page</li>
        <li>{progress.revealed_count} of {progress.in_count} have seen who they are buying for</li>
      </ul>

      {notOpened.length > 0 && (
        <div className="space-y-1">
          <h3 className="text-sm font-semibold text-text-primary">Not opened their page yet</h3>
          <p className="text-base text-text-secondary">{listNames(notOpened)}</p>
        </div>
      )}
      {notSeen.length > 0 && !complete && (
        <div className="space-y-1">
          <h3 className="text-sm font-semibold text-text-primary">Yet to see who they are buying for</h3>
          <p className="text-base text-text-secondary">{listNames(notSeen)}</p>
        </div>
      )}

      {!complete && (
        <div className="space-y-3 border-t border-border pt-4">
          <h3 className="font-display text-lg text-text-primary">Send a nudge</h3>
          <div className="flex flex-col gap-2 sm:flex-row sm:flex-wrap">
            {notOpened.length > 0 && (
              <Button type="button" className={clsx('min-h-[44px] gap-2', primaryClass, motionSafe)} onClick={() => nudge('not_opened')} loading={busy === 'not_opened'} disabled={busy !== null}>
                <Bell className="h-4 w-4" aria-hidden="true" />
                Remind {plural(notOpened.length, 'person', 'people')} to open their page
              </Button>
            )}
            <Button type="button" variant="secondary" className={clsx('min-h-[44px] gap-2', motionSafe)} onClick={() => nudge('gift_reminder')} loading={busy === 'gift_reminder'} disabled={busy !== null}>
              <Gift className="h-4 w-4" aria-hidden="true" />
              Send a Christmas surprise reminder
            </Button>
            <Button type="button" variant="secondary" className={clsx('min-h-[44px] gap-2', motionSafe)} onClick={() => nudge('draw_done')} loading={busy === 'draw_done'} disabled={busy !== null}>
              <Mail className="h-4 w-4" aria-hidden="true" />
              Send the draw email again
            </Button>
          </div>
          <ErrorLine message={error} />
        </div>
      )}
      {result && <p className="text-base text-goblin-800 dark:text-goblin-300">{result}</p>}

      {!complete && (
        <div className="space-y-2 border-t border-border pt-4">
          <label htmlFor="family-reminder" className="block text-sm font-medium text-text-primary">
            Copy a reminder for the family chat
          </label>
          <textarea
            ref={reminderRef}
            id="family-reminder"
            readOnly
            rows={4}
            value={reminder}
            onFocus={(e) => e.currentTarget.select()}
            className="block w-full rounded-lg border border-border bg-surface-overlay px-3 py-2 text-base text-text-primary focus:outline-none focus-visible:ring-2 focus-visible:ring-goblin-500"
          />
          <div className="flex flex-wrap gap-2">
            <CopyButton text={reminder} label="Copy reminder" fieldRef={reminderRef} />
          </div>
        </div>
      )}
    </SectionCard>
  );
}
