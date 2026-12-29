import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { describe, it } from 'node:test';

import {
  KEYBOARD_PRESETS,
  normalizeKeyboardKey,
  resolveKeyboardTranslation,
} from '../src/utils/controlsConfig.ts';
import {
  DEFAULT_TOUCH_AIM_MODE,
  DEFAULT_TOUCH_OPACITY,
  DEFAULT_TOUCH_SCALE,
  TOUCH_LAYOUT_STORAGE_KEY,
  TOUCH_PREF_STORAGE_KEY,
  VIRTUAL_KEYS,
  applyTouchLayoutToPanel,
  clampTouchOpacity,
  clampTouchScale,
  createDefaultTouchLayoutConfig,
  createVirtualGamepadController,
  detectTouchDevice,
  parseTouchLayoutConfig,
  readTouchLayoutConfig,
  resolveAimPadDirection,
  resolveDpadDirections,
  serializeTouchLayoutConfig,
  writeTouchLayoutConfig,
} from '../src/utils/virtualGamepad.ts';

class MockEventTarget {
  #listeners = new Map();

  addEventListener(type, listener) {
    let set = this.#listeners.get(type);
    if (!set) {
      set = new Set();
      this.#listeners.set(type, set);
    }
    set.add(listener);
  }

  removeEventListener(type, listener) {
    this.#listeners.get(type)?.delete(listener);
  }

  dispatchEvent(event) {
    const set = this.#listeners.get(event.type);
    if (set) {
      for (const listener of Array.from(set)) {
        listener(event);
      }
    }
    return true;
  }
}

class MockKeyboardEvent {
  constructor(type, init = {}) {
    this.type = type;
    this.key = init.key ?? '';
    this.code = init.code ?? '';
    this.keyCode = init.keyCode ?? 0;
    this.which = init.which ?? 0;
    this.bubbles = Boolean(init.bubbles);
    this.cancelable = Boolean(init.cancelable);
    this.composed = Boolean(init.composed);
  }
}

function createMockButton(keyId) {
  const target = new MockEventTarget();
  const classes = new Set();
  const capturedPointers = [];

  return {
    dataset: { virtualKey: keyId },
    classes,
    capturedPointers,
    classList: {
      add(token) {
        classes.add(token);
      },
      remove(token) {
        classes.delete(token);
      },
    },
    setPointerCapture(pointerId) {
      capturedPointers.push(pointerId);
    },
    addEventListener: target.addEventListener.bind(target),
    removeEventListener: target.removeEventListener.bind(target),
    dispatchEvent: target.dispatchEvent.bind(target),
  };
}

function createMockToggleButton() {
  const target = new MockEventTarget();
  const attrs = new Map();
  return {
    attrs,
    setAttribute(name, value) {
      attrs.set(name, String(value));
    },
    addEventListener: target.addEventListener.bind(target),
    removeEventListener: target.removeEventListener.bind(target),
    dispatchEvent: target.dispatchEvent.bind(target),
  };
}

function createMockStorage() {
  const map = new Map();
  return {
    map,
    getItem(key) {
      return map.has(key) ? map.get(key) : null;
    },
    setItem(key, value) {
      map.set(key, String(value));
    },
  };
}

function createPointerEvent(type, pointerId, extra = {}) {
  let prevented = false;
  return {
    type,
    pointerId,
    pointerType: extra.pointerType ?? 'touch',
    button: extra.button ?? 0,
    preventDefault() {
      prevented = true;
    },
    get defaultPrevented() {
      return prevented;
    },
  };
}

function createKeyEvent(type, key, extra = {}) {
  let prevented = false;
  let propagationStopped = false;
  return {
    type,
    key,
    repeat: Boolean(extra.repeat),
    preventDefault() {
      prevented = true;
    },
    stopPropagation() {
      propagationStopped = true;
    },
    get defaultPrevented() {
      return prevented;
    },
    get propagationStopped() {
      return propagationStopped;
    },
  };
}

function createTestHarness({
  coarse = true,
  maxTouchPoints = 5,
  savedPref = null,
  clickReleaseDelayMs = 20,
} = {}) {
  const buttons = new Map();
  for (const keyId of Object.keys(VIRTUAL_KEYS)) {
    buttons.set(keyId, createMockButton(keyId));
  }

  const panelTarget = new MockEventTarget();
  const panel = {
    hidden: true,
    querySelectorAll() {
      return Array.from(buttons.values());
    },
    addEventListener: panelTarget.addEventListener.bind(panelTarget),
    removeEventListener: panelTarget.removeEventListener.bind(panelTarget),
    dispatchEvent: panelTarget.dispatchEvent.bind(panelTarget),
  };

  const toggleButton = createMockToggleButton();
  const storage = createMockStorage();
  if (savedPref !== null) {
    storage.setItem(TOUCH_PREF_STORAGE_KEY, savedPref);
  }

  const dispatchedEvents = [];
  const canvasTarget = {
    dispatchEvent(event) {
      dispatchedEvents.push(event);
      return true;
    },
  };

  const winTarget = new MockEventTarget();
  const win = {
    matchMedia(query) {
      return { matches: query === '(pointer: coarse)' ? coarse : false };
    },
    navigator: { maxTouchPoints },
    addEventListener: winTarget.addEventListener.bind(winTarget),
    removeEventListener: winTarget.removeEventListener.bind(winTarget),
    dispatchEvent: winTarget.dispatchEvent.bind(winTarget),
  };

  const docTarget = new MockEventTarget();
  const doc = {
    hidden: false,
    addEventListener: docTarget.addEventListener.bind(docTarget),
    removeEventListener: docTarget.removeEventListener.bind(docTarget),
    dispatchEvent: docTarget.dispatchEvent.bind(docTarget),
  };

  let pressStarts = 0;
  const pressStartSources = [];
  const announcements = [];

  const controller = createVirtualGamepadController({
    panel,
    toggleButton,
    getEventTarget: () => canvasTarget,
    onPressStart: (source) => {
      pressStarts += 1;
      pressStartSources.push(source);
    },
    announce: (msg) => announcements.push(msg),
    win,
    doc,
    storage,
    EventCtor: MockKeyboardEvent,
    clickReleaseDelayMs,
  });

  return {
    buttons,
    panel,
    toggleButton,
    storage,
    dispatchedEvents,
    win,
    doc,
    announcements,
    getPressStarts: () => pressStarts,
    pressStartSources,
    controller,
  };
}

describe('detectTouchDevice', () => {
  it('detects touch devices via coarse pointer media query', () => {
    assert.equal(
      detectTouchDevice({
        matchMedia: (q) => ({ matches: q === '(pointer: coarse)' }),
        navigator: { maxTouchPoints: 0 },
      }),
      true,
    );
  });

  it('detects touch devices via navigator.maxTouchPoints > 0', () => {
    assert.equal(
      detectTouchDevice({
        matchMedia: () => ({ matches: false }),
        navigator: { maxTouchPoints: 5 },
      }),
      true,
    );
  });

  it('returns false on fine-pointer desktop devices with zero touch points', () => {
    assert.equal(
      detectTouchDevice({
        matchMedia: () => ({ matches: false }),
        navigator: { maxTouchPoints: 0 },
      }),
      false,
    );
  });
});

