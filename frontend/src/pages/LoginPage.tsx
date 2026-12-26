import React, { useMemo, useRef, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { Button, Input, Card, CardContent, Alert, LoadingSpinner } from '../components/ui';
import { Gift, ServerCrash } from 'lucide-react';
import api from '../services/api';
import { safeNextPath } from '../utils/redirect';
import { AuthConfig } from '../types';
import { isNativeApp, openAuthUrl } from '../utils/nativeAuth';
import { isBundledAndroid, nativeServerOrigin } from '../utils/serverConnection';
import { ChangeServerButton } from '../components/ServerConnection';
import { beginOAuthLogin, rememberOAuthState } from '../utils/oauthSession';

const requestAuthUrl = async () => {
  const native = isNativeApp();
  const challenge = await beginOAuthLogin(native, nativeServerOrigin());
  const { auth_url } = await api.getOAuthUrl(challenge, native ? 'app' : 'web');
  rememberOAuthState(native, auth_url, nativeServerOrigin());
  return auth_url;
};

export function LoginPage() {
  const [searchParams] = useSearchParams();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [mfaToken, setMfaToken] = useState('');
  const [mfaRequired, setMfaRequired] = useState(false);
  const [mfaChallengeToken, setMfaChallengeToken] = useState<string | null>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [authConfig, setAuthConfig] = useState<AuthConfig | null>(null);
  const [redirecting, setRedirecting] = useState(false);
  const [serverStarting, setServerStarting] = useState(false);
  const retryTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const autoAuthStarted = useRef(false);
  const { login, verifyMfa } = useAuth();
  const navigate = useNavigate();
  const nextPath = useMemo(() => safeNextPath(searchParams.get('next')), [searchParams]);

  React.useEffect(() => {
    const loadAuthConfig = async () => {
      try {
        const config = await api.getAuthConfig();
        setServerStarting(false);
        setAuthConfig(config);
        // Auto-redirect to SSO if local login is disabled and OAuth is available
        if (!isBundledAndroid() && !config.local_login_enabled && config.oauth_login_enabled && config.oauth_configured && !autoAuthStarted.current) {
          autoAuthStarted.current = true;
          setRedirecting(true);
          try {
            localStorage.setItem('post_login_redirect', nextPath);
            await openAuthUrl(await requestAuthUrl());
            if (isNativeApp()) setRedirecting(false);
          } catch {
            setRedirecting(false);
            autoAuthStarted.current = false;
            setError('Failed to initiate SSO login. Use HTTPS and try again.');
          }
        }
      } catch (err: any) {
        // No response = backend unreachable (still starting up)
        if (!err.response) {
          setServerStarting(true);
          retryTimerRef.current = setTimeout(loadAuthConfig, 5000);
        } else {
          setError('Failed to load sign-in options.');
        }
      }
    };

    loadAuthConfig();
    return () => { if (retryTimerRef.current) clearTimeout(retryTimerRef.current); };
  }, [nextPath]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setLoading(true);

    try {
      const result = await login(email, password);
      if (result.mfaRequired) {
        setMfaRequired(true);
        setMfaChallengeToken(result.mfaChallengeToken!);
      } else {
        navigate(nextPath);
      }
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Login failed. Please try again.');
    } finally {
      setLoading(false);
    }
  };

  const handleMfaSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setLoading(true);

    try {
      await verifyMfa(mfaChallengeToken!, mfaToken);
      navigate(nextPath);
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Invalid MFA token.');
    } finally {
      setLoading(false);
    }
  };

  const handleOAuthLogin = async () => {
    try {
      localStorage.setItem('post_login_redirect', nextPath);
      await openAuthUrl(await requestAuthUrl());
    } catch (err) {
      setError('Failed to initiate OAuth login.');
    }
  };

  // Show server-starting splash while backend is unreachable
  if (serverStarting) {
    return (
      <div className="min-h-screen bg-surface flex items-center justify-center px-4">
        <div className="text-center max-w-sm">
          <div className="inline-flex items-center justify-center w-16 h-16 rounded-2xl bg-surface-overlay border border-border mb-6">
            <ServerCrash className="h-8 w-8 text-goblin-500" />
          </div>
          <h2 className="font-display text-2xl font-bold text-text-primary mb-2">Server is starting up</h2>
          <p className="text-sm text-text-secondary mb-6">
            The server is still warming up. This usually takes less than a minute —
            the page will refresh automatically once it's ready.
          </p>
          <LoadingSpinner size="md" />
          {isBundledAndroid() && <div className="mt-5"><ChangeServerButton /></div>}
        </div>
      </div>
    );
  }

  // Show spinner while auto-redirecting to SSO
  if (redirecting) {
    return (
      <div className="min-h-screen bg-surface flex items-center justify-center px-4">
        <div className="text-center">
          <LoadingSpinner size="lg" />
          <p className="mt-4 text-text-secondary">Redirecting to sign in…</p>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-surface flex items-center justify-center px-4">
      <div className="max-w-md w-full">
        <div className="text-center mb-8">
          <Gift className="h-10 w-10 text-goblin-500 mx-auto" />
          <h1 className="mt-3 font-display text-4xl font-bold text-text-primary">GiftGoblin</h1>
          <p className="mt-1.5 text-sm text-text-secondary">Sign in to manage your wishlists</p>
        </div>

        <Card>
          <CardContent className="p-6">
            {error && (
              <Alert variant="error" className="mb-4">
                {error}
              </Alert>
            )}

            {!authConfig && !error && <p role="status" className="text-text-secondary">Loading sign-in options…</p>}
            {!mfaRequired && authConfig?.local_login_enabled === true ? (
              <form onSubmit={handleSubmit} className="space-y-4">
                <Input
                  label="Email"
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  required
                  placeholder="you@example.com"
                />
                <Input
                  label="Password"
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  required
                  placeholder="••••••••"
                />
                <Button type="submit" className="w-full" loading={loading}>
                  Sign In
                </Button>
              </form>
            ) : mfaRequired ? (
              <form onSubmit={handleMfaSubmit} className="space-y-4">
                <p className="text-text-secondary text-sm text-center mb-4">
                  Enter the 6-digit code from your authenticator app
                </p>
                <Input
                  label="MFA Code"
                  type="text"
                  value={mfaToken}
                  onChange={(e) => setMfaToken(e.target.value)}
                  required
                  placeholder="123456"
                  maxLength={6}
                  className="text-center text-2xl tracking-widest"
                />
                <Button type="submit" className="w-full" loading={loading}>
                  Verify
                </Button>
                <button
                  type="button"
                  onClick={() => {
                    setMfaRequired(false);
                    setMfaToken('');
                  }}
                  className="w-full text-sm text-text-muted hover:text-text-primary transition-colors"
                >
                  ← Back to login
                </button>
              </form>
            ) : null}

            {authConfig?.oauth_login_enabled && authConfig.oauth_configured && (isNativeApp() || authConfig?.local_login_enabled !== false) && (
              <div className={authConfig?.local_login_enabled !== false ? 'mt-6' : ''}>
                {authConfig?.local_login_enabled !== false && (
                  <div className="relative">
                    <div className="absolute inset-0 flex items-center">
                      <div className="w-full border-t border-border" />
                    </div>
                    <div className="relative flex justify-center text-sm">
                      <span className="px-3 bg-surface-raised text-text-muted text-xs">Or continue with</span>
                    </div>
                  </div>
                )}

                <Button
                  type="button"
                  variant="secondary"
                  className={authConfig?.local_login_enabled !== false ? 'w-full mt-4' : 'w-full'}
                  onClick={handleOAuthLogin}
                >
                  🔐 Login with {authConfig.oauth_provider_name}
                </Button>
              </div>
            )}

            {isBundledAndroid() && <div className="mt-5 space-y-2"><p className="text-xs text-text-secondary break-all">Server: {nativeServerOrigin()}</p><ChangeServerButton /></div>}
            {authConfig?.allow_public_registration && (
              <p className="mt-6 text-center text-sm text-text-secondary">
                Don't have an account?{' '}
                <Link to="/register" className="font-medium text-goblin-400 hover:text-goblin-300 transition-colors">
                  Create one
                </Link>
              </p>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
