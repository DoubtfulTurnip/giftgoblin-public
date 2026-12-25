import { useId, useState } from 'react';
import { clsx } from 'clsx';
import { CheckCircle2, Heart } from 'lucide-react';
import api from '../../services/api';
import { Button } from '../ui';
import { santaErrorMessage } from '../../utils/santaErrors';
import { ErrorSummary, Field, Section, inputClass, motionSafe } from './santaForm';

interface AboutMeCardProps {
  token: string;
  about: { likes: string | null; dislikes: string | null; notes: string | null };
}

export function AboutMeCard({ token, about }: AboutMeCardProps) {
  const uid = useId();
  const [likes, setLikes] = useState(about.likes ?? '');
  const [dislikes, setDislikes] = useState(about.dislikes ?? '');
  const [notes, setNotes] = useState(about.notes ?? '');
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState('');
  const [tick, setTick] = useState(0);

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    if (saving) return;
    setSaving(true);
    setSaved(false);
    setError('');
    try {
      await api.santaPatchMe(token, { about: { likes: likes.trim(), dislikes: dislikes.trim(), notes: notes.trim() } });
      setSaved(true);
    } catch (err) {
      setError(santaErrorMessage(err, 'We could not save that. Please try again.'));
      setTick((t) => t + 1);
    } finally {
      setSaving(false);
    }
  };

  const edited = () => setSaved(false);

  return (
    <Section title="About me" icon={<Heart className="h-5 w-5 text-goblin-600 dark:text-goblin-400" aria-hidden="true" />}>
      <form onSubmit={save} noValidate aria-busy={saving} className="space-y-4">
        <p className="text-sm text-text-secondary">Your Santa sees this.</p>
        <ErrorSummary entries={error ? [{ id: '', text: error }] : []} focusTick={tick} />
        <Field id={`${uid}-likes`} label="Things I like">
          {() => (
            <textarea
              id={`${uid}-likes`}
              rows={3}
              maxLength={500}
              value={likes}
              onChange={(e) => {
                setLikes(e.target.value);
                edited();
              }}
              className={clsx(inputClass, 'border-border focus:border-goblin-500')}
            />
          )}
        </Field>
        <Field id={`${uid}-dislikes`} label="Things I do not like">
          {() => (
            <textarea
              id={`${uid}-dislikes`}
              rows={3}
              maxLength={500}
              value={dislikes}
              onChange={(e) => {
                setDislikes(e.target.value);
                edited();
              }}
              className={clsx(inputClass, 'border-border focus:border-goblin-500')}
            />
          )}
        </Field>
        <Field id={`${uid}-notes`} label="Anything else">
          {() => (
            <textarea
              id={`${uid}-notes`}
              rows={3}
              maxLength={500}
              value={notes}
              onChange={(e) => {
                setNotes(e.target.value);
                edited();
              }}
              className={clsx(inputClass, 'border-border focus:border-goblin-500')}
            />
          )}
        </Field>
        <div className="flex flex-wrap items-center gap-3">
          <Button type="submit" className={clsx('min-h-[44px]', motionSafe)} loading={saving}>
            Save
          </Button>
          <p role="status" className="flex items-center gap-1.5 text-sm text-goblin-800 dark:text-goblin-300">
            {saved && (
              <>
                <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                Saved
              </>
            )}
          </p>
        </div>
      </form>
    </Section>
  );
}
