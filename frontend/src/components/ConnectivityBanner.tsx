import React from 'react';
import { WifiOff, RefreshCw } from 'lucide-react';
import api from '../services/api';
import { isDisconnected, useConnectivity } from '../utils/connectivity';

const RETRY_INTERVAL_MS = 20000;

export function ConnectivityBanner() {
  const connectivity = useConnectivity();
  const [checking, setChecking] = React.useState(false);
  const disconnected = isDisconnected(connectivity);

  const retry = React.useCallback(async () => {
    setChecking(true);
    try {
      await api.pingServer();
    } catch {}
    setChecking(false);
  }, []);

  React.useEffect(() => {
    if (!disconnected) return;
    const timer = window.setInterval(() => {
      api.pingServer().catch(() => {});
    }, RETRY_INTERVAL_MS);
    return () => window.clearInterval(timer);
  }, [disconnected]);

  React.useEffect(() => {
    if (connectivity.browserOnline && !connectivity.serverReachable) {
      api.pingServer().catch(() => {});
    }
  }, [connectivity.browserOnline]);

  if (!disconnected) return null;

  const message = connectivity.browserOnline
    ? "Can't reach GiftGoblin right now."
    : "You're offline.";

  return (
    <div
      role="status"
      className="mb-4 flex items-center gap-3 rounded-lg border border-amber-500/30 bg-amber-500/10 px-4 py-3 text-sm text-text-primary"
    >
      <WifiOff className="h-4 w-4 shrink-0 text-amber-500" />
      <span className="flex-1 min-w-0">
        {message} You can still read what you have already opened. Changes can't be saved until the connection is back.
      </span>
      <button
        type="button"
        onClick={retry}
        disabled={checking}
        className="inline-flex shrink-0 items-center gap-1.5 rounded-md border border-amber-500/40 px-2.5 py-1 text-xs font-medium hover:bg-amber-500/10 disabled:opacity-60"
      >
        <RefreshCw className={checking ? 'h-3 w-3 animate-spin' : 'h-3 w-3'} />
        Retry
      </button>
    </div>
  );
}
