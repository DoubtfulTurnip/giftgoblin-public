import { useId } from 'react';
import { clsx } from 'clsx';

interface PinFieldProps {
  value: string;
  onChange: (value: string) => void;
  error?: string;
  label?: string;
  autoFocus?: boolean;
  id?: string;
  quietError?: boolean;
}

export function PinField({ value, onChange, error, label = 'Your 4 digit PIN', autoFocus, id: idProp, quietError }: PinFieldProps) {
  const generated = useId();
  const id = idProp || generated;
  const errorId = `${id}-error`;
  return (
    <div className="space-y-1.5">
      <label htmlFor={id} className="block text-sm font-medium text-text-primary">
        {label}
      </label>
      <input
        id={id}
        type="password"
        inputMode="numeric"
        pattern="[0-9]*"
        maxLength={4}
        autoComplete="off"
        autoFocus={autoFocus}
        value={value}
        onChange={(e) => onChange(e.target.value.replace(/\D/g, '').slice(0, 4))}
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? errorId : undefined}
        className={clsx(
          'block w-full min-h-[44px] rounded-lg border bg-surface-overlay px-3 py-2',
          'text-base tracking-[0.5em] text-text-primary',
          'focus:outline-none focus-visible:ring-2 focus-visible:ring-goblin-500',
          error ? 'border-red-500' : 'border-border focus:border-goblin-500'
        )}
      />
      {error && (
        <p id={errorId} role={quietError ? undefined : 'alert'} className="text-sm text-red-700 dark:text-red-400">
          {error}
        </p>
      )}
    </div>
  );
}
