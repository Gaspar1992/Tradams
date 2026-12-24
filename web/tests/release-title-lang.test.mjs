import assert from 'node:assert/strict';
import { readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, it } from 'node:test';
import { z } from 'astro/zod';

import { DOCUMENT_LANG, getTitleLangAttr } from '../src/utils/releaseLang.ts';

const RELEASES_DIR = new URL('../src/content/releases', import.meta.url).pathname;
const RELEASE_TEMPLATES = [
  '../src/pages/index.astro',
  '../src/pages/releases/index.astro',
  '../src/pages/releases/[id].astro',
];

const EXPECTED_ENGLISH_RELEASES = new Set([
  'v0-1-0.md',
  'v0-2-0.md',
  'v0-3-0.md',
  'v0-4-0.md',
  'v0-5-0.md',
  'v0-6-0.md',
  'v1-0-0.md',
  'v1-1-0.md',
  'v1-2-0.md',
  'v1-2-1.md',
  'v1-2-2.md',
]);

const EXPECTED_SPANISH_RELEASES = new Set(['v1-3-0.md', 'v1-4-0.md']);

function extractFrontmatter(markdown) {
  const match = markdown.match(/^---\r?\n([\s\S]*?)\r?\n---/);
  assert.ok(match, 'Expected YAML frontmatter block');
  return match[1];
}

function extractTitleLang(frontmatter) {
  const match = frontmatter.match(/^titleLang:\s*["']?([^"'\s]+)["']?\s*$/m);
  return match ? match[1] : undefined;
}

describe('releaseLang helper and schema', () => {
  it('defines Spanish as the document language and maps titleLang to HTML lang attribute', () => {
    assert.equal(DOCUMENT_LANG, 'es');
    assert.equal(getTitleLangAttr('es'), undefined);
    assert.equal(getTitleLangAttr(undefined), undefined);
    assert.equal(getTitleLangAttr(), undefined);
    assert.equal(getTitleLangAttr('en'), 'en');
  });

  it('defaults omitted titleLang to "es" and rejects unsupported language codes', () => {
    const titleLangSchema = z.enum(['es', 'en']).default('es');

    assert.equal(titleLangSchema.parse(undefined), 'es');
    assert.equal(titleLangSchema.parse('es'), 'es');
    assert.equal(titleLangSchema.parse('en'), 'en');

    for (const invalid of ['', 'fr', 'de', 'EN', 'ES', 'en-US']) {
      assert.equal(
        titleLangSchema.safeParse(invalid).success,
        false,
        `Expected unsupported titleLang to be rejected: ${JSON.stringify(invalid)}`,
      );
    }
  });
});

describe('release markdown titleLang frontmatter', () => {
  it('marks the 11 historical English releases with titleLang: "en" and keeps v1.3.0/v1.4.0 Spanish', () => {
    const files = readdirSync(RELEASES_DIR)
      .filter((file) => file.endsWith('.md'))
      .sort();
    assert.ok(files.length >= 13, `Expected at least 13 release markdown files, found ${files.length}`);

    const titleLangSchema = z.enum(['es', 'en']).default('es');

    for (const file of files) {
      const content = readFileSync(join(RELEASES_DIR, file), 'utf8');
      const frontmatter = extractFrontmatter(content);
      const rawTitleLang = extractTitleLang(frontmatter);
      const parsed = titleLangSchema.safeParse(rawTitleLang);

      assert.equal(
        parsed.success,
        true,
        `Expected valid or omitted titleLang in ${file}, got ${JSON.stringify(rawTitleLang)}`,
      );

      if (EXPECTED_ENGLISH_RELEASES.has(file)) {
        assert.equal(
          rawTitleLang,
          'en',
          `Expected historical English release ${file} to declare titleLang: "en"`,
        );
        assert.equal(getTitleLangAttr(parsed.data), 'en');
      }

      if (EXPECTED_SPANISH_RELEASES.has(file)) {
        assert.equal(
          parsed.data,
          'es',
          `Expected Spanish release ${file} to resolve to titleLang "es"`,
        );
        assert.equal(getTitleLangAttr(parsed.data), undefined);
      }
    }
  });
});

describe('release templates lang attribute guard', () => {
  it('never hardcodes lang="en" and uses getTitleLangAttr across all release templates', () => {
    for (const relPath of RELEASE_TEMPLATES) {
      const filePath = new URL(relPath, import.meta.url).pathname;
      const source = readFileSync(filePath, 'utf8');

      assert.equal(
        /\blang\s*=\s*["']en["']/i.test(source),
        false,
        `Found hardcoded lang="en" in ${relPath}`,
      );
      assert.ok(
        source.includes('getTitleLangAttr('),
        `Expected ${relPath} to call getTitleLangAttr()`,
      );
    }
  });
});
