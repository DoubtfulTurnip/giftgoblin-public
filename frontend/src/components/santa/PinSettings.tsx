import { useId, useState } from 'react';
import { clsx } from 'clsx';
import { CheckCircle2 } from 'lucide-react';
import api from '../../services/api';
import { Button } from '../ui';
import { PinField } from './PinField';
import { santaErrorMessage } from '../../utils/santaErrors';
import { ErrorSummary, motionSafe, statusOf } from './santaForm';
import type { SummaryEntry } from './santaForm';

interface PinSettingsProps {
  token: string;
  hasPin: boolean;
  onChanged: () => void;
}

const PIN_RE = /^\d{4}$/;

function pinMessage(err: unknown): string {
  const status = statusOf(err);
  const message = santaErrorMessage(err, 'We could not update your PIN. Please try again.');
  if (status === 403 && /^wrong pin/i.test(message)) return 'Wrong PIN. Check it and try again.';
  return message;
}

function SetPinForm({ token, onChanged }: Omit<PinSettingsProps, 'hasPin'>) {
  const id = useId();
  const [pin, setPin] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (busy) return;
    if (!PIN_RE.test(pin)) return setError('Choose a PIN with exactly 4 digits.');
    setBusy(true);
    setError('');
    try {
      await api.santaSetPin(token, pin);
      setPin('');
      onChanged();
    } catch (err) {
      setError(pinMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <form onSubmit={submit} noValidate aria-busy={busy} className="space-y-3">
      <h3 className="font-medium text-text-primary">PIN</h3>
      <p className="text-sm text-text-secondary">
        A PIN stops someone else seeing who you are buying for if they pick up your phone.
      </p>
      <PinField id={id} label="Choose a 4 digit PIN" value={pin} onChange={setPin} error={error || undefined} />
      <Button type="submit" variant="secondary" className={clsx('min-h-[44px]', motionSafe)} loading={busy}>
        Set PIN
      </Button>
    </form>
  );
}

function ChangePinForm({ token, onChanged }: Omit<PinSettingsProps, 'hasPin'>) {
  const uid = useId();
  const currentId = `${uid}-current`;
  const newId = `${uid}-new`;
  const [current, setCurrent] = useState('');
  const [next, setNext] = useState('');
  const [errors, setErrors] = useState<{ current?: string; next?: string; form?: string }>({});
  const [tick, setTick] = useState(0);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (busy) return;
    setDone(false);
    const found: typeof errors = {};
    if (!PIN_RE.test(current)) found.current = 'Enter your current 4 digit PIN.';
    if (!PIN_RE.test(next)) found.next = 'Choose a new PIN with exactly 4 digits.';
    if (Object.keys(found).length) {
      setErrors(found);
      setTick((t) => t + 1);
      return;
    }
    setBusy(true);
    setErrors({});
    try {
      await api.santaSetPin(token, next, current);
      setCurrent('');
      setNext('');
      setDone(true);
      onChanged();
    } catch (err) {
      const status = statusOf(err);
      const message = pinMessage(err);
      setErrors(status === 403 ? { current: message } : status === 422 ? { next: message } : { form: message });
      if (status === 403) setCurrent('');
      setTick((t) => t + 1);
    } finally {
      setBusy(false);
    }
  };

  const entries: SummaryEntry[] = [];
  if (errors.current) entries.push({ id: currentId, text: errors.current });
  if (errors.next) entries.push({ id: newId, text: errors.next });
  if (errors.form) entries.push({ id: '', text: errors.form });

  return (
    <form onSubmit={submit} noValidate aria-busy={busy} className="space-y-3">
      <h3 className="font-medium text-text-primary">Change PIN</h3>
      <ErrorSummary entries={entries} focusTick={tick} />
      <PinField id={currentId} label="Current PIN" value={current} onChange={setCurrent} error={errors.current} quietError />
      <PinField id={newId} label="New 4 digit PIN" value={next} onChange={setNext} error={errors.next} quietError />
      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" variant="secondary" className={clsx('min-h-[44px]', motionSafe)} loading={busy}>
          Change PIN
        </Button>
        <p role="status" className="flex items-center gap-1.5 text-sm text-goblin-800 dark:text-goblin-300">
          {done && (
            <>
              <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
              PIN changed
            </>
          )}
        </p>
      </div>
    </form>
  );
}

function RemovePinForm({ token, onChanged }: Omit<PinSettingsProps, 'hasPin'>) {
  const id = useId();
  const [pin, setPin] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (busy) return;
    if (!PIN_RE.test(pin)) return setError('Enter your current 4 digit PIN.');
    setBusy(true);
    setError('');
    try {
      await api.santaClearPin(token, pin);
      setPin('');
      onChanged();
    } catch (err) {
      setError(pinMessage(err));
      if (statusOf(err) === 403) setPin('');
    } finally {
      setBusy(false);
    }
  };

  return (
    <form onSubmit={submit} noValidate aria-busy={busy} className="space-y-3">
      <h3 className="font-medium text-text-primary">Remove PIN</h3>
      <PinField id={id} label="Your PIN, to remove it" value={pin} onChange={setPin} error={error || undefined} />
      <Button type="submit" variant="secondary" className={clsx('min-h-[44px]', motionSafe)} loading={busy}>
        Remove PIN
      </Button>
    </form>
  );
}

export function PinSettings({ token, hasPin, onChanged }: PinSettingsProps) {
  const [note, setNote] = useState('');
  const changed = (message: string) => () => {
    setNote(message);
    onChanged();
  };
  return (
    <div className="space-y-5" onSubmit={() => setNote('')}>
      <p role="status" className="text-sm text-goblin-800 dark:text-goblin-300">
        {note}
      </p>
      {hasPin ? (
        <>
          <ChangePinForm token={token} onChanged={changed('')} />
          <RemovePinForm token={token} onChanged={changed('Your PIN has been removed.')} />
        </>
      ) : (
        <SetPinForm token={token} onChanged={changed('Your PIN is set.')} />
      )}
    </div>
  );
}
