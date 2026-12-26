import { useState } from 'react';
import type { FormEvent } from 'react';
import { clsx } from 'clsx';
import api from '../../../services/api';
import { Button, Modal } from '../../ui';
import { ErrorSummary, Field, inputClass, motionSafe, primaryClass } from '../santaForm';
import type { SummaryEntry } from '../santaForm';
import { CurrencySelect, ErrorLine } from './organiserShared';
import { ChristmasEndField } from './ChristmasEndField';
import { santaErrorMessage } from '../../../utils/santaErrors';
import type { SantaEventSummary } from '../../../types/santa';

interface EditDetailsModalProps {
  isOpen: boolean;
  groupId: number;
  event: SantaEventSummary;
  onClose: () => void;
  onSaved: () => void;
}

const dateValue = (v: string | null) => (v ? v.slice(0, 10) : '');

export function EditDetailsModal({ isOpen, groupId, event, onClose, onSaved }: EditDetailsModalProps) {
  return (
    <Modal isOpen={isOpen} onClose={onClose} title="Edit details">
      {/* Remounted on every open so the fields start from the saved values. */}
      <EditForm groupId={groupId} event={event} onClose={onClose} onSaved={onSaved} />
    </Modal>
  );
}

function EditForm({ groupId, event, onClose, onSaved }: Omit<EditDetailsModalProps, 'isOpen'>) {
  const [name, setName] = useState(event.name);
  const [budget, setBudget] = useState(event.budget != null ? String(event.budget) : '');
  const [currency, setCurrency] = useState(event.currency || '');
  const [drawDate, setDrawDate] = useState(dateValue(event.draw_date));
  const originalYear = event.auto_end_at ? new Date(event.auto_end_at).getUTCFullYear() : null;
  const [endYear, setEndYear] = useState<number | null>(originalYear);
  const [note, setNote] = useState(event.description || '');
  const [errors, setErrors] = useState<{ name?: string; budget?: string }>({});
  const [formError, setFormError] = useState('');
  const [tick, setTick] = useState(0);
  const [saving, setSaving] = useState(false);

  const submit = async (ev: FormEvent) => {
    ev.preventDefault();
    const next: { name?: string; budget?: string } = {};
    if (!name.trim()) next.name = 'Give the event a name.';
    const budgetNumber = budget.trim() === '' ? null : Number(budget);
    if (budgetNumber != null && (Number.isNaN(budgetNumber) || budgetNumber < 0)) {
      next.budget = 'Enter the budget as a number, for example 20.';
    }
    setErrors(next);
    setFormError('');
    if (Object.keys(next).length > 0) {
      setTick((t) => t + 1);
      return;
    }
    setSaving(true);
    try {
      await api.patchSantaEvent(groupId, event.id, {
        name: name.trim(),
        budget: budgetNumber,
        currency: currency || null,
        draw_date: drawDate || null,
        description: note.trim() || null,
        ...(endYear !== originalYear ? { auto_end_year: endYear } : {}),
      });
      onSaved();
      onClose();
    } catch (err) {
      setFormError(santaErrorMessage(err, 'We could not save your changes. Please try again.'));
    } finally {
      setSaving(false);
    }
  };

  const summary: SummaryEntry[] = [];
  if (errors.name) summary.push({ id: 'edit-name', text: errors.name });
  if (errors.budget) summary.push({ id: 'edit-budget', text: errors.budget });

  return (
    <form onSubmit={submit} noValidate className="space-y-4">
      <ErrorSummary entries={summary} focusTick={tick} />
      <ErrorLine message={formError} />
      <Field id="edit-name" label="Name of the Secret Santa" error={errors.name}>
        {(d) => (
          <input
            id="edit-name"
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
      <div className="grid gap-4 sm:grid-cols-2">
        <Field id="edit-budget" label="Budget per gift (optional)" error={errors.budget}>
          {(d) => (
            <input
              id="edit-budget"
              type="text"
              inputMode="decimal"
              value={budget}
              onChange={(e) => setBudget(e.target.value)}
              aria-invalid={errors.budget ? true : undefined}
              aria-describedby={d}
              className={clsx(inputClass, errors.budget ? 'border-red-600' : 'border-border')}
            />
          )}
        </Field>
        <Field id="edit-currency" label="Currency">
          {(d) => <CurrencySelect id="edit-currency" value={currency} onChange={setCurrency} emptyLabel="Not set" describedBy={d} />}
        </Field>
      </div>
      <Field id="edit-draw" label="Draw date (optional)">
        {(d) => (
          <input id="edit-draw" type="date" value={drawDate} onChange={(e) => setDrawDate(e.target.value)} aria-describedby={d} className={clsx(inputClass, 'border-border')} />
        )}
      </Field>
      <Field id="edit-note" label="Note for everyone (optional)" helper="People see this on the join page and on their own page.">
        {(d) => (
          <textarea
            id="edit-note"
            rows={3}
            maxLength={5000}
            value={note}
            onChange={(e) => setNote(e.target.value)}
            aria-describedby={d}
            className={clsx(inputClass, 'border-border')}
          />
        )}
      </Field>
      <ChristmasEndField year={endYear} onChange={setEndYear} />
      <div className="flex flex-wrap justify-end gap-3 pt-1">
        <Button type="button" variant="secondary" className={clsx('min-h-[44px]', motionSafe)} onClick={onClose} disabled={saving}>
          Cancel
        </Button>
        <Button type="submit" className={clsx('min-h-[44px]', primaryClass, motionSafe)} loading={saving}>
          Save changes
        </Button>
      </div>
    </form>
  );
}
