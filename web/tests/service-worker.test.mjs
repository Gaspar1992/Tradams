import assert from 'node:assert/strict';
import { mkdtempSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { describe, it } from 'node:test';
import vm from 'node:vm';

import {
  CACHE_PREFIX,
  RVMPLAYER_CDN_URL,
  generateServiceWorker,
} from '../scripts/generate-sw.mjs';
import {
  getOfflineRecoveryConfig,
  normalizeSwBasePath,
  resolveOfflineBadgeState,
} from '../src/utils/serviceWorker.ts';

const baseLayoutPath = new URL('../src/layouts/BaseLayout.astro', import.meta.url).pathname;

function createMockCacheStorage(initialCaches = {}) {
  const store = new Map();
  for (const [name, entries] of Object.entries(initialCaches)) {
    store.set(name, new Map(Object.entries(entries)));
  }

  return {
    store,
    async open(name) {
      if (!store.has(name)) {
        store.set(name, new Map());
      }
      const bucket = store.get(name);
      return {
        async put(reqOrUrl, response) {
          const key = typeof reqOrUrl === 'string' ? reqOrUrl : reqOrUrl.url;
          bucket.set(key, response);
        },
        async match(reqOrUrl) {
          const key = typeof reqOrUrl === 'string' ? reqOrUrl : reqOrUrl.url;
          if (bucket.has(key)) return bucket.get(key);
          try {
            const parsed = new URL(key, 'https://gaspar1992.github.io');
            if (bucket.has(parsed.pathname)) return bucket.get(parsed.pathname);
          } catch {
            // ignore
          }
          return undefined;
        },
      };
    },
    async keys() {
      return Array.from(store.keys());
    },
    async delete(name) {
      return store.delete(name);
    },
  };
}

function makeResponse(body, { status = 200, type = 'basic' } = {}) {
  const ok = status >= 200 && status < 300;
  return {
    ok,
    status,
    type,
    body,
    clone() {
      return makeResponse(body, { status, type });
    },
  };
}

function evaluateServiceWorker(swSource, { caches, fetchImpl, clientsList = [] }) {
  const listeners = new Map();
  let skipWaitingCalled = false;
  let claimCalled = false;

  const selfObj = {
    location: { origin: 'https://gaspar1992.github.io' },
    addEventListener(type, fn) {
      listeners.set(type, fn);
    },
    async skipWaiting() {
      skipWaitingCalled = true;
    },
    clients: {
      async claim() {
        claimCalled = true;
      },
      async matchAll() {
        return clientsList;
      },
    },
  };

  vm.runInNewContext(swSource, {
    self: selfObj,
    caches,
    fetch: fetchImpl,
    URL,
    Set,
    Promise,
    Error,
  });

  async function dispatchLifecycle(type) {
    const fn = listeners.get(type);
    assert.ok(fn, `Expected ${type} listener`);
    let pending = Promise.resolve();
    fn({
      waitUntil(promise) {
        pending = promise;
      },
    });
    await pending;
  }

  function dispatchFetch(request) {
    const fn = listeners.get('fetch');
    assert.ok(fn, 'Expected fetch listener');
    let responded = false;
    let responsePromise = null;
    fn({
      request,
      respondWith(promise) {
        responded = true;
        responsePromise = promise;
      },
    });
    return { responded, responsePromise };
  }

  return {
    dispatchLifecycle,
    dispatchFetch,
    get skipWaitingCalled() {
      return skipWaitingCalled;
    },
    get claimCalled() {
      return claimCalled;
    },
  };
}

describe('generateServiceWorker and sw.js runtime behavior', () => {
  it('generates versioned sw.js with shell assets, TradAms.dsk, and CORS RVMPlayer CDN', () => {
    const tempDir = mkdtempSync(join(tmpdir(), 'tradams-sw-test-'));
    try {
      mkdirSync(join(tempDir, '_astro'), { recursive: true });
      writeFileSync(join(tempDir, 'index.html'), '<html><body>TradAms</body></html>');
      writeFileSync(join(tempDir, 'site.webmanifest'), '{"name":"TradAms"}');
      writeFileSync(join(tempDir, 'favicon.svg'), '<svg/>');
      writeFileSync(join(tempDir, 'icon-192.png'), 'png192');
      writeFileSync(join(tempDir, 'icon-512.png'), 'png512');
      writeFileSync(join(tempDir, '_astro', 'index.abc123.css'), 'body{}');
      writeFileSync(join(tempDir, '_astro', 'index.def456.js'), 'console.log(1);');
      writeFileSync(join(tempDir, 'TradAms.dsk'), Buffer.alloc(204544, 0x41));

      const first = generateServiceWorker({ distDir: tempDir, basePath: '/Tradams/' });
      assert.ok(first.cacheName.startsWith(CACHE_PREFIX));
      assert.equal(first.diskUrl, '/Tradams/TradAms.dsk');
      assert.equal(first.cdnUrl, RVMPLAYER_CDN_URL);
      assert.ok(first.appShellUrls.includes('/Tradams/'));
      assert.ok(first.appShellUrls.includes('/Tradams/site.webmanifest'));
      assert.ok(first.appShellUrls.includes('/Tradams/icon-192.png'));
      assert.ok(first.appShellUrls.includes('/Tradams/icon-512.png'));
      assert.ok(first.appShellUrls.includes('/Tradams/_astro/index.abc123.css'));
      assert.ok(first.appShellUrls.includes('/Tradams/_astro/index.def456.js'));

      // Changing TradAms.dsk updates the cache hash
      writeFileSync(join(tempDir, 'TradAms.dsk'), Buffer.alloc(204544, 0x42));
      const second = generateServiceWorker({ distDir: tempDir, basePath: '/Tradams/' });
      assert.notEqual(second.cacheName, first.cacheName);
    } finally {
      rmSync(tempDir, { recursive: true, force: true });
    }
  });

  it('precaches CORS CDN + disk, cleans up obsolete caches on activate, and serves offline cache-first', async () => {
    const tempDir = mkdtempSync(join(tmpdir(), 'tradams-sw-rt-'));
    try {
      mkdirSync(join(tempDir, '_astro'), { recursive: true });
      writeFileSync(join(tempDir, 'index.html'), '<html>portal</html>');
      writeFileSync(join(tempDir, 'site.webmanifest'), '{}');
      writeFileSync(join(tempDir, '_astro', 'app.111.js'), 'export {};');
      writeFileSync(join(tempDir, 'TradAms.dsk'), Buffer.from('MV - CPCEMU Disk-File'));

      const generated = generateServiceWorker({
        distDir: tempDir,
        basePath: '/Tradams/',
        cacheVersionOverride: 'v1.4.0-test2',
      });
      const swSource = readFileSync(generated.swOutputPath, 'utf8');

      const mockCaches = createMockCacheStorage({
        'tradams-precache-v1.3.0-old': { '/Tradams/': makeResponse('old') },
        'unrelated-cache': { '/other': makeResponse('keep') },
      });

      const fetchCalls = [];
      let isOnline = true;
      const postedMessages = [];

      const runtime = evaluateServiceWorker(swSource, {
        caches: mockCaches,
        clientsList: [{ postMessage: (msg) => postedMessages.push(msg) }],
        fetchImpl: async (reqOrUrl, init = {}) => {
          const url = typeof reqOrUrl === 'string' ? reqOrUrl : reqOrUrl.url;
          fetchCalls.push({ url, init });
          if (!isOnline) {
            throw new Error('Offline');
          }
          if (url === RVMPLAYER_CDN_URL) {
            assert.equal(init.mode, 'cors');
            assert.equal(init.credentials, 'omit');
            return makeResponse('window.rvmPlayer_cpc6128 = () => {};', { type: 'cors' });
          }
          return makeResponse(`asset:${url}`, { type: 'basic' });
        },
      });

      // 1. Install precaches app shell, TradAms.dsk, and CORS CDN
      await runtime.dispatchLifecycle('install');
      assert.equal(runtime.skipWaitingCalled, true);
      const currentBucket = mockCaches.store.get(generated.cacheName);
      assert.ok(currentBucket.has('/Tradams/'));
      assert.ok(currentBucket.has('/Tradams/TradAms.dsk'));
      assert.ok(currentBucket.has(RVMPLAYER_CDN_URL));
      assert.equal(currentBucket.get(RVMPLAYER_CDN_URL).type, 'cors');

      // 2. Activate removes obsolete tradams-precache-* cache and keeps unrelated caches
      await runtime.dispatchLifecycle('activate');
      assert.equal(runtime.claimCalled, true);
      assert.equal(mockCaches.store.has('tradams-precache-v1.3.0-old'), false);
      assert.equal(mockCaches.store.has('unrelated-cache'), true);
      assert.equal(mockCaches.store.has(generated.cacheName), true);
      assert.equal(postedMessages[0]?.type, 'TRADAMS_SW_READY');

      // 3. Offline: cache-first serves TradAms.dsk and CDN with zero network fetches
      isOnline = false;
      const callsBeforeOffline = fetchCalls.length;

      const dskFetch = runtime.dispatchFetch({
        method: 'GET',
        mode: 'cors',
        url: 'https://gaspar1992.github.io/Tradams/TradAms.dsk',
      });
      assert.equal(dskFetch.responded, true);
      const dskResp = await dskFetch.responsePromise;
      assert.equal(dskResp.ok, true);

      const cdnFetch = runtime.dispatchFetch({
        method: 'GET',
        mode: 'cors',
        url: RVMPLAYER_CDN_URL,
      });
      assert.equal(cdnFetch.responded, true);
      const cdnResp = await cdnFetch.responsePromise;
      assert.equal(cdnResp.ok, true);
      assert.equal(cdnResp.type, 'cors');

      assert.equal(fetchCalls.length, callsBeforeOffline);

      // 4. Offline navigation falls back to cached /Tradams/
      const navFetch = runtime.dispatchFetch({
        method: 'GET',
        mode: 'navigate',
        url: 'https://gaspar1992.github.io/Tradams/',
      });
      assert.equal(navFetch.responded, true);
      const navResp = await navFetch.responsePromise;
      assert.equal(navResp.ok, true);

      // 5. External GitHub links and /Tradams/sw.js are not intercepted
      const ghFetch = runtime.dispatchFetch({
        method: 'GET',
        mode: 'navigate',
        url: 'https://github.com/Gaspar1992/Tradams/releases/tag/v1.4.0',
      });
      assert.equal(ghFetch.responded, false);

      const swSelfFetch = runtime.dispatchFetch({
        method: 'GET',
        mode: 'same-origin',
        url: 'https://gaspar1992.github.io/Tradams/sw.js',
      });
      assert.equal(swSelfFetch.responded, false);
    } finally {
      rmSync(tempDir, { recursive: true, force: true });
    }
  });

  it('rejects opaque cross-origin CDN responses during install', async () => {
    const tempDir = mkdtempSync(join(tmpdir(), 'tradams-sw-opaque-'));
    try {
      writeFileSync(join(tempDir, 'index.html'), '<html></html>');
      const generated = generateServiceWorker({
        distDir: tempDir,
        basePath: '/Tradams/',
        cacheVersionOverride: 'v1.4.0-opaque',
      });
      const swSource = readFileSync(generated.swOutputPath, 'utf8');
      const mockCaches = createMockCacheStorage();

      const runtime = evaluateServiceWorker(swSource, {
        caches: mockCaches,
        fetchImpl: async (url) => {
          if (url === RVMPLAYER_CDN_URL) {
            return makeResponse('', { status: 0, type: 'opaque' });
          }
          return makeResponse('ok', { type: 'basic' });
        },
      });

      await assert.rejects(() => runtime.dispatchLifecycle('install'), /Failed to precache CORS asset/);
      const bucket = mockCaches.store.get(generated.cacheName);
      assert.equal(bucket?.has(RVMPLAYER_CDN_URL) ?? false, false);
    } finally {
      rmSync(tempDir, { recursive: true, force: true });
    }
  });
});

describe('client Service Worker helpers and BaseLayout wiring', () => {
  it('normalizes base paths consistently', () => {
    assert.equal(normalizeSwBasePath('/Tradams'), '/Tradams/');
    assert.equal(normalizeSwBasePath('/Tradams/'), '/Tradams/');
    assert.equal(normalizeSwBasePath('Tradams'), '/Tradams/');
  });

  it('resolves offline badge state for hidden, online ready, and offline mode', () => {
    assert.deepEqual(resolveOfflineBadgeState({ swReady: false, online: true }), {
      visible: false,
      mode: 'hidden',
      label: '',
    });
    assert.deepEqual(resolveOfflineBadgeState({ swReady: true, online: true }), {
      visible: true,
      mode: 'ready',
      label: 'Listo sin conexión',
    });
    assert.deepEqual(resolveOfflineBadgeState({ swReady: true, online: false }), {
      visible: true,
      mode: 'offline',
      label: 'Modo sin conexión',
    });
    assert.deepEqual(resolveOfflineBadgeState({ swReady: false, online: false }), {
      visible: true,
      mode: 'offline',
      label: 'Modo sin conexión',
    });
  });

  it('returns clear offline-specific recovery copy when offline with empty cache', () => {
    const offlineCdn = getOfflineRecoveryConfig('cdn', { online: false });
    assert.match(offlineCdn.title, /Sin conexión/i);
    assert.match(offlineCdn.message, /primera visita con conexión/i);
    assert.match(offlineCdn.message, /Reintentar carga/i);

    const offlineDisk = getOfflineRecoveryConfig('disk', { online: false });
    assert.match(offlineDisk.title, /Sin conexión/i);
    assert.match(offlineDisk.message, /TradAms\.dsk/);
    assert.match(offlineDisk.message, /Reintentar carga/i);

    const onlineDisk = getOfflineRecoveryConfig('disk', { online: true, status: 404 });
    assert.match(onlineDisk.message, /HTTP 404/);
  });

  it('registers SW via bundled Astro module script in BaseLayout.astro while preserving CSP', () => {
    const layout = readFileSync(baseLayoutPath, 'utf8');
    assert.match(layout, /worker-src 'self' blob:/);
    assert.match(layout, /script-src 'self' https:\/\/cdn\.rvmplayer\.org 'wasm-unsafe-eval' blob:/);
    assert.match(layout, /import \{ registerTradamsServiceWorker \} from '\.\.\/utils\/serviceWorker';/);
    assert.doesNotMatch(layout, /<script[^>]*is:inline[^>]*>[\s\S]*registerTradamsServiceWorker/);
  });
});
