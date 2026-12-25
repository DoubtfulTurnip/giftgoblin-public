import React, { useState } from 'react';
import { useAuth } from '../context/AuthContext';
import api from '../services/api';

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

const COUNTRY_CURRENCY_MAP: Record<string, string> = {
  NZ: 'NZD',
  AU: 'AUD',
  GB: 'GBP',
  US: 'USD',
  CA: 'CAD',
  EU: 'EUR',
  DE: 'EUR',
  FR: 'EUR',
  IT: 'EUR',
  ES: 'EUR',
  NL: 'EUR',
  JP: 'JPY',
  CN: 'CNY',
  SG: 'SGD',
  IN: 'INR',
  ZA: 'ZAR',
  SE: 'SEK',
  NO: 'NOK',
  DK: 'DKK',
  CH: 'CHF',
  BR: 'BRL',
  AE: 'AED',
};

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

export function LocationSetupModal() {
  const { refreshUser } = useAuth();
  const [dismissed, setDismissed] = useState(false);
  const [saving, setSaving] = useState(false);
  const [timezone, setTimezone] = useState('');
  const [countryCode, setCountryCode] = useState('');
  const [preferredCurrency, setPreferredCurrency] = useState('');

  if (dismissed) return null;

  const handleCountryChange = (value: string) => {
    setCountryCode(value);
    const suggested = COUNTRY_CURRENCY_MAP[value];
    if (suggested && !preferredCurrency) {
      setPreferredCurrency(suggested);
    }
  };

  const handleSave = async () => {
    if (!timezone || !preferredCurrency) return;
    setSaving(true);
    try {
      await api.updateProfile(
        undefined,
        undefined,
        timezone,
        countryCode || undefined,
        preferredCurrency,
      );
      await refreshUser();
      setDismissed(true);
    } catch (err) {
      console.error('Failed to save location preferences', err);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50">
      <div className="bg-white dark:bg-gray-800 rounded-xl shadow-xl w-full max-w-md mx-4 p-6">
        <div className="mb-4">
          <h2 className="text-xl font-bold text-gray-900 dark:text-gray-100">Welcome to GiftGoblin!</h2>
          <p className="mt-1 text-sm text-gray-600 dark:text-gray-400">
            Set your location preferences so prices are shown in your local currency and times are correct for your timezone.
          </p>
        </div>

        <div className="space-y-4">
          <div>
            <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
              Timezone <span className="text-red-500">*</span>
            </label>
            <select
              value={timezone}
              onChange={(e) => setTimezone(e.target.value)}
              className="w-full rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-700 px-3 py-2 text-sm text-gray-900 dark:text-gray-100 focus:border-goblin-500 focus:outline-none focus:ring-1 focus:ring-goblin-500"
            >
              <option value="">Select your timezone…</option>
              {TIMEZONES.map((tz) => (
                <option key={tz.value} value={tz.value}>{tz.label}</option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
              Country
            </label>
            <select
              value={countryCode}
              onChange={(e) => handleCountryChange(e.target.value)}
              className="w-full rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-700 px-3 py-2 text-sm text-gray-900 dark:text-gray-100 focus:border-goblin-500 focus:outline-none focus:ring-1 focus:ring-goblin-500"
            >
              <option value="">Select your country…</option>
              {COUNTRIES.map((c) => (
                <option key={c.value} value={c.value}>{c.label}</option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
              Preferred Currency <span className="text-red-500">*</span>
            </label>
            <select
              value={preferredCurrency}
              onChange={(e) => setPreferredCurrency(e.target.value)}
              className="w-full rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-700 px-3 py-2 text-sm text-gray-900 dark:text-gray-100 focus:border-goblin-500 focus:outline-none focus:ring-1 focus:ring-goblin-500"
            >
              <option value="">Select your currency…</option>
              {CURRENCIES.map((c) => (
                <option key={c.value} value={c.value}>{c.label}</option>
              ))}
            </select>
            <p className="mt-1 text-xs text-gray-500 dark:text-gray-400">
              Item prices will be converted to this currency for display.
            </p>
          </div>
        </div>

        <div className="mt-6 flex items-center justify-between">
          <button
            onClick={() => setDismissed(true)}
            className="text-sm text-gray-500 hover:text-gray-700 dark:text-gray-400 dark:hover:text-gray-200 underline"
          >
            Skip for now
          </button>
          <button
            onClick={handleSave}
            disabled={saving || !timezone || !preferredCurrency}
            className="px-4 py-2 bg-goblin-600 hover:bg-goblin-700 disabled:bg-goblin-300 text-white text-sm font-medium rounded-lg transition-colors"
          >
            {saving ? 'Saving…' : 'Save Preferences'}
          </button>
        </div>
      </div>
    </div>
  );
}
