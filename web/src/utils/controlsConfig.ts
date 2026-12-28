import { CPC_KEYS, type CpcKeySpec } from './cpcKeyboard.ts';
import {
  getLocalStorage,
  readStorageItem,
  writeStorageItem,
  type StorageLike,
} from './storage.ts';

export type ActionId =
  | 'up'
  | 'down'
  | 'left'
  | 'right'
  | 'shoot'
  | 'shootUp'
  | 'shootDown'
  | 'shootLeft'
  | 'shootRight'
  | 'mine'
  | 'dash'
  | 'pause'
  | 'mute';

export type PresetName = 'qwerty' | 'azerty' | 'flechas' | 'personalizado';
export type BuiltinPresetName = Exclude<PresetName, 'personalizado'>;

export interface EmulatorKeySpec {
  readonly key: string;
  readonly code: string;
  readonly keyCode: number;
  readonly normalizedKey: string;
}

export interface ActionDefinition {
  readonly id: ActionId;
  readonly label: string;
  readonly target: EmulatorKeySpec;
}

export type KeyboardBindings = Record<ActionId, string>;
export type GamepadBindings = Record<ActionId, number>;

export interface ControlsConfig {
  preset: PresetName;
  keyboard: KeyboardBindings;
  gamepad: GamepadBindings;
  deadzone: number;
  autoPauseOnBlur: boolean;
}

export interface GamepadButtonLike {
  readonly pressed: boolean;
  readonly value?: number;
}

export interface GamepadStateLike {
  readonly axes: readonly number[];
  readonly buttons: readonly GamepadButtonLike[];
}

export type EmulatorLifecycleState = 'idle' | 'booting' | 'running' | 'error';

export interface GamepadPollingState {
  readonly isDocumentVisible: boolean;
  readonly hasConnectedGamepad: boolean;
  readonly emulatorState: EmulatorLifecycleState;
  readonly isModalOpen: boolean;
  readonly capturingGpAction: ActionId | null;
}

export type TranslationResult =
  | { readonly mode: 'passthrough' }
  | { readonly mode: 'block' }
  | { readonly mode: 'remap'; readonly action: ActionId; readonly target: EmulatorKeySpec };

export const STORAGE_KEY = 'tradams.controls.v1';
export const DEFAULT_DEADZONE = 0.25;
export const MIN_DEADZONE = 0.05;
export const MAX_DEADZONE = 0.7;
export const DEFAULT_AUTO_PAUSE_ON_BLUR = true;

function toEmulatorKeySpec(spec: CpcKeySpec): EmulatorKeySpec {
  return {
    key: spec.key,
    code: spec.code,
    keyCode: spec.keyCode,
    normalizedKey: spec.normalizedKey,
  };
}

export const ACTIONS: readonly ActionDefinition[] = [
  {
    id: 'up',
    label: 'Arriba',
    target: toEmulatorKeySpec(CPC_KEYS.w),
  },
  {
    id: 'down',
    label: 'Abajo',
    target: toEmulatorKeySpec(CPC_KEYS.s),
  },
  {
    id: 'left',
    label: 'Izquierda',
    target: toEmulatorKeySpec(CPC_KEYS.a),
  },
  {
    id: 'right',
    label: 'Derecha',
    target: toEmulatorKeySpec(CPC_KEYS.d),
  },
  {
    id: 'shoot',
    label: 'Disparar',
    target: toEmulatorKeySpec(CPC_KEYS.space),
  },
  {
    id: 'shootUp',
    label: 'Disparar arriba',
    target: { key: 'ArrowUp', code: 'ArrowUp', keyCode: 38, normalizedKey: 'ArrowUp' },
  },
  {
    id: 'shootDown',
    label: 'Disparar abajo',
    target: { key: 'ArrowDown', code: 'ArrowDown', keyCode: 40, normalizedKey: 'ArrowDown' },
  },
  {
    id: 'shootLeft',
    label: 'Disparar izquierda',
    target: { key: 'ArrowLeft', code: 'ArrowLeft', keyCode: 37, normalizedKey: 'ArrowLeft' },
  },
  {
    id: 'shootRight',
    label: 'Disparar derecha',
    target: { key: 'ArrowRight', code: 'ArrowRight', keyCode: 39, normalizedKey: 'ArrowRight' },
  },
  {
    id: 'mine',
    label: 'Colocar mina',
    target: toEmulatorKeySpec(CPC_KEYS.e),
  },
  {
    id: 'dash',
    label: 'Dash defensivo',
    target: toEmulatorKeySpec(CPC_KEYS.q),
  },
  {
    id: 'pause',
    label: 'Pausa & minimapa',
    target: toEmulatorKeySpec(CPC_KEYS.escape),
  },
  {
    id: 'mute',
    label: 'Silenciar audio',
    target: { key: 'm', code: 'KeyM', keyCode: 77, normalizedKey: 'M' },
  },
] as const;

