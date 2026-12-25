import { useMemo, useRef, useState } from 'react';
import { clsx } from 'clsx';
import { Plus, X } from 'lucide-react';
import api from '../../../services/api';
import { Button } from '../../ui';
import { Field, inputClass, motionSafe } from '../santaForm';
import { ErrorLine, SectionCard, peopleIn } from './organiserShared';
import { santaErrorMessage } from '../../../utils/santaErrors';
import type { SantaOverview, SantaParticipantSummary } from '../../../types/santa';

interface RulesCardProps {
  groupId: number;
  overview: SantaOverview;
  onChanged: () => void;
}

function friendly(message: string): string {
  if (/at least 3/i.test(message)) return 'Rules need at least 3 people in. Add more people first.';
  return message;
}

const lastWord = (name: string) => {
  const words = name.trim().toLowerCase().split(/\s+/);
  return words.length > 1 ? words[words.length - 1] : '';
};

/** A last name shared by exactly two people who are in is probably a couple. */
function suggestions(people: SantaParticipantSummary[], taken: Set<string>, dismissed: Set<string>) {
  const byName = new Map<string, SantaParticipantSummary[]>();
  people.forEach((p) => {
    const key = lastWord(p.display_name);
    if (key) byName.set(key, [...(byName.get(key) ?? []), p]);
  });
  const out: [SantaParticipantSummary, SantaParticipantSummary][] = [];
  byName.forEach((group) => {
    if (group.length !== 2) return;
    const pair = pairKey(group[0].id, group[1].id);
    if (!taken.has(pair) && !dismissed.has(pair)) out.push([group[0], group[1]]);
  });
  return out.slice(0, 3);
}

const pairKey = (x: number, y: number) => [x, y].sort((m, n) => m - n).join('-');

export function RulesCard({ groupId, overview, onChanged }: RulesCardProps) {
  const { event, exclusions, participants } = overview;
  const inPeople = useMemo(() => peopleIn(participants), [participants]);
  const [dismissed, setDismissed] = useState<Set<string>>(new Set());
  const [a, setA] = useState('');
  const [b, setB] = useState('');
  const [busy, setBusy] = useState(false);
  const [removingId, setRemovingId] = useState<number | null>(null);
  const [error, setError] = useState('');
  const headingRef = useRef<HTMLHeadingElement>(null);
  const tooFew = inPeople.length < 3;

  const taken = useMemo(
    () => new Set(exclusions.map((ex) => pairKey(ex.a.id, ex.b.id))),
    [exclusions]
  );
  const ideas = useMemo(() => suggestions(inPeople, taken, dismissed), [inPeople, taken, dismissed]);

  const addPair = async (idA: number, idB: number) => {
    setBusy(true);
    setError('');
    try {
      await api.addSantaExclusion(groupId, event.id, idA, idB);
      setA('');
      setB('');
      onChanged();
    } catch (err) {
      setError(friendly(santaErrorMessage(err, 'We could not add that rule. Please try again.')));
    } finally {
      setBusy(false);
    }
  };

  const removePair = async (id: number) => {
    setRemovingId(id);
    setError('');
    try {
      await api.removeSantaExclusion(groupId, event.id, id);
      // Move focus before the row disappears so it is never lost.
      headingRef.current?.focus();
      onChanged();
    } catch (err) {
      setError(santaErrorMessage(err, 'We could not remove that rule. Please try again.'));
    } finally {
      setRemovingId(null);
    }
  };

  return (
    <SectionCard ref={headingRef} title="Rules" intro="Use this for couples or people who live together.">
      <ErrorLine message={error} />
      {exclusions.length > 0 ? (
        <ul className="divide-y divide-border rounded-lg border border-border bg-surface-raised">
          {exclusions.map((ex) => (
            <li key={ex.id} className="flex items-center justify-between gap-3 px-4 py-2">
              <span className="min-w-0 break-words text-base text-text-primary">
                {ex.a.display_name} and {ex.b.display_name} will not be matched
              </span>
              <Button
                type="button"
                variant="danger-ghost"
                size="sm"
                className={clsx('min-h-[44px] min-w-[44px] shrink-0 gap-1.5', motionSafe)}
                onClick={() => removePair(ex.id)}
                loading={removingId === ex.id}
              >
                <X className="h-4 w-4" aria-hidden="true" />
                Remove<span className="sr-only"> the rule for {ex.a.display_name} and {ex.b.display_name}</span>
              </Button>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-base text-text-secondary">No rules yet. Everyone can be matched with anyone.</p>
      )}

      {tooFew ? (
        <p className="rounded-lg border border-border bg-surface-overlay/40 p-3 text-sm text-text-secondary">
          Rules need at least 3 people in. Add more people first.
        </p>
      ) : (
        <>
          {ideas.length > 0 && (
            <div className="space-y-2">
              <p className="text-sm font-medium text-text-primary">You share a last name. A couple?</p>
              <ul className="space-y-2">
                {ideas.map(([p, q]) => (
                  <li key={`${p.id}-${q.id}`} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border px-3 py-1">
                    <span className="min-w-0 break-words text-base text-text-primary">
                      {p.display_name} and {q.display_name}
                    </span>
                    <span className="flex shrink-0 gap-1">
                      <Button type="button" variant="secondary" size="sm" className={clsx('min-h-[44px]', motionSafe)} disabled={busy} onClick={() => addPair(p.id, q.id)}>
                        Add<span className="sr-only"> a rule for {p.display_name} and {q.display_name}</span>
                      </Button>
                      <Button type="button" variant="ghost" size="sm" className={clsx('min-h-[44px]', motionSafe)} onClick={() => setDismissed((d) => new Set(d).add(pairKey(p.id, q.id)))}>
                        Dismiss<span className="sr-only"> the suggestion for {p.display_name} and {q.display_name}</span>
                      </Button>
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          )}
          <form
            className="space-y-3"
            onSubmit={(e) => {
              e.preventDefault();
              if (a && b) void addPair(Number(a), Number(b));
            }}
          >
            <p className="text-sm font-medium text-text-primary">Add a rule</p>
            <div className="grid gap-3 sm:grid-cols-2">
              <Field id="rule-a" label="First person">
                {(d) => (
                  <select
                    id="rule-a"
                    value={a}
                    aria-describedby={d}
                    onChange={(e) => {
                      setA(e.target.value);
                      if (e.target.value === b) setB('');
                    }}
                    className={clsx(inputClass, 'border-border')}
                  >
                    <option value="">Choose someone</option>
                    {inPeople.map((p) => (
                      <option key={p.id} value={p.id}>{p.display_name}</option>
                    ))}
                  </select>
                )}
              </Field>
              <Field id="rule-b" label="Second person">
                {(d) => (
                  <select id="rule-b" value={b} aria-describedby={d} onChange={(e) => setB(e.target.value)} className={clsx(inputClass, 'border-border')}>
                    <option value="">Choose someone</option>
                    {inPeople.filter((p) => String(p.id) !== a).map((p) => (
                      <option key={p.id} value={p.id}>{p.display_name}</option>
                    ))}
                  </select>
                )}
              </Field>
            </div>
            <Button type="submit" variant="secondary" className={clsx('min-h-[44px] gap-2', motionSafe)} disabled={!a || !b} loading={busy}>
              <Plus className="h-4 w-4" aria-hidden="true" />
              Add rule
            </Button>
          </form>
        </>
      )}
    </SectionCard>
  );
}
