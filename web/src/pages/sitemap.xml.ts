import type { APIRoute } from 'astro';
import { getCollection } from 'astro:content';

export const GET: APIRoute = async ({ site }) => {
  const origin = site?.toString().replace(/\/$/, '') ?? 'https://gaspar1992.github.io';
  const base = import.meta.env.BASE_URL.replace(/\/$/, '');
  const releases = await getCollection('releases');

  const urls = [
    `${origin}${base}/`,
    `${origin}${base}/guide/`,
    `${origin}${base}/releases/`,
    `${origin}${base}/testing/`,
    `${origin}${base}/engineering/`,
    ...releases.map((entry) => `${origin}${base}/releases/${entry.id}/`),
  ];

  const body = `<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
${urls.map((url) => `  <url><loc>${url}</loc></url>`).join('\n')}
</urlset>
`;

  return new Response(body, {
    headers: {
      'Content-Type': 'application/xml; charset=utf-8',
    },
  });
};
