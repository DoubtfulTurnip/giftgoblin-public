import { useId, useRef, useState } from 'react';
import type { FormEvent, RefObject } from 'react';
import { Link2, ListChecks, Pencil, UserRound } from 'lucide-react';
import { Button } from '../ui';
import { Field, inputClass } from '../santa/santaForm';
import { NAME_MAX } from '../../utils/guestIdentity';

interface GuestBarProps {
  name: string;
  claimCount: number;
  onSaveName: (name: string) => void;
  onOpenLink: () => void;
  onOpenClaims: () => void;
  linkButtonRef: RefObject<HTMLButtonElement>;
  claimsButtonRef: RefObject<HTMLButtonElement>;
}

const barButton =
  'inline-flex min-h-[44px] items-center gap-2 rounded-lg px-2 text-base text-text-primary hover:bg-surface-overlay ' +
  'focus:outline-none focus-visible:ring-2 focus-visible:ring-goblin-500 motion-reduce:transition-none';

/** The slim bar that stays under the title: who you are, your link, your claims. */
export function GuestBar({
  name,
  claimCount,
  onSaveName,
  onOpenLink,
  onOpenClaims,
  linkButtonRef,
  claimsButtonRef,
}: GuestBarProps) {
  const inputId = useId();
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(name);
  const changeRef = useRef<HTMLButtonElement>(null);

  const stop = () => {
    setEditing(false);
    window.setTimeout(() => changeRef.current?.focus(), 0);
  };

  const submit = (e: FormEvent) => {
    e.preventDefault();
    onSaveName(draft.trim());
    stop();
  };

  return (
    <section
      aria-label="Your details"
      className="sticky top-0 z-30 border-y border-border bg-surface-raised"
    >
      <div className="mx-auto max-w-5xl px-4 py-1.5">
        {editing ? (
          <form onSubmit={submit} className="space-y-3 py-2">
            <Field
              id={inputId}
              label="Your name"
              helper="Claims you have already made keep the name you used then."
            >
              {(describedBy) => (
                <input
                  id={inputId}
                  type="text"
                  autoFocus
                  autoComplete="given-name"
                  maxLength={NAME_MAX}
                  value={draft}
                  aria-describedby={describedBy}
                  onChange={(e) => setDraft(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Escape') {
                      e.stopPropagation();
                      stop();
                    }
                  }}
                  className={`${inputClass} border-border sm:max-w-sm`}
                />
              )}
            </Field>
            <div className="flex gap-2">
              <Button type="submit" className="min-h-[44px] !bg-goblin-700 hover:!bg-goblin-600">
                Save name
              </Button>
              <Button type="button" variant="secondary" className="min-h-[44px]" onClick={stop}>
                Cancel
              </Button>
            </div>
          </form>
        ) : (
          <div className="flex flex-wrap items-center justify-between gap-x-4">
            <div className="flex min-w-0 items-center gap-1">
              <UserRound className="h-4 w-4 shrink-0 text-text-secondary" aria-hidden="true" />
              <p className="min-w-0 truncate pl-1 text-base text-text-primary">
                You are <span className="font-semibold">{name || 'Anonymous'}</span>.
              </p>
              <button
                ref={linkButtonRef}
                type="button"
                className={`${barButton} shrink-0 text-goblin-800 underline dark:text-goblin-300`}
                onClick={onOpenLink}
              >
                <Link2 className="h-4 w-4" aria-hidden="true" />
                Your link
              </button>
            </div>
            <div className="flex items-center gap-1">
              <button
                ref={changeRef}
                type="button"
                className={barButton}
                onClick={() => {
                  setDraft(name);
                  setEditing(true);
                }}
              >
                <Pencil className="h-4 w-4" aria-hidden="true" />
                Change name
              </button>
              <button
                ref={claimsButtonRef}
                type="button"
                className={`${barButton} font-medium`}
                onClick={onOpenClaims}
              >
                <ListChecks className="h-4 w-4" aria-hidden="true" />
                My claims ({claimCount})
              </button>
            </div>
          </div>
        )}
      </div>
    </section>
  );
}