export const ACTION_BY_ID: Readonly<Record<ActionId, ActionDefinition>> = Object.fromEntries(
  ACTIONS.map((action) => [action.id, action]),
) as Record<ActionId, ActionDefinition>;

const LOCALIZED_ACTION_LABELS: Readonly<Record<'es' | 'en', Readonly<Record<ActionId, string>>>> = {
  es: {
    up: 'Arriba',
    down: 'Abajo',
    left: 'Izquierda',
    right: 'Derecha',
    shoot: 'Disparar',
    mine: 'Colocar mina',
    dash: 'Dash defensivo',
    pause: 'Pausa & minimapa',
  },
  en: {
    up: 'Up',
    down: 'Down',
    left: 'Left',
    right: 'Right',
    shoot: 'Shoot',
    mine: 'Place mine',
    dash: 'Defensive dash',
    pause: 'Pause & minimap',
  },
};

export function getActionLabel(actionId: ActionId, locale: 'es' | 'en' = 'es'): string {
  return LOCALIZED_ACTION_LABELS[locale]?.[actionId] ?? ACTION_BY_ID[actionId].label;
}

const NATIVE_EMULATOR_KEYS = new Set<string>(ACTIONS.map((action) => action.target.normalizedKey));

export const KEYBOARD_PRESETS: Readonly<Record<BuiltinPresetName, Readonly<KeyboardBindings>>> = {
  qwerty: {
    up: 'W',
    down: 'S',
    left: 'A',
    right: 'D',
    shoot: 'Space',
    shootUp: 'ArrowUp',
    shootDown: 'ArrowDown',
    shootLeft: 'ArrowLeft',
    shootRight: 'ArrowRight',
    mine: 'E',
    dash: 'Q',
    pause: 'Escape',
    mute: 'M',
  },
  azerty: {
    up: 'Z',
    down: 'S',
    left: 'Q',
    right: 'D',
    shoot: 'Space',
    shootUp: 'ArrowUp',
    shootDown: 'ArrowDown',
    shootLeft: 'ArrowLeft',
    shootRight: 'ArrowRight',
    mine: 'E',
    dash: 'A',
    pause: 'Escape',
    mute: 'M',
  },
  flechas: {
    up: 'ArrowUp',
    down: 'ArrowDown',
    left: 'ArrowLeft',
    right: 'ArrowRight',
    shoot: 'Z',
    shootUp: 'I',
    shootDown: 'K',
    shootLeft: 'J',
    shootRight: 'L',
    mine: 'X',
    dash: 'C',
    pause: 'Escape',
    mute: 'M',
  },
};

export const DEFAULT_GAMEPAD_BINDINGS: Readonly<GamepadBindings> = {
  up: 12,
  down: 13,
  left: 14,
  right: 15,
  shoot: 0,
  shootUp: 3,
  shootDown: 7,
  shootLeft: 4,
  shootRight: 5,
  mine: 1,
  dash: 2,
  pause: 9,
  mute: 8,
};

const GAMEPAD_BUTTON_LABELS: Readonly<Record<number, string>> = {
  0: 'A (Btn 0)',
  1: 'B (Btn 1)',
  2: 'X (Btn 2)',
  3: 'Y (Btn 3)',
  4: 'LB (Btn 4)',
  5: 'RB (Btn 5)',
  6: 'LT (Btn 6)',
  7: 'RT (Btn 7)',
  8: 'Select (Btn 8)',
  9: 'Start (Btn 9)',
  10: 'L3 (Btn 10)',
  11: 'R3 (Btn 11)',
  12: 'D-Pad ↑',
  13: 'D-Pad ↓',
  14: 'D-Pad ←',
  15: 'D-Pad →',
};

const IGNORED_KEYS = new Set([
  'Unidentified',
  'Dead',
  'Process',
  'Meta',
  'OS',
  'ContextMenu',
  'Tab',
  'Shift',
  'Control',
  'Alt',
  'AltGraph',
  'CapsLock',
  'NumLock',
  'ScrollLock',
]);

