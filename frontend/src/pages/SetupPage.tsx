import React, { useEffect, useState } from 'react';
import { Navigate, useNavigate } from 'react-router-dom';
import { Button, Input, Card, CardContent, Alert } from '../components/ui';
import { useAuth } from '../context/AuthContext';
import api from '../services/api';

export function SetupPage() {
  const [email, setEmail] = useState('');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [fullName, setFullName] = useState('');
  const [error, setError] = useState('');
  const [checking, setChecking] = useState(true);
  const [setupRequired, setSetupRequired] = useState(false);
  const [loading, setLoading] = useState(false);
  const { initializeSetup, isAuthenticated } = useAuth();
  const navigate = useNavigate();

  useEffect(() => {
    const loadStatus = async () => {
      try {
        const status = await api.getSetupStatus();
        setSetupRequired(status.setup_required);
      } catch {
        setError('Unable to determine setup status.');
      } finally {
        setChecking(false);
      }
    };

    loadStatus();
  }, []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');

    if (password !== confirmPassword) {
      setError('Passwords do not match');
      return;
    }

    if (password.length < 8) {
      setError('Password must be at least 8 characters');
      return;
    }

    if (new TextEncoder().encode(password).length > 72) {
      setError('Password must be 72 bytes or fewer');
      return;
    }

    setLoading(true);

    try {
      await initializeSetup(email, username, password, fullName || undefined);
      navigate('/dashboard', { replace: true });
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Initial setup failed. Please try again.');
    } finally {
      setLoading(false);
    }
  };

  if (checking) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-gradient-to-br from-goblin-50 to-goblin-100 dark:from-gray-900 dark:to-gray-800">
        <p className="text-gray-600">Preparing setup...</p>
      </div>
    );
  }

  if (isAuthenticated) {
    return <Navigate to="/dashboard" replace />;
  }

  if (!setupRequired) {
    return <Navigate to="/login" replace />;
  }

  return (
    <div className="min-h-screen bg-gradient-to-br from-goblin-50 to-goblin-100 dark:from-gray-900 dark:to-gray-800 flex items-center justify-center px-4 py-8">
      <div className="max-w-md w-full">
        <div className="text-center mb-8">
          <span className="text-6xl">🎁</span>
          <h1 className="mt-4 text-4xl font-bold text-goblin-700 dark:text-goblin-400">GiftGoblin Setup</h1>
          <p className="mt-2 text-gray-600">Create the first administrator account</p>
        </div>

        <Card>
          <CardContent className="p-6">
            {error && (
              <Alert variant="error" className="mb-4">
                {error}
              </Alert>
            )}

            <Alert variant="success" className="mb-4">
              First-run setup also seeds the default achievements automatically.
            </Alert>

            <form onSubmit={handleSubmit} className="space-y-4">
              <Input label="Email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} required placeholder="you@example.com" />
              <Input label="Username" type="text" value={username} onChange={(e) => setUsername(e.target.value)} required placeholder="admin" />
              <Input label="Full Name (optional)" type="text" value={fullName} onChange={(e) => setFullName(e.target.value)} placeholder="Jane Doe" />
              <Input label="Password" type="password" value={password} onChange={(e) => setPassword(e.target.value)} required placeholder="••••••••" />
              <Input label="Confirm Password" type="password" value={confirmPassword} onChange={(e) => setConfirmPassword(e.target.value)} required placeholder="••••••••" />
              <Button type="submit" className="w-full" loading={loading}>
                Finish Setup
              </Button>
            </form>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
