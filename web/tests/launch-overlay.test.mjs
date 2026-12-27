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

  it('memoizes hasWebGL and defers context probing out of initStage until Play', () => {
    assert.match(source, /let cachedWebGLSupport:\s*boolean \| null = null;/);
    assert.match(
      source,
      /function hasWebGL\(\)\s*\{\s*if \(cachedWebGLSupport !== null\) return cachedWebGLSupport;/,
    );

    const initStageMatch = source.match(/function initStage\(\)\s*\{[\s\S]*?\n    \}/);
    assert.ok(initStageMatch, 'Expected initStage() function in index.astro');
    const initStageBody = initStageMatch[0];
    assert.match(initStageBody, /typeof window\.WebGLRenderingContext !== 'function'/);
    assert.match(initStageBody, /renderRecoveryPanel\(WEBGL_RECOVERY_CONFIG\);/);
    assert.doesNotMatch(initStageBody, /hasWebGL\(/);

    const startBootMatch = source.match(/async function startBootSequence\([\s\S]*?\n    \}/);
    assert.ok(startBootMatch, 'Expected startBootSequence() function in index.astro');
    assert.match(startBootMatch[0], /if \(!hasWebGL\(\)\)/);

    const bootEmulatorMatch = source.match(/async function bootEmulator\([\s\S]*?\n    \}/);
    assert.ok(bootEmulatorMatch, 'Expected bootEmulator() function in index.astro');
    assert.match(bootEmulatorMatch[0], /if \(!hasWebGL\(\)\)/);
  });

  it('probes WebGL 0 times on load, 1 time on cold Play, and 0 times on Restart', () => {
    const hasWebGLMatch = source.match(
      /let cachedWebGLSupport:\s*boolean \| null = null;[\s\S]*?function hasWebGL\(\)\s*\{[\s\S]*?\n    \}/,
    );
    const initStageMatch = source.match(/function initStage\(\)\s*\{[\s\S]*?\n    \}/);
    assert.ok(hasWebGLMatch, 'Expected cachedWebGLSupport and hasWebGL() in index.astro');
    assert.ok(initStageMatch, 'Expected initStage() in index.astro');

    const jsSnippet = `${hasWebGLMatch[0]}\n${initStageMatch[0]}`
      .replace(/:\s*boolean \| null/g, '')
      .replace(/\s+as WebGL2?RenderingContext \| null/g, '');

    const createHarness = ({ hasApi = true, contextSupported = true } = {}) => {
      let getContextCalls = 0;
      let loseContextCalls = 0;
      let fallbackCalls = 0;
      const win = hasApi ? { WebGLRenderingContext: function WebGLRenderingContext() {} } : {};
      const doc = {
        createElement(tag) {
          assert.equal(tag, 'canvas');
          return {
            getContext() {
              getContextCalls += 1;
              if (!contextSupported) return null;
              return {
                getExtension(name) {
                  assert.equal(name, 'WEBGL_lose_context');
                  return {
                    loseContext() {
                      loseContextCalls += 1;
                    },
                  };
                },
              };
            },
          };
        },
      };

      const factory = new Function(
        'window',
        'document',
        'renderRecoveryPanel',
        'WEBGL_RECOVERY_CONFIG',
        'stopGamepadLoop',
        'initOfflineIndicator',
        `
        let emulatorState = 'idle';
        const launchOverlayEl = { hidden: true };
        const launchIdleEl = { hidden: true };
        const launchBootEl = { hidden: false };
        ${jsSnippet}
        return {
          initStage,
          hasWebGL,
          getState: () => ({ emulatorState, overlayHidden: launchOverlayEl.hidden, idleHidden: launchIdleEl.hidden, bootHidden: launchBootEl.hidden }),
        };
        `,
      );

      const api = factory(win, doc, () => {
        fallbackCalls += 1;
      }, {}, () => {}, () => {});
      return {
        ...api,
        getCounts: () => ({ getContextCalls, loseContextCalls, fallbackCalls }),
      };
    };

    // Normal browser: 0 probes on load, 1 on cold Play (startBootSequence + bootEmulator), 0 on Restart
    const normal = createHarness({ hasApi: true, contextSupported: true });
    normal.initStage();
    assert.equal(normal.getCounts().getContextCalls, 0);
    assert.equal(normal.getCounts().fallbackCalls, 0);
    assert.equal(normal.getState().overlayHidden, false);

    // Cold Play: startBootSequence() then bootEmulator()
    assert.equal(normal.hasWebGL(), true);
    assert.equal(normal.hasWebGL(), true);
    assert.equal(normal.getCounts().getContextCalls, 1);
    assert.equal(normal.getCounts().loseContextCalls, 1);

    // executeRestart(): startBootSequence({ isRestart: true }) then bootEmulator()
    assert.equal(normal.hasWebGL(), true);
    assert.equal(normal.hasWebGL(), true);
    assert.equal(normal.getCounts().getContextCalls, 1);

    // Missing WebGLRenderingContext API: fallback on load with 0 getContext calls
    const missingApi = createHarness({ hasApi: false, contextSupported: false });
    missingApi.initStage();
    assert.equal(missingApi.getCounts().getContextCalls, 0);
    assert.equal(missingApi.getCounts().fallbackCalls, 1);

    // WebGLRenderingContext present, but getContext fails: idle on load, cached false on Play
    const blockedGpu = createHarness({ hasApi: true, contextSupported: false });
    blockedGpu.initStage();
    assert.equal(blockedGpu.getCounts().getContextCalls, 0);
    assert.equal(blockedGpu.getCounts().fallbackCalls, 0);
    assert.equal(blockedGpu.hasWebGL(), false);
    const probesAfterFirstPlay = blockedGpu.getCounts().getContextCalls;
    assert.equal(probesAfterFirstPlay, 3);
    assert.equal(blockedGpu.hasWebGL(), false);
    assert.equal(blockedGpu.getCounts().getContextCalls, probesAfterFirstPlay);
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

  it('uses CSS grid flow on .stage and .stage-screen and relative positioning on .launch-overlay to prevent reflow clipping', () => {
    const stageBlock = source.match(/\.stage\s*\{[^}]*\}/)?.[0] ?? '';
    const stageScreenBlock = source.match(/\.stage-screen\s*\{[^}]*\}/)?.[0] ?? '';
    const screenBlock = source.match(/#cpc-screen\s*\{[^}]*\}/)?.[0] ?? '';
    const overlayBlock = source.match(/\.launch-overlay\s*\{[^}]*\}/)?.[0] ?? '';

    assert.match(stageBlock, /display:\s*grid;/);
    assert.match(stageScreenBlock, /display:\s*grid;/);
    assert.match(screenBlock, /grid-area:\s*1\s*\/\s*1;/);
    assert.match(overlayBlock, /grid-area:\s*1\s*\/\s*1;/);
    assert.match(overlayBlock, /position:\s*relative;/);
    assert.doesNotMatch(overlayBlock, /position:\s*absolute;/);
  });

  it('closes .stage before the toolbar so page controls never nest inside the emulator stage', () => {
    const stageStart = source.indexOf('<div class="stage" id="emulator-stage">');
    const toolbarStart = source.indexOf('<div class="toolbar"');
    assert.ok(stageStart !== -1, 'Expected #emulator-stage opening div');
    assert.ok(toolbarStart > stageStart, 'Expected .toolbar to appear after #emulator-stage');

    const slice = source.slice(stageStart, toolbarStart);
    const opens = (slice.match(/<div\b/g) ?? []).length;
    const closes = (slice.match(/<\/div>/g) ?? []).length;
    assert.equal(opens, closes, `Expected balanced <div> tags inside #emulator-stage (opens=${opens}, closes=${closes})`);
  });

  it('constrains mounted .rvmLogo and its image responsively inside #cpc-screen', () => {
    const logoBlock = source.match(/#cpc-screen :global\(\.rvmLogo\)\s*\{[^}]*\}/)?.[0] ?? '';
    const logoImgBlock = source.match(/#cpc-screen :global\(\.rvmLogo img\)\s*\{[^}]*\}/)?.[0] ?? '';
    const logoPBlock = source.match(/#cpc-screen :global\(\.rvmLogo p\)\s*\{[^}]*\}/)?.[0] ?? '';

    assert.match(logoBlock, /max-height:\s*calc\(100%\s*-\s*16px\);/);
    assert.match(logoBlock, /max-width:\s*calc\(100%\s*-\s*16px\);/);
    assert.match(logoBlock, /padding:\s*clamp\(10px,\s*3vw,\s*30px\);/);
    assert.match(logoImgBlock, /width:\s*clamp\(64px,\s*24vw,\s*200px\);/);
    assert.match(logoImgBlock, /max-height:\s*100%;/);
    assert.match(logoImgBlock, /object-fit:\s*contain;/);
    assert.match(logoPBlock, /font-size:\s*clamp\(0\.75rem,\s*2\.5vw,\s*1rem\);/);
  });

  it('disables the infinite pulsating animation on .rvmLogo for all users (WCAG 2.2 SC 2.2.2)', () => {
    const logoBlock = source.match(/#cpc-screen :global\(\.rvmLogo\)\s*\{[^}]*\}/)?.[0] ?? '';

    assert.match(logoBlock, /animation:\s*none;/);
    assert.doesNotMatch(logoBlock, /animation:\s*none\s*!important/);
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
