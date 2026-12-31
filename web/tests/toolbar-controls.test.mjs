import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { describe, it } from 'node:test';

import { DISPLAY_STORAGE_KEY } from '../src/utils/displayConfig.ts';
import { t } from '../src/utils/i18n.ts';

const indexAstroPath = new URL('../src/pages/index.astro', import.meta.url).pathname;
const controlsModalPath = new URL('../src/components/ControlsModal.astro', import.meta.url).pathname;

describe('emulator toolbar and fullscreen controls', () => {
  it('renders pause toolbar button, stateful fullscreen toggle, hint line, and P/ESC controls card', () => {
    const source = readFileSync(indexAstroPath, 'utf8');

    assert.match(source, /id="btn-pause"/, 'Expected #btn-pause button in toolbar');
    assert.match(source, /Pausar \/ Minimapa \(P\)/, 'Expected Spanish pause button label');
    assert.match(source, /id="btn-fullscreen"[^>]*aria-pressed="false"/, 'Expected #btn-fullscreen with initial aria-pressed="false"');
    assert.match(source, /toolbar\.fullscreenExit/, 'Expected localized fullscreen exit key');
    assert.equal(t('toolbar.fullscreenExit', 'es'), 'Salir de Pantalla Completa', 'Expected Spanish fullscreen exit label');
    assert.equal(t('toolbar.fullscreenExit', 'en'), 'Exit Fullscreen', 'Expected English fullscreen exit label');
    assert.match(source, /document\.fullscreenElement/, 'Expected document.fullscreenElement check');
    assert.match(source, /document\.exitFullscreen/, 'Expected document.exitFullscreen() exit path');
    assert.match(source, /fullscreenchange/, 'Expected fullscreenchange listener');
    assert.match(source, /Atajo en pantalla completa:/, 'Expected fullscreen shortcut hint line');
    assert.match(source, /<kbd>F12<\/kbd>\s*(?:<span[^>]*>)?para capturar pantalla/, 'Expected F12 shortcut hint in toolbar-hint');
    assert.match(source, /<kbd>P<\/kbd>\s*\/\s*<kbd(?:\s+data-control-display="pause")?>ESC<\/kbd>\s*—\s*Pausa &amp; minimapa/, 'Expected P / ESC in CONTROLES card');
    assert.match(source, /<kbd>F12<\/kbd>\s*—\s*Capturar pantalla \(PNG\)/, 'Expected F12 row in CONTROLES card');
  });

  it('renders screenshot toolbar button, status toast, one-shot screenshot capture without WebGL buffer preservation, and F12 shortcut', () => {
    const source = readFileSync(indexAstroPath, 'utf8');

    assert.match(source, /id="btn-screenshot"/, 'Expected #btn-screenshot button in toolbar');
    assert.match(source, /Capturar pantalla \(F12\)/, 'Expected Spanish screenshot button label');
    assert.match(
      source,
      /id="screenshot-toast"[^>]*role="status"[^>]*aria-live="polite"/,
      'Expected #screenshot-toast live status banner',
    );
    assert.doesNotMatch(
      source,
      /withPreservedWebGLDrawingBuffer/,
      'Expected bootEmulator not to force preserveDrawingBuffer via withPreservedWebGLDrawingBuffer',
    );
    assert.match(source, /captureWebGLScreenshot/, 'Expected captureWebGLScreenshot usage');
    assert.match(source, /e\.key === 'F12'/, 'Expected F12 capture-phase keyboard shortcut');
  });

  it('renders toolbar mute button, volume slider, Web Audio GainNode routing, fallback, touch M button, and M controls legend', () => {
    const source = readFileSync(indexAstroPath, 'utf8');

    assert.match(source, /id="btn-mute"[^>]*aria-pressed="false"/, 'Expected #btn-mute with initial aria-pressed="false"');
    assert.match(source, /id="volume-slider"/, 'Expected #volume-slider input in toolbar');
    assert.match(source, /aria-valuetext=/, 'Expected aria-valuetext on volume slider');
    assert.match(source, /id="volume-readout"/, 'Expected #volume-readout percentage display');
    assert.match(source, /createGain/, 'Expected Web Audio GainNode interception');
    assert.match(source, /data-a11y-kind="mute"/, 'Expected RVMPlayer internal mute fallback selector');
    assert.match(source, /data-virtual-key="m"/, 'Expected touch virtual gamepad M mute button');
    assert.match(source, /<kbd data-control-display="mute">M<\/kbd>\s*—\s*Silenciar audio/, 'Expected M mute legend in CONTROLES card');
    assert.match(source, /<kbd data-control-display="mute">M<\/kbd>\s*(?:<span[^>]*>)?para silenciar audio/, 'Expected M mute hint in .toolbar-hint');
  });

  it('aligns #btn-mute accessible name with visible label and enables wrapping on .audio-control-group', () => {
    const source = readFileSync(indexAstroPath, 'utf8');

    assert.match(
      source,
      /class="audio-control-group"[^>]*role="group"[^>]*aria-label="Controles de audio"/,
      'Expected .audio-control-group to preserve role="group" and aria-label="Controles de audio"',
    );
    const muteBtnTagMatch = source.match(/<button\b[^>]*id="btn-mute"[^>]*>/);
    assert.ok(muteBtnTagMatch, 'Expected #btn-mute button opening tag');
    assert.doesNotMatch(
      muteBtnTagMatch[0],
      /\baria-label=/,
      'Expected #btn-mute not to set a conflicting aria-label attribute',
    );
    assert.doesNotMatch(
      source,
      /setAttrIfChanged\(\s*btnMute,\s*'aria-label'/,
      'Expected syncAudioUI() not to overwrite aria-label on #btn-mute',
    );
    assert.match(
      source,
      /\.audio-control-group\s*\{[^}]*flex-wrap:\s*wrap;[^}]*box-sizing:\s*border-box;/s,
      'Expected .audio-control-group to declare flex-wrap: wrap and box-sizing: border-box',
    );
    assert.match(
      source,
      /\.audio-mute-btn\s*\{[^}]*min-width:\s*0;[^}]*max-width:\s*100%;/s,
      'Expected .audio-mute-btn to declare min-width: 0 and max-width: 100%',
    );
    assert.match(
      source,
      /\.volume-slider-wrap\s*\{[^}]*min-width:\s*0;[^}]*max-width:\s*100%;/s,
      'Expected .volume-slider-wrap to declare min-width: 0 and max-width: 100%',
    );
    assert.match(
      source,
      /\.volume-slider\s*\{[^}]*min-width:\s*0;[^}]*max-width:\s*100%;/s,
      'Expected .volume-slider to declare min-width: 0 and max-width: 100%',
    );
  });

  it('uses a single fullscreen sync helper without redundant btnFullscreen alias', () => {
    const source = readFileSync(indexAstroPath, 'utf8');

    assert.doesNotMatch(source, /\bbtnFullscreen\b/, 'Expected redundant btnFullscreen alias to be removed');
    assert.doesNotMatch(source, /\bsyncFullscreenButton\b/, 'Expected syncFullscreenButton to be merged into syncFullscreenState');
    assert.match(source, /function syncFullscreenState\(/, 'Expected unified syncFullscreenState helper');
    assert.match(
      source,
      /fullscreenchange[\s\S]*?syncFullscreenState\(\{\s*announceChange:\s*true,\s*syncA11y:\s*true\s*\}\)/,
      'Expected fullscreenchange listener to invoke unified syncFullscreenState once',
    );
  });

  it('renders persistent CRT and pixel-crisp toolbar toggle with pixelated canvas scaling', () => {
    const source = readFileSync(indexAstroPath, 'utf8');

    assert.equal(DISPLAY_STORAGE_KEY, 'tradams.display.v1');
    assert.match(source, /id="btn-crt-mode"[^>]*aria-pressed="true"/, 'Expected #btn-crt-mode with initial aria-pressed="true"');
    assert.match(source, /Modo CRT/, 'Expected Modo CRT label');
    assert.match(source, /toolbar\.pixelCrispMode/, 'Expected localized pixel-crisp mode key');
    assert.equal(t('toolbar.pixelCrispMode', 'es'), 'Modo Píxel Nítido', 'Expected Spanish Modo Píxel Nítido label');
    assert.equal(t('toolbar.pixelCrispMode', 'en'), 'Crisp Pixel Mode', 'Expected English Crisp Pixel Mode label');
    assert.match(source, /readDisplayConfig/, 'Expected index.astro to load display preference via readDisplayConfig');
    assert.match(source, /writeDisplayConfig/, 'Expected index.astro to persist display preference via writeDisplayConfig');
    assert.match(
      source,
      /#cpc-screen\[data-crt="off"\]\s*:global\(canvas\)\s*\{[^}]*image-rendering:\s*pixelated;/,
      'Expected pixelated canvas scaling CSS when data-crt="off"',
    );
  });

  it('renders #auto-pause-overlay, wires autoPausedByPortal lifecycle, and exposes auto-pause toggle in ControlsModal', () => {
    const indexSource = readFileSync(indexAstroPath, 'utf8');
    const modalSource = readFileSync(controlsModalPath, 'utf8');

    assert.match(indexSource, /id="auto-pause-overlay"/, 'Expected #auto-pause-overlay inside #emulator-stage');
    assert.match(indexSource, /id="btn-resume-auto-pause"/, 'Expected #btn-resume-auto-pause button');
    assert.match(indexSource, /Juego en pausa/, 'Expected "Juego en pausa" heading in auto-pause overlay');
    assert.match(indexSource, /Reanudar partida/, 'Expected "Reanudar partida" button label');
    assert.match(indexSource, /let autoPausedByPortal:/, 'Expected autoPausedByPortal state tracking');
    assert.match(indexSource, /function requestAutoPause\(/, 'Expected requestAutoPause helper');
    assert.match(indexSource, /requestAutoPause\('focus'\)/, 'Expected focus/blur/visibility auto-pause trigger');
    assert.match(indexSource, /requestAutoPause\('modal'\)/, 'Expected modal open auto-pause trigger');
    assert.match(indexSource, /autoPausedByPortal === 'modal'/, 'Expected modal close conditional auto-resume');
    assert.match(indexSource, /\[data-a11y-kind="pause"\]/, 'Expected RVMPlayer pause control selector');
    assert.match(indexSource, /ctx\.suspend\(\)/, 'Expected AudioContext.suspend() on auto-pause');

    assert.match(
      modalSource,
      /type="checkbox"[\s\S]*?id="controls-auto-pause"/,
      'Expected #controls-auto-pause checkbox in ControlsModal.astro',
    );
    assert.match(
      modalSource,
      /Pausar al cambiar de pestaña o ventana/,
      'Expected Spanish label for auto-pause toggle in ControlsModal.astro',
    );
  });

  it('guards F12 screenshot capture against non-null fullscreen stageEl and screenEl', () => {
    const source = readFileSync(indexAstroPath, 'utf8');

    assert.match(
      source,
      /const fullscreenEl = document\.fullscreenElement;\s*const isEmulatorFullscreen =\s*fullscreenEl != null && \(fullscreenEl === stageEl \|\| fullscreenEl === screenEl\);\s*if \(\s*e\.key === 'F12' &&\s*!e\.shiftKey &&\s*!restartDialog\?\.open &&\s*\(isEmulatorStageFocused\(e\.target\) \|\| isEmulatorFullscreen\)\s*\)/,
      'Expected F12 capture-phase guard to check non-null document.fullscreenElement against both stageEl and screenEl while preserving shift/dialog guards',
    );
  });

  it('removes backdrop-filter from .exit-fullscreen-btn while keeping readable opacity and dialog backdrop blur', () => {
    const source = readFileSync(indexAstroPath, 'utf8');

    const exitFullscreenBtnRule = source.match(/\.exit-fullscreen-btn\s*\{[^}]*\}/);
    assert.ok(exitFullscreenBtnRule, 'Expected .exit-fullscreen-btn CSS rule');
    assert.doesNotMatch(
      exitFullscreenBtnRule[0],
      /backdrop-filter/i,
      'Expected .exit-fullscreen-btn not to apply backdrop-filter blur over the WebGL canvas',
    );
    assert.match(
      exitFullscreenBtnRule[0],
      /background:\s*rgba\(5,\s*10,\s*7,\s*0\.88\);/,
      'Expected .exit-fullscreen-btn to use higher-opacity background rgba(5, 10, 7, 0.88)',
    );
    assert.match(
      source,
      /\.restart-dialog::backdrop\s*\{[^}]*backdrop-filter:\s*blur\(2px\);/s,
      'Expected .restart-dialog::backdrop blur to remain intact',
    );
  });

  it('routes #btn-pause synthetic events through syntheticEvents and preserves pauseReleaseTimer cancellation', () => {
    const source = readFileSync(indexAstroPath, 'utf8');

    const syntheticEventsIdx = source.indexOf('const syntheticEvents = new WeakSet<Event>();');
    const dispatchHelperIdx = source.indexOf('function dispatchEmulatorKey(');
    const btnPauseIdx = source.indexOf("btnPause?.addEventListener('click',");

    assert.ok(syntheticEventsIdx !== -1, 'Expected syntheticEvents declaration');
    assert.ok(dispatchHelperIdx !== -1, 'Expected dispatchEmulatorKey helper');
    assert.ok(btnPauseIdx !== -1, 'Expected btnPause click listener');
    assert.ok(
      syntheticEventsIdx < btnPauseIdx,
      'Expected syntheticEvents to be declared before btnPause click listener',
    );
    assert.ok(
      dispatchHelperIdx < btnPauseIdx,
      'Expected dispatchEmulatorKey to be declared before btnPause click listener',
    );

    const dispatchHelperBlock = source.match(
      /function dispatchEmulatorKey\([^)]*\)\s*\{[\s\S]*?syntheticEvents\.add\(event\);[\s\S]*?\.dispatchEvent\(event\);\s*\}/,
    );
    assert.ok(
      dispatchHelperBlock,
      'Expected dispatchEmulatorKey to register events in syntheticEvents before dispatch',
    );

    const btnPauseBlock = source.match(/btnPause\?\.addEventListener\('click',\s*\(\)\s*=>\s*\{[\s\S]*?\n\s*\}\);/);
    assert.ok(btnPauseBlock, 'Expected btnPause click handler block');
    assert.match(
      btnPauseBlock[0],
      /if \(pauseReleaseTimer !== undefined\)\s*\{\s*window\.clearTimeout\(pauseReleaseTimer\);\s*\}/,
      'Expected btnPause to cancel pending pauseReleaseTimer on rapid clicks',
    );
    assert.match(
      btnPauseBlock[0],
      /dispatchEmulatorKey\('keydown',\s*CPC_KEYS\.p\);/,
      'Expected btnPause to dispatch keydown CPC_KEYS.p via dispatchEmulatorKey',
    );
    assert.match(
      btnPauseBlock[0],
      /dispatchEmulatorKey\('keyup',\s*CPC_KEYS\.p\);/,
      'Expected btnPause to dispatch delayed keyup CPC_KEYS.p via dispatchEmulatorKey',
    );
  });

  it('registers a bubble-phase document keydown guard that stops propagation without preventing default on Tab', () => {
    const source = readFileSync(indexAstroPath, 'utf8');

    assert.match(
      source,
      /import\s*\{[\s\S]*?\bshouldBlockEmulatorKeydown\b[\s\S]*?\}\s*from\s*'\.\.\/utils\/cpcKeyboard';/,
      'Expected index.astro to import shouldBlockEmulatorKeydown from ../utils/cpcKeyboard',
    );

    const guardMatch = source.match(
      /document\.addEventListener\('keydown',\s*\(e:\s*KeyboardEvent\)\s*=>\s*\{([\s\S]*?)\n\s*\}\);/,
    );
    assert.ok(guardMatch, 'Expected bubble-phase document.addEventListener("keydown", ...) guard in index.astro');

    const guardBody = guardMatch[1];
    assert.match(
      guardBody,
      /if\s*\(\s*syntheticEvents\.has\(e\)\s*\)\s*return;/,
      'Expected bubble-phase document guard to skip syntheticEvents',
    );
    assert.match(
      guardBody,
      /shouldBlockEmulatorKeydown\(/,
      'Expected bubble-phase document guard to delegate to shouldBlockEmulatorKeydown',
    );
    assert.match(
      guardBody,
      /isEmulatorStageFocused\(e\.target\)/,
      'Expected bubble-phase document guard to reuse isEmulatorStageFocused(e.target)',
    );
    assert.match(
      guardBody,
      /e\.stopPropagation\(\);/,
      'Expected bubble-phase document guard to call e.stopPropagation()',
    );
    assert.doesNotMatch(
      guardBody,
      /preventDefault\s*\(/,
      'Expected bubble-phase document guard NOT to call preventDefault() so native Tab/Shift+Tab/F6 focus navigation works',
    );

    assert.match(
      source,
      /if\s*\(\s*e\.key\s*===\s*'Tab'\s*\)\s*return;/,
      'Expected window capture-phase keydown handler to return early on Tab without calling preventDefault()',
    );
  });

  it('binds #restart-confirm-dialog through bindPortalDialogController with modal auto-pause, inert sync, and input/cross-dialog guards', () => {
    const source = readFileSync(indexAstroPath, 'utf8');

    const restartControllerMatch = source.match(
      /const restartDialogController = bindPortalDialogController\(\{[\s\S]*?\n    \}\);/,
    );
    assert.ok(restartControllerMatch, 'Expected restartDialogController bound via bindPortalDialogController');
    const block = restartControllerMatch[0];

    assert.match(block, /dialog:\s*restartDialog,/);
    assert.match(block, /fallbackFocusEl:\s*restartBtn,/);
    assert.match(block, /initialFocusEl:\s*restartCancelBtn,/);
    assert.match(block, /isBlocked:\s*\(\)\s*=>\s*controlsDialog\.isOpen\(\)\s*\|\|\s*guideDialog\.isOpen\(\),/);
    assert.match(block, /releaseSyntheticKeys:\s*releaseAllSyntheticKeys,/);
    assert.match(block, /releaseVirtualGamepadKeys:\s*\(\)\s*=>\s*virtualGamepadController\?\.releaseAllKeys\(\),/);
    assert.match(block, /stopGamepadLoop,/);
    assert.match(block, /requestAutoPause:\s*\(\)\s*=>\s*requestAutoPause\('modal'\),/);
    assert.match(block, /onBeforeShow:\s*\(\)\s*=>\s*\{\s*syncScreenInertState\(\);\s*\}/);
    assert.match(
      block,
      /onClose:\s*\(\)\s*=>\s*\{\s*syncScreenInertState\(\);[\s\S]*?executeRestart\(\);\s*return\s*\{\s*skipRestore:\s*true\s*\};[\s\S]*?cancelRestart\(\);\s*return\s*\{\s*announceResume:\s*false\s*\};/,
    );
    assert.match(block, /isModalAutoPaused:\s*\(\)\s*=>\s*autoPausedByPortal === 'modal',/);
    assert.match(block, /resumeFromAutoPause,/);
    assert.match(block, /canPollGamepad,/);
    assert.match(block, /ensureGamepadLoop,/);

    // Confirm window.confirm fallback still guards keys, gamepad, and modal auto-pause
    assert.match(
      source,
      /releaseAllSyntheticKeys\(\);\s*virtualGamepadController\?\.releaseAllKeys\(\);\s*stopGamepadLoop\(\);\s*requestAutoPause\('modal'\);\s*const confirmed = window\.confirm\(/,
      'Expected window.confirm fallback to release keys, stop gamepad polling, and request modal auto-pause',
    );

    // Confirm cross-dialog, gamepad, and keyboard guards include restartDialogController.isOpen()
    assert.match(
      source,
      /isModalOpen:\s*controlsDialog\.isOpen\(\)\s*\|\|\s*guideDialog\.isOpen\(\)\s*\|\|\s*restartDialogController\.isOpen\(\),/,
      'Expected canPollGamepad to include restartDialogController.isOpen() in isModalOpen',
    );
    assert.match(
      source,
      /isBlocked:\s*\(\)\s*=>\s*guideDialog\.isOpen\(\)\s*\|\|\s*restartDialogController\.isOpen\(\),/,
      'Expected controlsDialog.isBlocked to include restartDialogController.isOpen()',
    );
    assert.match(
      source,
      /if\s*\(!guideDrawer\s*\|\|\s*isGuideDrawerOpen\s*\|\|\s*controlsDialog\.isOpen\(\)\s*\|\|\s*restartDialogController\.isOpen\(\)\)\s*return;/,
      'Expected openGuideDrawer to block when restartDialogController is open',
    );
    assert.match(
      source,
      /if\s*\(guideDialog\.isOpen\(\)\s*\|\|\s*controlsDialog\.isOpen\(\)\s*\|\|\s*restartDialogController\.isOpen\(\)\)\s*return;/,
      'Expected idle Enter keydown handler to guard on restartDialogController.isOpen()',
    );
    assert.match(
      source,
      /if\s*\(restartDialogController\.isOpen\(\)\)\s*\{\s*restartDialogController\.handleEscapeFallback\(e\);\s*return;\s*\}/,
      'Expected capture-phase keydown handler to guard on restartDialogController.isOpen() and delegate Escape fallback',
    );
    assert.match(
      source,
      /if\s*\(guideDialog\.isOpen\(\)\s*\|\|\s*restartDialogController\.isOpen\(\)\)\s*return;/,
      'Expected capture-phase keyup handler to guard on restartDialogController.isOpen()',
    );

    // Behavioral check: syncScreenInertState marks #cpc-screen inert while restart dialog is open and restores on close
    const syncInertMatch = source.match(/function syncScreenInertState\([\s\S]*?\n    \}/);
    assert.ok(syncInertMatch, 'Expected syncScreenInertState() in index.astro');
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
      let restartOpen = false;
      const restartDialogController = { isOpen: () => restartOpen };
      const restartDialog = { open: false };
      function setAttrIfChanged(el, name, value) {
        if (value === null || value === undefined) {
          if (el.hasAttribute(name)) el.removeAttribute(name);
          return;
        }
        const next = String(value);
        if (el.getAttribute(name) !== next) el.setAttribute(name, next);
      }
      ${syncInertMatch[0]}
      return {
        syncScreenInertState,
        screenEl,
        setRestartControllerOpen: (v) => { restartOpen = v; },
        setRestartNativeOpen: (v) => { restartDialog.open = v; },
      };
    `);

    const h = factory();
    h.syncScreenInertState();
    assert.equal(h.screenEl.inert, false);
    assert.equal(h.screenEl.getAttribute('aria-hidden'), null);

    h.setRestartControllerOpen(true);
    h.syncScreenInertState();
    assert.equal(h.screenEl.inert, true);
    assert.equal(h.screenEl.getAttribute('aria-hidden'), 'true');

    h.setRestartControllerOpen(false);
    h.syncScreenInertState();
    assert.equal(h.screenEl.inert, false);
    assert.equal(h.screenEl.getAttribute('aria-hidden'), null);

    h.setRestartNativeOpen(true);
    h.syncScreenInertState();
    assert.equal(h.screenEl.inert, true);
    assert.equal(h.screenEl.getAttribute('aria-hidden'), 'true');
  });
});
