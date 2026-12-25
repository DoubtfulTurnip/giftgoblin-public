import { useId, useState } from 'react';
import { clsx } from 'clsx';
import { AlertTriangle, CheckCircle2, Mail, Settings } from 'lucide-react';
import api from '../../services/api';
import { Button } from '../ui';
import { santaErrorMessage } from '../../utils/santaErrors';
import type { SantaMeDetails } from '../../types/santa';
import { PinSettings } from './PinSettings';
import { ErrorSummary, Field, Section, inputClass, motionSafe, statusOf } from './santaForm';
import type { SummaryEntry } from './santaForm';

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const NAME_MAX = 100;

interface SantaSettingsProps {
  token: string;
  me: SantaMeDetails;
  onChanged: () => void;
}

function SavedNote({ show }: { show: boolean }) {
  return (
    <p role="status" className="flex items-center gap-1.5 text-sm text-goblin-800 dark:text-goblin-300">
      {show && (
        <>
          <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
          Saved
        </>
      )}
    </p>
  );
}

function NameForm({ token, me, onChanged }: SantaSettingsProps) {
  const id = useId();
  const [name, setName] = useState(me.display_name);
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (saving) return;
    const trimmed = name.trim();
    setSaved(false);
    if (!trimmed) return setError('Tell us what to call you.');
    if (trimmed.length > NAME_MAX) return setError(`Please keep your name under ${NAME_MAX} characters.`);
    setSaving(true);
    setError('');
    try {
      await api.santaPatchMe(token, { display_name: trimmed });
      setName(trimmed);
      setSaved(true);
      onChanged();
    } catch (err) {
      setError(santaErrorMessage(err, 'We could not save your name. Please try again.'));
    } finally {
      setSaving(false);
    }
  };

  return (
    <form onSubmit={submit} noValidate aria-busy={saving} className="space-y-3">
      <Field id={id} label="Your name" error={error} announce>
        {(describedBy) => (
          <input
            id={id}
            type="text"
            value={name}
            maxLength={NAME_MAX}
            autoComplete="name"
            onChange={(e) => {
              setName(e.target.value);
              setSaved(false);
            }}
            aria-invalid={error ? true : undefined}
            aria-describedby={describedBy}
            className={clsx(inputClass, error ? 'border-red-500' : 'border-border focus:border-goblin-500')}
          />
        )}
      </Field>
      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" variant="secondary" className={clsx('min-h-[44px]', motionSafe)} loading={saving}>
          Save name
        </Button>
        <SavedNote show={saved} />
      </div>
    </form>
  );
}

function EmailForm({ token, me, onChanged }: SantaSettingsProps) {
  const uid = useId();
  const [email, setEmail] = useState(me.email ?? '');
  const [nudges, setNudges] = useState(me.email_nudges);
  const [errors, setErrors] = useState<{ email?: string; form?: string }>({});
  const [tick, setTick] = useState(0);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const emailId = `${uid}-email`;

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (saving) return;
    const trimmed = email.trim();
    setSaved(false);
    if (trimmed && !EMAIL_RE.test(trimmed)) {
      setErrors({ email: 'That email address does not look right.' });
      setTick((t) => t + 1);
      return;
    }
    setSaving(true);
    setErrors({});
    try {
      if (me.email_locked) {
        await api.santaPatchMe(token, { email_nudges: nudges });
      } else {
        await api.santaPatchMe(token, { email: trimmed || null, email_nudges: trimmed ? nudges : false });
        if (!trimmed) setNudges(false);
      }
      setSaved(true);
      onChanged();
    } catch (err) {
      const status = statusOf(err);
      const message = santaErrorMessage(err, 'We could not save that. Please try again.');
      setErrors(status === 422 && /email/i.test(message) ? { email: message } : { form: message });
      setTick((t) => t + 1);
    } finally {
      setSaving(false);
    }
  };

  const entries: SummaryEntry[] = [];
  if (errors.email) entries.push({ id: emailId, text: errors.email });
  if (errors.form) entries.push({ id: '', text: errors.form });

  return (
    <form onSubmit={submit} noValidate aria-busy={saving} className="space-y-3">
      <ErrorSummary entries={entries} focusTick={tick} />
      {me.email_locked ? (
        <p className="text-sm text-text-secondary">Reminders go to the email on your GiftGoblin account.</p>
      ) : (
      <Field
        id={emailId}
        label="Email (optional)"
        helper="Only used for reminders and so the organiser can reach you. We never email who you got."
        error={errors.email}
      >
        {(describedBy) => (
          <input
            id={emailId}
            type="email"
            inputMode="email"
            autoComplete="email"
            value={email}
            onChange={(e) => {
              setEmail(e.target.value);
              setSaved(false);
            }}
            aria-invalid={errors.email ? true : undefined}
            aria-describedby={describedBy}
            className={clsx(inputClass, errors.email ? 'border-red-500' : 'border-border focus:border-goblin-500')}
          />
        )}
      </Field>
      )}
      <label className="flex min-h-[44px] cursor-pointer items-start gap-3">
        <input
          type="checkbox"
          checked={nudges}
          onChange={(e) => {
            setNudges(e.target.checked);
            setSaved(false);
          }}
          className="mt-1 h-5 w-5 shrink-0 accent-goblin-600 focus-visible:outline focus-visible:outline-2 focus-visible:outline-goblin-500"
        />
        <span>
          <span className="block font-medium text-text-primary">Send me reminders</span>
          <span className="block text-sm text-text-secondary">A gentle nudge if you have not opened your page or bought your gift.</span>
        </span>
      </label>
      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" variant="secondary" className={clsx('min-h-[44px]', motionSafe)} loading={saving}>
          Save email settings
        </Button>
        <SavedNote show={saved} />
      </div>
    </form>
  );
}

