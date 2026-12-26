import { useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { Button, Modal } from '../../ui';
import { useToast } from '../../../context/ToastContext';
import api from '../../../services/api';
import { santaErrorMessage } from '../../../utils/santaErrors';

export function EndEventButton({ groupId, eventId, eventName }: { groupId: number; eventId: number; eventName: string }) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const query = useQueryClient();
  const { addToast } = useToast();
  const end = async () => {
    setBusy(true);
    setError('');
    try {
      await api.endSecretSantaEvent(groupId, eventId);
      await Promise.all([
        query.invalidateQueries({ queryKey: ['santaOverview', groupId, eventId] }),
        query.invalidateQueries({ queryKey: ['secretSantas', groupId] }),
        query.invalidateQueries({ queryKey: ['myEvents'] }),
      ]);
      setOpen(false);
      addToast({ message: 'Secret Santa ended. Your event history is kept.' });
    } catch (err) {
      setError(santaErrorMessage(err, 'Could not end this event. Please try again.'));
    } finally {
      setBusy(false);
    }
  };
  return (
    <>
      <Button type="button" variant="secondary" className="min-h-[44px]" onClick={() => setOpen(true)}>End event</Button>
      <Modal isOpen={open} onClose={() => { if (!busy) setOpen(false); }} title="End this Secret Santa?">
        <div className="space-y-4">
          <p className="text-text-secondary">{eventName} will be marked as ended. Joining, gift links, reveals and reminders close, but event history is kept. This cannot be undone.</p>
          {error && <p role="alert" className="text-red-600">{error}</p>}
          <div className="flex flex-wrap justify-end gap-3">
            <Button type="button" variant="secondary" disabled={busy} onClick={() => setOpen(false)}>Keep event open</Button>
            <Button type="button" loading={busy} onClick={end}>End Secret Santa</Button>
          </div>
        </div>
      </Modal>
    </>
  );
}
