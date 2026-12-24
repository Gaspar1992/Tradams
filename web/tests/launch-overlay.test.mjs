import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import { describe, it } from 'node:test';

import { verifyDistDirectory } from '../scripts/verify-security.mjs';

const indexSourcePath = new URL('../src/pages/index.astro', import.meta.url).pathname;
const distDirPath = new URL('../dist', import.meta.url).pathname;

describe('click-to-play launch overlay and focus cue', () => {
  const source = readFileSync(indexSourcePath, 'utf8');

  it('preserves the external RVMPlayer CDN script and SRI integrity hash', () => {
    assert.match(source, /src="https:\/\/cdn\.rvmplayer\.org\/rvmplayer\.cpc6128\.0\.1\.1\.min\.js"/);
    assert.match(
      source,
      /integrity="sha384-ER0dSKLmwUDvv9BG7ahNkpKukQFsRp\+P\/3qRyEyf0mAE3tc1Esp\/Zt3I8ADpO4LS"/,
    );
    assert.match(source, /crossorigin="anonymous"/);
  });

  it('renders Spanish click-to-play launch overlay with key hints and boot progressbar', () => {
    assert.match(source, /id="launch-overlay"/);
    assert.match(source, /id="btn-launch-cpc"/);
    assert.match(source, /Jugar en CPC 6128/);
    assert.match(source, /WASD/);
    assert.match(source, /SPACE/);
    assert.match(source, /<kbd>E<\/kbd>/);
    assert.match(source, /<kbd>Q<\/kbd>/);
    assert.match(source, /role="progressbar"/);
    assert.match(source, /Iniciando Amstrad CPC 6128\.\.\./);
  });

  it('does not auto-boot RVMPlayer on DOMContentLoaded and keeps 400-frame warp startup', () => {
    assert.doesNotMatch(source, /addEventListener\('DOMContentLoaded',\s*bootEmulator\)/);
    assert.match(source, /addEventListener\('DOMContentLoaded',\s*initStage\)/);
    assert.match(source, /const WARP_FRAMES = 50 \* 8;/);
    assert.match(source, /warpFrames:\s*WARP_FRAMES/);
  });

  it('defines stage :focus-within styling and inset canvas focus outline', () => {
    assert.match(source, /\.stage:focus-within\s*\{/);
    assert.match(source, /#cpc-screen :global\(canvas:focus\)/);
    assert.match(source, /outline-offset:\s*-2px/);
  });

  it('uses single-fetch disk Blob handoff and revokes cached object URLs on pagehide', () => {
    const bootUtilPath = new URL('../src/utils/emulatorBoot.ts', import.meta.url).pathname;
    const bootUtilSource = readFileSync(bootUtilPath, 'utf8');

    assert.match(source, /diskBlobCache\.fetchAndCacheDisk\(/);
    assert.match(source, /launchRvmSession\(rvmPlayer,\s*diskCheck\.diskUrl\)/);
    assert.match(source, /diskBlobCache\.invalidate\(/);
    assert.match(source, /addEventListener\('pagehide'/);
    assert.doesNotMatch(
      source,
      /async function validateDiskImage[\s\S]*?return\s*\{\s*ok:\s*true\s*\};/,
    );
    assert.match(bootUtilSource, /await response\.blob\(\)/);
    assert.match(bootUtilSource, /createObjectURL\(blob\)/);
    assert.match(bootUtilSource, /revokeObjectURL/);
  });

  it('uses readiness-driven overlay dismissal with BOOT_DURATION_MS fallback instead of a fixed 8s lock', () => {
    assert.match(source, /waitForEmulatorReady\(\{/);
    assert.match(source, /fallbackTimeoutMs:\s*BOOT_DURATION_MS/);
    assert.doesNotMatch(source, /setInterval\(/);
    assert.doesNotMatch(source, /bootFinishTimeoutId\s*=\s*window\.setTimeout\(/);
  });

  it('passes security verification on built dist directory when present', () => {
    if (!existsSync(distDirPath)) return;
    const result = verifyDistDirectory(distDirPath);
    assert.equal(result.ok, true, `Security verification failed: ${result.errors.join('; ')}`);
  });
});