export function createDefaultControlsConfig(): ControlsConfig {
  return {
    preset: 'qwerty',
    keyboard: { ...KEYBOARD_PRESETS.qwerty },
    gamepad: { ...DEFAULT_GAMEPAD_BINDINGS },
    deadzone: DEFAULT_DEADZONE,
    autoPauseOnBlur: DEFAULT_AUTO_PAUSE_ON_BLUR,
  };
}

export function clampDeadzone(value: number): number {
  if (!Number.isFinite(value)) return DEFAULT_DEADZONE;
  const clamped = Math.min(MAX_DEADZONE, Math.max(MIN_DEADZONE, value));
  return Math.round(clamped * 100) / 100;
}

export function normalizeKeyboardKey(rawKey: string): string | null {
  if (typeof rawKey !== 'string' || rawKey.length === 0) return null;
  if (IGNORED_KEYS.has(rawKey)) return null;
  if (rawKey === ' ' || rawKey === 'Spacebar' || rawKey === 'Space') return 'Space';
  if (rawKey === 'Esc' || rawKey === 'Escape') return 'Escape';
  if (rawKey.length === 1) return rawKey.toUpperCase();
  return rawKey;
}

export function formatKeyLabel(normalizedKey: string): string {
  if (normalizedKey === 'Space') return 'SPACE';
  if (normalizedKey === 'Escape') return 'ESC';
  if (normalizedKey === 'Control') return 'CTRL';
  if (normalizedKey === 'Shift') return 'SHIFT';
  if (normalizedKey === 'Enter') return 'ENTER';
  if (normalizedKey === 'Backspace') return 'BKSP';
  return normalizedKey;
}

export function formatGamepadButton(buttonIndex: number): string {
  if (!Number.isInteger(buttonIndex) || buttonIndex < 0) return '—';
  return GAMEPAD_BUTTON_LABELS[buttonIndex] ?? `Btn ${buttonIndex}`;
}

export function detectPreset(keyboard: Readonly<KeyboardBindings>): PresetName {
  const presetNames: BuiltinPresetName[] = ['qwerty', 'azerty', 'flechas'];
  for (const name of presetNames) {
    const preset = KEYBOARD_PRESETS[name];
    let matches = true;
    for (const action of ACTIONS) {
      if (keyboard[action.id] !== preset[action.id]) {
        matches = false;
        break;
      }
    }
    if (matches) return name;
  }
  return 'personalizado';
}

export function applyKeyboardPreset(
  config: ControlsConfig,
  presetName: BuiltinPresetName,
): ControlsConfig {
  return {
    ...config,
    preset: presetName,
    keyboard: { ...KEYBOARD_PRESETS[presetName] },
  };
}

export function assignKeyboardBinding(
  keyboard: Readonly<KeyboardBindings>,
  action: ActionId,
  newKey: string,
): { keyboard: KeyboardBindings; swappedWith: ActionId | null } {
  const next: KeyboardBindings = { ...keyboard };
  const previousKey = next[action];
  let swappedWith: ActionId | null = null;

  for (const item of ACTIONS) {
    if (item.id !== action && next[item.id] === newKey) {
      next[item.id] = previousKey;
      swappedWith = item.id;
      break;
    }
  }

  next[action] = newKey;
  return { keyboard: next, swappedWith };
}

export function assignGamepadBinding(
  gamepad: Readonly<GamepadBindings>,
  action: ActionId,
  buttonIndex: number,
): { gamepad: GamepadBindings; swappedWith: ActionId | null } {
  const next: GamepadBindings = { ...gamepad };
  const previousButton = next[action];
  let swappedWith: ActionId | null = null;

  for (const item of ACTIONS) {
    if (item.id !== action && next[item.id] === buttonIndex) {
      next[item.id] = previousButton;
      swappedWith = item.id;
      break;
    }
  }

  next[action] = buttonIndex;
  return { gamepad: next, swappedWith };
}

export function resolveKeyboardTranslation(
  keyboard: Readonly<KeyboardBindings>,
  normalizedKey: string,
): TranslationResult {
  for (const action of ACTIONS) {
    if (keyboard[action.id] === normalizedKey) {
      if (action.target.normalizedKey === normalizedKey) {
        return { mode: 'passthrough' };
      }
      return {
        mode: 'remap',
        action: action.id,
        target: action.target,
      };
    }
  }

  if (NATIVE_EMULATOR_KEYS.has(normalizedKey)) {
    return { mode: 'block' };
  }

  return { mode: 'passthrough' };
}

