const PREFIX = 'gg_cache:';
const MAX_ENTRY_CHARS = 1_500_000;

const CACHEABLE = [
  '/api/auth/me',
  '/api/users/',
  '/api/lists',
  '/api/items/',
  '/api/groups',
  '/api/achievements',
  '/api/notifications',
  '/api/wishlists/',
  '/api/version',
];

const NEVER_CACHE = ['/api/items/fetch-status', '/api/notifications/web-push', '/secret-santa'];

interface Entry {
  data: unknown;
  savedAt: number;
}

export function isCacheable(method: string | undefined, url: string | undefined): boolean {
  if (!url || (method || 'get').toLowerCase() !== 'get') return false;
  if (NEVER_CACHE.some((part) => url.includes(part))) return false;
  return CACHEABLE.some((prefix) => url.startsWith(prefix));
}

export async function cacheKey(token: string, url: string, params?: unknown): Promise<string | null> {
  // An opaque session digest prevents cached data from crossing account changes or tabs.
  // On insecure origins where Web Crypto is unavailable, skip persistent caching safely.
  if (!globalThis.crypto?.subtle) return null;
  let digest: ArrayBuffer;
  try {
    digest = await globalThis.crypto.subtle.digest('SHA-256', new TextEncoder().encode(token));
  } catch {
    return null;
  }
  const scope = Array.from(new Uint8Array(digest), byte => byte.toString(16).padStart(2, '0')).join('');
  const entries = params ? Object.entries(params as Record<string, unknown>).sort(([a], [b]) => a.localeCompare(b)) : [];
  const query = entries.length ? JSON.stringify(entries) : '';
  return `${PREFIX}v2:${scope}:${url}${query}`;
}

function removeOldest(): void {
  try {
    let oldestKey: string | null = null;
    let oldest = Infinity;
    for (let i = 0; i < localStorage.length; i++) {
      const key = localStorage.key(i);
      if (!key || !key.startsWith(PREFIX)) continue;
      const entry = JSON.parse(localStorage.getItem(key) || '{}') as Entry;
      if ((entry.savedAt || 0) < oldest) {
        oldest = entry.savedAt || 0;
        oldestKey = key;
      }
    }
    if (oldestKey) localStorage.removeItem(oldestKey);
  } catch {}
}

export function saveCached(key: string, data: unknown): void {
  try {
    const value = JSON.stringify({ data, savedAt: Date.now() } satisfies Entry);
    if (value.length > MAX_ENTRY_CHARS) return;
    for (let attempt = 0; attempt < 5; attempt++) {
      try {
        localStorage.setItem(key, value);
        return;
      } catch {
        removeOldest();
      }
    }
  } catch {}
}

export function loadCached<T = unknown>(key: string): { data: T; savedAt: number } | null {
  try {
    const raw = localStorage.getItem(key);
    if (!raw) return null;
    const entry = JSON.parse(raw) as Entry;
    return { data: entry.data as T, savedAt: entry.savedAt };
  } catch {
    return null;
  }
}

export function clearOfflineCache(): void {
  try {
    const keys: string[] = [];
    for (let i = 0; i < localStorage.length; i++) {
      const key = localStorage.key(i);
      if (key && key.startsWith(PREFIX)) keys.push(key);
    }
    keys.forEach((key) => localStorage.removeItem(key));
  } catch {}
}


/** Remove the legacy account-agnostic cache without deleting current scoped copies. */
export function clearLegacyOfflineCache(): void {
  try {
    const keys: string[] = [];
    for (let i = 0; i < localStorage.length; i++) {
      const key = localStorage.key(i);
      if (key?.startsWith(PREFIX) && !key.startsWith(`${PREFIX}v2:`)) keys.push(key);
    }
    keys.forEach(key => localStorage.removeItem(key));
  } catch {}
}
