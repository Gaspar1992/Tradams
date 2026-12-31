import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { describe, it } from 'node:test';

const controlsModalPath = new URL('../src/components/ControlsModal.astro', import.meta.url).pathname;
const controlsModalCssPath = new URL('../src/styles/controlsModal.css', import.meta.url).pathname;
const indexAstroPath = new URL('../src/pages/index.astro', import.meta.url).pathname;

describe('ControlsModal native dialog and tablist keyboard accessibility', () => {
  it('renders #controls-modal-overlay as a native <dialog> with ::backdrop styling', () => {
    const modalSource = readFileSync(controlsModalPath, 'utf8');
    const modalCssSource = readFileSync(controlsModalCssPath, 'utf8');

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
      /dialog\.controls-modal-dialog:not\(\[open\]\)\s*\{\s*display:\s*none;\s*\}/,
      'Expected closed-state dialog.controls-modal-dialog:not([open]) rule in ControlsModal.astro',
    );
    assert.match(
      modalCssSource,
      /dialog\.controls-modal-dialog::backdrop\s*\{/,
      'Expected dialog.controls-modal-dialog::backdrop styling in controlsModal.css',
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

  it('wires ControlsModal through bindPortalDialogController with cancel guard and removes manual Tab focus trap in index.astro', () => {
    const indexSource = readFileSync(indexAstroPath, 'utf8');

    assert.match(
      indexSource,
      /const modalOverlay = document\.getElementById\('controls-modal-overlay'\) as HTMLDialogElement \| null;/,
      'Expected modalOverlay to be typed as HTMLDialogElement | null',
    );
    assert.match(
      indexSource,
      /const controlsDialog = bindPortalDialogController\(\{[\s\S]*?dialog:\s*modalOverlay,[\s\S]*?releaseSyntheticKeys:\s*releaseAllSyntheticKeys,[\s\S]*?releaseVirtualGamepadKeys:\s*\(\)\s*=>\s*virtualGamepadController\?\.releaseAllKeys\(\),[\s\S]*?stopGamepadLoop,[\s\S]*?requestAutoPause:\s*\(\)\s*=>\s*requestAutoPause\('modal'\),/,
      'Expected controlsDialog to delegate lifecycle, input release, and modal auto-pause to bindPortalDialogController',
    );
    assert.match(
      indexSource,
      /shouldPreventCancel:\s*\(\)\s*=>\s*\{[\s\S]*?capturingKbAction\s*\|\|\s*suppressNextDialogCancel[\s\S]*?suppressNextDialogCancel\s*=\s*false;[\s\S]*?return true;/,
      'Expected controlsDialog cancel guard to prevent closing during key capture',
    );
    assert.match(
      indexSource,
      /controlsDialog\.handleEscapeFallback\(e\)/,
      'Expected capture-phase keydown handler to delegate non-showModal Escape fallback to controlsDialog',
    );
    assert.doesNotMatch(
      indexSource,
      /function getModalFocusableElements\(/,
      'Expected manual getModalFocusableElements Tab-wrapping helper to be removed',
    );
  });

  it('wires ControlsModal tablist through bindRovingTablistController and toggles customPresetBadge', () => {
    const indexSource = readFileSync(indexAstroPath, 'utf8');

    assert.match(
      indexSource,
      /bindRovingTablistController<'teclado' \| 'mando' \| 'tactil'>\(\{[\s\S]*?tablist:\s*inputTablist,[\s\S]*?tabs:\s*tabButtons,[\s\S]*?tabDatasetKey:\s*'tab',[\s\S]*?initialTab:\s*'teclado',[\s\S]*?onAfterSelect:\s*\(\)\s*=>\s*\{\s*renderModalState\(\);\s*\}/,
      'Expected ControlsModal tablist to delegate roving tabindex and keyboard navigation to bindRovingTablistController',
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

  it('captures pendingAnnounceClose in controlsDialog onClose without referencing out-of-scope announceClose', () => {
    const indexSource = readFileSync(indexAstroPath, 'utf8');
    const handlerMatch = indexSource.match(
      /const controlsDialog = bindPortalDialogController\(\{[\s\S]*?onClose:\s*\(\)\s*=>\s*\{([\s\S]*?)\n      \},/,
    );
    assert.ok(handlerMatch, 'Expected controlsDialog onClose hook to exist in index.astro');
    const handlerBody = handlerMatch[1];

    assert.doesNotMatch(
      handlerBody,
      /\bannounceClose\b/,
      'Expected controlsDialog onClose hook not to reference out-of-scope announceClose',
    );
    assert.match(
      handlerBody,
      /const\s+shouldAnnounceSaved\s*=\s*pendingAnnounceClose;[\s\S]*?pendingAnnounceClose\s*=\s*false;/,
      'Expected controlsDialog onClose hook to capture pendingAnnounceClose before resetting it',
    );
    assert.match(
      handlerBody,
      /return\s*\{\s*announceResume:\s*!shouldAnnounceSaved\s*\};/,
      'Expected controlsDialog onClose hook to return { announceResume: !shouldAnnounceSaved } for resumeFromAutoPause()',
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

    const modalCssSource = readFileSync(controlsModalCssPath, 'utf8');
    const wrapperRuleMatch = modalCssSource.match(
      /(?:\.bindings-panel\s+\.bindings-table-wrapper|\.bindings-table-wrapper)\s*\{[\s\S]*?\}/,
    );
    assert.ok(wrapperRuleMatch, 'Expected .bindings-table-wrapper CSS rule in controlsModal.css');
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
      modalCssSource,
      /@media\s*\(max-width:\s*400px\)[\s\S]*?\.bindings-table\s+th,\s*[\s\S]*?\.bindings-table\s+td[\s\S]*?overflow-wrap:\s*break-word;[\s\S]*?\.keycap-btn[\s\S]*?min-width:\s*min\(96px,\s*100%\);/,
      'Expected narrow-viewport responsive rules for .bindings-table cells and .keycap-btn in controlsModal.css',
    );
  });
});
