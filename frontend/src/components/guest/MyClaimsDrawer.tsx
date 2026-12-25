import { useEffect, useRef } from 'react';
import type { RefObject } from 'react';
import { Gift, Pin, Wallet } from 'lucide-react';
import { Button } from '../ui';
import { formatPrice } from '../../utils/currency';
import { GuestSheet } from './GuestSheet';
import type { ClaimEntry } from './guestTypes';

interface MyClaimsDrawerProps {
  open: boolean;
  entries: ClaimEntry[];
  busyKey: string | null;
  error: string;
  /** True while an undo confirmation sits on top. */
  confirming: boolean;
  onClose: () => void;
  onUndo: (entry: ClaimEntry) => void;
  returnFocusRef: RefObject<HTMLElement | null>;
}

function describe(entry: ClaimEntry): string {
  if (entry.kind === 'contribution') {
    return `Contributed ${formatPrice(entry.amount ?? 0, entry.currency || 'USD')}`;
  }
  const verb = entry.kind === 'reserve' ? 'Reserved' : 'Bought';
  return entry.quantity > 1 ? `${verb}, ${entry.quantity} of them` : verb;
}

function undoLabel(entry: ClaimEntry): string {
  if (entry.kind === 'contribution') return `Undo contribution to ${entry.title}`;
  return entry.kind === 'reserve' ? `Undo reservation of ${entry.title}` : `Undo purchase of ${entry.title}`;
}

export function MyClaimsDrawer({ open, entries, busyKey, error, confirming, onClose, onUndo, returnFocusRef }: MyClaimsDrawerProps) {
  const headingRef = useRef<HTMLHeadingElement>(null);
  const previousCount = useRef(entries.length);

  useEffect(() => {
    // When a row goes away the button that had focus is gone, so bring focus back to the heading.
    if (open && entries.length < previousCount.current) headingRef.current?.focus();
    previousCount.current = entries.length;
  }, [entries.length, open]);

  return (
    <GuestSheet
      open={open}
      onClose={onClose}
      title={`My claims (${entries.length})`}
      suspendKeys={confirming}
      headingRef={headingRef}
      returnFocusRef={returnFocusRef}
    >
      {error && (
        <p role="alert" className="mb-3 text-sm text-red-700 dark:text-red-400">
          {error}
        </p>
      )}
      {entries.length === 0 ? (
        <div className="space-y-1 py-4">
          <p className="text-base text-text-primary">You have not claimed anything yet.</p>
          <p className="text-sm text-text-secondary">Reserve an item, mark one as bought or contribute, and it will show up here.</p>
        </div>
      ) : (
        <ul className="divide-y divide-border">
          {entries.map((entry) => {
            const Icon = entry.kind === 'reserve' ? Pin : entry.kind === 'purchase' ? Gift : Wallet;
            return (
              <li key={entry.key} className="flex items-center gap-3 py-3">
                <Icon className="h-5 w-5 shrink-0 text-goblin-700 dark:text-goblin-400" aria-hidden="true" />
                <div className="min-w-0 flex-1">
                  <p className="break-words font-medium text-text-primary">{entry.title}</p>
                  <p className="text-sm text-text-secondary">{describe(entry)}</p>
                </div>
                <Button
                  type="button"
                  variant="secondary"
                  className="min-h-[44px] shrink-0"
                  aria-label={undoLabel(entry)}
                  loading={busyKey === entry.key}
                  onClick={() => onUndo(entry)}
                >
                  Undo
                </Button>
              </li>
            );
          })}
        </ul>
      )}
    </GuestSheet>
  );
}
