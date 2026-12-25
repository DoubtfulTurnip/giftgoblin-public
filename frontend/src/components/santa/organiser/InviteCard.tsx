import { useRef, useState } from 'react';
import { clsx } from 'clsx';
import { Link2Off } from 'lucide-react';
import api from '../../../services/api';
import { Button, ConfirmModal } from '../../ui';
import { motionSafe } from '../santaForm';
import { CopyButton, ErrorLine, LinkBox, SectionCard, budgetText, inviteUrl } from './organiserShared';
import { santaErrorMessage } from '../../../utils/santaErrors';
import type { SantaOverview } from '../../../types/santa';

function familyMessage(overview: SantaOverview, url: string): string {
  const { event } = overview;
  const parts = [`Hi everyone! We are doing a Secret Santa${event.name ? ` (${event.name})` : ''}.`];
  parts.push(`Join here, it only takes a minute: ${url}`);
  const budget = budgetText(event);
  if (budget) parts.push(`The budget is ${budget} per gift.`);
  return parts.join('\n');
}

interface InviteCardProps {
  groupId: number;
  overview: SantaOverview;
  next: boolean;
  onChanged: () => void;
}

export function InviteCard({ groupId, overview, next, onChanged }: InviteCardProps) {
  const { event, join_path: joinPath, join_enabled: joinEnabled } = overview;
  const [rotating, setRotating] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [toggling, setToggling] = useState(false);
  const [error, setError] = useState('');
  const messageRef = useRef<HTMLTextAreaElement>(null);

  if (event.status !== 'pending' || !joinPath) {
    return (
      <SectionCard title="Invite">
        <p className="flex items-start gap-2 text-base text-text-primary">
          <Link2Off className="mt-0.5 h-5 w-5 shrink-0 text-text-secondary" aria-hidden="true" />
          {event.status !== 'pending' ? 'Joining is closed because the draw has happened.' : 'Joining is not available right now.'}
        </p>
      </SectionCard>
    );
  }

  const url = inviteUrl(joinPath);
  const message = familyMessage(overview, url);

  const toggle = async () => {
    setToggling(true);
    setError('');
    try {
      await api.setSantaJoinEnabled(groupId, event.id, !joinEnabled);
      onChanged();
    } catch (err) {
      setError(santaErrorMessage(err, 'We could not change that. Please try again.'));
    } finally {
      setToggling(false);
    }
  };

  const rotate = async () => {
    setRotating(true);
    setError('');
    try {
      await api.rotateSantaJoinLink(groupId, event.id);
      onChanged();
    } catch (err) {
      setError(santaErrorMessage(err, 'We could not make a new link. Please try again.'));
    } finally {
      setRotating(false);
      setConfirming(false);
    }
  };

  return (
    <SectionCard
      title="Invite"
      next={next}
      intro="Send this link to everyone who should take part. They do not need an account."
    >
      <ErrorLine message={error} />
      <LinkBox url={url} label="Invite link" shareTitle={`Join ${event.name}`} primaryCopy={next} />

      <div className="space-y-2">
        <label htmlFor="family-message" className="block text-sm font-medium text-text-primary">
          Message to paste in the family chat
        </label>
        <textarea
          ref={messageRef}
          id="family-message"
          readOnly
          rows={5}
          value={message}
          onFocus={(e) => e.currentTarget.select()}
          className="block w-full rounded-lg border border-border bg-surface-overlay px-3 py-2 text-base text-text-primary focus:outline-none focus-visible:ring-2 focus-visible:ring-goblin-500"
        />
        <div className="flex flex-wrap gap-2">
          <CopyButton text={message} label="Copy message" fieldRef={messageRef} />
        </div>
      </div>

      <div className="space-y-2 border-t border-border pt-4">
        <div className="flex items-center justify-between gap-3">
          <div>
            <p id="join-switch-label" className="text-base font-medium text-text-primary">
              {joinEnabled ? 'Joining is open' : 'Joining is paused'}
            </p>
            <p className="text-sm text-text-secondary">
              {joinEnabled ? 'Anyone with the link can join.' : 'Nobody can join with the link until you open it again.'}
            </p>
          </div>
          <button
            type="button"
            role="switch"
            aria-checked={joinEnabled}
            aria-labelledby="join-switch-label"
            disabled={toggling}
            onClick={toggle}
            className={clsx(
              'relative inline-flex h-11 w-16 shrink-0 items-center rounded-full border-2 transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-goblin-500 focus-visible:ring-offset-2 focus-visible:ring-offset-surface disabled:opacity-60',
              motionSafe,
              joinEnabled ? 'border-goblin-700 bg-goblin-700' : 'border-border bg-surface-overlay'
            )}
          >
            <span
              className={clsx(
                'inline-block h-7 w-7 rounded-full bg-white shadow transition-transform motion-reduce:transition-none',
                joinEnabled ? 'translate-x-7' : 'translate-x-1 border border-border'
              )}
            />
          </button>
        </div>
        <Button type="button" variant="ghost" className={clsx('min-h-[44px]', motionSafe)} onClick={() => setConfirming(true)}>
          Make a new invite link
        </Button>
      </div>

      <ConfirmModal
        isOpen={confirming}
        onClose={() => setConfirming(false)}
        onConfirm={rotate}
        title="Make a new invite link?"
        message="The old link will stop working straight away, so anyone who has not joined yet will need the new one. People who have already joined are not affected."
        confirmLabel="Make a new link"
        cancelLabel="Keep the old link"
        variant="default"
        loading={rotating}
      />
    </SectionCard>
  );
}
