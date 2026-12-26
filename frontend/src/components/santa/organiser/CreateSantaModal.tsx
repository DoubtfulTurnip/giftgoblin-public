import { useState } from 'react';
import type { FormEvent } from 'react';
import { clsx } from 'clsx';
import { useNavigate } from 'react-router-dom';
import { useQueryClient } from '@tanstack/react-query';
import api from '../../../services/api';
import { useToast } from '../../../context/ToastContext';
import { Button, Modal } from '../../ui';
import { ErrorSummary, Field, inputClass, motionSafe, primaryClass } from '../santaForm';
import type { SummaryEntry } from '../santaForm';
import { CurrencySelect, ErrorLine } from './organiserShared';
import { ChristmasEndField } from './ChristmasEndField';
import { santaErrorMessage } from '../../../utils/santaErrors';

interface CreateSantaModalProps {
  isOpen: boolean;
  groupId: number | null;
  onClose: () => void;
}

export function CreateSantaModal({ isOpen, groupId, onClose }: CreateSantaModalProps) {
  return (
    <Modal isOpen={isOpen} onClose={onClose} title="New Secret Santa">
      {groupId !== null && <CreateForm groupId={groupId} onClose={onClose} />}
    </Modal>
  );
}

function CreateForm({ groupId, onClose }: { groupId: number; onClose: () => void }) {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { addToast } = useToast();
  const [name, setName] = useState('Secret Santa');
  const [budget, setBudget] = useState('');
  const [currency, setCurrency] = useState('');
  const [endYear, setEndYear] = useState<number | null>(null);
  const [note, setNote] = useState('');
  const [errors, setErrors] = useState<{ name?: string; budget?: string }>({});
  const [formError, setFormError] = useState('');
  const [tick, setTick] = useState(0);
  const [saving, setSaving] = useState(false);

  const submit = async (ev: FormEvent) => {
    ev.preventDefault();
    const found: { name?: string; budget?: string } = {};
    if (!name.trim()) found.name = 'Give the event a name.';
    const budgetNumber = budget.trim() === '' ? undefined : Number(budget);
    if (budgetNumber !== undefined && (Number.isNaN(budgetNumber) || budgetNumber < 0)) {
      found.budget = 'Enter the budget as a number, for example 20.';
    }
    setErrors(found);
    setFormError('');
    if (Object.keys(found).length > 0) {
      setTick((t) => t + 1);
      return;
    }
    setSaving(true);
    try {
      const created = await api.createSecretSanta(groupId, name.trim(), budgetNumber, currency || undefined, {
        description: note.trim() || undefined,
        auto_end_year: endYear ?? undefined,
      });
      void queryClient.invalidateQueries({ queryKey: ['secretSantas', groupId] });
      void queryClient.invalidateQueries({ queryKey: ['myEvents'] });
      addToast({ message: 'Secret Santa created. Next, invite your people.' });
      onClose();
      navigate(`/groups/${groupId}/secret-santa/${created.id}`);
    } catch (err) {
      setFormError(santaErrorMessage(err, 'We could not create it. Please try again.'));
      setSaving(false);
    }
  };

  const summary: SummaryEntry[] = [];
  if (errors.name) summary.push({ id: 'new-name', text: errors.name });
  if (errors.budget) summary.push({ id: 'new-budget', text: errors.budget });

  return (
    <form onSubmit={submit} noValidate className="space-y-4">
      <ErrorSummary entries={summary} focusTick={tick} />
      <ErrorLine message={formError} />
      <Field id="new-name" label="Name of the Secret Santa" error={errors.name}>
        {(d) => (
          <input
            id="new-name"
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
        <Field id="new-budget" label="Budget per gift (optional)" error={errors.budget}>
          {(d) => (
            <input
              id="new-budget"
              type="text"
              inputMode="decimal"
              placeholder="20"
              value={budget}
              onChange={(e) => setBudget(e.target.value)}
              aria-invalid={errors.budget ? true : undefined}
              aria-describedby={d}
              className={clsx(inputClass, errors.budget ? 'border-red-600' : 'border-border')}
            />
          )}
        </Field>
        <Field id="new-currency" label="Currency" helper="Leave empty to use your usual currency.">
          {(d) => <CurrencySelect id="new-currency" value={currency} onChange={setCurrency} emptyLabel="Your usual currency" describedBy={d} />}
        </Field>
      </div>
      <Field id="new-note" label="Note for everyone (optional)" helper="People see this when they join, for example where you are meeting.">
        {(d) => (
          <textarea id="new-note" rows={3} maxLength={5000} value={note} onChange={(e) => setNote(e.target.value)} aria-describedby={d} className={clsx(inputClass, 'border-border')} />
        )}
      </Field>
      <ChristmasEndField year={endYear} onChange={setEndYear} />
      <div className="flex flex-wrap justify-end gap-3 pt-1">
        <Button type="button" variant="secondary" className={clsx('min-h-[44px]', motionSafe)} onClick={onClose} disabled={saving}>
          Cancel
        </Button>
        <Button type="submit" className={clsx('min-h-[44px]', primaryClass, motionSafe)} loading={saving}>
          Create
        </Button>
      </div>
    </form>
  );
}
