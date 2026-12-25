import { useEffect, useRef, useState } from 'react';
import type { ReactNode } from 'react';
import { Check, Copy, Share2 } from 'lucide-react';
import { Button, Card, CardContent, primaryStrongClass } from '../ui';

interface PersonalLinkCardProps {
  url: string;
  onSaved: () => void | Promise<void>;
  /** Heading text; null hides it (when a surrounding dialog already has a title). */
  heading?: string | null;
  description?: ReactNode;
  inputLabel?: string;
  shareTitle?: string;
  /** Render without the surrounding card, for use inside a dialog. */
  plain?: boolean;
  /** Called once the link has been copied or shared. */
  onCopied?: () => void;
}

const DEFAULT_DESCRIPTION =
  'This link is your login. There is no password, so anyone who has it can open your page, including who you ' +
  'are buying for. Save it somewhere only you can see, and do not share it.';

export function PersonalLinkCard({
  url,
  onSaved,
  heading = 'Your personal link',
  description = DEFAULT_DESCRIPTION,
  inputLabel = 'Your personal link',
  shareTitle = 'My Secret Santa link',
  plain = false,
  onCopied,
}: PersonalLinkCardProps) {
  const [copied, setCopied] = useState(false);
  const [copyFailed, setCopyFailed] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState('');
  const inputRef = useRef<HTMLInputElement>(null);
  const timer = useRef<number | undefined>(undefined);
  useEffect(() => () => window.clearTimeout(timer.current), []);
  const canShare = typeof navigator !== 'undefined' && typeof navigator.share === 'function';

  const copy = async () => {
    setCopyFailed(false);
    try {
      await navigator.clipboard.writeText(url);
      setCopied(true);
      onCopied?.();
      window.clearTimeout(timer.current);
      timer.current = window.setTimeout(() => setCopied(false), 3000);
    } catch {
      setCopied(false);
      setCopyFailed(true);
      inputRef.current?.select();
      // The link is selected for them to copy by hand, so they have seen it.
      onCopied?.();
    }
  };

  const share = async () => {
    try {
      await navigator.share({ title: shareTitle, url });
      onCopied?.();
    } catch (err) {
      if ((err as { name?: string })?.name !== 'AbortError') {
        setCopyFailed(true);
        inputRef.current?.select();
      }
    }
  };

  const saved = async () => {
    setSaving(true);
    setSaveError('');
    try {
      await onSaved();
    } catch {
      setSaveError('We could not record that. Please try again.');
    } finally {
      setSaving(false);
    }
  };

  const body = (
    <>
      <div className="space-y-1">
        {heading && <h2 className="font-display text-lg text-text-primary">{heading}</h2>}
        <p className="text-sm text-text-secondary">{description}</p>
      </div>
      <input
        ref={inputRef}
        type="text"
        readOnly
        value={url}
        aria-label={inputLabel}
        onFocus={(e) => e.currentTarget.select()}
        className="block w-full min-h-[44px] rounded-lg border border-border bg-surface-overlay px-3 py-2 text-base text-text-primary focus:outline-none focus-visible:ring-2 focus-visible:ring-goblin-500"
      />
      <div className="flex flex-wrap gap-2">
        <Button type="button" variant="secondary" className="min-h-[44px] gap-2" onClick={copy}>
          {copied ? <Check className="h-4 w-4" aria-hidden="true" /> : <Copy className="h-4 w-4" aria-hidden="true" />}
          {copied ? 'Copied' : 'Copy link'}
        </Button>
        {canShare && (
          <Button type="button" variant="secondary" className="min-h-[44px] gap-2" onClick={share}>
            <Share2 className="h-4 w-4" aria-hidden="true" />
            Share
          </Button>
        )}
        <Button type="button" className={`min-h-[44px] ${primaryStrongClass}`} onClick={saved} loading={saving}>
          I've saved it
        </Button>
      </div>
      <div aria-live="polite" className="text-sm">
        {copied && <p className="text-goblin-700 dark:text-goblin-400">Link copied to your clipboard.</p>}
        {copyFailed && (
          <p className="text-red-700 dark:text-red-400">
            We could not copy it. Select the link above and copy it yourself.
          </p>
        )}
        {saveError && <p className="text-red-700 dark:text-red-400">{saveError}</p>}
      </div>
    </>
  );

  if (plain) return <div className="space-y-4">{body}</div>;
  return (
    <Card>
      <CardContent className="space-y-4">{body}</CardContent>
    </Card>
  );
}
