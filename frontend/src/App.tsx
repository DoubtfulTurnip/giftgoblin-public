import React from 'react';
import { BrowserRouter as Router, Routes, Route, Navigate, useLocation, useNavigate } from 'react-router-dom';
import { App as CapacitorApp } from '@capacitor/app';
import { isNativeApp, parseAppCallback, parseAppLink } from './utils/nativeAuth';
import { listenForNotificationTaps } from './utils/pushNotifications';
import { listenForForegroundPush, startPushNotifications } from './utils/pushNotifications';
import { syncWebPush } from './utils/webPush';
import { QueryClientProvider } from '@tanstack/react-query';
import { queryClient } from './utils/queryClient';
import { AuthProvider, useAuth } from './context/AuthContext';
import { ThemeProvider, useTheme } from './context/ThemeContext';
import { ToastProvider } from './context/ToastContext';
import api from './services/api';
import {
  LoginPage,
  LocalLoginPage,
  InviteAcceptPage,
  OAuthCallbackPage,
  SetupPage,
  RegisterPage,
  DashboardPage,
  WishlistsPage,
  WishlistDetailPage,
  SharedWishlistsPage,
  AchievementsPage,
  SettingsPage,
  AdminPage,
  GroupsPage,
  EventsPage,
  PriceTrackerPage,
} from './pages';
import { GuestWishlistPage } from './pages/GuestWishlistPage';
import { SantaJoinPage } from './pages/SantaJoinPage';
import { SantaPersonPage } from './pages/SantaPersonPage';
import { SantaWelcomePage } from './pages/SantaWelcomePage';
import { SantaEventPage } from './pages/SantaEventPage';
import { SantaOpenPage } from './pages/SantaOpenPage';
import { LoadingSpinner } from './components/ui';
import { ServerSetup } from './components/ServerConnection';
import { isBundledAndroid, nativeServerOrigin, publicOrigin } from './utils/serverConnection';
import { BugReportButton } from './components/BugReportButton';

// Protected route wrapper
function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const { isAuthenticated, loading } = useAuth();
  const location = useLocation();

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-surface">
        <LoadingSpinner size="lg" />
      </div>
    );
  }

  if (!isAuthenticated) {
    const next = `${location.pathname}${location.search}`;
    const target = next === '/' || next === '/dashboard' ? '/login' : `/login?next=${encodeURIComponent(next)}`;
    return <Navigate to={target} replace />;
  }

  return <>{children}</>;
}

// Public route wrapper (redirects to dashboard if already logged in)
function PublicRoute({ children }: { children: React.ReactNode }) {
  const { isAuthenticated, loading } = useAuth();
  const location = useLocation();
  const [setupLoading, setSetupLoading] = React.useState(true);
  const [setupRequired, setSetupRequired] = React.useState(false);

  React.useEffect(() => {
    const loadSetupStatus = async () => {
      try {
        const status = await api.getSetupStatus();
        setSetupRequired(status.setup_required);
      } finally {
        setSetupLoading(false);
      }
    };

    loadSetupStatus();
  }, []);

  if (loading || setupLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-surface">
        <LoadingSpinner size="lg" />
      </div>
    );
  }

  if (setupRequired && location.pathname !== '/setup') {
    return <Navigate to="/setup" replace />;
  }

  if (isAuthenticated) {
    return <Navigate to="/dashboard" replace />;
  }

  return <>{children}</>;
}

// Syncs the user's server-side preferred_theme to the ThemeContext on login/load
function ThemeSync() {
  const { user } = useAuth();
  const { setTheme } = useTheme();
  React.useEffect(() => {
    if (user?.preferred_theme === 'light' || user?.preferred_theme === 'dark') {
      setTheme(user.preferred_theme);
    }
  }, [user?.preferred_theme]);
  return null;
}

