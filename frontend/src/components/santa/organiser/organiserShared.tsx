import { publicOrigin } from '../../../utils/serverConnection';
import { createContext, forwardRef, useCallback, useContext, useEffect, useRef, useState } from 'react';
import type { ReactNode, RefObject } from 'react';
import { Check, Copy, Share2 } from 'lucide-react';
import { clsx } from 'clsx';
import { Button, Card, CardContent } from '../../ui';
import { formatLongDate, inputClass, motionSafe, primaryClass } from '../santaForm';
import { formatPrice } from '../../../utils/currency';
import type { SantaEventSummary, SantaParticipantSummary } from '../../../types/santa';

const TOP_CURRENCIES = ['GBP', 'USD', 'EUR', 'NZD', 'AUD', 'CAD', 'JPY', 'CHF', 'SGD', 'HKD'];
const OTHER_CURRENCIES = [
  'AED','AFN','ALL','AMD','ANG','AOA','ARS','AWG','AZN','BAM','BBD','BDT','BGN','BHD',
  'BMD','BND','BOB','BRL','BSD','BTN','BWP','BYN','BZD','CDF','CLP','CNY','COP','CRC',
  'CUP','CVE','CZK','DJF','DKK','DOP','DZD','EGP','ERN','ETB','FJD','FKP','GEL','GHS',
  'GIP','GMD','GNF','GTQ','GYD','HNL','HRK','HTG','HUF','IDR','ILS','INR','IQD','IRR',
  'ISK','JMD','JOD','KES','KGS','KHR','KMF','KPW','KRW','KWD','KYD','KZT','LAK','LBP',
  'LKR','LRD','LSL','LYD','MAD','MDL','MGA','MKD','MMK','MNT','MOP','MRU','MUR','MVR',
  'MWK','MXN','MYR','MZN','NAD','NGN','NIO','NOK','NPR','OMR','PAB','PEN','PGK','PHP',
  'PKR','PLN','PYG','QAR','RON','RSD','RUB','RWF','SAR','SBD','SCR','SDG','SEK','SHP',
  'SLL','SOS','SRD','STN','SYP','SZL','THB','TJS','TMT','TND','TOP','TRY','TTD','TWD',
  'TZS','UAH','UGX','UYU','UZS','VES','VND','VUV','WST','XAF','XCD','XOF','XPF','YER',
  'ZAR','ZMW','ZWL',
].filter((c) => !TOP_CURRENCIES.includes(c));

interface CurrencySelectProps {
  id: string;
  value: string;
  onChange: (value: string) => void;
  emptyLabel: string;
  describedBy?: string;
}

export function CurrencySelect({ id, value, onChange, emptyLabel, describedBy }: CurrencySelectProps) {
  return (
    <select
      id={id}
      value={value}
      onChange={(e) => onChange(e.target.value)}
      aria-describedby={describedBy}
      className={clsx(inputClass, 'border-border')}
    >
      <option value="">{emptyLabel}</option>
      <optgroup label="Common">
        {TOP_CURRENCIES.map((c) => (
          <option key={c} value={c}>{c}</option>
        ))}
      </optgroup>
      <optgroup label="All currencies">
        {OTHER_CURRENCIES.map((c) => (
          <option key={c} value={c}>{c}</option>
        ))}
      </optgroup>
    </select>
  );
}

export function plural(n: number, one: string, many: string): string {
  return `${n} ${n === 1 ? one : many}`;
}

export function listNames(names: string[]): string {
  if (names.length <= 1) return names.join('');
  return `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}`;
}

export function sourceLabel(source: string): string {
  if (source === 'member') return 'Account';
  if (source === 'guest') return 'Guest';
  return 'Added by you';
}

export function inviteUrl(joinPath: string): string {
  return `${publicOrigin()}${joinPath}`;
}

export function budgetText(event: Pick<SantaEventSummary, 'budget' | 'currency'>): string | null {
  return event.budget != null ? formatPrice(event.budget, event.currency || 'GBP') : null;
}

export function dateText(value: string | null): string | null {
  return formatLongDate(value);
}

export const STATUS_WORDS = { pending: 'Draft', drawn: 'Drawn', complete: 'Complete', ended: 'Ended' } as const;

export const STATUS_STYLE: Record<SantaEventSummary['status'], string> = {
  pending: 'border-border bg-surface-overlay text-text-primary',
  drawn: 'border-blue-300 bg-blue-100 text-blue-900 dark:border-blue-800/50 dark:bg-blue-950/50 dark:text-blue-200',
  ended: 'border-border bg-surface-overlay text-text-secondary',
  complete: 'border-goblin-200 bg-goblin-100 text-goblin-800 dark:border-goblin-800/40 dark:bg-goblin-950/60 dark:text-goblin-300',
};

export function peopleIn(participants: SantaParticipantSummary[]): SantaParticipantSummary[] {
  return participants.filter((p) => p.status === 'in');
}

