import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { describe, it } from 'node:test';

const indexAstroPath = new URL('../src/pages/index.astro', import.meta.url);
const baseLayoutPath = new URL('../src/layouts/BaseLayout.astro', import.meta.url);

describe('landing page RVMPlayer deferral and click-to-play facade', () => {
  const indexSource = readFileSync(indexAstroPath, 'utf8');
  const layoutSource = readFileSync(baseLayoutPath, 'utf8');

  it('adds a preconnect hint for cdn.rvmplayer.org only in index.astro head slot', () => {
    assert.match(
      indexSource,
      /<link\s+slot="head"\s+rel="preconnect"\s+href="https:\/\/cdn\.rvmplayer\.org"\s+crossorigin\s*\/>/,
    );
    assert.doesNotMatch(layoutSource, /rel="preconnect"/);
  });

  it('defers the SRI-pinned RVMPlayer script in head', () => {
    const scriptMatch = indexSource.match(/<script\b[^>]*cdn\.rvmplayer\.org[^>]*><\/script>/s);
    assert.ok(scriptMatch, 'Expected RVMPlayer <script> tag in index.astro');
    const tag = scriptMatch[0];
    assert.match(tag, /\bslot="head"/);
    assert.match(tag, /\bdefer\b/);
    assert.match(tag, /\bintegrity="sha384-[A-Za-z0-9+/=]+"/);
    assert.match(tag, /\bcrossorigin="anonymous"/);
    assert.match(tag, /\bis:inline\b/);
  });

  it('renders an accessible Spanish click-to-play facade button inside #cpc-screen', () => {
    assert.match(
      indexSource,
      /<button\s+type="button"\s+class="[^"]*\bcpc-play-btn\b[^"]*"\s+id="btn-play">/,
    );
    assert.match(indexSource, /Iniciar emulador Amstrad CPC 6128/);
  });

  it('does not auto-boot the emulator on DOMContentLoaded', () => {
    assert.doesNotMatch(
      indexSource,
      /addEventListener\(\s*['"]DOMContentLoaded['"]\s*,\s*bootEmulator\s*\)/,
    );
  });
});
