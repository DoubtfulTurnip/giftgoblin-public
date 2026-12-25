import { useState } from 'react';
import { clsx } from 'clsx';
import { Shuffle } from 'lucide-react';
import api from '../../../services/api';
import { confettiCelebrate } from '../../../utils/confetti';
import { Button, ConfirmModal } from '../../ui';
import { motionSafe, primaryClass } from '../santaForm';
import { ErrorLine, SectionCard, listNames, peopleIn } from './organiserShared';
import { santaErrorMessage } from '../../../utils/santaErrors';
import type { SantaOverview } from '../../../types/santa';

interface DrawCardProps {
  groupId: number;
  overview: SantaOverview;
  next: boolean;
  onDrawn: () => void;
}

export function DrawCard({ groupId, overview, next, onDrawn }: DrawCardProps) {
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const inPeople = peopleIn(overview.participants);
  const unopened = inPeople.filter((p) => !p.opened).map((p) => p.display_name);
  const ready = inPeople.length >= 2;

  const draw = async () => {
    setBusy(true);
    setError('');
    try {
      await api.drawSecretSanta(groupId, overview.event.id);
      confettiCelebrate();
      setConfirming(false);
      onDrawn();
    } catch (err) {
      setConfirming(false);
      setError(santaErrorMessage(err, 'The draw did not work. Please try again.'));
    } finally {
      setBusy(false);
    }
  };

  return (
    <SectionCard
      title="Draw"
      next={next}
      intro="When everyone is in, draw the names. This page never shows who has whom. Each person finds out from their own page."
    >
      <ErrorLine message={error} />
      <Button
        type="button"
        className={clsx('min-h-[44px] gap-2', primaryClass, motionSafe)}
        disabled={!ready}
        onClick={() => {
          setError('');
          setConfirming(true);
        }}
      >
        <Shuffle className="h-4 w-4" aria-hidden="true" />
        Draw names
      </Button>
      {!ready && <p className="text-sm text-text-secondary">You need at least 2 people in before you can draw.</p>}

      <ConfirmModal
        isOpen={confirming}
        onClose={() => setConfirming(false)}
        onConfirm={draw}
        title={`Draw names for ${inPeople.length} people?`}
        message={
          <>
            <p>The draw cannot be undone. Once it is done, nobody else can join and nobody can be removed.</p>
            {unopened.length > 0 && (
              <p>
                {listNames(unopened)} {unopened.length === 1 ? 'has' : 'have'} never opened their page. They will still be
                included. You may want to check they have the right link first.
              </p>
            )}
            <p>Anyone with an email address gets an email telling them the draw is done.</p>
          </>
        }
        confirmLabel="Draw names"
        cancelLabel="Not yet"
        variant="default"
        loading={busy}
      />
    </SectionCard>
  );
}
