import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { describe, it } from 'node:test';

const indexSourcePath = new URL('../src/pages/index.astro', import.meta.url).pathname;

describe('auto-pause overlay accessibility and contrast', () => {
  const source = readFileSync(indexSourcePath, 'utf8');

  it('sets role="dialog" without aria-modal="true" on .auto-pause-card', () => {
    const cardTagMatch = source.match(/<div\s+class="auto-pause-card"[\s\S]*?>/);
    assert.ok(cardTagMatch, 'Expected .auto-pause-card element in index.astro');
    const tag = cardTagMatch[0];

    assert.match(tag, /role="dialog"/);
    assert.doesNotMatch(tag, /aria-modal="true"/);
    assert.match(tag, /aria-labelledby="auto-pause-heading"/);
    assert.match(tag, /aria-describedby="auto-pause-subtitle"/);
  });

  it('styles .auto-pause-footer with var(--muted) for >= 4.5:1 contrast instead of #64748b', () => {
    const footerBlock = source.match(/\.auto-pause-footer\s*\{[^}]*\}/)?.[0] ?? '';
    assert.ok(footerBlock, 'Expected .auto-pause-footer CSS rule in index.astro');

    assert.match(footerBlock, /color:\s*var\(--muted\);/);
    assert.doesNotMatch(footerBlock, /#64748b/i);
  });

  it('keeps #cpc-screen inert and aria-hidden in sync across launch and auto-pause overlays', () => {
    const syncInertMatch = source.match(/function syncScreenInertState\([\s\S]*?\n    \}/);
    const setLaunchMatch = source.match(/function setLaunchOverlayVisible\([\s\S]*?\n    \}/);
    const showAutoPauseMatch = source.match(/function showAutoPauseOverlay\([\s\S]*?\n    \}/);
    const hideAutoPauseMatch = source.match(/function hideAutoPauseOverlay\([\s\S]*?\n    \}/);
    const clearAutoPauseMatch = source.match(/function clearAutoPauseState\([\s\S]*?\n    \}/);

    assert.ok(syncInertMatch, 'Expected syncScreenInertState() in index.astro');
    assert.ok(setLaunchMatch, 'Expected setLaunchOverlayVisible() in index.astro');
    assert.ok(showAutoPauseMatch, 'Expected showAutoPauseOverlay() in index.astro');
    assert.ok(hideAutoPauseMatch, 'Expected hideAutoPauseOverlay() in index.astro');
    assert.ok(clearAutoPauseMatch, 'Expected clearAutoPauseState() in index.astro');

    // All writes to autoPauseOverlayEl.hidden should go through show/hide helpers
    const directWrites = source.match(/autoPauseOverlayEl\.hidden\s*=/g) ?? [];
    assert.equal(
      directWrites.length,
      2,
      'Expected autoPauseOverlayEl.hidden to be assigned only inside showAutoPauseOverlay() and hideAutoPauseOverlay()',
    );

    const jsSnippet = [
      syncInertMatch[0],
      setLaunchMatch[0],
      showAutoPauseMatch[0],
      hideAutoPauseMatch[0],
      clearAutoPauseMatch[0],
    ]
      .join('\n')
      .replace(/:\s*boolean/g, '');

    const factory = new Function(`
      let autoPausedByPortal = 'none';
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
      return {
        setLaunchOverlayVisible,
        showAutoPauseOverlay,
        hideAutoPauseOverlay,
        clearAutoPauseState,
        screenEl,
        launchOverlayEl,
        autoPauseOverlayEl,
        setAutoPaused: (val) => { autoPausedByPortal = val; },
        getAutoPaused: () => autoPausedByPortal,
      };
    `);

    const h = factory();

    // 1. Showing auto-pause overlay marks #cpc-screen inert and aria-hidden
    h.showAutoPauseOverlay();
    assert.equal(h.autoPauseOverlayEl.hidden, false);
    assert.equal(h.screenEl.inert, true);
    assert.equal(h.screenEl.getAttribute('aria-hidden'), 'true');

    // 2. Hiding auto-pause overlay when launch overlay is hidden restores #cpc-screen interactivity
    h.hideAutoPauseOverlay();
    assert.equal(h.autoPauseOverlayEl.hidden, true);
    assert.equal(h.screenEl.inert, false);
    assert.equal(h.screenEl.getAttribute('aria-hidden'), null);

    // 3. Calling clearAutoPauseState() (e.g. from teardownEmulator) while #launch-overlay is visible keeps #cpc-screen inert
    h.setLaunchOverlayVisible(true);
    h.setAutoPaused('focus');
    h.showAutoPauseOverlay();
    h.clearAutoPauseState();
    assert.equal(h.getAutoPaused(), 'none');
    assert.equal(h.autoPauseOverlayEl.hidden, true);
    assert.equal(h.launchOverlayEl.hidden, false);
    assert.equal(h.screenEl.inert, true);
    assert.equal(h.screenEl.getAttribute('aria-hidden'), 'true');

    // 4. Hiding launch overlay while auto-pause overlay is visible keeps #cpc-screen inert
    h.showAutoPauseOverlay();
    h.setLaunchOverlayVisible(false);
    assert.equal(h.launchOverlayEl.hidden, true);
    assert.equal(h.autoPauseOverlayEl.hidden, false);
    assert.equal(h.screenEl.inert, true);
    assert.equal(h.screenEl.getAttribute('aria-hidden'), 'true');

    // 5. Hiding auto-pause overlay now clears inert and aria-hidden
    h.hideAutoPauseOverlay();
    assert.equal(h.screenEl.inert, false);
    assert.equal(h.screenEl.getAttribute('aria-hidden'), null);
  });

  it('scopes global auto-pause Enter handler so outside interactive controls and #btn-resume-auto-pause pass through', () => {
    const enterBlockMatch = source.match(
      /if\s*\(\s*!controlsDialog\.isOpen\(\)\s*&&\s*!restartDialog\?\.open\s*&&\s*autoPausedByPortal === 'focus'[\s\S]*?\n        \}/,
    );
    assert.ok(enterBlockMatch, 'Expected global auto-pause Enter handler block in index.astro');

    const jsSnippet = enterBlockMatch[0].replace(/\s+as HTMLElement \| null/g, '');

    const createHandlerHarness = () => {
      let resumeCalls = 0;
      const btnResumeAutoPause = {
        id: 'btn-resume-auto-pause',
        closest: (sel) => (sel.includes('button') ? btnResumeAutoPause : null),
      };

      const factory = new Function(
        'btnResumeAutoPause',
        'onResume',
        `
        let isModalOpen = false;
        const controlsDialog = { isOpen: () => isModalOpen };
        const restartDialog = { open: false };
        let autoPausedByPortal = 'focus';
        const autoPauseOverlayEl = { hidden: false };
        function resumeFromAutoPause(opts) {
          onResume(opts);
        }
        function handleKeydown(e) {
          ${jsSnippet}
          return 'fell-through';
        }
        return {
          handleKeydown,
          setModalOpen: (v) => { isModalOpen = v; },
          setRestartOpen: (v) => { restartDialog.open = v; },
          setOverlayHidden: (v) => { autoPauseOverlayEl.hidden = v; },
        };
        `,
      );

      const api = factory(btnResumeAutoPause, () => {
        resumeCalls += 1;
      });
      return {
        ...api,
        btnResumeAutoPause,
        getResumeCalls: () => resumeCalls,
      };
    };

    const makeEvent = (target, overrides = {}) => {
      let prevented = false;
      let stopped = false;
      return {
        key: 'Enter',
        ctrlKey: false,
        metaKey: false,
        altKey: false,
        repeat: false,
        target,
        preventDefault() {
          prevented = true;
        },
        stopImmediatePropagation() {
          stopped = true;
        },
        isPrevented: () => prevented,
        isStopped: () => stopped,
        ...overrides,
      };
    };

    // 1. Outside interactive button (#btn-controls): Enter must pass through without resuming
    const h1 = createHandlerHarness();
    const controlsBtn = {
      id: 'btn-controls',
      closest: (sel) => (sel.includes('button') ? controlsBtn : null),
    };
    const controlsEvent = makeEvent(controlsBtn);
    h1.handleKeydown(controlsEvent);
    assert.equal(h1.getResumeCalls(), 0);
    assert.equal(controlsEvent.isPrevented(), false);
    assert.equal(controlsEvent.isStopped(), false);

    // 2. Outside link, input, select, textarea, contenteditable: Enter must pass through
    for (const tag of ['a', 'input', 'select', 'textarea', '[contenteditable="true"]']) {
      const h = createHandlerHarness();
      const el = {
        closest: (sel) => (sel.includes(tag) ? el : null),
      };
      const ev = makeEvent(el);
      h.handleKeydown(ev);
      assert.equal(h.getResumeCalls(), 0, `Expected Enter on ${tag} not to trigger auto-pause resume`);
      assert.equal(ev.isPrevented(), false);
      assert.equal(ev.isStopped(), false);
    }

    // 3. #btn-resume-auto-pause: global keydown lets native button click trigger resume once (no duplicate call)
    const hResumeBtn = createHandlerHarness();
    const resumeBtnEvent = makeEvent(hResumeBtn.btnResumeAutoPause);
    hResumeBtn.handleKeydown(resumeBtnEvent);
    assert.equal(hResumeBtn.getResumeCalls(), 0);
    assert.equal(resumeBtnEvent.isPrevented(), false);
    assert.equal(resumeBtnEvent.isStopped(), false);

    // 4. Non-interactive target (e.g. document.body): Enter intercepts and calls resumeFromAutoPause once
    const hBody = createHandlerHarness();
    const bodyEl = { closest: () => null };
    const bodyEvent = makeEvent(bodyEl);
    hBody.handleKeydown(bodyEvent);
    assert.equal(hBody.getResumeCalls(), 1);
    assert.equal(bodyEvent.isPrevented(), true);
    assert.equal(bodyEvent.isStopped(), true);

    // 5. Repeat Enter on non-interactive target prevents default but does not call resumeFromAutoPause again
    const repeatEvent = makeEvent(bodyEl, { repeat: true });
    hBody.handleKeydown(repeatEvent);
    assert.equal(hBody.getResumeCalls(), 1);
    assert.equal(repeatEvent.isPrevented(), true);
    assert.equal(repeatEvent.isStopped(), true);
  });
});
