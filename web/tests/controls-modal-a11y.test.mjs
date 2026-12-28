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

  it('captures pendingAnnounceClose in handleControlsModalClosed() without referencing undeclared announceClose', () => {
    const indexSource = readFileSync(indexAstroPath, 'utf8');
    const handlerMatch = indexSource.match(
      /function handleControlsModalClosed\(\)\s*\{[\s\S]*?\n    \}\n\n    function openControlsModal\(\)/,
    );
    assert.ok(handlerMatch, 'Expected handleControlsModalClosed() definition in index.astro');
    const handlerSource = handlerMatch[0].replace(/\n\n    function openControlsModal\(\)$/, '');

    assert.doesNotMatch(
      handlerSource,
      /\bannounceClose\b/,
      'Expected handleControlsModalClosed() not to reference out-of-scope announceClose',
    );
    assert.match(
      handlerSource,
      /const\s+(\w+)\s*=\s*pendingAnnounceClose;[\s\S]*?pendingAnnounceClose\s*=\s*false;[\s\S]*?resumeFromAutoPause\(\{\s*focusCanvas:\s*true,\s*announceResume:\s*!\1\s*\}\)/,
      'Expected handleControlsModalClosed() to capture pendingAnnounceClose in a local boolean and pass !localBoolean to resumeFromAutoPause()',
    );

    const runHandler = (initialPendingAnnounceClose) => {
      const announcements = [];
      const resumeCalls = [];
      const harness = new Function(
        'state',
        'callbacks',
        `'use strict';
        let {
          isModalOpen,
          suppressNextDialogCancel,
          capturingKbAction,
          capturingGpAction,
          pendingAnnounceClose,
          autoPausedByPortal,
          lastFocusedBeforeModal,
          controlsBtn,
        } = state;
        const {
          setFeedback,
          announce,
          tr,
          resumeFromAutoPause,
          canPollGamepad,
          ensureGamepadLoop,
          stopGamepadLoop,
        } = callbacks;
        ${handlerSource}
        handleControlsModalClosed();
        return { isModalOpen, pendingAnnounceClose };`,
      );

      const finalState = harness(
        {
          isModalOpen: true,
          suppressNextDialogCancel: true,
          capturingKbAction: 'left',
          capturingGpAction: 'fire',
          pendingAnnounceClose: initialPendingAnnounceClose,
          autoPausedByPortal: 'modal',
          lastFocusedBeforeModal: null,
          controlsBtn: { focus() {} },
        },
        {
          setFeedback() {},
          announce(msg) {
            announcements.push(msg);
          },
          tr(key) {
            return key;
          },
          resumeFromAutoPause(opts) {
            resumeCalls.push(opts);
          },
          canPollGamepad() {
            return false;
          },
          ensureGamepadLoop() {},
          stopGamepadLoop() {},
        },
      );

      return { finalState, announcements, resumeCalls };
    };

    const saveResult = runHandler(true);
    assert.equal(saveResult.finalState.isModalOpen, false);
    assert.equal(saveResult.finalState.pendingAnnounceClose, false);
    assert.deepEqual(saveResult.announcements, ['modal.savedAnnounce']);
    assert.deepEqual(saveResult.resumeCalls, [{ focusCanvas: true, announceResume: false }]);

    const cancelResult = runHandler(false);
    assert.equal(cancelResult.finalState.isModalOpen, false);
    assert.equal(cancelResult.finalState.pendingAnnounceClose, false);
    assert.deepEqual(cancelResult.announcements, []);
    assert.deepEqual(cancelResult.resumeCalls, [{ focusCanvas: true, announceResume: true }]);
  });
});
