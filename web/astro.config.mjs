import { defineConfig } from 'astro/config';
import { fileURLToPath } from 'node:url';
import { generateServiceWorker } from './scripts/generate-sw.mjs';

const serviceWorkerIntegration = {
  name: 'tradams-service-worker',
  hooks: {
    'astro:build:done'({ dir, logger }) {
      const distDir = fileURLToPath(dir);
      const result = generateServiceWorker({
        distDir,
        basePath: '/Tradams/',
      });
      logger.info(
        `Generated sw.js (${result.cacheName}, ${result.appShellUrls.length} shell assets + TradAms.dsk + CORS CDN)`,
      );
    },
  },
};

export default defineConfig({
  site: 'https://gaspar1992.github.io',
  base: '/Tradams',
  integrations: [serviceWorkerIntegration],
});
