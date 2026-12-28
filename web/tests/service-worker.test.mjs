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
  collectPrecacheManifest,
  generateServiceWorker,
} from '../scripts/generate-sw.mjs';
import {
  normalizeSwBasePath,
  resolveOfflineBadgeState,
} from '../src/utils/serviceWorker.ts';

const baseLayoutPath = new URL('../src/layouts/BaseLayout.astro', import.meta.url).pathname;

function createMockCacheStorage(initialCaches = {}) {
  const store = new Map();
  const putCalls = [];
  for (const [name, entries] of Object.entries(initialCaches)) {
    store.set(name, new Map(Object.entries(entries)));
  }

  return {
    store,
    putCalls,
    async open(name) {
      if (!store.has(name)) {
        store.set(name, new Map());
      }
      const bucket = store.get(name);
      return {
        async put(reqOrUrl, response) {
          const key = typeof reqOrUrl === 'string' ? reqOrUrl : reqOrUrl.url;
          putCalls.push({ cacheName: name, key });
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
      assert.equal(runtime.skipWaitingCalled, false);
    } finally {
      rmSync(tempDir, { recursive: true, force: true });
    }
  });

  it('scopes _astro precache manifest to index.html and transitive JS imports while falling back when unreferenced', () => {
    const tempDir = mkdtempSync(join(tmpdir(), 'tradams-sw-scope-'));
    try {
      mkdirSync(join(tempDir, '_astro'), { recursive: true });
      writeFileSync(
        join(tempDir, 'index.html'),
        `<!doctype html><html><head>
          <link rel="stylesheet" href="/Tradams/_astro/index.abc123.css">
          <script type="module" src="/Tradams/_astro/index.def456.js"></script>
        </head><body>TradAms</body></html>`,
      );
      writeFileSync(join(tempDir, 'site.webmanifest'), '{"name":"TradAms"}');
      writeFileSync(join(tempDir, '_astro', 'index.abc123.css'), 'body{color:#fff}');
      writeFileSync(
        join(tempDir, '_astro', 'index.def456.js'),
        'import { t } from "./shared.i18n.js"; console.log(t);',
      );
      writeFileSync(join(tempDir, '_astro', 'shared.i18n.js'), 'export const t = "ok";');
      writeFileSync(join(tempDir, '_astro', 'guide.sec111.css'), '.guide{}');
      writeFileSync(join(tempDir, '_astro', 'releases.sec222.js'), 'console.log("releases");');

      const scoped = collectPrecacheManifest(tempDir, '/Tradams/');
      assert.ok(scoped.appShellUrls.includes('/Tradams/_astro/index.abc123.css'));
      assert.ok(scoped.appShellUrls.includes('/Tradams/_astro/index.def456.js'));
      assert.ok(scoped.appShellUrls.includes('/Tradams/_astro/shared.i18n.js'));
      assert.equal(scoped.appShellUrls.includes('/Tradams/_astro/guide.sec111.css'), false);
      assert.equal(scoped.appShellUrls.includes('/Tradams/_astro/releases.sec222.js'), false);

      // Modifying an excluded secondary-page asset does not alter buildHash
      writeFileSync(join(tempDir, '_astro', 'guide.sec111.css'), '.guide{color:red}');
      const afterExcludedEdit = collectPrecacheManifest(tempDir, '/Tradams/');
      assert.equal(afterExcludedEdit.buildHash, scoped.buildHash);

      // Modifying an included asset does alter buildHash
      writeFileSync(join(tempDir, '_astro', 'index.abc123.css'), 'body{color:#000}');
      const afterIncludedEdit = collectPrecacheManifest(tempDir, '/Tradams/');
      assert.notEqual(afterIncludedEdit.buildHash, scoped.buildHash);

      // Minimal index.html without /_astro/ references falls back to all dist/_astro/ files
      writeFileSync(join(tempDir, 'index.html'), '<html><body>minimal</body></html>');
      const fallback = collectPrecacheManifest(tempDir, '/Tradams/');
      assert.ok(fallback.appShellUrls.includes('/Tradams/_astro/index.abc123.css'));
      assert.ok(fallback.appShellUrls.includes('/Tradams/_astro/guide.sec111.css'));
      assert.ok(fallback.appShellUrls.includes('/Tradams/_astro/releases.sec222.js'));
    } finally {
      rmSync(tempDir, { recursive: true, force: true });
    }
  });

  it('uses cache: default for immutable _astro assets and versioned CDN, and cache: reload for mutable paths', async () => {
    const tempDir = mkdtempSync(join(tmpdir(), 'tradams-sw-cache-mode-'));
    try {
      mkdirSync(join(tempDir, '_astro'), { recursive: true });
      writeFileSync(
        join(tempDir, 'index.html'),
        `<link rel="stylesheet" href="/Tradams/_astro/index.111.css">
         <script type="module" src="/Tradams/_astro/index.222.js"></script>`,
      );
      writeFileSync(join(tempDir, 'site.webmanifest'), '{}');
      writeFileSync(join(tempDir, 'favicon.svg'), '<svg/>');
      writeFileSync(join(tempDir, '_astro', 'index.111.css'), 'body{}');
      writeFileSync(join(tempDir, '_astro', 'index.222.js'), 'export {};');
      writeFileSync(join(tempDir, 'TradAms.dsk'), Buffer.from('DSK'));

      const generated = generateServiceWorker({
        distDir: tempDir,
        basePath: '/Tradams/',
        cacheVersionOverride: 'v1.7.0-cachemode',
      });
      const swSource = readFileSync(generated.swOutputPath, 'utf8');
      const mockCaches = createMockCacheStorage();
      const recordedInits = new Map();

      const runtime = evaluateServiceWorker(swSource, {
        caches: mockCaches,
        fetchImpl: async (url, init = {}) => {
          recordedInits.set(url, init);
          if (url === RVMPLAYER_CDN_URL) {
            return makeResponse('cdn', { type: 'cors' });
          }
          return makeResponse('ok', { type: 'basic' });
        },
      });

      await runtime.dispatchLifecycle('install');

      assert.equal(recordedInits.get('/Tradams/')?.cache, 'reload');
      assert.equal(recordedInits.get('/Tradams/site.webmanifest')?.cache, 'reload');
      assert.equal(recordedInits.get('/Tradams/favicon.svg')?.cache, 'reload');
      assert.equal(recordedInits.get('/Tradams/TradAms.dsk')?.cache, 'reload');
      assert.equal(recordedInits.get('/Tradams/_astro/index.111.css')?.cache, 'default');
      assert.equal(recordedInits.get('/Tradams/_astro/index.222.js')?.cache, 'default');
      assert.deepEqual({ ...recordedInits.get(RVMPLAYER_CDN_URL) }, {
        mode: 'cors',
        credentials: 'omit',
        cache: 'default',
      });
    } finally {
      rmSync(tempDir, { recursive: true, force: true });
    }
  });

  it('precaches in bounded parallel batches and cuts install latency from N*latency to ceil(N/concurrency)*latency', async () => {
    const tempDir = mkdtempSync(join(tmpdir(), 'tradams-sw-bench-'));
    try {
      mkdirSync(join(tempDir, '_astro'), { recursive: true });
      writeFileSync(join(tempDir, 'index.html'), '<html></html>');
      writeFileSync(join(tempDir, 'site.webmanifest'), '{}');
      writeFileSync(join(tempDir, 'favicon.svg'), '<svg/>');
      writeFileSync(join(tempDir, 'favicon-32x32.png'), 'png');
      writeFileSync(join(tempDir, 'apple-touch-icon.png'), 'png');
      writeFileSync(join(tempDir, 'icon-192.png'), 'png');
      writeFileSync(join(tempDir, 'icon-512.png'), 'png');
      writeFileSync(join(tempDir, '_astro', 'chunk1.aaa.css'), 'a{}');
      writeFileSync(join(tempDir, '_astro', 'chunk2.bbb.js'), 'export {};');
      writeFileSync(join(tempDir, '_astro', 'chunk3.ccc.js'), 'export {};');
      writeFileSync(join(tempDir, 'TradAms.dsk'), Buffer.from('DSK'));

      const generated = generateServiceWorker({
        distDir: tempDir,
        basePath: '/Tradams/',
        cacheVersionOverride: 'v1.7.0-bench',
      });
      const swSource = readFileSync(generated.swOutputPath, 'utf8');
      const mockCaches = createMockCacheStorage();

      const totalTasks = generated.appShellUrls.length + 2; // + DISK_URL + CDN_URL (12 total)
      const latencyMs = 25;
      let inFlight = 0;
      let maxInFlight = 0;

      const runtime = evaluateServiceWorker(swSource, {
        caches: mockCaches,
        fetchImpl: async (url) => {
          inFlight += 1;
          if (inFlight > maxInFlight) {
            maxInFlight = inFlight;
          }
          await new Promise((resolve) => setTimeout(resolve, latencyMs));
          inFlight -= 1;
          if (url === RVMPLAYER_CDN_URL) {
            return makeResponse('cdn', { type: 'cors' });
          }
          return makeResponse(`asset:${url}`, { type: 'basic' });
        },
      });

      const start = performance.now();
      await runtime.dispatchLifecycle('install');
      const elapsedMs = performance.now() - start;

      const expectedSequentialMs = totalTasks * latencyMs;
      const expectedParallelWaves = Math.ceil(totalTasks / PRECACHE_CONCURRENCY);
      const expectedParallelMinMs = expectedParallelWaves * latencyMs * 0.8;

      assert.ok(PRECACHE_CONCURRENCY >= 4 && PRECACHE_CONCURRENCY <= 6);
      assert.equal(maxInFlight, PRECACHE_CONCURRENCY);
      assert.ok(
        elapsedMs >= expectedParallelMinMs,
        `Expected at least ${expectedParallelMinMs}ms for ${expectedParallelWaves} waves, got ${elapsedMs.toFixed(1)}ms`,
      );
      assert.ok(
        elapsedMs < expectedSequentialMs * 0.6,
        `Expected parallel install (< ${(expectedSequentialMs * 0.6).toFixed(1)}ms), got ${elapsedMs.toFixed(1)}ms (sequential would be ~${expectedSequentialMs}ms)`,
      );
      assert.equal(runtime.skipWaitingCalled, true);
    } finally {
      rmSync(tempDir, { recursive: true, force: true });
    }
  });

  it('rejects install atomically before skipWaiting when a same-origin asset fails under parallel precaching', async () => {
    const tempDir = mkdtempSync(join(tmpdir(), 'tradams-sw-atomic-'));
    try {
      mkdirSync(join(tempDir, '_astro'), { recursive: true });
      writeFileSync(join(tempDir, 'index.html'), '<html></html>');
      writeFileSync(join(tempDir, 'site.webmanifest'), '{}');
      writeFileSync(join(tempDir, '_astro', 'ok.111.js'), 'export {};');
      writeFileSync(join(tempDir, '_astro', 'bad.222.js'), 'export {};');

      const generated = generateServiceWorker({
        distDir: tempDir,
        basePath: '/Tradams/',
        cacheVersionOverride: 'v1.7.0-atomic',
      });
      const swSource = readFileSync(generated.swOutputPath, 'utf8');
      const mockCaches = createMockCacheStorage();

      const runtime = evaluateServiceWorker(swSource, {
        caches: mockCaches,
        fetchImpl: async (url) => {
          if (url === '/Tradams/_astro/bad.222.js') {
            return makeResponse('error', { status: 500, type: 'basic' });
          }
          if (url === RVMPLAYER_CDN_URL) {
            return makeResponse('cdn', { type: 'cors' });
          }
          return makeResponse('ok', { type: 'basic' });
        },
      });

      await assert.rejects(() => runtime.dispatchLifecycle('install'), /Failed to precache \/Tradams\/_astro\/bad\.222\.js: HTTP 500/);
      assert.equal(runtime.skipWaitingCalled, false);
    } finally {
      rmSync(tempDir, { recursive: true, force: true });
    }
  });

  it('writes INDEX_URL once on root navigation and aliases INDEX_URL only on /index.html navigation', async () => {
    const tempDir = mkdtempSync(join(tmpdir(), 'tradams-sw-nav-'));
    try {
      writeFileSync(join(tempDir, 'index.html'), '<html>portal</html>');
      const generated = generateServiceWorker({
        distDir: tempDir,
        basePath: '/Tradams/',
        cacheVersionOverride: 'v1.7.0-nav',
      });
      const swSource = readFileSync(generated.swOutputPath, 'utf8');
      const mockCaches = createMockCacheStorage();

      const runtime = evaluateServiceWorker(swSource, {
        caches: mockCaches,
        fetchImpl: async (reqOrUrl) => {
          const url = typeof reqOrUrl === 'string' ? reqOrUrl : reqOrUrl.url;
          if (url === RVMPLAYER_CDN_URL) {
            return makeResponse('cdn', { type: 'cors' });
          }
          return makeResponse(`html:${url}`, { type: 'basic' });
        },
      });

      // Root navigation: /Tradams/ -> exactly 1 cache.put
      mockCaches.putCalls.length = 0;
      const rootNav = runtime.dispatchFetch({
        method: 'GET',
        mode: 'navigate',
        url: 'https://gaspar1992.github.io/Tradams/',
      });
      assert.equal(rootNav.responded, true);
      await rootNav.responsePromise;
      assert.deepEqual(
        mockCaches.putCalls.map((c) => c.key),
        ['/Tradams/'],
      );

      // Explicit /Tradams/index.html navigation -> writes both /Tradams/index.html and /Tradams/ alias
      mockCaches.putCalls.length = 0;
      const indexHtmlNav = runtime.dispatchFetch({
        method: 'GET',
        mode: 'navigate',
        url: 'https://gaspar1992.github.io/Tradams/index.html',
      });
      assert.equal(indexHtmlNav.responded, true);
      await indexHtmlNav.responsePromise;
      assert.deepEqual(
        mockCaches.putCalls.map((c) => c.key),
        ['/Tradams/index.html', '/Tradams/'],
      );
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

  it('registers SW via bundled Astro module script in BaseLayout.astro while preserving CSP', () => {
    const layout = readFileSync(baseLayoutPath, 'utf8');
    assert.match(layout, /worker-src 'self' blob:/);
    assert.match(layout, /script-src 'self' https:\/\/cdn\.rvmplayer\.org 'wasm-unsafe-eval' blob:/);
    assert.match(layout, /import \{ registerTradamsServiceWorker \} from '\.\.\/utils\/serviceWorker';/);
    assert.doesNotMatch(layout, /<script[^>]*is:inline[^>]*>[\s\S]*registerTradamsServiceWorker/);
  });
});
