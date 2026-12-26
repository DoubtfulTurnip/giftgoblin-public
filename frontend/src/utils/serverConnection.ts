import { Capacitor } from '@capacitor/core';

const KEY = 'giftgoblin_server_origin';
export const BUNDLED_ORIGIN = 'https://localhost';

export function normaliseServerOrigin(input: string): string {
  const raw = input.trim();
  if (!raw || raw.length > 2048) throw new Error('Enter your GiftGoblin server address.');
  if (Array.from(raw).some(ch => ch.charCodeAt(0) <= 32 || ch.charCodeAt(0) === 127 || ch.charCodeAt(0) === 92) || raw.startsWith('/')) throw new Error('Enter a valid HTTPS address.');
  const withScheme = raw.includes('://') ? raw : 'https://' + raw;
  let parsed: URL;
  try { parsed = new URL(withScheme); } catch { throw new Error('Enter a valid HTTPS address.'); }
  if (parsed.protocol !== 'https:' || !parsed.hostname || parsed.username || parsed.password ||
      parsed.pathname !== '/' || parsed.search || parsed.hash) {
    throw new Error('Use the HTTPS server address only, without a path, username, password or query.');
  }
  if (parsed.origin === BUNDLED_ORIGIN) throw new Error('Enter the address of your server, not this app.');
  return parsed.origin;
}

export function isBundledAndroid(): boolean {
  return Capacitor.isNativePlatform() && window.location.origin === BUNDLED_ORIGIN;
}

export function nativeServerOrigin(): string | null {
  if (!isBundledAndroid()) return null;
  try {
    const saved = localStorage.getItem(KEY);
    return saved ? normaliseServerOrigin(saved) : null;
  } catch {
    return null;
  }
}

export function publicOrigin(): string {
  return nativeServerOrigin() ?? window.location.origin;
}

type ServerCapabilities = {
  local: boolean;
  oidc: boolean;
  provider: string;
  setupRequired: boolean;
};

async function readJson(origin: string, path: string, signal: AbortSignal): Promise<Record<string, unknown>> {
  const response = await fetch(origin + path, {
    method: 'GET', credentials: 'omit', redirect: 'error', cache: 'no-store',
    referrerPolicy: 'no-referrer', signal,
  });
  if (!response.ok || !response.headers.get('content-type')?.includes('application/json')) {
    throw new Error('The server did not return a GiftGoblin response.');
  }
  const reader = response.body?.getReader();
  if (!reader) throw new Error('The server response was empty.');
  const decoder = new TextDecoder();
  let data = '', bytes = 0;
  try {
    for (;;) {
      const chunk = await reader.read();
      if (chunk.done) break;
      bytes += chunk.value.byteLength;
      if (bytes > 32768) throw new Error('The server response was unexpectedly large.');
      data += decoder.decode(chunk.value, { stream: true });
    }
    data += decoder.decode();
  } finally {
    await reader.cancel().catch(() => {});
  }
  const parsed = JSON.parse(data);
  if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) throw new Error('Invalid server response.');
  return parsed as Record<string, unknown>;
}

export async function checkServer(input: string, signal: AbortSignal): Promise<{ origin: string; capabilities: ServerCapabilities }> {
  const origin = normaliseServerOrigin(input);
  const [setup, config] = await Promise.all([
    readJson(origin, '/api/auth/setup/status', signal),
    readJson(origin, '/api/auth/config', signal),
  ]);
  if (typeof setup.setup_required !== 'boolean' || typeof config.local_login_enabled !== 'boolean' ||
      typeof config.oauth_login_enabled !== 'boolean' || typeof config.oauth_configured !== 'boolean') {
    throw new Error('This does not look like a compatible GiftGoblin server.');
  }
  const local = config.local_login_enabled;
  const oidc = config.oauth_login_enabled && config.oauth_configured;
  if (!setup.setup_required && !local && !oidc) throw new Error('No sign-in method is enabled. Ask your server administrator.');
  return {
    origin,
    capabilities: {
      local, oidc, provider: typeof config.oauth_provider_name === 'string' ? config.oauth_provider_name.slice(0, 80) : 'Single sign-on',
      setupRequired: setup.setup_required,
    },
  };
}

export async function changeNativeServer(origin: string | null): Promise<void> {
  if (!isBundledAndroid()) throw new Error('Server settings are available in the Android app.');
  const verified = origin === null ? null : normaliseServerOrigin(origin);
  // This storage belongs solely to the bundled app. A different server must never
  // receive old access tokens, PKCE verifier, guest links or cached account data.
  try { if ('caches' in window) for (const key of await caches.keys()) await caches.delete(key); } catch {}
  localStorage.clear();
  sessionStorage.clear();
  if (verified !== null) localStorage.setItem(KEY, verified);
  window.location.replace('/');
}
