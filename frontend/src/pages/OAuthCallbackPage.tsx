import React, { useEffect, useRef, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { Card, CardContent, Alert, LoadingSpinner } from '../components/ui';
import api from '../services/api';
import { safeNextPath } from '../utils/redirect';
import { useAuth } from '../context/AuthContext';
import { takeOAuthVerifier } from '../utils/oauthSession';
import { nativeServerOrigin } from '../utils/serverConnection';
import { APP_CALLBACK_URL, isAppLoginState, isNativeApp } from '../utils/nativeAuth';

export function OAuthCallbackPage() {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const [error, setError] = useState('');
  const { refreshUser } = useAuth();
  const [appLink, setAppLink] = useState('');
  const started = useRef<string | null>(null);

  useEffect(() => {
    const finishLogin = async () => {
      const code = searchParams.get('code');
      const state = searchParams.get('state');
      if (!code || !state) {
        setError('Missing OAuth authorization code or state.');
        return;
      }

      const attempt = `${code}:${state}`;
      if (started.current === attempt) return;
      started.current = attempt;

      if (!isNativeApp() && isAppLoginState(state)) {
        const link = `${APP_CALLBACK_URL}?code=${encodeURIComponent(code)}&state=${encodeURIComponent(state)}`;
        setAppLink(link);
        window.location.href = link;
        return;
      }

      try {
        const verifier = takeOAuthVerifier(isNativeApp(), state, nativeServerOrigin());
        if (!verifier) {
          setError('This sign-in was not started here or has expired. Return to login and try again.');
          return;
        }
        await api.oauthCallback(code, state, verifier);
        await refreshUser();
        const nextPath = safeNextPath(localStorage.getItem('post_login_redirect'));
        localStorage.removeItem('post_login_redirect');
        navigate(nextPath, { replace: true });
      } catch (err: any) {
        setError(err.response?.data?.detail || 'OAuth sign-in failed.');
      }
    };

    finishLogin();
  }, [navigate, searchParams, refreshUser]);

  return (
    <div className="min-h-screen bg-gradient-to-br from-goblin-50 to-goblin-100 flex items-center justify-center px-4">
      <div className="max-w-md w-full">
        <Card>
          <CardContent className="p-6 text-center space-y-4">
            {appLink ? (
              <>
                <LoadingSpinner size="lg" className="mx-auto" />
                <div>
                  <h1 className="text-xl font-semibold text-gray-900">Returning to GiftGoblin</h1>
                  <p className="text-gray-600 mt-2">If the app does not open on its own, tap the button below.</p>
                </div>
                <a
                  href={appLink}
                  className="inline-block rounded-lg bg-goblin-600 px-4 py-2 text-sm font-medium text-white hover:bg-goblin-700"
                >
                  Open GiftGoblin
                </a>
              </>
            ) : error ? (
              <>
                <Alert variant="error">{error}</Alert>
                <button
                  onClick={() => navigate('/login', { replace: true })}
                  className="text-sm text-goblin-600 hover:text-goblin-700"
                >
                  Return to login
                </button>
              </>
            ) : (
              <>
                <LoadingSpinner size="lg" className="mx-auto" />
                <div>
                  <h1 className="text-xl font-semibold text-gray-900">Finishing sign-in</h1>
                  <p className="text-gray-600 mt-2">We&apos;re completing your single sign-on session.</p>
                </div>
              </>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
