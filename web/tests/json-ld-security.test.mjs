import assert from 'node:assert/strict';
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { describe, it } from 'node:test';

import { verifyDistDirectory, verifyHtmlSecurity } from '../scripts/verify-security.mjs';
import { serializeJsonLd } from '../src/utils/jsonLd.ts';

const VALID_CSP_META = `<meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'self'; object-src 'none'; base-uri 'self'">`;

function buildHtmlWithHead(headExtra) {
  return `<!doctype html><html><head>${VALID_CSP_META}${headExtra}</head><body></body></html>`;
}

describe('serializeJsonLd', () => {
  it('escapes closing script tags and HTML-sensitive characters while preserving valid RFC 8259 JSON', () => {
    const payload = {
      '@context': 'https://schema.org',
      '@type': 'VideoGame',
      name: 'TradAms',
      description:
        'Release </script><style>body{display:none}</style><!-- & </SCRIPT> line\u2028sep\u2029end',
    };

    const serialized = serializeJsonLd(payload);

    assert.equal(serialized.includes('<'), false, 'Serialized JSON-LD must not contain raw "<"');
    assert.equal(serialized.includes('>'), false, 'Serialized JSON-LD must not contain raw ">"');
    assert.equal(serialized.includes('&'), false, 'Serialized JSON-LD must not contain raw "&"');
    assert.equal(serialized.includes('\u2028'), false, 'Serialized JSON-LD must not contain raw U+2028');
    assert.equal(serialized.includes('\u2029'), false, 'Serialized JSON-LD must not contain raw U+2029');
    assert.ok(serialized.includes('\\u003c/script\\u003e'), 'Expected escaped closing script tag');
    assert.deepEqual(JSON.parse(serialized), payload);
  });

  it('throws a TypeError when given a non-serializable undefined value', () => {
    assert.throws(() => serializeJsonLd(undefined), TypeError);
  });
});

describe('verify-security.mjs JSON-LD validation', () => {
  it('accepts HTML with safely escaped JSON-LD containing closing script tag payloads', () => {
    const jsonLd = serializeJsonLd({
      '@context': 'https://schema.org',
      '@type': 'VideoGame',
      name: 'TradAms',
      description: 'Devlog </script><style>body{display:none}</style>',
    });
    const html = buildHtmlWithHead(`<script type="application/ld+json">${jsonLd}</script>`);

    const result = verifyHtmlSecurity(html, 'releases/v1-0-0/index.html');
    assert.deepEqual(result.errors, []);
    assert.equal(result.jsonLdScriptCount, 1);
  });

  it('rejects JSON-LD script blocks containing raw "<" characters', () => {
    const html = buildHtmlWithHead(
      `<script type="application/ld+json">{"@context":"https://schema.org","description":"a < b & <style>"}</script>`,
    );

    const result = verifyHtmlSecurity(html, 'releases/v1-0-0/index.html');
    assert.ok(
      result.errors.some((err) => err.includes('JSON-LD script block contains raw "<" character')),
      `Expected raw "<" error, got: ${JSON.stringify(result.errors)}`,
    );
  });

  it('rejects JSON-LD script blocks with premature </script> breakout', () => {
    const html = buildHtmlWithHead(
      `<script type="application/ld+json">{"@context":"https://schema.org","description":"</script><style>body{display:none}</style>"}</script>`,
    );

    const result = verifyHtmlSecurity(html, 'releases/v1-0-0/index.html');
    assert.ok(
      result.errors.some((err) => err.includes('JSON-LD script block contains invalid JSON')),
      `Expected invalid JSON error for breakout, got: ${JSON.stringify(result.errors)}`,
    );
  });

  it('rejects JSON-LD script blocks with malformed or empty JSON', () => {
    for (const body of ['', '   ', '{invalid json}']) {
      const html = buildHtmlWithHead(`<script type="application/ld+json">${body}</script>`);
      const result = verifyHtmlSecurity(html, 'index.html');
      assert.ok(
        result.errors.some((err) => err.includes('JSON-LD script block contains invalid JSON')),
        `Expected invalid JSON error for body ${JSON.stringify(body)}, got: ${JSON.stringify(result.errors)}`,
      );
    }
  });

  it('rejects unclosed JSON-LD script tags', () => {
    const html = buildHtmlWithHead(`<script type="application/ld+json">{"@context":"https://schema.org"}`);
    const result = verifyHtmlSecurity(html, 'index.html');
    assert.ok(
      result.errors.some((err) => err.includes('unclosed <script type="application/ld+json"> tag')),
      `Expected unclosed tag error, got: ${JSON.stringify(result.errors)}`,
    );
  });

  it('fails verifyDistDirectory when a built HTML file has unsafe or invalid JSON-LD', () => {
    const tempDir = mkdtempSync(join(tmpdir(), 'tradams-verify-jsonld-'));
    try {
      writeFileSync(
        join(tempDir, 'index.html'),
        buildHtmlWithHead(
          `<script type="application/ld+json">{"description":"unsafe <tag>"}</script>`,
        ),
        'utf8',
      );
      const result = verifyDistDirectory(tempDir);
      assert.equal(result.ok, false);
      assert.ok(result.errors.some((err) => err.includes('JSON-LD script block contains raw "<" character')));
    } finally {
      rmSync(tempDir, { recursive: true, force: true });
    }
  });
});
