import { useState } from 'react';
import { Button } from '../ui';
import { Field, inputClass } from '../santa/santaForm';
import { NAME_MAX } from '../../utils/guestIdentity';

/** State for the one-time "What should we call you?" question. */
export function useNameAsk(initial: string) {
  const [value, setValue] = useState(initial);
  const [skipped, setSkipped] = useState(false);
  const [error, setError] = useState('');

  /** The name to send, or null when the answer is not valid yet (the error is then shown). */
  const resolve = (): string | null => {
    if (skipped) return '';
    const trimmed = value.trim();
    if (!trimmed) {
      setError('Enter a name, or choose "I would rather not say".');
      return null;
    }
    return trimmed;
  };

  return { value, setValue, skipped, setSkipped, error, setError, resolve };
}

export type NameAskState = ReturnType<typeof useNameAsk>;

export function NameAsk({ ask, inputId }: { ask: NameAskState; inputId: string }) {
  if (ask.skipped) {
    return (
      <div className="space-y-2 rounded-lg border border-border bg-surface-raised p-3">
        <p className="text-sm text-text-primary">The others will see you as Anonymous.</p>
        <Button
          type="button"
          variant="ghost"
          className="min-h-[44px] -ml-2 underline"
          onClick={() => ask.setSkipped(false)}
        >
          Add a name instead
        </Button>
      </div>
    );
  }
  return (
    <div className="space-y-1">
      <Field
        id={inputId}
        label="What should we call you?"
        helper="So the others can see who has claimed what."
        error={ask.error}
        announce
      >
        {(describedBy) => (
          <input
            id={inputId}
            type="text"
            autoComplete="given-name"
            maxLength={NAME_MAX}
            value={ask.value}
            aria-invalid={ask.error ? true : undefined}
            aria-describedby={describedBy}
            onChange={(e) => {
              ask.setValue(e.target.value);
              if (ask.error) ask.setError('');
            }}
            className={`${inputClass} ${ask.error ? 'border-red-600' : 'border-border'}`}
          />
        )}
      </Field>
      <Button
        type="button"
        variant="ghost"
        className="min-h-[44px] -ml-2 underline"
        onClick={() => {
          ask.setError('');
          ask.setSkipped(true);
        }}
      >
        I would rather not say
      </Button>
    </div>
  );
}
