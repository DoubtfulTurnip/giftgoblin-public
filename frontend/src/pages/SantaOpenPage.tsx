import { useEffect } from 'react';
import { Link, Navigate, useNavigate, useParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import api from '../services/api';
import { Layout, PageHeader } from '../components/Layout';
import { Card, CardContent, LoadingSpinner } from '../components/ui';
import { OpenMyPageButton } from '../components/santa/organiser/OpenMyPageButton';
import { useAuth } from '../context/AuthContext';
import { getPeople } from '../utils/santaPeople';
import { santaErrorMessage } from '../utils/santaErrors';

export function SantaOpenPage() {
  const params = useParams<{ groupId: string; eventId: string }>();
  const groupId = Number(params.groupId);
  const eventId = Number(params.eventId);
  const valid = Number.isInteger(groupId) && Number.isInteger(eventId) && groupId > 0 && eventId > 0;
  const navigate = useNavigate();
  const { user } = useAuth();

  const events = useQuery({ queryKey: ['myEvents'], queryFn: () => api.getMyEvents(), enabled: valid });
  const event = (events.data ?? []).find((e) => e.id === eventId && e.group.id === groupId);

  const remembered = user ? getPeople().find((p) => p.eventId === eventId && p.userId === user.id) : undefined;

  useEffect(() => {
    if (valid && remembered) navigate(`/santa/me/${encodeURIComponent(remembered.token)}`, { replace: true });
  }, [valid, remembered, navigate]);

  if (!valid) return <Navigate to="/events" replace />;

  return (
    <Layout>
      <PageHeader title="Secret Santa" />
      {events.isLoading || remembered ? (
        <div role="status" className="flex justify-center py-12">
          <LoadingSpinner size="lg" />
          <span className="sr-only">Opening your page</span>
        </div>
      ) : events.isError ? (
        <p role="alert" className="rounded-lg border border-red-600/50 bg-red-50 p-3 text-base text-red-900 dark:bg-red-950/40 dark:text-red-200">
          {santaErrorMessage(events.error, 'We could not load your events. Please try again.')}
        </p>
      ) : event && event.is_member ? (
        <Card>
          <CardContent className="space-y-4">
            <h2 className="font-display text-xl text-text-primary break-words">{event.name}</h2>
            <p className="text-base text-text-secondary">Open your personal page to see who you are buying for and what they like.</p>
            <OpenMyPageButton groupId={groupId} eventId={eventId} eventName={event.name} variant="primary" />
          </CardContent>
        </Card>
      ) : (
        <Card>
          <CardContent className="space-y-3">
            <p className="text-base text-text-primary">We could not find that Secret Santa on your account.</p>
            <Link to="/events" className="text-base font-medium text-goblin-700 underline dark:text-goblin-400">
              See your events
            </Link>
          </CardContent>
        </Card>
      )}
    </Layout>
  );
}