function EmailLink({ token, hasEmail }: { token: string; hasEmail: boolean }) {
  const [want, setWant] = useState(false);
  const [sending, setSending] = useState(false);
  const [sent, setSent] = useState(false);
  const [error, setError] = useState('');

  const send = async () => {
    if (sending) return;
    setSending(true);
    setError('');
    try {
      await api.santaEmailLink(token);
      setSent(true);
    } catch (err) {
      const status = statusOf(err);
      setError(
        status === 429
          ? 'You have asked for this a few times. Try again later.'
          : santaErrorMessage(err, status === 503 ? 'Email is not set up on this site.' : 'We could not send that email.')
      );
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="space-y-3">
      <label className="flex min-h-[44px] cursor-pointer items-start gap-3">
        <input
          type="checkbox"
          checked={want}
          onChange={(e) => {
            setWant(e.target.checked);
            setSent(false);
            setError('');
          }}
          className="mt-1 h-5 w-5 shrink-0 accent-goblin-600 focus-visible:outline focus-visible:outline-2 focus-visible:outline-goblin-500"
        />
        <span className="space-y-1">
          <span className="flex items-center gap-1.5 font-medium text-text-primary">
            <Mail className="h-4 w-4" aria-hidden="true" />
            Email me my link
          </span>
          <span className="flex items-start gap-1.5 text-sm font-medium text-amber-900 dark:text-amber-300">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            Only tick this if nobody else reads this inbox.
          </span>
        </span>
      </label>
      {want && (
        <div className="space-y-2">
          {!hasEmail && <p className="text-sm text-text-secondary">Save an email address above first.</p>}
          <Button
            type="button"
            variant="secondary"
            className={clsx('min-h-[44px]', motionSafe)}
            onClick={send}
            loading={sending}
            disabled={!hasEmail || sent}
          >
            {sent ? 'Sent' : 'Send my link'}
          </Button>
        </div>
      )}
      <div className="text-sm">
        <p role="status" className="text-goblin-800 dark:text-goblin-300">
          {sent ? 'We have emailed your link.' : ''}
        </p>
        {error && (
          <p role="alert" className="text-red-700 dark:text-red-400">
            {error}
          </p>
        )}
      </div>
    </div>
  );
}

export function SantaSettings(props: SantaSettingsProps) {
  const { token, me, onChanged } = props;
  return (
    <Section title="Settings" icon={<Settings className="h-5 w-5 text-goblin-600 dark:text-goblin-400" aria-hidden="true" />}>
      <NameForm token={token} me={me} onChanged={onChanged} />
      <hr className="border-border" />
      <EmailForm token={token} me={me} onChanged={onChanged} />
      <hr className="border-border" />
      <PinSettings token={token} hasPin={me.has_pin} onChanged={onChanged} />
      {!me.is_account && (
        <>
          <hr className="border-border" />
          <EmailLink token={token} hasEmail={Boolean(me.email)} />
        </>
      )}
    </Section>
  );
}
