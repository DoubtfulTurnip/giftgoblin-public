import React, { useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { Card, CardContent, Button, Alert, LoadingSpinner } from '../components/ui';
import { useAuth } from '../context/AuthContext';
import api from '../services/api';
import { confettiCelebrate } from '../utils/confetti';
import { InviteDetails } from '../types';

export function InviteAcceptPage() {
  const { token } = useParams<{ token: string }>();
  const navigate = useNavigate();
  const { isAuthenticated, loading: authLoading } = useAuth();
  const [invite, setInvite] = useState<InviteDetails | null>(null);
  const [loading, setLoading] = useState(true);
  const [accepting, setAccepting] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (authLoading) return;

    if (!isAuthenticated) {
      navigate(`/login?next=${encodeURIComponent(`/invite/${token}`)}`, { replace: true });
      return;
    }

    const fetchInvite = async () => {
      try {
        const data = await api.getInviteDetails(token!);
        setInvite(data);
      } catch (err: any) {
        setError(err.response?.data?.detail || 'Invite could not be loaded.');
      } finally {
        setLoading(false);
      }
    };

    fetchInvite();
  }, [authLoading, isAuthenticated, navigate, token]);

  const handleAccept = async () => {
    setAccepting(true);
    setError('');

    try {
      const result = await api.acceptInvite(token!);
      confettiCelebrate();
      navigate(`/wishlists/${result.wishlist_id}`, { replace: true });
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Invite could not be accepted.');
      setAccepting(false);
    }
  };

  if (authLoading || loading) {
    return (
      <div className="min-h-screen bg-gradient-to-br from-goblin-50 to-goblin-100 dark:from-gray-900 dark:to-gray-800 flex items-center justify-center px-4">
        <LoadingSpinner size="lg" />
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gradient-to-br from-goblin-50 to-goblin-100 dark:from-gray-900 dark:to-gray-800 flex items-center justify-center px-4">
      <div className="max-w-md w-full">
        <Card>
          <CardContent className="p-6 space-y-4">
            <div className="text-center">
              <div className="text-5xl mb-3">🎁</div>
              <h1 className="text-2xl font-semibold text-gray-900">Wishlist Invitation</h1>
            </div>

            {error ? (
              <Alert variant="error">{error}</Alert>
            ) : invite ? (
              <>
                <div className="space-y-2 text-sm text-gray-700">
                  <p><span className="font-medium">Wishlist:</span> {invite.wishlist_name}</p>
                  <p><span className="font-medium">Shared by:</span> {invite.owner}</p>
                  {invite.wishlist_description && (
                    <p><span className="font-medium">Description:</span> {invite.wishlist_description}</p>
                  )}
                  <p><span className="font-medium">Access:</span> {invite.can_edit ? 'View and edit' : 'View only'}</p>
                </div>

                {invite.already_shared ? (
                  <Alert variant="info">This wishlist is already shared with your account.</Alert>
                ) : (
                  <Button onClick={handleAccept} loading={accepting} className="w-full">
                    Accept invitation
                  </Button>
                )}
              </>
            ) : null}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
