import React, { useRef, useState } from 'react';
import { Gift } from 'lucide-react';
import { Button, Card, CardContent, Input, Modal } from './ui';
import { changeNativeServer, checkServer, nativeServerOrigin } from '../utils/serverConnection';

export function ServerSetup() {
  const [address, setAddress] = useState('');
  const [checked, setChecked] = useState<Awaited<ReturnType<typeof checkServer>> | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const controller = useRef<AbortController | null>(null);
  const cancelled = useRef(false);
  const verify = async (e: React.FormEvent) => {
    e.preventDefault();
    const ctrl = new AbortController();
    controller.current?.abort();
    controller.current = ctrl;
    cancelled.current = false;
    setChecked(null);
    setError('');
    setBusy(true);
    const timer = window.setTimeout(() => ctrl.abort(), 12000);
    try {
      const result = await checkServer(address, ctrl.signal);
      if (!ctrl.signal.aborted) setChecked(result);
    } catch (err) {
      if (cancelled.current) {
        setError('Server check cancelled.');
      } else if (err instanceof TypeError || ctrl.signal.aborted) {
        setError('Could not securely reach this server. Check the address, network, TLS certificate and server Android access settings.');
      } else {
        setError(err instanceof Error ? err.message : 'Could not connect.');
      }
    } finally {
      window.clearTimeout(timer);
      setBusy(false);
      controller.current = null;
    }
  };
  return (
    <div className="min-h-screen bg-surface flex items-center justify-center px-4 py-8">
      <Card className="w-full max-w-md">
        <CardContent className="space-y-4 p-6">
          <Gift className="w-10 h-10 text-goblin-500" aria-hidden="true" />
          <h1 className="font-display text-3xl text-text-primary">Connect to GiftGoblin</h1>
          <p className="text-text-secondary">Enter the HTTPS address of your own GiftGoblin server. Only connect to a server you trust.</p>
          <form className="space-y-3" onSubmit={verify}>
            <Input label="Server address" type="text" autoComplete="off" autoCapitalize="none" inputMode="url"
              placeholder="https://giftgoblin.example" value={address}
              onChange={e => { setAddress(e.target.value); setChecked(null); setError(''); }} disabled={busy} required />
            <Button type="submit" className="w-full min-h-[44px]" loading={busy}>Check server</Button>
            {busy && <Button type="button" variant="secondary" className="w-full" onClick={() => { cancelled.current = true; controller.current?.abort(); }}>Cancel check</Button>}
          </form>
          {error && <p role="alert" className="text-red-600 text-sm">{error}</p>}
          {checked && (
            <section aria-live="polite" className="space-y-3 rounded-lg border border-border p-3">
              <h2 className="text-lg font-semibold text-text-primary">Server found</h2>
              <p className="break-all text-text-primary">{checked.origin}</p>
              {checked.capabilities.setupRequired ? (
                <p className="text-text-secondary">The administrator needs to complete server setup in a browser before you can sign in here.</p>
              ) : <>
                <p className="text-text-secondary">Sign-in options: {[
                  checked.capabilities.local && 'Email and password',
                  checked.capabilities.oidc && checked.capabilities.provider,
                ].filter(Boolean).join(' or ')}.</p>
                <Button className="w-full min-h-[44px]" type="button" onClick={() => void changeNativeServer(checked.origin)}>Connect to this server</Button>
              </>}
            </section>
          )}
          <p className="text-xs text-text-secondary">Your address is saved only in this app. We do not send it to a central service. A valid HTTPS certificate is required.</p>
        </CardContent>
      </Card>
    </div>
  );
}

export function ChangeServerButton() {
  const [open, setOpen] = useState(false);
  return (
    <>
      <Button type="button" variant="secondary" className="w-full min-h-[44px]" onClick={() => setOpen(true)}>Change server</Button>
      <Modal isOpen={open} onClose={() => setOpen(false)} title="Change GiftGoblin server?">
        <div className="space-y-4">
          <p className="text-text-secondary break-all">Connected to {nativeServerOrigin()}. Changing servers signs you out and clears cached data and saved links in this app only. Nothing is deleted on the server.</p>
          <div className="flex flex-wrap gap-2 justify-end">
            <Button variant="secondary" type="button" onClick={() => setOpen(false)}>Cancel</Button>
            <Button type="button" onClick={() => void changeNativeServer(null)}>Reset connection</Button>
          </div>
        </div>
      </Modal>
    </>
  );
}
