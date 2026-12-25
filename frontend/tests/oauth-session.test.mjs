import assert from 'node:assert/strict';
import { test } from 'node:test';
import { createServer } from 'vite';

function storage() {
  const entries = new Map();
  return {
    get length() { return entries.size; },
    key: index => [...entries.keys()][index] ?? null,
    getItem: key => entries.get(key) ?? null,
    setItem: (key, value) => entries.set(key, String(value)),
    removeItem: key => entries.delete(key),
  };
}

test('web OAuth sends its own S256 challenge and web client binding', async () => {
  Object.defineProperty(globalThis, 'localStorage', { value: storage(), configurable: true });
  Object.defineProperty(globalThis, 'sessionStorage', { value: storage(), configurable: true });
  globalThis.window = { __APP_CONFIG__: { API_URL: 'https://shop.example' }, addEventListener() {}, location: { pathname: '/login' } };
  const server = await createServer({ server: { middlewareMode: true, watch: null }, appType: 'custom', configFile: false });
  try {
    const { default: api } = await server.ssrLoadModule('/src/services/api.ts');
    let params;
    api.axios.defaults.adapter = async config => {
      params = config.params;
      return { data: { auth_url: 'https://identity.example/authorize?state=fixture' }, status: 200, statusText: 'OK', headers: {}, config };
    };
    await api.getOAuthUrl('A'.repeat(43), 'web');
    assert.equal(params.client, 'web');
    assert.equal(params.code_challenge, 'A'.repeat(43));

    const { beginOAuthLogin, rememberOAuthState, takeOAuthVerifier } = await server.ssrLoadModule('/src/utils/oauthSession.ts');
    const webChallenge = await beginOAuthLogin(false);
    rememberOAuthState(false, 'https://identity.example/authorize?state=web-state');
    assert.equal(localStorage.getItem('oauth_code_verifier'), null);
    assert.equal(takeOAuthVerifier(false, 'another-tab'), undefined);
    assert.equal(takeOAuthVerifier(true, 'web-state'), undefined);
    const verifier = takeOAuthVerifier(false, 'web-state');
    const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(verifier));
    assert.equal(Buffer.from(digest).toString('base64url'), webChallenge);
    assert.equal(takeOAuthVerifier(false, 'web-state'), undefined);

    const appChallenge = await beginOAuthLogin(true);
    rememberOAuthState(true, 'https://identity.example/authorize?state=app-state');
    assert.equal(sessionStorage.getItem('oauth_code_verifier'), null);
    assert.equal(takeOAuthVerifier(false, 'app-state'), undefined);
    const appVerifier = takeOAuthVerifier(true, 'app-state');
    assert.equal(Buffer.from(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(appVerifier))).toString('base64url'), appChallenge);
    assert.equal(takeOAuthVerifier(true, 'app-state'), undefined);
  } finally {
    await server.close();
  }
});
