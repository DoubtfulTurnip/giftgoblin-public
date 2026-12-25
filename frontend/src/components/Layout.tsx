import { OnboardingTour } from './OnboardingTour';
import React from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { useTheme } from '../context/ThemeContext';
import { clsx } from 'clsx';
import { LocationSetupModal } from './LocationSetupModal';
import {
  Sun, Moon, Menu, X,
  LayoutDashboard, List, Users, CalendarDays, Trophy, ShieldAlert, TrendingDown,
} from 'lucide-react';
import { ConnectivityBanner } from './ConnectivityBanner';
import { BugReportButton } from './BugReportButton';
import { NotificationBell } from './NotificationBell';
import { UserAvatar } from './ui';
import api from '../services/api';

interface LayoutProps {
  children: React.ReactNode;
}

const NAV_LINKS = [
  { href: '/dashboard',    label: 'Home',    Icon: LayoutDashboard },
  { href: '/wishlists',    label: 'Wishlists',    Icon: List            },
  { href: '/price-tracker', label: 'Price Tracker', Icon: TrendingDown   },
  { href: '/groups',       label: 'Groups',    Icon: Users           },
  { href: '/events',       label: 'Events',       Icon: CalendarDays    },
  { href: '/achievements', label: 'Achievements', Icon: Trophy          },
];

const ADMIN_LINK = { href: '/admin', label: 'Administration', Icon: ShieldAlert };

function VersionBadge() {
  const [info, setInfo] = React.useState<{ version: string; sha: string } | null>(null);
  React.useEffect(() => {
    api.getVersion().then(setInfo).catch(() => {});
  }, []);
  if (!info) return null;
  return (
    <div className="px-3 pb-1 pt-0.5">
      <span className="text-[10px] text-text-muted/50 font-mono select-none">
        v{info.version}{info.sha && info.sha !== 'unknown' ? ` · ${info.sha.slice(0, 7)}` : ''}
      </span>
    </div>
  );
}

