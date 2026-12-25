import React, { useMemo, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { Button, Input, Card, CardContent, Alert } from '../components/ui';
import { safeNextPath } from '../utils/redirect';

/**
 * Emergency backdoor local login page — always available at /local-login
 * regardless of whether local login is enabled in admin settings.
 */
export function LocalLoginPage() {
  const [searchParams] = useSearchParams();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [mfaToken, setMfaToken] = useState('');
  const [mfaRequired, setMfaRequired] = useState(false);
  const [mfaChallengeToken, setMfaChallengeToken] = useState<string | null>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const { login, verifyMfa } = useAuth();
  const navigate = useNavigate();
  const nextPath = useMemo(() => safeNextPath(searchParams.get('next')), [searchParams]);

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

  return (
    <div className="min-h-screen bg-gradient-to-br from-goblin-50 to-goblin-100 dark:from-gray-900 dark:to-gray-800 flex items-center justify-center px-4">
      <div className="max-w-md w-full">
        <div className="text-center mb-8">
          <span className="text-6xl">🎁</span>
          <h1 className="mt-4 text-4xl font-bold text-goblin-700 dark:text-goblin-400">GiftGoblin</h1>
          <p className="mt-2 text-gray-600 dark:text-gray-400">Local account sign in</p>
        </div>

        <Card>
          <CardContent className="p-6">
            {error && (
              <Alert variant="error" className="mb-4">
                {error}
              </Alert>
            )}

            {!mfaRequired ? (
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
            ) : (
              <form onSubmit={handleMfaSubmit} className="space-y-4">
                <p className="text-gray-600 text-sm text-center mb-4">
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
                  className="w-full text-sm text-gray-600 dark:text-gray-400 hover:text-gray-900 dark:hover:text-gray-100"
                >
                  ← Back to login
                </button>
              </form>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
