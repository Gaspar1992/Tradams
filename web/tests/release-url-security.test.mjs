import assert from 'node:assert/strict';
import { mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { describe, it } from 'node:test';
import { z } from 'astro/zod';

import { isUnsafeHref, verifyDistDirectory, verifyHtmlSecurity } from '../scripts/verify-security.mjs';
import {
  ALLOWED_RELEASE_URL_PREFIX,
  assertValidReleaseUrl,
  isValidReleaseUrl,
} from '../src/utils/releaseUrl.ts';

const VALID_CSP_META = `<meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'self'; object-src 'none'; base-uri 'self'">`;

function buildHtml(body) {
  return `<!doctype html><html><head>${VALID_CSP_META}</head><body>${body}</body></html>`;
}

describe('releaseUrl validation', () => {
  it('accepts valid HTTPS GitHub release URLs for Gaspar1992/Tradams', () => {
    const validUrls = [
      'https://github.com/Gaspar1992/Tradams/releases/tag/v0.1.0',
      'https://github.com/Gaspar1992/Tradams/releases/tag/v1.2.2',
      'https://github.com/Gaspar1992/Tradams/releases/download/v1.2.2/TradAms.dsk',
    ];

    for (const url of validUrls) {
      assert.equal(isValidReleaseUrl(url), true, `Expected valid URL: ${url}`);
      assert.equal(assertValidReleaseUrl(url), url);
    }
  });

  it('accepts all existing releaseUrl entries in src/content/releases/*.md', () => {
    const releasesDir = new URL('../src/content/releases', import.meta.url).pathname;
    const files = readdirSync(releasesDir).filter((file) => file.endsWith('.md'));
    assert.ok(files.length >= 11, `Expected at least 11 release markdown files, found ${files.length}`);

    for (const file of files) {
      const content = readFileSync(join(releasesDir, file), 'utf8');
      const match = content.match(/^releaseUrl:\s*"([^"]+)"/m);
      assert.ok(match, `Expected releaseUrl frontmatter in ${file}`);
      assert.equal(isValidReleaseUrl(match[1]), true, `Expected valid releaseUrl in ${file}: ${match[1]}`);
    }
  });

  it('rejects non-HTTPS schemes, off-origin hosts, path traversal, and obfuscated URLs', () => {
    const invalidUrls = [
      '',
      'http://github.com/Gaspar1992/Tradams/releases/tag/v1.0.0',
      'javascript:alert(1)',
      '  JaVaScRiPt:alert(1)',
      'data:text/html,<script>alert(1)</script>',
      'vbscript:msgbox(1)',
      'file:///etc/passwd',
      'https://evil.example/Gaspar1992/Tradams/releases/tag/v1.0.0',
      'https://github.com.evil.example/Gaspar1992/Tradams/releases/tag/v1.0.0',
      'https://github.com/other/repo/releases/tag/v1.0.0',
      'https://github.com/Gaspar1992/Tradams/releases/../../other/repo',
      'https://user:pass@github.com/Gaspar1992/Tradams/releases/tag/v1.0.0',
      'https://github.com:8443/Gaspar1992/Tradams/releases/tag/v1.0.0',
      ' https://github.com/Gaspar1992/Tradams/releases/tag/v1.0.0',
      'https://github.com/Gaspar1992/Tradams/releases/tag/v1.0.0 ',
      'https://github.com/Gaspar1992/Tradams/releases/\ntag/v1.0.0',
      '/Tradams/releases/v1-0-0',
    ];

    const schema = z.string().refine(isValidReleaseUrl, {
      message: `releaseUrl must be an HTTPS URL starting with ${ALLOWED_RELEASE_URL_PREFIX}`,
    });

    for (const url of invalidUrls) {
      assert.equal(isValidReleaseUrl(url), false, `Expected invalid URL: ${JSON.stringify(url)}`);
      assert.throws(() => assertValidReleaseUrl(url), /Invalid releaseUrl/);
      assert.equal(schema.safeParse(url).success, false, `Expected Zod schema rejection for ${JSON.stringify(url)}`);
    }
  });
});

describe('verify-security.mjs anchor href scheme checks', () => {
  it('preserves relative paths, hash links, and valid HTTPS external links', () => {
    const html = buildHtml(`
      <a href="#main-content">Skip</a>
      <a href="/Tradams/">Home</a>
      <a href="/Tradams/releases/v1-2-2">Release</a>
      <a href="https://github.com/Gaspar1992/Tradams/releases/tag/v1.2.2">Download</a>
      <a>Anchor without href</a>
    `);

    const result = verifyHtmlSecurity(html, 'releases/index.html');
    assert.deepEqual(result.errors, []);
  });

  it('rejects javascript:, data:, and vbscript: schemes including whitespace, case, control-char, and entity obfuscation', () => {
    const unsafeHrefs = [
      'javascript:alert(1)',
      'javascript:if(1>0)alert(1)',
      'JAVASCRIPT:alert(1)',
      '   \t\nJaVaScRiPt:alert(1)',
      'java\tscript:alert(1)',
      '\u0000javascript:alert(1)',
      '&#106;avascript:alert(1)',
      '&#x6a;avascript:alert(1)',
      'javascript&#58;alert(1)',
      'javascript&colon;alert(1)',
      'data:text/html,<script>alert(1)</script>',
      '  DaTa:text/html;base64,PHNjcmlwdD4=',
      'vbscript:msgbox(1)',
    ];

    for (const href of unsafeHrefs) {
      assert.equal(isUnsafeHref(href), true, `Expected unsafe href: ${JSON.stringify(href)}`);
      const result = verifyHtmlSecurity(buildHtml(`<a href="${href}">Bad link</a>`), 'releases/index.html');
      assert.ok(
        result.errors.some((err) => /unsafe href scheme/.test(err)),
        `Expected unsafe href scheme error for ${JSON.stringify(href)}, got: ${JSON.stringify(result.errors)}`,
      );
    }
  });

  it('fails verifyDistDirectory when a built HTML page contains an unsafe anchor href', () => {
    const tempDir = mkdtempSync(join(tmpdir(), 'tradams-verify-security-'));
    try {
      writeFileSync(
        join(tempDir, 'index.html'),
        buildHtml('<a href="  JaVaScRiPt:alert(1)">Exploit</a>'),
        'utf8',
      );
      const result = verifyDistDirectory(tempDir);
      assert.equal(result.ok, false);
      assert.ok(result.errors.some((err) => err.includes('unsafe href scheme')));
    } finally {
      rmSync(tempDir, { recursive: true, force: true });
    }
  });
});
