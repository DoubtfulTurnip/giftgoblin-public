import { AdminSectionMenu } from '../components/AdminSectionMenu';
import { FetchFailures } from '../components/FetchFailures';
import { useSearchParams } from 'react-router-dom';
import { BackgroundJobs } from '../components/BackgroundJobs';
import { BackupTransfers } from '../components/BackupTransfers';
import { PriceWatchAdmin } from '../components/PriceWatchAdmin';
import React, { useEffect, useState } from 'react';
import { Layout, PageHeader } from '../components/Layout';
import { Card, CardContent, CardHeader, Button, Badge, LoadingSpinner, Alert, Input, UserAvatar } from '../components/ui';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import api from '../services/api';
import { SystemStats, AdminUser, AuthSettings, FetchTierSetting, FetchTierTestResult, FetchTierOrder, Group, GroupMember } from '../types';
import { ManagedSettingsForm, lockedExplanation } from '../components/ManagedSettingsForm';
import { Tooltip } from '../components/Tooltip';

type TabId = 'jobs' | 'overview' | 'users' | 'groups' | 'reports' | 'auth' | 'notifications' | 'backups' | 'developer' | 'links' | 'fetch-failures' | 'fetch-config' | 'price-watch';

const SECTIONS: { group: string; tabs: { id: TabId; label: string }[] }[] = [
  { group: 'Summary', tabs: [{ id: 'overview', label: 'Overview' }] },
  { group: 'People and access', tabs: [{ id: 'users', label: 'Users' }, { id: 'groups', label: 'Groups' }, { id: 'links', label: 'Links' }] },
  { group: 'Configuration', tabs: [{ id: 'auth', label: 'Auth' }, { id: 'notifications', label: 'Notifications' }] },
  { group: 'Operations', tabs: [
    { id: 'backups', label: 'Backups' }, { id: 'jobs', label: 'Background jobs' }, { id: 'price-watch', label: 'Price watching' },
    { id: 'fetch-config', label: 'Fetch tiers' }, { id: 'fetch-failures', label: 'Fetch failures' },
    { id: 'developer', label: 'Developer' },
  ] },
  { group: 'User feedback', tabs: [{ id: 'reports', label: 'Reports' }] },
];
const TABS = SECTIONS.flatMap(group => group.tabs);
type ReadState = { pending: boolean; failed: boolean; updated?: number };

const loadOAuthSettings = () => api.getAdminOAuthSettings();
const saveOAuthSettings = (data: Record<string, string>) => api.updateAdminOAuthSettings(data);
const loadEmailSettings = () => api.getAdminEmailSettings();
const saveEmailSettings = (data: Record<string, string>) => api.updateAdminEmailSettings(data);
const loadPushSettings = () => api.getAdminPushSettings();
const savePushSettings = (data: Record<string, string>) => api.updateAdminPushSettings(data);

function TestEmailButton() {
  const [sending, setSending] = useState(false);
  const [result, setResult] = useState<{ ok: boolean; detail: string } | null>(null);

  const handleSend = async () => {
    setSending(true);
    setResult(null);
    try {
      setResult(await api.sendAdminTestEmail());
    } catch (err: any) {
      setResult({ ok: false, detail: err.response?.data?.detail || 'Could not send the test email.' });
    } finally {
      setSending(false);
    }
  };

  return (
    <>
      <Button type="button" variant="secondary" loading={sending} onClick={handleSend}>
        Send test email
      </Button>
      {result && (
        <span className={`text-xs ${result.ok ? 'text-green-600 dark:text-green-400' : 'text-red-600 dark:text-red-400'}`}>
          {result.ok ? '✓' : '✗'} {result.detail}
        </span>
      )}
    </>
  );
}

function TestPushButton() {
  const [sending, setSending] = useState(false);
  const [result, setResult] = useState<{ ok: boolean; detail: string } | null>(null);

  const handleSend = async () => {
    setSending(true);
    setResult(null);
    try {
      setResult(await api.sendAdminTestPush());
    } catch (err: any) {
      setResult({ ok: false, detail: err.response?.data?.detail || 'Could not send the test notification.' });
    } finally {
      setSending(false);
    }
  };

  return (
    <>
      <Button type="button" variant="secondary" loading={sending} onClick={handleSend}>
        Send test notification
      </Button>
      {result && (
        <span className={`text-xs ${result.ok ? 'text-green-600 dark:text-green-400' : 'text-red-600 dark:text-red-400'}`}>
          {result.ok ? '✓' : '✗'} {result.detail}
        </span>
      )}
    </>
  );
}

const TIMEZONES = [
  { value: 'Pacific/Auckland', label: 'Pacific/Auckland (NZST, UTC+12)' },
  { value: 'Pacific/Chatham', label: 'Pacific/Chatham (NZCT, UTC+12:45)' },
  { value: 'Australia/Sydney', label: 'Australia/Sydney (AEST, UTC+10)' },
  { value: 'Australia/Melbourne', label: 'Australia/Melbourne (AEST, UTC+10)' },
  { value: 'Australia/Brisbane', label: 'Australia/Brisbane (AEST, UTC+10)' },
  { value: 'Australia/Adelaide', label: 'Australia/Adelaide (ACST, UTC+9:30)' },
  { value: 'Australia/Perth', label: 'Australia/Perth (AWST, UTC+8)' },
  { value: 'Asia/Tokyo', label: 'Asia/Tokyo (JST, UTC+9)' },
  { value: 'Asia/Shanghai', label: 'Asia/Shanghai (CST, UTC+8)' },
  { value: 'Asia/Singapore', label: 'Asia/Singapore (SGT, UTC+8)' },
  { value: 'Asia/Kolkata', label: 'Asia/Kolkata (IST, UTC+5:30)' },
  { value: 'Asia/Dubai', label: 'Asia/Dubai (GST, UTC+4)' },
  { value: 'Europe/Moscow', label: 'Europe/Moscow (MSK, UTC+3)' },
  { value: 'Africa/Johannesburg', label: 'Africa/Johannesburg (SAST, UTC+2)' },
  { value: 'Europe/Berlin', label: 'Europe/Berlin (CET, UTC+1)' },
  { value: 'Europe/Paris', label: 'Europe/Paris (CET, UTC+1)' },
  { value: 'Europe/Amsterdam', label: 'Europe/Amsterdam (CET, UTC+1)' },
  { value: 'Europe/Rome', label: 'Europe/Rome (CET, UTC+1)' },
  { value: 'Europe/Madrid', label: 'Europe/Madrid (CET, UTC+1)' },
  { value: 'Europe/London', label: 'Europe/London (GMT/BST, UTC+0/+1)' },
  { value: 'Atlantic/Reykjavik', label: 'Atlantic/Reykjavik (GMT, UTC+0)' },
  { value: 'America/Sao_Paulo', label: 'America/Sao_Paulo (BRT, UTC-3)' },
  { value: 'America/Halifax', label: 'America/Halifax (AST, UTC-4)' },
  { value: 'America/New_York', label: 'America/New_York (EST, UTC-5)' },
  { value: 'America/Chicago', label: 'America/Chicago (CST, UTC-6)' },
  { value: 'America/Denver', label: 'America/Denver (MST, UTC-7)' },
  { value: 'America/Phoenix', label: 'America/Phoenix (MST, UTC-7)' },
  { value: 'America/Los_Angeles', label: 'America/Los_Angeles (PST, UTC-8)' },
  { value: 'America/Anchorage', label: 'America/Anchorage (AKST, UTC-9)' },
  { value: 'Pacific/Honolulu', label: 'Pacific/Honolulu (HST, UTC-10)' },
  { value: 'UTC', label: 'UTC (UTC+0)' },
];

const CURRENCIES = [
  { value: 'NZD', label: 'NZD — New Zealand Dollar' },
  { value: 'AUD', label: 'AUD — Australian Dollar' },
  { value: 'GBP', label: 'GBP — British Pound' },
  { value: 'USD', label: 'USD — US Dollar' },
  { value: 'CAD', label: 'CAD — Canadian Dollar' },
  { value: 'EUR', label: 'EUR — Euro' },
  { value: 'JPY', label: 'JPY — Japanese Yen' },
  { value: 'CNY', label: 'CNY — Chinese Yuan' },
  { value: 'SGD', label: 'SGD — Singapore Dollar' },
  { value: 'INR', label: 'INR — Indian Rupee' },
  { value: 'ZAR', label: 'ZAR — South African Rand' },
  { value: 'SEK', label: 'SEK — Swedish Krona' },
  { value: 'NOK', label: 'NOK — Norwegian Krone' },
  { value: 'DKK', label: 'DKK — Danish Krone' },
  { value: 'CHF', label: 'CHF — Swiss Franc' },
  { value: 'BRL', label: 'BRL — Brazilian Real' },
  { value: 'AED', label: 'AED — UAE Dirham' },
];

const COUNTRIES = [
  { value: 'NZ', label: 'New Zealand' },
  { value: 'AU', label: 'Australia' },
  { value: 'GB', label: 'United Kingdom' },
  { value: 'US', label: 'United States' },
  { value: 'CA', label: 'Canada' },
  { value: 'DE', label: 'Germany' },
  { value: 'FR', label: 'France' },
  { value: 'IT', label: 'Italy' },
  { value: 'ES', label: 'Spain' },
  { value: 'NL', label: 'Netherlands' },
  { value: 'JP', label: 'Japan' },
  { value: 'CN', label: 'China' },
  { value: 'SG', label: 'Singapore' },
  { value: 'IN', label: 'India' },
  { value: 'ZA', label: 'South Africa' },
  { value: 'SE', label: 'Sweden' },
  { value: 'NO', label: 'Norway' },
  { value: 'DK', label: 'Denmark' },
  { value: 'CH', label: 'Switzerland' },
  { value: 'BR', label: 'Brazil' },
  { value: 'AE', label: 'United Arab Emirates' },
];

