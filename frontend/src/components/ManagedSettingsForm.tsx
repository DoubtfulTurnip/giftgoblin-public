import React, { useCallback, useEffect, useState } from 'react';
import { Lock } from 'lucide-react';
import api from '../services/api';
import { ManagedSetting } from '../types';
import { Alert, Button, Input, LoadingSpinner, Textarea } from './ui';
import { Tooltip } from './Tooltip';

export function lockedExplanation(envVar: string): string {
  return `Set by the ${envVar} environment variable, so it can't be changed here. Remove it from your .env file and restart to manage it from the admin panel.`;
}

interface ManagedSettingsFormProps {
  load: () => Promise<ManagedSetting[]>;
  save: (data: Record<string, string>) => Promise<ManagedSetting[]>;
  saveLabel: string;
  onSaved?: () => void;
  extraActions?: React.ReactNode;
}

function placeholderFor(setting: ManagedSetting, clearing: boolean): string {
  if (clearing) return 'Will be cleared on save';
  if (setting.secret) {
    if (setting.locked) return '••••••••';
    return setting.is_set ? 'Already set. Leave blank to keep, or enter a new value to replace' : '••••••••';
  }
  if (setting.kind === 'url') return 'https://...';
  if (setting.kind === 'uri') return 'scheme://path';
  if (setting.kind === 'email') return 'name@example.com';
  if (setting.kind === 'port') return '587';
  if (setting.kind === 'json') return '{ "type": "service_account", ... }';
  return '';
}

export function ManagedSettingsForm({ load, save, saveLabel, onSaved, extraActions }: ManagedSettingsFormProps) {
  const [settings, setSettings] = useState<ManagedSetting[] | null>(null);
  const [draft, setDraft] = useState<Record<string, string>>({});
  const [clear, setClear] = useState<Record<string, boolean>>({});
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<{ type: 'success' | 'error'; text: string } | null>(null);

  const applyLoaded = useCallback((data: ManagedSetting[]) => {
    setSettings(data);
    setDraft(Object.fromEntries(data.map(s => [s.key, s.admin_value || ''])));
    setClear({});
  }, []);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    load()
      .then(data => { if (!cancelled) applyLoaded(data); })
      .catch(() => { if (!cancelled) setMessage({ type: 'error', text: 'Could not load these settings.' }); })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [load, applyLoaded]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setMessage(null);
    try {
      const payload: Record<string, string> = {};
      (settings || []).filter(s => !s.locked).forEach(s => { payload[s.key] = draft[s.key] ?? ''; });
      Object.entries(clear).forEach(([key, shouldClear]) => {
        if (shouldClear) payload[`${key}__clear`] = '1';
      });
      applyLoaded(await save(payload));
      setMessage({ type: 'success', text: 'Settings saved.' });
      onSaved?.();
    } catch (err: any) {
      setMessage({ type: 'error', text: err.response?.data?.detail || 'Failed to save settings.' });
    } finally {
      setSaving(false);
    }
  };

  if (loading) return <div className="flex justify-center py-12"><LoadingSpinner size="lg" /></div>;
  if (!settings) return <Alert variant="error">{message?.text || 'Could not load these settings.'}</Alert>;

  const anyLocked = settings.some(s => s.locked);

  return (
    <form onSubmit={handleSubmit} className="space-y-4 max-w-lg">
      {message && <Alert variant={message.type}>{message.text}</Alert>}
      {anyLocked && (
        <p className="flex items-start gap-2 text-sm text-text-secondary">
          <Lock className="h-4 w-4 mt-0.5 flex-shrink-0" aria-hidden="true" />
          <span>Greyed out fields are set in your server's environment (.env file). Hover over one to see which.</span>
        </p>
      )}
      {settings.map(setting => {
        const clearing = setting.secret && !!clear[setting.key];
        const explanation = setting.locked ? lockedExplanation(setting.env_var) : null;
        return (
          <div key={setting.key}>
            <Tooltip text={explanation}>
              {(describedBy) => {
                const value = setting.locked ? (setting.env_value || '') : (draft[setting.key] ?? '');
                const onChange = (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => {
                  const { value: next } = e.target;
                  setDraft(prev => ({ ...prev, [setting.key]: next }));
                };
                return setting.kind === 'json' ? (
                  <Textarea
                    label={setting.label}
                    rows={6}
                    spellCheck={false}
                    autoComplete="off"
                    value={clearing ? '' : value}
                    disabled={setting.locked || clearing}
                    aria-describedby={describedBy}
                    className="font-mono text-xs disabled:cursor-not-allowed disabled:opacity-60"
                    onChange={onChange}
                    placeholder={setting.locked ? '••••••••' : placeholderFor(setting, clearing)}
                  />
                ) : (
                  <Input
                    type={setting.secret ? 'password' : 'text'}
                    autoComplete={setting.secret ? 'new-password' : 'off'}
                    label={setting.label}
                    value={value}
                    disabled={setting.locked || clearing}
                    aria-describedby={describedBy}
                    className="disabled:cursor-not-allowed disabled:opacity-60"
                    onChange={onChange}
                    placeholder={placeholderFor(setting, clearing)}
                  />
                );
              }}
            </Tooltip>
            <p className="mt-1 text-xs text-text-muted flex items-center gap-2">
              <span>
                {setting.locked ? (
                  <>
                    <Lock className="h-3 w-3 inline-block -mt-0.5 mr-1" aria-hidden="true" />
                    Set by <code>{setting.env_var}</code> in your environment.
                  </>
                ) : setting.help}
              </span>
              {setting.secret && !setting.locked && setting.is_set && (
                <button
                  type="button"
                  onClick={() => setClear(prev => ({ ...prev, [setting.key]: !prev[setting.key] }))}
                  className="text-goblin-500 hover:underline whitespace-nowrap"
                >
                  {clearing ? 'Undo' : 'Clear'}
                </button>
              )}
            </p>
          </div>
        );
      })}
      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" loading={saving}>{saveLabel}</Button>
        {extraActions}
      </div>
    </form>
  );
}

