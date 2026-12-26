import assert from 'node:assert/strict';
import { test } from 'node:test';
import { createServer } from 'vite';

test('public Android server setup validates private HTTPS origins and capabilities', async () => {
  const server = await createServer({ server: { middlewareMode: true, watch: null }, appType: 'custom', configFile: false });
  const oldFetch = globalThis.fetch;
  try {
    const { normaliseServerOrigin, checkServer } = await server.ssrLoadModule('/src/utils/serverConnection.ts');
    assert.equal(normaliseServerOrigin('192.168.1.10:8443'), 'https://192.168.1.10:8443');
    assert.equal(normaliseServerOrigin('gift.example.test'), 'https://gift.example.test');
    for (const bad of ['http://gift.example.test', 'https://user:pass@gift.example.test', 'https://gift.example.test/x', 'https://gift.example.test?a=b', 'https://localhost', 'https://example.test\\bad']) {
      assert.throws(() => normaliseServerOrigin(bad));
    }
    let oidc = false;
    globalThis.fetch = async (url, options) => {
      assert.ok(url.startsWith('https://gift.example.test/api/auth/'));
      assert.equal(options.credentials, 'omit');
      assert.equal(options.redirect, 'error');
      return Response.json(url.endsWith('/status') ? { setup_required: false } :
        { local_login_enabled: !oidc, oauth_login_enabled: oidc, oauth_configured: oidc });
    };
    const signal = new AbortController().signal;
    assert.equal((await checkServer('gift.example.test', signal)).capabilities.local, true);
    oidc = true;
    const result = await checkServer('gift.example.test', signal);
    assert.equal(result.capabilities.local, false);
    assert.equal(result.capabilities.oidc, true);
    globalThis.fetch = async () => Response.json({ invalid: true });
    await assert.rejects(checkServer('gift.example.test', signal));
  } finally {
    globalThis.fetch = oldFetch;
    await server.close();
  }
});
