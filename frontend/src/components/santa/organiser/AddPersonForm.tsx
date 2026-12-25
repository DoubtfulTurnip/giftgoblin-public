import { useState } from 'react';
import type { FormEvent } from 'react';
import { clsx } from 'clsx';
import { UserPlus } from 'lucide-react';
import api from '../../../services/api';
import { Button } from '../../ui';
import { EMAIL_RE, ErrorSummary, Field, inputClass, motionSafe, primaryClass, statusOf } from '../santaForm';
import type { SummaryEntry } from '../santaForm';
import { ErrorLine, inviteUrl } from './organiserShared';
import { santaErrorMessage } from '../../../utils/santaErrors';
import type { OneTimeLink } from './OneTimeLinkModal';

interface AddPersonFormProps {
  groupId: number;
  eventId: number;
  /** Called with the one-time link; the parent shows it in a modal. */
  onAdded: (link: OneTimeLink) => void;
  nameInputRef: React.RefObject<HTMLInputElement>;
}

export function AddPersonForm({ groupId, eventId, onAdded, nameInputRef }: AddPersonFormProps) {
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [errors, setErrors] = useState<{ name?: string; email?: string }>({});
  const [formError, setFormError] = useState('');
  const [tick, setTick] = useState(0);
  const [saving, setSaving] = useState(false);

  const submit = async (ev: FormEvent) => {
    ev.preventDefault();
    const found: { name?: string; email?: string } = {};
    if (!name.trim()) found.name = 'Enter their name.';
    if (email.trim() && !EMAIL_RE.test(email.trim())) found.email = 'That email address does not look right.';
    setErrors(found);
    setFormError('');
    if (Object.keys(found).length > 0) {
      setTick((t) => t + 1);
      return;
    }
    setSaving(true);
    try {
      const added = await api.addSantaParticipant(groupId, eventId, {
        display_name: name.trim(),
        email: email.trim() || null,
      });
      setName('');
      setEmail('');
      onAdded({ name: added.display_name, url: inviteUrl(added.personal_path), kind: 'added' });
    } catch (err) {
      const message = santaErrorMessage(err, 'We could not add them. Please try again.');
      if (statusOf(err) === 409) {
        setErrors({ name: message });
        setTick((t) => t + 1);
      } else {
        setFormError(message);
      }
    } finally {
      setSaving(false);
    }
  };

  const summary: SummaryEntry[] = [];
  if (errors.name) summary.push({ id: 'add-name', text: errors.name });
  if (errors.email) summary.push({ id: 'add-email', text: errors.email });

  return (
    <form onSubmit={submit} noValidate className="space-y-4 rounded-lg border border-border bg-surface-overlay/40 p-4">
      <div>
        <h3 className="font-display text-lg text-text-primary">Add someone yourself</h3>
        <p className="text-sm text-text-secondary">
          Use this for people who are not in the family chat. You will get a personal link to give them.
        </p>
      </div>
      <ErrorSummary entries={summary} focusTick={tick} />
      <ErrorLine message={formError} />
      <Field id="add-name" label="Name" error={errors.name}>
        {(d) => (
          <input
            ref={nameInputRef}
            id="add-name"
            type="text"
            autoComplete="off"
            maxLength={200}
            value={name}
            onChange={(e) => setName(e.target.value)}
            aria-invalid={errors.name ? true : undefined}
            aria-describedby={d}
            className={clsx(inputClass, errors.name ? 'border-red-600' : 'border-border')}
          />
        )}
      </Field>
      <Field
        id="add-email"
        label="Email address (optional)"
        helper="Only used for reminders and so you can reach them. We never email who they got."
        error={errors.email}
      >
        {(d) => (
          <input
            id="add-email"
            type="email"
            autoComplete="off"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            aria-invalid={errors.email ? true : undefined}
            aria-describedby={d}
            className={clsx(inputClass, errors.email ? 'border-red-600' : 'border-border')}
          />
        )}
      </Field>
      <Button type="submit" className={clsx('min-h-[44px] gap-2', primaryClass, motionSafe)} loading={saving}>
        <UserPlus className="h-4 w-4" aria-hidden="true" />
        Add this person
      </Button>
    </form>
  );
}