function NativeAuthListener() {
  const navigate = useNavigate();
  React.useEffect(() => {
    if (!isNativeApp()) return;
    let disposed = false;
    const handle = (url: string) => {
      if (disposed) return;
      const query = parseAppCallback(url);
      if (query) {
        navigate(`/oauth/callback?${query}`, { replace: true });
        return;
      }
      const path = parseAppLink(url, new URL(publicOrigin()).host);
      if (path) navigate(path);
    };
    const listener = CapacitorApp.addListener('appUrlOpen', ({ url }) => handle(url));
    void CapacitorApp.getLaunchUrl().then(result => { if (result?.url) handle(result.url); }).catch(() => {});
    return () => {
      disposed = true;
      listener.then((handle) => handle.remove());
    };
  }, [navigate]);
  return null;
}

function PushRegistration() {
  const { user } = useAuth();
  const navigate = useNavigate();
  React.useEffect(() => isBundledAndroid() ? undefined : listenForForegroundPush(), []);
  React.useEffect(() => isBundledAndroid() ? undefined : listenForNotificationTaps((path) => navigate(path)), [navigate]);
  React.useEffect(() => {
    if (user?.id && !isBundledAndroid()) {
      startPushNotifications();
      syncWebPush();
    }
  }, [user?.id]);
  return null;
}

function AppRoutes() {
  return (
    <>
      <ThemeSync />
      <NativeAuthListener />
      <PushRegistration />
      <Routes>
        {/* Public routes */}
        <Route
          path="/setup"
          element={
            <PublicRoute>
              <SetupPage />
            </PublicRoute>
          }
        />
        <Route
          path="/login"
          element={
            <PublicRoute>
              <LoginPage />
            </PublicRoute>
          }
        />
        <Route
          path="/oauth/callback"
          element={<OAuthCallbackPage />}
        />
        <Route
          path="/invite/:token"
          element={<InviteAcceptPage />}
        />
        <Route
          path="/share/:token"
          element={<GuestWishlistPage />}
        />
        <Route
          path="/santa/join/:joinToken"
          element={<SantaJoinPage />}
        />
        <Route
          path="/santa/me/:token"
          element={<SantaPersonPage />}
        />
        <Route
          path="/santa"
          element={<SantaWelcomePage />}
        />
        <Route
          path="/register"
          element={
            <PublicRoute>
              <RegisterPage />
            </PublicRoute>
          }
        />
        <Route
          path="/local-login"
          element={
            <PublicRoute>
              <LocalLoginPage />
            </PublicRoute>
          }
        />

        {/* Protected routes */}
        <Route
          path="/dashboard"
          element={
            <ProtectedRoute>
              <DashboardPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/wishlists"
          element={
            <ProtectedRoute>
              <WishlistsPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/wishlists/:id"
          element={
            <ProtectedRoute>
              <WishlistDetailPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/shared"
          element={<Navigate to="/wishlists?tab=shared" replace />}
        />
        <Route
          path="/price-tracker"
          element={
            <ProtectedRoute>
              <PriceTrackerPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/achievements"
          element={
            <ProtectedRoute>
              <AchievementsPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/settings"
          element={
            <ProtectedRoute>
              <SettingsPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/admin"
          element={
            <ProtectedRoute>
              <AdminPage />
            </ProtectedRoute>
          }
        />

        <Route
          path="/groups"
          element={
            <ProtectedRoute>
              <GroupsPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/events"
          element={
            <ProtectedRoute>
              <EventsPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/santa/open/:groupId/:eventId"
          element={
            <ProtectedRoute>
              <SantaOpenPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/groups/:groupId/secret-santa/:eventId"
          element={
            <ProtectedRoute>
              <SantaEventPage />
            </ProtectedRoute>
          }
        />

        {/* Default redirect */}
        <Route path="/" element={<Navigate to="/dashboard" replace />} />
        <Route path="*" element={<Navigate to="/dashboard" replace />} />
      </Routes>
    </>
  );
}

function App() {
  if (isBundledAndroid() && !nativeServerOrigin()) {
    return <ThemeProvider><ServerSetup /></ThemeProvider>;
  }
  return (
    <ThemeProvider>
      <QueryClientProvider client={queryClient}>
        <ToastProvider>
          <Router>
            <AuthProvider>
              <AppRoutes />
            </AuthProvider>
          </Router>
        </ToastProvider>
      </QueryClientProvider>
    </ThemeProvider>
  );
}

export default App;
