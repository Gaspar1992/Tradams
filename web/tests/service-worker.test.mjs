import assert from 'node:assert/strict';
import { mkdtempSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { describe, it } from 'node:test';
import vm from 'node:vm';

import {
  CACHE_PREFIX,
  PRECACHE_CONCURRENCY,
  RVMPLAYER_CDN_URL,
  generateServiceWorker,
} from '../scripts/generate-sw.mjs';
import {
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
    AbortController,
    setTimeout,
    clearTimeout,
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
    hasListener(type) {
      return listeners.has(type);
    },
    get registeredListeners() {
      return Array.from(listeners.keys());
    },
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

      // Verify generated sw.js omits dead TRADAMS_SW_PING message listener
      assert.doesNotMatch(swSource, /TRADAMS_SW_PING/);
      assert.doesNotMatch(swSource, /addEventListener\(\s*['"]message['"]/);
      assert.equal(runtime.hasListener('message'), false);
      assert.deepEqual(runtime.registeredListeners, ['install', 'activate', 'fetch']);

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

  it('precaches same-origin assets concurrently and uses cache: default only for hashed /_astro/* bundles', async () => {
    const tempDir = mkdtempSync(join(tmpdir(), 'tradams-sw-parallel-'));
    try {
      mkdirSync(join(tempDir, '_astro'), { recursive: true });
      writeFileSync(join(tempDir, 'index.html'), '<html>portal</html>');
      writeFileSync(join(tempDir, 'site.webmanifest'), '{}');
      writeFileSync(join(tempDir, 'favicon.svg'), '<svg/>');
      writeFileSync(join(tempDir, 'icon-192.png'), 'png192');
      writeFileSync(join(tempDir, '_astro', 'app.111.js'), 'export const a = 1;');
      writeFileSync(join(tempDir, '_astro', 'chunk.222.js'), 'export const b = 2;');
      writeFileSync(join(tempDir, '_astro', 'styles.333.css'), 'body{}');
      writeFileSync(join(tempDir, '_astro', 'extra.444.css'), 'main{}');
      writeFileSync(join(tempDir, 'TradAms.dsk'), Buffer.from('MV - CPCEMU Disk-File'));

      const generated = generateServiceWorker({
        distDir: tempDir,
        basePath: '/Tradams/',
        cacheVersionOverride: 'v1.4.0-parallel',
      });
      const swSource = readFileSync(generated.swOutputPath, 'utf8');
      const mockCaches = createMockCacheStorage();

      let inFlight = 0;
      let maxConcurrency = 0;
      const cacheModesByUrl = new Map();

      const runtime = evaluateServiceWorker(swSource, {
        caches: mockCaches,
        fetchImpl: async (url, init = {}) => {
          if (url === RVMPLAYER_CDN_URL) {
            cacheModesByUrl.set(url, init.cache);
            return makeResponse('window.rvmPlayer_cpc6128 = () => {};', { type: 'cors' });
          }

          inFlight += 1;
          if (inFlight > maxConcurrency) {
            maxConcurrency = inFlight;
          }
          cacheModesByUrl.set(url, init.cache);
          await new Promise((resolve) => setTimeout(resolve, 10));
          inFlight -= 1;
          return makeResponse(`asset:${url}`, { type: 'basic' });
        },
      });

      await runtime.dispatchLifecycle('install');

      assert.ok(maxConcurrency > 1, `Expected concurrent precaching (maxConcurrency > 1), got ${maxConcurrency}`);
      assert.ok(
        maxConcurrency <= PRECACHE_CONCURRENCY,
        `Expected bounded concurrency <= ${PRECACHE_CONCURRENCY}, got ${maxConcurrency}`,
      );

      // Immutable hashed /_astro/* assets reuse HTTP cache
      assert.equal(cacheModesByUrl.get('/Tradams/_astro/app.111.js'), 'default');
      assert.equal(cacheModesByUrl.get('/Tradams/_astro/chunk.222.js'), 'default');
      assert.equal(cacheModesByUrl.get('/Tradams/_astro/styles.333.css'), 'default');
      assert.equal(cacheModesByUrl.get('/Tradams/_astro/extra.444.css'), 'default');

      // Mutable unhashed assets retain cache: 'reload'
      assert.equal(cacheModesByUrl.get('/Tradams/'), 'reload');
      assert.equal(cacheModesByUrl.get('/Tradams/site.webmanifest'), 'reload');
      assert.equal(cacheModesByUrl.get('/Tradams/favicon.svg'), 'reload');
      assert.equal(cacheModesByUrl.get('/Tradams/icon-192.png'), 'reload');
      assert.equal(cacheModesByUrl.get('/Tradams/TradAms.dsk'), 'reload');
      assert.equal(runtime.skipWaitingCalled, true);
    } finally {
      rmSync(tempDir, { recursive: true, force: true });
    }
  });

  it('completes install and caches same-origin assets when CDN fetch rejects or times out', async () => {
    const tempDir = mkdtempSync(join(tmpdir(), 'tradams-sw-cdn-timeout-'));
    try {
      mkdirSync(join(tempDir, '_astro'), { recursive: true });
      writeFileSync(join(tempDir, 'index.html'), '<html>portal</html>');
      writeFileSync(join(tempDir, 'site.webmanifest'), '{}');
      writeFileSync(join(tempDir, '_astro', 'app.111.js'), 'export {};');
      writeFileSync(join(tempDir, 'TradAms.dsk'), Buffer.from('MV - CPCEMU Disk-File'));

      // Case 1: CDN network error
      const generatedReject = generateServiceWorker({
        distDir: tempDir,
        basePath: '/Tradams/',
        cacheVersionOverride: 'v1.4.0-cdn-reject',
      });
      const rejectCaches = createMockCacheStorage();
      const rejectRuntime = evaluateServiceWorker(readFileSync(generatedReject.swOutputPath, 'utf8'), {
        caches: rejectCaches,
        fetchImpl: async (url) => {
          if (url === RVMPLAYER_CDN_URL) {
            throw new Error('CDN unreachable');
          }
          return makeResponse(`asset:${url}`, { type: 'basic' });
        },
      });

      await rejectRuntime.dispatchLifecycle('install');
      assert.equal(rejectRuntime.skipWaitingCalled, true);
      const rejectBucket = rejectCaches.store.get(generatedReject.cacheName);
      assert.ok(rejectBucket.has('/Tradams/'));
      assert.ok(rejectBucket.has('/Tradams/site.webmanifest'));
      assert.ok(rejectBucket.has('/Tradams/_astro/app.111.js'));
      assert.ok(rejectBucket.has('/Tradams/TradAms.dsk'));
      assert.equal(rejectBucket.has(RVMPLAYER_CDN_URL), false);

      // Case 2: CDN hangs and hits AbortController timeout
      const generatedTimeout = generateServiceWorker({
        distDir: tempDir,
        basePath: '/Tradams/',
        cacheVersionOverride: 'v1.4.0-cdn-timeout',
        cdnPrecacheTimeoutMs: 25,
      });
      const timeoutCaches = createMockCacheStorage();
      let cdnAbortObserved = false;
      const timeoutRuntime = evaluateServiceWorker(readFileSync(generatedTimeout.swOutputPath, 'utf8'), {
        caches: timeoutCaches,
        fetchImpl: async (url, init = {}) => {
          if (url === RVMPLAYER_CDN_URL) {
            assert.ok(init.signal, 'Expected AbortSignal for CDN precache fetch');
            return await new Promise((_, reject) => {
              init.signal.addEventListener(
                'abort',
                () => {
                  cdnAbortObserved = true;
                  reject(new Error('Aborted due to timeout'));
                },
                { once: true },
              );
            });
          }
          return makeResponse(`asset:${url}`, { type: 'basic' });
        },
      });

      await timeoutRuntime.dispatchLifecycle('install');
      assert.equal(cdnAbortObserved, true);
      assert.equal(timeoutRuntime.skipWaitingCalled, true);
      const timeoutBucket = timeoutCaches.store.get(generatedTimeout.cacheName);
      assert.ok(timeoutBucket.has('/Tradams/'));
      assert.ok(timeoutBucket.has('/Tradams/_astro/app.111.js'));
      assert.ok(timeoutBucket.has('/Tradams/TradAms.dsk'));
      assert.equal(timeoutBucket.has(RVMPLAYER_CDN_URL), false);
    } finally {
      rmSync(tempDir, { recursive: true, force: true });
    }
  });

  it('rejects opaque cross-origin CDN responses from Cache Storage during install and fetch', async () => {
    const tempDir = mkdtempSync(join(tmpdir(), 'tradams-sw-opaque-'));
    try {
      writeFileSync(join(tempDir, 'index.html'), '<html></html>');
      writeFileSync(join(tempDir, 'TradAms.dsk'), Buffer.from('MV - CPCEMU Disk-File'));
      const generated = generateServiceWorker({
        distDir: tempDir,
        basePath: '/Tradams/',
        cacheVersionOverride: 'v1.4.0-opaque',
      });
      const swSource = readFileSync(generated.swOutputPath, 'utf8');
      const mockCaches = createMockCacheStorage();

      const runtime = evaluateServiceWorker(swSource, {
        caches: mockCaches,
        fetchImpl: async (reqOrUrl) => {
          const url = typeof reqOrUrl === 'string' ? reqOrUrl : reqOrUrl.url;
          if (url === RVMPLAYER_CDN_URL) {
            return makeResponse('', { status: 0, type: 'opaque' });
          }
          return makeResponse('ok', { type: 'basic' });
        },
      });

      await runtime.dispatchLifecycle('install');
      assert.equal(runtime.skipWaitingCalled, true);
      const bucket = mockCaches.store.get(generated.cacheName);
      assert.ok(bucket.has('/Tradams/'));
      assert.ok(bucket.has('/Tradams/TradAms.dsk'));
      assert.equal(bucket.has(RVMPLAYER_CDN_URL), false);

      // Runtime fetch must also never store an opaque CDN response in Cache Storage
      const cdnFetch = runtime.dispatchFetch({
        method: 'GET',
        mode: 'cors',
        url: RVMPLAYER_CDN_URL,
      });
      assert.equal(cdnFetch.responded, true);
      const cdnResp = await cdnFetch.responsePromise;
      assert.equal(cdnResp.type, 'opaque');
      assert.equal(bucket.has(RVMPLAYER_CDN_URL), false);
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
      labelKey: '',
    });
    assert.deepEqual(resolveOfflineBadgeState({ swReady: true, online: true }), {
      visible: true,
      mode: 'ready',
      labelKey: 'offline.ready',
    });
    assert.deepEqual(resolveOfflineBadgeState({ swReady: true, online: false }), {
      visible: true,
      mode: 'offline',
      labelKey: 'offline.mode',
    });
    assert.deepEqual(resolveOfflineBadgeState({ swReady: false, online: false }), {
      visible: true,
      mode: 'offline',
      labelKey: 'offline.mode',
    });
  });

  it('registers SW via bundled Astro module script in BaseLayout.astro while preserving CSP', () => {
    const layout = readFileSync(baseLayoutPath, 'utf8');
    assert.match(layout, /worker-src 'self' blob:/);
    assert.match(layout, /script-src 'self' https:\/\/cdn\.rvmplayer\.org 'wasm-unsafe-eval' blob:/);
    assert.match(layout, /import \{ registerTradamsServiceWorker \} from '\.\.\/utils\/serviceWorker';/);
    assert.doesNotMatch(layout, /<script[^>]*is:inline[^>]*>[\s\S]*registerTradamsServiceWorker/);
    assert.match(layout, /window\.addEventListener\('load',\s*scheduleServiceWorkerRegistration/);
    assert.match(layout, /requestIdleCallback/);
    assert.match(layout, /setTimeout/);
  });
});
