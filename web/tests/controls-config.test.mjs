import assert from 'node:assert/strict';
import { describe, it } from 'node:test';

import {
  ACTIONS,
  DEFAULT_DEADZONE,
  KEYBOARD_PRESETS,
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
  resolveKeyboardTranslation,
  serializeControlsConfig,
  shouldPollGamepad,
} from '../src/utils/controlsConfig.ts';

describe('controlsConfig presets and key normalization', () => {
  it('normalizes and formats browser keyboard keys cleanly', () => {
    assert.equal(normalizeKeyboardKey('w'), 'W');
    assert.equal(normalizeKeyboardKey(' '), 'Space');
    assert.equal(normalizeKeyboardKey('Spacebar'), 'Space');
    assert.equal(normalizeKeyboardKey('Esc'), 'Escape');
    assert.equal(normalizeKeyboardKey('ArrowUp'), 'ArrowUp');
    assert.equal(normalizeKeyboardKey('Unidentified'), null);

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

  it('gates gamepad polling via shouldPollGamepad across lifecycle, visibility, and modal states', () => {
    const base = {
      isDocumentVisible: true,
      hasConnectedGamepad: true,
      emulatorState: 'running',
      isModalOpen: false,
      capturingGpAction: null,
    };

    // Active gameplay on visible tab with connected gamepad
    assert.equal(shouldPollGamepad(base), true);

    // Capturing a gamepad button inside modal on visible tab
    assert.equal(
      shouldPollGamepad({ ...base, emulatorState: 'idle', isModalOpen: true, capturingGpAction: 'shoot' }),
      true,
    );
    assert.equal(
      shouldPollGamepad({ ...base, emulatorState: 'running', isModalOpen: true, capturingGpAction: 'dash' }),
      true,
    );

    // Non-running emulator states without button capture must not poll
    assert.equal(shouldPollGamepad({ ...base, emulatorState: 'idle' }), false);
    assert.equal(shouldPollGamepad({ ...base, emulatorState: 'booting' }), false);
    assert.equal(shouldPollGamepad({ ...base, emulatorState: 'error' }), false);

    // Modal open without capturing must not poll even while emulator is running
    assert.equal(shouldPollGamepad({ ...base, isModalOpen: true, capturingGpAction: null }), false);

    // Hidden tab or disconnected gamepad must never poll, even while running or capturing
    assert.equal(shouldPollGamepad({ ...base, isDocumentVisible: false }), false);
    assert.equal(
      shouldPollGamepad({ ...base, isDocumentVisible: false, isModalOpen: true, capturingGpAction: 'shoot' }),
      false,
    );
    assert.equal(shouldPollGamepad({ ...base, hasConnectedGamepad: false }), false);
    assert.equal(
      shouldPollGamepad({ ...base, hasConnectedGamepad: false, isModalOpen: true, capturingGpAction: 'shoot' }),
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
  });
});
