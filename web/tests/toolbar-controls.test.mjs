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
});
