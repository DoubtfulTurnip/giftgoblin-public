import { useCallback, useEffect, useRef, useState } from 'react';
import { clsx } from 'clsx';
import { EyeOff, Gift } from 'lucide-react';
import { Button, Card, CardContent } from '../ui';
import { PinField } from './PinField';
import { santaErrorMessage } from '../../utils/santaErrors';
import { confettiPop } from '../../utils/confetti';
import type { SantaReveal } from '../../types/santa';

interface RevealCardProps {
  state: 'hidden' | 'locked';
  onReveal: (pin?: string) => Promise<SantaReveal>;
}

const AUTO_HIDE_MS = 30000;

export function RevealCard({ state, onReveal }: RevealCardProps) {
  const [receiver, setReceiver] = useState<SantaReveal['receiver'] | null>(null);
  const [visible, setVisible] = useState(false);
  const [pin, setPin] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [hiddenNote, setHiddenNote] = useState('');
  const [focusTick, setFocusTick] = useState(0);
  const resultRef = useRef<HTMLDivElement>(null);
  const formRef = useRef<HTMLFormElement>(null);
  const focusButton = () => formRef.current?.querySelector('button')?.focus();
  const pinWrapRef = useRef<HTMLDivElement>(null);
  const mounted = useRef(true);
  const focusAfterHide = useRef(false);
  const focusAfterError = useRef(false);

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  const hide = useCallback(() => {
    setVisible(false);
    setReceiver(null);
    setPin('');
    setHiddenNote('Hidden');
    focusAfterHide.current = true;
  }, []);

  useEffect(() => {
    if (!receiver && focusAfterHide.current) {
      focusAfterHide.current = false;
      focusButton();
    }
  }, [receiver]);

  useEffect(() => {
    if (!focusAfterError.current || loading) return;
    focusAfterError.current = false;
    const input = pinWrapRef.current?.querySelector('input');
    if (input) input.focus();
    else focusButton();
  }, [focusTick, loading]);

  useEffect(() => {
    if (!receiver) return;
    const frame = window.requestAnimationFrame(() => {
      setVisible(true);
      resultRef.current?.focus();
    });
    const timer = window.setTimeout(hide, AUTO_HIDE_MS);
    return () => {
      window.cancelAnimationFrame(frame);
      window.clearTimeout(timer);
    };
  }, [receiver, hide]);

  const show = async (e?: React.FormEvent) => {
    e?.preventDefault();
    setLoading(true);
    setError('');
    setHiddenNote('');
    try {
      const result = await onReveal(state === 'locked' ? pin : undefined);
      if (mounted.current) {
        setReceiver(result.receiver);
        confettiPop();
      }
    } catch (err) {
      if (!mounted.current) return;
      setError(santaErrorMessage(err, 'We could not show your match. Please try again.'));
      if ((err as { response?: { status?: number } })?.response?.status === 403) setPin('');
      focusAfterError.current = true;
      setFocusTick((t) => t + 1);
    } finally {
      if (mounted.current) setLoading(false);
    }
  };

  if (receiver) {
    const details: Array<[string, string | null]> = [
      ['Likes', receiver.likes],
      ['Dislikes', receiver.dislikes],
      ['Notes', receiver.notes],
    ];
    const wishlistLinks =
      receiver.wishlists && receiver.wishlists.length > 0
        ? receiver.wishlists
        : receiver.wishlist_share_path
          ? [{ name: 'Wishlist', path: receiver.wishlist_share_path }]
          : [];
    return (
      <>
      <Card>
        <CardContent className="space-y-4">
          <div
            ref={resultRef}
            tabIndex={-1}
            className={clsx(
              'space-y-3 rounded-lg focus:outline-none',
              'opacity-0 transition-opacity duration-300',
              'motion-safe:translate-y-2 motion-safe:transition-[opacity,transform]',
              visible && 'opacity-100 motion-safe:translate-y-0'
            )}
          >
            <p className="text-sm text-text-secondary">You are buying a gift for</p>
            <h2 className="font-display text-2xl text-text-primary break-words">{receiver.display_name}</h2>
            <dl className="space-y-2 text-base">
              {details.map(([term, value]) =>
                value ? (
                  <div key={term}>
                    <dt className="text-sm font-medium text-text-secondary">{term}</dt>
                    <dd className="whitespace-pre-wrap break-words text-text-primary">{value}</dd>
                  </div>
                ) : null
              )}
            </dl>
            {wishlistLinks.length > 0 && (
              <ul className="space-y-1">
                {wishlistLinks.map((w) => (
                  <li key={w.path}>
                    <a
                      href={w.path}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex min-h-[44px] items-center gap-2 rounded-lg px-1 font-medium text-goblin-700 underline focus:outline-none focus-visible:ring-2 focus-visible:ring-goblin-500 dark:text-goblin-400"
                    >
                      <Gift className="h-4 w-4" aria-hidden="true" />
                      {wishlistLinks.length > 1 ? `View ${w.name}` : 'View their wishlist'}
                      <span className="sr-only"> (opens in a new tab)</span>
                    </a>
                  </li>
                ))}
              </ul>
            )}
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <Button type="button" variant="secondary" className="min-h-[44px] gap-2" onClick={hide}>
              <EyeOff className="h-4 w-4" aria-hidden="true" />
              Hide
            </Button>
            <p className="text-sm text-text-secondary">This hides itself after 30 seconds.</p>
          </div>
        </CardContent>
      </Card>
      </>
    );
  }

  return (
    <>
    <p role="status" className="sr-only">{hiddenNote}</p>
    <Card>
      <CardContent>
        <form ref={formRef} onSubmit={show} className="space-y-4">
          <div className="space-y-1">
            <h2 className="font-display text-lg text-text-primary">Who you are buying for</h2>
            <p className="text-sm text-text-secondary">
              {state === 'locked'
                ? 'Enter your PIN to see your match. Make sure nobody is looking over your shoulder.'
                : 'Make sure nobody is looking over your shoulder, then tap to see your match.'}
            </p>
          </div>
          {state === 'locked' && (
            <div ref={pinWrapRef}>
              <PinField value={pin} onChange={setPin} error={error || undefined} />
            </div>
          )}
          {state !== 'locked' && (
            <div role="alert">{error && <p className="text-sm text-red-700 dark:text-red-400">{error}</p>}</div>
          )}
          <Button
            type="submit"
            className="min-h-[44px] gap-2"
            loading={loading}
            disabled={state === 'locked' && pin.length < 4}
          >
            <Gift className="h-4 w-4" aria-hidden="true" />
            Show my match
          </Button>
        </form>
      </CardContent>
    </Card>
    </>
  );
}
