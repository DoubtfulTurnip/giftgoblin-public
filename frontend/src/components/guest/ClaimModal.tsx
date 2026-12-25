import { useEffect, useId, useRef } from 'react';
import type { FormEvent } from 'react';
import { Button, Modal } from '../ui';
import { NameAsk, useNameAsk } from './NameAsk';
import type { GuestItem } from './guestTypes';
import { RESERVATION_DAYS } from '../../utils/reservations';

interface ClaimModalProps {
  item: GuestItem | null;
  claimType: 'reserve' | 'purchase';
  /** null means we have never asked. */
  knownName: string | null;
  busy: boolean;
  error: string;
  onConfirm: (name: string) => void;
  onClose: () => void;
}

export function ClaimModal({ item, claimType, knownName, busy, error, onConfirm, onClose }: ClaimModalProps) {
  return (
    <Modal
      isOpen={item !== null}
      onClose={onClose}
      title={claimType === 'reserve' ? 'Reserve this item' : 'Mark as bought'}
    >
      {item && (
        <ClaimForm
          key={`${item.id}-${claimType}`}
          item={item}
          claimType={claimType}
          knownName={knownName}
          busy={busy}
          error={error}
          onConfirm={onConfirm}
          onClose={onClose}
        />
      )}
    </Modal>
  );
}

function ClaimForm({ item, claimType, knownName, busy, error, onConfirm, onClose }: Omit<ClaimModalProps, 'item'> & { item: GuestItem }) {
  const inputId = useId();
  const ask = useNameAsk('');
  const asking = knownName === null;
  const formRef = useRef<HTMLFormElement>(null);

  useEffect(() => {
    // The dialog moves focus to its first control; settle on the name field instead.
    const t = window.setTimeout(() => {
      (formRef.current?.querySelector<HTMLElement>('input') ?? formRef.current?.querySelector<HTMLElement>('[data-initial-focus]'))?.focus();
    }, 0);
    return () => window.clearTimeout(t);
  }, []);

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (busy) return;
    if (!asking) {
      onConfirm(knownName);
      return;
    }
    const name = ask.resolve();
    if (name !== null) onConfirm(name);
  };

  return (
    <form ref={formRef} onSubmit={submit} className="space-y-4" noValidate>
      <p tabIndex={-1} data-initial-focus className="font-medium text-text-primary focus:outline-none">
        {item.title}
      </p>
      {asking ? (
        <NameAsk ask={ask} inputId={inputId} />
      ) : (
        <p className="text-sm text-text-secondary">
          {claimType === 'reserve' ? 'Reserving' : 'Marking as bought'} as {knownName || 'Anonymous'}.
        </p>
      )}
      {claimType === 'reserve' && (
        <p className="text-sm text-text-secondary">
          Reservations last {RESERVATION_DAYS} days. If it hasn&apos;t been bought by then, it becomes available to others again.
        </p>
      )}
      {error && (
        <p role="alert" className="text-sm text-red-700 dark:text-red-400">
          {error}
        </p>
      )}
      <div className="flex flex-wrap justify-end gap-2">
        <Button type="button" variant="secondary" className="min-h-[44px]" onClick={onClose} disabled={busy}>
          Cancel
        </Button>
        <Button type="submit" className="min-h-[44px] !bg-goblin-700 hover:!bg-goblin-600" loading={busy}>
          {claimType === 'reserve' ? 'Reserve' : 'Mark as bought'}
        </Button>
      </div>
    </form>
  );
}