/** The page renders one polite status region; messages go through this. */
export const AnnounceContext = createContext<(message: string) => void>(() => {});
export const useAnnounce = () => useContext(AnnounceContext);

export function useAnnouncer() {
  const [message, setMessage] = useState('');
  const announce = useCallback((next: string) => {
    // Clear first so repeating the same message is announced again.
    setMessage('');
    window.setTimeout(() => setMessage(next), 50);
  }, []);
  return { message, announce };
}

export function useCopy(text: string, fieldRef?: RefObject<HTMLInputElement | HTMLTextAreaElement | null>) {
  const [copied, setCopied] = useState(false);
  const [failed, setFailed] = useState(false);
  const timer = useRef<number | undefined>(undefined);
  const announce = useAnnounce();
  useEffect(() => () => window.clearTimeout(timer.current), []);
  const copy = async () => {
    setFailed(false);
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      announce('Copied to your clipboard.');
      window.clearTimeout(timer.current);
      timer.current = window.setTimeout(() => setCopied(false), 3000);
    } catch {
      setCopied(false);
      setFailed(true);
      fieldRef?.current?.select();
    }
  };
  return { copied, failed, copy };
}

interface CopyButtonProps {
  text: string;
  label: string;
  fieldRef?: RefObject<HTMLInputElement | HTMLTextAreaElement | null>;
  primary?: boolean;
}

export function CopyButton({ text, label, fieldRef, primary = false }: CopyButtonProps) {
  const { copied, failed, copy } = useCopy(text, fieldRef);
  return (
    <>
      <Button
        type="button"
        variant={primary ? 'primary' : 'secondary'}
        className={clsx('min-h-[44px] gap-2', primary && primaryClass, motionSafe)}
        onClick={copy}
      >
        {copied ? <Check className="h-4 w-4" aria-hidden="true" /> : <Copy className="h-4 w-4" aria-hidden="true" />}
        {copied ? 'Copied' : label}
      </Button>
      {failed && (
        <p role="alert" className="basis-full text-sm text-red-700 dark:text-red-400">
          We could not copy it. Select the text and copy it yourself.
        </p>
      )}
    </>
  );
}

interface LinkBoxProps {
  url: string;
  label: string;
  shareTitle: string;
  primaryCopy?: boolean;
}

export function LinkBox({ url, label, shareTitle, primaryCopy = false }: LinkBoxProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const canShare = typeof navigator !== 'undefined' && typeof navigator.share === 'function';
  const [shareFailed, setShareFailed] = useState(false);
  const share = async () => {
    setShareFailed(false);
    try {
      await navigator.share({ title: shareTitle, url });
    } catch (err) {
      if ((err as { name?: string })?.name !== 'AbortError') {
        setShareFailed(true);
        inputRef.current?.select();
      }
    }
  };
  return (
    <div className="space-y-3">
      <input
        ref={inputRef}
        type="text"
        readOnly
        value={url}
        aria-label={label}
        onFocus={(e) => e.currentTarget.select()}
        className="block w-full min-h-[44px] rounded-lg border border-border bg-surface-overlay px-3 py-2 text-base text-text-primary focus:outline-none focus-visible:ring-2 focus-visible:ring-goblin-500"
      />
      <div className="flex flex-wrap gap-2">
        <CopyButton text={url} label="Copy link" fieldRef={inputRef} primary={primaryCopy} />
        {canShare && (
          <Button type="button" variant="secondary" className={clsx('min-h-[44px] gap-2', motionSafe)} onClick={share}>
            <Share2 className="h-4 w-4" aria-hidden="true" />
            Share
          </Button>
        )}
      </div>
      {shareFailed && (
        <p role="alert" className="text-sm text-red-700 dark:text-red-400">
          We could not open sharing. Select the link and copy it yourself.
        </p>
      )}
    </div>
  );
}

interface SectionCardProps {
  title: string;
  children: ReactNode;
  next?: boolean;
  intro?: string;
}

export const SectionCard = forwardRef<HTMLHeadingElement, SectionCardProps>(function SectionCard(
  { title, children, next = false, intro },
  ref
) {
  return (
    <Card className={clsx(next && 'ring-2 ring-goblin-500/60')}>
      <CardContent className="space-y-4">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2
              ref={ref}
              tabIndex={-1}
              className="font-display text-xl text-text-primary focus:outline-none focus-visible:ring-2 focus-visible:ring-goblin-500 rounded"
            >
              {title}
            </h2>
            {next && (
              <span className="rounded-full bg-gift-300 px-2.5 py-1 text-sm font-semibold text-neutral-900">
                Next step
              </span>
            )}
          </div>
          {intro && <p className="text-base text-text-secondary">{intro}</p>}
        </div>
        {children}
      </CardContent>
    </Card>
  );
});

export function ErrorLine({ message }: { message: string }) {
  if (!message) return null;
  return (
    <p role="alert" className="rounded-lg border border-red-600/50 bg-red-50 p-3 text-sm text-red-900 dark:bg-red-950/40 dark:text-red-200">
      {message}
    </p>
  );
}
