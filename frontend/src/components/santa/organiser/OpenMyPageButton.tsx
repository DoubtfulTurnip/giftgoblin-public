import { useState } from 'react';
import { ExternalLink } from 'lucide-react';
import { clsx } from 'clsx';
import { useNavigate } from 'react-router-dom';
import api from '../../../services/api';
import { useAuth } from '../../../context/AuthContext';
import { Button, ConfirmModal } from '../../ui';
import { motionSafe } from '../santaForm';
import { getPeople, rememberPerson } from '../../../utils/santaPeople';
import { santaErrorMessage } from '../../../utils/santaErrors';

interface OpenMyPageButtonProps {
  groupId: number;
  eventId: number;
  eventName: string;
  variant?: 'primary' | 'secondary';
  className?: string;
}

export function OpenMyPageButton({ groupId, eventId, eventName, variant = 'secondary', className }: OpenMyPageButtonProps) {
  const navigate = useNavigate();
  const { user } = useAuth();
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  // Only a page remembered for THIS signed-in account counts; on a shared device
  // someone else's remembered page must never be opened from here.
  const remembered = () =>
    user ? getPeople().find((p) => p.eventId === eventId && p.userId === user.id) : undefined;

  const start = () => {
    setError('');
    const known = remembered();
    if (known) {
      navigate(`/santa/me/${encodeURIComponent(known.token)}`);
      return;
    }
    setConfirming(true);
  };

  const issue = async () => {
    setBusy(true);
    setError('');
    try {
      const { personal_path } = await api.getMySantaLink(groupId, eventId);
      const token = decodeURIComponent(personal_path.split('/').filter(Boolean).pop() || '');
      if (token) {
        rememberPerson({
          eventId,
          name: user?.full_name || user?.username || 'Me',
          token,
          eventName,
          userId: user?.id,
        });
      }
      setConfirming(false);
      navigate(personal_path);
    } catch (err) {
      setConfirming(false);
      setError(santaErrorMessage(err, 'We could not open your page. Please try again.'));
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <Button
        type="button"
        variant={variant}
        className={clsx('min-h-[44px] gap-2', motionSafe, className)}
        onClick={start}
        loading={busy && !confirming}
      >
        <ExternalLink className="h-4 w-4" aria-hidden="true" />
        Open my page
      </Button>
      {error && (
        <p role="alert" className="basis-full text-sm text-red-700 dark:text-red-400">
          {error}
        </p>
      )}
      <ConfirmModal
        isOpen={confirming}
        onClose={() => setConfirming(false)}
        onConfirm={issue}
        title="Open your page"
        message="Opening your page on a new device replaces the link you saved before. If you saved a link on another phone or computer, it will stop working."
        confirmLabel="Open my page"
        cancelLabel="Not now"
        variant="default"
        loading={busy}
      />
    </>
  );
}