describe('createVirtualGamepadController', () => {
  it('shows gamepad automatically on touch devices and hides it on desktop fine-pointer devices', () => {
    const mobile = createTestHarness({ coarse: true, maxTouchPoints: 5 });
    assert.equal(mobile.controller.isVisible(), true);
    assert.equal(mobile.panel.hidden, false);
    assert.equal(mobile.toggleButton.attrs.get('aria-pressed'), 'true');

    const desktop = createTestHarness({ coarse: false, maxTouchPoints: 0 });
    assert.equal(desktop.controller.isVisible(), false);
    assert.equal(desktop.panel.hidden, true);
    assert.equal(desktop.toggleButton.attrs.get('aria-pressed'), 'false');
  });

  it('dispatches synthetic keydown/keyup events for all 10 controls (including mute M) and triggers focus callback', () => {
    const harness = createTestHarness();
    assert.deepEqual(VIRTUAL_KEYS.m, { id: 'm', key: 'm', code: 'KeyM', keyCode: 77 });

    for (const [keyId, keyDef] of Object.entries(VIRTUAL_KEYS)) {
      const btn = harness.buttons.get(keyId);
      const down = createPointerEvent('pointerdown', 100);
      btn.dispatchEvent(down);
      assert.equal(down.defaultPrevented, true);
      assert.equal(btn.classes.has('is-pressed'), true);

      const up = createPointerEvent('pointerup', 100);
      btn.dispatchEvent(up);
      assert.equal(btn.classes.has('is-pressed'), false);

      const recent = harness.dispatchedEvents.slice(-2);
      assert.equal(recent[0].type, 'keydown');
      assert.equal(recent[0].key, keyDef.key);
      assert.equal(recent[0].code, keyDef.code);
      assert.equal(recent[0].keyCode, keyDef.keyCode);
      assert.equal(recent[0].bubbles, true);
      assert.equal(recent[1].type, 'keyup');
      assert.equal(recent[1].key, keyDef.key);
      assert.equal(recent[1].code, keyDef.code);
    }

    assert.equal(harness.getPressStarts(), Object.keys(VIRTUAL_KEYS).length);
    assert.deepEqual(harness.controller.getActiveKeyIds(), []);
  });

  it('supports simultaneous multi-touch presses without stuck keys', () => {
    const harness = createTestHarness();
    const btnW = harness.buttons.get('w');
    const btnSpace = harness.buttons.get('space');
    const btnQ = harness.buttons.get('q');

    // Hold W with pointer 1
    btnW.dispatchEvent(createPointerEvent('pointerdown', 1));
    assert.deepEqual(harness.controller.getActiveKeyIds(), ['w']);

    // Tap SPACE with pointer 2 while W remains held
    btnSpace.dispatchEvent(createPointerEvent('pointerdown', 2));
    assert.deepEqual(harness.controller.getActiveKeyIds().sort(), ['space', 'w']);
    btnSpace.dispatchEvent(createPointerEvent('pointerup', 2));
    assert.deepEqual(harness.controller.getActiveKeyIds(), ['w']);
    assert.equal(btnW.classes.has('is-pressed'), true);
    assert.equal(btnSpace.classes.has('is-pressed'), false);

    // Tap Q with pointer 3 while W remains held
    btnQ.dispatchEvent(createPointerEvent('pointerdown', 3));
    btnQ.dispatchEvent(createPointerEvent('pointercancel', 3));
    assert.deepEqual(harness.controller.getActiveKeyIds(), ['w']);

    // Release W via lostpointercapture
    btnW.dispatchEvent(createPointerEvent('lostpointercapture', 1));
    assert.deepEqual(harness.controller.getActiveKeyIds(), []);
    assert.equal(btnW.classes.has('is-pressed'), false);

    assert.deepEqual(
      harness.dispatchedEvents.map((e) => `${e.type}:${e.code}`),
      [
        'keydown:KeyW',
        'keydown:Space',
        'keyup:Space',
        'keydown:KeyQ',
        'keyup:KeyQ',
        'keyup:KeyW',
      ],
    );
  });

  it('releases held keys when pointer ends outside button, on window blur, or on visibilitychange', () => {
    const harness = createTestHarness();
    const btnA = harness.buttons.get('a');
    const btnE = harness.buttons.get('e');

    // Pointer lifted outside button (window pointerup)
    btnA.dispatchEvent(createPointerEvent('pointerdown', 11));
    harness.win.dispatchEvent(createPointerEvent('pointerup', 11));
    assert.deepEqual(harness.controller.getActiveKeyIds(), []);

    // Window blur releases all held keys
    btnA.dispatchEvent(createPointerEvent('pointerdown', 12));
    btnE.dispatchEvent(createPointerEvent('pointerdown', 13));
    harness.win.dispatchEvent({ type: 'blur' });
    assert.deepEqual(harness.controller.getActiveKeyIds(), []);
    assert.equal(btnA.classes.has('is-pressed'), false);
    assert.equal(btnE.classes.has('is-pressed'), false);

    // Tab switch (visibilitychange with document.hidden = true) releases all held keys
    btnA.dispatchEvent(createPointerEvent('pointerdown', 14));
    harness.doc.hidden = true;
    harness.doc.dispatchEvent({ type: 'visibilitychange' });
    assert.deepEqual(harness.controller.getActiveKeyIds(), []);
  });

  it('toggles visibility via toolbar button, persists session preference, releases held keys, and announces status', () => {
    const harness = createTestHarness({ coarse: false, maxTouchPoints: 0 });
    assert.equal(harness.controller.isVisible(), false);

    // Show via toolbar toggle
    harness.toggleButton.dispatchEvent({ type: 'click' });
    assert.equal(harness.controller.isVisible(), true);
    assert.equal(harness.panel.hidden, false);
    assert.equal(harness.toggleButton.attrs.get('aria-pressed'), 'true');
    assert.equal(harness.storage.getItem(TOUCH_PREF_STORAGE_KEY), 'shown');
    assert.equal(harness.announcements.at(-1), 'Controles táctiles mostrados.');

    // Hold a key and hide via toggle -> key must be released
    harness.buttons.get('d').dispatchEvent(createPointerEvent('pointerdown', 21));
    assert.deepEqual(harness.controller.getActiveKeyIds(), ['d']);

    harness.toggleButton.dispatchEvent({ type: 'click' });
    assert.equal(harness.controller.isVisible(), false);
    assert.equal(harness.panel.hidden, true);
    assert.equal(harness.toggleButton.attrs.get('aria-pressed'), 'false');
    assert.equal(harness.storage.getItem(TOUCH_PREF_STORAGE_KEY), 'hidden');
    assert.equal(harness.announcements.at(-1), 'Controles táctiles ocultos.');
    assert.deepEqual(harness.controller.getActiveKeyIds(), []);

    // New controller in same session honors persisted 'hidden' even on touch device
    const restored = createTestHarness({ coarse: true, maxTouchPoints: 5, savedPref: 'hidden' });
    assert.equal(restored.controller.isVisible(), false);
    assert.equal(restored.panel.hidden, true);
  });

  it('ignores non-primary mouse buttons on pointerdown', () => {
    const harness = createTestHarness();
    const btnSpace = harness.buttons.get('space');
    btnSpace.dispatchEvent(createPointerEvent('pointerdown', 30, { pointerType: 'mouse', button: 2 }));
    assert.deepEqual(harness.controller.getActiveKeyIds(), []);
    assert.equal(harness.dispatchedEvents.length, 0);
  });

  it('activates virtual buttons via Enter and Space keydown/keyup holds and passes keyboard source', () => {
    const harness = createTestHarness();
    const btnSpace = harness.buttons.get('space');
    const btnW = harness.buttons.get('w');
    const btnE = harness.buttons.get('e');

    // Enter key hold on SPACE button
    const enterDown = createKeyEvent('keydown', 'Enter');
    btnSpace.dispatchEvent(enterDown);
    assert.equal(enterDown.defaultPrevented, true);
    assert.equal(enterDown.propagationStopped, true);
    assert.equal(btnSpace.classes.has('is-pressed'), true);
    assert.deepEqual(harness.controller.getActiveKeyIds(), ['space']);

    const enterUp = createKeyEvent('keyup', 'Enter');
    btnSpace.dispatchEvent(enterUp);
    assert.equal(enterUp.defaultPrevented, true);
    assert.equal(btnSpace.classes.has('is-pressed'), false);
    assert.deepEqual(harness.controller.getActiveKeyIds(), []);

    // Space (' ') hold on W button
    const spaceDown = createKeyEvent('keydown', ' ');
    btnW.dispatchEvent(spaceDown);
    assert.equal(spaceDown.defaultPrevented, true);
    assert.equal(btnW.classes.has('is-pressed'), true);

    const spaceUp = createKeyEvent('keyup', ' ');
    btnW.dispatchEvent(spaceUp);
    assert.equal(spaceUp.defaultPrevented, true);
    assert.equal(btnW.classes.has('is-pressed'), false);

    // Legacy 'Spacebar' hold on E button
    const spacebarDown = createKeyEvent('keydown', 'Spacebar');
    btnE.dispatchEvent(spacebarDown);
    assert.equal(spacebarDown.defaultPrevented, true);
    const spacebarUp = createKeyEvent('keyup', 'Spacebar');
    btnE.dispatchEvent(spacebarUp);
    assert.equal(spacebarUp.defaultPrevented, true);

    // Non-activation key (Tab) is ignored and not prevented
    const tabDown = createKeyEvent('keydown', 'Tab');
    btnW.dispatchEvent(tabDown);
    assert.equal(tabDown.defaultPrevented, false);
    assert.equal(tabDown.propagationStopped, false);

    assert.deepEqual(
      harness.dispatchedEvents.map((e) => `${e.type}:${e.code}`),
      [
        'keydown:Space',
        'keyup:Space',
        'keydown:KeyW',
        'keyup:KeyW',
        'keydown:KeyE',
        'keyup:KeyE',
      ],
    );
    assert.deepEqual(harness.pressStartSources, ['keyboard', 'keyboard', 'keyboard']);
  });

  it('ignores repeated keydown events while still preventing default', () => {
    const harness = createTestHarness();
    const btnA = harness.buttons.get('a');

    btnA.dispatchEvent(createKeyEvent('keydown', ' '));
    const repeat1 = createKeyEvent('keydown', ' ', { repeat: true });
    const repeat2 = createKeyEvent('keydown', ' ', { repeat: true });
    btnA.dispatchEvent(repeat1);
    btnA.dispatchEvent(repeat2);

    assert.equal(repeat1.defaultPrevented, true);
    assert.equal(repeat2.defaultPrevented, true);
    assert.equal(harness.dispatchedEvents.length, 1);
    assert.equal(harness.getPressStarts(), 1);

    btnA.dispatchEvent(createKeyEvent('keyup', ' '));
    assert.deepEqual(
      harness.dispatchedEvents.map((e) => `${e.type}:${e.code}`),
      ['keydown:KeyA', 'keyup:KeyA'],
    );
  });

  it('releases active keyboard hold when button loses focus (blur)', () => {
    const harness = createTestHarness();
    const btnQ = harness.buttons.get('q');

    btnQ.dispatchEvent(createKeyEvent('keydown', 'Enter'));
    assert.deepEqual(harness.controller.getActiveKeyIds(), ['q']);
    assert.equal(btnQ.classes.has('is-pressed'), true);

    btnQ.dispatchEvent({ type: 'blur' });
    assert.deepEqual(harness.controller.getActiveKeyIds(), []);
    assert.equal(btnQ.classes.has('is-pressed'), false);
    assert.deepEqual(
      harness.dispatchedEvents.map((e) => `${e.type}:${e.code}`),
      ['keydown:KeyQ', 'keyup:KeyQ'],
    );
  });

  it('dispatches keydown and timed keyup on programmatic click with click source', async () => {
    const harness = createTestHarness({ clickReleaseDelayMs: 15 });
    const btnSpace = harness.buttons.get('space');

    btnSpace.dispatchEvent({ type: 'click' });
    assert.equal(btnSpace.classes.has('is-pressed'), true);
    assert.deepEqual(harness.controller.getActiveKeyIds(), ['space']);
    assert.deepEqual(harness.pressStartSources, ['click']);
    assert.deepEqual(
      harness.dispatchedEvents.map((e) => `${e.type}:${e.code}`),
      ['keydown:Space'],
    );

    await new Promise((resolve) => setTimeout(resolve, 40));

    assert.equal(btnSpace.classes.has('is-pressed'), false);
    assert.deepEqual(harness.controller.getActiveKeyIds(), []);
    assert.deepEqual(
      harness.dispatchedEvents.map((e) => `${e.type}:${e.code}`),
      ['keydown:Space', 'keyup:Space'],
    );
  });

  it('suppresses duplicate click after pointer or keyboard activation while allowing subsequent programmatic clicks', async () => {
    const harness = createTestHarness({ clickReleaseDelayMs: 15 });
    const btnC = harness.buttons.get('c');

    // Pointer tap followed by browser-synthesized click -> single press/release
    btnC.dispatchEvent(createPointerEvent('pointerdown', 41, { pointerType: 'mouse' }));
    btnC.dispatchEvent(createPointerEvent('pointerup', 41, { pointerType: 'mouse' }));
    btnC.dispatchEvent({ type: 'click' });
    assert.deepEqual(
      harness.dispatchedEvents.map((e) => `${e.type}:${e.code}`),
      ['keydown:KeyC', 'keyup:KeyC'],
    );
    assert.deepEqual(harness.pressStartSources, ['pointer']);

    // Keyboard activation followed by click -> single press/release
    btnC.dispatchEvent(createKeyEvent('keydown', 'Enter'));
    btnC.dispatchEvent(createKeyEvent('keyup', 'Enter'));
    btnC.dispatchEvent({ type: 'click' });
    assert.deepEqual(
      harness.dispatchedEvents.map((e) => `${e.type}:${e.code}`),
      ['keydown:KeyC', 'keyup:KeyC', 'keydown:KeyC', 'keyup:KeyC'],
    );
    assert.deepEqual(harness.pressStartSources, ['pointer', 'keyboard']);

    // Subsequent standalone programmatic click still fires
    btnC.dispatchEvent({ type: 'click' });
    await new Promise((resolve) => setTimeout(resolve, 40));
    assert.deepEqual(
      harness.dispatchedEvents.map((e) => `${e.type}:${e.code}`),
      [
        'keydown:KeyC',
        'keyup:KeyC',
        'keydown:KeyC',
        'keyup:KeyC',
        'keydown:KeyC',
        'keyup:KeyC',
      ],
    );
    assert.deepEqual(harness.pressStartSources, ['pointer', 'keyboard', 'click']);
  });

  it('reference-counts simultaneous pointer and keyboard holds on the same button', () => {
    const harness = createTestHarness();
    const btnD = harness.buttons.get('d');

    // Start with pointer hold
    btnD.dispatchEvent(createPointerEvent('pointerdown', 51));
    assert.equal(harness.dispatchedEvents.length, 1);
    assert.equal(btnD.classes.has('is-pressed'), true);

    // Add keyboard hold on same button -> no duplicate keydown
    btnD.dispatchEvent(createKeyEvent('keydown', 'Enter'));
    assert.equal(harness.dispatchedEvents.length, 1);
    assert.deepEqual(harness.controller.getActiveKeyIds(), ['d']);

    // Release pointer -> still held by keyboard, no keyup yet
    btnD.dispatchEvent(createPointerEvent('pointerup', 51));
    assert.equal(harness.dispatchedEvents.length, 1);
    assert.equal(btnD.classes.has('is-pressed'), true);
    assert.deepEqual(harness.controller.getActiveKeyIds(), ['d']);

    // Release keyboard -> final release emits single keyup
    btnD.dispatchEvent(createKeyEvent('keyup', 'Enter'));
    assert.equal(btnD.classes.has('is-pressed'), false);
    assert.deepEqual(harness.controller.getActiveKeyIds(), []);
    assert.deepEqual(
      harness.dispatchedEvents.map((e) => `${e.type}:${e.code}`),
      ['keydown:KeyD', 'keyup:KeyD'],
    );
    assert.deepEqual(harness.pressStartSources, ['pointer', 'keyboard']);
  });

  it('cancels pending click release timers on releaseAllKeys and destroy', async () => {
    const harness = createTestHarness({ clickReleaseDelayMs: 30 });
    const btnEsc = harness.buttons.get('escape');

    // Hide panel while click release timer is pending
    btnEsc.dispatchEvent({ type: 'click' });
    assert.deepEqual(harness.controller.getActiveKeyIds(), ['escape']);
    harness.controller.setVisible(false);
    assert.deepEqual(harness.controller.getActiveKeyIds(), []);
    assert.deepEqual(
      harness.dispatchedEvents.map((e) => `${e.type}:${e.code}`),
      ['keydown:Escape', 'keyup:Escape'],
    );

    // Wait past original timer; no stale second keyup should fire
    await new Promise((resolve) => setTimeout(resolve, 60));
    assert.deepEqual(
      harness.dispatchedEvents.map((e) => `${e.type}:${e.code}`),
      ['keydown:Escape', 'keyup:Escape'],
    );

    // Trigger another click and destroy immediately
    harness.controller.setVisible(true);
    btnEsc.dispatchEvent({ type: 'click' });
    harness.controller.destroy();

    await new Promise((resolve) => setTimeout(resolve, 60));
    assert.deepEqual(
      harness.dispatchedEvents.map((e) => `${e.type}:${e.code}`),
      ['keydown:Escape', 'keyup:Escape', 'keydown:Escape', 'keyup:Escape'],
    );

    // After destroy, keyboard and click listeners are detached
    btnEsc.dispatchEvent(createKeyEvent('keydown', 'Enter'));
    btnEsc.dispatchEvent({ type: 'click' });
    assert.equal(harness.dispatchedEvents.length, 4);
  });
});

