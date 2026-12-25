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

test('a previous account response cannot repopulate another session cache', async () => {
  Object.defineProperty(globalThis, 'localStorage', { value: storage(), configurable: true });
  Object.defineProperty(globalThis, 'sessionStorage', { value: storage(), configurable: true });
  globalThis.window = { __APP_CONFIG__: { API_URL: 'https://shop.example' }, addEventListener() {}, location: { pathname: '/wishlists' } };
  const server = await createServer({ server: { middlewareMode: true, watch: null }, appType: 'custom', configFile: false });
  try {
    const { default: api } = await server.ssrLoadModule('/src/services/api.ts');
    api.setToken('session-a');
    let resolveRequest;
    let requestEntered;
    const entered = new Promise(resolve => { requestEntered = resolve; });
    api.axios.defaults.adapter = config => new Promise(resolve => {
      resolveRequest = () => resolve({ data: [{ title: 'private A' }], status: 200, statusText: 'OK', headers: {}, config });
      requestEntered();
    });
    const response = api.axios.get('/api/lists');
    await entered;
    api.setToken('session-b');
    resolveRequest();
    await assert.rejects(response);
    assert.equal([...Array(localStorage.length).keys()].map(i => localStorage.key(i)).filter(k => k.startsWith('gg_cache:')).length, 0);

    // The still-current account may see its own saved copy while offline.
    api.axios.defaults.adapter = async config => ({ data: [{ title: 'private B' }], status: 200, statusText: 'OK', headers: {}, config });
    await api.axios.get('/api/lists');
    api.axios.defaults.adapter = async config => { throw { config }; };
    assert.deepEqual((await api.axios.get('/api/lists')).data, [{ title: 'private B' }]);

    // A late 401 from account B cannot log account C out.
    let rejectRequest;
    let rejectEntered;
    const rejecting = new Promise(resolve => { rejectEntered = resolve; });
    api.axios.defaults.adapter = config => new Promise((_, reject) => {
      rejectRequest = () => reject({ config, response: { status: 401 } });
      rejectEntered();
    });
    const late401 = api.axios.get('/api/lists');
    await rejecting;
    api.setToken('session-c');
    rejectRequest();
    await assert.rejects(late401);
    assert.equal(localStorage.getItem('access_token'), 'session-c');

    // Clear React Query's independent in-memory cache and session counters across switches.
    const { queryClient } = await server.ssrLoadModule('/src/utils/queryClient.ts');
    queryClient.setQueryData(['wishlists'], ['private C']);
    sessionStorage.setItem('gg_session', JSON.stringify({ wishlists_created: 4 }));
    api.logout();
    assert.equal(queryClient.getQueryData(['wishlists']), undefined);
    assert.equal(sessionStorage.getItem('gg_session'), null);
    assert.equal(localStorage.getItem('access_token'), null);
  } finally {
    await server.close();
  }
});
