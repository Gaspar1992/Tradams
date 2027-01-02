import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import { describe, it } from 'node:test';

import { verifyDistDirectory } from '../scripts/verify-security.mjs';
import { resolveOfflineBadgeState } from '../src/utils/serviceWorker.ts';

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

  it('loads #rvmplayer-script with async instead of defer and without inline event handlers', () => {
    const rvmScriptMatch = source.match(/<script[\s\S]*?id="rvmplayer-script"[\s\S]*?>/);
    assert.ok(rvmScriptMatch, 'Expected #rvmplayer-script tag in index.astro');
    const tag = rvmScriptMatch[0];

    assert.match(tag, /\basync\b/);
    assert.doesNotMatch(tag, /\bdefer\b/);
    assert.doesNotMatch(tag, /\bonload\s*=/i);
    assert.doesNotMatch(tag, /\bonerror\s*=/i);
    assert.match(tag, /\bis:inline\b/);
    assert.match(source, /<link\s+slot="head"\s+rel="preconnect"\s+href="https:\/\/cdn\.rvmplayer\.org"\s+crossorigin\s*\/>/);
  });

  it('coordinates with an in-flight #rvmplayer-script, deduplicates concurrent calls, and falls back on settled failure', async () => {
    const helperMatch = source.match(
      /const SETTLED_SCRIPT_GRACE_MS = \d+;[\s\S]*?function ensureRvmPlayerLoaded\([\s\S]*?\n    \}/,
    );
    assert.ok(helperMatch, 'Expected ensureRvmPlayerLoaded() and resource timing helper in index.astro');

    const jsSnippet = helperMatch[0]
      .replace(/:\s*string/g, '')
      .replace(/:\s*boolean/g, '')
      .replace(/:\s*Promise<boolean>/g, '')
      .replace(/new Promise<boolean>/g, 'new Promise')
      .replace(/\s+as PerformanceResourceTiming/g, '')
      .replace(/\s+as HTMLScriptElement \| null/g, '');

    const createLoaderHarness = ({
      initialPlayer = undefined,
      resourceEntries = [],
      initialState = 'pending',
      timeoutMs = 200,
    } = {}) => {
      const baseListeners = { load: new Set(), error: new Set() };
      const appendedScripts = [];
      let rvmPlayer = initialPlayer;

      const baseAttrs = new Map([
        ['src', 'https://cdn.rvmplayer.org/rvmplayer.cpc6128.0.1.1.min.js'],
        ['integrity', 'sha384-ER0dSKLmwUDvv9BG7ahNkpKukQFsRp+P/3qRyEyf0mAE3tc1Esp/Zt3I8ADpO4LS'],
        ['crossorigin', 'anonymous'],
      ]);
      const baseScript = {
        src: baseAttrs.get('src'),
        getAttribute: (name) => baseAttrs.get(name) ?? null,
        addEventListener(type, fn) {
          baseListeners[type]?.add(fn);
        },
        removeEventListener(type, fn) {
          baseListeners[type]?.delete(fn);
        },
        emit(type) {
          for (const fn of [...(baseListeners[type] ?? [])]) {
            baseListeners[type].delete(fn);
            fn();
          }
        },
      };

      const doc = {
        getElementById: (id) => (id === 'rvmplayer-script' ? baseScript : null),
        querySelectorAll: (sel) => {
          if (sel === 'script[data-rvm-retry="1"]') {
            return appendedScripts.filter((s) => !s.removed);
          }
          return [];
        },
        createElement(tag) {
          assert.equal(tag, 'script');
          const el = {
            dataset: {},
            src: '',
            async: false,
            integrity: '',
            crossOrigin: '',
            onload: null,
            onerror: null,
            removed: false,
            remove() {
              this.removed = true;
            },
          };
          return el;
        },
        head: {
          appendChild(el) {
            appendedScripts.push(el);
            return el;
          },
        },
      };

      const perf = {
        getEntriesByName(url, type) {
          assert.equal(type, 'resource');
          return resourceEntries.filter((entry) => entry.name === url);
        },
      };

      const win = {
        setTimeout: (cb, ms) => globalThis.setTimeout(cb, ms),
        clearTimeout: (id) => globalThis.clearTimeout(id),
      };

      const factory = new Function(
        'window',
        'document',
        'performance',
        'getRvmPlayer',
        'NETWORK_TIMEOUT_MS',
        'initialState',
        `
        let scriptLoadPromise = null;
        let baseRvmScriptState = initialState;
        ${jsSnippet}
        return {
          ensureRvmPlayerLoaded,
          getState: () => ({ baseRvmScriptState, hasActivePromise: scriptLoadPromise !== null }),
        };
        `,
      );

      const api = factory(win, doc, perf, () => rvmPlayer, timeoutMs, initialState);
      return {
        ...api,
        baseScript,
        baseListeners,
        appendedScripts,
        setRvmPlayer(fn) {
          rvmPlayer = fn;
        },
      };
    };

    // 1. Already loaded: resolves true immediately without listeners or retry scripts
    const alreadyLoaded = createLoaderHarness({ initialPlayer: () => {} });
    assert.equal(await alreadyLoaded.ensureRvmPlayerLoaded(), true);
    assert.equal(alreadyLoaded.appendedScripts.length, 0);
    assert.equal(alreadyLoaded.baseListeners.load.size, 0);

    // 2. In-flight #rvmplayer-script: reuses existing request, deduplicates concurrent calls, 0 duplicate fetches
    const inFlight = createLoaderHarness({ timeoutMs: 500 });
    const p1 = inFlight.ensureRvmPlayerLoaded();
    const p2 = inFlight.ensureRvmPlayerLoaded();
    assert.equal(p1, p2, 'Expected concurrent ensureRvmPlayerLoaded calls to share scriptLoadPromise');
    assert.equal(inFlight.appendedScripts.length, 0, 'Must not inject retry script while #rvmplayer-script is in flight');
    assert.equal(inFlight.baseListeners.load.size, 1);

    inFlight.setRvmPlayer(() => {});
    inFlight.baseScript.emit('load');
    assert.deepEqual(await Promise.all([p1, p2]), [true, true]);
    assert.equal(inFlight.appendedScripts.length, 0);
    assert.equal(inFlight.getState().hasActivePromise, false);

    // 3. In-flight #rvmplayer-script errors: falls back to <script data-rvm-retry="1"> with SRI and crossorigin
    const onErrorFallback = createLoaderHarness({ timeoutMs: 500 });
    const errPromise = onErrorFallback.ensureRvmPlayerLoaded();
    assert.equal(onErrorFallback.appendedScripts.length, 0);
    onErrorFallback.baseScript.emit('error');
    assert.equal(onErrorFallback.appendedScripts.length, 1);
    const retryScript = onErrorFallback.appendedScripts[0];
    assert.equal(retryScript.dataset.rvmRetry, '1');
    assert.equal(retryScript.async, true);
    assert.equal(retryScript.src, 'https://cdn.rvmplayer.org/rvmplayer.cpc6128.0.1.1.min.js');
    assert.equal(retryScript.integrity, 'sha384-ER0dSKLmwUDvv9BG7ahNkpKukQFsRp+P/3qRyEyf0mAE3tc1Esp/Zt3I8ADpO4LS');
    assert.equal(retryScript.crossOrigin, 'anonymous');

    onErrorFallback.setRvmPlayer(() => {});
    retryScript.onload();
    assert.equal(await errPromise, true);

    // 4. Already failed before listeners attached (detected via Resource Timing entry): falls back to retry script
    const preFailed = createLoaderHarness({
      timeoutMs: 500,
      resourceEntries: [
        {
          name: 'https://cdn.rvmplayer.org/rvmplayer.cpc6128.0.1.1.min.js',
          responseEnd: 42.5,
        },
      ],
    });
    const preFailedPromise = preFailed.ensureRvmPlayerLoaded();
    await new Promise((resolve) => setTimeout(resolve, 140));
    assert.equal(preFailed.appendedScripts.length, 1, 'Expected fallback retry script after settled resource timing grace period');
    preFailed.setRvmPlayer(() => {});
    preFailed.appendedScripts[0].onload();
    assert.equal(await preFailedPromise, true);

    // 5. Stalled in-flight #rvmplayer-script times out cleanly; subsequent Retry injects retry script
    const stalled = createLoaderHarness({ timeoutMs: 40 });
    assert.equal(await stalled.ensureRvmPlayerLoaded(40), false);
    assert.equal(stalled.appendedScripts.length, 0);
    assert.equal(stalled.getState().baseRvmScriptState, 'error');

    const retryAfterTimeout = stalled.ensureRvmPlayerLoaded(300);
    assert.equal(stalled.appendedScripts.length, 1);
    stalled.setRvmPlayer(() => {});
    stalled.appendedScripts[0].onload();
    assert.equal(await retryAfterTimeout, true);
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
    const syncInertMatch = source.match(/function syncScreenInertState\([\s\S]*?\n    \}/);
    const setOverlayMatch = source.match(/function setLaunchOverlayVisible\([\s\S]*?\n    \}/);
    const initStageMatch = source.match(/function initStage\(\)\s*\{[\s\S]*?\n    \}/);
    assert.ok(hasWebGLMatch, 'Expected cachedWebGLSupport and hasWebGL() in index.astro');
    assert.ok(syncInertMatch, 'Expected syncScreenInertState() in index.astro');
    assert.ok(setOverlayMatch, 'Expected setLaunchOverlayVisible() in index.astro');
    assert.ok(initStageMatch, 'Expected initStage() in index.astro');

    const jsSnippet = `${hasWebGLMatch[0]}\n${syncInertMatch[0]}\n${setOverlayMatch[0]}\n${initStageMatch[0]}`
      .replace(/:\s*boolean \| null/g, '')
      .replace(/:\s*boolean/g, '')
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
        const screenAttrs = new Map();
        const screenEl = {
          inert: false,
          getAttribute: (name) => screenAttrs.get(name) ?? null,
          hasAttribute: (name) => screenAttrs.has(name),
          setAttribute: (name, value) => screenAttrs.set(name, String(value)),
          removeAttribute: (name) => screenAttrs.delete(name),
        };
        function setAttrIfChanged(el, name, value) {
          if (value === null || value === undefined) {
            if (el.hasAttribute(name)) el.removeAttribute(name);
            return;
          }
          const next = String(value);
          if (el.getAttribute(name) !== next) el.setAttribute(name, next);
        }
        const launchOverlayEl = { hidden: true };
        const autoPauseOverlayEl = { hidden: true };
        const launchIdleEl = { hidden: true };
        const launchBootEl = { hidden: false };
        ${jsSnippet}
        return {
          initStage,
          hasWebGL,
          getState: () => ({
            emulatorState,
            overlayHidden: launchOverlayEl.hidden,
            screenInert: screenEl.inert,
            screenAriaHidden: screenEl.getAttribute('aria-hidden'),
            idleHidden: launchIdleEl.hidden,
            bootHidden: launchBootEl.hidden,
          }),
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
    assert.equal(normal.getState().screenInert, true);
    assert.equal(normal.getState().screenAriaHidden, 'true');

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
    assert.equal(probesAfterFirstPlay, 2);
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
    assert.match(source, /const WEBGL_RECOVERY_CONFIG:\s*RecoveryState\s*=\s*\{[\s\S]*?stage:\s*'webgl'[\s\S]*?canRetry:\s*false[\s\S]*?\};/);
    assert.match(
      source,
      /function renderRecoveryPanel\([\s\S]*?clearBootTimers\(\);[\s\S]*?emulatorState = 'error';[\s\S]*?setLaunchOverlayVisible\(false\);[\s\S]*?panel\.setAttribute\('role',\s*'alert'\);/,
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

  it('keeps #cpc-screen inert and aria-hidden in sync with #launch-overlay visibility', () => {
    const screenTagMatch = source.match(/<div[\s\S]*?id="cpc-screen"[\s\S]*?>/);
    assert.ok(screenTagMatch, 'Expected #cpc-screen element in index.astro');
    assert.match(screenTagMatch[0], /\binert\b/);
    assert.match(screenTagMatch[0], /aria-hidden="true"/);

    const syncInertMatch = source.match(/function syncScreenInertState\([\s\S]*?\n    \}/);
    const setOverlayMatch = source.match(/function setLaunchOverlayVisible\([\s\S]*?\n    \}/);
    assert.ok(syncInertMatch, 'Expected syncScreenInertState() in index.astro');
    assert.ok(setOverlayMatch, 'Expected setLaunchOverlayVisible() in index.astro');

    // All writes to launchOverlayEl.hidden should go through setLaunchOverlayVisible()
    const directHiddenWrites = source.match(/launchOverlayEl\.hidden\s*=/g) ?? [];
    assert.equal(
      directHiddenWrites.length,
      1,
      'Expected launchOverlayEl.hidden to be assigned only inside setLaunchOverlayVisible()',
    );

    const jsSnippet = `${syncInertMatch[0]}\n${setOverlayMatch[0]}`.replace(/:\s*boolean/g, '');
    const factory = new Function(`
      const attrs = new Map();
      const screenEl = {
        inert: false,
        getAttribute: (name) => attrs.get(name) ?? null,
        hasAttribute: (name) => attrs.has(name),
        setAttribute: (name, value) => attrs.set(name, String(value)),
        removeAttribute: (name) => attrs.delete(name),
      };
      const launchOverlayEl = { hidden: true };
      const autoPauseOverlayEl = { hidden: true };
      function setAttrIfChanged(el, name, value) {
        if (value === null || value === undefined) {
          if (el.hasAttribute(name)) el.removeAttribute(name);
          return;
        }
        const next = String(value);
        if (el.getAttribute(name) !== next) el.setAttribute(name, next);
      }
      ${jsSnippet}
      return { setLaunchOverlayVisible, screenEl, launchOverlayEl };
    `);

    const { setLaunchOverlayVisible, screenEl, launchOverlayEl } = factory();
    setLaunchOverlayVisible(true);
    assert.equal(launchOverlayEl.hidden, false);
    assert.equal(screenEl.inert, true);
    assert.equal(screenEl.getAttribute('aria-hidden'), 'true');

    setLaunchOverlayVisible(false);
    assert.equal(launchOverlayEl.hidden, true);
    assert.equal(screenEl.inert, false);
    assert.equal(screenEl.getAttribute('aria-hidden'), null);
  });

  it('transfers focus to #launch-boot before hiding #launch-idle and focuses recovery actions on boot failure', () => {
    const launchKeysTagMatch = source.match(/<div[^>]*class="launch-keys"[^>]*>/);
    assert.ok(launchKeysTagMatch, 'Expected .launch-keys element in index.astro');
    assert.match(launchKeysTagMatch[0], /role="group"/);
    assert.match(launchKeysTagMatch[0], /aria-label="/);
    assert.match(launchKeysTagMatch[0], /data-i18n-aria="launch\.keysAria"/);

    const launchBootTagMatch = source.match(/<div[^>]*id="launch-boot"[^>]*>/);
    assert.ok(launchBootTagMatch, 'Expected #launch-boot element in index.astro');
    assert.match(launchBootTagMatch[0], /role="group"/);
    assert.match(launchBootTagMatch[0], /tabindex="-1"/);
    assert.match(launchBootTagMatch[0], /aria-labelledby="boot-phase-label"/);

    const startBootMatch = source.match(/async function startBootSequence\([\s\S]*?\n    \}/);
    assert.ok(startBootMatch, 'Expected startBootSequence() in index.astro');
    const body = startBootMatch[0];

    assert.match(body, /if \(isBooting\) return;/);

    const overlayShowIdx = body.indexOf('setLaunchOverlayVisible(true);');
    const bootShowIdx = body.indexOf('launchBootEl.hidden = false;');
    const bootFocusIdx = body.indexOf('launchBootEl.focus({ preventScroll: true });');
    const idleHideIdx = body.indexOf('if (launchIdleEl) launchIdleEl.hidden = true;');
    assert.ok(overlayShowIdx !== -1, 'Expected setLaunchOverlayVisible(true) in startBootSequence()');
    assert.ok(bootShowIdx > overlayShowIdx, 'Expected #launch-boot to unhide after overlay becomes visible');
    assert.ok(bootFocusIdx > bootShowIdx, 'Expected #launch-boot to receive focus after unhiding');
    assert.ok(idleHideIdx > bootFocusIdx, 'Expected #launch-idle to hide only after #launch-boot is focused');

    assert.match(
      body,
      /if \(!started\)\s*\{[\s\S]*?setLaunchOverlayVisible\(false\);[\s\S]*?focusRecoveryAction\(\);/,
    );
    assert.match(
      body,
      /emulatorState = 'running';[\s\S]*?setLaunchOverlayVisible\(false\);[\s\S]*?if \(focusEmulatorCanvas\(\)\)\s*\{\s*pendingCanvasFocus = false;\s*\}/,
    );
  });

  it('guards focusEmulatorCanvas() against non-running, inert, or covered states and defers restart focus', () => {
    const focusFnMatch = source.match(/function focusEmulatorCanvas\([\s\S]*?\n    \}/);
    assert.ok(focusFnMatch, 'Expected focusEmulatorCanvas() in index.astro');

    const jsSnippet = focusFnMatch[0].replace(/:\s*\{\s*click\?:\s*boolean\s*\}/g, '');
    const factory = new Function(`
      let emulatorState = 'idle';
      let focusCalls = 0;
      let clickCalls = 0;
      const canvasAttrs = new Map();
      const canvas = {
        getAttribute: (name) => canvasAttrs.get(name) ?? null,
        hasAttribute: (name) => canvasAttrs.has(name),
        setAttribute: (name, value) => canvasAttrs.set(name, String(value)),
        removeAttribute: (name) => canvasAttrs.delete(name),
        focus: () => { focusCalls += 1; },
        click: () => { clickCalls += 1; },
      };
      const screenEl = {
        inert: true,
        querySelector: (sel) => (sel === 'canvas' ? canvas : null),
      };
      const launchOverlayEl = { hidden: false };
      function setAttrIfChanged(el, name, value) {
        if (value === null || value === undefined) {
          if (el.hasAttribute(name)) el.removeAttribute(name);
          return;
        }
        const next = String(value);
        if (el.getAttribute(name) !== next) el.setAttribute(name, next);
      }
      ${jsSnippet}
      return {
        focusEmulatorCanvas,
        setState: (state) => { emulatorState = state; },
        screenEl,
        launchOverlayEl,
        getCounts: () => ({ focusCalls, clickCalls }),
      };
    `);

    const harness = factory();
    // Blocked while booting
    harness.setState('booting');
    assert.equal(harness.focusEmulatorCanvas({ click: true }), false);
    assert.deepEqual(harness.getCounts(), { focusCalls: 0, clickCalls: 0 });

    // Blocked while running if screenEl is still inert
    harness.setState('running');
    harness.launchOverlayEl.hidden = true;
    harness.screenEl.inert = true;
    assert.equal(harness.focusEmulatorCanvas(), false);
    assert.deepEqual(harness.getCounts(), { focusCalls: 0, clickCalls: 0 });

    // Blocked while running if launch overlay is still visible
    harness.screenEl.inert = false;
    harness.launchOverlayEl.hidden = false;
    assert.equal(harness.focusEmulatorCanvas(), false);
    assert.deepEqual(harness.getCounts(), { focusCalls: 0, clickCalls: 0 });

    // Allowed once running, non-inert, and overlay hidden
    harness.launchOverlayEl.hidden = true;
    assert.equal(harness.focusEmulatorCanvas({ click: true }), true);
    assert.deepEqual(harness.getCounts(), { focusCalls: 1, clickCalls: 1 });

    // executeRestart() should defer canvas focus to startBootSequence() completion
    const executeRestartMatch = source.match(/function executeRestart\(\)\s*\{[\s\S]*?\n    \}/);
    assert.ok(executeRestartMatch, 'Expected executeRestart() in index.astro');
    assert.match(executeRestartMatch[0], /pendingCanvasFocus = true;/);
    assert.match(executeRestartMatch[0], /startBootSequence\(\{\s*isRestart:\s*true\s*\}\)/);
    assert.doesNotMatch(executeRestartMatch[0], /focusEmulatorCanvas\(/);
  });

  it('exposes #launch-offline-pill as a polite status live region and guards offline transition announcements', () => {
    const launchFooterTagMatch = source.match(/<div[^>]*class="launch-footer"[^>]*>/);
    assert.ok(launchFooterTagMatch, 'Expected .launch-footer element in index.astro');
    assert.doesNotMatch(launchFooterTagMatch[0], /aria-hidden\s*=/);

    const statusPillTagMatch = source.match(/<span[^>]*class="launch-status-pill"[^>]*>/);
    assert.ok(statusPillTagMatch, 'Expected .launch-status-pill element in index.astro');
    assert.match(statusPillTagMatch[0], /aria-hidden="true"/);

    const footerMetaTagMatch = source.match(/<span[^>]*class="launch-footer-meta"[^>]*>/);
    assert.ok(footerMetaTagMatch, 'Expected .launch-footer-meta element in index.astro');
    assert.match(footerMetaTagMatch[0], /aria-hidden="true"/);

    const offlineIconTagMatch = source.match(/<svg[\s\S]*?class="launch-offline-icon"[\s\S]*?>/);
    assert.ok(offlineIconTagMatch, 'Expected .launch-offline-icon element in index.astro');
    assert.match(offlineIconTagMatch[0], /aria-hidden="true"/);

    const offlinePillTagMatch = source.match(/<span[\s\S]*?id="launch-offline-pill"[\s\S]*?>/);
    assert.ok(offlinePillTagMatch, 'Expected #launch-offline-pill element in index.astro');
    assert.match(offlinePillTagMatch[0], /role="status"/);
    assert.match(offlinePillTagMatch[0], /aria-live="polite"/);
    assert.match(offlinePillTagMatch[0], /aria-atomic="true"/);

    const offlineLogicMatch = source.match(
      /let lastOfflineBadgeMode: OfflineBadgeState\['mode'\] = 'hidden';[\s\S]*?function syncOfflineIndicator\([\s\S]*?\n    \}/,
    );
    assert.ok(offlineLogicMatch, 'Expected lastOfflineBadgeMode and syncOfflineIndicator() in index.astro');

    const jsSnippet = offlineLogicMatch[0]
      .replace(/:\s*OfflineBadgeState\['mode'\]/g, '')
      .replace(/\):\s*boolean\b/g, ')');

    const factory = new Function(
      'resolveOfflineBadgeState',
      `
      let swOfflineReady = false;
      let online = true;
      let narrowViewport = false;
      let locale = 'es';
      const translations = {
        es: { 'offline.ready': 'Listo sin conexión', 'offline.mode': 'Modo sin conexión' },
        en: { 'offline.ready': 'Ready offline', 'offline.mode': 'Offline mode' },
      };
      const tr = (key) => translations[locale][key] ?? key;
      const operations = [];
      const announcements = [];
      const announce = (msg) => announcements.push(msg);

      let pillHidden = true;
      const launchOfflinePillEl = {
        dataset: { offlineMode: 'hidden' },
        get hidden() { return pillHidden; },
        set hidden(value) {
          pillHidden = Boolean(value);
          operations.push('pill.hidden=' + pillHidden);
        },
      };

      let pillText = 'Listo sin conexión';
      const launchOfflineTextEl = {
        dataset: { i18n: 'offline.ready' },
        get textContent() { return pillText; },
        set textContent(value) {
          pillText = String(value);
          operations.push('text=' + pillText);
        },
      };

      const launchOverlayEl = { hidden: false };
      const navigator = {
        get onLine() { return online; },
      };
      const window = {
        matchMedia: (query) => ({
          matches: query === '(max-width: 520px)' ? narrowViewport : false,
        }),
      };

      ${jsSnippet}

      return {
        syncOfflineIndicator,
        launchOverlayEl,
        launchOfflinePillEl,
        launchOfflineTextEl,
        operations,
        announcements,
        setState: (next) => {
          if ('swReady' in next) swOfflineReady = next.swReady;
          if ('online' in next) online = next.online;
          if ('narrowViewport' in next) narrowViewport = next.narrowViewport;
          if ('locale' in next) locale = next.locale;
        },
      };
    `,
    );

    const harness = factory(resolveOfflineBadgeState);

    // Initial state: online, SW not ready -> remains hidden, no announcement
    harness.syncOfflineIndicator();
    assert.equal(harness.launchOfflinePillEl.hidden, true);
    assert.equal(harness.launchOfflinePillEl.dataset.offlineMode, 'hidden');
    assert.deepEqual(harness.announcements, []);

    // Transition hidden -> ready while overlay is visible and viewport > 520px:
    // reveals pill before updating text and does not double-announce via #emu-status
    harness.operations.length = 0;
    harness.setState({ swReady: true, online: true });
    harness.syncOfflineIndicator();
    assert.equal(harness.launchOfflinePillEl.hidden, false);
    assert.equal(harness.launchOfflinePillEl.dataset.offlineMode, 'ready');
    assert.equal(harness.launchOfflineTextEl.dataset.i18n, 'offline.ready');
    assert.equal(harness.launchOfflineTextEl.textContent, 'Listo sin conexión');
    const unhideIdx = harness.operations.indexOf('pill.hidden=false');
    const textSetIdx = harness.operations.lastIndexOf('text=Listo sin conexión');
    assert.ok(unhideIdx !== -1, 'Expected #launch-offline-pill to be revealed');
    assert.ok(textSetIdx > unhideIdx, 'Expected #launch-offline-pill to reveal before mutating #launch-offline-text');
    assert.deepEqual(harness.announcements, []);

    // Repeated SW ready callbacks for the same mode should not mutate text or announce
    harness.operations.length = 0;
    harness.syncOfflineIndicator();
    assert.deepEqual(harness.operations, []);
    assert.deepEqual(harness.announcements, []);

    // Transition ready -> offline while pill is visible should not duplicate via #emu-status
    harness.setState({ online: false });
    harness.syncOfflineIndicator();
    assert.equal(harness.launchOfflinePillEl.dataset.offlineMode, 'offline');
    assert.equal(harness.launchOfflineTextEl.dataset.i18n, 'offline.mode');
    assert.equal(harness.launchOfflineTextEl.textContent, 'Modo sin conexión');
    assert.deepEqual(harness.announcements, []);

    // Transition offline -> ready while #launch-overlay is hidden falls back to #emu-status once
    harness.launchOverlayEl.hidden = true;
    harness.setState({ online: true });
    harness.syncOfflineIndicator();
    assert.deepEqual(harness.announcements, ['Listo sin conexión']);
    harness.syncOfflineIndicator();
    assert.deepEqual(harness.announcements, ['Listo sin conexión']);

    // Transition ready -> offline at max-width: 520px falls back to #emu-status once
    harness.launchOverlayEl.hidden = false;
    harness.setState({ narrowViewport: true, online: false });
    harness.syncOfflineIndicator();
    assert.deepEqual(harness.announcements, ['Listo sin conexión', 'Modo sin conexión']);

    // Locale change updates #launch-offline-text silently without triggering announce()
    harness.setState({ locale: 'en' });
    harness.syncOfflineIndicator();
    assert.equal(harness.launchOfflineTextEl.textContent, 'Offline mode');
    assert.deepEqual(harness.announcements, ['Listo sin conexión', 'Modo sin conexión']);
  });

  it('passes security verification and renders async #rvmplayer-script on built dist directory when present', () => {
    if (!existsSync(distDirPath)) return;
    const result = verifyDistDirectory(distDirPath);
    assert.equal(result.ok, true, `Security verification failed: ${result.errors.join('; ')}`);

    const builtIndexPath = new URL('../dist/index.html', import.meta.url).pathname;
    if (!existsSync(builtIndexPath)) return;
    const builtHtml = readFileSync(builtIndexPath, 'utf8');
    const builtRvmScript = builtHtml.match(/<script\b[^>]*id="rvmplayer-script"[^>]*>/);
    assert.ok(builtRvmScript, 'Expected #rvmplayer-script tag in built dist/index.html');
    assert.match(builtRvmScript[0], /\basync\b/);
    assert.doesNotMatch(builtRvmScript[0], /\bdefer\b/);
    assert.match(
      builtRvmScript[0],
      /integrity="sha384-ER0dSKLmwUDvv9BG7ahNkpKukQFsRp\+P\/3qRyEyf0mAE3tc1Esp\/Zt3I8ADpO4LS"/,
    );
    assert.match(builtRvmScript[0], /crossorigin="anonymous"/);
  });
});
