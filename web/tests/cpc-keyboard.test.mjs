import assert from 'node:assert/strict';
import { describe, it } from 'node:test';

import {
  CPC_KEYS,
  createSyntheticKeyboardEvent,
  resolveEmulatorDispatchTarget,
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
  it('defines all 15 canonical CPC keys and stays aligned with controlsConfig and virtualGamepad', () => {
    assert.deepEqual(Object.keys(CPC_KEYS).sort(), [
      'a',
      'arrowdown',
      'arrowleft',
      'arrowright',
      'arrowup',
      'c',
      'd',
      'e',
      'escape',
      'm',
      'p',
      'q',
      's',
      'space',
      'w',
    ]);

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
