import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { describe, it } from 'node:test';

const controlsModalPath = new URL('../src/components/ControlsModal.astro', import.meta.url).pathname;
const indexAstroPath = new URL('../src/pages/index.astro', import.meta.url).pathname;

describe('ControlsModal native dialog and tablist keyboard accessibility', () => {
  it('renders #controls-modal-overlay as a native <dialog> with ::backdrop styling', () => {
    const modalSource = readFileSync(controlsModalPath, 'utf8');

    assert.match(
      modalSource,
      /<dialog\s+id="controls-modal-overlay"\s+class="controls-modal-dialog"\s+aria-labelledby="controls-modal-title"\s*>/,
      'Expected #controls-modal-overlay to be a native <dialog class="controls-modal-dialog">',
    );
    assert.doesNotMatch(
      modalSource,
      /<div[^>]*id="controls-modal-overlay"/,
      'Expected legacy <div id="controls-modal-overlay"> wrapper to be removed',
    );
    assert.doesNotMatch(
      modalSource,
      /role="dialog"/,
      'Expected redundant role="dialog" to be removed from native <dialog>',
    );
    assert.match(
      modalSource,
      /dialog\.controls-modal-dialog::backdrop\s*\{/,
      'Expected dialog.controls-modal-dialog::backdrop styling',
    );
  });

  it('initializes roving tabindex on tablist buttons and renders Personalizado as a non-interactive badge', () => {
    const modalSource = readFileSync(controlsModalPath, 'utf8');

    assert.match(
      modalSource,
      /<button[\s\S]*?id="tab-teclado"[\s\S]*?role="tab"[\s\S]*?aria-selected="true"[\s\S]*?tabindex="0"[\s\S]*?>/,
      'Expected #tab-teclado to initialize with aria-selected="true" and tabindex="0"',
    );
    assert.match(
      modalSource,
      /<button[\s\S]*?id="tab-mando"[\s\S]*?role="tab"[\s\S]*?aria-selected="false"[\s\S]*?tabindex="-1"[\s\S]*?>/,
      'Expected #tab-mando to initialize with aria-selected="false" and tabindex="-1"',
    );
    assert.match(
      modalSource,
      /<button[\s\S]*?id="tab-tactil"[\s\S]*?role="tab"[\s\S]*?aria-selected="false"[\s\S]*?tabindex="-1"[\s\S]*?>/,
      'Expected #tab-tactil to initialize with aria-selected="false" and tabindex="-1"',
    );
    assert.match(
      modalSource,
      /<div[\s\S]*?id="panel-tactil"[\s\S]*?role="tabpanel"[\s\S]*?aria-labelledby="tab-tactil"[\s\S]*?hidden[\s\S]*?>/,
      'Expected #panel-tactil to render as a hidden tabpanel labelled by #tab-tactil',
    );
    assert.match(
      modalSource,
      /<span[^>]*class="preset-badge"[^>]*data-preset="personalizado"[^>]*>/,
      'Expected Personalizado to render as a non-interactive <span class="preset-badge">',
    );
    assert.doesNotMatch(
      modalSource,
      /<button[^>]*data-preset="personalizado"/,
      'Expected Personalizado no-op <button> to be removed from the focus order',
    );
  });

  it('wires showModal(), close(), cancel guard, close handler, and removes manual Tab focus trap in index.astro', () => {
    const indexSource = readFileSync(indexAstroPath, 'utf8');

    assert.match(
      indexSource,
      /const modalOverlay = document\.getElementById\('controls-modal-overlay'\) as HTMLDialogElement \| null;/,
      'Expected modalOverlay to be typed as HTMLDialogElement | null',
    );
    assert.match(
      indexSource,
      /typeof modalOverlay\.showModal === 'function'[\s\S]*?modalOverlay\.showModal\(\)/,
      'Expected openControlsModal() to call modalOverlay.showModal() with feature detection',
    );
    assert.match(
      indexSource,
      /typeof modalOverlay\.close === 'function' && modalOverlay\.open[\s\S]*?modalOverlay\.close\(\)/,
      'Expected closeControlsModal() to call modalOverlay.close()',
    );
    assert.match(
      indexSource,
      /modalOverlay\?\.addEventListener\('cancel',\s*\(e\)\s*=>\s*\{[\s\S]*?capturingKbAction[\s\S]*?e\.preventDefault\(\)/,
      'Expected cancel listener on <dialog> to prevent closing during key capture',
    );
    assert.match(
      indexSource,
      /modalOverlay\?\.addEventListener\('close',\s*handleControlsModalClosed\)/,
      'Expected close listener on <dialog> to handle cleanup and focus restoration',
    );
    assert.doesNotMatch(
      indexSource,
      /function getModalFocusableElements\(/,
      'Expected manual getModalFocusableElements Tab-wrapping helper to be removed',
    );
  });

  it('updates roving tabindex in switchTab(), handles ArrowLeft/ArrowRight/Home/End on tablist, and toggles customPresetBadge', () => {
    const indexSource = readFileSync(indexAstroPath, 'utf8');

    assert.match(
      indexSource,
      /btn\.setAttribute\('tabindex',\s*isSelected \? '0' : '-1'\)/,
      'Expected switchTab() to maintain roving tabindex on tab buttons',
    );
    assert.match(
      indexSource,
      /inputTablist\?\.addEventListener\('keydown'[\s\S]*?'ArrowRight'[\s\S]*?'ArrowLeft'[\s\S]*?'Home'[\s\S]*?'End'/,
      'Expected tablist keydown handler to support ArrowRight, ArrowLeft, Home, and End',
    );
    assert.match(
      indexSource,
      /customPresetBadge\.classList\.toggle\('active',\s*isCustom\)/,
      'Expected renderModalState() to toggle active class on customPresetBadge',
    );
    assert.match(
      indexSource,
      /customPresetBadge\.setAttribute\('aria-current',\s*'true'\)/,
      'Expected renderModalState() to set aria-current="true" on customPresetBadge when custom preset is active',
    );
  });

  it('captures pendingAnnounceClose in handleControlsModalClosed without referencing out-of-scope announceClose', () => {
    const indexSource = readFileSync(indexAstroPath, 'utf8');
    const handlerMatch = indexSource.match(
      /function handleControlsModalClosed\(\)\s*\{[\s\S]*?\n    \}/,
    );
    assert.ok(handlerMatch, 'Expected handleControlsModalClosed() to exist in index.astro');
    const handlerBody = handlerMatch[0];

    assert.doesNotMatch(
      handlerBody,
      /\bannounceClose\b/,
      'Expected handleControlsModalClosed() not to reference out-of-scope announceClose',
    );
    assert.match(
      handlerBody,
      /const\s+shouldAnnounceSaved\s*=\s*pendingAnnounceClose;[\s\S]*?pendingAnnounceClose\s*=\s*false;/,
      'Expected handleControlsModalClosed() to capture pendingAnnounceClose before resetting it',
    );
    assert.match(
      handlerBody,
      /resumeFromAutoPause\(\{\s*focusCanvas:\s*true,\s*announceResume:\s*!shouldAnnounceSaved\s*\}\)/,
      'Expected handleControlsModalClosed() to pass !shouldAnnounceSaved as announceResume to resumeFromAutoPause()',
    );
  });

  it('wraps keyboard and gamepad bindings tables in ScrollRegion without clipping overflow', () => {
    const modalSource = readFileSync(controlsModalPath, 'utf8');

    assert.match(
      modalSource,
      /import ScrollRegion from '\.\/ScrollRegion\.astro';/,
      'Expected ControlsModal.astro to import ScrollRegion',
    );
    assert.match(
      modalSource,
      /id="panel-teclado"[\s\S]*?<ScrollRegion[\s\S]*?class="bindings-table-wrapper"[\s\S]*?i18nAria="modal\.tabKeyboard"[\s\S]*?<table class="bindings-table">/,
      'Expected #panel-teclado to wrap .bindings-table with ScrollRegion',
    );
    assert.match(
      modalSource,
      /id="panel-mando"[\s\S]*?<ScrollRegion[\s\S]*?class="bindings-table-wrapper"[\s\S]*?i18nAria="modal\.tabGamepad"[\s\S]*?<table class="bindings-table">/,
      'Expected #panel-mando to wrap .bindings-table with ScrollRegion',
    );
    assert.doesNotMatch(
      modalSource,
      /<div\s+class="bindings-table-wrapper">/,
      'Expected legacy <div class="bindings-table-wrapper"> elements to be replaced by ScrollRegion',
    );

    const wrapperRuleMatch = modalSource.match(
      /(?:\.bindings-panel\s+:global\(\.bindings-table-wrapper\)|\.bindings-table-wrapper)\s*\{[\s\S]*?\}/,
    );
    assert.ok(wrapperRuleMatch, 'Expected .bindings-table-wrapper CSS rule in ControlsModal.astro');
    assert.doesNotMatch(
      wrapperRuleMatch[0],
      /\boverflow:\s*hidden\s*;/,
      'Expected .bindings-table-wrapper not to clip horizontal content with overflow: hidden',
    );
    assert.match(
      wrapperRuleMatch[0],
      /overflow-x:\s*auto\s*;/,
      'Expected .bindings-table-wrapper to allow horizontal scrolling via overflow-x: auto',
    );
    assert.match(
      modalSource,
      /@media\s*\(max-width:\s*400px\)[\s\S]*?\.bindings-table\s+th,\s*[\s\S]*?\.bindings-table\s+td[\s\S]*?overflow-wrap:\s*break-word;[\s\S]*?\.keycap-btn[\s\S]*?min-width:\s*min\(96px,\s*100%\);/,
      'Expected narrow-viewport responsive rules for .bindings-table cells and .keycap-btn',
    );
  });
});
