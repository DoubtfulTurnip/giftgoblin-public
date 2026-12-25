import { Capacitor } from '@capacitor/core';
import { Browser } from '@capacitor/browser';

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

const VERIFIER_KEY = 'oauth_code_verifier';

const base64Url = (bytes: Uint8Array) =>
  btoa(String.fromCharCode(...bytes)).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');

export async function beginAppLogin(): Promise<string> {
  const verifier = base64Url(crypto.getRandomValues(new Uint8Array(32)));
  const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(verifier));
  localStorage.setItem(VERIFIER_KEY, verifier);
  return base64Url(new Uint8Array(digest));
}

export function takeCodeVerifier(): string | undefined {
  const verifier = localStorage.getItem(VERIFIER_KEY);
  localStorage.removeItem(VERIFIER_KEY);
  return verifier ?? undefined;
}
