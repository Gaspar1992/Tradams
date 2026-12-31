import assert from 'node:assert/strict';
import { describe, it } from 'node:test';

import {
  ACTIONS,
  DEFAULT_DEADZONE,
  KEYBOARD_PRESETS,
  STORAGE_KEY,
  applyKeyboardPreset,
  assignGamepadBinding,
  assignKeyboardBinding,
  clampDeadzone,
  createDefaultControlsConfig,
  detectPreset,
  evaluateGamepadActions,
  formatGamepadButton,
  formatKeyLabel,
  normalizeKeyboardKey,
  parseControlsConfig,
  readControlsConfig,
  resolveKeyboardTranslation,
  serializeControlsConfig,
  shouldPollGamepad,
  writeControlsConfig,
} from '../src/utils/controlsConfig.ts';
import {
  createMemoryStorage,
  createThrowingStorage,
} from './helpers/mockStorage.mjs';

describe('controlsConfig presets and key normalization', () => {
  it('normalizes and formats browser keyboard keys cleanly', () => {
    assert.equal(normalizeKeyboardKey('w'), 'W');
    assert.equal(normalizeKeyboardKey(' '), 'Space');
    assert.equal(normalizeKeyboardKey('Escape'), 'Escape');
    assert.equal(normalizeKeyboardKey('ArrowUp'), 'ArrowUp');
    assert.equal(normalizeKeyboardKey('Unidentified'), null);
    for (const ignored of ['Tab', 'Shift', 'Control', 'Alt', 'AltGraph', 'CapsLock', 'NumLock', 'ScrollLock']) {
      assert.equal(normalizeKeyboardKey(ignored), null);
    }

    assert.equal(formatKeyLabel('Space'), 'SPACE');
    assert.equal(formatKeyLabel('Escape'), 'ESC');
    assert.equal(formatKeyLabel('ArrowUp'), 'ArrowUp');
    assert.equal(formatGamepadButton(0), 'A (Btn 0)');
    assert.equal(formatGamepadButton(12), 'D-Pad ↑');
    assert.equal(formatGamepadButton(20), 'Btn 20');
  });

  it('detects built-in presets and custom layouts accurately', () => {
    assert.equal(detectPreset(KEYBOARD_PRESETS.qwerty), 'qwerty');
    assert.equal(detectPreset(KEYBOARD_PRESETS.azerty), 'azerty');
    assert.equal(detectPreset(KEYBOARD_PRESETS.flechas), 'flechas');

    const custom = { ...KEYBOARD_PRESETS.qwerty, dash: 'K' };
    assert.equal(detectPreset(custom), 'personalizado');
  });

  it('prevents duplicate keyboard and gamepad assignments by swapping cleanly', () => {
    const { keyboard, swappedWith } = assignKeyboardBinding(KEYBOARD_PRESETS.qwerty, 'dash', 'E');
    assert.equal(swappedWith, 'mine');
    assert.equal(keyboard.dash, 'E');
    assert.equal(keyboard.mine, 'Q');
    assert.equal(new Set(Object.values(keyboard)).size, ACTIONS.length);

    const defaults = createDefaultControlsConfig();
    const gpResult = assignGamepadBinding(defaults.gamepad, 'dash', 0);
    assert.equal(gpResult.swappedWith, 'shoot');
    assert.equal(gpResult.gamepad.dash, 0);
    assert.equal(gpResult.gamepad.shoot, 2);
    assert.equal(new Set(Object.values(gpResult.gamepad)).size, ACTIONS.length);
  });
});

