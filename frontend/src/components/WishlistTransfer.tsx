import { useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useQueryClient } from '@tanstack/react-query';
import { Button, Modal } from './ui';
import api from '../services/api';

export function WishlistTransfer({ listId }: { listId?: number }) {
  const picker = useRef<HTMLInputElement>(null);
  const pending = useRef(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [preview, setPreview] = useState<{ name: string; version: number; items: unknown[] } | null>(null);
  const navigate = useNavigate();
  const cache = useQueryClient();

  async function run(action: () => Promise<void>) {
    if (pending.current) return;
    pending.current = true;
    setBusy(true);
    setError('');
    try { await action(); }
    catch (e) { setError(e instanceof Error ? e.message : 'Transfer failed. Please try again.'); }
    finally { pending.current = false; setBusy(false); }
  }

  async function download() {
    const { data } = await api.axios.get('/api/lists/' + listId + '/export');
    const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }));
    const link = document.createElement('a');
    link.href = url;
    link.download = 'giftgoblin-wishlist-' + listId + '.json';
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 30000);
  }

  return <div>
    <Button variant="secondary" disabled={busy} onClick={() => listId ? void run(download) : picker.current?.click()}>
      {listId ? 'Export wishlist' : 'Import wishlist'}
    </Button>
    <input ref={picker} type="file" hidden accept=".json,application/json" onChange={event => {
      const file = event.target.files?.[0];
      event.target.value = '';
      if (file) void run(async () => {
        if (file.size > 8 * 1024 * 1024) throw new Error('Choose a wishlist file smaller than 8 MB.');
        const data = JSON.parse(await file.text());
        if (data?.version !== 1 || typeof data.name !== 'string' || !Array.isArray(data.items))
          throw new Error('Choose a GiftGoblin version 1 wishlist file.');
        setPreview(data);
      });
    }} />
    {error && !preview && <p role="alert">{error}</p>}
    <Modal title="Import wishlist" isOpen={preview !== null} onClose={() => { if (!busy) setPreview(null); }}>
      <p>{preview?.name} · {preview?.items.length} ideas</p>
      <p className="mb-4">This creates a new private wishlist in your account.</p>
      {error && <p role="alert">{error}</p>}
      <Button disabled={busy} onClick={() => void run(async () => {
        const { data } = await api.axios.post('/api/lists/import', preview);
        await cache.invalidateQueries({ queryKey: ['wishlists'] });
        setPreview(null);
        navigate('/wishlists/' + data.id);
      })}>Create private wishlist</Button>
    </Modal>
  </div>;
}
