import { useEffect, useId, useRef, useState } from 'react';
import type { RefObject } from 'react';
import { clsx } from 'clsx';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useNavigate } from 'react-router-dom';
import { Trash2 } from 'lucide-react';
import api from '../../../services/api';
import { useToast } from '../../../context/ToastContext';
import { Button, LoadingSpinner, Modal } from '../../ui';
import { motionSafe } from '../santaForm';
import { ErrorLine, peopleIn } from './organiserShared';
import { santaErrorMessage } from '../../../utils/santaErrors';
import type { SantaEventStatus, SantaOverview } from '../../../types/santa';

interface DeleteEventModalProps {
  groupId: number;
  eventId: number;
  eventName: string;
  status: SantaEventStatus;
  overview?: SantaOverview;
  onClose: () => void;
  returnFocusRef?: RefObject<HTMLElement | null>;
}

function countText(emailable: number, total: number): string {
  const people = total === 1 ? 'person' : 'people';
  const verb = emailable === 1 ? 'has' : 'have';
  return `${emailable} of ${total} ${people} ${verb} an email address and would be emailed`;
}

export function DeleteEventModal({ groupId, eventId, eventName, status, overview, onClose, returnFocusRef }: DeleteEventModalProps) {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { addToast } = useToast();
  const [notify, setNotify] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const keepRef = useRef<HTMLButtonElement>(null);
  const labelId = useId();
  const helperId = useId();

  const fetched = useQuery({
    queryKey: ['santaOverview', groupId, eventId],
    queryFn: () => api.getSantaOverview(groupId, eventId),
    enabled: !overview,
    retry: false,
  });
  const info = overview ?? fetched.data;
  const loading = !overview && fetched.isLoading;
  const count = info?.notify_count;
  const nobody = count === 0;
  const drawn = status !== 'pending' && status !== 'ended';

  useEffect(() => {
    keepRef.current?.focus();
  }, []);

  const close = () => {
    if (!busy) onClose();
  };

  const remove = async () => {
    const sendEmails = notify && !nobody;
    setBusy(true);
    setError('');
    try {
      await api.cancelSecretSantaEvent(groupId, eventId, sendEmails);
      void queryClient.invalidateQueries({ queryKey: ['myEvents'] });
      void queryClient.invalidateQueries({ queryKey: ['secretSantas', groupId] });
      void queryClient.invalidateQueries({ queryKey: ['santaOverview', groupId, eventId], refetchType: 'none' });
      addToast({ message: sendEmails ? 'Secret Santa deleted. Emails sent.' : 'Secret Santa deleted' });
      navigate('/events', { replace: true });
      onClose();
    } catch (err) {
      setError(santaErrorMessage(err, 'We could not delete it. Please try again.'));
      setBusy(false);
    }
  };

  let helper: string;
  if (loading) helper = 'Checking who has an email address.';
  else if (nobody) helper = 'Nobody has an email address to notify.';
  else if (info && count !== undefined) helper = countText(count, peopleIn(info.participants).length);
  else helper = 'Everyone with an email address would be emailed.';

  return (
    <Modal isOpen onClose={close} title="Delete this Secret Santa?" returnFocusRef={returnFocusRef}>
      <div className="space-y-4">
        <div className="space-y-2 text-base text-text-secondary">
          {status === 'ended' ? <p>This event and its saved history will be permanently removed.</p> : drawn ? (
            <p>
              The draw will be discarded. Nobody will be able to see who they were matched with, and every personal link
              will stop working.
            </p>
          ) : (
            <p>
              <span className="font-medium text-text-primary break-words">{eventName}</span> and its invite link will be removed.
            </p>
          )}
          <p>This cannot be undone.</p>
        </div>

        {status !== 'ended' && <div className="flex items-start justify-between gap-3 rounded-lg border border-border bg-surface-overlay p-3">
          <div className="min-w-0">
            <p id={labelId} className="text-base font-medium text-text-primary">
              Email everyone to tell them it has been cancelled
            </p>
            <p id={helperId} className="flex items-center gap-2 text-sm text-text-secondary">
              {loading && <LoadingSpinner size="sm" />}
              {helper}
            </p>
          </div>
          <button
            type="button"
            role="switch"
            aria-checked={notify && !nobody}
            aria-labelledby={labelId}
            aria-describedby={helperId}
            disabled={busy || nobody}
            onClick={() => setNotify((v) => !v)}
            className={clsx(
              'relative inline-flex h-11 w-16 shrink-0 items-center rounded-full border-2 transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-goblin-500 focus-visible:ring-offset-2 focus-visible:ring-offset-surface disabled:opacity-50',
              motionSafe,
              notify && !nobody ? 'border-goblin-700 bg-goblin-700' : 'border-border bg-surface'
            )}
          >
            <span
              className={clsx(
                'inline-block h-7 w-7 rounded-full bg-white shadow transition-transform motion-reduce:transition-none',
                notify && !nobody ? 'translate-x-7' : 'translate-x-1 border border-border'
              )}
            />
          </button>
        </div>}

        <ErrorLine message={error} />

        <div className="flex flex-wrap justify-end gap-3">
          <Button ref={keepRef} type="button" variant="secondary" className={clsx('min-h-[44px]', motionSafe)} onClick={close} disabled={busy}>
            Keep it
          </Button>
          <Button type="button" variant="danger" className={clsx('min-h-[44px] gap-2', motionSafe)} onClick={remove} loading={busy}>
            Delete Secret Santa
          </Button>
        </div>
      </div>
    </Modal>
  );
}

interface DeleteEventButtonProps {
  groupId: number;
  eventId: number;
  eventName: string;
  status: SantaEventStatus;
  overview?: SantaOverview;
  compact?: boolean;
}

export function DeleteEventButton({ groupId, eventId, eventName, status, overview, compact = false }: DeleteEventButtonProps) {
  const [open, setOpen] = useState(false);
  const triggerRef = useRef<HTMLButtonElement>(null);
  return (
    <>
      <Button
        ref={triggerRef}
        type="button"
        variant="danger-ghost"
        className={clsx('min-h-[44px] gap-2', compact && 'text-sm', motionSafe)}
        onClick={() => setOpen(true)}
      >
        <Trash2 className="h-4 w-4" aria-hidden="true" />
        {compact ? (
          <>
            Delete<span className="sr-only"> {eventName}</span>
          </>
        ) : (
          'Delete this Secret Santa'
        )}
      </Button>
      {open && (
        <DeleteEventModal
          groupId={groupId}
          eventId={eventId}
          eventName={eventName}
          status={status}
          overview={overview}
          returnFocusRef={triggerRef}
          onClose={() => setOpen(false)}
        />
      )}
    </>
  );
}

export function DeleteEventArea(props: Omit<DeleteEventButtonProps, 'compact'>) {
  return (
    <section aria-labelledby="delete-area-title" className="mt-4 space-y-2 border-t border-border pt-6">
      <h2 id="delete-area-title" className="font-display text-lg text-text-primary">
        Delete this Secret Santa
      </h2>
      <p className="max-w-prose text-base text-text-secondary">
        Remove it for everyone. You can choose whether to tell them by email.
      </p>
      <DeleteEventButton {...props} />
    </section>
  );
}