function createMockDpad(rect = { left: 0, top: 0, width: 120, height: 120 }) {
  const target = new MockEventTarget();
  const classes = new Set();
  const capturedPointers = [];
  const thumb = { style: { transform: 'translate(0px, 0px)' } };

  const makeIndicator = (dataset) => {
    const indClasses = new Set();
    return {
      dataset,
      classes: indClasses,
      classList: {
        add(token) {
          indClasses.add(token);
        },
        remove(token) {
          indClasses.delete(token);
        },
      },
    };
  };

  const indicators = {
    w: makeIndicator({ dpadKey: 'w' }),
    a: makeIndicator({ dpadKey: 'a' }),
    s: makeIndicator({ dpadKey: 's' }),
    d: makeIndicator({ dpadKey: 'd' }),
    nw: makeIndicator({ dpadDir: 'nw' }),
    ne: makeIndicator({ dpadDir: 'ne' }),
    sw: makeIndicator({ dpadDir: 'sw' }),
    se: makeIndicator({ dpadDir: 'se' }),
  };

  return {
    classes,
    capturedPointers,
    thumb,
    indicators,
    classList: {
      add(token) {
        classes.add(token);
      },
      remove(token) {
        classes.delete(token);
      },
    },
    getBoundingClientRect: () => rect,
    querySelector(selector) {
      if (selector === '[data-dpad-thumb]') return thumb;
      return null;
    },
    querySelectorAll() {
      return Object.values(indicators);
    },
    setPointerCapture(pointerId) {
      capturedPointers.push(pointerId);
    },
    addEventListener: target.addEventListener.bind(target),
    removeEventListener: target.removeEventListener.bind(target),
    dispatchEvent: target.dispatchEvent.bind(target),
  };
}

function createUnifiedGamepadHarness({ onSyntheticEvent } = {}) {
  const dpad = createMockDpad({ left: 100, top: 100, width: 120, height: 120 });
  const actionKeys = ['space', 'e', 'q', 'escape', 'c'];
  const buttons = new Map();
  for (const keyId of actionKeys) {
    buttons.set(keyId, createMockButton(keyId));
  }

  const panelTarget = new MockEventTarget();
  const panel = {
    hidden: false,
    querySelector(selector) {
      if (selector === '[data-virtual-dpad]') return dpad;
      return null;
    },
    querySelectorAll() {
      return Array.from(buttons.values());
    },
    addEventListener: panelTarget.addEventListener.bind(panelTarget),
    removeEventListener: panelTarget.removeEventListener.bind(panelTarget),
    dispatchEvent: panelTarget.dispatchEvent.bind(panelTarget),
  };

  const dispatchedEvents = [];
  const canvasTarget = {
    dispatchEvent(event) {
      dispatchedEvents.push(event);
      return true;
    },
  };

  const winTarget = new MockEventTarget();
  const win = {
    matchMedia: () => ({ matches: true }),
    navigator: { maxTouchPoints: 5 },
    addEventListener: winTarget.addEventListener.bind(winTarget),
    removeEventListener: winTarget.removeEventListener.bind(winTarget),
    dispatchEvent: winTarget.dispatchEvent.bind(winTarget),
  };

  const docTarget = new MockEventTarget();
  const doc = {
    hidden: false,
    addEventListener: docTarget.addEventListener.bind(docTarget),
    removeEventListener: docTarget.removeEventListener.bind(docTarget),
    dispatchEvent: docTarget.dispatchEvent.bind(docTarget),
  };

  const controller = createVirtualGamepadController({
    panel,
    getEventTarget: () => canvasTarget,
    onSyntheticEvent,
    win,
    doc,
    storage: createMockStorage(),
    EventCtor: MockKeyboardEvent,
  });

  return { dpad, buttons, panel, dispatchedEvents, win, doc, controller };
}

function createPositionedPointerEvent(type, pointerId, clientX, clientY, extra = {}) {
  return {
    ...createPointerEvent(type, pointerId, extra),
    clientX,
    clientY,
  };
}

describe('resolveDpadDirections', () => {
  it('resolves all 8 cardinal and diagonal sectors and releases inside deadzone', () => {
    const r = 60;
    // Center deadzone (< 0.22 * 60 = 13.2)
    assert.deepEqual(resolveDpadDirections(0, 0, r).keys, []);
    assert.deepEqual(resolveDpadDirections(8, -8, r).keys, []);
    assert.equal(resolveDpadDirections(5, 5, r).active, false);

    // 4 cardinals
    assert.deepEqual(resolveDpadDirections(0, -40, r).keys, ['w']);
    assert.deepEqual(resolveDpadDirections(40, 0, r).keys, ['d']);
    assert.deepEqual(resolveDpadDirections(0, 40, r).keys, ['s']);
    assert.deepEqual(resolveDpadDirections(-40, 0, r).keys, ['a']);

    // 4 diagonals
    assert.deepEqual(resolveDpadDirections(35, -35, r).keys, ['w', 'd']);
    assert.equal(resolveDpadDirections(35, -35, r).direction, 'ne');
    assert.deepEqual(resolveDpadDirections(35, 35, r).keys, ['s', 'd']);
    assert.equal(resolveDpadDirections(35, 35, r).direction, 'se');
    assert.deepEqual(resolveDpadDirections(-35, 35, r).keys, ['s', 'a']);
    assert.equal(resolveDpadDirections(-35, 35, r).direction, 'sw');
    assert.deepEqual(resolveDpadDirections(-35, -35, r).keys, ['w', 'a']);
    assert.equal(resolveDpadDirections(-35, -35, r).direction, 'nw');
  });
});

