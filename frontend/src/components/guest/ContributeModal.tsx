import { useEffect, useId, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import { Button, Modal } from '../ui';
import { Field, inputClass } from '../santa/santaForm';
import { NameAsk, useNameAsk } from './NameAsk';
import type { GuestItem } from './guestTypes';

export interface ContributionInput {
  name: string;
  amount: number;
  message: string;
  anonymous: boolean;
}

interface ContributeModalProps {
  item: GuestItem | null;
  knownName: string | null;
  busy: boolean;
  error: string;
  onConfirm: (input: ContributionInput) => void;
  onClose: () => void;
}

export function ContributeModal({ item, knownName, busy, error, onConfirm, onClose }: ContributeModalProps) {
  return (
    <Modal isOpen={item !== null} onClose={onClose} title="Contribute">
      {item && (
        <ContributeForm
          key={item.id}
          item={item}
          knownName={knownName}
          busy={busy}
          error={error}
          onConfirm={onConfirm}
          onClose={onClose}
        />
      )}
    </Modal>
  );
}

function ContributeForm({ item, knownName, busy, error, onConfirm, onClose }: Omit<ContributeModalProps, 'item'> & { item: GuestItem }) {
  const uid = useId();
  const ask = useNameAsk('');
  const asking = knownName === null;
  const [amount, setAmount] = useState('');
  const [amountError, setAmountError] = useState('');
  const [message, setMessage] = useState('');
  const [anonymous, setAnonymous] = useState(false);
  const formRef = useRef<HTMLFormElement>(null);
  const currency = item.currency || 'USD';

  useEffect(() => {
    const t = window.setTimeout(() => {
      (formRef.current?.querySelector<HTMLElement>('input') ?? formRef.current?.querySelector<HTMLElement>('[data-initial-focus]'))?.focus();
    }, 0);
    return () => window.clearTimeout(t);
  }, []);

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (busy) return;
    const value = parseFloat(amount);
    let ok = true;
    if (Number.isNaN(value) || value <= 0) {
      setAmountError('Enter an amount greater than zero.');
      ok = false;
    }
    const name = asking ? ask.resolve() : knownName;
    if (name === null) ok = false;
    if (!ok || name === null) return;
    onConfirm({ name, amount: value, message: message.trim(), anonymous });
  };

  return (
    <form ref={formRef} onSubmit={submit} className="space-y-4" noValidate>
      <p tabIndex={-1} data-initial-focus className="font-medium text-text-primary focus:outline-none">
        {item.title}
      </p>
      {asking ? (
        <NameAsk ask={ask} inputId={`${uid}-name`} />
      ) : (
        <p className="text-sm text-text-secondary">Contributing as {knownName || 'Anonymous'}.</p>
      )}
      {item.goal_amount ? (
        <div className="space-y-1.5">
          <p className="text-sm font-medium text-text-primary">Quick amounts</p>
          <div className="flex gap-2">
            {[0.1, 0.25, 0.5].map((pct) => {
              const amt = Math.max(1, Math.round((item.goal_amount ?? 0) * pct));
              return (
                <button
                  key={pct}
                  type="button"
                  onClick={() => {
                    setAmount(String(amt));
                    setAmountError('');
                  }}
                  className="min-h-[44px] flex-1 rounded-lg border border-border px-2 text-sm text-text-primary hover:bg-surface-overlay focus:outline-none focus-visible:ring-2 focus-visible:ring-goblin-500 motion-reduce:transition-none"
                >
                  {currency} {amt}
                </button>
              );
            })}
          </div>
        </div>
      ) : null}
      <Field id={`${uid}-amount`} label={`Amount (${currency})`} error={amountError} announce>
        {(describedBy) => (
          <input
            id={`${uid}-amount`}
            type="number"
            inputMode="decimal"
            step="0.01"
            min="0.01"
            value={amount}
            aria-invalid={amountError ? true : undefined}
            aria-describedby={describedBy}
            onChange={(e) => {
              setAmount(e.target.value);
              if (amountError) setAmountError('');
            }}
            placeholder="0.00"
            className={`${inputClass} ${amountError ? 'border-red-600' : 'border-border'}`}
          />
        )}
      </Field>
      <Field id={`${uid}-note`} label="Note (optional)">
        {(describedBy) => (
          <textarea
            id={`${uid}-note`}
            value={message}
            maxLength={200}
            rows={2}
            aria-describedby={describedBy}
            onChange={(e) => setMessage(e.target.value)}
            className={`${inputClass} border-border resize-none`}
          />
        )}
      </Field>
      <label className="flex min-h-[44px] cursor-pointer items-center gap-3 text-base text-text-primary">
        <input
          type="checkbox"
          checked={anonymous}
          onChange={(e) => setAnonymous(e.target.checked)}
          className="h-5 w-5 rounded border-border text-goblin-700 focus:outline-none focus-visible:ring-2 focus-visible:ring-goblin-500"
        />
        Contribute anonymously
      </label>
      {error && (
        <p role="alert" className="text-sm text-red-700 dark:text-red-400">
          {error}
        </p>
      )}
      <div className="flex flex-wrap justify-end gap-2">
        <Button type="button" variant="secondary" className="min-h-[44px]" onClick={onClose} disabled={busy}>
          Cancel
        </Button>
        <Button type="submit" className="min-h-[44px] !bg-goblin-700 hover:!bg-goblin-600" loading={busy}>
          Contribute
        </Button>
      </div>
    </form>
  );
}
