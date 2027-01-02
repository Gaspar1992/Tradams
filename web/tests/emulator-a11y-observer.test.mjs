import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { stripTypeScriptTypes } from 'node:module';
import { describe, it } from 'node:test';
import vm from 'node:vm';

const indexAstroPath = new URL('../src/pages/index.astro', import.meta.url).pathname;
const indexSource = readFileSync(indexAstroPath, 'utf8');

class MockClassList {
  #classes;
  #onMutate;

  constructor(initial = [], onMutate = null) {
    this.#classes = new Set(initial);
    this.#onMutate = onMutate;
  }

  contains(token) {
    return this.#classes.has(token);
  }

  add(...tokens) {
    let changed = false;
    for (const token of tokens) {
      if (!this.#classes.has(token)) {
        this.#classes.add(token);
        changed = true;
      }
    }
    if (changed && this.#onMutate) this.#onMutate();
  }

  remove(...tokens) {
    let changed = false;
    for (const token of tokens) {
      if (this.#classes.delete(token)) {
        changed = true;
      }
    }
    if (changed && this.#onMutate) this.#onMutate();
  }

  get value() {
    return Array.from(this.#classes).join(' ');
  }
}

function createMockElement(tagName, options = {}, onQuery = null) {
  const tag = tagName.toLowerCase();
  const attrs = new Map();
  const listeners = new Map();
  const children = [];
  const dataset = {};
  let parentElement = null;
  let textContent = options.textContent ?? '';
  let focused = false;

  const el = {
    nodeType: 1,
    tagName: tag.toUpperCase(),
    type: '',
    lang: '',
    inert: false,
    dataset,
    children,
    get parentElement() {
      return parentElement;
    },
    set parentElement(val) {
      parentElement = val;
    },
    get textContent() {
      return textContent;
    },
    set textContent(val) {
      textContent = String(val);
    },
    get className() {
      return el.classList.value;
    },
    set className(val) {
      const tokens = String(val)
        .split(/\s+/)
        .filter(Boolean);
      el.classList = new MockClassList(tokens, options.onClassMutate ?? null);
    },
    classList: new MockClassList(options.classes ?? [], options.onClassMutate ?? null),
    getAttribute(name) {
      if (name === 'data-a11y-about-close' && dataset.a11yAboutClose !== undefined) {
        return String(dataset.a11yAboutClose);
      }
      if (name === 'data-a11y-kind' && dataset.a11yKind !== undefined) {
        return String(dataset.a11yKind);
      }
      return attrs.has(name) ? attrs.get(name) : null;
    },
    setAttribute(name, value) {
      attrs.set(name, String(value));
      if (name === 'data-a11y-about-close') dataset.a11yAboutClose = String(value);
      if (name === 'data-a11y-kind') dataset.a11yKind = String(value);
    },
    hasAttribute(name) {
      if (name === 'data-a11y-about-close' && dataset.a11yAboutClose !== undefined) return true;
      if (name === 'data-a11y-kind' && dataset.a11yKind !== undefined) return true;
      return attrs.has(name);
    },
    removeAttribute(name) {
      attrs.delete(name);
      if (name === 'data-a11y-about-close') delete dataset.a11yAboutClose;
      if (name === 'data-a11y-kind') delete dataset.a11yKind;
    },
    appendChild(child) {
      child.parentElement = el;
      children.push(child);
      if (options.onChildMutate) {
        options.onChildMutate(el, [child]);
      }
      return child;
    },
    contains(target) {
      if (target === el) return true;
      return children.some((c) => c.contains(target));
    },
    addEventListener(type, fn) {
      if (!listeners.has(type)) listeners.set(type, []);
      listeners.get(type).push(fn);
    },
    click() {
      const fns = listeners.get('click') ?? [];
      for (const fn of fns) {
        fn({
          preventDefault() {},
          stopPropagation() {},
        });
      }
    },
    dispatchKeydown(init = {}) {
      const event = {
        key: init.key ?? '',
        ctrlKey: Boolean(init.ctrlKey),
        metaKey: Boolean(init.metaKey),
        altKey: Boolean(init.altKey),
        shiftKey: Boolean(init.shiftKey),
        repeat: Boolean(init.repeat),
        defaultPrevented: false,
        propagationStopped: false,
        preventDefault() {
          this.defaultPrevented = true;
        },
        stopPropagation() {
          this.propagationStopped = true;
        },
      };
      const fns = listeners.get('keydown') ?? [];
      for (const fn of fns) {
        fn(event);
      }
      return event;
    },
    focus() {
      focused = true;
    },
    get wasFocused() {
      return focused;
    },
    querySelector(selector) {
      if (onQuery) onQuery(selector, el);
      return el.querySelectorAll(selector)[0] ?? null;
    },
    querySelectorAll(selector) {
      if (onQuery) onQuery(selector, el);
      const parts = selector
        .split(',')
        .map((s) => s.trim())
        .filter(Boolean);
      const results = [];
      const seen = new Set();

      const addIfNew = (node) => {
        if (!seen.has(node)) {
          seen.add(node);
          results.push(node);
        }
      };

      const walk = (node, visitor) => {
        for (const child of node.children) {
          visitor(child);
          walk(child, visitor);
        }
      };

      for (const part of parts) {
        if (part === ':scope > a') {
          for (const child of children) {
            if (child.tagName === 'A') addIfNew(child);
          }
        } else if (part === 'svg path') {
          walk(el, (node) => {
            if (node.tagName === 'PATH' && node.parentElement?.tagName === 'SVG') {
              addIfNew(node);
            }
          });
        } else if (part === '.rvmLeft a') {
          walk(el, (node) => {
            if (node.tagName === 'A' && node.parentElement?.classList.contains('rvmLeft')) {
              addIfNew(node);
            }
          });
        } else if (part === '.rvmRight a') {
          walk(el, (node) => {
            if (node.tagName === 'A' && node.parentElement?.classList.contains('rvmRight')) {
              addIfNew(node);
            }
          });
        } else if (part === 'a:not([href])') {
          walk(el, (node) => {
            if (node.tagName === 'A' && !node.hasAttribute('href')) {
              addIfNew(node);
            }
          });
        } else if (part === 'img:not([alt])') {
          walk(el, (node) => {
            if (node.tagName === 'IMG' && !node.hasAttribute('alt')) {
              addIfNew(node);
            }
          });
        } else if (part === 'input[type="range"]') {
          walk(el, (node) => {
            if (node.tagName === 'INPUT' && node.getAttribute('type') === 'range') {
              addIfNew(node);
            }
          });
        } else if (part.startsWith('[data-a11y-kind="') && part.endsWith('"]')) {
          const kind = part.slice('[data-a11y-kind="'.length, -2);
          walk(el, (node) => {
            if (node.dataset.a11yKind === kind) addIfNew(node);
          });
        } else if (part === '[data-a11y-about-close]') {
          walk(el, (node) => {
            if (node.dataset.a11yAboutClose !== undefined || node.hasAttribute('data-a11y-about-close')) {
              addIfNew(node);
            }
          });
        } else if (part.startsWith('.')) {
          const cls = part.slice(1);
          walk(el, (node) => {
            if (node.classList.contains(cls)) addIfNew(node);
          });
        } else {
          const upper = part.toUpperCase();
          walk(el, (node) => {
            if (node.tagName === upper) addIfNew(node);
          });
        }
      }

      return results;
    },
  };

  if (options.attrs) {
    for (const [k, v] of Object.entries(options.attrs)) {
      el.setAttribute(k, v);
    }
  }

  return el;
}

function extractA11ySection(source) {
  const startMarker = '    function setAttrIfChanged(';
  const endMarker = '    if (screenEl) {\n      screenEl.addEventListener(\'pointerdown\', markSessionActive);';
  const start = source.indexOf(startMarker);
  const end = source.indexOf(endMarker);
  assert.ok(start !== -1 && end !== -1 && end > start, 'Expected emulator a11y section in index.astro');
  return source.slice(start, end);
}

function createHarness() {
  const queries = [];
  const announcements = [];
  const pendingFrames = new Map();
  let nextFrameId = 1;
  let cancelledFrames = [];
  const pendingTimeouts = [];
  let pendingObserverRecords = [];
  let observerInstance = null;

  const onQuery = (selector, target) => {
    queries.push({ selector, targetTag: target.tagName });
  };

  const screenEl = createMockElement('div', { attrs: { id: 'cpc-screen' } }, onQuery);
  const fullscreenBtn = createMockElement('button', { attrs: { id: 'btn-fullscreen', 'aria-pressed': 'false' } }, onQuery);

  class MockMutationObserver {
    constructor(callback) {
      this.callback = callback;
      this.observeCalls = [];
      this.disconnectCalls = 0;
      this.takeRecordsCalls = 0;
      this.isObserving = false;
      observerInstance = this;
    }

    observe(target, options) {
      this.isObserving = true;
      this.observeCalls.push({ target, options });
    }

    disconnect() {
      this.isObserving = false;
      this.disconnectCalls += 1;
      pendingObserverRecords = [];
    }

    takeRecords() {
      this.takeRecordsCalls += 1;
      const records = pendingObserverRecords;
      pendingObserverRecords = [];
      return records;
    }

    emit(records) {
      if (!this.isObserving) return;
      this.callback(records, this);
    }
  }

  const documentMock = {
    fullscreenElement: null,
    activeElement: null,
    createElement(tag) {
      return createMockElement(tag, {}, onQuery);
    },
  };

  const windowMock = {
    requestAnimationFrame(cb) {
      const id = nextFrameId++;
      pendingFrames.set(id, cb);
      return id;
    },
    cancelAnimationFrame(id) {
      cancelledFrames.push(id);
      pendingFrames.delete(id);
    },
  };

  let patchCallCount = 0;
  let focusCalls = 0;

  const tsSnippet = extractA11ySection(indexSource);
  const jsSnippet = stripTypeScriptTypes(tsSnippet, { mode: 'strip' });

  const wrapped = `
    let lastFullscreenState = false;
    let pendingCanvasFocus = false;
    let syncingInternalMute = false;
    let isProgrammaticPauseToggle = false;
    let activeSession = null;
    let displayPreferenceAppliedForSession = false;
    let isSyncingCrt = false;
    let displayConfig = { crtEnabled: true };
    const exitFullscreenBtn = null;
    function saveDisplayConfig() {}
    function syncCrtUi() {}
    function clearAutoPauseState() {}
    function resumeEmulatorAudio() {}
    function cancelTierRestore() {}
    function syncTierProgressionUi() {}
    function applyDisplayPreferenceToEmulator() { return false; }
    const __esStrings = {
      'emu.ctrlPause': 'Pausar emulador',
      'emu.ctrlMute': 'Silenciar audio',
      'emu.ctrlCrt': 'Alternar filtro CRT',
      'emu.ctrlAbout': 'Acerca de RVMPlayer',
      'emu.ctrlFullscreen': 'Pantalla completa',
      'emu.ctrlUnknown': 'Control del emulador',
      'emu.volumeAria': 'Volumen del emulador',
      'emu.logoActivated': 'Emulador activado.',
      'emu.pausedAnnounce': 'Emulador en pausa.',
      'emu.resumedAnnounce': 'Emulador reanudado.',
      'emu.mutedAnnounce': 'Audio silenciado.',
      'emu.unmutedAnnounce': 'Audio activado.',
      'emu.crtOnAnnounce': 'Modo CRT activado.',
      'emu.crtOffAnnounce': 'Modo Píxel Nítido activado.',
      'emu.fullscreenOnAnnounce': 'Pantalla completa activada.',
      'emu.fullscreenOffAnnounce': 'Pantalla completa desactivada.',
      'emu.aboutCloseAria': 'Cerrar Acerca de RVMPlayer',
      'emu.aboutOpenAnnounce': 'Diálogo Acerca de RVMPlayer abierto.',
      'emu.aboutCloseAnnounce': 'Diálogo Acerca de RVMPlayer cerrado.',
    };
    let currentLocale = 'es';
    function tr(key) { return __esStrings[key] ?? key; }
    function announce(msg) { __announcements.push(msg); }
    function buildEmulatorLaunchLabel(text) { return text ? \`\${text} — Iniciar\` : 'Iniciar'; }
    function focusEmulatorCanvas() {
      __onFocus();
      const canvas = screenEl?.querySelector('canvas');
      if (!canvas) return false;
      canvas.focus();
      return true;
    }
    ${jsSnippet}
    const __origPatch = patchEmulatorA11y;
    patchEmulatorA11y = function patched(root) {
      __onPatch();
      return __origPatch(root);
    };
    ({
      identifyEmulatorControl,
      patchEmulatorControlLink,
      patchEmulatorA11y,
      syncAboutDialog,
      syncFullscreenState,
      isSelfInjectedAboutCloseNode,
      shouldPatchFromMutations,
      scheduleEmulatorA11yPatch,
      cancelScheduledEmulatorA11yPatch,
      startObservingScreen,
      stopObservingScreen,
      observer,
      setPendingCanvasFocus: (v) => { pendingCanvasFocus = v; },
      getPendingCanvasFocus: () => pendingCanvasFocus,
    });
  `;

  const exports = vm.runInNewContext(wrapped, {
    screenEl,
    fullscreenBtn,
    document: documentMock,
    window: windowMock,
    MutationObserver: MockMutationObserver,
    setTimeout(fn) {
      pendingTimeouts.push(fn);
      return pendingTimeouts.length;
    },
    __announcements: announcements,
    __onPatch: () => {
      patchCallCount += 1;
    },
    __onFocus: () => {
      focusCalls += 1;
    },
  });

  function createControlLink(parent, pathD) {
    const link = createMockElement('a', {}, onQuery);
    const svg = createMockElement('svg', {}, onQuery);
    const path = createMockElement('path', { attrs: { d: pathD } }, onQuery);
    svg.appendChild(path);
    link.appendChild(svg);
    parent.appendChild(link);
    return { link, path };
  }

  function mountMockPlayer({ unknownPaths = false } = {}) {
    const canvas = createMockElement('canvas', {}, onQuery);
    const logo = createMockElement('div', { classes: ['rvmLogo'] }, onQuery);
    logo.appendChild(createMockElement('p', { textContent: 'Click to start' }, onQuery));
    const controls = createMockElement('div', { classes: ['rvmControls'] }, onQuery);
    const left = createMockElement('div', { classes: ['rvmLeft'] }, onQuery);
    const right = createMockElement('div', { classes: ['rvmRight'] }, onQuery);

    const pause = createControlLink(left, unknownPaths ? 'M0,0' : 'M14,19H18V5H14V19Z');
    const mute = createControlLink(left, unknownPaths ? 'M0,0' : 'M14,3.23V5.29C16.89,6.15');
    const crt = createControlLink(right, unknownPaths ? 'M0,0' : 'M21,16H3V4H21V16Z');
    const about = createControlLink(right, unknownPaths ? 'M0,0' : 'M5 3H19C20.1 3');
    const fullscreen = createControlLink(right, unknownPaths ? 'M0,0' : 'M5,5H10V7H7V10H5V5Z');

    const volume = createMockElement('input', { attrs: { type: 'range' } }, onQuery);
    left.appendChild(volume);
    controls.appendChild(left);
    controls.appendChild(right);

    const aboutBg = createMockElement('div', { classes: ['rvmAboutBackground'] }, onQuery);
    const aboutDialog = createMockElement('div', {
      classes: ['rvmAbout'],
      onChildMutate: (target, addedNodes) => {
        if (observerInstance?.isObserving) {
          pendingObserverRecords.push({ type: 'childList', target, addedNodes });
        }
      },
    }, onQuery);
    aboutBg.appendChild(aboutDialog);

    screenEl.appendChild(canvas);
    screenEl.appendChild(logo);
    screenEl.appendChild(controls);
    screenEl.appendChild(aboutBg);

    return { canvas, logo, controls, left, right, pause, mute, crt, about, fullscreen, aboutBg, aboutDialog };
  }

  function flushFrames() {
    const entries = Array.from(pendingFrames.entries());
    pendingFrames.clear();
    for (const [, cb] of entries) {
      cb();
    }
  }

  function flushTimeouts() {
    const fns = pendingTimeouts.splice(0, pendingTimeouts.length);
    for (const fn of fns) fn();
  }

  return {
    ...exports,
    screenEl,
    fullscreenBtn,
    documentMock,
    queries,
    announcements,
    pendingFrames,
    cancelledFrames,
    get patchCallCount() {
      return patchCallCount;
    },
    resetCounters() {
      patchCallCount = 0;
      queries.length = 0;
      announcements.length = 0;
      cancelledFrames.length = 0;
      focusCalls = 0;
    },
    get focusCalls() {
      return focusCalls;
    },
    get pendingObserverRecords() {
      return pendingObserverRecords;
    },
    mountMockPlayer,
    flushFrames,
    flushTimeouts,
    createMockElement: (tag, opts) => createMockElement(tag, opts, onQuery),
  };
}

describe('emulator accessibility MutationObserver optimization', () => {
  it('filters irrelevant class and childList mutations while allowing relevant ones', () => {
    const h = createHarness();
    const controls = h.createMockElement('div', { classes: ['rvmControls'] });
    const aboutBg = h.createMockElement('div', { classes: ['rvmAboutBackground'] });
    const closeBtn = h.createMockElement('button', { attrs: { 'data-a11y-about-close': '1' } });
    const canvas = h.createMockElement('canvas');

    // Ignore class changes on non-.rvmAboutBackground elements (e.g., hover classes)
    assert.equal(
      h.shouldPatchFromMutations([{ type: 'attributes', target: controls }]),
      false,
    );

    // Allow class changes on .rvmAboutBackground
    assert.equal(
      h.shouldPatchFromMutations([{ type: 'attributes', target: aboutBg }]),
      true,
    );

    // Ignore childList mutations with empty addedNodes (node removals)
    assert.equal(
      h.shouldPatchFromMutations([{ type: 'childList', target: controls, addedNodes: [] }]),
      false,
    );

    // Ignore childList mutations containing only the self-injected close button
    assert.equal(
      h.shouldPatchFromMutations([{ type: 'childList', target: aboutBg, addedNodes: [closeBtn] }]),
      false,
    );

    // Allow childList mutations with real added nodes
    assert.equal(
      h.shouldPatchFromMutations([{ type: 'childList', target: h.screenEl, addedNodes: [closeBtn, canvas] }]),
      true,
    );
  });

  it('coalesces multiple qualifying mutations in a single animation frame into one scan', () => {
    const h = createHarness();
    const { canvas, controls, aboutBg } = h.mountMockPlayer();
    h.startObservingScreen();
    h.resetCounters();

    // Burst of 5 mutations in the same frame: 2 ignored hover classes + 3 qualifying mutations
    h.observer.emit([{ type: 'attributes', target: controls }]);
    h.observer.emit([{ type: 'childList', target: h.screenEl, addedNodes: [canvas] }]);
    h.observer.emit([{ type: 'attributes', target: controls }]);
    h.observer.emit([{ type: 'attributes', target: aboutBg }]);
    h.scheduleEmulatorA11yPatch();

    // Before frame flush: 0 scans, only 1 rAF queued
    assert.equal(h.patchCallCount, 0);
    assert.equal(h.pendingFrames.size, 1);

    h.flushFrames();
    assert.equal(h.patchCallCount, 1);
    assert.equal(h.pendingFrames.size, 0);

    // Next frame can schedule a new scan
    h.observer.emit([{ type: 'attributes', target: aboutBg }]);
    assert.equal(h.pendingFrames.size, 1);
    h.flushFrames();
    assert.equal(h.patchCallCount, 2);
  });

  it('defers :scope > a sibling queries in identifyEmulatorControl unless SVG path matching falls back', () => {
    const h = createHarness();
    const { pause, mute, crt, about, fullscreen } = h.mountMockPlayer({ unknownPaths: false });
    h.resetCounters();

    assert.equal(h.identifyEmulatorControl(pause.link).kind, 'pause');
    assert.equal(h.identifyEmulatorControl(mute.link).kind, 'mute');
    assert.equal(h.identifyEmulatorControl(crt.link).kind, 'crt');
    assert.equal(h.identifyEmulatorControl(about.link).kind, 'about');
    assert.equal(h.identifyEmulatorControl(fullscreen.link).kind, 'fullscreen');

    const siblingQueriesWhenMatched = h.queries.filter((q) => q.selector === ':scope > a');
    assert.equal(siblingQueriesWhenMatched.length, 0, 'Expected zero :scope > a queries when SVG paths match');

    // Now test position-based fallback when SVG paths change
    const hFallback = createHarness();
    const fb = hFallback.mountMockPlayer({ unknownPaths: true });
    hFallback.resetCounters();

    assert.deepEqual({ ...hFallback.identifyEmulatorControl(fb.pause.link) }, {
      kind: 'pause',
      label: 'Pausar emulador',
      toggle: true,
      pressed: 'false',
    });
    assert.deepEqual({ ...hFallback.identifyEmulatorControl(fb.mute.link) }, {
      kind: 'mute',
      label: 'Silenciar audio',
      toggle: true,
      pressed: 'false',
    });
    assert.deepEqual({ ...hFallback.identifyEmulatorControl(fb.crt.link) }, {
      kind: 'crt',
      label: 'Alternar filtro CRT',
      toggle: true,
      pressed: 'false',
    });
    assert.deepEqual({ ...hFallback.identifyEmulatorControl(fb.about.link) }, {
      kind: 'about',
      label: 'Acerca de RVMPlayer',
      toggle: false,
      pressed: null,
      haspopup: 'dialog',
    });
    assert.deepEqual({ ...hFallback.identifyEmulatorControl(fb.fullscreen.link) }, {
      kind: 'fullscreen',
      label: 'Pantalla completa',
      toggle: true,
      pressed: 'false',
    });

    const siblingQueriesOnFallback = hFallback.queries.filter((q) => q.selector === ':scope > a');
    assert.equal(siblingQueriesOnFallback.length, 5, 'Expected :scope > a fallback queries for all 5 unknown-path controls');
  });

  it('drains observer records after syncAboutDialog appends closeBtn and avoids full scans on mute/CRT/fullscreen', () => {
    const h = createHarness();
    const { mute, crt, fullscreen, aboutDialog } = h.mountMockPlayer();
    h.startObservingScreen();

    // Initial coalesced patch mounts closeBtn and binds click handlers
    h.scheduleEmulatorA11yPatch();
    h.flushFrames();

    assert.equal(h.patchCallCount, 1);
    assert.ok(aboutDialog.querySelector('[data-a11y-about-close]'), 'Expected closeBtn to be appended');
    assert.equal(h.observer.takeRecordsCalls, 1, 'Expected observer.takeRecords() after appending closeBtn');
    assert.equal(h.pendingObserverRecords.length, 0, 'Expected pending observer records to be drained');
    assert.equal(h.pendingFrames.size, 0, 'Expected no re-entrant rAF scan scheduled');

    h.resetCounters();

    // Simulate mute click: RVMPlayer updates mute SVG path to muted icon
    mute.path.setAttribute('d', 'M12,4L9.91,6.09');
    mute.link.click();
    h.flushTimeouts();
    assert.equal(h.patchCallCount, 0, 'Mute click must not trigger full patchEmulatorA11y scan');
    assert.equal(mute.link.getAttribute('aria-pressed'), 'true');
    assert.deepEqual(h.announcements, ['Audio silenciado.']);

    h.resetCounters();

    // Simulate CRT click: RVMPlayer updates CRT SVG path to disabled icon
    crt.path.setAttribute('d', 'M8.16,3L6.75,4.41');
    crt.link.click();
    h.flushTimeouts();
    assert.equal(h.patchCallCount, 0, 'CRT click must not trigger full patchEmulatorA11y scan');
    assert.equal(crt.link.getAttribute('aria-pressed'), 'false');
    assert.deepEqual(h.announcements, ['Modo Píxel Nítido activado.']);

    h.resetCounters();

    // Simulate fullscreen change: only updates fullscreen button and emulator fullscreen link
    h.documentMock.fullscreenElement = h.screenEl;
    h.syncFullscreenState({ announceChange: true, syncA11y: true });
    assert.equal(h.patchCallCount, 0, 'syncFullscreenState must not trigger full patchEmulatorA11y scan');
    assert.equal(h.fullscreenBtn.getAttribute('aria-pressed'), 'true');
    assert.equal(fullscreen.link.getAttribute('aria-pressed'), 'true');
    assert.deepEqual(h.announcements, ['Pantalla completa activada.']);
  });

  it('manages observer lifecycle cleanly across start, stop/teardown, and restart', () => {
    const h = createHarness();
    h.mountMockPlayer();

    // Observer is not active before startObservingScreen
    assert.equal(h.observer.isObserving, false);
    assert.equal(h.observer.observeCalls.length, 0);

    // Starting twice without stop does not duplicate registrations
    h.startObservingScreen();
    h.startObservingScreen();
    assert.equal(h.observer.isObserving, true);
    assert.equal(h.observer.observeCalls.length, 1);

    // Pending animation frame is cancelled and observer disconnected on stop
    h.scheduleEmulatorA11yPatch();
    assert.equal(h.pendingFrames.size, 1);
    h.stopObservingScreen();
    assert.equal(h.observer.isObserving, false);
    assert.equal(h.observer.disconnectCalls, 1);
    assert.equal(h.pendingFrames.size, 0);
    assert.equal(h.cancelledFrames.length, 1);

    // Re-attaching after teardown (e.g., retry after runtime error or restart) works cleanly
    h.startObservingScreen();
    assert.equal(h.observer.isObserving, true);
    assert.equal(h.observer.observeCalls.length, 2);
  });

  it('wires teardownEmulator, bootEmulator, and pagehide lifecycle hooks in index.astro', () => {
    assert.match(
      indexSource,
      /function teardownEmulator\(\)\s*\{[\s\S]*?stopObservingScreen\(\);/,
      'Expected teardownEmulator to call stopObservingScreen()',
    );
    assert.match(
      indexSource,
      /teardownEmulator\(\);\s*(?:if \(!screenEl\) return null;\s*)?screenEl\.innerHTML = '';\s*startObservingScreen\(\);/,
      'Expected bootEmulator to clear screenEl.innerHTML before calling startObservingScreen()',
    );
    assert.match(
      indexSource,
      /scheduleEmulatorA11yPatch\(\);[\s\S]*?announce\((?:'Emulador Amstrad CPC 6128 iniciado\.'|tr\('emu\.startedAnnounce'\))\);/,
      'Expected bootEmulator to use scheduleEmulatorA11yPatch() instead of synchronous patchEmulatorA11y(screenEl)',
    );
    assert.match(
      indexSource,
      /window\.addEventListener\('pagehide',\s*(?:teardownEmulator|\(\)\s*=>\s*\{\s*teardownEmulator\(\);)/,
      'Expected pagehide listener to invoke teardownEmulator',
    );
  });

  it('activates all five RVMPlayer toolbar controls once on Enter and Space while calling preventDefault and stopPropagation', () => {
    const h = createHarness();
    const { pause, mute, crt, about, fullscreen } = h.mountMockPlayer();
    h.patchEmulatorA11y(h.screenEl);

    const controls = [
      ['pause', pause.link],
      ['mute', mute.link],
      ['crt', crt.link],
      ['about', about.link],
      ['fullscreen', fullscreen.link],
    ];

    for (const [name, link] of controls) {
      let clicks = 0;
      link.addEventListener('click', () => {
        clicks += 1;
      });

      const enterEvent = link.dispatchKeydown({ key: 'Enter' });
      assert.equal(clicks, 1, `Expected Enter to activate "${name}" control once`);
      assert.equal(enterEvent.defaultPrevented, true, `Expected Enter to call preventDefault() on "${name}"`);
      assert.equal(enterEvent.propagationStopped, true, `Expected Enter to call stopPropagation() on "${name}"`);

      const spaceEvent = link.dispatchKeydown({ key: ' ' });
      assert.equal(clicks, 2, `Expected Space to activate "${name}" control once`);
      assert.equal(spaceEvent.defaultPrevented, true, `Expected Space to call preventDefault() on "${name}"`);
      assert.equal(spaceEvent.propagationStopped, true, `Expected Space to call stopPropagation() on "${name}"`);
    }
  });

  it('ignores repeated, modified, and non-activation keydown events on RVMPlayer toolbar controls', () => {
    const h = createHarness();
    const { pause, mute, crt, about, fullscreen } = h.mountMockPlayer();
    h.patchEmulatorA11y(h.screenEl);

    const controls = [
      ['pause', pause.link],
      ['mute', mute.link],
      ['crt', crt.link],
      ['about', about.link],
      ['fullscreen', fullscreen.link],
    ];

    const ignoredEvents = [
      { key: 'Enter', repeat: true },
      { key: ' ', repeat: true },
      { key: 'Enter', ctrlKey: true },
      { key: 'Enter', metaKey: true },
      { key: 'Enter', altKey: true },
      { key: ' ', ctrlKey: true },
      { key: ' ', metaKey: true },
      { key: ' ', altKey: true },
      { key: 'Tab' },
      { key: 'w' },
    ];

    for (const [name, link] of controls) {
      let clicks = 0;
      link.addEventListener('click', () => {
        clicks += 1;
      });

      for (const init of ignoredEvents) {
        const ev = link.dispatchKeydown(init);
        assert.equal(
          clicks,
          0,
          `Expected ${JSON.stringify(init)} not to activate "${name}" control`,
        );
        assert.equal(
          ev.defaultPrevented,
          false,
          `Expected ${JSON.stringify(init)} not to preventDefault() on "${name}"`,
        );
        assert.equal(
          ev.propagationStopped,
          false,
          `Expected ${JSON.stringify(init)} not to stopPropagation() on "${name}"`,
        );
      }
    }
  });
});