export function Layout({ children }: LayoutProps) {
  const { user, logout, isAuthenticated } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const location = useLocation();
  const navigate = useNavigate();
  const [sidebarOpen, setSidebarOpen] = React.useState(false);
  const [scrolled, setScrolled] = React.useState(false);
  const [devMode, setDevMode] = React.useState(false);

  // Blur header on scroll
  React.useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 8);
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => window.removeEventListener('scroll', onScroll);
  }, []);

  // Fetch dev mode status for authenticated users
  React.useEffect(() => {
    if (!isAuthenticated) return;
    import('../services/api').then(({ default: apiService }) => {
      apiService.axios.get('/api/users/dev-mode-status')
        .then(r => setDevMode(r.data?.achievement_dev_mode === true))
        .catch(() => {});
    });
  }, [isAuthenticated]);

  const handleLogout = () => {
    logout();
    navigate('/login');
  };

  const navLinks = user?.is_admin ? [...NAV_LINKS, ADMIN_LINK] : NAV_LINKS;

  const primary = NAV_LINKS.filter(link => !['/achievements', '/price-tracker'].includes(link.href));
  const secondary = NAV_LINKS.filter(link => !primary.includes(link));
  const isActive = (href: string) =>
    location.pathname === href || location.pathname.startsWith(href + '/');

  // Local NavLink component to avoid duplication between desktop + mobile sidebars
  function NavLink({ href, label, Icon }: { href: string; label: string; Icon: React.ElementType }) {
    const active = isActive(href);
    return (
      <Link
        to={href}
        onClick={() => setSidebarOpen(false)}
        className={clsx(
          'nav-item flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium',
          'transition-colors duration-150',
          active
            ? 'nav-item-active'
            : 'text-text-secondary hover:text-text-primary hover:bg-surface-overlay'
        )}
      >
        <Icon
          className="h-4 w-4 flex-shrink-0"
          strokeWidth={active ? 2 : 1.5}
        />
        <span>{label}</span>
      </Link>
    );
  }

  return (
    <div className="min-h-screen bg-surface">

      {/* Dev mode banner */}
      {devMode && isAuthenticated && (
        <div className="sticky top-0 z-50 bg-yellow-400 text-yellow-900 text-center text-xs font-semibold py-1.5 px-4">
          ⚠️ Development Mode Active — Achievement triggers are disabled
        </div>
      )}

      {/* ── STICKY HEADER ── */}
      <header
        className={clsx(
          'sticky top-0 z-30 flex items-center h-14 border-b',
          'transition-all duration-200',
          scrolled
            ? 'header-scrolled border-border'
            : 'bg-surface border-transparent'
        )}
      >
        <div className="flex items-center justify-between gap-1 w-full px-2 sm:px-4 md:px-6">

          {/* Left: hamburger (mobile) + logo */}
          <div className="flex min-w-0 items-center gap-1 sm:gap-3">
            {isAuthenticated && (
              <button
                className="md:hidden shrink-0 p-2.5 rounded-lg text-text-muted hover:text-text-primary hover:bg-surface-overlay transition-colors min-h-[44px] min-w-[44px] flex items-center justify-center"
                onClick={() => setSidebarOpen(true)}
                aria-label="More destinations"
              >
                <Menu className="h-5 w-5" />
              </button>
            )}
            <Link to="/dashboard" className="flex min-w-0 items-center group">
              <img src="/wordmark.svg" alt="GiftGoblin" className="w-28 sm:w-[180px] h-auto transition-transform duration-200 group-hover:scale-105" />
            </Link>
          </div>

          {/* Right: avatar + theme toggle + feedback + sign out */}
          {isAuthenticated && (
            <div className="flex shrink-0 items-center gap-1">
              <Link to="/settings" className="hidden sm:flex items-center gap-2 mr-1 px-2 py-1 rounded-lg hover:bg-surface-overlay transition-colors">
                <UserAvatar avatarUrl={user?.avatar_url} email={user?.email} name={user?.full_name || user?.username} size="xs" />
                <span className="text-sm text-text-muted">{user?.username}</span>
              </Link>
              <button
                onClick={toggleTheme}
                aria-label={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
                className="p-2.5 rounded-lg text-text-muted hover:text-text-primary hover:bg-surface-overlay transition-colors min-h-[44px] min-w-[44px] flex items-center justify-center"
              >
                {theme === 'dark' ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
              </button>
              <NotificationBell />
              <BugReportButton />
            </div>
          )}
        </div>
      </header>

      {isAuthenticated && <nav aria-label="Main destinations" className="grid grid-cols-4 border-b border-border md:hidden">
        {primary.map(({href,label}) => <Link key={href} to={href} aria-current={isActive(href) ? 'page' : undefined}
          className={clsx('min-h-[44px] py-3 text-center text-sm', isActive(href) && 'font-bold underline')}>{label}</Link>)}
      </nav>}
      <div className="flex">

        {/* ── DESKTOP SIDEBAR ── */}
        {isAuthenticated && (
          <aside className="hidden md:flex flex-col fixed top-14 left-0 bottom-0 w-[220px] bg-surface border-r border-border z-20 overflow-y-auto">
            <nav className="flex-1 p-3 space-y-0.5">
              {primary.map(link => <NavLink key={link.href} {...link} />)}
              <details open={secondary.some(link => isActive(link.href)) || undefined}>
                <summary className="cursor-pointer px-3 py-3 text-sm">More</summary>
                {secondary.map(link => <NavLink key={link.href} {...link} />)}
              </details>
              {user?.is_admin && <NavLink {...ADMIN_LINK} />}
            </nav>

            {/* Bottom user block */}
            <div className="border-t border-border-subtle">
              <div className="p-3">
                <Link to="/settings" className="flex items-center gap-2.5 px-3 py-2 rounded-lg hover:bg-surface-overlay transition-colors">
                  <UserAvatar avatarUrl={user?.avatar_url} email={user?.email} name={user?.full_name || user?.username} size="sm" />
                  <div className="min-w-0">
                    <p className="text-xs font-medium text-text-primary truncate">
                      {user?.full_name || user?.username}
                    </p>
                    <p className="text-xs text-text-muted truncate">{user?.email}</p>
                  </div>
                </Link>
              </div>
              <VersionBadge />
            </div>
          </aside>
        )}

        {/* ── MOBILE BACKDROP ── */}
        {sidebarOpen && (
          <div
            className="fixed inset-0 z-40 bg-ink-950/70 backdrop-blur-sm md:hidden"
            onClick={() => setSidebarOpen(false)}
          />
        )}

        {/* ── MOBILE DRAWER ── */}
        {isAuthenticated && (
          <aside
            className={clsx(
              'fixed top-0 inset-y-0 left-0 z-50 w-72 bg-surface flex flex-col shadow-warm-lg',
              'transform transition-transform duration-300 ease-premium md:hidden',
              sidebarOpen ? 'visible translate-x-0' : 'invisible -translate-x-full'
            )}
          >
            <div className="flex items-center justify-between px-4 h-14 border-b border-border">
              <div className="flex items-center">
                <img src="/wordmark.svg" alt="GiftGoblin" className="w-28 sm:w-[180px] h-auto" />
              </div>
              <button
                aria-label="Close menu"
                onClick={() => setSidebarOpen(false)}
                className="p-1.5 rounded-lg text-text-muted hover:bg-surface-overlay transition-colors"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <nav className="flex-1 p-3 space-y-0.5 overflow-y-auto">
              {navLinks.map((link) => (
                <NavLink key={link.href} {...link} />
              ))}
            </nav>
            <div className="border-t border-border-subtle">
              <div className="p-3">
                <Link to="/settings" onClick={() => setSidebarOpen(false)} className="flex items-center gap-2.5 px-3 py-2 rounded-lg hover:bg-surface-overlay transition-colors">
                  <UserAvatar avatarUrl={user?.avatar_url} email={user?.email} name={user?.full_name || user?.username} size="sm" />
                  <div className="min-w-0">
                    <p className="text-xs font-medium text-text-primary truncate">
                      {user?.full_name || user?.username}
                    </p>
                    <p className="text-xs text-text-muted truncate">{user?.email}</p>
                  </div>
                </Link>
              </div>
              <VersionBadge />
            </div>
          </aside>
        )}

        {/* ── MAIN CONTENT ── */}
        <main
          className={clsx(
            'flex-1 min-h-[calc(100vh-3.5rem)] overflow-x-hidden',
            isAuthenticated && 'md:ml-[220px]',
            'px-4 py-6 md:px-8 md:py-8'
          )}
        >
          <div className="max-w-5xl mx-auto animate-fade-in min-w-0">
            <ConnectivityBanner />
            {children}
          </div>
        </main>
      </div>

      {user?.needs_location_setup && <LocationSetupModal />}
      {isAuthenticated && <OnboardingTour />}
    </div>
  );
}

// ─── PageHeader ────────────────────────────────────────────────────────────

interface PageHeaderProps {
  title: string;
  subtitle?: string;
  action?: React.ReactNode;
}

export function PageHeader({ title, subtitle, action }: PageHeaderProps) {
  return (
    <div className="mb-10">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h1 className="font-display text-2xl sm:text-3xl font-bold text-text-primary tracking-tight leading-tight">
            {title}
          </h1>
          {subtitle && (
            <p className="mt-1.5 text-sm text-text-secondary">{subtitle}</p>
          )}
        </div>
        {action && <div className="flex-shrink-0 mt-1">{action}</div>}
      </div>
    </div>
  );
}

// ─── EmptyState ────────────────────────────────────────────────────────────

interface EmptyStateProps {
  icon: React.ReactNode;
  title: string;
  description: string;
  action?: React.ReactNode;
}

export function EmptyState({ icon, title, description, action }: EmptyStateProps) {
  return (
    <div className="text-center py-16">
      <div className="inline-flex items-center justify-center w-16 h-16 rounded-2xl bg-surface-overlay border border-border mb-4">
        <span className="text-3xl">{icon}</span>
      </div>
      <h3 className="text-base font-semibold text-text-primary">{title}</h3>
      <p className="mt-1.5 text-sm text-text-secondary max-w-xs mx-auto">{description}</p>
      {action && <div className="mt-6">{action}</div>}
    </div>
  );
}
