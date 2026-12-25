import { useEffect, useState } from 'react';
import type { RefObject } from 'react';
import { Button } from '../ui';
import { PersonalLinkCard } from '../santa/PersonalLinkCard';
import { GuestSheet } from './GuestSheet';

interface LinkSheetProps {
  open: boolean;
  url: string;
  onClose: () => void;
  onSaved: () => Promise<void>;
  returnFocusRef: RefObject<HTMLElement | null>;
}

/** Shows the personal link. It cannot be closed by a stray tap on the background until the link is copied. */
export function LinkSheet({ open, url, onClose, onSaved, returnFocusRef }: LinkSheetProps) {
  const [copied, setCopied] = useState(false);
  useEffect(() => {
    if (open) setCopied(false);
  }, [open]);

  return (
    <GuestSheet
      open={open}
      onClose={onClose}
      title="Save your link"
      locked={!copied}
      hideClose
      returnFocusRef={returnFocusRef}
    >
      <div className="space-y-4">
        <PersonalLinkCard
          plain
          heading={null}
          url={url}
          inputLabel="Your link"
          shareTitle="My wishlist claims"
          description="This link is how you come back to your claims. There is no password, so anyone who has it can change your claims. Save it, or bookmark it, somewhere only you can see."
          onCopied={() => setCopied(true)}
          onSaved={async () => {
            await onSaved();
            onClose();
          }}
        />
        <div className="flex items-center justify-between gap-3 border-t border-border pt-3">
          <p className="text-sm text-text-secondary">You can find this link again at the top of the page.</p>
          <Button type="button" variant="ghost" className="min-h-[44px] shrink-0" onClick={onClose}>
            Not now
          </Button>
        </div>
      </div>
    </GuestSheet>
  );
}
