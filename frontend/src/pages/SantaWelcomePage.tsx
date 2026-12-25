import { useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { clsx } from 'clsx';
import { ChevronRight, UserRound } from 'lucide-react';
import { Card, CardContent } from '../components/ui';
import { SantaShell } from '../components/santa/SantaShell';
import { motionSafe } from '../components/santa/santaForm';
import { forgetPerson, getPeople } from '../utils/santaPeople';
import { useSantaPageMeta } from '../utils/useSantaPageMeta';
import type { SantaPerson } from '../types/santa';

export function SantaWelcomePage() {
  useSantaPageMeta();
  const [people, setPeople] = useState<SantaPerson[]>(() => getPeople());
  const [note, setNote] = useState('');
  const headingRef = useRef<HTMLHeadingElement>(null);

  const forget = (person: SantaPerson) => {
    forgetPerson(person.token);
    setPeople(getPeople());
    setNote(`${person.name} has been removed from this device.`);
    headingRef.current?.focus();
  };

  return (
    <SantaShell>
      <div className="space-y-1">
        <h1 ref={headingRef} tabIndex={-1} className="font-display text-2xl text-text-primary focus:outline-none">
          Welcome back
        </h1>
        {people.length > 0 && <p className="text-base text-text-secondary">Pick your name to continue.</p>}
      </div>

      <p role="status" className="sr-only">
        {note}
      </p>

      {people.length === 0 ? (
        <Card>
          <CardContent>
            <p className="text-base text-text-secondary">Open the invite link you were sent to join a Secret Santa.</p>
          </CardContent>
        </Card>
      ) : (
        <ul className="space-y-3">
          {people.map((person) => (
            <li key={person.token} className="rounded-xl border border-border bg-surface-raised">
              <Link
                to={`/santa/me/${encodeURIComponent(person.token)}`}
                className={clsx(
                  'flex min-h-[56px] items-center gap-3 rounded-t-xl px-4 py-3',
                  'hover:bg-surface-overlay focus:outline-none focus-visible:ring-2 focus-visible:ring-goblin-500',
                  motionSafe
                )}
              >
                <UserRound className="h-5 w-5 shrink-0 text-goblin-600 dark:text-goblin-400" aria-hidden="true" />
                <span className="min-w-0 flex-1">
                  <span className="block break-words text-lg font-medium text-text-primary">{person.name}</span>
                  <span className="block break-words text-sm text-text-secondary">{person.eventName}</span>
                </span>
                <ChevronRight className="h-5 w-5 shrink-0 text-text-secondary" aria-hidden="true" />
              </Link>
              <div className="border-t border-border px-2">
                <button
                  type="button"
                  onClick={() => forget(person)}
                  className={clsx(
                    'min-h-[44px] rounded-lg px-2 text-sm text-text-secondary underline',
                    'hover:text-text-primary focus:outline-none focus-visible:ring-2 focus-visible:ring-goblin-500',
                    motionSafe
                  )}
                >
                  Not you?
                  <span className="sr-only"> Remove {person.name} from this device</span>
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </SantaShell>
  );
}
