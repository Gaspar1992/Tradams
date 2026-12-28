import { createHash } from 'node:crypto';
import { existsSync, readdirSync, readFileSync, statSync, writeFileSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

export const CACHE_PREFIX = 'tradams-precache-';
export const PRECACHE_CONCURRENCY = 4;
export const RVMPLAYER_CDN_URL =
  'https://cdn.rvmplayer.org/rvmplayer.cpc6128.0.1.1.min.js';

const STATIC_PUBLIC_ASSETS = [
  'site.webmanifest',
  'favicon.svg',
  'favicon-32x32.png',
  'apple-touch-icon.png',
  'icon-192.png',
  'icon-512.png',
];

export function normalizeBasePath(basePath = '/Tradams/') {
  let normalized = String(basePath || '/').trim();
  if (!normalized.startsWith('/')) {
    normalized = `/${normalized}`;
  }
  if (!normalized.endsWith('/')) {
    normalized = `${normalized}/`;
  }
  return normalized;
}

export function getLatestReleaseVersion(releasesDir) {
  if (!releasesDir || !existsSync(releasesDir)) {
    return 'v1.0.0';
  }

  let bestOrder = -1;
  let bestVersion = 'v1.0.0';

  for (const entry of readdirSync(releasesDir)) {
    if (!entry.endsWith('.md')) continue;
    const raw = readFileSync(join(releasesDir, entry), 'utf8');
    const frontmatterMatch = raw.match(/^---\s*\n([\s\S]*?)\n---/);
    if (!frontmatterMatch) continue;
    const fm = frontmatterMatch[1];
    const orderMatch = fm.match(/^order:\s*(\d+)/m);
    const versionMatch = fm.match(/^version:\s*["']?([^"'\n]+)["']?/m);
    const order = orderMatch ? Number.parseInt(orderMatch[1], 10) : 0;
    const version = versionMatch ? versionMatch[1].trim() : '';
    if (version && order >= bestOrder) {
      bestOrder = order;
      bestVersion = version;
    }
  }

  return bestVersion;
}

function escapeRegExp(value) {
  return value.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

function extractReferencedAstroAssets(indexHtml, normalizedBase) {
  const referenced = new Set();
  const astroPrefix = escapeRegExp(`${normalizedBase}_astro/`);
  const regex = new RegExp(`${astroPrefix}([^"'?#\\s<>]+\\.(?:css|js))`, 'gi');
  let match;
  while ((match = regex.exec(indexHtml)) !== null) {
    referenced.add(match[1]);
  }
  return referenced;
}

function collectTransitiveAstroJsImports(astroAssetsDir, initialFiles, availableFilesSet) {
  const collected = new Set(initialFiles);
  const queue = [...initialFiles].filter((name) => name.endsWith('.js'));
  const importRegex = /(?:from|import)\s*["']\.\/([^"'?#\s]+\.js)["']/g;

  while (queue.length > 0) {
    const fileName = queue.shift();
    const fullPath = join(astroAssetsDir, fileName);
    if (!existsSync(fullPath) || !statSync(fullPath).isFile()) {
      continue;
    }
    const source = readFileSync(fullPath, 'utf8');
    importRegex.lastIndex = 0;
    let match;
    while ((match = importRegex.exec(source)) !== null) {
      const dep = match[1];
      if (availableFilesSet.has(dep) && !collected.has(dep)) {
        collected.add(dep);
        queue.push(dep);
      }
    }
  }

  return collected;
}

export function collectPrecacheManifest(distDir, basePath = '/Tradams/') {
  const normalizedBase = normalizeBasePath(basePath);
  const appShellUrls = [normalizedBase];
  const hashedFilePaths = [];

  const indexHtmlPath = join(distDir, 'index.html');
  let indexHtml = '';
  if (existsSync(indexHtmlPath)) {
    indexHtml = readFileSync(indexHtmlPath, 'utf8');
    hashedFilePaths.push(indexHtmlPath);
  }

  for (const asset of STATIC_PUBLIC_ASSETS) {
    const fullPath = join(distDir, asset);
    if (existsSync(fullPath)) {
      appShellUrls.push(`${normalizedBase}${asset}`);
      hashedFilePaths.push(fullPath);
    }
  }

  const astroAssetsDir = join(distDir, '_astro');
  if (existsSync(astroAssetsDir)) {
    const builtFiles = readdirSync(astroAssetsDir)
      .filter((name) => (name.endsWith('.css') || name.endsWith('.js')) && statSync(join(astroAssetsDir, name)).isFile())
      .sort();

    const availableFilesSet = new Set(builtFiles);
    const referencedInIndex = indexHtml
      ? [...extractReferencedAstroAssets(indexHtml, normalizedBase)].filter((name) =>
          availableFilesSet.has(name),
        )
      : [];

    const referencedWithDeps =
      referencedInIndex.length > 0
        ? collectTransitiveAstroJsImports(
            astroAssetsDir,
            referencedInIndex,
            availableFilesSet,
          )
        : null;

    const selectedFiles = referencedWithDeps
      ? builtFiles.filter((name) => referencedWithDeps.has(name))
      : builtFiles;

    for (const fileName of selectedFiles) {
      const fullPath = join(astroAssetsDir, fileName);
      appShellUrls.push(`${normalizedBase}_astro/${fileName}`);
      hashedFilePaths.push(fullPath);
    }
  }

  const diskUrl = `${normalizedBase}TradAms.dsk`;
  const diskPath = join(distDir, 'TradAms.dsk');
  if (existsSync(diskPath)) {
    hashedFilePaths.push(diskPath);
  }

  const hash = createHash('sha256');
  hash.update(normalizedBase);
  hash.update('\0');
  hash.update(RVMPLAYER_CDN_URL);
  hash.update('\0');
  for (const filePath of hashedFilePaths.sort()) {
    hash.update(filePath.slice(distDir.length));
    hash.update('\0');
    hash.update(readFileSync(filePath));
    hash.update('\0');
  }

  return {
    basePath: normalizedBase,
    appShellUrls,
    diskUrl,
    cdnUrl: RVMPLAYER_CDN_URL,
    buildHash: hash.digest('hex').slice(0, 8),
  };
}

export function buildServiceWorkerSource({
  cacheName,
  basePath,
  appShellUrls,
  diskUrl,
  cdnUrl,
}) {
  const normalizedBase = normalizeBasePath(basePath);
  return `// Auto-generated by scripts/generate-sw.mjs — do not edit directly.
const CACHE_PREFIX = ${JSON.stringify(CACHE_PREFIX)};
const CACHE_NAME = ${JSON.stringify(cacheName)};
const BASE_PATH = ${JSON.stringify(normalizedBase)};
const INDEX_URL = ${JSON.stringify(normalizedBase)};
const SW_PATH = ${JSON.stringify(`${normalizedBase}sw.js`)};
const DISK_URL = ${JSON.stringify(diskUrl)};
const CDN_URL = ${JSON.stringify(cdnUrl)};
const PRECACHE_CONCURRENCY = ${PRECACHE_CONCURRENCY};
const APP_SHELL_URLS = ${JSON.stringify(appShellUrls, null, 2)};
const STATIC_PRECACHED_PATHS = new Set([...APP_SHELL_URLS, DISK_URL]);

function isValidSameOriginResponse(response) {
  return Boolean(response && response.ok && response.type === 'basic');
}

function isValidCorsResponse(response) {
  return Boolean(response && response.ok && response.type === 'cors');
}

function isImmutableAssetUrl(url) {
  return typeof url === 'string' && url.startsWith(\`\${BASE_PATH}_astro/\`);
}

async function precacheSameOriginUrl(cache, url) {
  const cacheMode = isImmutableAssetUrl(url) ? 'default' : 'reload';
  const response = await fetch(url, { cache: cacheMode });
  if (!isValidSameOriginResponse(response)) {
    throw new Error(\`Failed to precache \${url}: HTTP \${response ? response.status : 'network'}\`);
  }
  await cache.put(url, response);
}

async function precacheCorsUrl(cache, url) {
  const response = await fetch(url, { mode: 'cors', credentials: 'omit', cache: 'default' });
  if (!isValidCorsResponse(response)) {
    throw new Error(
      \`Failed to precache CORS asset \${url}: status=\${response ? response.status : 'network'} type=\${response ? response.type : 'unknown'}\`,
    );
  }
  await cache.put(url, response);
}

async function runWithConcurrency(items, concurrency, worker) {
  if (items.length === 0) {
    return;
  }
  let nextIndex = 0;
  let firstError = null;
  const workerCount = Math.min(concurrency, items.length);

  async function runWorker() {
    while (!firstError && nextIndex < items.length) {
      const index = nextIndex;
      nextIndex += 1;
      try {
        await worker(items[index]);
      } catch (err) {
        if (!firstError) {
          firstError = err;
        }
        return;
      }
    }
  }

  const workers = [];
  for (let i = 0; i < workerCount; i += 1) {
    workers.push(runWorker());
  }
  await Promise.all(workers);
  if (firstError) {
    throw firstError;
  }
}

self.addEventListener('install', (event) => {
  event.waitUntil(
    (async () => {
      const cache = await caches.open(CACHE_NAME);
      const precacheTasks = [
        ...APP_SHELL_URLS.map((url) => () => precacheSameOriginUrl(cache, url)),
        () => precacheSameOriginUrl(cache, DISK_URL),
        () => precacheCorsUrl(cache, CDN_URL),
      ];
      await runWithConcurrency(precacheTasks, PRECACHE_CONCURRENCY, (task) => task());
      await self.skipWaiting();
    })(),
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    (async () => {
      const keys = await caches.keys();
      await Promise.all(
        keys
          .filter((key) => key.startsWith(CACHE_PREFIX) && key !== CACHE_NAME)
          .map((key) => caches.delete(key)),
      );
      await self.clients.claim();
      const clients = await self.clients.matchAll({ type: 'window', includeUncontrolled: true });
      for (const client of clients) {
        client.postMessage({ type: 'TRADAMS_SW_READY', cacheName: CACHE_NAME });
      }
    })(),
  );
});

async function handleCorsCdnRequest(request) {
  const cache = await caches.open(CACHE_NAME);
  const cached = (await cache.match(CDN_URL)) || (await cache.match(request));
  if (isValidCorsResponse(cached)) {
    return cached;
  }
  const networkResponse = await fetch(request, { mode: 'cors', credentials: 'omit' });
  if (isValidCorsResponse(networkResponse)) {
    await cache.put(CDN_URL, networkResponse.clone());
  }
  return networkResponse;
}

async function handleNavigationRequest(request, pathname) {
  const cache = await caches.open(CACHE_NAME);
  try {
    const networkResponse = await fetch(request);
    if (isValidSameOriginResponse(networkResponse)) {
      await cache.put(pathname, networkResponse.clone());
      if (pathname === \`\${BASE_PATH}index.html\`) {
        await cache.put(INDEX_URL, networkResponse.clone());
      }
    }
    return networkResponse;
  } catch (err) {
    const cached =
      (await cache.match(request)) ||
      (await cache.match(pathname)) ||
      (await cache.match(INDEX_URL));
    if (cached) {
      return cached;
    }
    throw err;
  }
}

async function handleStaticAssetRequest(request, pathname) {
  const cache = await caches.open(CACHE_NAME);
  const cached = (await cache.match(request)) || (await cache.match(pathname));
  if (cached) {
    return cached;
  }
  const networkResponse = await fetch(request);
  if (isValidSameOriginResponse(networkResponse)) {
    await cache.put(pathname, networkResponse.clone());
  }
  return networkResponse;
}

self.addEventListener('fetch', (event) => {
  const { request } = event;
  if (request.method !== 'GET') {
    return;
  }

  let url;
  try {
    url = new URL(request.url);
  } catch {
    return;
  }

  if (url.protocol !== 'http:' && url.protocol !== 'https:') {
    return;
  }

  if (url.href === CDN_URL) {
    event.respondWith(handleCorsCdnRequest(request));
    return;
  }

  if (url.origin !== self.location.origin) {
    return;
  }

  if (url.pathname === SW_PATH) {
    return;
  }

  if (!url.pathname.startsWith(BASE_PATH)) {
    return;
  }

  if (request.mode === 'navigate') {
    event.respondWith(handleNavigationRequest(request, url.pathname));
    return;
  }

  if (
    STATIC_PRECACHED_PATHS.has(url.pathname) ||
    url.pathname.startsWith(\`\${BASE_PATH}_astro/\`) ||
    url.pathname === DISK_URL
  ) {
    event.respondWith(handleStaticAssetRequest(request, url.pathname));
  }
});

self.addEventListener('message', (event) => {
  if (event.data && event.data.type === 'TRADAMS_SW_PING' && event.source) {
    event.source.postMessage({ type: 'TRADAMS_SW_READY', cacheName: CACHE_NAME });
  }
});
`;
}

export function generateServiceWorker({
  distDir = new URL('../dist', import.meta.url).pathname,
  basePath = '/Tradams/',
  releasesDir = new URL('../src/content/releases', import.meta.url).pathname,
  cacheVersionOverride = process.env.SW_CACHE_VERSION,
} = {}) {
  const manifest = collectPrecacheManifest(distDir, basePath);
  const releaseVersion = getLatestReleaseVersion(releasesDir);
  const versionSuffix = cacheVersionOverride
    ? String(cacheVersionOverride).trim()
    : `${releaseVersion}-${manifest.buildHash}`;
  const cacheName = `${CACHE_PREFIX}${versionSuffix}`;

  const source = buildServiceWorkerSource({
    cacheName,
    basePath: manifest.basePath,
    appShellUrls: manifest.appShellUrls,
    diskUrl: manifest.diskUrl,
    cdnUrl: manifest.cdnUrl,
  });

  const swOutputPath = join(distDir, 'sw.js');
  writeFileSync(swOutputPath, source, 'utf8');

  return {
    swOutputPath,
    cacheName,
    releaseVersion,
    buildHash: manifest.buildHash,
    appShellUrls: manifest.appShellUrls,
    diskUrl: manifest.diskUrl,
    cdnUrl: manifest.cdnUrl,
  };
}

const isMainModule =
  process.argv[1] && resolve(fileURLToPath(import.meta.url)) === resolve(process.argv[1]);

if (isMainModule) {
  const result = generateServiceWorker();
  console.log(
    `Service Worker generated at ${result.swOutputPath} (cache: ${result.cacheName}, ${result.appShellUrls.length} app shell assets + disk + CORS CDN).`,
  );
}
