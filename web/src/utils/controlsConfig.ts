export type ActionId =
  | 'up'
  | 'down'
  | 'left'
  | 'right'
  | 'shoot'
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
}

export interface GamepadButtonLike {
  readonly pressed: boolean;
  readonly value?: number;
}

export interface GamepadStateLike {
  readonly axes: readonly number[];
  readonly buttons: readonly GamepadButtonLike[];
}

export type TranslationResult =
  | { readonly mode: 'passthrough' }
  | { readonly mode: 'block' }
  | { readonly mode: 'remap'; readonly action: ActionId; readonly target: EmulatorKeySpec };

export const STORAGE_KEY = 'tradams.controls.v1';
export const DEFAULT_DEADZONE = 0.25;
export const MIN_DEADZONE = 0.05;
export const MAX_DEADZONE = 0.7;

export const ACTIONS: readonly ActionDefinition[] = [
  {
    id: 'up',
    label: 'Arriba',
    target: { key: 'w', code: 'KeyW', keyCode: 87, normalizedKey: 'W' },
  },
  {
    id: 'down',
    label: 'Abajo',
    target: { key: 's', code: 'KeyS', keyCode: 83, normalizedKey: 'S' },
  },
  {
    id: 'left',
    label: 'Izquierda',
    target: { key: 'a', code: 'KeyA', keyCode: 65, normalizedKey: 'A' },
  },
  {
    id: 'right',
    label: 'Derecha',
    target: { key: 'd', code: 'KeyD', keyCode: 68, normalizedKey: 'D' },
  },
  {
    id: 'shoot',
    label: 'Disparar',
    target: { key: ' ', code: 'Space', keyCode: 32, normalizedKey: 'Space' },
  },
  {
    id: 'mine',
    label: 'Colocar mina',
    target: { key: 'e', code: 'KeyE', keyCode: 69, normalizedKey: 'E' },
  },
  {
    id: 'dash',
    label: 'Dash defensivo',
    target: { key: 'q', code: 'KeyQ', keyCode: 81, normalizedKey: 'Q' },
  },
  {
    id: 'pause',
    label: 'Pausa & minimapa',
    target: { key: 'Escape', code: 'Escape', keyCode: 27, normalizedKey: 'Escape' },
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

const NATIVE_EMULATOR_KEYS = new Set<string>(ACTIONS.map((action) => action.target.normalizedKey));

export const KEYBOARD_PRESETS: Readonly<Record<BuiltinPresetName, Readonly<KeyboardBindings>>> = {
  qwerty: {
    up: 'W',
    down: 'S',
    left: 'A',
    right: 'D',
    shoot: 'Space',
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

const IGNORED_KEYS = new Set(['Unidentified', 'Dead', 'Process', 'Meta', 'OS', 'ContextMenu']);

export function createDefaultControlsConfig(): ControlsConfig {
  return {
    preset: 'qwerty',
    keyboard: { ...KEYBOARD_PRESETS.qwerty },
    gamepad: { ...DEFAULT_GAMEPAD_BINDINGS },
    deadzone: DEFAULT_DEADZONE,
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

export function evaluateGamepadActions(
  gamepadState: GamepadStateLike | null | undefined,
  bindings: Readonly<GamepadBindings>,
  deadzone: number = DEFAULT_DEADZONE,
): Set<ActionId> {
  const active = new Set<ActionId>();
  if (!gamepadState) return active;

  const dz = clampDeadzone(deadzone);
  const buttons = gamepadState.buttons ?? [];
  const axes = gamepadState.axes ?? [];

  for (const action of ACTIONS) {
    const idx = bindings[action.id];
    const btn = buttons[idx];
    if (btn && (btn.pressed || (typeof btn.value === 'number' && btn.value > 0.5))) {
      active.add(action.id);
    }
  }

  const axisX = axes[0] ?? 0;
  const axisY = axes[1] ?? 0;
  if (axisX < -dz) active.add('left');
  if (axisX > dz) active.add('right');
  if (axisY < -dz) active.add('up');
  if (axisY > dz) active.add('down');

  return active;
}

export function serializeControlsConfig(config: ControlsConfig): string {
  return JSON.stringify({
    preset: config.preset,
    keyboard: config.keyboard,
    gamepad: config.gamepad,
    deadzone: clampDeadzone(config.deadzone),
  });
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
    const missingOptionalKeyboardActions: ActionId[] = [];
    for (const action of ACTIONS) {
      const rawValue = keyboardObj[action.id];
      if (rawValue === undefined && action.id === 'mute') {
        missingOptionalKeyboardActions.push(action.id);
        continue;
      }
      const candidate = normalizeKeyboardKey(typeof rawValue === 'string' ? rawValue : '');
      if (candidate && !usedKeys.has(candidate)) {
        keyboard[action.id] = candidate;
        usedKeys.add(candidate);
      } else {
        return fallback;
      }
    }

    const fallbackKeyPool = ['M', 'N', 'K', 'L', 'F10', 'F9', 'F8', 'F7'];
    for (const actionId of missingOptionalKeyboardActions) {
      const defaultKey = fallback.keyboard[actionId];
      if (!usedKeys.has(defaultKey)) {
        keyboard[actionId] = defaultKey;
        usedKeys.add(defaultKey);
      } else {
        const spare = fallbackKeyPool.find((k) => !usedKeys.has(k));
        if (!spare) return fallback;
        keyboard[actionId] = spare;
        usedKeys.add(spare);
      }
    }

    const gamepad: GamepadBindings = { ...fallback.gamepad };
    const usedButtons = new Set<number>();
    const missingGamepadActions: ActionId[] = [];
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
        missingGamepadActions.push(action.id);
      }
    }

    for (const actionId of missingGamepadActions) {
      const defaultBtn = fallback.gamepad[actionId];
      if (!usedButtons.has(defaultBtn)) {
        gamepad[actionId] = defaultBtn;
        usedButtons.add(defaultBtn);
      } else {
        for (let btn = 0; btn <= 31; btn += 1) {
          if (!usedButtons.has(btn)) {
            gamepad[actionId] = btn;
            usedButtons.add(btn);
            break;
          }
        }
      }
    }

    const deadzone =
      typeof parsed.deadzone === 'number' ? clampDeadzone(parsed.deadzone) : fallback.deadzone;

    return {
      preset: detectPreset(keyboard),
      keyboard,
      gamepad,
      deadzone,
    };
  } catch {
    return fallback;
  }
}