describe('unified 8-way sliding D-pad, multi-touch isolation, and preset bypass', () => {
  it('slides smoothly across cardinals, diagonals, and deadzone without releasing pointer', () => {
    const harness = createUnifiedGamepadHarness();
    // D-pad center is at (160, 160), radius = 60
    const { dpad } = harness;

    // Press North (W)
    dpad.dispatchEvent(createPositionedPointerEvent('pointerdown', 1, 160, 120));
    assert.deepEqual(harness.controller.getActiveKeyIds(), ['w']);
    assert.equal(dpad.classes.has('is-active'), true);
    assert.equal(dpad.indicators.w.classes.has('is-active'), true);
    assert.equal(dpad.indicators.d.classes.has('is-active'), false);
    assert.equal(dpad.indicators.ne.classes.has('is-active'), false);

    // Slide to North-East (W + D) — W stays held, D added
    dpad.dispatchEvent(createPositionedPointerEvent('pointermove', 1, 195, 125));
    assert.deepEqual(harness.controller.getActiveKeyIds().sort(), ['d', 'w']);
    assert.equal(dpad.indicators.w.classes.has('is-active'), true);
    assert.equal(dpad.indicators.d.classes.has('is-active'), true);
    assert.equal(dpad.indicators.ne.classes.has('is-active'), true);
    assert.notEqual(dpad.thumb.style.transform, 'translate(0px, 0px)');

    // Slide to West (A only) — W and D released, A pressed; W indicator must NOT light up
    dpad.dispatchEvent(createPositionedPointerEvent('pointermove', 1, 120, 160));
    assert.deepEqual(harness.controller.getActiveKeyIds(), ['a']);
    assert.equal(dpad.indicators.a.classes.has('is-active'), true);
    assert.equal(dpad.indicators.w.classes.has('is-active'), false);
    assert.equal(dpad.indicators.ne.classes.has('is-active'), false);

    // Slide into center deadzone — A released while pointer remains tracked
    dpad.dispatchEvent(createPositionedPointerEvent('pointermove', 1, 162, 161));
    assert.deepEqual(harness.controller.getActiveKeyIds(), []);

    // Slide to South-West (S + A)
    dpad.dispatchEvent(createPositionedPointerEvent('pointermove', 1, 125, 195));
    assert.deepEqual(harness.controller.getActiveKeyIds().sort(), ['a', 's']);
    assert.equal(dpad.indicators.sw.classes.has('is-active'), true);

    // Release pointer
    dpad.dispatchEvent(createPositionedPointerEvent('pointerup', 1, 125, 195));
    assert.deepEqual(harness.controller.getActiveKeyIds(), []);
    assert.equal(dpad.classes.has('is-active'), false);
    assert.equal(dpad.indicators.sw.classes.has('is-active'), false);
    assert.equal(dpad.thumb.style.transform, 'translate(0px, 0px)');

    assert.deepEqual(
      harness.dispatchedEvents.map((e) => `${e.type}:${e.code}`),
      [
        'keydown:KeyW',
        'keydown:KeyD',
        'keyup:KeyW',
        'keyup:KeyD',
        'keydown:KeyA',
        'keyup:KeyA',
        'keydown:KeyS',
        'keydown:KeyA',
        'keyup:KeyS',
        'keyup:KeyA',
      ],
    );
  });

  it('keeps multi-touch action buttons (SPACE, E, Q) independent while sliding on D-pad', () => {
    const harness = createUnifiedGamepadHarness();
    const { dpad, buttons } = harness;

    // Left thumb holds diagonal NE (W + D) on pointer 10
    dpad.dispatchEvent(createPositionedPointerEvent('pointerdown', 10, 195, 125));
    assert.deepEqual(harness.controller.getActiveKeyIds().sort(), ['d', 'w']);

    // Right thumb presses SPACE (pointer 11), E (pointer 12), and Q (pointer 13)
    buttons.get('space').dispatchEvent(createPointerEvent('pointerdown', 11));
    assert.deepEqual(harness.controller.getActiveKeyIds().sort(), ['d', 'space', 'w']);

    // Left thumb slides to SE (S + D) while SPACE remains held
    dpad.dispatchEvent(createPositionedPointerEvent('pointermove', 10, 195, 195));
    assert.deepEqual(harness.controller.getActiveKeyIds().sort(), ['d', 's', 'space']);

    buttons.get('e').dispatchEvent(createPointerEvent('pointerdown', 12));
    buttons.get('q').dispatchEvent(createPointerEvent('pointerdown', 13));
    assert.deepEqual(harness.controller.getActiveKeyIds().sort(), ['d', 'e', 'q', 's', 'space']);

    // Release action buttons independently — D-pad movement stays held
    buttons.get('space').dispatchEvent(createPointerEvent('pointerup', 11));
    buttons.get('e').dispatchEvent(createPointerEvent('pointercancel', 12));
    buttons.get('q').dispatchEvent(createPointerEvent('lostpointercapture', 13));
    assert.deepEqual(harness.controller.getActiveKeyIds().sort(), ['d', 's']);

    // Release D-pad via fullscreenchange
    harness.doc.dispatchEvent({ type: 'fullscreenchange' });
    assert.deepEqual(harness.controller.getActiveKeyIds(), []);
    assert.equal(dpad.classes.has('is-active'), false);
  });

  it('registers synthetic touch events so they bypass keyboard remapping under flechas and azerty presets', () => {
    const syntheticEvents = new WeakSet();
    const harness = createUnifiedGamepadHarness({
      onSyntheticEvent: (event) => syntheticEvents.add(event),
    });

    // Simulate index.astro's capture-phase keyboard translator for a given preset
    const wouldPassThroughToEmulator = (presetName, event) => {
      if (syntheticEvents.has(event)) return true;
      const normalized = normalizeKeyboardKey(event.key);
      if (!normalized) return true;
      const resolution = resolveKeyboardTranslation(KEYBOARD_PRESETS[presetName], normalized);
      return resolution.mode === 'passthrough';
    };

    // Trigger diagonal W+D on D-pad and SPACE, E, Q, ESC, C on action pad
    harness.dpad.dispatchEvent(createPositionedPointerEvent('pointerdown', 1, 195, 125));
    harness.dpad.dispatchEvent(createPositionedPointerEvent('pointermove', 1, 125, 195));
    harness.dpad.dispatchEvent(createPositionedPointerEvent('pointerup', 1, 125, 195));
    for (const keyId of ['space', 'e', 'q', 'escape', 'c']) {
      harness.buttons.get(keyId).dispatchEvent(createPointerEvent('pointerdown', 2));
      harness.buttons.get(keyId).dispatchEvent(createPointerEvent('pointerup', 2));
    }

    assert.ok(harness.dispatchedEvents.length >= 16);
    for (const event of harness.dispatchedEvents) {
      assert.equal(syntheticEvents.has(event), true, `Expected ${event.type}:${event.code} in syntheticEvents`);
      assert.equal(
        wouldPassThroughToEmulator('flechas', event),
        true,
        `Expected ${event.code} to bypass flechas preset remapper`,
      );
      assert.equal(
        wouldPassThroughToEmulator('azerty', event),
        true,
        `Expected ${event.code} to bypass azerty preset remapper`,
      );
    }

    // Verify physical keyboard events are STILL blocked/remapped as expected
    const physicalW = new MockKeyboardEvent('keydown', { key: 'w', code: 'KeyW', keyCode: 87 });
    const physicalA = new MockKeyboardEvent('keydown', { key: 'a', code: 'KeyA', keyCode: 65 });
    assert.equal(wouldPassThroughToEmulator('flechas', physicalW), false);
    assert.equal(wouldPassThroughToEmulator('azerty', physicalW), false);
    assert.equal(wouldPassThroughToEmulator('azerty', physicalA), false);
  });

  it('mounts #virtual-gamepad and #btn-exit-fullscreen inside #emulator-stage and targets stageEl for fullscreen', () => {
    const indexAstroPath = new URL('../src/pages/index.astro', import.meta.url).pathname;
    const source = readFileSync(indexAstroPath, 'utf8');

    const stageStart = source.indexOf('id="emulator-stage"');
    const statusIdx = source.indexOf('id="emu-status"');
    const gamepadIdx = source.indexOf('id="virtual-gamepad"');
    const exitBtnIdx = source.indexOf('id="btn-exit-fullscreen"');

    assert.ok(stageStart !== -1, 'Expected #emulator-stage');
    assert.ok(exitBtnIdx > stageStart && exitBtnIdx < statusIdx, 'Expected #btn-exit-fullscreen inside #emulator-stage');
    assert.ok(gamepadIdx > stageStart && gamepadIdx < statusIdx, 'Expected #virtual-gamepad inside #emulator-stage');
    assert.match(source, /const fullscreenTarget = stageEl \?\? screenEl;/, 'Expected fullscreen to target #emulator-stage');
    assert.match(source, /fullscreenTarget\.requestFullscreen/, 'Expected requestFullscreen() on #emulator-stage');
    assert.match(source, /onSyntheticEvent:\s*\(event\)\s*=>\s*\{\s*syntheticEvents\.add\(event\);/, 'Expected syntheticEvents wiring');
  });
});

function createAccessibleDpadGamepadHarness({ clickReleaseDelayMs = 20 } = {}) {
  const rect = { left: 100, top: 100, width: 120, height: 120 };
  const dpadTarget = new MockEventTarget();
  const dpadClasses = new Set();
  const capturedPointers = [];
  const thumb = { style: { transform: 'translate(0px, 0px)' } };

  const makeDirButton = (keyId) => {
    const target = new MockEventTarget();
    const classes = new Set();
    const attrs = new Map([['aria-pressed', 'false']]);
    return {
      dataset: { dpadKey: keyId, virtualKey: keyId },
      classes,
      attrs,
      classList: {
        add(token) {
          classes.add(token);
        },
        remove(token) {
          classes.delete(token);
        },
      },
      setAttribute(name, value) {
        attrs.set(name, String(value));
      },
      addEventListener: target.addEventListener.bind(target),
      removeEventListener: target.removeEventListener.bind(target),
      dispatchEvent: target.dispatchEvent.bind(target),
    };
  };

  const makeDiagIndicator = (dir) => {
    const classes = new Set();
    return {
      dataset: { dpadDir: dir },
      classes,
      classList: {
        add(token) {
          classes.add(token);
        },
        remove(token) {
          classes.delete(token);
        },
      },
    };
  };

  const dirButtons = {
    w: makeDirButton('w'),
    s: makeDirButton('s'),
    a: makeDirButton('a'),
    d: makeDirButton('d'),
  };

  const indicators = {
    ...dirButtons,
    nw: makeDiagIndicator('nw'),
    ne: makeDiagIndicator('ne'),
    sw: makeDiagIndicator('sw'),
    se: makeDiagIndicator('se'),
  };

  const dpad = {
    classes: dpadClasses,
    capturedPointers,
    thumb,
    indicators,
    classList: {
      add(token) {
        dpadClasses.add(token);
      },
      remove(token) {
        dpadClasses.delete(token);
      },
    },
    getBoundingClientRect: () => rect,
    querySelector(selector) {
      if (selector === '[data-dpad-thumb]') return thumb;
      return null;
    },
    querySelectorAll() {
      return Object.values(indicators);
    },
    setPointerCapture(pointerId) {
      capturedPointers.push(pointerId);
    },
    addEventListener: dpadTarget.addEventListener.bind(dpadTarget),
    removeEventListener: dpadTarget.removeEventListener.bind(dpadTarget),
    dispatchEvent: dpadTarget.dispatchEvent.bind(dpadTarget),
  };

  const actionKeys = ['space', 'e', 'q', 'escape', 'c', 'm'];
  const actionButtons = new Map();
  for (const keyId of actionKeys) {
    actionButtons.set(keyId, createMockButton(keyId));
  }

  const panelTarget = new MockEventTarget();
  const panel = {
    hidden: false,
    querySelector(selector) {
      if (selector === '[data-virtual-dpad]') return dpad;
      return null;
    },
    querySelectorAll(selector) {
      if (selector === '[data-virtual-key]') {
        return [...Object.values(dirButtons), ...actionButtons.values()];
      }
      return [];
    },
    addEventListener: panelTarget.addEventListener.bind(panelTarget),
    removeEventListener: panelTarget.removeEventListener.bind(panelTarget),
    dispatchEvent: panelTarget.dispatchEvent.bind(panelTarget),
  };

  const dispatchedEvents = [];
  const canvasTarget = {
    dispatchEvent(event) {
      dispatchedEvents.push(event);
      return true;
    },
  };

  const winTarget = new MockEventTarget();
  const win = {
    matchMedia: () => ({ matches: true }),
    navigator: { maxTouchPoints: 5 },
    addEventListener: winTarget.addEventListener.bind(winTarget),
    removeEventListener: winTarget.removeEventListener.bind(winTarget),
    dispatchEvent: winTarget.dispatchEvent.bind(winTarget),
  };

  const docTarget = new MockEventTarget();
  const doc = {
    hidden: false,
    addEventListener: docTarget.addEventListener.bind(docTarget),
    removeEventListener: docTarget.removeEventListener.bind(docTarget),
    dispatchEvent: docTarget.dispatchEvent.bind(docTarget),
  };

  const pressStartSources = [];
  const controller = createVirtualGamepadController({
    panel,
    getEventTarget: () => canvasTarget,
    onPressStart: (source) => {
      pressStartSources.push(source);
    },
    win,
    doc,
    storage: createMockStorage(),
    EventCtor: MockKeyboardEvent,
    clickReleaseDelayMs,
  });

  return {
    dpad,
    dirButtons,
    actionButtons,
    panel,
    dispatchedEvents,
    pressStartSources,
    win,
    doc,
    controller,
  };
}

describe('accessible keyboard and assistive-technology D-pad buttons', () => {
  it('activates D-pad directional buttons via Enter, Space, blur, and programmatic click while syncing aria-pressed', async () => {
    const harness = createAccessibleDpadGamepadHarness({ clickReleaseDelayMs: 15 });
    const { dirButtons } = harness;

    // Enter hold on W
    const enterDown = createKeyEvent('keydown', 'Enter');
    dirButtons.w.dispatchEvent(enterDown);
    assert.equal(enterDown.defaultPrevented, true);
    assert.equal(enterDown.propagationStopped, true);
    assert.equal(dirButtons.w.attrs.get('aria-pressed'), 'true');
    assert.equal(dirButtons.w.classes.has('is-active'), true);
    assert.equal(dirButtons.s.attrs.get('aria-pressed'), 'false');
    assert.deepEqual(harness.controller.getActiveKeyIds(), ['w']);

    dirButtons.w.dispatchEvent(createKeyEvent('keyup', 'Enter'));
    assert.equal(dirButtons.w.attrs.get('aria-pressed'), 'false');
    assert.equal(dirButtons.w.classes.has('is-active'), false);
    assert.deepEqual(harness.controller.getActiveKeyIds(), []);

    // Space hold on A released via blur
    dirButtons.a.dispatchEvent(createKeyEvent('keydown', ' '));
    assert.equal(dirButtons.a.attrs.get('aria-pressed'), 'true');
    assert.equal(dirButtons.a.classes.has('is-active'), true);
    dirButtons.a.dispatchEvent({ type: 'blur' });
    assert.equal(dirButtons.a.attrs.get('aria-pressed'), 'false');
    assert.equal(dirButtons.a.classes.has('is-active'), false);
    assert.deepEqual(harness.controller.getActiveKeyIds(), []);

    // Programmatic click (switch / screen reader) on S
    dirButtons.s.dispatchEvent({ type: 'click' });
    assert.equal(dirButtons.s.attrs.get('aria-pressed'), 'true');
    assert.equal(dirButtons.s.classes.has('is-active'), true);
    assert.deepEqual(harness.controller.getActiveKeyIds(), ['s']);

    await new Promise((resolve) => setTimeout(resolve, 40));
    assert.equal(dirButtons.s.attrs.get('aria-pressed'), 'false');
    assert.equal(dirButtons.s.classes.has('is-active'), false);
    assert.deepEqual(harness.controller.getActiveKeyIds(), []);

    // Legacy 'Spacebar' on D
    dirButtons.d.dispatchEvent(createKeyEvent('keydown', 'Spacebar'));
    assert.equal(dirButtons.d.attrs.get('aria-pressed'), 'true');
    dirButtons.d.dispatchEvent(createKeyEvent('keyup', 'Spacebar'));
    assert.equal(dirButtons.d.attrs.get('aria-pressed'), 'false');

    assert.deepEqual(
      harness.dispatchedEvents.map((e) => `${e.type}:${e.code}`),
      [
        'keydown:KeyW',
        'keyup:KeyW',
        'keydown:KeyA',
        'keyup:KeyA',
        'keydown:KeyS',
        'keyup:KeyS',
        'keydown:KeyD',
        'keyup:KeyD',
      ],
    );
    assert.deepEqual(harness.pressStartSources, ['keyboard', 'keyboard', 'click', 'keyboard']);
  });

  it('skips per-button pointer listeners on D-pad buttons and keeps aria-pressed synced across simultaneous pointer sliding and keyboard holds', () => {
    const harness = createAccessibleDpadGamepadHarness();
    const { dpad, dirButtons, actionButtons } = harness;

    // Direct pointerdown on a D-pad button must NOT be handled by per-button listeners
    const directPtr = createPointerEvent('pointerdown', 77);
    dirButtons.w.dispatchEvent(directPtr);
    assert.equal(directPtr.defaultPrevented, false);
    assert.deepEqual(harness.controller.getActiveKeyIds(), []);
    assert.equal(dirButtons.w.attrs.get('aria-pressed'), 'false');

    // Hold W via keyboard, then slide pointer to NE (W + D) on dpadEl
    dirButtons.w.dispatchEvent(createKeyEvent('keydown', 'Enter'));
    assert.equal(dirButtons.w.attrs.get('aria-pressed'), 'true');
    assert.deepEqual(harness.controller.getActiveKeyIds(), ['w']);

    dpad.dispatchEvent(createPositionedPointerEvent('pointerdown', 1, 195, 125));
    assert.deepEqual(harness.controller.getActiveKeyIds().sort(), ['d', 'w']);
    assert.equal(dirButtons.w.attrs.get('aria-pressed'), 'true');
    assert.equal(dirButtons.d.attrs.get('aria-pressed'), 'true');
    assert.equal(dpad.indicators.ne.classes.has('is-active'), true);

    // Multi-touch action button SPACE works independently alongside D-pad
    actionButtons.get('space').dispatchEvent(createPointerEvent('pointerdown', 2));
    assert.deepEqual(harness.controller.getActiveKeyIds().sort(), ['d', 'space', 'w']);
    actionButtons.get('space').dispatchEvent(createPointerEvent('pointerup', 2));

    // Release pointer on D-pad -> D releases, but W stays pressed because keyboard hold is still active
    dpad.dispatchEvent(createPositionedPointerEvent('pointerup', 1, 195, 125));
    assert.deepEqual(harness.controller.getActiveKeyIds(), ['w']);
    assert.equal(dirButtons.d.attrs.get('aria-pressed'), 'false');
    assert.equal(dirButtons.d.classes.has('is-active'), false);
    assert.equal(dirButtons.w.attrs.get('aria-pressed'), 'true');
    assert.equal(dirButtons.w.classes.has('is-active'), true);

    // Release keyboard hold on W -> W finally releases
    dirButtons.w.dispatchEvent(createKeyEvent('keyup', 'Enter'));
    assert.deepEqual(harness.controller.getActiveKeyIds(), []);
    assert.equal(dirButtons.w.attrs.get('aria-pressed'), 'false');
    assert.equal(dirButtons.w.classes.has('is-active'), false);

    assert.deepEqual(
      harness.dispatchedEvents.map((e) => `${e.type}:${e.code}`),
      [
        'keydown:KeyW',
        'keydown:KeyD',
        'keydown:Space',
        'keyup:Space',
        'keyup:KeyD',
        'keyup:KeyW',
      ],
    );
  });

  it('resets aria-pressed to false on all D-pad directional buttons on releaseAllKeys / hide', () => {
    const harness = createAccessibleDpadGamepadHarness();
    const { dpad, dirButtons } = harness;

    dirButtons.w.dispatchEvent(createKeyEvent('keydown', ' '));
    dpad.dispatchEvent(createPositionedPointerEvent('pointerdown', 5, 195, 160));
    assert.equal(dirButtons.w.attrs.get('aria-pressed'), 'true');
    assert.equal(dirButtons.d.attrs.get('aria-pressed'), 'true');

    harness.controller.setVisible(false);
    assert.deepEqual(harness.controller.getActiveKeyIds(), []);
    assert.equal(dirButtons.w.attrs.get('aria-pressed'), 'false');
    assert.equal(dirButtons.d.attrs.get('aria-pressed'), 'false');
    assert.equal(dirButtons.w.classes.has('is-active'), false);
    assert.equal(dirButtons.d.classes.has('is-active'), false);
  });

  it('renders four native accessible directional buttons inside [data-virtual-dpad] in index.astro', () => {
    const indexAstroPath = new URL('../src/pages/index.astro', import.meta.url).pathname;
    const source = readFileSync(indexAstroPath, 'utf8');

    const dpadStart = source.indexOf('data-virtual-dpad');
    const actionPadStart = source.indexOf('class="action-pad"');
    assert.ok(dpadStart !== -1 && actionPadStart > dpadStart, 'Expected [data-virtual-dpad] before .action-pad');

    const dpadMarkup = source.slice(dpadStart, actionPadStart);
    const expectedButtons = [
      { key: 'w', label: 'Arriba (W)' },
      { key: 's', label: 'Abajo (S)' },
      { key: 'a', label: 'Izquierda (A)' },
      { key: 'd', label: 'Derecha (D)' },
    ];

    for (const { key, label } of expectedButtons) {
      const btnMatch = dpadMarkup.match(
        new RegExp(`<button\\b[^>]*data-dpad-key="${key}"[^>]*>`, 's'),
      );
      assert.ok(btnMatch, `Expected native <button> for data-dpad-key="${key}"`);
      const openTag = btnMatch[0];
      assert.match(openTag, /type="button"/, `Expected type="button" on ${key}`);
      assert.match(openTag, new RegExp(`data-virtual-key="${key}"`), `Expected data-virtual-key="${key}"`);
      assert.match(openTag, new RegExp(`aria-label="${label.replace(/[()]/g, '\\$&')}"`), `Expected aria-label="${label}"`);
      assert.match(openTag, /aria-pressed="false"/, `Expected aria-pressed="false" on ${key}`);
      assert.doesNotMatch(openTag, /aria-hidden="true"/, `Directional button ${key} must not be aria-hidden`);
    }

    const arrowSvgs = dpadMarkup.match(/<svg class="dpad-arrow"[^>]*>/g) ?? [];
    assert.equal(arrowSvgs.length, 4, 'Expected 4 directional arrow SVGs');
    for (const svgTag of arrowSvgs) {
      assert.match(svgTag, /aria-hidden="true"/, 'Expected decorative .dpad-arrow SVG to be aria-hidden="true"');
    }
  });
});

function createMockAimPad(rect = { left: 260, top: 100, width: 120, height: 120 }) {
  const target = new MockEventTarget();
  const classes = new Set();
  const capturedPointers = [];
  const thumb = { style: { transform: 'translate(0px, 0px)' } };

  const makeIndicator = (dataset) => {
    const indClasses = new Set();
    return {
      dataset,
      classes: indClasses,
      classList: {
        add(token) {
          indClasses.add(token);
        },
        remove(token) {
          indClasses.delete(token);
        },
      },
    };
  };

  const indicators = {
    arrowup: makeIndicator({ aimKey: 'arrowup', aimDir: 'n' }),
    arrowdown: makeIndicator({ aimKey: 'arrowdown', aimDir: 's' }),
    arrowleft: makeIndicator({ aimKey: 'arrowleft', aimDir: 'w' }),
    arrowright: makeIndicator({ aimKey: 'arrowright', aimDir: 'e' }),
  };

  return {
    classes,
    capturedPointers,
    thumb,
    indicators,
    classList: {
      add(token) {
        classes.add(token);
      },
      remove(token) {
        classes.delete(token);
      },
    },
    getBoundingClientRect() {
      return rect;
    },
    querySelector(selector) {
      if (selector === '[data-aim-thumb]') return thumb;
      return null;
    },
    querySelectorAll() {
      return Object.values(indicators);
    },
    setPointerCapture(pointerId) {
      capturedPointers.push(pointerId);
    },
    addEventListener: target.addEventListener.bind(target),
    removeEventListener: target.removeEventListener.bind(target),
    dispatchEvent: target.dispatchEvent.bind(target),
  };
}

function createTwinStickHarness({ onSyntheticEvent } = {}) {
  const dpad = createMockDpad({ left: 40, top: 100, width: 120, height: 120 });
  const aimPad = createMockAimPad({ left: 260, top: 100, width: 120, height: 120 });
  const actionKeys = ['space', 'e', 'q', 'escape', 'c', 'm'];
  const buttons = new Map();
  for (const keyId of actionKeys) {
    buttons.set(keyId, createMockButton(keyId));
  }

  const panelTarget = new MockEventTarget();
  const panel = {
    hidden: false,
    querySelector(selector) {
      if (selector === '[data-virtual-dpad]') return dpad;
      if (selector === '[data-virtual-aim-pad]') return aimPad;
      return null;
    },
    querySelectorAll() {
      return Array.from(buttons.values());
    },
    addEventListener: panelTarget.addEventListener.bind(panelTarget),
    removeEventListener: panelTarget.removeEventListener.bind(panelTarget),
    dispatchEvent: panelTarget.dispatchEvent.bind(panelTarget),
  };

  const dispatchedEvents = [];
  const canvasTarget = {
    dispatchEvent(event) {
      dispatchedEvents.push(event);
      return true;
    },
  };

  const winTarget = new MockEventTarget();
  const win = {
    matchMedia: () => ({ matches: true }),
    navigator: { maxTouchPoints: 5 },
    addEventListener: winTarget.addEventListener.bind(winTarget),
    removeEventListener: winTarget.removeEventListener.bind(winTarget),
    dispatchEvent: winTarget.dispatchEvent.bind(winTarget),
  };

  const docTarget = new MockEventTarget();
  const doc = {
    hidden: false,
    addEventListener: docTarget.addEventListener.bind(docTarget),
    removeEventListener: docTarget.removeEventListener.bind(docTarget),
    dispatchEvent: docTarget.dispatchEvent.bind(docTarget),
  };

  const controller = createVirtualGamepadController({
    panel,
    getEventTarget: () => canvasTarget,
    onSyntheticEvent,
    win,
    doc,
    storage: createMockStorage(),
    EventCtor: MockKeyboardEvent,
  });

  return { dpad, aimPad, buttons, panel, dispatchedEvents, win, doc, controller };
}

describe('resolveAimPadDirection', () => {
  it('resolves 4 cardinal sectors, snaps near diagonals, and releases inside deadzone', () => {
    const r = 60;
    // Center deadzone (< 0.22 * 60 = 13.2)
    assert.equal(resolveAimPadDirection(0, 0, r).key, null);
    assert.equal(resolveAimPadDirection(6, -6, r).active, false);
    assert.equal(resolveAimPadDirection(NaN, 10, r).key, null);
    assert.equal(resolveAimPadDirection(10, 10, 0).key, null);

    // 4 cardinal sectors
    assert.equal(resolveAimPadDirection(0, -40, r).key, 'arrowup');
    assert.equal(resolveAimPadDirection(0, -40, r).direction, 'n');
    assert.equal(resolveAimPadDirection(40, 0, r).key, 'arrowright');
    assert.equal(resolveAimPadDirection(40, 0, r).direction, 'e');
    assert.equal(resolveAimPadDirection(0, 40, r).key, 'arrowdown');
    assert.equal(resolveAimPadDirection(0, 40, r).direction, 's');
    assert.equal(resolveAimPadDirection(-40, 0, r).key, 'arrowleft');
    assert.equal(resolveAimPadDirection(-40, 0, r).direction, 'w');

    // Off-axis vectors snap cleanly to the nearest cardinal direction
    assert.equal(resolveAimPadDirection(30, -20, r).key, 'arrowright');
    assert.equal(resolveAimPadDirection(20, -30, r).key, 'arrowup');
    assert.equal(resolveAimPadDirection(-20, 30, r).key, 'arrowdown');
    assert.equal(resolveAimPadDirection(-30, 20, r).key, 'arrowleft');

    // Thumb coordinates are clamped to radius * 0.48
    const farRight = resolveAimPadDirection(200, 0, r);
    assert.ok(Math.abs(farRight.thumbX - r * 0.48) < 0.001);
    assert.equal(farRight.thumbY, 0);
  });
});

describe('twin-stick multi-pointer isolation and 4-way aim pad lifecycle', () => {
  it('dispatches concurrent movement (WASD) and 4-way aim (Arrow) events with independent pointer IDs', () => {
    const harness = createTwinStickHarness();
    // D-pad center: (100, 160), Aim pad center: (320, 160), radius: 60
    const { dpad, aimPad, buttons } = harness;

    // Left thumb moves North-West (W + A) on pointer 1
    dpad.dispatchEvent(createPositionedPointerEvent('pointerdown', 1, 65, 125));
    assert.deepEqual(harness.controller.getActiveKeyIds().sort(), ['a', 'w']);

    // Right thumb aims Right (ArrowRight) on pointer 2 while moving
    aimPad.dispatchEvent(createPositionedPointerEvent('pointerdown', 2, 360, 160));
    assert.deepEqual(harness.controller.getActiveKeyIds().sort(), ['a', 'arrowright', 'w']);
    assert.equal(aimPad.classes.has('is-active'), true);
    assert.equal(aimPad.indicators.arrowright.classes.has('is-active'), true);
    assert.equal(aimPad.indicators.arrowup.classes.has('is-active'), false);

    // Right thumb slides Up (ArrowUp) while left thumb stays on W + A
    aimPad.dispatchEvent(createPositionedPointerEvent('pointermove', 2, 320, 115));
    assert.deepEqual(harness.controller.getActiveKeyIds().sort(), ['a', 'arrowup', 'w']);
    assert.equal(aimPad.indicators.arrowup.classes.has('is-active'), true);
    assert.equal(aimPad.indicators.arrowright.classes.has('is-active'), false);

    // Extra finger taps Dash (Q) on pointer 3
    buttons.get('q').dispatchEvent(createPointerEvent('pointerdown', 3));
    assert.deepEqual(harness.controller.getActiveKeyIds().sort(), ['a', 'arrowup', 'q', 'w']);

    // Release aim pad (pointer 2) — movement and Q remain held
    aimPad.dispatchEvent(createPositionedPointerEvent('pointerup', 2, 320, 115));
    assert.deepEqual(harness.controller.getActiveKeyIds().sort(), ['a', 'q', 'w']);
    assert.equal(aimPad.classes.has('is-active'), false);
    assert.equal(aimPad.indicators.arrowup.classes.has('is-active'), false);
    assert.equal(aimPad.thumb.style.transform, 'translate(0px, 0px)');

    // Re-engage aim pad Down (pointer 4) then blur window — all keys release cleanly
    aimPad.dispatchEvent(createPositionedPointerEvent('pointerdown', 4, 320, 205));
    assert.deepEqual(harness.controller.getActiveKeyIds().sort(), ['a', 'arrowdown', 'q', 'w']);

    harness.win.dispatchEvent({ type: 'blur' });
    assert.deepEqual(harness.controller.getActiveKeyIds(), []);
    assert.equal(dpad.classes.has('is-active'), false);
    assert.equal(aimPad.classes.has('is-active'), false);
    assert.equal(aimPad.indicators.arrowdown.classes.has('is-active'), false);

    const arrowEvents = harness.dispatchedEvents
      .filter((e) => e.code.startsWith('Arrow'))
      .map((e) => `${e.type}:${e.code}`);
    assert.deepEqual(arrowEvents, [
      'keydown:ArrowRight',
      'keyup:ArrowRight',
      'keydown:ArrowUp',
      'keyup:ArrowUp',
      'keydown:ArrowDown',
      'keyup:ArrowDown',
    ]);
  });

  it('releases aim pad keys on pointercancel, pagehide, visibilitychange, and fullscreenchange', () => {
    const harness = createTwinStickHarness();
    const { aimPad } = harness;

    // pointercancel
    aimPad.dispatchEvent(createPositionedPointerEvent('pointerdown', 10, 280, 160));
    assert.deepEqual(harness.controller.getActiveKeyIds(), ['arrowleft']);
    aimPad.dispatchEvent(createPositionedPointerEvent('pointercancel', 10, 280, 160));
    assert.deepEqual(harness.controller.getActiveKeyIds(), []);

    // pagehide
    aimPad.dispatchEvent(createPositionedPointerEvent('pointerdown', 11, 320, 120));
    assert.deepEqual(harness.controller.getActiveKeyIds(), ['arrowup']);
    harness.win.dispatchEvent({ type: 'pagehide' });
    assert.deepEqual(harness.controller.getActiveKeyIds(), []);

    // visibilitychange (hidden)
    aimPad.dispatchEvent(createPositionedPointerEvent('pointerdown', 12, 360, 160));
    assert.deepEqual(harness.controller.getActiveKeyIds(), ['arrowright']);
    harness.doc.hidden = true;
    harness.doc.dispatchEvent({ type: 'visibilitychange' });
    assert.deepEqual(harness.controller.getActiveKeyIds(), []);
    harness.doc.hidden = false;

    // fullscreenchange
    aimPad.dispatchEvent(createPositionedPointerEvent('pointerdown', 13, 320, 200));
    assert.deepEqual(harness.controller.getActiveKeyIds(), ['arrowdown']);
    harness.doc.dispatchEvent({ type: 'fullscreenchange' });
    assert.deepEqual(harness.controller.getActiveKeyIds(), []);
  });
});

function createAccessibleAimPadGamepadHarness({ clickReleaseDelayMs = 20 } = {}) {
  const rect = { left: 260, top: 100, width: 120, height: 120 };
  const aimPadTarget = new MockEventTarget();
  const aimPadClasses = new Set();
  const capturedPointers = [];
  const thumb = { style: { transform: 'translate(0px, 0px)' } };

  const makeAimButton = (keyId, aimDir) => {
    const target = new MockEventTarget();
    const classes = new Set();
    const attrs = new Map([['aria-pressed', 'false']]);
    return {
      dataset: { aimKey: keyId, aimDir, virtualKey: keyId },
      classes,
      attrs,
      classList: {
        add(token) {
          classes.add(token);
        },
        remove(token) {
          classes.delete(token);
        },
      },
      setAttribute(name, value) {
        attrs.set(name, String(value));
      },
      addEventListener: target.addEventListener.bind(target),
      removeEventListener: target.removeEventListener.bind(target),
      dispatchEvent: target.dispatchEvent.bind(target),
    };
  };

  const aimButtons = {
    arrowup: makeAimButton('arrowup', 'n'),
    arrowdown: makeAimButton('arrowdown', 's'),
    arrowleft: makeAimButton('arrowleft', 'w'),
    arrowright: makeAimButton('arrowright', 'e'),
  };

  const aimPad = {
    classes: aimPadClasses,
    capturedPointers,
    thumb,
    indicators: aimButtons,
    classList: {
      add(token) {
        aimPadClasses.add(token);
      },
      remove(token) {
        aimPadClasses.delete(token);
      },
    },
    getBoundingClientRect: () => rect,
    querySelector(selector) {
      if (selector === '[data-aim-thumb]') return thumb;
      return null;
    },
    querySelectorAll() {
      return Object.values(aimButtons);
    },
    setPointerCapture(pointerId) {
      capturedPointers.push(pointerId);
    },
    addEventListener: aimPadTarget.addEventListener.bind(aimPadTarget),
    removeEventListener: aimPadTarget.removeEventListener.bind(aimPadTarget),
    dispatchEvent: aimPadTarget.dispatchEvent.bind(aimPadTarget),
  };

  const actionKeys = ['space', 'e', 'q', 'escape', 'c', 'm'];
  const actionButtons = new Map();
  for (const keyId of actionKeys) {
    actionButtons.set(keyId, createMockButton(keyId));
  }

  const panelTarget = new MockEventTarget();
  const panel = {
    hidden: false,
    querySelector(selector) {
      if (selector === '[data-virtual-aim-pad]') return aimPad;
      return null;
    },
    querySelectorAll(selector) {
      if (selector === '[data-virtual-key]') {
        return [...Object.values(aimButtons), ...actionButtons.values()];
      }
      return [];
    },
    addEventListener: panelTarget.addEventListener.bind(panelTarget),
    removeEventListener: panelTarget.removeEventListener.bind(panelTarget),
    dispatchEvent: panelTarget.dispatchEvent.bind(panelTarget),
  };

  const dispatchedEvents = [];
  const canvasTarget = {
    dispatchEvent(event) {
      dispatchedEvents.push(event);
      return true;
    },
  };

  const winTarget = new MockEventTarget();
  const win = {
    matchMedia: () => ({ matches: true }),
    navigator: { maxTouchPoints: 5 },
    addEventListener: winTarget.addEventListener.bind(winTarget),
    removeEventListener: winTarget.removeEventListener.bind(winTarget),
    dispatchEvent: winTarget.dispatchEvent.bind(winTarget),
  };

  const docTarget = new MockEventTarget();
  const doc = {
    hidden: false,
    addEventListener: docTarget.addEventListener.bind(docTarget),
    removeEventListener: docTarget.removeEventListener.bind(docTarget),
    dispatchEvent: docTarget.dispatchEvent.bind(docTarget),
  };

  const pressStartSources = [];
  const controller = createVirtualGamepadController({
    panel,
    getEventTarget: () => canvasTarget,
    onPressStart: (source) => {
      pressStartSources.push(source);
    },
    win,
    doc,
    storage: createMockStorage(),
    EventCtor: MockKeyboardEvent,
    clickReleaseDelayMs,
  });

  return {
    aimPad,
    aimButtons,
    actionButtons,
    panel,
    dispatchedEvents,
    pressStartSources,
    win,
    doc,
    controller,
  };
}

describe('accessible keyboard and assistive-technology aim pad buttons', () => {
  it('activates aim pad directional buttons via Enter, Space, legacy Spacebar, blur, and programmatic click while syncing aria-pressed', async () => {
    const harness = createAccessibleAimPadGamepadHarness({ clickReleaseDelayMs: 15 });
    const { aimButtons } = harness;

    // Enter hold on ArrowUp
    const enterDown = createKeyEvent('keydown', 'Enter');
    aimButtons.arrowup.dispatchEvent(enterDown);
    assert.equal(enterDown.defaultPrevented, true);
    assert.equal(enterDown.propagationStopped, true);
    assert.equal(aimButtons.arrowup.attrs.get('aria-pressed'), 'true');
    assert.equal(aimButtons.arrowup.classes.has('is-active'), true);
    assert.equal(aimButtons.arrowdown.attrs.get('aria-pressed'), 'false');
    assert.deepEqual(harness.controller.getActiveKeyIds(), ['arrowup']);

    aimButtons.arrowup.dispatchEvent(createKeyEvent('keyup', 'Enter'));
    assert.equal(aimButtons.arrowup.attrs.get('aria-pressed'), 'false');
    assert.equal(aimButtons.arrowup.classes.has('is-active'), false);
    assert.deepEqual(harness.controller.getActiveKeyIds(), []);

    // Space hold on ArrowLeft released via blur
    aimButtons.arrowleft.dispatchEvent(createKeyEvent('keydown', ' '));
    assert.equal(aimButtons.arrowleft.attrs.get('aria-pressed'), 'true');
    assert.equal(aimButtons.arrowleft.classes.has('is-active'), true);
    aimButtons.arrowleft.dispatchEvent({ type: 'blur' });
    assert.equal(aimButtons.arrowleft.attrs.get('aria-pressed'), 'false');
    assert.equal(aimButtons.arrowleft.classes.has('is-active'), false);
    assert.deepEqual(harness.controller.getActiveKeyIds(), []);

    // Programmatic click (switch / screen reader) on ArrowDown
    aimButtons.arrowdown.dispatchEvent({ type: 'click' });
    assert.equal(aimButtons.arrowdown.attrs.get('aria-pressed'), 'true');
    assert.equal(aimButtons.arrowdown.classes.has('is-active'), true);
    assert.deepEqual(harness.controller.getActiveKeyIds(), ['arrowdown']);

    await new Promise((resolve) => setTimeout(resolve, 40));
    assert.equal(aimButtons.arrowdown.attrs.get('aria-pressed'), 'false');
    assert.equal(aimButtons.arrowdown.classes.has('is-active'), false);
    assert.deepEqual(harness.controller.getActiveKeyIds(), []);

    // Legacy 'Spacebar' on ArrowRight
    aimButtons.arrowright.dispatchEvent(createKeyEvent('keydown', 'Spacebar'));
    assert.equal(aimButtons.arrowright.attrs.get('aria-pressed'), 'true');
    aimButtons.arrowright.dispatchEvent(createKeyEvent('keyup', 'Spacebar'));
    assert.equal(aimButtons.arrowright.attrs.get('aria-pressed'), 'false');

    assert.deepEqual(
      harness.dispatchedEvents.map((e) => `${e.type}:${e.code}`),
      [
        'keydown:ArrowUp',
        'keyup:ArrowUp',
        'keydown:ArrowLeft',
        'keyup:ArrowLeft',
        'keydown:ArrowDown',
        'keyup:ArrowDown',
        'keydown:ArrowRight',
        'keyup:ArrowRight',
      ],
    );
    assert.deepEqual(harness.pressStartSources, ['keyboard', 'keyboard', 'click', 'keyboard']);
  });

  it('skips per-button pointer listeners on aim pad buttons and keeps aria-pressed synced across simultaneous pointer sliding and keyboard holds', () => {
    const harness = createAccessibleAimPadGamepadHarness();
    const { aimPad, aimButtons } = harness;

    // Direct pointerdown on an aim pad button must NOT be handled by per-button listeners
    const directPtr = createPointerEvent('pointerdown', 77);
    aimButtons.arrowup.dispatchEvent(directPtr);
    assert.equal(directPtr.defaultPrevented, false);
    assert.deepEqual(harness.controller.getActiveKeyIds(), []);
    assert.equal(aimButtons.arrowup.attrs.get('aria-pressed'), 'false');

    // Hold ArrowUp via keyboard, then slide pointer to Right (360, 160) on aimPadEl (center 320, 160)
    aimButtons.arrowup.dispatchEvent(createKeyEvent('keydown', 'Enter'));
    assert.equal(aimButtons.arrowup.attrs.get('aria-pressed'), 'true');
    assert.deepEqual(harness.controller.getActiveKeyIds(), ['arrowup']);

    aimPad.dispatchEvent(createPositionedPointerEvent('pointerdown', 1, 360, 160));
    assert.deepEqual(harness.controller.getActiveKeyIds().sort(), ['arrowright', 'arrowup']);
    assert.equal(aimButtons.arrowup.attrs.get('aria-pressed'), 'true');
    assert.equal(aimButtons.arrowright.attrs.get('aria-pressed'), 'true');

    // Slide pointer onto ArrowUp (320, 115) so both keyboard and pointer hold ArrowUp
    aimPad.dispatchEvent(createPositionedPointerEvent('pointermove', 1, 320, 115));
    assert.deepEqual(harness.controller.getActiveKeyIds(), ['arrowup']);
    assert.equal(aimButtons.arrowright.attrs.get('aria-pressed'), 'false');
    assert.equal(aimButtons.arrowright.classes.has('is-active'), false);
    assert.equal(aimButtons.arrowup.attrs.get('aria-pressed'), 'true');
    assert.equal(aimButtons.arrowup.classes.has('is-active'), true);

    // Release pointer on aim pad -> ArrowUp stays pressed because keyboard hold is still active
    aimPad.dispatchEvent(createPositionedPointerEvent('pointerup', 1, 320, 115));
    assert.deepEqual(harness.controller.getActiveKeyIds(), ['arrowup']);
    assert.equal(aimButtons.arrowup.attrs.get('aria-pressed'), 'true');
    assert.equal(aimButtons.arrowup.classes.has('is-active'), true);

    // Release keyboard hold on ArrowUp -> ArrowUp finally releases
    aimButtons.arrowup.dispatchEvent(createKeyEvent('keyup', 'Enter'));
    assert.deepEqual(harness.controller.getActiveKeyIds(), []);
    assert.equal(aimButtons.arrowup.attrs.get('aria-pressed'), 'false');
    assert.equal(aimButtons.arrowup.classes.has('is-active'), false);

    assert.deepEqual(
      harness.dispatchedEvents.map((e) => `${e.type}:${e.code}`),
      [
        'keydown:ArrowUp',
        'keydown:ArrowRight',
        'keyup:ArrowRight',
        'keyup:ArrowUp',
      ],
    );
  });

  it('resets aria-pressed to false on all aim pad directional buttons on releaseAllKeys / hide', () => {
    const harness = createAccessibleAimPadGamepadHarness();
    const { aimPad, aimButtons } = harness;

    aimButtons.arrowup.dispatchEvent(createKeyEvent('keydown', ' '));
    aimPad.dispatchEvent(createPositionedPointerEvent('pointerdown', 5, 360, 160));
    assert.equal(aimButtons.arrowup.attrs.get('aria-pressed'), 'true');
    assert.equal(aimButtons.arrowright.attrs.get('aria-pressed'), 'true');

    harness.controller.setVisible(false);
    assert.deepEqual(harness.controller.getActiveKeyIds(), []);
    assert.equal(aimButtons.arrowup.attrs.get('aria-pressed'), 'false');
    assert.equal(aimButtons.arrowright.attrs.get('aria-pressed'), 'false');
    assert.equal(aimButtons.arrowup.classes.has('is-active'), false);
    assert.equal(aimButtons.arrowright.classes.has('is-active'), false);
  });

  it('renders four native accessible directional buttons inside [data-virtual-aim-pad] in index.astro', () => {
    const indexAstroPath = new URL('../src/pages/index.astro', import.meta.url).pathname;
    const source = readFileSync(indexAstroPath, 'utf8');

    const aimPadStart = source.indexOf('data-virtual-aim-pad');
    const classicWrapStart = source.indexOf('data-classic-fire-wrap');
    assert.ok(
      aimPadStart !== -1 && classicWrapStart > aimPadStart,
      'Expected [data-virtual-aim-pad] before [data-classic-fire-wrap]',
    );

    const aimPadMarkup = source.slice(aimPadStart, classicWrapStart);
    const expectedButtons = [
      { key: 'arrowup', dir: 'n', i18nKey: 'vpad.aimUpAria', label: 'Apuntar y disparar arriba' },
      { key: 'arrowdown', dir: 's', i18nKey: 'vpad.aimDownAria', label: 'Apuntar y disparar abajo' },
      { key: 'arrowleft', dir: 'w', i18nKey: 'vpad.aimLeftAria', label: 'Apuntar y disparar izquierda' },
      { key: 'arrowright', dir: 'e', i18nKey: 'vpad.aimRightAria', label: 'Apuntar y disparar derecha' },
    ];

    for (const { key, dir, i18nKey, label } of expectedButtons) {
      const btnMatch = aimPadMarkup.match(
        new RegExp(`<button\\b[^>]*data-aim-key="${key}"[^>]*>`, 's'),
      );
      assert.ok(btnMatch, `Expected native <button> for data-aim-key="${key}"`);
      const openTag = btnMatch[0];
      assert.match(openTag, /type="button"/, `Expected type="button" on ${key}`);
      assert.match(openTag, new RegExp(`data-aim-dir="${dir}"`), `Expected data-aim-dir="${dir}"`);
      assert.match(openTag, new RegExp(`data-virtual-key="${key}"`), `Expected data-virtual-key="${key}"`);
      assert.match(openTag, new RegExp(`aria-label="${label}"`), `Expected aria-label="${label}"`);
      assert.match(openTag, new RegExp(`data-i18n-aria="${i18nKey.replace('.', '\\.')}"`), `Expected data-i18n-aria="${i18nKey}"`);
      assert.match(openTag, /aria-pressed="false"/, `Expected aria-pressed="false" on ${key}`);
      assert.doesNotMatch(openTag, /aria-hidden="true"/, `Aim button ${key} must not be aria-hidden`);
    }

    const arrowSvgs = aimPadMarkup.match(/<svg class="dpad-arrow"[^>]*>/g) ?? [];
    assert.equal(arrowSvgs.length, 4, 'Expected 4 aim pad arrow SVGs');
    for (const svgTag of arrowSvgs) {
      assert.match(svgTag, /aria-hidden="true"/, 'Expected decorative .dpad-arrow SVG to be aria-hidden="true"');
    }
  });
});

describe('touch layout preference serialization and panel application', () => {
  it('clamps opacity (35-100) and scale (80-125) and round-trips through storage', () => {
    assert.deepEqual(createDefaultTouchLayoutConfig(), {
      opacity: DEFAULT_TOUCH_OPACITY,
      scale: DEFAULT_TOUCH_SCALE,
      aimMode: DEFAULT_TOUCH_AIM_MODE,
    });

    assert.equal(clampTouchOpacity(10), 35);
    assert.equal(clampTouchOpacity(150), 100);
    assert.equal(clampTouchOpacity(Number.NaN), DEFAULT_TOUCH_OPACITY);

    assert.equal(clampTouchScale(40), 80);
    assert.equal(clampTouchScale(200), 125);
    assert.equal(clampTouchScale(Number.NaN), DEFAULT_TOUCH_SCALE);

    const serialized = serializeTouchLayoutConfig({ opacity: 60, scale: 115, aimMode: 'classic' });
    assert.deepEqual(parseTouchLayoutConfig(serialized), {
      opacity: 60,
      scale: 115,
      aimMode: 'classic',
    });

    const storage = createMockStorage();
    writeTouchLayoutConfig({ opacity: 50, scale: 90, aimMode: 'classic' }, storage);
    assert.ok(storage.getItem(TOUCH_LAYOUT_STORAGE_KEY));
    assert.deepEqual(readTouchLayoutConfig(storage), {
      opacity: 50,
      scale: 90,
      aimMode: 'classic',
    });
  });

  it('falls back safely on corrupted JSON or throwing storage', () => {
    assert.deepEqual(parseTouchLayoutConfig('not-json'), createDefaultTouchLayoutConfig());
    assert.deepEqual(parseTouchLayoutConfig(null), createDefaultTouchLayoutConfig());
    assert.deepEqual(
      parseTouchLayoutConfig(JSON.stringify({ opacity: 999, scale: -5, aimMode: 'unknown' })),
      { opacity: 100, scale: 80, aimMode: 'twin-stick' },
    );

    const throwingStorage = {
      getItem() {
        throw new Error('SecurityError');
      },
      setItem() {
        throw new Error('QuotaExceededError');
      },
    };
    assert.deepEqual(readTouchLayoutConfig(throwingStorage), createDefaultTouchLayoutConfig());
    assert.doesNotThrow(() =>
      writeTouchLayoutConfig({ opacity: 70, scale: 110, aimMode: 'classic' }, throwingStorage),
    );
  });

  it('applies CSS custom properties and toggles aim pad vs classic fire button on panel', () => {
    const props = new Map();
    const aimPadNode = { hidden: false };
    const classicWrapNode = { hidden: true };
    const panel = {
      dataset: {},
      style: {
        setProperty(name, value) {
          props.set(name, value);
        },
      },
      querySelector(selector) {
        if (selector === '[data-virtual-aim-pad]') return aimPadNode;
        if (selector === '[data-classic-fire-wrap]') return classicWrapNode;
        return null;
      },
    };

    applyTouchLayoutToPanel(panel, { opacity: 65, scale: 120, aimMode: 'classic' });
    assert.equal(props.get('--vgp-opacity'), '0.65');
    assert.equal(props.get('--vgp-scale'), '1.20');
    assert.equal(panel.dataset.aimMode, 'classic');
    assert.equal(aimPadNode.hidden, true);
    assert.equal(classicWrapNode.hidden, false);

    applyTouchLayoutToPanel(panel, { opacity: 85, scale: 100, aimMode: 'twin-stick' });
    assert.equal(props.get('--vgp-opacity'), '0.85');
    assert.equal(props.get('--vgp-scale'), '1.00');
    assert.equal(panel.dataset.aimMode, 'twin-stick');
    assert.equal(aimPadNode.hidden, false);
    assert.equal(classicWrapNode.hidden, true);
  });
});