export function shouldPollGamepad(state: GamepadPollingState): boolean {
  if (!state.isDocumentVisible || !state.hasConnectedGamepad) {
    return false;
  }
  return (
    state.capturingGpAction !== null ||
    (state.emulatorState === 'running' && !state.isModalOpen)
  );
}

export function evaluateGamepadActions(
  gamepadState: GamepadStateLike | null | undefined,
  bindings: Readonly<GamepadBindings>,
  deadzone: number = DEFAULT_DEADZONE,
  out: Set<ActionId> = new Set<ActionId>(),
): Set<ActionId> {
  out.clear();
  if (!gamepadState) return out;

  const dz = clampDeadzone(deadzone);
  const buttons = gamepadState.buttons ?? [];
  const axes = gamepadState.axes ?? [];

  for (const action of ACTIONS) {
    const idx = bindings[action.id];
    const btn = buttons[idx];
    if (btn && (btn.pressed || (typeof btn.value === 'number' && btn.value > 0.5))) {
      out.add(action.id);
    }
  }

  const axisX = axes[0] ?? 0;
  const axisY = axes[1] ?? 0;
  if (axisX < -dz) out.add('left');
  if (axisX > dz) out.add('right');
  if (axisY < -dz) out.add('up');
  if (axisY > dz) out.add('down');

  const rightAxisX = axes[2] ?? 0;
  const rightAxisY = axes[3] ?? 0;
  if (rightAxisX < -dz) out.add('shootLeft');
  if (rightAxisX > dz) out.add('shootRight');
  if (rightAxisY < -dz) out.add('shootUp');
  if (rightAxisY > dz) out.add('shootDown');

  return out;
}

export function serializeControlsConfig(config: Readonly<ControlsConfig>): string {
  return JSON.stringify({
    preset: config.preset,
    keyboard: config.keyboard,
    gamepad: config.gamepad,
    deadzone: clampDeadzone(config.deadzone),
    autoPauseOnBlur:
      typeof config.autoPauseOnBlur === 'boolean'
        ? config.autoPauseOnBlur
        : DEFAULT_AUTO_PAUSE_ON_BLUR,
  });
}

const LEGACY_ACTION_IDS: readonly ActionId[] = [
  'up',
  'down',
  'left',
  'right',
  'shoot',
  'mine',
  'dash',
  'pause',
];

const DIRECTIONAL_SHOOT_ACTION_IDS: readonly ActionId[] = [
  'shootUp',
  'shootDown',
  'shootLeft',
  'shootRight',
];

const DIRECTIONAL_SHOOT_FALLBACK_KEYS: readonly string[] = [
  'ArrowUp',
  'ArrowDown',
  'ArrowLeft',
  'ArrowRight',
  'I',
  'K',
  'J',
  'L',
  'U',
  'O',
  'H',
  'N',
];

function detectBackfillPreset(
  legacyKeyboard: Partial<KeyboardBindings>,
  storedPreset: unknown,
): BuiltinPresetName {
  const presetNames: BuiltinPresetName[] = ['qwerty', 'azerty', 'flechas'];
  for (const name of presetNames) {
    const preset = KEYBOARD_PRESETS[name];
    if (LEGACY_ACTION_IDS.every((id) => legacyKeyboard[id] === preset[id])) {
      return name;
    }
  }
  if (storedPreset === 'flechas' || storedPreset === 'azerty' || storedPreset === 'qwerty') {
    return storedPreset;
  }
  const usedValues = new Set(LEGACY_ACTION_IDS.map((id) => legacyKeyboard[id]));
  if (
    usedValues.has('ArrowUp') ||
    usedValues.has('ArrowDown') ||
    usedValues.has('ArrowLeft') ||
    usedValues.has('ArrowRight')
  ) {
    return 'flechas';
  }
  return 'qwerty';
}

