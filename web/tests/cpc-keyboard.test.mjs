import assert from 'node:assert/strict';
import { describe, it } from 'node:test';

import {
  CPC_KEYS,
  buildTierCodeKeySequence,
  createSyntheticKeyboardEvent,
  injectCpcKeySequence,
  resolveEmulatorDispatchTarget,
  shouldBlockEmulatorKeydown,
} from '../src/utils/cpcKeyboard.ts';
import { ACTION_BY_ID } from '../src/utils/controlsConfig.ts';
import { VIRTUAL_KEYS, createSyntheticKeyboardEvent as createVirtualEvent } from '../src/utils/virtualGamepad.ts';

class StandardMockKeyboardEvent {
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

class ZeroLegacyCodeKeyboardEvent {
  constructor(type, init = {}) {
    this.type = type;
    this.key = init.key ?? '';
    this.code = init.code ?? '';
    this.bubbles = Boolean(init.bubbles);
    this.cancelable = Boolean(init.cancelable);
    this.composed = Boolean(init.composed);
  }

  get keyCode() {
    return 0;
  }

  get which() {
    return 0;
  }
}

describe('CPC_KEYS canonical registry', () => {
  it('defines all 20 canonical CPC keys and stays aligned with controlsConfig and virtualGamepad', () => {
    assert.deepEqual(Object.keys(CPC_KEYS).sort(), [
      '1',
      '2',
      '3',
      '4',
      '6',
      '8',
      'a',
      'arrowdown',
      'arrowleft',
      'arrowright',
      'arrowup',
      'c',
      'd',
      'e',
      'enter',
      'escape',
      'm',
      'p',
      'q',
      'r',
      's',
      'space',
      't',
      'w',
    ]);

    assert.deepEqual(CPC_KEYS.enter, {
      id: 'enter',
      key: 'Enter',
      code: 'Enter',
      keyCode: 13,
      normalizedKey: 'Enter',
    });
    assert.deepEqual(CPC_KEYS['4'], {
      id: '4',
      key: '4',
      code: 'Digit4',
      keyCode: 52,
      normalizedKey: '4',
    });

    assert.deepEqual(CPC_KEYS.p, {
      id: 'p',
      key: 'p',
      code: 'KeyP',
      keyCode: 80,
      normalizedKey: 'P',
    });

    assert.deepEqual(ACTION_BY_ID.up.target, {
      key: CPC_KEYS.w.key,
      code: CPC_KEYS.w.code,
      keyCode: CPC_KEYS.w.keyCode,
      normalizedKey: CPC_KEYS.w.normalizedKey,
    });
    assert.deepEqual(ACTION_BY_ID.shoot.target, {
      key: CPC_KEYS.space.key,
      code: CPC_KEYS.space.code,
      keyCode: CPC_KEYS.space.keyCode,
      normalizedKey: CPC_KEYS.space.normalizedKey,
    });
    assert.deepEqual(ACTION_BY_ID.shootUp.target, {
      key: CPC_KEYS.arrowup.key,
      code: CPC_KEYS.arrowup.code,
      keyCode: CPC_KEYS.arrowup.keyCode,
      normalizedKey: CPC_KEYS.arrowup.normalizedKey,
    });
    assert.deepEqual(ACTION_BY_ID.shootDown.target, {
      key: CPC_KEYS.arrowdown.key,
      code: CPC_KEYS.arrowdown.code,
      keyCode: CPC_KEYS.arrowdown.keyCode,
      normalizedKey: CPC_KEYS.arrowdown.normalizedKey,
    });
    assert.deepEqual(ACTION_BY_ID.shootLeft.target, {
      key: CPC_KEYS.arrowleft.key,
      code: CPC_KEYS.arrowleft.code,
      keyCode: CPC_KEYS.arrowleft.keyCode,
      normalizedKey: CPC_KEYS.arrowleft.normalizedKey,
    });
    assert.deepEqual(ACTION_BY_ID.shootRight.target, {
      key: CPC_KEYS.arrowright.key,
      code: CPC_KEYS.arrowright.code,
      keyCode: CPC_KEYS.arrowright.keyCode,
      normalizedKey: CPC_KEYS.arrowright.normalizedKey,
    });
    assert.deepEqual(ACTION_BY_ID.pause.target, {
      key: CPC_KEYS.escape.key,
      code: CPC_KEYS.escape.code,
      keyCode: CPC_KEYS.escape.keyCode,
      normalizedKey: CPC_KEYS.escape.normalizedKey,
    });

    assert.equal(Object.keys(VIRTUAL_KEYS).length, 14);
    assert.equal(VIRTUAL_KEYS.p, undefined);
    for (const [id, vKey] of Object.entries(VIRTUAL_KEYS)) {
      const canonical = CPC_KEYS[id];
      assert.ok(canonical, `Expected canonical CPC key for virtual key "${id}"`);
      assert.equal(vKey.id, canonical.id);
      assert.equal(vKey.key, canonical.key);
      assert.equal(vKey.code, canonical.code);
      assert.equal(vKey.keyCode, canonical.keyCode);
    }
  });
});

describe('createSyntheticKeyboardEvent', () => {
  it('populates standard KeyboardEvent properties including composed: true', () => {
    const down = createSyntheticKeyboardEvent('keydown', CPC_KEYS.p, StandardMockKeyboardEvent);
    assert.equal(down.type, 'keydown');
    assert.equal(down.key, 'p');
    assert.equal(down.code, 'KeyP');
    assert.equal(down.keyCode, 80);
    assert.equal(down.which, 80);
    assert.equal(down.bubbles, true);
    assert.equal(down.cancelable, true);
    assert.equal(down.composed, true);

    const up = createVirtualEvent('keyup', VIRTUAL_KEYS.space, StandardMockKeyboardEvent);
    assert.equal(up.type, 'keyup');
    assert.equal(up.key, ' ');
    assert.equal(up.code, 'Space');
    assert.equal(up.keyCode, 32);
    assert.equal(up.which, 32);
    assert.equal(up.bubbles, true);
    assert.equal(up.cancelable, true);
    assert.equal(up.composed, true);
  });

  it('applies Object.defineProperty fallbacks when EventCtor leaves keyCode or which as 0', () => {
    const event = createSyntheticKeyboardEvent('keydown', CPC_KEYS.w, ZeroLegacyCodeKeyboardEvent);
    assert.equal(event.type, 'keydown');
    assert.equal(event.key, 'w');
    assert.equal(event.code, 'KeyW');
    assert.equal(event.keyCode, 87);
    assert.equal(event.which, 87);
    assert.equal(event.bubbles, true);
    assert.equal(event.cancelable, true);
    assert.equal(event.composed, true);

    const virtualEvent = createVirtualEvent('keyup', VIRTUAL_KEYS.escape, ZeroLegacyCodeKeyboardEvent);
    assert.equal(virtualEvent.keyCode, 27);
    assert.equal(virtualEvent.which, 27);
  });
});

describe('resolveEmulatorDispatchTarget', () => {
  it('prefers the canvas inside the emulator container', () => {
    const canvas = { dispatchEvent: () => true };
    const fallback = { dispatchEvent: () => true };
    const container = {
      querySelector(selector) {
        return selector === 'canvas' ? canvas : null;
      },
      dispatchEvent: () => true,
    };

    assert.equal(resolveEmulatorDispatchTarget(container, fallback), canvas);
  });

  it('falls back to the container when no canvas is mounted yet', () => {
    const fallback = { dispatchEvent: () => true };
    const container = {
      querySelector: () => null,
      dispatchEvent: () => true,
    };

    assert.equal(resolveEmulatorDispatchTarget(container, fallback), container);
  });

  it('falls back to the provided fallback target when container is null or undefined', () => {
    const fallback = { dispatchEvent: () => true };
    assert.equal(resolveEmulatorDispatchTarget(null, fallback), fallback);
    assert.equal(resolveEmulatorDispatchTarget(undefined, fallback), fallback);
    assert.equal(resolveEmulatorDispatchTarget(null, null), null);
    assert.equal(resolveEmulatorDispatchTarget(null), null);
  });
});

describe('buildTierCodeKeySequence & injectCpcKeySequence', () => {
  it('builds [C, c0, c1, c2, c3, Enter] sequences for all 4 tier codes and rejects invalid input', () => {
    assert.deepEqual(
      buildTierCodeKeySequence('T1R4')?.map((k) => k.id),
      ['c', 't', '1', 'r', '4', 'enter'],
    );
    assert.deepEqual(
      buildTierCodeKeySequence(' t2r8 ')?.map((k) => k.id),
      ['c', 't', '2', 'r', '8', 'enter'],
    );
    assert.deepEqual(
      buildTierCodeKeySequence('T312')?.map((k) => k.id),
      ['c', 't', '3', '1', '2', 'enter'],
    );
    assert.deepEqual(
      buildTierCodeKeySequence('T416')?.map((k) => k.id),
      ['c', 't', '4', '1', '6', 'enter'],
    );
    assert.equal(buildTierCodeKeySequence('T1R'), null);
    assert.equal(buildTierCodeKeySequence('T9Z0'), null);
  });

  it('dispatches keydown/keyup pairs in order with press and release pauses and invokes onBeforeDispatch', async () => {
    const events = [];
    const registered = new WeakSet();
    const scheduledDelays = [];
    const queue = [];

    const target = {
      dispatchEvent(ev) {
        events.push(`${ev.type}:${ev.code}`);
        return true;
      },
    };

    const sequence = buildTierCodeKeySequence('T1R4');
    assert.ok(sequence);

    const promise = injectCpcKeySequence({
      target,
      keys: sequence,
      pressDurationMs: 80,
      releaseDelayMs: 100,
      firstKeyReleaseDelayMs: 180,
      EventCtor: StandardMockKeyboardEvent,
      onBeforeDispatch: (ev) => registered.add(ev),
      schedule: (fn, ms) => {
        scheduledDelays.push(ms);
        const token = { fn, cancelled: false };
        queue.push(token);
        return token;
      },
      cancel: (token) => {
        token.cancelled = true;
      },
    });

    while (queue.length > 0) {
      const next = queue.shift();
      if (!next.cancelled) next.fn();
    }

    const result = await promise;
    assert.deepEqual(result, { completed: true, dispatchedCount: 6 });
    assert.deepEqual(events, [
      'keydown:KeyC',
      'keyup:KeyC',
      'keydown:KeyT',
      'keyup:KeyT',
      'keydown:Digit1',
      'keyup:Digit1',
      'keydown:KeyR',
      'keyup:KeyR',
      'keydown:Digit4',
      'keyup:Digit4',
      'keydown:Enter',
      'keyup:Enter',
    ]);
    assert.deepEqual(scheduledDelays, [80, 180, 80, 100, 80, 100, 80, 100, 80, 100, 80]);
  });

  it('releases the currently held key cleanly when aborted mid-sequence', async () => {
    const events = [];
    const queue = [];
    const abortController = new AbortController();

    const target = {
      dispatchEvent(ev) {
        events.push(`${ev.type}:${ev.code}`);
        return true;
      },
    };

    const sequence = buildTierCodeKeySequence('T2R8');
    assert.ok(sequence);

    const promise = injectCpcKeySequence({
      target,
      keys: sequence,
      EventCtor: StandardMockKeyboardEvent,
      signal: abortController.signal,
      schedule: (fn) => {
        const token = { fn, cancelled: false };
        queue.push(token);
        return token;
      },
      cancel: (token) => {
        token.cancelled = true;
      },
    });

    // First key ('c') is currently pressed; abort before its keyup timer fires.
    assert.deepEqual(events, ['keydown:KeyC']);
    abortController.abort();

    const result = await promise;
    assert.deepEqual(result, { completed: false, dispatchedCount: 0 });
    assert.deepEqual(events, ['keydown:KeyC', 'keyup:KeyC']);
  });
});

describe('shouldBlockEmulatorKeydown', () => {
  it('blocks Tab, Shift+Tab, and F6 even when the emulator stage is focused', () => {
    assert.equal(
      shouldBlockEmulatorKeydown({ key: 'Tab', isEmulatorStageFocused: true }),
      true,
    );
    assert.equal(
      shouldBlockEmulatorKeydown({ key: 'Tab', isEmulatorStageFocused: true, isDialogOpen: false }),
      true,
    );
    assert.equal(
      shouldBlockEmulatorKeydown({ key: 'F6', isEmulatorStageFocused: true }),
      true,
    );
  });

  it('blocks modifier key combinations (Ctrl, Meta, Alt) for browser shortcuts', () => {
    assert.equal(
      shouldBlockEmulatorKeydown({ key: 'l', ctrlKey: true, isEmulatorStageFocused: true }),
      true,
    );
    assert.equal(
      shouldBlockEmulatorKeydown({ key: 't', metaKey: true, isEmulatorStageFocused: true }),
      true,
    );
    assert.equal(
      shouldBlockEmulatorKeydown({ key: 'ArrowLeft', altKey: true, isEmulatorStageFocused: true }),
      true,
    );
  });

  it('blocks non-synthetic keys when a dialog is open or emulator stage is not focused', () => {
    assert.equal(
      shouldBlockEmulatorKeydown({ key: 'w', isDialogOpen: true, isEmulatorStageFocused: true }),
      true,
    );
    assert.equal(
      shouldBlockEmulatorKeydown({ key: 'Enter', isDialogOpen: true, isEmulatorStageFocused: true }),
      true,
    );
    assert.equal(
      shouldBlockEmulatorKeydown({ key: ' ', isDialogOpen: false, isEmulatorStageFocused: false }),
      true,
    );
    assert.equal(
      shouldBlockEmulatorKeydown({ key: 'w', isEmulatorStageFocused: false }),
      true,
    );
  });

  it('allows synthetic emulator events even when focus left the emulator stage or a dialog is open', () => {
    assert.equal(
      shouldBlockEmulatorKeydown({ key: 'p', isSynthetic: true, isEmulatorStageFocused: false }),
      false,
    );
    assert.equal(
      shouldBlockEmulatorKeydown({ key: 'Tab', isSynthetic: true, isDialogOpen: true, isEmulatorStageFocused: false }),
      false,
    );
  });

  it('blocks Enter, Space, and gameplay keys when an interactive emulator control has focus', () => {
    for (const key of ['Enter', ' ', 'w', 'a', 's', 'd', 'ArrowUp', 'p', 'Escape']) {
      assert.equal(
        shouldBlockEmulatorKeydown({
          key,
          ctrlKey: false,
          metaKey: false,
          altKey: false,
          isSynthetic: false,
          isDialogOpen: false,
          isEmulatorStageFocused: true,
          isInteractiveControlFocused: true,
        }),
        true,
        `Expected key "${key}" to be blocked from RVMPlayer while an interactive control is focused`,
      );
    }

    assert.equal(
      shouldBlockEmulatorKeydown({
        key: 'Enter',
        isSynthetic: true,
        isDialogOpen: false,
        isEmulatorStageFocused: false,
        isInteractiveControlFocused: true,
      }),
      false,
      'Expected synthetic key events to remain unblocked even if an interactive control has focus',
    );
  });

  it('allows active CPC gameplay keys when the emulator stage is focused and no dialog or interactive control is focused', () => {
    for (const key of ['w', 'a', 's', 'd', ' ', 'ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight', 'p', 'Escape', 'Enter', 'm', '1', 'k']) {
      assert.equal(
        shouldBlockEmulatorKeydown({
          key,
          ctrlKey: false,
          metaKey: false,
          altKey: false,
          isSynthetic: false,
          isDialogOpen: false,
          isEmulatorStageFocused: true,
          isInteractiveControlFocused: false,
        }),
        false,
        `Expected gameplay key "${key}" to reach RVMPlayer`,
      );
    }
  });
});
