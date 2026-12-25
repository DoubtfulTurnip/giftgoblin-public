import React, { useCallback, useEffect, useState } from 'react';
import api from '../services/api';
import { WebPushState, disableWebPush, enableWebPush, getCurrentWebPushEndpoint, getWebPushState } from '../utils/webPush';
import { Button, Card, CardContent, CardHeader } from './ui';

type Result = { ok: boolean; detail: string } | null;

export function BrowserPushCard() {
  const [state, setState] = useState<WebPushState | 'loading'>('loading');
  const [busy, setBusy] = useState(false);
  const [testing, setTesting] = useState(false);
  const [result, setResult] = useState<Result>(null);

  const refresh = useCallback(async () => {
    setState(await getWebPushState());
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const handleToggle = async (checked: boolean) => {
    setBusy(true);
    setResult(null);
    try {
      if (checked) {
        setState(await enableWebPush());
      } else {
        await disableWebPush();
        await refresh();
      }
    } catch {
      setResult({ ok: false, detail: 'Could not change this setting. Please try again.' });
      await refresh();
    } finally {
      setBusy(false);
    }
  };

  const handleTest = async () => {
    setTesting(true);
    setResult(null);
    try {
      setResult(await api.sendBrowserTest(await getCurrentWebPushEndpoint()));
    } catch (err: any) {
      setResult({ ok: false, detail: err.response?.data?.detail || 'Could not send the test notification.' });
    } finally {
      setTesting(false);
    }
  };

  return (
    <Card>
      <CardHeader>
        <h2 className="text-lg font-semibold">Browser notifications</h2>
      </CardHeader>
      <CardContent>
        <div className="space-y-4">
          {state === 'unsupported' ? (
            <p className="text-sm text-gray-600 dark:text-gray-300">
              This browser can't receive push notifications. On an iPhone or iPad, add GiftGoblin to your Home Screen first, then open it from there.
            </p>
          ) : (
            <label className="flex items-start gap-3 cursor-pointer">
              <input
                type="checkbox"
                checked={state === 'on'}
                onChange={(e) => handleToggle(e.target.checked)}
                disabled={busy || state === 'loading' || state === 'denied'}
                className="mt-1 h-4 w-4 rounded border-gray-300 text-goblin-600 focus:ring-goblin-500"
              />
              <div>
                <p className="text-sm font-medium text-gray-900 dark:text-gray-100">Show notifications in this browser</p>
                <p className="text-xs text-gray-500 dark:text-gray-400">
                  Get your notifications as pop-ups on this device, even when GiftGoblin is closed. Off by default, and set separately for each browser.
                </p>
                {state === 'denied' && (
                  <p className="mt-1 text-xs text-red-600">
                    Notifications are blocked for this site. Allow them in your browser's site settings, then come back here.
                  </p>
                )}
              </div>
            </label>
          )}
          {state === 'on' && (
            <div className="flex flex-wrap items-center gap-3">
              <Button type="button" variant="secondary" loading={testing} onClick={handleTest}>
                Send test to this browser
              </Button>
            </div>
          )}
          {result && (
            <p className={`text-sm ${result.ok ? 'text-green-600' : 'text-red-600'}`}>
              {result.ok ? '✓' : '✗'} {result.detail}
            </p>
          )}
        </div>
      </CardContent>
    </Card>
  );
}
