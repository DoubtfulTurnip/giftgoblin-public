import type { RefObject } from 'react';
import { Button, Modal } from '../../ui';
import { LinkBox } from './organiserShared';

export interface OneTimeLink {
  name: string;
  url: string;
  kind: 'added' | 'renewed';
}

interface OneTimeLinkModalProps {
  link: OneTimeLink | null;
  onClose: () => void;
  returnFocusRef: RefObject<HTMLElement | null>;
}

export function OneTimeLinkModal({ link, onClose, returnFocusRef }: OneTimeLinkModalProps) {
  return (
    <Modal isOpen={link !== null} onClose={onClose} returnFocusRef={returnFocusRef} title={link?.kind === 'renewed' ? 'New link ready' : 'Person added'}>
      {link && (
        <div className="space-y-4">
          <p className="text-base text-text-primary">
            {link.kind === 'renewed'
              ? `Here is a new personal link for ${link.name}. Their old link has stopped working, so send them this one.`
              : `${link.name} is in. Here is their personal link.`}
          </p>
          <p className="rounded-lg border border-amber-600/50 bg-amber-50 p-3 text-sm text-amber-950 dark:bg-amber-950/40 dark:text-amber-100">
            This link is {link.name}'s login. Anyone who has it can open their page, including who they are buying for,
            so only send it to {link.name}. We will not show it again, but you can make a new one at any time.
          </p>
          <LinkBox url={link.url} label={`Personal link for ${link.name}`} shareTitle="Your Secret Santa link" primaryCopy />
          <div className="flex justify-end">
            <Button type="button" variant="secondary" className="min-h-[44px]" onClick={onClose}>
              Done
            </Button>
          </div>
        </div>
      )}
    </Modal>
  );
}
