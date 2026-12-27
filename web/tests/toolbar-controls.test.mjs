import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { describe, it } from 'node:test';

const indexAstroPath = new URL('../src/pages/index.astro', import.meta.url).pathname;

describe('emulator toolbar and fullscreen controls', () => {
  it('renders pause toolbar button, stateful fullscreen toggle, hint line, and P/ESC controls card', () => {
    const source = readFileSync(indexAstroPath, 'utf8');

    assert.match(source, /id="btn-pause"/, 'Expected #btn-pause button in toolbar');
    assert.match(source, /Pausar \/ Minimapa \(P\)/, 'Expected Spanish pause button label');
    assert.match(source, /id="btn-fullscreen"[^>]*aria-pressed="false"/, 'Expected #btn-fullscreen with initial aria-pressed="false"');
    assert.match(source, /Salir de Pantalla Completa/, 'Expected fullscreen exit label');
    assert.match(source, /document\.fullscreenElement/, 'Expected document.fullscreenElement check');
    assert.match(source, /document\.exitFullscreen/, 'Expected document.exitFullscreen() exit path');
    assert.match(source, /fullscreenchange/, 'Expected fullscreenchange listener');
    assert.match(source, /Atajo en pantalla completa:/, 'Expected fullscreen shortcut hint line');
    assert.match(source, /<kbd>F12<\/kbd>\s*para capturar pantalla/, 'Expected F12 shortcut hint in toolbar-hint');
    assert.match(source, /<kbd>P<\/kbd>\s*\/\s*<kbd(?:\s+data-control-display="pause")?>ESC<\/kbd>\s*—\s*Pausa &amp; minimapa/, 'Expected P / ESC in CONTROLES card');
    assert.match(source, /<kbd>F12<\/kbd>\s*—\s*Capturar pantalla \(PNG\)/, 'Expected F12 row in CONTROLES card');
  });

  it('renders screenshot toolbar button, status toast, WebGL buffer preservation, and F12 shortcut', () => {
    const source = readFileSync(indexAstroPath, 'utf8');

    assert.match(source, /id="btn-screenshot"/, 'Expected #btn-screenshot button in toolbar');
    assert.match(source, /Capturar pantalla \(F12\)/, 'Expected Spanish screenshot button label');
    assert.match(
      source,
      /id="screenshot-toast"[^>]*role="status"[^>]*aria-live="polite"/,
      'Expected #screenshot-toast live status banner',
    );
    assert.match(source, /withPreservedWebGLDrawingBuffer/, 'Expected WebGL buffer preservation in bootEmulator');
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
    assert.match(source, /<kbd data-control-display="mute">M<\/kbd>\s*para silenciar audio/, 'Expected M mute hint in .toolbar-hint');
  });
});
