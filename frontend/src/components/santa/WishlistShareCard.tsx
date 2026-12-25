import { useEffect, useId, useState } from 'react';
import { CheckCircle2, ListChecks } from 'lucide-react';
import api from '../../services/api';
import { santaErrorMessage } from '../../utils/santaErrors';
import type { Wishlist } from '../../types';
import { Section } from './santaForm';

export function WishlistShareCard({ token, wishlistIds }: { token: string; wishlistIds: number[] }) {
  const id = useId();
  const [lists, setLists] = useState<Wishlist[] | null>(null);
  const [selected, setSelected] = useState<number[]>(wishlistIds);
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState('');
  const key = wishlistIds.join(',');

  useEffect(() => {
    let cancelled = false;
    api
      .getMyWishlists()
      .then((data) => {
        if (!cancelled) setLists(data.filter((l) => l.is_owner !== false));
      })
      .catch(() => {
        if (!cancelled) {
          setLists([]);
          setError('We could not load your wishlists.');
        }
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (!busy) setSelected(wishlistIds);
    // Follow the server value after a refresh, but never while a save is in flight.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);

  const toggle = async (listId: number) => {
    if (busy) return;
    const previous = selected;
    const next = previous.includes(listId) ? previous.filter((x) => x !== listId) : [...previous, listId];
    setSelected(next);
    setBusy(true);
    setSaved(false);
    setError('');
    try {
      await api.santaPatchMe(token, { wishlist_ids: next });
      setSaved(true);
    } catch (err) {
      setSelected(previous);
      setError(santaErrorMessage(err, 'We could not save that. Please try again.'));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Section title="Share wishlists with my Santa" icon={<ListChecks className="h-5 w-5 text-goblin-600 dark:text-goblin-400" aria-hidden="true" />}>
      <fieldset aria-busy={busy} aria-describedby={`${id}-help`} className="space-y-2">
        <legend className="text-sm font-medium text-text-primary">Choose the wishlists they can see</legend>
        <p id={`${id}-help`} className="text-sm text-text-secondary">
          Whoever drew you will be able to see the lists you tick. Untick a list to stop sharing it.
        </p>
        {lists === null && <p className="text-sm text-text-secondary">Loading your wishlists...</p>}
        {lists !== null && lists.length === 0 && !error && (
          <p className="text-sm text-text-secondary">You do not have any wishlists yet.</p>
        )}
        <ul className="space-y-1">
          {(lists ?? []).map((l) => {
            const inputId = `${id}-${l.id}`;
            return (
              <li key={l.id}>
                <label htmlFor={inputId} className="flex min-h-[44px] cursor-pointer items-center gap-3 rounded-lg px-1">
                  <input
                    id={inputId}
                    type="checkbox"
                    checked={selected.includes(l.id)}
                    disabled={busy}
                    onChange={() => toggle(l.id)}
                    className="h-5 w-5 rounded border-border text-goblin-600 focus:ring-2 focus:ring-goblin-500"
                  />
                  <span className="break-words text-base text-text-primary">{l.name}</span>
                </label>
              </li>
            );
          })}
        </ul>
      </fieldset>
      <div className="text-sm">
        <p role="status" className="flex items-center gap-1.5 text-goblin-800 dark:text-goblin-300">
          {saved && (
            <>
              <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
              Saved
            </>
          )}
        </p>
        {error && (
          <p role="alert" className="text-red-700 dark:text-red-400">
            {error}
          </p>
        )}
      </div>
    </Section>
  );
}
