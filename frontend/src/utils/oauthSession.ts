const VERIFIER_KEY = 'oauth_code_verifier';
const STATE_KEY = 'oauth_transaction_state';
const SERVER_KEY = 'oauth_server_origin';

const base64Url = (bytes: Uint8Array) =>
  btoa(String.fromCharCode(...bytes)).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');

function store(native: boolean): Storage {
  // Native redirects return through the app callback; web redirects stay in the initiating tab.
  return native ? localStorage : sessionStorage;
}

export async function beginOAuthLogin(native: boolean, serverOrigin: string | null = null): Promise<string> {
  if (!globalThis.crypto?.subtle) throw new Error('SSO requires a secure HTTPS browser context.');
  const storage = store(native);
  const verifier = base64Url(crypto.getRandomValues(new Uint8Array(32)));
  const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(verifier));
  storage.removeItem(STATE_KEY);
  storage.removeItem(SERVER_KEY);
  if (serverOrigin) storage.setItem(SERVER_KEY, serverOrigin);
  storage.setItem(VERIFIER_KEY, verifier);
  return base64Url(new Uint8Array(digest));
}

export function rememberOAuthState(native: boolean, authUrl: string, serverOrigin: string | null = null): void {
  const storage = store(native);
  const parsed = new URL(authUrl);
  if (serverOrigin && (parsed.protocol !== 'https:' || parsed.username || parsed.password || storage.getItem(SERVER_KEY) !== serverOrigin)) throw new Error('Could not start sign-in securely.');
  const state = parsed.searchParams.get('state');
  if (!state || !storage.getItem(VERIFIER_KEY)) throw new Error('Could not start sign-in securely.');
  storage.setItem(STATE_KEY, state);
}

export function takeOAuthVerifier(native: boolean, state: string, serverOrigin: string | null = null): string | undefined {
  const storage = store(native);
  if (!state || storage.getItem(STATE_KEY) !== state || storage.getItem(SERVER_KEY) !== serverOrigin) return undefined;
  const verifier = storage.getItem(VERIFIER_KEY);
  storage.removeItem(STATE_KEY);
  storage.removeItem(VERIFIER_KEY);
  storage.removeItem(SERVER_KEY);
  return verifier ?? undefined;
}