describe('keyboard translation layer', () => {
  it('passes through identity QWERTY bindings and unrelated keys', () => {
    assert.deepEqual(resolveKeyboardTranslation(KEYBOARD_PRESETS.qwerty, 'W'), { mode: 'passthrough' });
    assert.deepEqual(resolveKeyboardTranslation(KEYBOARD_PRESETS.qwerty, 'Q'), { mode: 'passthrough' });
    assert.deepEqual(resolveKeyboardTranslation(KEYBOARD_PRESETS.qwerty, 'C'), { mode: 'passthrough' });
  });

  it('remaps AZERTY and Flechas keys to expected RVMPlayer key/code/keyCode values and blocks unbound raw keys', () => {
    const azertyUp = resolveKeyboardTranslation(KEYBOARD_PRESETS.azerty, 'Z');
    assert.equal(azertyUp.mode, 'remap');
    if (azertyUp.mode === 'remap') {
      assert.equal(azertyUp.action, 'up');
      assert.deepEqual(azertyUp.target, { key: 'w', code: 'KeyW', keyCode: 87, normalizedKey: 'W' });
    }

    const azertyLeft = resolveKeyboardTranslation(KEYBOARD_PRESETS.azerty, 'Q');
    assert.equal(azertyLeft.mode, 'remap');
    if (azertyLeft.mode === 'remap') {
      assert.equal(azertyLeft.action, 'left');
      assert.deepEqual(azertyLeft.target, { key: 'a', code: 'KeyA', keyCode: 65, normalizedKey: 'A' });
    }

    const azertyDash = resolveKeyboardTranslation(KEYBOARD_PRESETS.azerty, 'A');
    assert.equal(azertyDash.mode, 'remap');
    if (azertyDash.mode === 'remap') {
      assert.equal(azertyDash.action, 'dash');
      assert.deepEqual(azertyDash.target, { key: 'q', code: 'KeyQ', keyCode: 81, normalizedKey: 'Q' });
    }

    // Raw W is unbound in AZERTY, so it must be blocked to avoid duplicate raw keys
    assert.deepEqual(resolveKeyboardTranslation(KEYBOARD_PRESETS.azerty, 'W'), { mode: 'block' });

    // Flechas remaps ArrowUp -> W and Z -> Space, and blocks raw W/Space
    const flechasShoot = resolveKeyboardTranslation(KEYBOARD_PRESETS.flechas, 'Z');
    assert.equal(flechasShoot.mode, 'remap');
    if (flechasShoot.mode === 'remap') {
      assert.equal(flechasShoot.action, 'shoot');
      assert.deepEqual(flechasShoot.target, { key: ' ', code: 'Space', keyCode: 32, normalizedKey: 'Space' });
    }
    assert.deepEqual(resolveKeyboardTranslation(KEYBOARD_PRESETS.flechas, 'Space'), { mode: 'block' });
  });
});

