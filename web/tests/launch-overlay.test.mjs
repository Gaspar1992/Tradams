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

  it('uses emulatorState as the single source of truth without dead emulatorReady flag', () => {
    assert.doesNotMatch(source, /\bemulatorReady\b/);
    assert.match(
      source,
      /function markSessionActive\(\)\s*\{\s*if \(emulatorState === 'running' && screenEl\?\.querySelector\('canvas'\)\)/,
    );
  });

  it('defines stage :focus-within styling and inset canvas focus outline', () => {
    assert.match(source, /\.stage:focus-within\s*\{/);
    assert.match(source, /#cpc-screen :global\(canvas:focus\)/);
    assert.match(source, /outline-offset:\s*-2px/);
  });

  it('routes missing-WebGL paths through renderRecoveryPanel without legacy showWebGLFallback', () => {
    assert.doesNotMatch(source, /\bshowWebGLFallback\b/);
    assert.match(source, /const WEBGL_RECOVERY_CONFIG:\s*RecoveryConfig\s*=\s*\{[\s\S]*?stage:\s*'webgl'[\s\S]*?canRetry:\s*false[\s\S]*?\};/);
    assert.match(
      source,
      /function renderRecoveryPanel\([\s\S]*?clearBootTimers\(\);[\s\S]*?emulatorState = 'error';[\s\S]*?if \(launchOverlayEl\) launchOverlayEl\.hidden = true;[\s\S]*?panel\.setAttribute\('role',\s*'alert'\);/,
    );
    const webglRecoveryCalls = source.match(/renderRecoveryPanel\(WEBGL_RECOVERY_CONFIG\)/g) ?? [];
    assert.equal(
      webglRecoveryCalls.length,
      3,
      'Expected initStage, startBootSequence, and bootEmulator to call renderRecoveryPanel(WEBGL_RECOVERY_CONFIG)',
    );
  });

  it('passes security verification on built dist directory when present', () => {
    if (!existsSync(distDirPath)) return;
    const result = verifyDistDirectory(distDirPath);
    assert.equal(result.ok, true, `Security verification failed: ${result.errors.join('; ')}`);
  });
});
