import { Capacitor } from '@capacitor/core';
import { Browser } from '@capacitor/browser';
import { isBundledAndroid } from './serverConnection';

export const APP_CALLBACK_URL = 'giftgoblin://oauth/callback';

export const isNativeApp = () => Capacitor.isNativePlatform();

export function parseAppCallback(url: string): string | null {
  try {
    const parsed = new URL(url);
    if (parsed.protocol !== 'giftgoblin:' || parsed.host !== 'oauth' || parsed.pathname !== '/callback') {
      return null;
    }
    const code = parsed.searchParams.get('code');
    const state = parsed.searchParams.get('state');
    if (!code || !state) return null;
    return new URLSearchParams({ code, state }).toString();
  } catch {
    return null;
  }
}

export function parseAppLink(url: string, allowedHost?: string): string | null {
  try {
    const parsed = new URL(url);
    if (parsed.protocol !== 'https:') return null;
    if (allowedHost && parsed.host !== allowedHost) return null;
    if (parsed.pathname.startsWith('/oauth') || parsed.pathname.startsWith('/login')) return null;
    return `${parsed.pathname}${parsed.search}${parsed.hash}`;
  } catch {
    return null;
  }
}

export function safeInAppPath(value: unknown): string | null {
  if (typeof value !== 'string' || !value.startsWith('/') || value.startsWith('//') || value.startsWith('/\\')) return null;
  return value;
}

export async function openAuthUrl(url: string): Promise<void> {
  if (isNativeApp()) {
    if (isBundledAndroid()) {
      const target = new URL(url);
      if (target.protocol !== 'https:' || target.username || target.password) throw new Error('Sign-in requires a secure HTTPS browser address.');
    }
    await Browser.open({ url });
  } else {
    window.location.href = url;
  }
}

export function isAppLoginState(state: string): boolean {
  try {
    const payload = state.split('.')[1].replace(/-/g, '+').replace(/_/g, '/');
    return JSON.parse(atob(payload)).client === 'app';
  } catch {
    return false;
  }
}
