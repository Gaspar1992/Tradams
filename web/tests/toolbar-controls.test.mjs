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
    assert.match(source, /<kbd>P<\/kbd>\s*\/\s*<kbd(?:\s+data-control-display="pause")?>ESC<\/kbd>\s*—\s*Pausa &amp; minimapa/, 'Expected P / ESC in CONTROLES card');
  });
});
