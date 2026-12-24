import assert from 'node:assert/strict';
import { describe, it } from 'node:test';

import {
  TOUCH_PREF_STORAGE_KEY,
  VIRTUAL_KEYS,
  createVirtualGamepadController,
  detectTouchDevice,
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
