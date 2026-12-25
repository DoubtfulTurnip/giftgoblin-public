import { useState } from 'react';
import type { FormEvent } from 'react';
import { clsx } from 'clsx';
import api from '../../../services/api';
import { Button, Modal } from '../../ui';
import { EMAIL_RE, ErrorSummary, Field, inputClass, motionSafe, primaryClass, statusOf } from '../santaForm';
import type { SummaryEntry } from '../santaForm';
import { ErrorLine } from './organiserShared';
import { santaErrorMessage } from '../../../utils/santaErrors';
import type { SantaParticipantSummary } from '../../../types/santa';

interface EditPersonModalProps {
  person: SantaParticipantSummary | null;
  groupId: number;
  eventId: number;
  onClose: () => void;
  onSaved: () => void;
}

export function EditPersonModal({ person, groupId, eventId, onClose, onSaved }: EditPersonModalProps) {
  return (
    <Modal isOpen={person !== null} onClose={onClose} title="Change name or email">
      {person && <EditPersonForm key={person.id} person={person} groupId={groupId} eventId={eventId} onClose={onClose} onSaved={onSaved} />}
    </Modal>
  );
}

function EditPersonForm({ person, groupId, eventId, onClose, onSaved }: Omit<EditPersonModalProps, 'person'> & { person: SantaParticipantSummary }) {
  const [name, setName] = useState(person.display_name);
  const [email, setEmail] = useState('');
  const [clearEmail, setClearEmail] = useState(false);
  const [errors, setErrors] = useState<{ name?: string; email?: string }>({});
  const [formError, setFormError] = useState('');
  const [tick, setTick] = useState(0);
  const [saving, setSaving] = useState(false);

  const submit = async (ev: FormEvent) => {
    ev.preventDefault();
    const next: { name?: string; email?: string } = {};
    if (!name.trim()) next.name = 'Enter their name.';
    if (email.trim() && !EMAIL_RE.test(email.trim())) next.email = 'That email address does not look right.';
    setErrors(next);
    setFormError('');
    if (Object.keys(next).length > 0) {
      setTick((t) => t + 1);
      return;
    }
    const body: { display_name: string; email?: string | null } = { display_name: name.trim() };
    if (email.trim()) body.email = email.trim();
    else if (clearEmail) body.email = null;
    setSaving(true);
    try {
      await api.patchSantaParticipant(groupId, eventId, person.id, body);
      onSaved();
      onClose();
    } catch (err) {
      const message = santaErrorMessage(err, 'We could not save that. Please try again.');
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
  if (errors.name) summary.push({ id: 'person-name', text: errors.name });
  if (errors.email) summary.push({ id: 'person-email', text: errors.email });

  return (
    <form onSubmit={submit} noValidate className="space-y-4">
      <ErrorSummary entries={summary} focusTick={tick} />
      <ErrorLine message={formError} />
      <Field id="person-name" label="Name" error={errors.name}>
        {(d) => (
          <input
            id="person-name"
            type="text"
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
        id="person-email"
        label={person.has_email ? 'New email address' : 'Email address (optional)'}
        helper={
          person.has_email
            ? 'Leave empty to keep their saved email. We never email who they got.'
            : person.source === 'member'
              ? 'Leave empty to use the email on their account. We never email who they got.'
              : 'Only used for reminders and so you can reach them. We never email who they got.'
        }
        error={errors.email}
      >
        {(d) => (
          <input
            id="person-email"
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
      {person.has_email && !email.trim() && (
        <label className="flex min-h-[44px] items-center gap-3 text-base text-text-primary">
          <input
            type="checkbox"
            checked={clearEmail}
            onChange={(e) => setClearEmail(e.target.checked)}
            className="h-5 w-5 rounded border-border text-goblin-600 focus-visible:ring-2 focus-visible:ring-goblin-500"
          />
          {person.source === 'member' ? 'Go back to their account email' : 'Remove their saved email address'}
        </label>
      )}
      <div className="flex flex-wrap justify-end gap-3 pt-1">
        <Button type="button" variant="secondary" className={clsx('min-h-[44px]', motionSafe)} onClick={onClose} disabled={saving}>
          Cancel
        </Button>
        <Button type="submit" className={clsx('min-h-[44px]', primaryClass, motionSafe)} loading={saving}>
          Save
        </Button>
      </div>
    </form>
  );
}
