import { useEffect, useState, type FormEvent } from 'react';
import { clsx } from 'clsx';
import { Button, Input, Modal } from './ui';
import api from '../services/api';
import { confettiPop } from '../utils/confetti';

interface MarkBoughtItem {
  id: number;
  title: string;
  marked_bought?: boolean;
  bought_by_me?: boolean;
  bought_by_name?: string | null;
  bought_by_email?: string | null;
}

interface MarkBoughtModalProps {
  item: MarkBoughtItem | null;
  onClose: () => void;
  onSaved: (message: string, newAchievements?: any[]) => void;
}

const EMAIL_PATTERN = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

export function MarkBoughtModal({ item, onClose, onSaved }: MarkBoughtModalProps) {
  const [bySelf, setBySelf] = useState(false);
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (item) {
      setBySelf(Boolean(item.bought_by_me));
      setName(item.bought_by_me ? '' : item.bought_by_name || '');
      setEmail(item.bought_by_me ? '' : item.bought_by_email || '');
      setError('');
      setSaving(false);
    }
  }, [item]);

  if (!item) return null;

  const save = async (e: FormEvent) => {
    e.preventDefault();
    const trimmedName = name.trim();
    const trimmedEmail = email.trim();
    if (!bySelf) {
      if (!trimmedName) {
        setError('Please enter who bought it.');
        return;
      }
      if (trimmedEmail && !EMAIL_PATTERN.test(trimmedEmail)) {
        setError("That email address doesn't look right.");
        return;
      }
    }
    setSaving(true);
    setError('');
    try {
      const result = await api.markItemBought(item.id, { name: trimmedName, email: trimmedEmail, bySelf });
      if (!item.marked_bought) confettiPop();
      onSaved(item.marked_bought ? 'Buyer details updated' : 'Marked as bought', result?.new_achievements);
    } catch (err: any) {
      const detail = err?.response?.data?.detail;
      setError(typeof detail === 'string' ? detail : 'Could not save. Please try again.');
      setSaving(false);
    }
  };

  const undo = async () => {
    setSaving(true);
    setError('');
    try {
      await api.unmarkItemBought(item.id);
      onSaved('No longer marked as bought');
    } catch (err: any) {
      const detail = err?.response?.data?.detail;
      setError(typeof detail === 'string' ? detail : 'Could not undo. Please try again.');
      setSaving(false);
    }
  };

  const choice = (selected: boolean) =>
    clsx(
      'flex-1 rounded-lg border px-3 py-2 text-sm font-medium transition-colors',
      selected
        ? 'border-goblin-600 bg-goblin-50 text-goblin-800 dark:bg-goblin-900/40 dark:text-goblin-300'
        : 'border-border bg-surface-overlay text-text-secondary hover:text-text-primary',
    );

  return (
    <Modal isOpen onClose={onClose} title={item.marked_bought ? 'Bought by' : 'Mark as bought'}>
      <form onSubmit={save} className="space-y-4" noValidate>
        <p className="text-sm text-text-secondary">
          {item.marked_bought
            ? <>Update who bought <strong>{item.title}</strong>.</>
            : <>Record who bought <strong>{item.title}</strong> so you can look it up later. Other people on the list will just see it as bought.</>}
        </p>
        <div role="radiogroup" aria-label="Who bought it" className="flex gap-2">
          <button type="button" role="radio" aria-checked={bySelf} className={choice(bySelf)} onClick={() => setBySelf(true)}>
            🙋 I bought it myself
          </button>
          <button type="button" role="radio" aria-checked={!bySelf} className={choice(!bySelf)} onClick={() => setBySelf(false)}>
            🎁 Someone else did
          </button>
        </div>
        {bySelf ? (
          <p className="text-sm text-text-secondary">We&apos;ll record it as bought by you.</p>
        ) : (
          <>
            <Input
              label="Bought by"
              value={name}
              onChange={e => setName(e.target.value)}
              maxLength={100}
              placeholder="e.g. Aunt May"
              autoComplete="off"
              required
              autoFocus
            />
            <Input
              label="Their email (optional)"
              type="email"
              value={email}
              onChange={e => setEmail(e.target.value)}
              maxLength={254}
              placeholder="e.g. may@example.com"
              autoComplete="off"
            />
          </>
        )}
        {error && <p role="alert" className="text-sm text-red-600 dark:text-red-400">{error}</p>}
        <div className="flex flex-wrap items-center justify-between gap-2 pt-2">
          <div>
            {item.marked_bought && (
              <Button type="button" variant="danger-ghost" onClick={undo} disabled={saving}>
                Not bought after all
              </Button>
            )}
          </div>
          <div className="flex gap-2">
            <Button type="button" variant="secondary" onClick={onClose} disabled={saving}>Cancel</Button>
            <Button type="submit" loading={saving}>{item.marked_bought ? 'Save' : '🎁 Mark as bought'}</Button>
          </div>
        </div>
      </form>
    </Modal>
  );
}