export function parseControlsConfig(raw: string | null | undefined): ControlsConfig {
  const fallback = createDefaultControlsConfig();
  if (!raw || typeof raw !== 'string') return fallback;

  try {
    const parsed = JSON.parse(raw) as Record<string, unknown>;
    if (!parsed || typeof parsed !== 'object') return fallback;

    const keyboardObj =
      parsed.keyboard && typeof parsed.keyboard === 'object'
        ? (parsed.keyboard as Record<string, unknown>)
        : {};
    const gamepadObj =
      parsed.gamepad && typeof parsed.gamepad === 'object'
        ? (parsed.gamepad as Record<string, unknown>)
        : {};

    const keyboard: KeyboardBindings = { ...fallback.keyboard };
    const usedKeys = new Set<string>();
    for (const actionId of LEGACY_ACTION_IDS) {
      const candidate = normalizeKeyboardKey(
        typeof keyboardObj[actionId] === 'string' ? (keyboardObj[actionId] as string) : '',
      );
      if (candidate && !usedKeys.has(candidate)) {
        keyboard[actionId] = candidate;
        usedKeys.add(candidate);
      } else {
        return fallback;
      }
    }

    const backfillPreset = detectBackfillPreset(keyboard, parsed.preset);
    const primaryBackfill = KEYBOARD_PRESETS[backfillPreset];
    const secondaryBackfill =
      backfillPreset === 'flechas' ? KEYBOARD_PRESETS.qwerty : KEYBOARD_PRESETS.flechas;

    const missingDirectional: ActionId[] = [];
    for (const actionId of DIRECTIONAL_SHOOT_ACTION_IDS) {
      if (keyboardObj[actionId] === undefined) {
        missingDirectional.push(actionId);
        continue;
      }
      const candidate = normalizeKeyboardKey(
        typeof keyboardObj[actionId] === 'string' ? (keyboardObj[actionId] as string) : '',
      );
      if (candidate && !usedKeys.has(candidate)) {
        keyboard[actionId] = candidate;
        usedKeys.add(candidate);
      } else {
        return fallback;
      }
    }

    for (const actionId of missingDirectional) {
      const candidates = [
        primaryBackfill[actionId],
        secondaryBackfill[actionId],
        ...DIRECTIONAL_SHOOT_FALLBACK_KEYS,
      ];
      const chosen = candidates.find((key) => !usedKeys.has(key));
      if (!chosen) return fallback;
      keyboard[actionId] = chosen;
      usedKeys.add(chosen);
    }

    const fallbackMutePool = ['M', 'N', 'K', 'L', 'F10', 'F9', 'F8', 'F7'];
    if (keyboardObj.mute === undefined) {
      const defaultKey = fallback.keyboard.mute;
      const chosen = !usedKeys.has(defaultKey)
        ? defaultKey
        : fallbackMutePool.find((k) => !usedKeys.has(k));
      if (!chosen) return fallback;
      keyboard.mute = chosen;
      usedKeys.add(chosen);
    } else {
      const candidate = normalizeKeyboardKey(
        typeof keyboardObj.mute === 'string' ? keyboardObj.mute : '',
      );
      if (candidate && !usedKeys.has(candidate)) {
        keyboard.mute = candidate;
        usedKeys.add(candidate);
      } else {
        return fallback;
      }
    }

    const gamepad: GamepadBindings = { ...fallback.gamepad };
    const usedButtons = new Set<number>();
    const missingGamepad: ActionId[] = [];
    for (const action of ACTIONS) {
      const candidate = gamepadObj[action.id];
      if (
        typeof candidate === 'number' &&
        Number.isInteger(candidate) &&
        candidate >= 0 &&
        candidate <= 31 &&
        !usedButtons.has(candidate)
      ) {
        gamepad[action.id] = candidate;
        usedButtons.add(candidate);
      } else {
        missingGamepad.push(action.id);
      }
    }
    for (const actionId of missingGamepad) {
      const defaultBtn = fallback.gamepad[actionId];
      if (!usedButtons.has(defaultBtn)) {
        gamepad[actionId] = defaultBtn;
        usedButtons.add(defaultBtn);
      } else {
        for (let idx = 0; idx <= 31; idx += 1) {
          if (!usedButtons.has(idx)) {
            gamepad[actionId] = idx;
            usedButtons.add(idx);
            break;
          }
        }
      }
    }

    const deadzone =
      typeof parsed.deadzone === 'number' ? clampDeadzone(parsed.deadzone) : fallback.deadzone;

    const autoPauseOnBlur =
      typeof parsed.autoPauseOnBlur === 'boolean'
        ? parsed.autoPauseOnBlur
        : fallback.autoPauseOnBlur;

    return {
      preset: detectPreset(keyboard),
      keyboard,
      gamepad,
      deadzone,
      autoPauseOnBlur,
    };
  } catch {
    return fallback;
  }
}

export function readControlsConfig(storage?: StorageLike | null): ControlsConfig {
  const target = storage === undefined ? getLocalStorage() : storage;
  return parseControlsConfig(readStorageItem(STORAGE_KEY, target));
}

export function writeControlsConfig(
  config: Readonly<ControlsConfig>,
  storage?: StorageLike | null,
): void {
  const target = storage === undefined ? getLocalStorage() : storage;
  writeStorageItem(STORAGE_KEY, serializeControlsConfig(config), target);
}