describe('gamepad evaluation and localStorage persistence', () => {
  it('evaluates D-pad, face buttons, and left stick with deadzone clamping', () => {
    const defaults = createDefaultControlsConfig();
    const makeButtons = (pressedIndices) =>
      Array.from({ length: 16 }, (_, idx) => ({
        pressed: pressedIndices.includes(idx),
        value: pressedIndices.includes(idx) ? 1 : 0,
      }));

    // Below deadzone: no movement
    const idle = evaluateGamepadActions({ axes: [0.15, -0.2], buttons: makeButtons([]) }, defaults.gamepad, 0.25);
    assert.equal(idle.size, 0);

    // Above deadzone + shoot & dash buttons
    const active = evaluateGamepadActions(
      { axes: [-0.8, 0.6], buttons: makeButtons([0, 2, 9]) },
      defaults.gamepad,
      0.25,
    );
    assert.deepEqual(Array.from(active).sort(), ['dash', 'down', 'left', 'pause', 'shoot']);
    assert.equal(clampDeadzone(5), 0.7);
    assert.equal(clampDeadzone(-1), 0.05);
    assert.equal(clampDeadzone(Number.NaN), DEFAULT_DEADZONE);
  });

  it('clears and returns a reused out Set in evaluateGamepadActions without reallocating', () => {
    const defaults = createDefaultControlsConfig();
    const makeButtons = (pressedIndices) =>
      Array.from({ length: 16 }, (_, idx) => ({
        pressed: pressedIndices.includes(idx),
        value: pressedIndices.includes(idx) ? 1 : 0,
      }));

    const reused = new Set(['up', 'mine']);
    const first = evaluateGamepadActions(
      { axes: [0.8, 0], buttons: makeButtons([0]) },
      defaults.gamepad,
      0.25,
      reused,
    );
    assert.strictEqual(first, reused);
    assert.deepEqual(Array.from(reused).sort(), ['right', 'shoot']);

    // Passing null gamepadState clears stale entries and still returns the same Set
    const cleared = evaluateGamepadActions(null, defaults.gamepad, 0.25, reused);
    assert.strictEqual(cleared, reused);
    assert.equal(reused.size, 0);
  });

  it('gates gamepad polling via shouldPollGamepad across lifecycle, visibility, auto-pause, and modal states', () => {
    const base = {
      isDocumentVisible: true,
      hasConnectedGamepad: true,
      emulatorState: 'running',
      isModalOpen: false,
      isAutoPaused: false,
      capturingGpAction: null,
    };

    // Active gameplay on visible tab with connected gamepad
    assert.equal(shouldPollGamepad(base), true);

    // Capturing a gamepad button inside modal on visible tab (with or without portal auto-pause)
    assert.equal(
      shouldPollGamepad({ ...base, emulatorState: 'idle', isModalOpen: true, capturingGpAction: 'shoot' }),
      true,
    );
    assert.equal(
      shouldPollGamepad({ ...base, emulatorState: 'running', isModalOpen: true, capturingGpAction: 'dash' }),
      true,
    );
    assert.equal(
      shouldPollGamepad({
        ...base,
        emulatorState: 'running',
        isModalOpen: true,
        isAutoPaused: true,
        capturingGpAction: 'dash',
      }),
      true,
    );
    assert.equal(
      shouldPollGamepad({
        ...base,
        emulatorState: 'running',
        isModalOpen: false,
        isAutoPaused: true,
        capturingGpAction: 'shoot',
      }),
      true,
    );

    // Non-running emulator states without button capture must not poll
    assert.equal(shouldPollGamepad({ ...base, emulatorState: 'idle' }), false);
    assert.equal(shouldPollGamepad({ ...base, emulatorState: 'booting' }), false);
    assert.equal(shouldPollGamepad({ ...base, emulatorState: 'error' }), false);

    // Auto-paused gameplay without button capture must not poll
    assert.equal(shouldPollGamepad({ ...base, isAutoPaused: true, capturingGpAction: null }), false);

    // Modal open without capturing must not poll even while emulator is running
    assert.equal(shouldPollGamepad({ ...base, isModalOpen: true, capturingGpAction: null }), false);
    assert.equal(
      shouldPollGamepad({ ...base, isModalOpen: true, isAutoPaused: true, capturingGpAction: null }),
      false,
    );

    // Hidden tab or disconnected gamepad must never poll, even while running, auto-paused, or capturing
    assert.equal(shouldPollGamepad({ ...base, isDocumentVisible: false }), false);
    assert.equal(
      shouldPollGamepad({ ...base, isDocumentVisible: false, isModalOpen: true, capturingGpAction: 'shoot' }),
      false,
    );
    assert.equal(
      shouldPollGamepad({
        ...base,
        isDocumentVisible: false,
        isModalOpen: true,
        isAutoPaused: true,
        capturingGpAction: 'shoot',
      }),
      false,
    );
    assert.equal(shouldPollGamepad({ ...base, hasConnectedGamepad: false }), false);
    assert.equal(
      shouldPollGamepad({ ...base, hasConnectedGamepad: false, isModalOpen: true, capturingGpAction: 'shoot' }),
      false,
    );
    assert.equal(
      shouldPollGamepad({
        ...base,
        hasConnectedGamepad: false,
        isModalOpen: true,
        isAutoPaused: true,
        capturingGpAction: 'shoot',
      }),
      false,
    );
  });

  it('round-trips valid configs through JSON and falls back cleanly on invalid payloads', () => {
    const base = applyKeyboardPreset(createDefaultControlsConfig(), 'flechas');
    base.deadzone = 0.4;
    const raw = serializeControlsConfig(base);
    const restored = parseControlsConfig(raw);
    assert.deepEqual(restored, base);

    const invalid = parseControlsConfig('{not valid json');
    assert.deepEqual(invalid, createDefaultControlsConfig());

    // Duplicate keyboard keys in corrupted storage fall back to defaults
    const dupes = parseControlsConfig(
      JSON.stringify({
        preset: 'personalizado',
        keyboard: { ...KEYBOARD_PRESETS.qwerty, dash: 'W' },
      }),
    );
    assert.deepEqual(dupes, createDefaultControlsConfig());

    // Stored Tab or modifier/lock keys self-heal by falling back to default QWERTY bindings
    for (const ignored of ['Tab', 'Shift', 'Control', 'Alt', 'CapsLock']) {
      const trapped = parseControlsConfig(
        JSON.stringify({
          preset: 'personalizado',
          keyboard: { ...KEYBOARD_PRESETS.qwerty, dash: ignored },
        }),
      );
      assert.deepEqual(trapped, createDefaultControlsConfig());
    }
  });

  it('falls back on duplicate, non-string, or ignored modifier keys for directional shoot bindings and mute', () => {
    const defaults = createDefaultControlsConfig();

    // Duplicate keys on directional shoot bindings (colliding with legacy or sibling shoot keys)
    for (const overrides of [
      { shootUp: 'W' },
      { shootDown: 'ArrowUp' },
      { shootLeft: 'Space' },
      { shootRight: 'ArrowLeft' },
    ]) {
      const parsed = parseControlsConfig(
        JSON.stringify({
          preset: 'personalizado',
          keyboard: { ...KEYBOARD_PRESETS.qwerty, ...overrides },
        }),
      );
      assert.deepEqual(parsed, defaults);
    }

    // Duplicate keys on mute (colliding with legacy or directional shoot keys)
    for (const duplicateMute of ['W', 'ArrowUp', 'Space']) {
      const parsed = parseControlsConfig(
        JSON.stringify({
          preset: 'personalizado',
          keyboard: { ...KEYBOARD_PRESETS.qwerty, mute: duplicateMute },
        }),
      );
      assert.deepEqual(parsed, defaults);
    }

    // Non-string values on directional shoot bindings and mute
    for (const nonString of [null, 42, true, {}, []]) {
      const badShoot = parseControlsConfig(
        JSON.stringify({
          preset: 'personalizado',
          keyboard: { ...KEYBOARD_PRESETS.qwerty, shootUp: nonString },
        }),
      );
      assert.deepEqual(badShoot, defaults);

      const badMute = parseControlsConfig(
        JSON.stringify({
          preset: 'personalizado',
          keyboard: { ...KEYBOARD_PRESETS.qwerty, mute: nonString },
        }),
      );
      assert.deepEqual(badMute, defaults);
    }

    // Ignored modifier/lock keys on directional shoot bindings and mute
    for (const ignored of ['Tab', 'Shift', 'Control', 'Alt', 'CapsLock']) {
      const badShoot = parseControlsConfig(
        JSON.stringify({
          preset: 'personalizado',
          keyboard: { ...KEYBOARD_PRESETS.qwerty, shootRight: ignored },
        }),
      );
      assert.deepEqual(badShoot, defaults);

      const badMute = parseControlsConfig(
        JSON.stringify({
          preset: 'personalizado',
          keyboard: { ...KEYBOARD_PRESETS.qwerty, mute: ignored },
        }),
      );
      assert.deepEqual(badMute, defaults);
    }

    // Valid lowercase directional shoot and mute keys normalize cleanly without falling back
    const validCustom = parseControlsConfig(
      JSON.stringify({
        preset: 'personalizado',
        keyboard: { ...KEYBOARD_PRESETS.qwerty, shootUp: 'i', mute: 'n' },
      }),
    );
    assert.equal(validCustom.preset, 'personalizado');
    assert.equal(validCustom.keyboard.shootUp, 'I');
    assert.equal(validCustom.keyboard.mute, 'N');
  });

  it('exposes 4-way directional shoot actions and maps arrows in qwerty/azerty and I/K/J/L in flechas', () => {
    assert.equal(ACTIONS.length, 13);
    assert.equal(KEYBOARD_PRESETS.qwerty.shootUp, 'ArrowUp');
    assert.equal(KEYBOARD_PRESETS.qwerty.shootDown, 'ArrowDown');
    assert.equal(KEYBOARD_PRESETS.qwerty.shootLeft, 'ArrowLeft');
    assert.equal(KEYBOARD_PRESETS.qwerty.shootRight, 'ArrowRight');

    assert.equal(KEYBOARD_PRESETS.azerty.shootUp, 'ArrowUp');
    assert.equal(KEYBOARD_PRESETS.azerty.shootDown, 'ArrowDown');
    assert.equal(KEYBOARD_PRESETS.azerty.shootLeft, 'ArrowLeft');
    assert.equal(KEYBOARD_PRESETS.azerty.shootRight, 'ArrowRight');

    assert.equal(KEYBOARD_PRESETS.flechas.shootUp, 'I');
    assert.equal(KEYBOARD_PRESETS.flechas.shootDown, 'K');
    assert.equal(KEYBOARD_PRESETS.flechas.shootLeft, 'J');
    assert.equal(KEYBOARD_PRESETS.flechas.shootRight, 'L');

    // QWERTY arrow aim passes through directly to emulator
    assert.deepEqual(resolveKeyboardTranslation(KEYBOARD_PRESETS.qwerty, 'ArrowUp'), { mode: 'passthrough' });
    assert.deepEqual(resolveKeyboardTranslation(KEYBOARD_PRESETS.qwerty, 'ArrowRight'), { mode: 'passthrough' });

    // Flechas remaps I/K/J/L -> ArrowUp/ArrowDown/ArrowLeft/ArrowRight
    const flechasShootUp = resolveKeyboardTranslation(KEYBOARD_PRESETS.flechas, 'I');
    assert.equal(flechasShootUp.mode, 'remap');
    if (flechasShootUp.mode === 'remap') {
      assert.equal(flechasShootUp.action, 'shootUp');
      assert.deepEqual(flechasShootUp.target, {
        key: 'ArrowUp',
        code: 'ArrowUp',
        keyCode: 38,
        normalizedKey: 'ArrowUp',
      });
    }
    const flechasShootRight = resolveKeyboardTranslation(KEYBOARD_PRESETS.flechas, 'L');
    assert.equal(flechasShootRight.mode, 'remap');
    if (flechasShootRight.mode === 'remap') {
      assert.equal(flechasShootRight.action, 'shootRight');
      assert.deepEqual(flechasShootRight.target, {
        key: 'ArrowRight',
        code: 'ArrowRight',
        keyCode: 39,
        normalizedKey: 'ArrowRight',
      });
    }
  });

  it('evaluates gamepad right-stick axes[2] and axes[3] independently from left-stick movement', () => {
    const defaults = createDefaultControlsConfig();
    const makeButtons = (pressedIndices) =>
      Array.from({ length: 16 }, (_, idx) => ({
        pressed: pressedIndices.includes(idx),
        value: pressedIndices.includes(idx) ? 1 : 0,
      }));

    // Left stick moving left while right stick aims right and up
    const twinStick = evaluateGamepadActions(
      { axes: [-0.8, 0.0, 0.75, -0.6], buttons: makeButtons([]) },
      defaults.gamepad,
      0.25,
    );
    assert.deepEqual(Array.from(twinStick).sort(), ['left', 'shootRight', 'shootUp']);

    // Right stick within deadzone produces no shoot actions
    const insideDeadzone = evaluateGamepadActions(
      { axes: [0.0, 0.5, 0.2, -0.24], buttons: makeButtons([]) },
      defaults.gamepad,
      0.25,
    );
    assert.deepEqual(Array.from(insideDeadzone).sort(), ['down']);

    // Right stick down + left
    const downLeft = evaluateGamepadActions(
      { axes: [0.0, 0.0, -0.9, 0.9], buttons: makeButtons([]) },
      defaults.gamepad,
      0.25,
    );
    assert.deepEqual(Array.from(downLeft).sort(), ['shootDown', 'shootLeft']);
  });

  it('migrates legacy 8-action tradams.controls.v1 configs without discarding custom bindings', () => {
    // 1. Legacy QWERTY -> backfills Arrow keys and preserves qwerty preset
    const legacyQwerty = parseControlsConfig(
      JSON.stringify({
        preset: 'qwerty',
        keyboard: {
          up: 'W',
          down: 'S',
          left: 'A',
          right: 'D',
          shoot: 'Space',
          mine: 'E',
          dash: 'Q',
          pause: 'Escape',
        },
        gamepad: { up: 12, down: 13, left: 14, right: 15, shoot: 0, mine: 1, dash: 2, pause: 9 },
        deadzone: 0.3,
      }),
    );
    assert.equal(legacyQwerty.preset, 'qwerty');
    assert.deepEqual(legacyQwerty.keyboard, KEYBOARD_PRESETS.qwerty);
    assert.equal(legacyQwerty.deadzone, 0.3);

    // 2. Legacy Flechas -> backfills I/K/J/L and preserves flechas preset
    const legacyFlechas = parseControlsConfig(
      JSON.stringify({
        preset: 'flechas',
        keyboard: {
          up: 'ArrowUp',
          down: 'ArrowDown',
          left: 'ArrowLeft',
          right: 'ArrowRight',
          shoot: 'Z',
          mine: 'X',
          dash: 'C',
          pause: 'Escape',
        },
        deadzone: 0.35,
      }),
    );
    assert.equal(legacyFlechas.preset, 'flechas');
    assert.deepEqual(legacyFlechas.keyboard, KEYBOARD_PRESETS.flechas);
    assert.equal(legacyFlechas.deadzone, 0.35);

    // 3. Legacy custom profile -> preserves custom bindings and backfills non-colliding shoot keys
    const legacyCustom = parseControlsConfig(
      JSON.stringify({
        preset: 'personalizado',
        keyboard: {
          up: 'W',
          down: 'S',
          left: 'A',
          right: 'D',
          shoot: 'Space',
          mine: 'M',
          dash: 'X',
          pause: 'P',
        },
        deadzone: 0.2,
      }),
    );
    assert.equal(legacyCustom.preset, 'personalizado');
    assert.equal(legacyCustom.keyboard.mine, 'M');
    assert.equal(legacyCustom.keyboard.dash, 'X');
    assert.equal(legacyCustom.keyboard.pause, 'P');
    assert.equal(legacyCustom.keyboard.shootUp, 'ArrowUp');
    assert.equal(legacyCustom.keyboard.shootDown, 'ArrowDown');
    assert.equal(legacyCustom.keyboard.shootLeft, 'ArrowLeft');
    assert.equal(legacyCustom.keyboard.shootRight, 'ArrowRight');
    assert.equal(new Set(Object.values(legacyCustom.keyboard)).size, ACTIONS.length);

    // 4. Legacy custom arrow-movement profile -> backfills I/K/J/L without colliding with Arrow movement
    const legacyCustomArrows = parseControlsConfig(
      JSON.stringify({
        preset: 'personalizado',
        keyboard: {
          up: 'ArrowUp',
          down: 'ArrowDown',
          left: 'ArrowLeft',
          right: 'ArrowRight',
          shoot: 'Space',
          mine: 'X',
          dash: 'C',
          pause: 'P',
        },
      }),
    );
    assert.equal(legacyCustomArrows.preset, 'personalizado');
    assert.equal(legacyCustomArrows.keyboard.up, 'ArrowUp');
    assert.equal(legacyCustomArrows.keyboard.shoot, 'Space');
    assert.equal(legacyCustomArrows.keyboard.pause, 'P');
    assert.equal(legacyCustomArrows.keyboard.shootUp, 'I');
    assert.equal(legacyCustomArrows.keyboard.shootDown, 'K');
    assert.equal(legacyCustomArrows.keyboard.shootLeft, 'J');
    assert.equal(legacyCustomArrows.keyboard.shootRight, 'L');
    assert.equal(new Set(Object.values(legacyCustomArrows.keyboard)).size, ACTIONS.length);
  });

  it('includes mute (KeyM / Btn 8) in all presets and preserves legacy 8-action saved configs', () => {
    assert.equal(KEYBOARD_PRESETS.qwerty.mute, 'M');
    assert.equal(KEYBOARD_PRESETS.azerty.mute, 'M');
    assert.equal(KEYBOARD_PRESETS.flechas.mute, 'M');
    const legacyWithM = parseControlsConfig(
      JSON.stringify({
        preset: 'personalizado',
        keyboard: {
          up: 'W',
          down: 'S',
          left: 'A',
          right: 'D',
          shoot: 'Space',
          mine: 'E',
          dash: 'M',
          pause: 'Escape',
        },
      }),
    );
    assert.equal(legacyWithM.keyboard.dash, 'M');
    assert.notEqual(legacyWithM.keyboard.mute, 'M');
    assert.equal(new Set(Object.values(legacyWithM.keyboard)).size, ACTIONS.length);
  });

  it('defaults autoPauseOnBlur to true, round-trips boolean values, and falls back to true for legacy payloads', () => {
    const defaults = createDefaultControlsConfig();
    assert.equal(defaults.autoPauseOnBlur, true);

    const disabled = { ...defaults, autoPauseOnBlur: false };
    const serializedDisabled = serializeControlsConfig(disabled);
    assert.equal(JSON.parse(serializedDisabled).autoPauseOnBlur, false);
    assert.equal(parseControlsConfig(serializedDisabled).autoPauseOnBlur, false);

    const enabled = { ...defaults, autoPauseOnBlur: true };
    const serializedEnabled = serializeControlsConfig(enabled);
    assert.equal(JSON.parse(serializedEnabled).autoPauseOnBlur, true);
    assert.equal(parseControlsConfig(serializedEnabled).autoPauseOnBlur, true);

    // Legacy tradams.controls.v1 payload without autoPauseOnBlur defaults to true
    const legacyPayload = JSON.stringify({
      preset: 'qwerty',
      keyboard: { ...KEYBOARD_PRESETS.qwerty },
      gamepad: { ...defaults.gamepad },
      deadzone: 0.3,
    });
    const parsedLegacy = parseControlsConfig(legacyPayload);
    assert.equal(parsedLegacy.autoPauseOnBlur, true);
    assert.equal(parsedLegacy.deadzone, 0.3);

    // Invalid non-boolean autoPauseOnBlur falls back to true
    const invalidFlagPayload = JSON.stringify({
      preset: 'qwerty',
      keyboard: { ...KEYBOARD_PRESETS.qwerty },
      gamepad: { ...defaults.gamepad },
      deadzone: 0.25,
      autoPauseOnBlur: 'false',
    });
    assert.equal(parseControlsConfig(invalidFlagPayload).autoPauseOnBlur, true);
  });

  it('reads and writes controls config via STORAGE_KEY and survives storage errors', () => {
    const storage = createMemoryStorage();

    const custom = applyKeyboardPreset(createDefaultControlsConfig(), 'azerty');
    custom.deadzone = 0.35;
    custom.autoPauseOnBlur = false;

    writeControlsConfig(custom, storage);
    assert.equal(storage.map.has(STORAGE_KEY), true);
    assert.deepEqual(readControlsConfig(storage), custom);

    const throwingStorage = createThrowingStorage();

    assert.deepEqual(readControlsConfig(throwingStorage), createDefaultControlsConfig());
    assert.doesNotThrow(() => writeControlsConfig(custom, throwingStorage));
    assert.deepEqual(readControlsConfig(null), createDefaultControlsConfig());
    assert.doesNotThrow(() => writeControlsConfig(custom, null));
    assert.deepEqual(readControlsConfig(undefined), createDefaultControlsConfig());
    assert.doesNotThrow(() => writeControlsConfig(custom, undefined));
  });
});
