import { START_TOUR_EVENT } from '../components/OnboardingTour';
import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { Layout, PageHeader } from '../components/Layout';
import { Card, CardContent, CardHeader, Button, Input, Textarea, Alert, LoadingSpinner, Modal } from '../components/ui';
import { useAuth } from '../context/AuthContext';
import { useTheme } from '../context/ThemeContext';
import { useToast } from '../context/ToastContext';
import api from '../services/api';
const FALLBACK_AVATAR = '/fav.png';
import { PublicBugReport } from '../types';
import { BrowserPushCard } from '../components/BrowserPushCard';
import { PhonePushCard } from '../components/PhonePushCard';
import { registerPhone } from '../utils/pushNotifications';
import { ChangeServerButton } from '../components/ServerConnection';
import { isBundledAndroid, nativeServerOrigin } from '../utils/serverConnection';
import { isNativeApp } from '../utils/nativeAuth';

export function SettingsPage() {
  const { user, refreshUser, logout } = useAuth();
  const navigate = useNavigate();
  const { theme, setTheme } = useTheme();
  const { addToast } = useToast();
  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState({ type: '', text: '' });
  const [showDisableMfaModal, setShowDisableMfaModal] = useState(false);
  const [disableMfaToken, setDisableMfaToken] = useState('');
  
  // Profile form
  const [profile, setProfile] = useState({
    full_name: '',
    birthday: '',
    timezone: '',
    country_code: '',
    preferred_currency: '',
  });

  // MFA state
  const [mfaSetup, setMfaSetup] = useState<{
    secret: string;
    qr_code: string;
    uri: string;
  } | null>(null);
  const [mfaToken, setMfaToken] = useState('');
  const [settingUpMfa, setSettingUpMfa] = useState(false);

  // Privacy preferences
  const [profileVisible, setProfileVisible] = useState(true);
  const [privacySaving, setPrivacySaving] = useState(false);
  const [privacyMessage, setPrivacyMessage] = useState({ type: '', text: '' });

  // Notification preferences
  const [notifications, setNotifications] = useState({
    notify_birthday_reminders: true,
    notify_list_updates_digest: true,
    notify_group_added: true,
    notify_reservation_reminders: true,
    notify_reservation_push: true,
  });
  const [notifSaving, setNotifSaving] = useState(false);
  const [notifMessage, setNotifMessage] = useState({ type: '', text: '' });

  // Theme preference
  const [themeSaving, setThemeSaving] = useState(false);
  const [themeMessage, setThemeMessage] = useState({ type: '', text: '' });

  // Known issues
  const [publicBugs, setPublicBugs] = useState<PublicBugReport[]>([]);
  useEffect(() => {
    api.getPublicBugs().then(setPublicBugs).catch(() => {});
  }, []);

  const handleVote = async (bugId: number, currentlyVoted: boolean) => {
    try {
      const result = currentlyVoted
        ? await api.unvoteBugReport(bugId)
        : await api.voteBugReport(bugId);
      setPublicBugs(prev =>
        prev.map(b => b.id === bugId ? { ...b, vote_count: result.vote_count, my_vote: result.my_vote } : b)
      );
    } catch {
      // Silently fail
    }
  };

  // Group invites
  const [groupInvites, setGroupInvites] = useState<Array<{ id: number; group_id: number; group_name: string; invited_by: string; created_at: string }>>([]);
  const [inviteLoading, setInviteLoading] = useState<number | null>(null);

  useEffect(() => {
    api.axios.get('/api/groups/invites').then(r => setGroupInvites(r.data)).catch(() => {});
  }, []);

  const respondToInvite = async (inviteId: number, action: 'accept' | 'decline') => {
    setInviteLoading(inviteId);
    try {
      await api.axios.post(`/api/groups/invites/${inviteId}/${action}`);
      setGroupInvites(prev => prev.filter(i => i.id !== inviteId));
      if (action === 'accept') addToast({ icon: '✓', message: 'You joined the group!', label: '' });
    } catch (err: any) {
      setMessage({ type: 'error', text: err.response?.data?.detail || 'Failed to respond to invite' });
    } finally {
      setInviteLoading(null);
    }
  };

  // Profile enrichment
  const [enrichment, setEnrichment] = useState({
    avatar_url: '',
    size_top: '',
    size_bottom: '',
    size_shoe: '',
    gift_preferences: '',
  });
  const [enrichmentLoading, setEnrichmentLoading] = useState(false);
  const [enrichmentMessage, setEnrichmentMessage] = useState({ type: '', text: '' });

  useEffect(() => {
    if (user) {
      setProfile({
        full_name: user.full_name || '',
        birthday: user.birthday || '',
        timezone: user.timezone || '',
        country_code: user.country_code || '',
        preferred_currency: user.preferred_currency || '',
      });
      setNotifications({
        notify_birthday_reminders: user.notify_birthday_reminders !== false,
        notify_list_updates_digest: user.notify_list_updates_digest !== false,
        notify_group_added: user.notify_group_added !== false,
        notify_reservation_reminders: user.notify_reservation_reminders !== false,
        notify_reservation_push: user.notify_reservation_push !== false,
      });
      setEnrichment({
        avatar_url: user.avatar_url || '',
        size_top: user.size_top || '',
        size_bottom: user.size_bottom || '',
        size_shoe: user.size_shoe || '',
        gift_preferences: user.gift_preferences || '',
      });
      setProfileVisible((user as any).profile_visible !== false);
    }
  }, [user]);

  const handleProfileUpdate = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setMessage({ type: '', text: '' });

    try {
      await api.updateProfile(
        profile.full_name || undefined,
        profile.birthday || undefined,
        profile.timezone || undefined,
        profile.country_code || undefined,
        profile.preferred_currency || undefined,
      );
      await refreshUser();
      addToast({ icon: '✓', message: 'Profile updated successfully!', label: '' });
    } catch (err: any) {
      setMessage({ type: 'error', text: err.response?.data?.detail || 'Failed to update profile' });
    } finally {
      setLoading(false);
    }
  };

  const handleEnrichmentUpdate = async (e: React.FormEvent) => {
    e.preventDefault();
    setEnrichmentLoading(true);
    setEnrichmentMessage({ type: '', text: '' });
    try {
      await api.updateProfile(
        undefined, undefined, undefined, undefined, undefined,
        undefined, undefined,
        enrichment.avatar_url || undefined,
        enrichment.size_top || undefined,
        enrichment.size_bottom || undefined,
        enrichment.size_shoe || undefined,
        enrichment.gift_preferences || undefined,
      );
      await refreshUser();
      setEnrichmentMessage({ type: 'success', text: 'Saved!' });
      setTimeout(() => setEnrichmentMessage({ type: '', text: '' }), 2500);
    } catch (err: any) {
      setEnrichmentMessage({ type: 'error', text: err.response?.data?.detail || 'Failed to save' });
    } finally {
      setEnrichmentLoading(false);
    }
  };

  const handleNotificationToggle = async (
    field: 'notify_birthday_reminders' | 'notify_list_updates_digest' | 'notify_group_added' | 'notify_reservation_reminders' | 'notify_reservation_push',
    value: boolean,
  ) => {
    const updated = { ...notifications, [field]: value };
    setNotifications(updated);
    setNotifSaving(true);
    setNotifMessage({ type: '', text: '' });
    try {
      await api.updateProfile(
        undefined, undefined, undefined, undefined, undefined,
        updated.notify_birthday_reminders,
        updated.notify_list_updates_digest,
        undefined, undefined, undefined, undefined, undefined,
        undefined,
        updated.notify_group_added,
        updated.notify_reservation_reminders,
        undefined,
        updated.notify_reservation_push,
      );
      await refreshUser();
      if (field === 'notify_reservation_push' && value && isNativeApp() && !isBundledAndroid()) {
        const phone = await registerPhone();
        if (!phone.ok) {
          setNotifMessage({ type: 'error', text: `Saved, but this phone is not ready for push yet. ${phone.detail}` });
          return;
        }
      }
      setNotifMessage({ type: 'success', text: 'Saved' });
      setTimeout(() => setNotifMessage({ type: '', text: '' }), 2000);
    } catch (err: any) {
      setNotifMessage({ type: 'error', text: 'Failed to save' });
      setNotifications(notifications); // revert
    } finally {
      setNotifSaving(false);
    }
  };

  const handleThemeChange = async (newTheme: 'light' | 'dark') => {
    setTheme(newTheme);
    setThemeSaving(true);
    setThemeMessage({ type: '', text: '' });
    try {
      await api.updateProfile(
        undefined, undefined, undefined, undefined, undefined,
        undefined, undefined,
        undefined, undefined, undefined, undefined, undefined,
        newTheme,
      );
      await refreshUser();
      setThemeMessage({ type: 'success', text: 'Saved' });
      setTimeout(() => setThemeMessage({ type: '', text: '' }), 2000);
    } catch {
      setThemeMessage({ type: 'error', text: 'Failed to save theme preference' });
    } finally {
      setThemeSaving(false);
    }
  };

  const handleProfileVisibleToggle = async (value: boolean) => {
    setProfileVisible(value);
    setPrivacySaving(true);
    setPrivacyMessage({ type: '', text: '' });
    try {
      await api.updateProfile(
        undefined, undefined, undefined, undefined, undefined,
        undefined, undefined, undefined, undefined, undefined, undefined, undefined,
        undefined, undefined, undefined,
        value,
      );
      await refreshUser();
      setPrivacyMessage({ type: 'success', text: 'Saved' });
      setTimeout(() => setPrivacyMessage({ type: '', text: '' }), 2000);
    } catch {
      setPrivacyMessage({ type: 'error', text: 'Failed to save' });
      setProfileVisible(!value); // revert
    } finally {
      setPrivacySaving(false);
    }
  };

  const handleSetupMfa = async () => {
    setSettingUpMfa(true);
    setMessage({ type: '', text: '' });

    try {
      const data = await api.setupMfa();
      setMfaSetup(data);
    } catch (err: any) {
      setMessage({ type: 'error', text: err.response?.data?.detail || 'Failed to setup MFA' });
    } finally {
      setSettingUpMfa(false);
    }
  };

  const handleEnableMfa = async () => {
    setLoading(true);
    setMessage({ type: '', text: '' });

    try {
      await api.enableMfa(mfaToken);
      await refreshUser();
      setMfaSetup(null);
      setMfaToken('');
      addToast({ icon: '✓', message: 'MFA enabled successfully!', label: '' });
    } catch (err: any) {
      setMessage({ type: 'error', text: err.response?.data?.detail || 'Invalid MFA token' });
    } finally {
      setLoading(false);
    }
  };

  const handleDisableMfa = async () => {
    if (!disableMfaToken.trim()) return;
    setLoading(true);
    setMessage({ type: '', text: '' });
    try {
      await api.disableMfa(disableMfaToken.trim());
      await refreshUser();
      setShowDisableMfaModal(false);
      setDisableMfaToken('');
      addToast({ icon: '✓', message: 'MFA disabled successfully!', label: '' });
    } catch (err: any) {
      setMessage({ type: 'error', text: err.response?.data?.detail || 'Invalid MFA token' });
    } finally {
      setLoading(false);
    }
  };

  return (
    <Layout>
      <PageHeader title="Settings" subtitle="Manage your account settings" />

      {message.type === 'error' && message.text && (
        <Alert variant="error" className="mb-6">
          {message.text}
        </Alert>
      )}

      <div className="space-y-6">
        {/* Pending Group Invites */}
        {groupInvites.length > 0 && (
          <Card>
            <CardHeader>
              <h2 className="text-lg font-semibold">📨 Pending Group Invites</h2>
            </CardHeader>
            <CardContent>
              <div className="space-y-3">
                {groupInvites.map(invite => (
                  <div key={invite.id} className="flex items-center justify-between p-3 bg-blue-50 dark:bg-blue-950/30 border border-blue-200 dark:border-blue-800/40 rounded-lg">
                    <div>
                      <p className="font-medium text-sm text-gray-900 dark:text-gray-100">{invite.group_name}</p>
                      <p className="text-xs text-gray-500 dark:text-gray-400">Invited by {invite.invited_by} · {new Date(invite.created_at).toLocaleDateString()}</p>
                    </div>
                    <div className="flex gap-2">
                      <Button
                        size="sm"
                        loading={inviteLoading === invite.id}
                        onClick={() => respondToInvite(invite.id, 'accept')}
                      >
                        Accept
                      </Button>
                      <Button
                        size="sm"
                        variant="secondary"
                        loading={inviteLoading === invite.id}
                        onClick={() => respondToInvite(invite.id, 'decline')}
                      >
                        Decline
                      </Button>
                    </div>
                  </div>
                ))}
              </div>
            </CardContent>
          </Card>
        )}

        {/* Section: Account */}
        <div className="flex items-center gap-3 pt-2">
          <span className="text-xs font-semibold uppercase tracking-widest text-gray-400 dark:text-gray-500">Account</span>
          <div className="flex-1 h-px bg-gray-200 dark:bg-gray-700" />
        </div>

        {/* Profile Settings */}
        <Card>
          <CardHeader>
            <h2 className="text-lg font-semibold">Profile Information</h2>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleProfileUpdate} className="space-y-4 max-w-md">
              <div>
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                  Email
                </label>
                <p className="text-gray-900 dark:text-gray-100">{user?.email}</p>
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                  Username
                </label>
                <p className="text-gray-900 dark:text-gray-100">{user?.username}</p>
              </div>
              <Input
                label="Display Name"
                value={profile.full_name}
                onChange={(e) => setProfile({ ...profile, full_name: e.target.value })}
                placeholder="John Doe"
              />
              <Input
                label="Birthday"
                type="date"
                value={profile.birthday}
                onChange={(e) => setProfile({ ...profile, birthday: e.target.value })}
              />
              <div>
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Timezone</label>
                <select
                  value={profile.timezone}
                  onChange={(e) => setProfile({ ...profile, timezone: e.target.value })}
                  className="w-full rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-700 px-3 py-2 text-sm text-gray-900 dark:text-gray-100 focus:border-goblin-500 focus:outline-none focus:ring-1 focus:ring-goblin-500"
                >
                  <option value="">Select timezone…</option>
                  {[
                    ['Pacific/Auckland','Pacific/Auckland (NZST)'],
                    ['Australia/Sydney','Australia/Sydney (AEST)'],
                    ['Asia/Tokyo','Asia/Tokyo (JST)'],
                    ['Asia/Shanghai','Asia/Shanghai (CST)'],
                    ['Asia/Singapore','Asia/Singapore (SGT)'],
                    ['Asia/Kolkata','Asia/Kolkata (IST)'],
                    ['Asia/Dubai','Asia/Dubai (GST)'],
                    ['Europe/Moscow','Europe/Moscow (MSK)'],
                    ['Africa/Johannesburg','Africa/Johannesburg (SAST)'],
                    ['Europe/Berlin','Europe/Berlin (CET)'],
                    ['Europe/Paris','Europe/Paris (CET)'],
                    ['Europe/London','Europe/London (GMT/BST)'],
                    ['America/New_York','America/New_York (EST)'],
                    ['America/Chicago','America/Chicago (CST)'],
                    ['America/Denver','America/Denver (MST)'],
                    ['America/Los_Angeles','America/Los_Angeles (PST)'],
                    ['UTC','UTC'],
                  ].map(([val, label]) => (
                    <option key={val} value={val}>{label}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Preferred Currency</label>
                <select
                  value={profile.preferred_currency}
                  onChange={(e) => setProfile({ ...profile, preferred_currency: e.target.value })}
                  className="w-full rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-700 px-3 py-2 text-sm text-gray-900 dark:text-gray-100 focus:border-goblin-500 focus:outline-none focus:ring-1 focus:ring-goblin-500"
                >
                  <option value="">Select currency…</option>
                  {[
                    ['NZD','NZD — New Zealand Dollar'],
                    ['AUD','AUD — Australian Dollar'],
                    ['GBP','GBP — British Pound'],
                    ['USD','USD — US Dollar'],
                    ['CAD','CAD — Canadian Dollar'],
                    ['EUR','EUR — Euro'],
                    ['JPY','JPY — Japanese Yen'],
                    ['SGD','SGD — Singapore Dollar'],
                    ['INR','INR — Indian Rupee'],
                    ['ZAR','ZAR — South African Rand'],
                    ['SEK','SEK — Swedish Krona'],
                    ['NOK','NOK — Norwegian Krone'],
                    ['DKK','DKK — Danish Krone'],
                    ['CHF','CHF — Swiss Franc'],
                    ['BRL','BRL — Brazilian Real'],
                    ['AED','AED — UAE Dirham'],
                  ].map(([val, label]) => (
                    <option key={val} value={val}>{label}</option>
                  ))}
                </select>
              </div>
              <Button type="submit" loading={loading}>
                Save Changes
              </Button>
            </form>
          </CardContent>
        </Card>

        {/* Section: Security */}
        <div className="flex items-center gap-3 pt-2">
          <span className="text-xs font-semibold uppercase tracking-widest text-gray-400 dark:text-gray-500">Security</span>
          <div className="flex-1 h-px bg-gray-200 dark:bg-gray-700" />
        </div>

        {/* Security Settings */}
        <Card>
          <CardHeader>
            <h2 className="text-lg font-semibold">Security</h2>
          </CardHeader>
          <CardContent>
            <div className="max-w-md">
              <h3 className="font-medium mb-2">Two-Factor Authentication</h3>
              <p className="text-gray-600 dark:text-gray-400 text-sm mb-4">
                Add an extra layer of security to your account by enabling two-factor
                authentication with an authenticator app.
              </p>

              {user?.mfa_enabled ? (
                <div className="space-y-4">
                  <div className="flex items-center space-x-2 text-green-600">
                    <span>✓</span>
                    <span className="font-medium">MFA is enabled</span>
                  </div>
                  <Button variant="danger" onClick={() => setShowDisableMfaModal(true)}>
                    Disable MFA
                  </Button>
                </div>
              ) : mfaSetup ? (
                <div className="space-y-4">
                  <p className="text-sm text-gray-600 dark:text-gray-400">
                    Scan this QR code with your authenticator app (like Google Authenticator,
                    Authy, or 1Password):
                  </p>
                  <div className="flex justify-center">
                    <img
                      src={mfaSetup.qr_code}
                      alt="MFA QR Code"
                      className="w-48 h-48 border border-gray-200 dark:border-gray-600 rounded"
                    />
                  </div>
                  <div className="text-center text-xs text-gray-500 break-all">
                    Manual entry key: <code className="font-mono">{mfaSetup.secret}</code>
                  </div>
                  <Input
                    label="Enter the 6-digit code from your app"
                    value={mfaToken}
                    onChange={(e) => setMfaToken(e.target.value)}
                    placeholder="123456"
                    maxLength={6}
                    className="text-center"
                  />
                  <div className="flex space-x-2">
                    <Button onClick={handleEnableMfa} loading={loading} disabled={mfaToken.length !== 6}>
                      Verify & Enable
                    </Button>
                    <Button variant="secondary" onClick={() => setMfaSetup(null)}>
                      Cancel
                    </Button>
                  </div>
                </div>
              ) : (
                <Button onClick={handleSetupMfa} loading={settingUpMfa}>
                  Enable MFA
                </Button>
              )}
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <h2 className="text-lg font-semibold">Guided tour</h2>
          </CardHeader>
          <CardContent>
            <p className="mb-3 text-sm text-text-secondary">A short walkthrough of each section of GiftGoblin. You can skip it at any time.</p>
            <Button variant="secondary" onClick={() => window.dispatchEvent(new Event(START_TOUR_EVENT))}>
              Take the tour again
            </Button>
          </CardContent>
        </Card>

        {/* Theme Preference */}
        <Card>
          <CardHeader>
            <h2 className="text-lg font-semibold">Appearance</h2>
          </CardHeader>
          <CardContent>
            <div className="max-w-md space-y-3">
              <p className="text-sm text-text-secondary">
                Choose your preferred colour scheme. This is saved to your account so it follows you across devices.
              </p>
              <div className="flex gap-3">
                <button
                  onClick={() => handleThemeChange('light')}
                  disabled={themeSaving}
                  className={`flex-1 flex items-center justify-center gap-2 px-4 py-3 rounded-lg border-2 text-sm font-medium transition-all ${
                    theme === 'light'
                      ? 'border-goblin-500 bg-goblin-50 dark:bg-goblin-900/20 text-goblin-700 dark:text-goblin-400'
                      : 'border-border text-text-secondary hover:border-goblin-400 hover:text-text-primary'
                  }`}
                >
                  ☀️ Light
                </button>
                <button
                  onClick={() => handleThemeChange('dark')}
                  disabled={themeSaving}
                  className={`flex-1 flex items-center justify-center gap-2 px-4 py-3 rounded-lg border-2 text-sm font-medium transition-all ${
                    theme === 'dark'
                      ? 'border-goblin-500 bg-goblin-50 dark:bg-goblin-900/20 text-goblin-700 dark:text-goblin-400'
                      : 'border-border text-text-secondary hover:border-goblin-400 hover:text-text-primary'
                  }`}
                >
                  🌙 Dark
                </button>
              </div>
              {themeMessage.text && (
                <p className={`text-sm ${themeMessage.type === 'success' ? 'text-green-600 dark:text-green-400' : 'text-red-600 dark:text-red-400'}`}>
                  {themeMessage.text}
                </p>
              )}
            </div>
          </CardContent>
        </Card>

        {/* Section: Profile */}
        <div className="flex items-center gap-3 pt-2">
          <span className="text-xs font-semibold uppercase tracking-widest text-gray-400 dark:text-gray-500">Profile</span>
          <div className="flex-1 h-px bg-gray-200 dark:bg-gray-700" />
        </div>

        {/* Profile Photo & Preferences */}
        <Card>
          <CardHeader>
            <h2 className="text-lg font-semibold">Profile Photo &amp; Gift Preferences</h2>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleEnrichmentUpdate} className="space-y-5">
              {/* Avatar */}
              <div className="flex items-center gap-4">
                <img
                  src={enrichment.avatar_url || FALLBACK_AVATAR}
                  referrerPolicy="no-referrer"
                  alt="Avatar"
                  className="h-20 w-20 rounded-full object-cover border border-gray-200 dark:border-gray-700"
                  onError={(e) => { (e.target as HTMLImageElement).src = FALLBACK_AVATAR; }}
                />
                <div className="flex-1">
                  <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                    Avatar URL
                  </label>
                  <Input
                    value={enrichment.avatar_url}
                    onChange={(e) => setEnrichment({ ...enrichment, avatar_url: e.target.value })}
                    placeholder="https://example.com/photo.jpg"
                  />
                  <p className="text-xs text-gray-500 dark:text-gray-400 mt-1">
                    Leave blank to use the local default avatar
                  </p>
                </div>
              </div>

              {/* Clothing Sizes */}
              <div>
                <p className="text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">Clothing Sizes</p>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                  {/* Top / Shirt */}
                  <div>
                    <label className="block text-xs text-gray-500 dark:text-gray-400 mb-1">Top / Shirt</label>
                    <select
                      value={['XS','S','M','L','XL','XXL','XXXL'].includes(enrichment.size_top) ? enrichment.size_top : (enrichment.size_top ? '_custom' : '')}
                      onChange={(e) => {
                        if (e.target.value === '_custom') return;
                        setEnrichment({ ...enrichment, size_top: e.target.value });
                      }}
                      className="w-full rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-goblin-500"
                    >
                      <option value="">Select size…</option>
                      <option value="XS">XS</option>
                      <option value="S">S</option>
                      <option value="M">M</option>
                      <option value="L">L</option>
                      <option value="XL">XL</option>
                      <option value="XXL">XXL</option>
                      <option value="XXXL">XXXL</option>
                      {enrichment.size_top && !['XS','S','M','L','XL','XXL','XXXL'].includes(enrichment.size_top) && (
                        <option value="_custom">{enrichment.size_top} (custom)</option>
                      )}
                    </select>
                    <Input
                      value={enrichment.size_top}
                      onChange={(e) => setEnrichment({ ...enrichment, size_top: e.target.value })}
                      placeholder="or type custom (e.g. 38, EU 48)"
                      maxLength={10}
                      className="mt-1 text-xs"
                    />
                  </div>
                  {/* Bottoms */}
                  <div>
                    <label className="block text-xs text-gray-500 dark:text-gray-400 mb-1">Bottoms (waist)</label>
                    <select
                      value={['28','30','32','34','36','38','40','42'].includes(enrichment.size_bottom) ? enrichment.size_bottom : (enrichment.size_bottom ? '_custom' : '')}
                      onChange={(e) => {
                        if (e.target.value === '_custom') return;
                        setEnrichment({ ...enrichment, size_bottom: e.target.value });
                      }}
                      className="w-full rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-goblin-500"
                    >
                      <option value="">Select size…</option>
                      {['28','30','32','34','36','38','40','42'].map(s => <option key={s} value={s}>{s}"</option>)}
                      {enrichment.size_bottom && !['28','30','32','34','36','38','40','42'].includes(enrichment.size_bottom) && (
                        <option value="_custom">{enrichment.size_bottom} (custom)</option>
                      )}
                    </select>
                    <Input
                      value={enrichment.size_bottom}
                      onChange={(e) => setEnrichment({ ...enrichment, size_bottom: e.target.value })}
                      placeholder="or type custom (e.g. 32×32, EU 50)"
                      maxLength={10}
                      className="mt-1 text-xs"
                    />
                  </div>
                  {/* Shoe */}
                  <div>
                    <label className="block text-xs text-gray-500 dark:text-gray-400 mb-1">Shoe</label>
                    <select
                      value={enrichment.size_shoe && enrichment.size_shoe.startsWith('UK') ? enrichment.size_shoe : (enrichment.size_shoe ? '_custom' : '')}
                      onChange={(e) => {
                        if (e.target.value === '_custom') return;
                        setEnrichment({ ...enrichment, size_shoe: e.target.value });
                      }}
                      className="w-full rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-goblin-500"
                    >
                      <option value="">Select size…</option>
                      <optgroup label="UK">
                        {[4,5,6,7,8,9,10,11,12,13].map(s => <option key={`UK${s}`} value={`UK ${s}`}>UK {s}</option>)}
                      </optgroup>
                      <optgroup label="EU">
                        {[37,38,39,40,41,42,43,44,45,46,47,48].map(s => <option key={`EU${s}`} value={`EU ${s}`}>EU {s}</option>)}
                      </optgroup>
                      <optgroup label="US">
                        {[5,6,7,8,9,10,11,12,13,14,15].map(s => <option key={`US${s}`} value={`US ${s}`}>US {s}</option>)}
                      </optgroup>
                      {enrichment.size_shoe && !enrichment.size_shoe.match(/^(UK|EU|US) \d+$/) && (
                        <option value="_custom">{enrichment.size_shoe} (custom)</option>
                      )}
                    </select>
                    <Input
                      value={enrichment.size_shoe}
                      onChange={(e) => setEnrichment({ ...enrichment, size_shoe: e.target.value })}
                      placeholder="or type custom (e.g. AU 9)"
                      maxLength={10}
                      className="mt-1 text-xs"
                    />
                  </div>
                </div>
              </div>

              {/* Gift Preferences */}
              <div>
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                  Gift Preferences &amp; Interests
                </label>
                <Textarea
                  value={enrichment.gift_preferences}
                  onChange={(e) => setEnrichment({ ...enrichment, gift_preferences: e.target.value })}
                  placeholder="Tell others what you enjoy, collect, or need — hobbies, interests, things to avoid…"
                  rows={4}
                />
                <p className="text-xs text-gray-500 dark:text-gray-400 mt-1 text-right">
                  {enrichment.gift_preferences.length}/2000
                </p>
              </div>
              <div className="flex items-center gap-3">
                <Button type="submit" loading={enrichmentLoading}>
                  Save Changes
                </Button>
                {enrichmentMessage.text && (
                  <span className={`text-sm ${enrichmentMessage.type === 'success' ? 'text-green-600 dark:text-green-400' : 'text-red-600 dark:text-red-400'}`}>
                    {enrichmentMessage.text}
                  </span>
                )}
              </div>
            </form>
          </CardContent>
        </Card>

        {/* Section: Community */}
        <div className="flex items-center gap-3 pt-2">
          <span className="text-xs font-semibold uppercase tracking-widest text-gray-400 dark:text-gray-500">Community</span>
          <div className="flex-1 h-px bg-gray-200 dark:bg-gray-700" />
        </div>

        {/* Known Issues */}
        <Card>
          <CardHeader>
            <h2 className="text-lg font-semibold">Known Issues &amp; Feature Requests</h2>
            <p className="text-sm text-text-muted mt-0.5">Active bugs and requested features being tracked</p>
          </CardHeader>
          <CardContent>
            {publicBugs.length === 0 ? (
              <p className="text-sm text-text-muted">No open issues right now. 🎉</p>
            ) : (
              <div className="space-y-4">
                {(['bug', 'feature'] as const).map(type => {
                  const items = publicBugs.filter(b => b.report_type === type);
                  if (items.length === 0) return null;
                  return (
                    <div key={type}>
                      <p className="text-xs font-semibold uppercase tracking-wide text-text-muted mb-2">
                        {type === 'bug' ? '🐛 Bugs' : '✨ Feature Requests'}
                      </p>
                      <div className="space-y-2">
                        {items.sort((a, b) => b.vote_count - a.vote_count).map(b => (
                          <div key={b.id} className="flex items-start gap-3 py-2 border-b border-border-subtle last:border-0">
                            {/* Vote button */}
                            <button
                              onClick={() => handleVote(b.id, b.my_vote)}
                              title={b.my_vote ? 'Remove vote' : 'Upvote this'}
                              className={`flex-shrink-0 flex flex-col items-center gap-0.5 px-2 py-1 rounded-lg text-xs font-semibold transition-colors ${
                                b.my_vote
                                  ? 'bg-goblin-100 text-goblin-700 dark:bg-goblin-900/40 dark:text-goblin-400'
                                  : 'bg-gray-100 text-gray-500 dark:bg-gray-800 dark:text-gray-400 hover:bg-goblin-50 dark:hover:bg-goblin-900/20 hover:text-goblin-600 dark:hover:text-goblin-400'
                              }`}
                            >
                              <span>▲</span>
                              <span>{b.vote_count}</span>
                            </button>
                            <div className="flex-1 min-w-0">
                              <p className="text-sm font-medium text-text-primary">
                                {b.title || (b.description.length > 80 ? b.description.slice(0, 80) + '…' : b.description)}
                              </p>
                              {b.title && (
                                <p className="text-xs text-text-muted mt-0.5 line-clamp-2">{b.description}</p>
                              )}
                            </div>
                            <span className={`flex-shrink-0 text-xs px-2 py-0.5 rounded-full font-medium ${
                              b.status === 'in_progress'
                                ? 'bg-yellow-100 text-yellow-700 dark:bg-yellow-900/40 dark:text-yellow-400'
                                : 'bg-gray-100 text-gray-600 dark:bg-gray-800 dark:text-gray-400'
                            }`}>
                              {b.status === 'in_progress' ? 'In Progress' : 'Open'}
                            </span>
                          </div>
                        ))}
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </CardContent>
        </Card>

        {/* Section: Preferences */}
        <div className="flex items-center gap-3 pt-2">
          <span className="text-xs font-semibold uppercase tracking-widest text-gray-400 dark:text-gray-500">Preferences</span>
          <div className="flex-1 h-px bg-gray-200 dark:bg-gray-700" />
        </div>

        {/* Privacy */}
        <Card>
          <CardHeader>
            <h2 className="text-lg font-semibold">Privacy</h2>
          </CardHeader>
          <CardContent>
            <div className="space-y-4">
              {privacyMessage.text && (
                <p className={`text-sm ${privacyMessage.type === 'success' ? 'text-green-600 dark:text-green-400' : 'text-red-600 dark:text-red-400'}`}>
                  {privacyMessage.text}
                </p>
              )}
              <label className="flex items-start gap-3 cursor-pointer">
                <input
                  type="checkbox"
                  checked={profileVisible}
                  onChange={(e) => handleProfileVisibleToggle(e.target.checked)}
                  disabled={privacySaving}
                  className="mt-1 h-4 w-4 rounded border-gray-300 text-goblin-600 focus:ring-goblin-500"
                />
                <div>
                  <p className="text-sm font-medium text-gray-900 dark:text-gray-100">Show my profile to group members</p>
                  <p className="text-xs text-gray-500 dark:text-gray-400">When enabled, group members can click your avatar to see your display name, sizes, and gift preferences. When disabled, your profile is hidden.</p>
                </div>
              </label>
            </div>
          </CardContent>
        </Card>

        {/* Notifications */}
        <Card>
          <CardHeader>
            <h2 className="text-lg font-semibold">Notifications</h2>
          </CardHeader>
          <CardContent>
            <div className="space-y-4">
              {notifMessage.text && (
                <p className={`text-sm ${notifMessage.type === 'success' ? 'text-green-600' : 'text-red-600'}`}>
                  {notifMessage.text}
                </p>
              )}
              <label className="flex items-start gap-3 cursor-pointer">
                <input
                  type="checkbox"
                  checked={notifications.notify_birthday_reminders}
                  onChange={(e) => handleNotificationToggle('notify_birthday_reminders', e.target.checked)}
                  disabled={notifSaving}
                  className="mt-1 h-4 w-4 rounded border-gray-300 text-goblin-600 focus:ring-goblin-500"
                />
                <div>
                  <p className="text-sm font-medium text-gray-900 dark:text-gray-100">Birthday Reminders</p>
                  <p className="text-xs text-gray-500 dark:text-gray-400">Receive an email when a group member's birthday is coming up</p>
                </div>
              </label>
              <label className="flex items-start gap-3 cursor-pointer">
                <input
                  type="checkbox"
                  checked={notifications.notify_list_updates_digest}
                  onChange={(e) => handleNotificationToggle('notify_list_updates_digest', e.target.checked)}
                  disabled={notifSaving}
                  className="mt-1 h-4 w-4 rounded border-gray-300 text-goblin-600 focus:ring-goblin-500"
                />
                <div>
                  <p className="text-sm font-medium text-gray-900 dark:text-gray-100">Daily Wishlist Digest</p>
                  <p className="text-xs text-gray-500 dark:text-gray-400">Receive a daily email when group members add or update items on their wishlists</p>
                </div>
              </label>
              <label className="flex items-start gap-3 cursor-pointer">
                <input
                  type="checkbox"
                  checked={notifications.notify_group_added}
                  onChange={(e) => handleNotificationToggle('notify_group_added', e.target.checked)}
                  disabled={notifSaving}
                  className="mt-1 h-4 w-4 rounded border-gray-300 text-goblin-600 focus:ring-goblin-500"
                />
                <div>
                  <p className="text-sm font-medium text-gray-900 dark:text-gray-100">Group Invitations</p>
                  <p className="text-xs text-gray-500 dark:text-gray-400">Receive a notification when you are added to a group</p>
                </div>
              </label>
              <fieldset className="space-y-3 rounded-lg border border-gray-200 dark:border-gray-700 p-3">
                <legend className="px-1 text-sm font-medium text-gray-900 dark:text-gray-100">Reservation ending soon</legend>
                <p className="text-xs text-gray-500 dark:text-gray-400">
                  Reservations last 7 days. If you haven&apos;t bought the item by then it becomes available to others again. We warn you the day before.
                </p>
                <label className="flex items-start gap-3 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={notifications.notify_reservation_reminders}
                    onChange={(e) => handleNotificationToggle('notify_reservation_reminders', e.target.checked)}
                    disabled={notifSaving}
                    className="mt-1 h-4 w-4 rounded border-gray-300 text-goblin-600 focus:ring-goblin-500"
                  />
                  <div>
                    <p className="text-sm font-medium text-gray-900 dark:text-gray-100">Email</p>
                    <p className="text-xs text-gray-500 dark:text-gray-400">Send me an email the day before</p>
                  </div>
                </label>
                <label className="flex items-start gap-3 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={notifications.notify_reservation_push}
                    onChange={(e) => handleNotificationToggle('notify_reservation_push', e.target.checked)}
                    disabled={notifSaving}
                    className="mt-1 h-4 w-4 rounded border-gray-300 text-goblin-600 focus:ring-goblin-500"
                  />
                  <div>
                    <p className="text-sm font-medium text-gray-900 dark:text-gray-100">Push notification</p>
                    <p className="text-xs text-gray-500 dark:text-gray-400">
                      {isBundledAndroid() ? 'Shows in your in-app bell (remote phone push is unavailable in this build).' : isNativeApp()
                        ? 'Send a notification to this phone the day before. It also shows in your notification bell'
                        : 'Send a notification to the Android app and to browsers where push is turned on. It also shows in your notification bell'}
                    </p>
                  </div>
                </label>
              </fieldset>
            </div>
          </CardContent>
        </Card>

        {isBundledAndroid() ? <Card><CardContent className="space-y-3"><h2 className="font-semibold text-text-primary">Android app connection</h2><p className="text-text-secondary break-all">Server: {nativeServerOrigin()}</p><ChangeServerButton /><p className="text-sm text-text-secondary">This privacy-clean build has no shared push-provider configuration. In-app notifications and your server email preferences still work.</p></CardContent></Card> : isNativeApp() ? <PhonePushCard /> : <BrowserPushCard />}

        {/* Account Info */}
        <Card>
          <CardHeader>
            <h2 className="text-lg font-semibold">Account Information</h2>
          </CardHeader>
          <CardContent>
            <div className="space-y-3 text-sm">
              <div className="flex justify-between">
                <span className="text-gray-600">Account Type</span>
                <span className="font-medium">
                  {user?.is_admin ? '👑 Administrator' : '👤 User'}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-gray-600">Member Since</span>
                <span className="font-medium">
                  {user?.created_at && new Date(user.created_at).toLocaleDateString()}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-gray-600">OAuth Provider</span>
                <span className="font-medium">
                  {user?.oauth_provider || 'None (password login)'}
                </span>
              </div>
            </div>
          </CardContent>
        </Card>

        {/* Sign Out */}
        <Card>
          <CardHeader>
            <h2 className="text-lg font-semibold text-red-600 dark:text-red-400">Sign Out</h2>
          </CardHeader>
          <CardContent>
            <p className="text-sm text-gray-500 dark:text-gray-400 mb-4">
              You'll be signed out of GiftGoblin on this device.
            </p>
            <Button
              variant="danger"
              onClick={() => { logout(); navigate('/login'); }}
            >
              Sign out
            </Button>
          </CardContent>
        </Card>
      </div>

      <Modal
        isOpen={showDisableMfaModal}
        onClose={() => { setShowDisableMfaModal(false); setDisableMfaToken(''); setMessage({ type: '', text: '' }); }}
        title="Disable MFA"
      >
        <p className="text-sm text-text-secondary mb-4">Enter your current MFA code to confirm.</p>
        {message.type === 'error' && message.text && (
          <Alert variant="error" className="mb-4">{message.text}</Alert>
        )}
        <Input
          label="MFA Code"
          value={disableMfaToken}
          onChange={e => setDisableMfaToken(e.target.value)}
          placeholder="123456"
          maxLength={6}
          autoComplete="one-time-code"
          onKeyDown={e => e.key === 'Enter' && handleDisableMfa()}
        />
        <div className="flex gap-3 mt-4">
          <Button variant="secondary" onClick={() => { setShowDisableMfaModal(false); setDisableMfaToken(''); setMessage({ type: '', text: '' }); }}>
            Cancel
          </Button>
          <Button variant="danger" onClick={handleDisableMfa} loading={loading} disabled={!disableMfaToken.trim()}>
            Disable MFA
          </Button>
        </div>
      </Modal>
    </Layout>
  );
}