export function AdminPage() {
  const { user } = useAuth();
  const { addToast } = useToast();
  const [params, setParams] = useSearchParams();
  const section = params.get('section');
  const activeTab = section === 'email' ? 'notifications'
    : section === 'errors' || section === 'fetch-log' ? 'fetch-failures'
    : TABS.find(t => t.id === section)?.id ?? 'overview';
  const setActiveTab = (id: TabId) => setParams(previous => {
    const next = new URLSearchParams(previous);
    next.set('section', id);
    next.delete('activity');
    return next;
  });
  useEffect(() => {
    if (section !== 'email') return;
    const next = new URLSearchParams(params);
    next.set('section', 'notifications');
    setParams(next, { replace: true });
  }, [section, params, setParams]);
  const [reads, setReads] = useState<Record<string, ReadState>>({});
  const generations = React.useRef<Record<string, number>>({});

  const [stats, setStats] = useState<SystemStats | null>(null);
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [backups, setBackups] = useState<{ filename: string; size: number; created_at: string; origin?: string; pinned?: boolean; verified_at?: string | null }[]>([]);
  const [message, setMessage] = useState<{ type: 'success' | 'error' | 'info'; text: string }>({ type: 'info', text: '' });
  const [backupLoading, setBackupLoading] = useState(false);
  const [backupSchedule, setBackupSchedule] = useState<string>('');
  const [restoring, setRestoring] = useState<string | null>(null);
  const [backupScheduleSaving, setBackupScheduleSaving] = useState(false);
  const [authSettings, setAuthSettings] = useState<AuthSettings | null>(null);
  const [authSaving, setAuthSaving] = useState(false);

  // Groups state
  const [groups, setGroups] = useState<Group[]>([]);
  const [expandedGroup, setExpandedGroup] = useState<number | null>(null);
  const [groupMembers, setGroupMembers] = useState<Record<number, GroupMember[]>>({});
  const [newGroupName, setNewGroupName] = useState('');
  const [newGroupDesc, setNewGroupDesc] = useState('');
  const [groupCreating, setGroupCreating] = useState(false);
  const [addMemberUserId, setAddMemberUserId] = useState<Record<number, string>>({});
  const [devMode, setDevMode] = useState<{achievement_dev_mode: boolean} | null>(null);

  // Bug reports state
  const [bugReports, setBugReports] = useState<any[]>([]);
  const [bugFilter, setBugFilter] = useState('');
  const [bugSort, setBugSort] = useState<'created_at' | 'votes'>('created_at');
  const [resolutionDraft, setResolutionDraft] = useState<Record<number, { note: string; saving: boolean }>>({});

  // Links tab state
  const [guestShares, setGuestShares] = useState<any[]>([]);
  const [guestClaims, setGuestClaims] = useState<any[]>([]);
  const [inviteLinks, setInviteLinks] = useState<any[]>([]);
  const [expandedShareId, setExpandedShareId] = useState<number | null>(null);
  const [linksSubTab, setLinksSubTab] = useState<'guest' | 'invites'>('guest');

  // Fetch tier config tab state
  const [fetchSettings, setFetchSettings] = useState<FetchTierSetting[] | null>(null);
  const [fetchSettingsSaving, setFetchSettingsSaving] = useState(false);
  const [fetchSettingsDraft, setFetchSettingsDraft] = useState<Record<string, string>>({});
  const [fetchSettingsClear, setFetchSettingsClear] = useState<Record<string, boolean>>({});
  const [fetchTierTesting, setFetchTierTesting] = useState<Record<string, boolean>>({});
  const [fetchTierTestResults, setFetchTierTestResults] = useState<Record<string, FetchTierTestResult | null>>({});
  const [fetchTierOrder, setFetchTierOrder] = useState<FetchTierOrder | null>(null);
  const [fetchTierOrderSaving, setFetchTierOrderSaving] = useState(false);

  // Users tab state
  const [selectedUser, setSelectedUser] = useState<AdminUser | null>(null);
  const [editForm, setEditForm] = useState({
    full_name: '',
    birthday: '',
    timezone: '',
    country_code: '',
    preferred_currency: '',
    avatar_url: '',
  });
  const [editSaving, setEditSaving] = useState(false);
  const [editMsg, setEditMsg] = useState({ type: '', text: '' });

  async function load<T>(key: string, request: Promise<T>, apply: (value: T) => void) {
    const version = (generations.current[key] ?? 0) + 1;
    generations.current[key] = version;
    setReads(prev => ({ ...prev, [key]: { ...prev[key], pending: true, failed: false } }));
    try {
      const data = await request;
      if (generations.current[key] !== version) return;
      apply(data);
      setReads(prev => ({ ...prev, [key]: { pending: false, failed: false, updated: Date.now() } }));
    } catch {
      if (generations.current[key] !== version) return;
      setReads(prev => ({ ...prev, [key]: { ...prev[key], pending: false, failed: true } }));
    }
  }

  const reportKey = `reports/${bugFilter}/${bugSort}`;
  const [shownReportKey, setShownReportKey] = useState('');
  const reportParams: Record<string, string> = { sort_by: bugSort };
  if (bugFilter === 'bug' || bugFilter === 'feature') reportParams.report_type = bugFilter;
  else if (bugFilter) reportParams.status = bugFilter;

  const requests: Record<string, () => Promise<void>> = {
    overview: () => load('overview', api.getSystemStats(), setStats),
    users: () => load('users', api.getAdminUsers(), setUsers),
    groups: () => load('groups', api.getAdminGroups(), setGroups),
    backups: () => load('backups', api.listBackups(), data => setBackups(data.backups)),
    schedule: () => load('schedule', api.axios.get('/api/admin/settings/backup-schedule'), r => setBackupSchedule(r.data.backup_schedule)),
    auth: () => load('auth', api.getAdminAuthSettings(), setAuthSettings),
    developer: () => load('developer', api.axios.get('/api/admin/dev-mode'), r => setDevMode(r.data)),
    'guest shares': () => load('guest shares', api.getAdminGuestShares(), setGuestShares),
    'guest claims': () => load('guest claims', api.getAdminGuestClaims(), setGuestClaims),
    invitations: () => load('invitations', api.getAdminInviteLinks(), setInviteLinks),
    'tier order': () => load('tier order', api.getAdminFetchTierOrder(), setFetchTierOrder),
    'tier settings': () => load('tier settings', api.getAdminFetchSettings(), data => {
      setFetchSettings(data);
      setFetchSettingsDraft(Object.fromEntries(data.map(s => [s.key, s.admin_value || ''])));
      setFetchSettingsClear({});
      setFetchTierTestResults({});
    }),
    [reportKey]: () => load(reportKey, api.axios.get('/api/admin/bugs', { params: reportParams }), r => {
      setBugReports(r.data);
      setShownReportKey(reportKey);
    }),
  };
  const sectionReads: Record<TabId, string[]> = {
    overview: ['overview'], users: ['users'], groups: ['groups', 'users'], links: ['guest shares', 'guest claims', 'invitations'],
    notifications: [], jobs: [], 'price-watch': [], auth: ['auth'], backups: ['backups', 'schedule'], developer: ['developer'],
    'fetch-config': ['tier order', 'tier settings'], 'fetch-failures': [], reports: [reportKey],
  };
  useEffect(() => {
    if (!user?.is_admin) return;
    const keys = sectionReads[activeTab];
    keys.forEach(key => void requests[key]());
    return () => {
      keys.forEach(key => { generations.current[key] = (generations.current[key] ?? 0) + 1; });
    };
  }, [activeTab, user?.id, user?.is_admin, reportKey]);

  const reloadArchives = requests.backups;
  const firstLoad = (key: string) => !reads[key]?.updated && !reads[key]?.failed;
  const unavailable = (key: string, empty: string) =>
    reads[key]?.failed ? 'Unavailable' : firstLoad(key) ? 'Loading…' : empty;

  const selectUser = (u: AdminUser) => {
    setSelectedUser(u);
    setEditForm({
      full_name: u.full_name || '',
      birthday: u.birthday || '',
      timezone: u.timezone || '',
      country_code: u.country_code || '',
      preferred_currency: u.preferred_currency || '',
      avatar_url: u.avatar_url || '',
    });
    setEditMsg({ type: '', text: '' });
  };

  const handleSaveProfile = async () => {
    if (!selectedUser) return;
    setEditSaving(true);
    setEditMsg({ type: '', text: '' });
    try {
      await api.adminUpdateUserProfile(selectedUser.id, {
        full_name: editForm.full_name,
        birthday: editForm.birthday,
        timezone: editForm.timezone,
        country_code: editForm.country_code,
        preferred_currency: editForm.preferred_currency,
        avatar_url: editForm.avatar_url,
      });
      // Refresh user list and update selected user
      const updated = await api.getAdminUsers();
      setUsers(updated);
      const refreshed = updated.find(u => u.id === selectedUser.id);
      if (refreshed) setSelectedUser(refreshed);
      addToast({ icon: '✓', message: 'Profile updated successfully.', label: '' });
    } catch (err: any) {
      setEditMsg({ type: 'error', text: err.response?.data?.detail || 'Failed to update profile' });
    } finally {
      setEditSaving(false);
    }
  };

  const handleActivate = async (userId: number) => {
    try {
      await api.activateUser(userId);
      const updated = await api.getAdminUsers();
      setUsers(updated);
      if (selectedUser?.id === userId) setSelectedUser(updated.find(u => u.id === userId) || null);
      addToast({ icon: '✓', message: 'User activated successfully!', label: '' });
    } catch (err: any) {
      setMessage({ type: 'error', text: err.response?.data?.detail || 'Failed to activate user' });
    }
  };

  const handleDeactivate = async (userId: number) => {
    if (!confirm('Are you sure you want to deactivate this user?')) return;
    try {
      await api.deactivateUser(userId);
      const updated = await api.getAdminUsers();
      setUsers(updated);
      if (selectedUser?.id === userId) setSelectedUser(updated.find(u => u.id === userId) || null);
      addToast({ icon: '✓', message: 'User deactivated successfully!', label: '' });
    } catch (err: any) {
      setMessage({ type: 'error', text: err.response?.data?.detail || 'Failed to deactivate user' });
    }
  };

  const handleScheduleTour = async (userId: number) => {
    try {
      await api.scheduleUserTour(userId);
      const updated = await api.getAdminUsers();
      setUsers(updated);
      if (selectedUser?.id === userId) setSelectedUser(updated.find(u => u.id === userId) || null);
      addToast({ icon: '✓', message: 'The tour will start the next time they sign in.', label: '' });
    } catch (err: any) {
      setMessage({ type: 'error', text: err.response?.data?.detail || 'Failed to schedule the tour' });
    }
  };

  const handleMakeAdmin = async (userId: number) => {
    if (!confirm('Are you sure you want to make this user an admin?')) return;
    try {
      await api.makeAdmin(userId);
      const updated = await api.getAdminUsers();
      setUsers(updated);
      if (selectedUser?.id === userId) setSelectedUser(updated.find(u => u.id === userId) || null);
      addToast({ icon: '✓', message: 'User promoted to admin!', label: '' });
    } catch (err: any) {
      setMessage({ type: 'error', text: err.response?.data?.detail || 'Failed to make user admin' });
    }
  };

  const handleCreateBackup = async () => {
    setBackupLoading(true);
    try {
      const result = await api.createBackup();
      addToast({ icon: '💾', message: `Backup created: ${result.filename}`, label: '' });
      await reloadArchives();
    } catch (err: any) {
      setMessage({ type: 'error', text: err.response?.data?.detail || 'Failed to create backup' });
    } finally {
      setBackupLoading(false);
    }
  };

  const handleSaveAuthSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!authSettings) return;
    setAuthSaving(true);
    try {
      const updated = await api.updateAdminAuthSettings(authSettings);
      setAuthSettings(updated);
      addToast({ icon: '✓', message: 'Authentication settings updated successfully!', label: '' });
    } catch (err: any) {
      setMessage({ type: 'error', text: err.response?.data?.detail || 'Failed to update authentication settings' });
    } finally {
      setAuthSaving(false);
    }
  };

  const handleSaveFetchSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    setFetchSettingsSaving(true);
    try {
      const payload: Record<string, string> = { ...fetchSettingsDraft };
      Object.entries(fetchSettingsClear).forEach(([key, shouldClear]) => {
        if (shouldClear) payload[`${key}__clear`] = '1';
      });
      const updated = await api.updateAdminFetchSettings(payload);
      setFetchSettings(updated);
      setFetchSettingsDraft(Object.fromEntries(updated.map(s => [s.key, s.admin_value || ''])));
      setFetchSettingsClear({});
      addToast({ icon: '✓', message: 'Fetch tier settings updated successfully!', label: '' });
    } catch (err: any) {
      setMessage({ type: 'error', text: err.response?.data?.detail || 'Failed to update fetch tier settings' });
    } finally {
      setFetchSettingsSaving(false);
    }
  };

  const handleTestFetchTier = async (group: string) => {
    if (!fetchSettings) return;
    const urlSetting = fetchSettings.find(s => s.group === group && s.kind === 'url');
    const secretSetting = fetchSettings.find(s => s.group === group && s.secret);
    if (!urlSetting) return;

    const url = urlSetting.locked ? (urlSetting.env_value || '') : (fetchSettingsDraft[urlSetting.key] ?? '');
    const secret = secretSetting && !secretSetting.locked
      ? (fetchSettingsDraft[secretSetting.key] || undefined)
      : undefined;

    setFetchTierTesting(prev => ({ ...prev, [group]: true }));
    setFetchTierTestResults(prev => ({ ...prev, [group]: null }));
    try {
      const result = await api.testAdminFetchTier(group, url, secret);
      setFetchTierTestResults(prev => ({ ...prev, [group]: result }));
    } catch (err: any) {
      setFetchTierTestResults(prev => ({
        ...prev,
        [group]: { ok: false, detail: err.response?.data?.detail || 'Test request failed' },
      }));
    } finally {
      setFetchTierTesting(prev => ({ ...prev, [group]: false }));
    }
  };

  const handleMoveFetchTier = (index: number, direction: -1 | 1) => {
    setFetchTierOrder(prev => {
      if (!prev) return prev;
      const target = index + direction;
      if (target < 0 || target >= prev.order.length) return prev;
      const order = [...prev.order];
      [order[index], order[target]] = [order[target], order[index]];
      return { ...prev, order };
    });
  };

  const handleSaveFetchTierOrder = async () => {
    if (!fetchTierOrder) return;
    setFetchTierOrderSaving(true);
    try {
      const updated = await api.updateAdminFetchTierOrder(fetchTierOrder.order);
      setFetchTierOrder(updated);
      addToast({ icon: '✓', message: 'Fetch tier order updated successfully!', label: '' });
    } catch (err: any) {
      setMessage({ type: 'error', text: err.response?.data?.detail || 'Failed to update fetch tier order' });
    } finally {
      setFetchTierOrderSaving(false);
    }
  };

  const handleCreateGroup = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newGroupName.trim()) return;
    setGroupCreating(true);
    try {
      await api.createGroup(newGroupName.trim(), newGroupDesc.trim() || undefined);
      setNewGroupName('');
      setNewGroupDesc('');
      const updated = await api.getAdminGroups();
      setGroups(updated);
      addToast({ icon: '✓', message: 'Group created.', label: '' });
    } catch (err: any) {
      setMessage({ type: 'error', text: err.response?.data?.detail || 'Failed to create group' });
    } finally {
      setGroupCreating(false);
    }
  };

  const handleDeleteGroup = async (groupId: number, groupName: string) => {
    if (!confirm(`Delete group "${groupName}"? All memberships will be removed.`)) return;
    try {
      await api.deleteGroup(groupId);
      setGroups(g => g.filter(x => x.id !== groupId));
      if (expandedGroup === groupId) setExpandedGroup(null);
      addToast({ icon: '✓', message: 'Group deleted.', label: '' });
    } catch (err: any) {
      setMessage({ type: 'error', text: err.response?.data?.detail || 'Failed to delete group' });
    }
  };

  const toggleGroupExpand = async (groupId: number) => {
    if (expandedGroup === groupId) {
      setExpandedGroup(null);
      return;
    }
    setExpandedGroup(groupId);
    if (!groupMembers[groupId]) {
      try {
        const members = await api.getGroupMembers(groupId);
        setGroupMembers(prev => ({ ...prev, [groupId]: members }));
      } catch {
        setMessage({ type: 'error', text: 'Failed to load group members' });
      }
    }
  };

  const handleAddMember = async (groupId: number) => {
    const raw = addMemberUserId[groupId];
    const uid = parseInt(raw);
    if (!uid) return;
    try {
      await api.addGroupMember(groupId, uid);
      setAddMemberUserId(prev => ({ ...prev, [groupId]: '' }));
      const members = await api.getGroupMembers(groupId);
      setGroupMembers(prev => ({ ...prev, [groupId]: members }));
      const updated = await api.getAdminGroups();
      setGroups(updated);
    } catch (err: any) {
      setMessage({ type: 'error', text: err.response?.data?.detail || 'Failed to add member' });
    }
  };

  const handleRemoveMember = async (groupId: number, userId: number) => {
    try {
      await api.removeGroupMember(groupId, userId);
      setGroupMembers(prev => ({
        ...prev,
        [groupId]: (prev[groupId] || []).filter(m => m.user_id !== userId),
      }));
      const updated = await api.getAdminGroups();
      setGroups(updated);
    } catch (err: any) {
      setMessage({ type: 'error', text: err.response?.data?.detail || 'Failed to remove member' });
    }
  };

  const formatBytes = (bytes: number) => {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  };

  if (!user?.is_admin) {
    return (
      <Layout>
        <div className="text-center py-12">
          <span className="text-6xl">🔒</span>
          <h2 className="mt-4 text-xl font-semibold">Access Denied</h2>
          <p className="text-gray-600 mt-2">You need administrator privileges to view this page.</p>
        </div>
      </Layout>
    );
  }

  const selectClass = "w-full rounded-md border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-800 text-gray-900 dark:text-gray-100 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-goblin-500";

  return (
    <Layout>
      <PageHeader title="Admin Panel" subtitle="System management and monitoring" />

      {message.text && (
        <Alert variant={message.type} className="mb-4">
          {message.text}
          <button onClick={() => setMessage({ type: 'info', text: '' })} className="ml-2 underline">
            Dismiss
          </button>
        </Alert>
      )}

      <nav aria-label="Administration sections" className="mb-6 border-b border-border pb-4">
        <AdminSectionMenu sections={SECTIONS} active={activeTab} onSelect={setActiveTab} />
        <div className="hidden sm:flex flex-wrap gap-4">
          {SECTIONS.map(({ group, tabs }) => <div key={group}>
            <p className="text-xs text-text-secondary mb-1">{group}</p>
            <div className="flex flex-wrap gap-1">
              {tabs.map(tab => <button key={tab.id} aria-current={activeTab === tab.id ? 'page' : undefined}
                onClick={() => setActiveTab(tab.id)}
                className={`min-h-[44px] px-3 rounded-lg text-sm ${activeTab === tab.id ? 'bg-goblin-700 text-white' : 'bg-surface-raised hover:bg-surface-overlay'}`}>
                {tab.label}
              </button>)}
            </div>
          </div>)}
        </div>
      </nav>
      {sectionReads[activeTab].map(key => {
        const state = reads[key];
        const name = key === reportKey ? 'reports' : key;
        return <p key={key} role={state?.failed ? 'alert' : 'status'} className="mb-2 text-sm text-text-secondary">
          {state?.failed ? `Could not refresh ${name}. ` : !state || state.pending ? `Loading ${name}… ` : ''}
          {state?.updated && <>Last updated ({name}) <time dateTime={new Date(state.updated).toISOString()}>{new Date(state.updated).toLocaleString()}</time>. </>}
          {state?.failed && <button className="underline min-h-[44px]" onClick={() => void requests[key]()} aria-label={`Retry ${name}`}>Retry</button>}
        </p>;
      })}

      {activeTab === 'jobs' && <BackgroundJobs />}
      {/* ── Overview tab ── */}
      {activeTab === 'overview' && (
        <div className="space-y-6">
          {stats && (
            <>
              {/* Users section */}
              <div>
                <h2 className="text-sm font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wide mb-3">Users</h2>
                <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
                  <Card>
                    <CardContent className="p-4">
                      <div className="flex items-center justify-between">
                        <div>
                          <div className="text-2xl font-bold text-goblin-600">{stats.total_users}</div>
                          <div className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">Total Users</div>
                        </div>
                        <span className="text-2xl">👥</span>
                      </div>
                    </CardContent>
                  </Card>
                  <Card>
                    <CardContent className="p-4">
                      <div className="flex items-center justify-between">
                        <div>
                          <div className="text-2xl font-bold text-green-600 dark:text-green-400">{stats.active_users}</div>
                          <div className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">Active</div>
                        </div>
                        <span className="text-2xl">✅</span>
                      </div>
                    </CardContent>
                  </Card>
                  <Card>
                    <CardContent className="p-4">
                      <div className="flex items-center justify-between">
                        <div>
                          <div className="text-2xl font-bold text-purple-600 dark:text-purple-400">{stats.admin_users}</div>
                          <div className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">Admins</div>
                        </div>
                        <span className="text-2xl">🔐</span>
                      </div>
                    </CardContent>
                  </Card>
                </div>
              </div>

              {/* Content section */}
              <div>
                <h2 className="text-sm font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wide mb-3">Content</h2>
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                  <Card>
                    <CardContent className="p-4">
                      <div className="flex items-center justify-between">
                        <div>
                          <div className="text-2xl font-bold text-blue-600 dark:text-blue-400">{stats.total_wishlists}</div>
                          <div className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">Wishlists</div>
                        </div>
                        <span className="text-2xl">📋</span>
                      </div>
                    </CardContent>
                  </Card>
                  <Card>
                    <CardContent className="p-4">
                      <div className="flex items-center justify-between">
                        <div>
                          <div className="text-2xl font-bold text-orange-600 dark:text-orange-400">{stats.total_items}</div>
                          <div className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">Items</div>
                        </div>
                        <span className="text-2xl">🎁</span>
                      </div>
                    </CardContent>
                  </Card>
                  <Card>
                    <CardContent className="p-4">
                      <div className="flex items-center justify-between">
                        <div>
                          <div className="text-2xl font-bold text-green-600 dark:text-green-400">{stats.purchased_items}</div>
                          <div className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">Purchased</div>
                        </div>
                        <span className="text-2xl">🛍️</span>
                      </div>
                    </CardContent>
                  </Card>
                  <Card>
                    <CardContent className="p-4">
                      <div className="flex items-center justify-between">
                        <div>
                          <div className="text-2xl font-bold text-yellow-600 dark:text-yellow-400">{stats.total_achievements_earned}</div>
                          <div className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">Achievements</div>
                        </div>
                        <span className="text-2xl">🏆</span>
                      </div>
                    </CardContent>
                  </Card>
                </div>
              </div>

              {/* Activity section */}
              <div>
                <h2 className="text-sm font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wide mb-3">Activity</h2>
                <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
                  <Card>
                    <CardContent className="p-4">
                      <div className="flex items-center justify-between">
                        <div>
                          <div className="text-2xl font-bold text-indigo-600 dark:text-indigo-400">{stats.total_groups}</div>
                          <div className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">Groups</div>
                        </div>
                        <span className="text-2xl">🧑‍🤝‍🧑</span>
                      </div>
                    </CardContent>
                  </Card>
                  <Card>
                    <CardContent className="p-4">
                      <div className="flex items-center justify-between">
                        <div>
                          <div className="text-2xl font-bold text-red-600 dark:text-red-400">{stats.secret_santa_events}</div>
                          <div className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">Secret Santa events</div>
                        </div>
                        <span className="text-2xl">🎅</span>
                      </div>
                    </CardContent>
                  </Card>
                  <Card>
                    <CardContent className="p-4">
                      <div className="flex items-center justify-between">
                        <div>
                          <div className="text-2xl font-bold text-teal-600 dark:text-teal-400">{stats.active_reservations}</div>
                          <div className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">Active reservations</div>
                        </div>
                        <span className="text-2xl">🤫</span>
                      </div>
                    </CardContent>
                  </Card>
                </div>
              </div>

            </>
          )}
        </div>
      )}

      {/* ── Users tab ── */}
      {activeTab === 'users' && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {/* Left: user list */}
          <Card>
            <CardHeader>
              <h2 className="text-lg font-semibold">All Users</h2>
              <p className="text-sm text-gray-500 dark:text-gray-400 mt-1">Click a user to edit their profile.</p>
            </CardHeader>
            <CardContent className="p-0">
              <div className="divide-y divide-gray-100 dark:divide-gray-700 max-h-[60vh] overflow-y-auto">
                {users.map((u) => (
                  <button
                    aria-pressed={selectedUser?.id === u.id}
                    key={u.id}
                    onClick={() => selectUser(u)}
                    className={`w-full text-left flex items-center gap-3 px-4 py-3 transition-colors ${
                      selectedUser?.id === u.id
                        ? 'bg-goblin-50 dark:bg-goblin-900/30 border-l-2 border-goblin-600'
                        : 'hover:bg-gray-50 dark:hover:bg-gray-700/50'
                    }`}
                  >
                    <UserAvatar
                      avatarUrl={u.avatar_url}
                      email={u.email}
                      name={u.full_name || u.username}
                      size="sm"
                    />
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-1.5 flex-wrap">
                        <span className="font-medium text-sm">{u.username}</span>
                        {u.is_admin && <Badge variant="success">Admin</Badge>}
                        {!u.is_active && <Badge variant="danger">Inactive</Badge>}
                      </div>
                      <div className="text-xs text-gray-500 dark:text-gray-400 truncate">{u.email}</div>
                    </div>
                  </button>
                ))}
              </div>
            </CardContent>
          </Card>

          {/* Right: edit panel */}
          <Card>
            <CardHeader>
              <h2 className="text-lg font-semibold">
                {selectedUser ? `Edit — ${selectedUser.username}` : 'User Details'}
              </h2>
            </CardHeader>
            <CardContent>
              {!selectedUser ? (
                <div className="text-center py-12 text-gray-400">
                  <span className="text-4xl">👈</span>
                  <p className="mt-2 text-sm">Select a user from the list to edit their profile.</p>
                </div>
              ) : (
                <div className="space-y-4">
                  {editMsg.type === 'error' && editMsg.text && (
                    <Alert variant="error" className="text-sm py-2">
                      {editMsg.text}
                    </Alert>
                  )}

                  {/* Avatar preview */}
                  {editForm.avatar_url && (
                    <div className="flex justify-center">
                      <img
                        src={editForm.avatar_url}
                        alt="Avatar preview"
                        className="w-16 h-16 rounded-full object-cover border-2 border-goblin-300 dark:border-goblin-600"
                        onError={(e) => { (e.target as HTMLImageElement).style.display = 'none'; }}
                      />
                    </div>
                  )}

                  <Input
                    label="Full Name"
                    value={editForm.full_name}
                    onChange={(e) => setEditForm({ ...editForm, full_name: e.target.value })}
                    placeholder="Jane Smith"
                  />

                  <div>
                    <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Birthday</label>
                    <input
                      type="date"
                      value={editForm.birthday}
                      onChange={(e) => setEditForm({ ...editForm, birthday: e.target.value })}
                      className={selectClass}
                    />
                  </div>

                  <div>
                    <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Timezone</label>
                    <select
                      value={editForm.timezone}
                      onChange={(e) => setEditForm({ ...editForm, timezone: e.target.value })}
                      className={selectClass}
                    >
                      <option value="">— Not set —</option>
                      {TIMEZONES.map(tz => (
                        <option key={tz.value} value={tz.value}>{tz.label}</option>
                      ))}
                    </select>
                  </div>

                  <div>
                    <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Country</label>
                    <select
                      value={editForm.country_code}
                      onChange={(e) => setEditForm({ ...editForm, country_code: e.target.value })}
                      className={selectClass}
                    >
                      <option value="">— Not set —</option>
                      {COUNTRIES.map(c => (
                        <option key={c.value} value={c.value}>{c.label}</option>
                      ))}
                    </select>
                  </div>

                  <div>
                    <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Preferred Currency</label>
                    <select
                      value={editForm.preferred_currency}
                      onChange={(e) => setEditForm({ ...editForm, preferred_currency: e.target.value })}
                      className={selectClass}
                    >
                      <option value="">— Not set —</option>
                      {CURRENCIES.map(c => (
                        <option key={c.value} value={c.value}>{c.label}</option>
                      ))}
                    </select>
                  </div>

                  <Input
                    label="Avatar URL"
                    value={editForm.avatar_url}
                    onChange={(e) => setEditForm({ ...editForm, avatar_url: e.target.value })}
                    placeholder="https://example.com/avatar.jpg"
                  />

                  <Button onClick={handleSaveProfile} loading={editSaving} className="w-full">
                    Save Profile
                  </Button>

                  <div className="pt-3 border-t border-gray-200 dark:border-gray-700 space-y-1">
                    <Button size="sm" variant="secondary" disabled={Boolean((selectedUser as any).tour_pending)} onClick={() => handleScheduleTour(selectedUser.id)}>
                      🧭 Show tour at next login
                    </Button>
                    {Boolean((selectedUser as any).tour_pending) && (
                      <p className="text-xs text-text-secondary">The tour is already queued for their next sign in.</p>
                    )}
                  </div>

                  {/* Account actions */}
                  {selectedUser.id !== user?.id && (
                    <div className="pt-3 border-t border-gray-200 dark:border-gray-700 flex flex-wrap gap-2">
                      {!selectedUser.is_admin && (
                        <Button size="sm" variant="ghost" onClick={() => handleMakeAdmin(selectedUser.id)}>
                          👑 Make Admin
                        </Button>
                      )}
                      {selectedUser.is_active ? (
                        <Button size="sm" variant="ghost" onClick={() => handleDeactivate(selectedUser.id)}
                          className="text-red-600 hover:text-red-700">
                          🚫 Deactivate
                        </Button>
                      ) : (
                        <Button size="sm" variant="ghost" onClick={() => handleActivate(selectedUser.id)}
                          className="text-green-600 hover:text-green-700">
                          ✅ Activate
                        </Button>
                      )}
                    </div>
                  )}
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      )}

      {/* ── Groups tab ── */}
      {activeTab === 'groups' && (
        <Card>
          <CardHeader>
            <h2 className="text-lg font-semibold">User Groups</h2>
            <p className="text-sm text-gray-500 dark:text-gray-400 mt-1">
              Users can only see public wishlists from people who share at least one group with them.
            </p>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleCreateGroup} className="flex flex-col sm:flex-row gap-2 mb-4">
              <Input
                value={newGroupName}
                onChange={(e) => setNewGroupName(e.target.value)}
                placeholder="Group name"
                className="flex-1"
              />
              <Input
                value={newGroupDesc}
                onChange={(e) => setNewGroupDesc(e.target.value)}
                placeholder="Description (optional)"
                className="flex-1"
              />
              <Button type="submit" loading={groupCreating} disabled={!newGroupName.trim()}>
                + Create
              </Button>
            </form>

            {groups.length === 0 ? (
              <p className="text-gray-500 text-center py-4">{unavailable('groups', 'No groups yet. Create one above.')}</p>
            ) : (
              <div className="space-y-2">
                {groups.map((g) => (
                  <div key={g.id} className="rounded-lg border border-gray-200 dark:border-gray-700 overflow-hidden">
                    <div
                      className="flex items-center justify-between p-3 bg-gray-50 dark:bg-gray-700/50 cursor-pointer"
                      onClick={() => toggleGroupExpand(g.id)}
                    >
                      <div className="flex items-center gap-3">
                        <span className="font-medium">{g.name}</span>
                        {g.description && (
                          <span className="text-sm text-gray-500 dark:text-gray-400">{g.description}</span>
                        )}
                        <Badge variant="default">{g.member_count} member{g.member_count !== 1 ? 's' : ''}</Badge>
                      </div>
                      <div className="flex items-center gap-2">
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={(e) => { e.stopPropagation(); handleDeleteGroup(g.id, g.name); }}
                          className="text-red-500 hover:text-red-700"
                        >
                          Delete
                        </Button>
                        <span className="text-gray-400">{expandedGroup === g.id ? '▲' : '▼'}</span>
                      </div>
                    </div>

                    {expandedGroup === g.id && (
                      <div className="p-3 border-t border-gray-200 dark:border-gray-700 space-y-2">
                        <div className="flex gap-2">
                          <select
                            className="flex-1 rounded-md border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-800 text-gray-900 dark:text-gray-100 px-3 py-1.5 text-sm"
                            value={addMemberUserId[g.id] || ''}
                            onChange={(e) => setAddMemberUserId(prev => ({ ...prev, [g.id]: e.target.value }))}
                          >
                            <option value="">Select user to add…</option>
                            {users
                              .filter(u => !(groupMembers[g.id] || []).some(m => m.user_id === u.id))
                              .map(u => (
                                <option key={u.id} value={u.id}>{u.username} ({u.email})</option>
                              ))}
                          </select>
                          <Button
                            size="sm"
                            onClick={() => handleAddMember(g.id)}
                            disabled={!addMemberUserId[g.id]}
                          >
                            Add
                          </Button>
                        </div>

                        {(groupMembers[g.id] || []).length === 0 ? (
                          <p className="text-sm text-gray-500 dark:text-gray-400 py-1">No members yet.</p>
                        ) : (
                          <div className="space-y-1">
                            {(groupMembers[g.id] || []).map((m) => (
                              <div
                                key={m.user_id}
                                className="flex items-center justify-between px-3 py-1.5 rounded bg-white dark:bg-gray-800 text-sm"
                              >
                                <span>
                                  <span className="font-medium">{m.username}</span>
                                  <span className="text-gray-500 dark:text-gray-400 ml-2">{m.email}</span>
                                </span>
                                <button
                                  onClick={() => handleRemoveMember(g.id, m.user_id)}
                                  className="text-red-500 hover:text-red-700 text-xs ml-2"
                                >
                                  ✕
                                </button>
                              </div>
                            ))}
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      )}

      {/* ── Reports tab ── */}
      {activeTab === 'reports' && (
        <Card>
          <CardHeader>
            <div className="flex items-center justify-between flex-wrap gap-2">
              <h2 className="text-lg font-semibold">Bug &amp; Feature Reports</h2>
              <div className="flex flex-wrap items-center gap-2">
                <div className="flex gap-1 flex-wrap">
                  {['', 'bug', 'feature', 'open', 'in_progress', 'resolved', 'closed'].map((f) => (
                    <button
                      key={f}
                      onClick={() => setBugFilter(f)}
                      className={`px-3 py-1 rounded-full text-xs font-medium border transition-colors ${bugFilter === f ? 'bg-goblin-600 text-white border-goblin-600' : 'bg-white dark:bg-gray-800 text-gray-600 dark:text-gray-400 border-gray-300 dark:border-gray-600 hover:bg-gray-50 dark:hover:bg-gray-700'}`}
                    >
                      {f === '' ? 'All' : f.replace('_', ' ')}
                    </button>
                  ))}
                </div>
                <select
                  aria-label="Sort reports"
                  value={bugSort}
                  onChange={e => setBugSort(e.target.value as 'created_at' | 'votes')}
                  className="text-xs rounded border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-800 text-gray-700 dark:text-gray-300 px-2 py-1"
                >
                  <option value="created_at">Newest first</option>
                  <option value="votes">Most votes</option>
                </select>
              </div>
            </div>
          </CardHeader>
          <CardContent>
            {firstLoad(reportKey) ? (
              <div className="flex justify-center py-4"><LoadingSpinner /></div>
            ) : shownReportKey !== reportKey || bugReports.length === 0 ? (
              <p className="text-gray-500 text-center py-4">{unavailable(reportKey, 'No matching reports.')}</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="text-left text-xs text-gray-500 dark:text-gray-400 border-b border-gray-200 dark:border-gray-700">
                      <th className="pb-2 pr-3">Date</th>
                      <th className="pb-2 pr-3">User</th>
                      <th className="pb-2 pr-3">Type</th>
                      <th className="pb-2 pr-3">Summary / Description</th>
                      <th className="pb-2 pr-3">Page</th>
                      <th className="pb-2 pr-3 text-center">▲</th>
                      <th className="pb-2 min-w-[200px]">Status &amp; Resolution</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-gray-100 dark:divide-gray-700">
                    {bugReports.map((r) => {
                      const draft = resolutionDraft[r.id] || { note: r.resolution_note || '', saving: false };
                      return (
                        <tr key={r.id} className="align-top">
                          <td className="py-2 pr-3 whitespace-nowrap text-gray-500 dark:text-gray-400 text-xs">
                            {new Date(r.created_at).toLocaleDateString()}
                          </td>
                          <td className="py-2 pr-3 whitespace-nowrap font-medium">{r.username || 'Anon'}</td>
                          <td className="py-2 pr-3">
                            <span className={`px-2 py-0.5 rounded-full text-xs font-semibold ${r.report_type === 'bug' ? 'bg-red-100 text-red-700 dark:bg-red-900/40 dark:text-red-400' : 'bg-green-100 text-green-700 dark:bg-green-900/40 dark:text-green-400'}`}>
                              {r.report_type}
                            </span>
                          </td>
                          <td className="py-2 pr-3 max-w-xs">
                            {r.title && <p className="font-medium text-xs mb-0.5">{r.title}</p>}
                            <span className="text-gray-500 dark:text-gray-400 text-xs" title={r.description}>
                              {r.description.length > 120 ? r.description.slice(0, 120) + '…' : r.description}
                            </span>
                          </td>
                          <td className="py-2 pr-3 max-w-[120px] truncate">
                            {r.page_url ? (
                              <a href={r.page_url} target="_blank" rel="noopener noreferrer" className="text-goblin-600 dark:text-goblin-400 hover:underline text-xs" title={r.page_url}>
                                {(() => { try { return new URL(r.page_url).pathname; } catch { return r.page_url; } })()}
                              </a>
                            ) : '—'}
                          </td>
                          <td className="py-2 pr-3 text-center text-xs text-gray-500 dark:text-gray-400">{r.vote_count ?? 0}</td>
                          <td className="py-2 space-y-1.5">
                            <select
                              value={r.status}
                              onChange={(e) => {
                                const newStatus = e.target.value;
                                setBugReports(prev => prev.map(x => x.id === r.id ? { ...x, status: newStatus } : x));
                                if (['resolved', 'closed'].includes(newStatus)) {
                                  setResolutionDraft(prev => ({ ...prev, [r.id]: { note: draft.note, saving: false } }));
                                }
                              }}
                              className="text-xs rounded border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-800 text-gray-900 dark:text-gray-100 px-2 py-1 w-full"
                            >
                              <option value="open">open</option>
                              <option value="in_progress">in progress</option>
                              <option value="resolved">resolved</option>
                              <option value="closed">closed</option>
                            </select>

                            {['resolved', 'closed'].includes(r.status) && (
                              <div className="space-y-1">
                                <textarea
                                  value={draft.note}
                                  onChange={(e) => setResolutionDraft(prev => ({ ...prev, [r.id]: { ...draft, note: e.target.value } }))}
                                  placeholder="Resolution note (required)…"
                                  rows={2}
                                  className="w-full text-xs rounded border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-800 text-gray-900 dark:text-gray-100 px-2 py-1 resize-none"
                                />
                                <button
                                  disabled={!draft.note.trim() || draft.saving}
                                  onClick={async () => {
                                    setResolutionDraft(prev => ({ ...prev, [r.id]: { ...draft, saving: true } }));
                                    const params = new URLSearchParams();
                                    params.append('status', r.status);
                                    params.append('resolution_note', draft.note.trim());
                                    try {
                                      await api.axios.patch(`/api/admin/bugs/${r.id}`, params, {
                                        headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
                                      });
                                      setBugReports(prev => prev.map(x => x.id === r.id ? { ...x, resolution_note: draft.note.trim() } : x));
                                      setResolutionDraft(prev => ({ ...prev, [r.id]: { note: draft.note.trim(), saving: false } }));
                                    } catch (err: any) {
                                      setMessage({ type: 'error', text: err.response?.data?.detail || 'Failed to save' });
                                      setResolutionDraft(prev => ({ ...prev, [r.id]: { ...draft, saving: false } }));
                                    }
                                  }}
                                  className="text-xs px-2 py-1 rounded bg-goblin-600 text-white hover:bg-goblin-700 disabled:opacity-40 transition-colors"
                                >
                                  {draft.saving ? 'Saving…' : 'Save'}
                                </button>
                              </div>
                            )}

                            {!['resolved', 'closed'].includes(r.status) && r.resolution_note && (
                              <p className="text-xs text-gray-400 italic line-clamp-2" title={r.resolution_note}>
                                ✓ {r.resolution_note}
                              </p>
                            )}
                            {r.status === 'closed' && (
                              <button
                                onClick={async () => {
                                  if (!confirm('Permanently delete this report?')) return;
                                  try {
                                    await api.axios.delete(`/api/admin/bugs/${r.id}`);
                                    setBugReports(prev => prev.filter(x => x.id !== r.id));
                                  } catch (err: any) {
                                    setMessage({ type: 'error', text: err.response?.data?.detail || 'Failed to delete' });
                                  }
                                }}
                                className="text-xs px-2 py-1 rounded border border-red-300 dark:border-red-800 text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-900/20 transition-colors"
                              >
                                🗑 Delete
                              </button>
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>
      )}

      {/* ── Auth tab ── */}
      {activeTab === 'auth' && (
        <Card>
          <CardHeader>
            <h2 className="text-lg font-semibold">Authentication Settings</h2>
          </CardHeader>
          <CardContent>
            {authSettings && (
              <form onSubmit={handleSaveAuthSettings} className="space-y-4 max-w-lg">
                <label className="flex items-start gap-3">
                  <input
                    type="checkbox"
                    className="mt-1 h-4 w-4 rounded border-gray-300 text-goblin-600 focus:ring-goblin-500"
                    checked={authSettings.local_login_enabled}
                    onChange={(e) => setAuthSettings({ ...authSettings, local_login_enabled: e.target.checked })}
                  />
                  <span>
                    <span className="block text-sm font-medium text-gray-900 dark:text-gray-100">Enable local login</span>
                    <span className="block text-sm text-gray-600 dark:text-gray-400">Allow email/password sign-in.</span>
                  </span>
                </label>
                <label className="flex items-start gap-3">
                  <input
                    type="checkbox"
                    className="mt-1 h-4 w-4 rounded border-gray-300 text-goblin-600 focus:ring-goblin-500"
                    checked={authSettings.allow_public_registration}
                    disabled={!authSettings.local_login_enabled}
                    onChange={(e) => setAuthSettings({ ...authSettings, allow_public_registration: e.target.checked })}
                  />
                  <span>
                    <span className="block text-sm font-medium text-gray-900 dark:text-gray-100">Allow public registration</span>
                    <span className="block text-sm text-gray-600 dark:text-gray-400">Show the create-account flow for local users.</span>
                  </span>
                </label>
                <label className="flex items-start gap-3">
                  <input
                    type="checkbox"
                    className="mt-1 h-4 w-4 rounded border-gray-300 text-goblin-600 focus:ring-goblin-500"
                    checked={authSettings.oauth_login_enabled}
                    disabled={!authSettings.oauth_configured}
                    onChange={(e) => setAuthSettings({ ...authSettings, oauth_login_enabled: e.target.checked })}
                  />
                  <span>
                    <span className="block text-sm font-medium text-gray-900 dark:text-gray-100">Enable OAuth / SSO</span>
                    <span className="block text-sm text-gray-600 dark:text-gray-400">
                      {authSettings.oauth_configured ? 'Show the SSO button on the login page.' : 'Add the connection details below first.'}
                    </span>
                  </span>
                </label>
                <Input
                  label="Provider Name"
                  value={authSettings.oauth_provider_name}
                  disabled={!authSettings.oauth_configured}
                  onChange={(e) => setAuthSettings({ ...authSettings, oauth_provider_name: e.target.value })}
                  placeholder="Plex"
                />
                <Button type="submit" loading={authSaving}>
                  Save Authentication Settings
                </Button>
              </form>
            )}
          </CardContent>
        </Card>
      )}

      {activeTab === 'auth' && (
        <Card className="mt-6">
          <CardHeader>
            <h2 className="text-lg font-semibold">Single sign-on connection</h2>
            <p className="mt-1 text-sm text-text-secondary">
              Connect an OpenID Connect provider such as Authentik or Keycloak. You can also set these in your .env file, which takes priority.
            </p>
          </CardHeader>
          <CardContent>
            <ManagedSettingsForm
              load={loadOAuthSettings}
              save={saveOAuthSettings}
              saveLabel="Save connection"
              onSaved={() => { void requests.auth(); }}
            />
          </CardContent>
        </Card>
      )}

      {activeTab === 'notifications' && (
        <Card>
          <CardHeader>
            <h2 className="text-lg font-semibold">Email</h2>
            <p className="mt-1 text-sm text-text-secondary">
              Used for birthday reminders, price alerts, invites and other notifications. You can also set these in your .env file, which takes priority.
            </p>
          </CardHeader>
          <CardContent>
            <ManagedSettingsForm
              load={loadEmailSettings}
              save={saveEmailSettings}
              saveLabel="Save email settings"
              extraActions={<TestEmailButton />}
            />
            <p className="mt-3 text-xs text-text-muted">Save your changes first. The test email goes to your own address.</p>
          </CardContent>
        </Card>
      )}

      {activeTab === 'notifications' && (
        <Card className="mt-6">
          <CardHeader>
            <h2 className="text-lg font-semibold">Push notifications</h2>
            <p className="mt-1 text-sm text-text-secondary">
              Sends notifications to the Android app through Firebase Cloud Messaging. You can also set this in your .env file as FCM_SERVICE_ACCOUNT_JSON (one line), which takes priority.
            </p>
          </CardHeader>
          <CardContent>
            <ManagedSettingsForm
              load={loadPushSettings}
              save={savePushSettings}
              saveLabel="Save push settings"
              extraActions={<TestPushButton />}
            />
            <p className="mt-3 text-xs text-text-muted">Save first, then open the Android app and sign in so your phone is registered. The test goes to your own Android devices through Firebase.</p>
          </CardContent>
        </Card>
      )}

      {/* ── Fetch Tiers tab ── */}
      {activeTab === 'fetch-config' && (
        <Card className="mb-6">
          <CardHeader>
            <h2 className="text-lg font-semibold">Fetch Tier Order</h2>
            <p className="text-sm text-gray-500 dark:text-gray-400 mt-1">
              The order price-watch fetches escalate through when a site blocks a simpler attempt.
              A Shopify JSON shortcut always runs first and isn't part of this order. A tier with
              no URL configured below is skipped automatically.
            </p>
          </CardHeader>
          <CardContent>
            {firstLoad('tier order') ? (
              <div className="flex justify-center py-12"><LoadingSpinner size="lg" /></div>
            ) : fetchTierOrder ? (
              <div className="max-w-lg space-y-4">
                <ol className="space-y-2">
                  {fetchTierOrder.order.map((key, index) => {
                    const entry = fetchTierOrder.available.find(a => a.key === key);
                    return (
                      <li
                        key={key}
                        className="flex items-center justify-between gap-3 rounded-md border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-800 px-3 py-2"
                      >
                        <span className="text-sm">
                          <span className="text-gray-400 dark:text-gray-500 mr-2">{index + 1}.</span>
                          {entry?.label || key}
                        </span>
                        <span className="flex gap-1">
                          <button
                            type="button"
                            onClick={() => handleMoveFetchTier(index, -1)}
                            disabled={index === 0}
                            aria-label={`Move ${entry?.label || key} up`}
                            className="px-2 py-1 rounded text-gray-500 dark:text-gray-400 hover:bg-gray-100 dark:hover:bg-gray-700 disabled:opacity-30 disabled:hover:bg-transparent"
                          >
                            ↑
                          </button>
                          <button
                            type="button"
                            onClick={() => handleMoveFetchTier(index, 1)}
                            disabled={index === fetchTierOrder.order.length - 1}
                            aria-label={`Move ${entry?.label || key} down`}
                            className="px-2 py-1 rounded text-gray-500 dark:text-gray-400 hover:bg-gray-100 dark:hover:bg-gray-700 disabled:opacity-30 disabled:hover:bg-transparent"
                          >
                            ↓
                          </button>
                        </span>
                      </li>
                    );
                  })}
                </ol>
                <Button onClick={handleSaveFetchTierOrder} loading={fetchTierOrderSaving}>
                  Save Fetch Tier Order
                </Button>
              </div>
            ) : (
              <p className="text-gray-500 text-center py-4">Could not load fetch tier order.</p>
            )}
          </CardContent>
        </Card>
      )}

      {activeTab === 'fetch-config' && (
        <Card>
          <CardHeader>
            <h2 className="text-lg font-semibold">Fetch Tier Configuration</h2>
          </CardHeader>
          <CardContent>
            {firstLoad('tier settings') ? (
              <div className="flex justify-center py-12"><LoadingSpinner size="lg" /></div>
            ) : fetchSettings && fetchSettings.length > 0 ? (
              <form onSubmit={handleSaveFetchSettings} className="space-y-4 max-w-lg">
                {fetchSettings.map((setting) => {
                  const clearing = setting.secret && !!fetchSettingsClear[setting.key];
                  const isUrlField = setting.kind === 'url' && !!setting.group;
                  const isSelect = setting.kind === 'select' && !!setting.options;
                  const testing = !!setting.group && !!fetchTierTesting[setting.group];
                  const testResult = setting.group ? fetchTierTestResults[setting.group] : null;
                  return (
                    <div key={setting.key}>
                      <Tooltip text={setting.locked ? lockedExplanation(setting.env_var) : null}>
                        {(describedBy) => isSelect ? (
                          <label className="block">
                            <span className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">{setting.label}</span>
                            <select
                              value={setting.locked ? (setting.env_value || '') : (fetchSettingsDraft[setting.key] ?? '')}
                              disabled={setting.locked}
                              aria-describedby={describedBy}
                              onChange={(e) => {
                                const { value } = e.target;
                                setFetchSettingsDraft(prev => ({ ...prev, [setting.key]: value }));
                              }}
                              className="w-full rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-700 px-3 py-2 text-sm disabled:cursor-not-allowed disabled:opacity-60"
                            >
                              {setting.options!.map(option => (
                                <option key={option.value} value={option.value}>{option.label}</option>
                              ))}
                            </select>
                          </label>
                        ) : (
                          <Input
                            type={setting.secret ? 'password' : 'text'}
                            autoComplete={setting.secret ? 'new-password' : 'off'}
                            label={setting.label}
                            value={setting.locked ? (setting.env_value || '') : (fetchSettingsDraft[setting.key] ?? '')}
                            disabled={setting.locked || clearing}
                            aria-describedby={describedBy}
                            className="disabled:cursor-not-allowed disabled:opacity-60"
                            onChange={(e) => {
                              const { value } = e.target;
                              setFetchSettingsDraft(prev => ({ ...prev, [setting.key]: value }));
                              if (setting.group) setFetchTierTestResults(prev => ({ ...prev, [setting.group as string]: null }));
                            }}
                            placeholder={
                              clearing ? 'Will be cleared on save'
                              : setting.secret ? (setting.is_set ? 'Already set. Leave blank to keep, or enter a new value to replace' : '••••••••')
                              : (setting.default_value || (isUrlField ? 'https://...' : ''))
                            }
                          />
                        )}
                      </Tooltip>
                      <p className="mt-1 text-xs text-gray-500 dark:text-gray-400 flex items-center gap-2">
                        <span>
                          {setting.locked
                            ? `Set via environment variable ${setting.env_var}. Remove it there to configure this in the admin panel.`
                            : setting.help}
                        </span>
                        {setting.secret && !setting.locked && setting.is_set && (
                          <button
                            type="button"
                            onClick={() => setFetchSettingsClear(prev => ({ ...prev, [setting.key]: !prev[setting.key] }))}
                            className="text-goblin-600 dark:text-goblin-400 hover:underline whitespace-nowrap"
                          >
                            {clearing ? 'Undo' : 'Clear'}
                          </button>
                        )}
                      </p>
                      {isUrlField && (
                        <div className="mt-2 flex items-center gap-3">
                          <Button
                            type="button"
                            size="sm"
                            variant="secondary"
                            loading={testing}
                            onClick={() => handleTestFetchTier(setting.group as string)}
                          >
                            Test Connection
                          </Button>
                          {testResult && (
                            <span className={`text-xs ${testResult.ok ? 'text-green-600 dark:text-green-400' : 'text-red-600 dark:text-red-400'}`}>
                              {testResult.ok ? '✓' : '✗'} {testResult.detail}
                            </span>
                          )}
                        </div>
                      )}
                    </div>
                  );
                })}
                <Button type="submit" loading={fetchSettingsSaving}>
                  Save Fetch Tier Settings
                </Button>
              </form>
            ) : (
              <p className="text-gray-500 text-center py-4">{unavailable('tier settings', 'No fetch tiers configured.')}</p>
            )}
          </CardContent>
        </Card>
      )}

      {/* ── Backups tab ── */}
      {activeTab === 'backups' && <BackupTransfers onChanged={reloadArchives} />}
      {activeTab === 'backups' && (
        <Card>
          <CardHeader>
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-semibold">Database Backups</h2>
              <Button size="sm" onClick={handleCreateBackup} loading={backupLoading}>
                + Create Backup
              </Button>
            </div>
          </CardHeader>
          <CardContent>
            {backups.length === 0 ? (
              <p className="text-gray-500 text-center py-4">{unavailable('backups', 'No backups yet')}</p>
            ) : (
              <div className="space-y-2">
                {backups.map((backup) => (
                  <div
                    key={backup.filename}
                    className="flex flex-col sm:flex-row sm:items-center sm:justify-between p-3 bg-gray-50 dark:bg-gray-700/50 rounded-lg gap-2"
                  >
                    <div className="min-w-0">
                      <div className="font-medium text-sm truncate">{backup.filename}</div>
                      <div className="text-xs text-gray-500 dark:text-gray-400">
                        {backup.origin ?? 'Legacy'} · {backup.pinned && 'Pinned · '}{formatBytes(backup.size)} •{' '}
                        {new Date(backup.created_at).toLocaleString()}
                        {backup.verified_at && <> · Verified {new Date(backup.verified_at).toLocaleString()}</>}
                      </div>
                    </div>
                    <div className="flex gap-2 items-center flex-shrink-0">
                      <button
                        onClick={async () => {
                          try {
                            const resp = await api.axios.get(`/api/admin/backup/download/${backup.filename}`, { responseType: 'blob', timeout: 0 });
                            const url = URL.createObjectURL(resp.data);
                            const a = document.createElement('a');
                            a.href = url;
                            a.download = backup.filename;
                            a.click();
                            window.setTimeout(() => URL.revokeObjectURL(url), 0);
                          } catch {
                            setMessage({ type: 'error', text: 'Download failed' });
                          }
                        }}
                        className="text-goblin-600 hover:text-goblin-700 dark:text-goblin-400 dark:hover:text-goblin-300 text-sm font-medium"
                      >
                        Download backup
                      </button>
                      <button
                        onClick={async () => {
                          if (restoring || !confirm(`Stage and verify a recovery database from ${backup.filename}?`)) return;
                          try {
                            setRestoring(backup.filename);
                            setMessage({ type: 'info', text: 'Verifying the recovery database…' });
                            const response = await api.axios.post(`/api/admin/backup/restore/${backup.filename}`, undefined, {timeout: 0});
                            setMessage({ type: 'success', text: response.data.message });
                            await reloadArchives();
                          } catch (err: any) {
                            setMessage({ type: 'error', text: err.response?.data?.detail || 'Restore failed' });
                          } finally {
                            setRestoring(null);
                          }
                        }}
                        className="text-yellow-600 hover:text-yellow-700 dark:text-yellow-400 dark:hover:text-yellow-300 text-sm font-medium"
                        disabled={!!restoring}
                        title="Stage and verify this backup"
                      >
                        {restoring === backup.filename ? 'Verifying…' : 'Stage restore'}
                      </button>
                      <button onClick={async () => {
                        try {
                          await api.axios.put('/api/admin/backup/pin/' + backup.filename, { pinned: !backup.pinned });
                          await reloadArchives();
                        } catch { setMessage({type: 'error', text: 'Could not change archive protection.'}); }
                      }}>{backup.pinned ? 'Unpin' : 'Pin'}</button>
                      <button
                        onClick={async () => {
                          if (!confirm(`Delete backup ${backup.filename}?`)) return;
                          try {
                            await api.axios.delete(`/api/admin/backup/${backup.filename}`);
                            await reloadArchives();
                          } catch {
                            setMessage({ type: 'error', text: 'Failed to delete backup' });
                          }
                        }}
                        className="text-red-500 hover:text-red-700 dark:text-red-400 dark:hover:text-red-300 text-sm"
                        title="Delete backup"
                      >
                        🗑
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}

            {/* Backup Schedule */}
            <div className="mt-6 pt-5 border-t border-gray-200 dark:border-gray-700">
              <h3 className="text-sm font-semibold text-gray-700 dark:text-gray-300 mb-3">Automatic Backup Schedule</h3>
              <p className="text-xs text-gray-500 dark:text-gray-400 mb-3">
                {backupSchedule === 'disabled' && 'No automatic backups are scheduled.'}
                {backupSchedule === 'daily' && 'Backups run daily at 02:00 UTC.'}
                {backupSchedule === 'weekly' && 'Backups run every Monday at 02:00 UTC.'}
                {backupSchedule === 'monthly' && 'Backups run on the 1st of each month at 02:00 UTC.'}
              </p>
              <div className="flex items-center gap-3">
                <select
                  value={backupSchedule}
                  onChange={async (e) => {
                    const newSchedule = e.target.value;
                    generations.current.schedule = (generations.current.schedule ?? 0) + 1;
                    setBackupScheduleSaving(true);
                    try {
                      const params = new URLSearchParams();
                      params.append('schedule', newSchedule);
                      await api.axios.put('/api/admin/settings/backup-schedule', params, {
                        headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
                      });
                      setBackupSchedule('');
                      await load('schedule', api.axios.get('/api/admin/settings/backup-schedule'), response => {
                        setBackupSchedule(response.data.backup_schedule);
                        addToast({ icon: '✓', message: `Confirmed backup schedule: ${response.data.backup_schedule}`, label: '' });
                      });
                    } catch (err: any) {
                      setMessage({ type: 'error', text: err.response?.data?.detail || 'Failed to save schedule' });
                    } finally {
                      setBackupScheduleSaving(false);
                    }
                  }}
                  aria-label="Automatic backup schedule"
                  disabled={backupScheduleSaving || !backupSchedule || reads.schedule?.failed || reads.schedule?.pending}
                  className="rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-goblin-500"
                >
                  <option value="" disabled>Schedule unavailable</option>
                  <option value="disabled">Disabled (manual only)</option>
                  <option value="daily">Daily</option>
                  <option value="weekly">Weekly</option>
                  <option value="monthly">Monthly</option>
                </select>
                {backupScheduleSaving && (
                  <span className="text-xs text-gray-400 dark:text-gray-500">Saving…</span>
                )}
              </div>
            </div>
          </CardContent>
        </Card>
      )}

      {/* ── Developer tab ── */}
      {activeTab === 'developer' && (
        <Card>
          <CardHeader>
            <h2 className="text-lg font-semibold">Development Mode</h2>
            <p className="text-sm text-gray-500 dark:text-gray-400 mt-1">
              Disables achievement triggers for testing. Resets when the server restarts.
            </p>
          </CardHeader>
          <CardContent>
            {devMode !== null && (
              <label className="flex items-start gap-3">
                <input
                  type="checkbox"
                  className="mt-1 h-4 w-4 rounded border-gray-300 text-goblin-600 focus:ring-goblin-500"
                  checked={devMode.achievement_dev_mode}
                  onChange={async (e) => {
                    const params = new URLSearchParams();
                    params.append('achievement_dev_mode', e.target.checked.toString());
                    try {
                      const r = await api.axios.post('/api/admin/dev-mode', params, {
                        headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
                      });
                      setDevMode(r.data);
                      addToast({ icon: '✓', message: 'Dev mode updated.', label: '' });
                    } catch (err: any) {
                      setMessage({ type: 'error', text: err.response?.data?.detail || 'Failed to update dev mode' });
                    }
                  }}
                />
                <span>
                  <span className="block text-sm font-medium text-gray-900 dark:text-gray-100">Disable Achievement Triggers</span>
                  <span className="block text-sm text-gray-600 dark:text-gray-400">When enabled, no achievements will be awarded.</span>
                </span>
              </label>
            )}
            <div className="pt-4 border-t border-gray-200 dark:border-gray-700 mt-4">
              <Button
                variant="danger"
                size="sm"
                onClick={async () => {
                  if (!confirm('Reset ALL your achievement progress? This cannot be undone.')) return;
                  try {
                    await api.axios.delete('/api/admin/user-achievements');
                    addToast({ icon: '✓', message: 'Achievements reset successfully.', label: '' });
                  } catch (err: any) {
                    setMessage({ type: 'error', text: err.response?.data?.detail || 'Failed to reset achievements' });
                  }
                }}
              >
                Reset My Achievements
              </Button>
              <p className="text-xs text-gray-400 mt-1">Clears all your earned achievements for testing purposes.</p>
            </div>
          </CardContent>
        </Card>
      )}

      {/* ── LINKS TAB ── */}
      {activeTab === 'links' && (
        <div className="space-y-6">
          {/* Sub-tab switcher */}
          <div className="flex rounded-lg overflow-hidden border border-gray-200 dark:border-gray-700 w-fit">
            <button
              onClick={() => setLinksSubTab('guest')}
              className={`px-4 py-2 text-sm font-medium transition-colors ${linksSubTab === 'guest' ? 'bg-goblin-600 text-white' : 'bg-white dark:bg-gray-800 text-gray-600 dark:text-gray-400 hover:bg-gray-50 dark:hover:bg-gray-700'}`}
            >
              🌐 Public Links ({reads['guest shares']?.updated ? guestShares.length : '…'})
            </button>
            <button
              onClick={() => setLinksSubTab('invites')}
              className={`px-4 py-2 text-sm font-medium transition-colors ${linksSubTab === 'invites' ? 'bg-goblin-600 text-white' : 'bg-white dark:bg-gray-800 text-gray-600 dark:text-gray-400 hover:bg-gray-50 dark:hover:bg-gray-700'}`}
            >
              🔗 Invite Links ({reads.invitations?.updated ? inviteLinks.length : '…'})
            </button>
          </div>

          {linksSubTab === 'guest' ? (
            <>
              {/* Guest Share Links table */}
              <Card>
                <CardHeader>
                  <h2 className="text-lg font-semibold">Public Guest Share Links</h2>
                  <p className="text-sm text-gray-500 dark:text-gray-400 mt-0.5">
                    No-account-required links created by wishlist owners. Claims are anonymous.
                  </p>
                </CardHeader>
                <CardContent>
                  {guestShares.length === 0 ? (
                    <p className="text-sm text-gray-500">{unavailable('guest shares', 'No guest share links yet.')}</p>
                  ) : (
                    <div className="overflow-x-auto">
                      <table className="w-full text-sm">
                        <thead>
                          <tr className="text-left border-b border-gray-200 dark:border-gray-700">
                            <th className="pb-2 pr-4 font-medium text-gray-600 dark:text-gray-400">Token</th>
                            <th className="pb-2 pr-4 font-medium text-gray-600 dark:text-gray-400">Wishlist</th>
                            <th className="pb-2 pr-4 font-medium text-gray-600 dark:text-gray-400">Owner</th>
                            <th className="pb-2 pr-4 font-medium text-gray-600 dark:text-gray-400">Label</th>
                            <th className="pb-2 pr-4 font-medium text-gray-600 dark:text-gray-400">Claims</th>
                            <th className="pb-2 pr-4 font-medium text-gray-600 dark:text-gray-400">Created</th>
                            <th className="pb-2 pr-4 font-medium text-gray-600 dark:text-gray-400">Status</th>
                            <th className="pb-2 font-medium text-gray-600 dark:text-gray-400">Actions</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-gray-100 dark:divide-gray-800">
                          {guestShares.map(s => (
                            <>
                              <tr key={s.id} className="hover:bg-gray-50 dark:hover:bg-gray-800/50">
                                <td className="py-2 pr-4 font-mono text-xs text-gray-500">{s.token_preview}</td>
                                <td className="py-2 pr-4 text-gray-900 dark:text-gray-100">{s.wishlist_name}</td>
                                <td className="py-2 pr-4 text-gray-600 dark:text-gray-400">{s.owner_username}</td>
                                <td className="py-2 pr-4 text-gray-500 dark:text-gray-400">{s.label || '—'}</td>
                                <td className="py-2 pr-4">
                                  <button
                                    onClick={() => setExpandedShareId(expandedShareId === s.id ? null : s.id)}
                                    className="text-goblin-600 dark:text-goblin-400 hover:underline"
                                  >
                                    {s.claim_count} claim{s.claim_count !== 1 ? 's' : ''}
                                    {s.unconfirmed_sessions > 0 && (
                                      <span className="ml-1 text-amber-500 text-xs" title="Sessions that haven't confirmed saving their link">
                                        ({s.unconfirmed_sessions} unconfirmed)
                                      </span>
                                    )}
                                  </button>
                                </td>
                                <td className="py-2 pr-4 text-gray-500 text-xs">{new Date(s.created_at).toLocaleDateString()}</td>
                                <td className="py-2 pr-4">
                                  <Badge variant={s.is_active ? 'success' : 'default'}>
                                    {s.is_active ? 'Active' : 'Inactive'}
                                  </Badge>
                                </td>
                                <td className="py-2">
                                  {s.is_active && (
                                    <Button
                                      size="sm"
                                      variant="danger"
                                      onClick={async () => {
                                        if (!confirm('Deactivate this public link? Existing claims are kept but the link will stop working.')) return;
                                        await api.deactivateAdminGuestShare(s.id);
                                        setGuestShares(prev => prev.map(x => x.id === s.id ? { ...x, is_active: false } : x));
                                      }}
                                    >
                                      Deactivate
                                    </Button>
                                  )}
                                </td>
                              </tr>
                              {/* Expanded claims for this share */}
                              {expandedShareId === s.id && (
                                <tr key={`${s.id}-claims`}>
                                  <td colSpan={8} className="pb-3 pt-1 px-2">
                                    <div className="bg-gray-50 dark:bg-gray-800/60 rounded-lg p-3">
                                      <p className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-2">Claims on this link</p>
                                      {guestClaims.filter(c => c.share_id === s.id).length === 0 ? (
                                        <p className="text-xs text-gray-400">{unavailable('guest claims', 'No claims yet.')}</p>
                                      ) : (
                                        <div className="overflow-x-auto">
                                        <table className="w-full text-xs">
                                          <thead>
                                            <tr className="text-left text-gray-500 dark:text-gray-400">
                                              <th className="pb-1 pr-3 font-medium">Name</th>
                                              <th className="pb-1 pr-3 font-medium">Item</th>
                                              <th className="pb-1 pr-3 font-medium">Type</th>
                                              <th className="pb-1 pr-3 font-medium">Session</th>
                                              <th className="pb-1 pr-3 font-medium">IP</th>
                                              <th className="pb-1 pr-3 font-medium">Date</th>
                                              <th className="pb-1 font-medium">Link saved</th>
                                            </tr>
                                          </thead>
                                          <tbody className="divide-y divide-gray-100 dark:divide-gray-700">
                                            {guestClaims.filter(c => c.share_id === s.id).map(c => (
                                              <tr key={c.id}>
                                                <td className="py-1 pr-3 text-gray-900 dark:text-gray-100">{c.guest_name || <span className="text-gray-400 italic">Anonymous</span>}</td>
                                                <td className="py-1 pr-3 text-gray-700 dark:text-gray-300">{c.item_title}</td>
                                                <td className="py-1 pr-3">
                                                  <Badge variant={c.claim_type === 'purchase' ? 'success' : 'info'}>
                                                    {c.claim_type === 'purchase' ? '🎁 Bought' : '📌 Reserved'}
                                                  </Badge>
                                                </td>
                                                <td className="py-1 pr-3 font-mono text-gray-400">{c.session_preview}</td>
                                                <td className="py-1 pr-3 text-gray-400">{c.ip_address || '—'}</td>
                                                <td className="py-1 pr-3 text-gray-400">{new Date(c.created_at).toLocaleDateString()}</td>
                                                <td className="py-1">
                                                  {c.management_link_saved_at
                                                    ? <span className="text-green-600 dark:text-green-400">✓ {new Date(c.management_link_saved_at).toLocaleDateString()}</span>
                                                    : <span className="text-amber-500">Unconfirmed</span>
                                                  }
                                                </td>
                                              </tr>
                                            ))}
                                          </tbody>
                                        </table>
                                        </div>
                                      )}
                                    </div>
                                  </td>
                                </tr>
                              )}
                            </>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </CardContent>
              </Card>
            </>
          ) : (
            /* Invite Links table */
            <Card>
              <CardHeader>
                <h2 className="text-lg font-semibold">Invite Links</h2>
                <p className="text-sm text-gray-500 dark:text-gray-400 mt-0.5">
                  One-time links requiring a GiftGoblin account to accept.
                </p>
              </CardHeader>
              <CardContent>
                {inviteLinks.length === 0 ? (
                  <p className="text-sm text-gray-500">{unavailable('invitations', 'No invite links yet.')}</p>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-sm">
                      <thead>
                        <tr className="text-left border-b border-gray-200 dark:border-gray-700">
                          <th className="pb-2 pr-4 font-medium text-gray-600 dark:text-gray-400">Token</th>
                          <th className="pb-2 pr-4 font-medium text-gray-600 dark:text-gray-400">Wishlist</th>
                          <th className="pb-2 pr-4 font-medium text-gray-600 dark:text-gray-400">Created by</th>
                          <th className="pb-2 pr-4 font-medium text-gray-600 dark:text-gray-400">Accepted by</th>
                          <th className="pb-2 pr-4 font-medium text-gray-600 dark:text-gray-400">Created</th>
                          <th className="pb-2 pr-4 font-medium text-gray-600 dark:text-gray-400">Status</th>
                          <th className="pb-2 font-medium text-gray-600 dark:text-gray-400">Actions</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-gray-100 dark:divide-gray-800">
                        {inviteLinks.map(inv => (
                          <tr key={inv.id} className="hover:bg-gray-50 dark:hover:bg-gray-800/50">
                            <td className="py-2 pr-4 font-mono text-xs text-gray-500">{inv.token_preview}</td>
                            <td className="py-2 pr-4 text-gray-900 dark:text-gray-100">{inv.wishlist_name}</td>
                            <td className="py-2 pr-4 text-gray-600 dark:text-gray-400">{inv.created_by}</td>
                            <td className="py-2 pr-4 text-gray-600 dark:text-gray-400">{inv.accepted_by || '—'}</td>
                            <td className="py-2 pr-4 text-gray-500 text-xs">{new Date(inv.created_at).toLocaleDateString()}</td>
                            <td className="py-2 pr-4">
                              <Badge variant={inv.status === 'active' ? 'success' : inv.status === 'accepted' ? 'info' : 'default'}>
                                {inv.status === 'active' ? 'Active' : inv.status === 'accepted' ? 'Accepted' : 'Revoked'}
                              </Badge>
                            </td>
                            <td className="py-2">
                              {inv.status === 'active' && (
                                <Button
                                  size="sm"
                                  variant="danger"
                                  onClick={async () => {
                                    if (!confirm('Revoke this invite link?')) return;
                                    await api.revokeAdminInviteLink(inv.id);
                                    setInviteLinks(prev => prev.map(x => x.id === inv.id ? { ...x, status: 'revoked' } : x));
                                  }}
                                >
                                  Revoke
                                </Button>
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </CardContent>
            </Card>
          )}
        </div>
      )}
      {activeTab === 'price-watch' && <PriceWatchAdmin />}
      {activeTab === 'fetch-failures' && <FetchFailures />}
    </Layout>
  );
}
