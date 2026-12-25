import React, { useState } from 'react';
import api from '../services/api';
import { PhoneStatus, getPhoneStatus, registerPhone } from '../utils/pushNotifications';
import { Button, Card, CardContent, CardHeader } from './ui';

type Result = { ok: boolean; detail: string } | null;

export function PhonePushCard() {
  const [phone, setPhone] = useState<PhoneStatus | null>(getPhoneStatus());
  const [registering, setRegistering] = useState(false);
  const [testing, setTesting] = useState(false);
  const [result, setResult] = useState<Result>(null);

  const handleRetry = async () => {
    setRegistering(true);
    setResult(null);
    setPhone(await registerPhone());
    setRegistering(false);
  };

  const handleTest = async () => {
    setTesting(true);
    setResult(null);
    try {
      const response = await api.sendPhoneTest();
      setResult(
        response.ok
          ? { ...response, detail: `${response.detail}. It shows as a pop-up and stays in your notification drawer, whether the app is open or closed.` }
          : response
      );
    } catch (err: any) {
      setResult({ ok: false, detail: err.response?.data?.detail || 'Could not send the test notification.' });
    } finally {
      setTesting(false);
    }
  };

  return (
    <Card>
      <CardHeader>
        <h2 className="text-lg font-semibold">Phone notifications</h2>
      </CardHeader>
      <CardContent>
        <div className="space-y-4">
          <p className="text-sm text-gray-600 dark:text-gray-300">
            This app sends your notifications to your phone. Allow notifications for GiftGoblin in your phone's settings if you don't see them.
          </p>
          {phone && (
            <p className={`text-sm ${phone.ok ? 'text-green-600' : 'text-red-600'}`}>
              {phone.ok ? '✓' : '✗'} {phone.detail}
            </p>
          )}
          <div className="flex flex-wrap items-center gap-3">
            {!phone?.ok && (
              <Button type="button" variant="secondary" loading={registering} onClick={handleRetry}>
                Try again
              </Button>
            )}
            <Button type="button" variant="secondary" loading={testing} onClick={handleTest}>
              Send test to this phone
            </Button>
          </div>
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
