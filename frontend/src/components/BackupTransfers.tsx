import { useRef, useState } from 'react';
import axios from 'axios';
import api from '../services/api';

function errorText(error: unknown, fallback: string) {
  const detail = axios.isAxiosError(error) && error.response?.data?.detail;
  return typeof detail === 'string' ? detail : fallback;
}

const actionStyle = 'rounded border px-3 py-2 text-sm disabled:opacity-50';

export function BackupTransfers({ onChanged }: { onChanged: () => void }) {
  const input = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState('');

  async function importFile() {
    if (!file || busy) return;
    if (file.size > 256 * 1024 * 1024) {
      setStatus('Choose an archive of 256 MiB or less.');
      return;
    }
    setBusy(true);
    setStatus('Checking the database backup…');
    try {
      await api.axios.post('/api/admin/backup/import', file, {
        headers: { 'Content-Type': 'application/gzip' },
        params: { filename: file.name },
        timeout: 0,
      });
      setFile(null);
      if (input.current) input.current.value = '';
      setStatus('Backup imported. You can now stage a restore from the archive list.');
      onChanged();
    } catch (error) {
      setStatus(errorText(error, 'Could not import the database backup.'));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="space-y-4 rounded-lg border p-4" aria-label="Database transfer and scheduled backups">
      <h3 className="font-semibold">Import database backup</h3>
      <p className="text-sm">Choose a GiftGoblin .tar.gz archive from a matching database schema.
        Recovery covers database records. Keep the deployment configuration, secret key and externally
        stored files separately.</p>
      <div className="flex flex-wrap items-center gap-2">
        <input ref={input} aria-label="Database backup file" type="file" accept=".tar.gz,application/gzip"
          disabled={busy} className="max-w-full text-sm"
          onChange={event => setFile(event.target.files?.[0] ?? null)} />
        <button type="button" className={actionStyle} disabled={!file || busy} onClick={importFile}>Import backup file</button>
      </div>
      <h3 className="font-semibold">Scheduled backups</h3>
      <p className="text-sm">The latest 10 scheduled backups are kept automatically and older ones are removed.
        Manual, uploaded and pinned backups are never removed.</p>
      {status && <p role="status" className="text-sm">{status}</p>}
    </section>
  );
}
