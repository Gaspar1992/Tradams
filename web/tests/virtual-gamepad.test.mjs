import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { describe, it } from 'node:test';
import { createMemoryStorage, createThrowingStorage } from './helpers/mockStorage.mjs';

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
  readTouchPreference,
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

  listenerCount(type) {
    return this.#listeners.get(type)?.size ?? 0;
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

function createMockIndicator(dataset) {
  const classes = new Set();
  return {
    dataset,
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
}

function createMockDirButton(keyId, dataset = { dpadKey: keyId, virtualKey: keyId }) {
  const target = new MockEventTarget();
  const classes = new Set();
  const attrs = new Map([['aria-pressed', 'false']]);
  return {
    dataset,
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
}

function createMockRadialPad({
  rect = { left: 0, top: 0, width: 120, height: 120 },
  thumbSelector,
  indicators,
}) {
  const target = new MockEventTarget();
  const classes = new Set();
  const capturedPointers = [];
  const thumb = { style: { transform: 'translate(0px, 0px)' } };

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
      if (selector === thumbSelector) return thumb;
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

function createGamepadHarness({
  coarse = true,
  maxTouchPoints = 5,
  savedPref = null,
  clickReleaseDelayMs = 20,
  withToggleButton = false,
  withScreenOrientation = true,
  buttonKeys = Object.keys(VIRTUAL_KEYS),
  dpad: dpadOptions = null,
  aimPad: aimPadOptions = null,
  onSyntheticEvent,
} = {}) {
  const buttons = new Map();
  for (const keyId of buttonKeys) {
    buttons.set(keyId, createMockButton(keyId));
  }

  let dpad = null;
  let dirButtons = null;
  if (dpadOptions) {
    let indicators;
    if (dpadOptions.accessible) {
      dirButtons = {
        w: createMockDirButton('w'),
        s: createMockDirButton('s'),
        a: createMockDirButton('a'),
        d: createMockDirButton('d'),
      };
      indicators = {
        ...dirButtons,
        nw: createMockIndicator({ dpadDir: 'nw' }),
        ne: createMockIndicator({ dpadDir: 'ne' }),
        sw: createMockIndicator({ dpadDir: 'sw' }),
        se: createMockIndicator({ dpadDir: 'se' }),
      };
    } else {
      indicators = {
        w: createMockIndicator({ dpadKey: 'w' }),
        a: createMockIndicator({ dpadKey: 'a' }),
        s: createMockIndicator({ dpadKey: 's' }),
        d: createMockIndicator({ dpadKey: 'd' }),
        nw: createMockIndicator({ dpadDir: 'nw' }),
        ne: createMockIndicator({ dpadDir: 'ne' }),
        sw: createMockIndicator({ dpadDir: 'sw' }),
        se: createMockIndicator({ dpadDir: 'se' }),
      };
    }
    dpad = createMockRadialPad({
      rect: dpadOptions.rect ?? { left: 100, top: 100, width: 120, height: 120 },
      thumbSelector: '[data-dpad-thumb]',
      indicators,
    });
  }

  let aimPad = null;
  let aimButtons = null;
  if (aimPadOptions) {
    let indicators;
    if (aimPadOptions.accessible) {
      aimButtons = {
        arrowup: createMockDirButton('arrowup', { aimKey: 'arrowup', aimDir: 'n', virtualKey: 'arrowup' }),
        arrowdown: createMockDirButton('arrowdown', { aimKey: 'arrowdown', aimDir: 's', virtualKey: 'arrowdown' }),
        arrowleft: createMockDirButton('arrowleft', { aimKey: 'arrowleft', aimDir: 'w', virtualKey: 'arrowleft' }),
        arrowright: createMockDirButton('arrowright', { aimKey: 'arrowright', aimDir: 'e', virtualKey: 'arrowright' }),
      };
      indicators = aimButtons;
    } else {
      indicators = {
        arrowup: createMockIndicator({ aimKey: 'arrowup', aimDir: 'n' }),
        arrowdown: createMockIndicator({ aimKey: 'arrowdown', aimDir: 's' }),
        arrowleft: createMockIndicator({ aimKey: 'arrowleft', aimDir: 'w' }),
        arrowright: createMockIndicator({ aimKey: 'arrowright', aimDir: 'e' }),
      };
    }
    aimPad = createMockRadialPad({
      rect: aimPadOptions.rect ?? { left: 260, top: 100, width: 120, height: 120 },
      thumbSelector: '[data-aim-thumb]',
      indicators,
    });
  }

  const panelTarget = new MockEventTarget();
  const panel = {
    hidden: !dpad && !aimPad,
    querySelector(selector) {
      if (selector === '[data-virtual-dpad]') return dpad;
      if (selector === '[data-virtual-aim-pad]') return aimPad;
      return null;
    },
    querySelectorAll(selector) {
      if (selector === '[data-virtual-key]') {
        return [
          ...(dirButtons ? Object.values(dirButtons) : []),
          ...(aimButtons ? Object.values(aimButtons) : []),
          ...buttons.values(),
        ];
      }
      return [];
    },
    addEventListener: panelTarget.addEventListener.bind(panelTarget),
    removeEventListener: panelTarget.removeEventListener.bind(panelTarget),
    dispatchEvent: panelTarget.dispatchEvent.bind(panelTarget),
  };

  const toggleButton = withToggleButton ? createMockToggleButton() : undefined;
  const storage = createMemoryStorage();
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

  const orientationTarget = withScreenOrientation ? new MockEventTarget() : null;
  const winTarget = new MockEventTarget();
  const win = {
    matchMedia(query) {
      return { matches: query === '(pointer: coarse)' ? coarse : false };
    },
    navigator: { maxTouchPoints },
    ...(orientationTarget
      ? {
          screen: {
            orientation: {
              addEventListener: orientationTarget.addEventListener.bind(orientationTarget),
              removeEventListener: orientationTarget.removeEventListener.bind(orientationTarget),
              dispatchEvent: orientationTarget.dispatchEvent.bind(orientationTarget),
              listenerCount: orientationTarget.listenerCount.bind(orientationTarget),
            },
          },
        }
      : {}),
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
    ...(toggleButton ? { toggleButton } : {}),
    getEventTarget: () => canvasTarget,
    onPressStart: (source) => {
      pressStarts += 1;
      pressStartSources.push(source);
    },
    onSyntheticEvent,
    announce: (msg) => announcements.push(msg),
    win,
    doc,
    storage,
    EventCtor: MockKeyboardEvent,
    clickReleaseDelayMs,
  });

  return {
    buttons,
    actionButtons: buttons,
    dpad,
    dirButtons,
    aimPad,
    aimButtons,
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
    const mobile = createGamepadHarness({ withToggleButton: true, coarse: true, maxTouchPoints: 5 });
    assert.equal(mobile.controller.isVisible(), true);
    assert.equal(mobile.panel.hidden, false);
    assert.equal(mobile.toggleButton.attrs.get('aria-pressed'), 'true');

    const desktop = createGamepadHarness({ withToggleButton: true, coarse: false, maxTouchPoints: 0 });
    assert.equal(desktop.controller.isVisible(), false);
    assert.equal(desktop.panel.hidden, true);
    assert.equal(desktop.toggleButton.attrs.get('aria-pressed'), 'false');
  });

  it('dispatches synthetic keydown/keyup events for all 10 controls (including mute M) and triggers focus callback', () => {
    const harness = createGamepadHarness({ withToggleButton: true });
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
    const harness = createGamepadHarness({ withToggleButton: true });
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
    const harness = createGamepadHarness({ withToggleButton: true });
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
    const harness = createGamepadHarness({ withToggleButton: true, coarse: false, maxTouchPoints: 0 });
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
    const restored = createGamepadHarness({
      withToggleButton: true,
      coarse: true,
      maxTouchPoints: 5,
      savedPref: 'hidden',
    });
    assert.equal(restored.controller.isVisible(), false);
    assert.equal(restored.panel.hidden, true);
  });

  it('ignores non-primary mouse buttons on pointerdown', () => {
    const harness = createGamepadHarness({ withToggleButton: true });
    const btnSpace = harness.buttons.get('space');
    btnSpace.dispatchEvent(createPointerEvent('pointerdown', 30, { pointerType: 'mouse', button: 2 }));
    assert.deepEqual(harness.controller.getActiveKeyIds(), []);
    assert.equal(harness.dispatchedEvents.length, 0);
  });

  it('activates virtual buttons via Enter and Space keydown/keyup holds and passes keyboard source', () => {
    const harness = createGamepadHarness({ withToggleButton: true });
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
      ],
    );
    assert.deepEqual(harness.pressStartSources, ['keyboard', 'keyboard']);
  });

  it('ignores repeated keydown events while still preventing default', () => {
    const harness = createGamepadHarness({ withToggleButton: true });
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
    const harness = createGamepadHarness({ withToggleButton: true });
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
    const harness = createGamepadHarness({ withToggleButton: true, clickReleaseDelayMs: 15 });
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
    const harness = createGamepadHarness({ withToggleButton: true, clickReleaseDelayMs: 15 });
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
    const harness = createGamepadHarness({ withToggleButton: true });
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
    const harness = createGamepadHarness({ withToggleButton: true, clickReleaseDelayMs: 30 });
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
    const harness = createGamepadHarness({
      buttonKeys: ['space', 'e', 'q', 'escape', 'c'],
      dpad: { rect: { left: 100, top: 100, width: 120, height: 120 } },
    });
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
    const harness = createGamepadHarness({
      buttonKeys: ['space', 'e', 'q', 'escape', 'c'],
      dpad: { rect: { left: 100, top: 100, width: 120, height: 120 } },
    });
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
    const harness = createGamepadHarness({
      buttonKeys: ['space', 'e', 'q', 'escape', 'c'],
      dpad: { rect: { left: 100, top: 100, width: 120, height: 120 } },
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

describe('accessible keyboard and assistive-technology D-pad buttons', () => {
  it('activates D-pad directional buttons via Enter, Space, blur, and programmatic click while syncing aria-pressed', async () => {
    const harness = createGamepadHarness({
      buttonKeys: ['space', 'e', 'q', 'escape', 'c', 'm'],
      dpad: { rect: { left: 100, top: 100, width: 120, height: 120 }, accessible: true },
      clickReleaseDelayMs: 15,
    });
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

    assert.deepEqual(
      harness.dispatchedEvents.map((e) => `${e.type}:${e.code}`),
      [
        'keydown:KeyW',
        'keyup:KeyW',
        'keydown:KeyA',
        'keyup:KeyA',
        'keydown:KeyS',
        'keyup:KeyS',
      ],
    );
    assert.deepEqual(harness.pressStartSources, ['keyboard', 'keyboard', 'click']);
  });

  it('skips per-button pointer listeners on D-pad buttons and keeps aria-pressed synced across simultaneous pointer sliding and keyboard holds', () => {
    const harness = createGamepadHarness({
      buttonKeys: ['space', 'e', 'q', 'escape', 'c', 'm'],
      dpad: { rect: { left: 100, top: 100, width: 120, height: 120 }, accessible: true },
    });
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
    const harness = createGamepadHarness({
      buttonKeys: ['space', 'e', 'q', 'escape', 'c', 'm'],
      dpad: { rect: { left: 100, top: 100, width: 120, height: 120 }, accessible: true },
    });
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
    const harness = createGamepadHarness({
      buttonKeys: ['space', 'e', 'q', 'escape', 'c', 'm'],
      dpad: { rect: { left: 40, top: 100, width: 120, height: 120 } },
      aimPad: { rect: { left: 260, top: 100, width: 120, height: 120 } },
    });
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
    const harness = createGamepadHarness({
      buttonKeys: ['space', 'e', 'q', 'escape', 'c', 'm'],
      dpad: { rect: { left: 40, top: 100, width: 120, height: 120 } },
      aimPad: { rect: { left: 260, top: 100, width: 120, height: 120 } },
    });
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

describe('accessible keyboard and assistive-technology aim pad buttons', () => {
  it('activates aim pad directional buttons via Enter, Space, legacy Spacebar, blur, and programmatic click while syncing aria-pressed', async () => {
    const harness = createGamepadHarness({
      buttonKeys: ['space', 'e', 'q', 'escape', 'c', 'm'],
      aimPad: { accessible: true },
      clickReleaseDelayMs: 15,
    });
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

    assert.deepEqual(
      harness.dispatchedEvents.map((e) => `${e.type}:${e.code}`),
      [
        'keydown:ArrowUp',
        'keyup:ArrowUp',
        'keydown:ArrowLeft',
        'keyup:ArrowLeft',
        'keydown:ArrowDown',
        'keyup:ArrowDown',
      ],
    );
    assert.deepEqual(harness.pressStartSources, ['keyboard', 'keyboard', 'click']);
  });

  it('skips per-button pointer listeners on aim pad buttons and keeps aria-pressed synced across simultaneous pointer sliding and keyboard holds', () => {
    const harness = createGamepadHarness({
      buttonKeys: ['space', 'e', 'q', 'escape', 'c', 'm'],
      aimPad: { accessible: true },
    });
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
    const harness = createGamepadHarness({
      buttonKeys: ['space', 'e', 'q', 'escape', 'c', 'm'],
      aimPad: { accessible: true },
    });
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

    const storage = createMemoryStorage();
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

describe('pad geometry caching, D-pad click suppression, and overlay blur removal', () => {
  it('measures D-pad bounds once across pointerdown + 5 pointermoves and suppresses trailing click', () => {
    const harness = createGamepadHarness({
      clickReleaseDelayMs: 15,
      buttonKeys: ['space', 'e', 'q', 'escape', 'c', 'm'],
      dpad: { accessible: true, rect: { left: 100, top: 100, width: 120, height: 120 } },
    });
    const { dpad, dirButtons } = harness;

    let rectReads = 0;
    const baseGetRect = dpad.getBoundingClientRect.bind(dpad);
    dpad.getBoundingClientRect = () => {
      rectReads += 1;
      return baseGetRect();
    };

    // D-pad rect is { left: 100, top: 100, width: 120, height: 120 } -> center (160, 160)
    // 1 pointerdown (North = W) + 5 pointermoves staying in North sector + 1 pointerup
    dpad.dispatchEvent(createPositionedPointerEvent('pointerdown', 1, 160, 120));
    dpad.dispatchEvent(createPositionedPointerEvent('pointermove', 1, 161, 118));
    dpad.dispatchEvent(createPositionedPointerEvent('pointermove', 1, 159, 119));
    dpad.dispatchEvent(createPositionedPointerEvent('pointermove', 1, 162, 117));
    dpad.dispatchEvent(createPositionedPointerEvent('pointermove', 1, 160, 116));
    dpad.dispatchEvent(createPositionedPointerEvent('pointermove', 1, 158, 120));
    dpad.dispatchEvent(createPositionedPointerEvent('pointerup', 1, 158, 120));

    // Trailing browser-synthesized click on the W D-pad button must be suppressed
    dirButtons.w.dispatchEvent({ type: 'click' });

    assert.equal(rectReads, 1, 'Expected exactly 1 getBoundingClientRect() call for the entire gesture');
    assert.deepEqual(
      harness.dispatchedEvents.map((e) => `${e.type}:${e.code}`),
      ['keydown:KeyW', 'keyup:KeyW'],
      'Expected exactly 1 KeyW press-release cycle without duplicate click pulse',
    );
    assert.deepEqual(harness.controller.getActiveKeyIds(), []);
  });

  it('measures aim pad bounds once across pointerdown + 5 pointermoves', () => {
    const harness = createGamepadHarness({
      dpad: { rect: { left: 0, top: 0, width: 120, height: 120 } },
      aimPad: { rect: { left: 260, top: 100, width: 120, height: 120 } },
    });
    const { aimPad } = harness;

    let rectReads = 0;
    const baseGetRect = aimPad.getBoundingClientRect.bind(aimPad);
    aimPad.getBoundingClientRect = () => {
      rectReads += 1;
      return baseGetRect();
    };

    // Aim pad rect is { left: 260, top: 100, width: 120, height: 120 } -> center (320, 160)
    aimPad.dispatchEvent(createPositionedPointerEvent('pointerdown', 2, 360, 160));
    aimPad.dispatchEvent(createPositionedPointerEvent('pointermove', 2, 362, 158));
    aimPad.dispatchEvent(createPositionedPointerEvent('pointermove', 2, 320, 118));
    aimPad.dispatchEvent(createPositionedPointerEvent('pointermove', 2, 280, 160));
    aimPad.dispatchEvent(createPositionedPointerEvent('pointermove', 2, 320, 202));
    aimPad.dispatchEvent(createPositionedPointerEvent('pointermove', 2, 360, 162));

    assert.equal(rectReads, 1, 'Expected exactly 1 getBoundingClientRect() call for aim pad gesture');
    assert.deepEqual(harness.controller.getActiveKeyIds(), ['arrowright']);
  });

  it('suppresses trailing click on aim pad button after pointerup', () => {
    const harness = createGamepadHarness({
      clickReleaseDelayMs: 15,
      buttonKeys: ['space', 'e', 'q', 'escape', 'c', 'm'],
      aimPad: { accessible: true, rect: { left: 260, top: 100, width: 120, height: 120 } },
    });
    const { aimPad, aimButtons } = harness;

    // Aim pad rect is { left: 260, top: 100, width: 120, height: 120 } -> center (320, 160)
    // Pointer tap in North sector (ArrowUp) followed by trailing browser click on aimButtons.arrowup
    aimPad.dispatchEvent(createPositionedPointerEvent('pointerdown', 1, 320, 120));
    aimPad.dispatchEvent(createPositionedPointerEvent('pointerup', 1, 320, 120));
    aimButtons.arrowup.dispatchEvent({ type: 'click' });

    assert.deepEqual(
      harness.dispatchedEvents.map((e) => `${e.type}:${e.code}`),
      ['keydown:ArrowUp', 'keyup:ArrowUp'],
      'Expected exactly 1 ArrowUp press-release cycle without duplicate click pulse',
    );
    assert.deepEqual(harness.controller.getActiveKeyIds(), []);
  });

  it('clears aim pad click suppression on pointercancel so a later programmatic click still fires', async () => {
    const harness = createGamepadHarness({
      clickReleaseDelayMs: 15,
      buttonKeys: ['space', 'e', 'q', 'escape', 'c', 'm'],
      aimPad: { accessible: true, rect: { left: 260, top: 100, width: 120, height: 120 } },
    });
    const { aimPad, aimButtons } = harness;

    // First tap arms click suppression on pointerup (without a trailing click consuming it)
    aimPad.dispatchEvent(createPositionedPointerEvent('pointerdown', 1, 320, 120));
    aimPad.dispatchEvent(createPositionedPointerEvent('pointerup', 1, 320, 120));

    // Subsequent gesture ends with pointercancel, which must clear suppression
    aimPad.dispatchEvent(createPositionedPointerEvent('pointerdown', 2, 320, 120));
    aimPad.dispatchEvent(createPositionedPointerEvent('pointercancel', 2, 320, 120));

    // Programmatic click on the aim button must still fire
    aimButtons.arrowup.dispatchEvent({ type: 'click' });
    assert.deepEqual(harness.controller.getActiveKeyIds(), ['arrowup']);
    await new Promise((resolve) => setTimeout(resolve, 40));
    assert.deepEqual(harness.controller.getActiveKeyIds(), []);

    assert.deepEqual(
      harness.dispatchedEvents.map((e) => `${e.type}:${e.code}`),
      [
        'keydown:ArrowUp',
        'keyup:ArrowUp',
        'keydown:ArrowUp',
        'keyup:ArrowUp',
        'keydown:ArrowUp',
        'keyup:ArrowUp',
      ],
    );
  });

  it('clears cached pad rects on pointerup, pointercancel, lostpointercapture, releaseAllKeys, resize, and screen.orientation change', () => {
    const harness = createGamepadHarness({
      dpad: { rect: { left: 0, top: 0, width: 120, height: 120 } },
      aimPad: { rect: { left: 260, top: 100, width: 120, height: 120 } },
    });
    const { dpad, aimPad, win, controller } = harness;

    let dpadRect = { left: 40, top: 100, width: 120, height: 120 };
    let aimRect = { left: 260, top: 100, width: 120, height: 120 };
    let dpadReads = 0;
    let aimReads = 0;

    dpad.getBoundingClientRect = () => {
      dpadReads += 1;
      return dpadRect;
    };
    aimPad.getBoundingClientRect = () => {
      aimReads += 1;
      return aimRect;
    };

    // 1. pointerup clears cache -> next gesture re-measures
    dpad.dispatchEvent(createPositionedPointerEvent('pointerdown', 1, 100, 120));
    dpad.dispatchEvent(createPositionedPointerEvent('pointerup', 1, 100, 120));
    assert.equal(dpadReads, 1);

    // 2. pointercancel clears cache
    dpad.dispatchEvent(createPositionedPointerEvent('pointerdown', 2, 100, 120));
    dpad.dispatchEvent(createPositionedPointerEvent('pointercancel', 2, 100, 120));
    assert.equal(dpadReads, 2);

    // 3. lostpointercapture clears cache
    dpad.dispatchEvent(createPositionedPointerEvent('pointerdown', 3, 100, 120));
    dpad.dispatchEvent(createPositionedPointerEvent('lostpointercapture', 3, 100, 120));
    assert.equal(dpadReads, 3);

    // 4. releaseAllKeys clears cache
    dpad.dispatchEvent(createPositionedPointerEvent('pointerdown', 4, 100, 120));
    controller.releaseAllKeys();
    assert.equal(dpadReads, 4);

    // 5. resize invalidates cached rect mid-gesture so next pointermove re-measures once
    dpad.dispatchEvent(createPositionedPointerEvent('pointerdown', 5, 100, 120));
    aimPad.dispatchEvent(createPositionedPointerEvent('pointerdown', 6, 360, 160));
    assert.equal(dpadReads, 5);
    assert.equal(aimReads, 1);

    dpadRect = { left: 200, top: 200, width: 120, height: 120 };
    aimRect = { left: 400, top: 200, width: 120, height: 120 };
    win.dispatchEvent({ type: 'resize' });

    dpad.dispatchEvent(createPositionedPointerEvent('pointermove', 5, 260, 220));
    dpad.dispatchEvent(createPositionedPointerEvent('pointermove', 5, 260, 218));
    aimPad.dispatchEvent(createPositionedPointerEvent('pointermove', 6, 500, 260));
    aimPad.dispatchEvent(createPositionedPointerEvent('pointermove', 6, 502, 260));
    assert.equal(dpadReads, 6, 'Expected single re-measure after resize');
    assert.equal(aimReads, 2, 'Expected single re-measure after resize');

    // 6. screen.orientation change invalidates cached rect mid-gesture so next pointermove re-measures once
    assert.equal(win.screen.orientation.listenerCount('change'), 1);
    win.screen.orientation.dispatchEvent({ type: 'change' });
    dpad.dispatchEvent(createPositionedPointerEvent('pointermove', 5, 260, 220));
    dpad.dispatchEvent(createPositionedPointerEvent('pointermove', 5, 260, 218));
    aimPad.dispatchEvent(createPositionedPointerEvent('pointermove', 6, 500, 260));
    aimPad.dispatchEvent(createPositionedPointerEvent('pointermove', 6, 502, 260));
    assert.equal(dpadReads, 7, 'Expected single re-measure after screen.orientation change');
    assert.equal(aimReads, 3, 'Expected single re-measure after screen.orientation change');

    controller.destroy();
    assert.equal(
      win.screen.orientation.listenerCount('change'),
      0,
      'Expected destroy() to remove screen.orientation change listener',
    );
  });

  it('works when win.screen is omitted and still invalidates cached pad rects on resize', () => {
    const harness = createGamepadHarness({
      withScreenOrientation: false,
      dpad: { rect: { left: 40, top: 100, width: 120, height: 120 } },
    });
    const { dpad, win, controller } = harness;
    assert.equal(win.screen, undefined);

    let dpadReads = 0;
    dpad.getBoundingClientRect = () => {
      dpadReads += 1;
      return { left: 40, top: 100, width: 120, height: 120 };
    };

    dpad.dispatchEvent(createPositionedPointerEvent('pointerdown', 1, 100, 120));
    assert.equal(dpadReads, 1);

    win.dispatchEvent({ type: 'resize' });
    dpad.dispatchEvent(createPositionedPointerEvent('pointermove', 1, 100, 118));
    assert.equal(dpadReads, 2, 'Expected resize to still invalidate cached rect without win.screen');

    controller.destroy();
  });

  it('keeps direct click and keyboard Enter/Space activation working on D-pad buttons', async () => {
    const harness = createGamepadHarness({
      clickReleaseDelayMs: 15,
      buttonKeys: ['space', 'e', 'q', 'escape', 'c', 'm'],
      dpad: { accessible: true, rect: { left: 100, top: 100, width: 120, height: 120 } },
    });
    const { dirButtons } = harness;

    // Direct click without prior pointer gesture (assistive technology)
    dirButtons.w.dispatchEvent({ type: 'click' });
    assert.deepEqual(harness.controller.getActiveKeyIds(), ['w']);
    await new Promise((resolve) => setTimeout(resolve, 40));
    assert.deepEqual(harness.controller.getActiveKeyIds(), []);

    // Keyboard Enter and Space activation
    dirButtons.a.dispatchEvent(createKeyEvent('keydown', 'Enter'));
    dirButtons.a.dispatchEvent(createKeyEvent('keyup', 'Enter'));
    dirButtons.d.dispatchEvent(createKeyEvent('keydown', ' '));
    dirButtons.d.dispatchEvent(createKeyEvent('keyup', ' '));

    assert.deepEqual(
      harness.dispatchedEvents.map((e) => `${e.type}:${e.code}`),
      ['keydown:KeyW', 'keyup:KeyW', 'keydown:KeyA', 'keyup:KeyA', 'keydown:KeyD', 'keyup:KeyD'],
    );
  });

  it('removes backdrop-filter from fullscreen and mobile landscape .dpad and .utility-row in virtualGamepad.css', () => {
    const virtualGamepadCssPath = new URL('../src/styles/virtualGamepad.css', import.meta.url).pathname;
    const source = readFileSync(virtualGamepadCssPath, 'utf8');

    const fullscreenDpad = source.match(/#emulator-stage:fullscreen\s+\.dpad\s*\{[^}]*\}/);
    const fullscreenUtility = source.match(/#emulator-stage:fullscreen\s+\.utility-row\s*\{[^}]*\}/);
    const landscapeBlock = source.match(
      /@media\s*\(orientation:\s*landscape\)\s*and\s*\(max-height:\s*540px\)\s*\{[\s\S]*?@media\s*\(max-width:\s*359px\)/,
    );

    assert.ok(fullscreenDpad, 'Expected #emulator-stage:fullscreen .dpad rule');
    assert.ok(fullscreenUtility, 'Expected #emulator-stage:fullscreen .utility-row rule');
    assert.ok(landscapeBlock, 'Expected mobile landscape media query block');

    assert.doesNotMatch(fullscreenDpad[0], /backdrop-filter/i);
    assert.doesNotMatch(fullscreenUtility[0], /backdrop-filter/i);

    const landscapeDpad = landscapeBlock[0].match(/\.dpad\s*\{[^}]*\}/);
    const landscapeUtility = landscapeBlock[0].match(/\.utility-row\s*\{[^}]*\}/);
    assert.ok(landscapeDpad, 'Expected mobile landscape .dpad rule');
    assert.ok(landscapeUtility, 'Expected mobile landscape .utility-row rule');
    assert.doesNotMatch(landscapeDpad[0], /backdrop-filter/i);
    assert.doesNotMatch(landscapeUtility[0], /backdrop-filter/i);
  });

  it('inherits shared --btn-border on .utility-btn across base, fullscreen, and mobile landscape rules', () => {
    const virtualGamepadCssPath = new URL('../src/styles/virtualGamepad.css', import.meta.url).pathname;
    const source = readFileSync(virtualGamepadCssPath, 'utf8');

    const gamepadBtnRule = source.match(/(?:^|\n)\.gamepad-btn\s*\{[^}]*\}/);
    const baseUtilityBtnRule = source.match(/(?:^|\n)\.utility-btn\s*\{[^}]*\}/);
    const fullscreenUtilityBtnRule = source.match(/#emulator-stage:fullscreen\s+\.utility-btn\s*\{[^}]*\}/);
    const landscapeBlock = source.match(
      /@media\s*\(orientation:\s*landscape\)\s*and\s*\(max-height:\s*540px\)\s*\{[\s\S]*?@media\s*\(max-width:\s*359px\)/,
    );

    assert.ok(gamepadBtnRule, 'Expected base .gamepad-btn rule');
    assert.ok(baseUtilityBtnRule, 'Expected base .utility-btn rule');
    assert.ok(fullscreenUtilityBtnRule, 'Expected #emulator-stage:fullscreen .utility-btn rule');
    assert.ok(landscapeBlock, 'Expected mobile landscape media query block');

    const landscapeUtilityBtnRule = landscapeBlock[0].match(/\.utility-btn\s*\{[^}]*\}/);
    assert.ok(landscapeUtilityBtnRule, 'Expected mobile landscape .utility-btn rule');

    assert.match(gamepadBtnRule[0], /border:\s*1px\s+solid\s+var\(--btn-border\)\s*;/);

    for (const [label, rule] of [
      ['base .utility-btn', baseUtilityBtnRule[0]],
      ['fullscreen .utility-btn', fullscreenUtilityBtnRule[0]],
      ['mobile landscape .utility-btn', landscapeUtilityBtnRule[0]],
    ]) {
      assert.doesNotMatch(rule, /#253543/i, `${label} must not use low-contrast #253543 border`);
      assert.doesNotMatch(
        rule,
        /\bborder(?:-color)?\s*:/i,
        `${label} must inherit var(--btn-border) from .gamepad-btn instead of overriding border-color`,
      );
    }
  });

  it('defaults storage to getSessionStorage safely and falls back when window.sessionStorage throws', () => {
    const hadWindow = Object.prototype.hasOwnProperty.call(globalThis, 'window');
    const originalDescriptor = Object.getOwnPropertyDescriptor(globalThis, 'window');

    try {
      const sessionStorage = createMemoryStorage();
      sessionStorage.setItem(TOUCH_PREF_STORAGE_KEY, 'shown');
      Object.defineProperty(globalThis, 'window', {
        configurable: true,
        writable: true,
        value: { sessionStorage },
      });

      const panel1 = {
        hidden: true,
        querySelectorAll: () => [],
        querySelector: () => null,
        addEventListener() {},
        removeEventListener() {},
      };
      const win = new MockEventTarget();
      win.matchMedia = () => ({ matches: false });
      win.navigator = { maxTouchPoints: 0 };
      const doc = new MockEventTarget();

      const c1 = createVirtualGamepadController({
        panel: panel1,
        getEventTarget: () => doc,
        win,
        doc,
        EventCtor: MockKeyboardEvent,
      });
      assert.equal(c1.isVisible(), true, 'Expected default storage to read saved sessionStorage preference');
      c1.destroy();

      const restrictedWindow = {};
      Object.defineProperty(restrictedWindow, 'sessionStorage', {
        configurable: true,
        get() {
          throw new Error('SecurityError');
        },
      });
      Object.defineProperty(globalThis, 'window', {
        configurable: true,
        writable: true,
        value: restrictedWindow,
      });

      const touchWin = new MockEventTarget();
      touchWin.matchMedia = () => ({ matches: true });
      touchWin.navigator = { maxTouchPoints: 5 };
      const panel2 = {
        hidden: true,
        querySelectorAll: () => [],
        querySelector: () => null,
        addEventListener() {},
        removeEventListener() {},
      };

      const c2 = createVirtualGamepadController({
        panel: panel2,
        getEventTarget: () => doc,
        win: touchWin,
        doc,
        EventCtor: MockKeyboardEvent,
      });
      assert.equal(c2.isVisible(), true, 'Expected restricted sessionStorage to fall back to detectTouchDevice');
      c2.destroy();
    } finally {
      if (hadWindow && originalDescriptor) {
        Object.defineProperty(globalThis, 'window', originalDescriptor);
      } else {
        delete globalThis.window;
      }
    }
  });

  it('preserves reload visibility on shared sessionStorage and avoids lazy first-click toggle inversion', () => {
    const sharedSessionStorage = createMemoryStorage();
    const announcements = [];
    const doc = new MockEventTarget();
    const desktopWin = new MockEventTarget();
    desktopWin.matchMedia = () => ({ matches: false });
    desktopWin.navigator = { maxTouchPoints: 0 };

    function mountController(win) {
      const attrs = new Map();
      const toggleButton = new MockEventTarget();
      toggleButton.setAttribute = (k, v) => attrs.set(k, v);
      const panel = {
        hidden: true,
        querySelectorAll: () => [],
        querySelector: () => null,
        addEventListener() {},
        removeEventListener() {},
      };
      const controller = createVirtualGamepadController({
        panel,
        toggleButton,
        storage: sharedSessionStorage,
        getEventTarget: () => doc,
        announce: (msg) => announcements.push(msg),
        win,
        doc,
        EventCtor: MockKeyboardEvent,
      });
      return { controller, panel, toggleButton, attrs };
    }

    // Session 1: desktop user opens virtual gamepad -> persisted in sessionStorage
    const session1 = mountController(desktopWin);
    assert.equal(session1.controller.isVisible(), false);
    session1.controller.setVisible(true, { persist: true, announceChange: true });
    assert.equal(sharedSessionStorage.getItem(TOUCH_PREF_STORAGE_KEY), 'shown');
    session1.controller.destroy();

    // Session 2 (reload): pre-mount check reads the same sessionStorage and auto-shows
    const savedOnReload = readTouchPreference(sharedSessionStorage);
    assert.equal(savedOnReload, true);
    const session2 = mountController(desktopWin);
    assert.equal(session2.controller.isVisible(), true);
    assert.equal(session2.panel.hidden, false);

    // Guarded lazy toggle during in-flight auto-mount does not invert visibility
    if (session2.controller && !session2.controller.isVisible()) {
      session2.controller.setVisible(true, { persist: true, announceChange: true });
    }
    assert.equal(session2.controller.isVisible(), true);
    assert.equal(sharedSessionStorage.getItem(TOUCH_PREF_STORAGE_KEY), 'shown');

    // User hides gamepad -> persisted as 'hidden'
    session2.toggleButton.dispatchEvent({ type: 'click' });
    assert.equal(session2.controller.isVisible(), false);
    assert.equal(sharedSessionStorage.getItem(TOUCH_PREF_STORAGE_KEY), 'hidden');
    session2.controller.destroy();

    // Session 3 (reload on touch device after hiding): pre-mount check skips auto-show
    const touchWin = new MockEventTarget();
    touchWin.matchMedia = () => ({ matches: true });
    touchWin.navigator = { maxTouchPoints: 5 };
    const savedTouchReload = readTouchPreference(sharedSessionStorage);
    assert.equal(savedTouchReload, false);

    // Clicking toggle lazily mounts hidden controller and explicitly shows it
    const session3 = mountController(touchWin);
    assert.equal(session3.controller.isVisible(), false);
    if (session3.controller && !session3.controller.isVisible()) {
      session3.controller.setVisible(true, { persist: true, announceChange: true });
    }
    assert.equal(session3.controller.isVisible(), true);
    assert.equal(session3.panel.hidden, false);
    assert.equal(sharedSessionStorage.getItem(TOUCH_PREF_STORAGE_KEY), 'shown');
    session3.controller.destroy();
  });
});

