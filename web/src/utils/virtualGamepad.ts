import {
  CPC_KEYS,
  createSyntheticKeyboardEvent as createSharedSyntheticKeyboardEvent,
  type CpcKeyId,
} from './cpcKeyboard.ts';
import {
  readStorageItem,
  writeStorageItem,
  type StorageLike,
} from './storage.ts';

export type { StorageLike };

export interface VirtualKeyDefinition {
  id: string;
  key: string;
  code: string;
  keyCode: number;
}

const VIRTUAL_KEY_IDS: readonly CpcKeyId[] = [
  'w',
  'a',
  's',
  'd',
  'space',
  'arrowup',
  'arrowdown',
  'arrowleft',
  'arrowright',
  'e',
  'q',
  'escape',
  'c',
  'm',
];

export const VIRTUAL_KEYS: Readonly<Record<string, VirtualKeyDefinition>> = Object.fromEntries(
  VIRTUAL_KEY_IDS.map((id) => {
    const spec = CPC_KEYS[id];
    return [
      id,
      {
        id: spec.id,
        key: spec.key,
        code: spec.code,
        keyCode: spec.keyCode,
      },
    ];
  }),
);

export const TOUCH_PREF_STORAGE_KEY = 'tradams:touch-controls';
export const TOUCH_LAYOUT_STORAGE_KEY = 'tradams.touchLayout.v1';

export type TouchAimMode = 'twin-stick' | 'classic';

export interface TouchLayoutConfig {
  opacity: number;
  scale: number;
  aimMode: TouchAimMode;
}

export const MIN_TOUCH_OPACITY = 35;
export const MAX_TOUCH_OPACITY = 100;
export const DEFAULT_TOUCH_OPACITY = 85;
export const MIN_TOUCH_SCALE = 80;
export const MAX_TOUCH_SCALE = 125;
export const DEFAULT_TOUCH_SCALE = 100;
export const DEFAULT_TOUCH_AIM_MODE: TouchAimMode = 'twin-stick';

export function createDefaultTouchLayoutConfig(): TouchLayoutConfig {
  return {
    opacity: DEFAULT_TOUCH_OPACITY,
    scale: DEFAULT_TOUCH_SCALE,
    aimMode: DEFAULT_TOUCH_AIM_MODE,
  };
}

export function clampTouchOpacity(value: number): number {
  if (!Number.isFinite(value)) return DEFAULT_TOUCH_OPACITY;
  return Math.round(Math.min(MAX_TOUCH_OPACITY, Math.max(MIN_TOUCH_OPACITY, value)));
}

export function clampTouchScale(value: number): number {
  if (!Number.isFinite(value)) return DEFAULT_TOUCH_SCALE;
  return Math.round(Math.min(MAX_TOUCH_SCALE, Math.max(MIN_TOUCH_SCALE, value)));
}

export function normalizeTouchAimMode(value: unknown): TouchAimMode {
  return value === 'classic' ? 'classic' : 'twin-stick';
}

export function serializeTouchLayoutConfig(config: TouchLayoutConfig): string {
  return JSON.stringify({
    opacity: clampTouchOpacity(config.opacity),
    scale: clampTouchScale(config.scale),
    aimMode: normalizeTouchAimMode(config.aimMode),
  });
}

export function parseTouchLayoutConfig(raw: string | null | undefined): TouchLayoutConfig {
  const fallback = createDefaultTouchLayoutConfig();
  if (!raw || typeof raw !== 'string') return fallback;
  try {
    const parsed = JSON.parse(raw) as Record<string, unknown>;
    if (!parsed || typeof parsed !== 'object') return fallback;
    return {
      opacity: typeof parsed.opacity === 'number' ? clampTouchOpacity(parsed.opacity) : fallback.opacity,
      scale: typeof parsed.scale === 'number' ? clampTouchScale(parsed.scale) : fallback.scale,
      aimMode: normalizeTouchAimMode(parsed.aimMode),
    };
  } catch {
    return fallback;
  }
}

export function readTouchLayoutConfig(storage?: StorageLike | null): TouchLayoutConfig {
  return parseTouchLayoutConfig(readStorageItem(TOUCH_LAYOUT_STORAGE_KEY, storage));
}

export function writeTouchLayoutConfig(config: TouchLayoutConfig, storage?: StorageLike | null): void {
  writeStorageItem(TOUCH_LAYOUT_STORAGE_KEY, serializeTouchLayoutConfig(config), storage);
}

export interface TouchLayoutPanelLike {
  style?: {
    setProperty(name: string, value: string): void;
  };
  dataset?: Record<string, string | undefined>;
  querySelector?(selector: string): { hidden: boolean } | null;
}

export function applyTouchLayoutToPanel(
  panel: TouchLayoutPanelLike | null | undefined,
  config: TouchLayoutConfig,
): void {
  if (!panel) return;
  const opacity = clampTouchOpacity(config.opacity);
  const scale = clampTouchScale(config.scale);
  const aimMode = normalizeTouchAimMode(config.aimMode);

  panel.style?.setProperty('--vgp-opacity', (opacity / 100).toFixed(2));
  panel.style?.setProperty('--vgp-scale', (scale / 100).toFixed(2));
  if (panel.dataset) {
    panel.dataset.aimMode = aimMode;
  }

  const aimPadEl = panel.querySelector?.('[data-virtual-aim-pad]');
  if (aimPadEl) {
    aimPadEl.hidden = aimMode !== 'twin-stick';
  }
  const classicFireWrap = panel.querySelector?.('[data-classic-fire-wrap]');
  if (classicFireWrap) {
    classicFireWrap.hidden = aimMode !== 'classic';
  }
}

export interface TouchDetectionEnv {
  matchMedia?: (query: string) => { matches: boolean };
  navigator?: { maxTouchPoints?: number };
}

export function detectTouchDevice(env: TouchDetectionEnv = window): boolean {
  const hasCoarsePointer = Boolean(env.matchMedia?.('(pointer: coarse)').matches);
  const maxTouchPoints = env.navigator?.maxTouchPoints ?? 0;
  return hasCoarsePointer || maxTouchPoints > 0;
}

export function readTouchPreference(storage?: StorageLike | null): boolean | null {
  const value = readStorageItem(TOUCH_PREF_STORAGE_KEY, storage);
  if (value === 'shown') return true;
  if (value === 'hidden') return false;
  return null;
}

export function writeTouchPreference(visible: boolean, storage?: StorageLike | null): void {
  writeStorageItem(TOUCH_PREF_STORAGE_KEY, visible ? 'shown' : 'hidden', storage);
}

export const DPAD_KEY_IDS = ['w', 'a', 's', 'd'] as const;
export type DpadKeyId = (typeof DPAD_KEY_IDS)[number];
export type DpadDirectionName = 'neutral' | 'n' | 'ne' | 'e' | 'se' | 's' | 'sw' | 'w' | 'nw';

export const DEFAULT_DPAD_DEADZONE_RATIO = 0.22;

export interface DpadResolution {
  keys: DpadKeyId[];
  direction: DpadDirectionName;
  thumbX: number;
  thumbY: number;
  active: boolean;
}

type RadialPadSample =
  | { active: false; thumbX: number; thumbY: number }
  | { active: true; thumbX: number; thumbY: number; angleDeg: number };

function resolveRadialPadSample(
  dx: number,
  dy: number,
  radius: number,
  deadzoneRatio: number,
): RadialPadSample {
  if (!Number.isFinite(dx) || !Number.isFinite(dy) || !Number.isFinite(radius) || radius <= 0) {
    return { active: false, thumbX: 0, thumbY: 0 };
  }

  const dist = Math.hypot(dx, dy);
  const maxThumbRadius = radius * 0.48;
  const clampedDist = Math.min(dist, maxThumbRadius);
  const thumbX = dist > 0 ? (dx / dist) * clampedDist : 0;
  const thumbY = dist > 0 ? (dy / dist) * clampedDist : 0;

  const deadzone = radius * Math.max(0, Math.min(0.9, deadzoneRatio));
  if (dist < deadzone) {
    return { active: false, thumbX, thumbY };
  }

  const angleDeg = (Math.atan2(dy, dx) * 180) / Math.PI;
  const norm = ((angleDeg % 360) + 360) % 360;
  return { active: true, thumbX, thumbY, angleDeg: norm };
}

export function resolveDpadDirections(
  dx: number,
  dy: number,
  radius: number,
  deadzoneRatio: number = DEFAULT_DPAD_DEADZONE_RATIO,
): DpadResolution {
  const sample = resolveRadialPadSample(dx, dy, radius, deadzoneRatio);
  if (!sample.active) {
    return { keys: [], direction: 'neutral', thumbX: sample.thumbX, thumbY: sample.thumbY, active: false };
  }

  const { thumbX, thumbY, angleDeg: norm } = sample;

  if (norm >= 337.5 || norm < 22.5) {
    return { keys: ['d'], direction: 'e', thumbX, thumbY, active: true };
  }
  if (norm < 67.5) {
    return { keys: ['s', 'd'], direction: 'se', thumbX, thumbY, active: true };
  }
  if (norm < 112.5) {
    return { keys: ['s'], direction: 's', thumbX, thumbY, active: true };
  }
  if (norm < 157.5) {
    return { keys: ['s', 'a'], direction: 'sw', thumbX, thumbY, active: true };
  }
  if (norm < 202.5) {
    return { keys: ['a'], direction: 'w', thumbX, thumbY, active: true };
  }
  if (norm < 247.5) {
    return { keys: ['w', 'a'], direction: 'nw', thumbX, thumbY, active: true };
  }
  if (norm < 292.5) {
    return { keys: ['w'], direction: 'n', thumbX, thumbY, active: true };
  }
  return { keys: ['w', 'd'], direction: 'ne', thumbX, thumbY, active: true };
}

export const AIM_PAD_KEY_IDS = ['arrowup', 'arrowdown', 'arrowleft', 'arrowright'] as const;
export type AimPadKeyId = (typeof AIM_PAD_KEY_IDS)[number];
export type AimDirectionName = 'neutral' | 'n' | 'e' | 's' | 'w';

export const DEFAULT_AIM_PAD_DEADZONE_RATIO = 0.22;

export interface AimPadResolution {
  key: AimPadKeyId | null;
  direction: AimDirectionName;
  thumbX: number;
  thumbY: number;
  active: boolean;
}

export function resolveAimPadDirection(
  dx: number,
  dy: number,
  radius: number,
  deadzoneRatio: number = DEFAULT_AIM_PAD_DEADZONE_RATIO,
): AimPadResolution {
  const sample = resolveRadialPadSample(dx, dy, radius, deadzoneRatio);
  if (!sample.active) {
    return { key: null, direction: 'neutral', thumbX: sample.thumbX, thumbY: sample.thumbY, active: false };
  }

  const { thumbX, thumbY, angleDeg: norm } = sample;

  if (norm >= 315 || norm < 45) {
    return { key: 'arrowright', direction: 'e', thumbX, thumbY, active: true };
  }
  if (norm < 135) {
    return { key: 'arrowdown', direction: 's', thumbX, thumbY, active: true };
  }
  if (norm < 225) {
    return { key: 'arrowleft', direction: 'w', thumbX, thumbY, active: true };
  }
  return { key: 'arrowup', direction: 'n', thumbX, thumbY, active: true };
}

export function createSyntheticKeyboardEvent(
  type: 'keydown' | 'keyup',
  keyDef: VirtualKeyDefinition,
  EventCtor: typeof KeyboardEvent = KeyboardEvent,
): KeyboardEvent {
  return createSharedSyntheticKeyboardEvent(type, keyDef, EventCtor);
}

export type VirtualGamepadPressSource = 'pointer' | 'keyboard' | 'click';

export const DEFAULT_CLICK_RELEASE_DELAY_MS = 80;
const CLICK_SUPPRESSION_WINDOW_MS = 400;

export interface PointerLikeEvent {
  type?: string;
  pointerId: number;
  pointerType?: string;
  button?: number;
  clientX?: number;
  clientY?: number;
  preventDefault(): void;
}

export interface KeyboardLikeEvent {
  key: string;
  repeat?: boolean;
  preventDefault(): void;
  stopPropagation?(): void;
}

export interface ClassListLike {
  add(token: string): void;
  remove(token: string): void;
}

export interface VirtualButtonElement {
  dataset: Record<string, string | undefined>;
  classList: ClassListLike;
  setAttribute?(name: string, value: string): void;
  setPointerCapture?(pointerId: number): void;
  releasePointerCapture?(pointerId: number): void;
  addEventListener(type: string, listener: (event: any) => void): void;
  removeEventListener(type: string, listener: (event: any) => void): void;
}

export interface DpadIndicatorElement {
  dataset: Record<string, string | undefined>;
  classList: ClassListLike;
  setAttribute?(name: string, value: string): void;
}

export interface DpadThumbElement {
  style: {
    transform: string;
  };
}

export interface VirtualDpadElement {
  classList: ClassListLike;
  getBoundingClientRect(): { left: number; top: number; width: number; height: number };
  querySelector?(selector: string): DpadThumbElement | null;
  querySelectorAll?(selector: string): Iterable<DpadIndicatorElement>;
  setPointerCapture?(pointerId: number): void;
  releasePointerCapture?(pointerId: number): void;
  addEventListener(type: string, listener: (event: any) => void): void;
  removeEventListener(type: string, listener: (event: any) => void): void;
}

export interface VirtualGamepadPanelElement {
  hidden: boolean;
  style?: {
    setProperty(name: string, value: string): void;
  };
  dataset?: Record<string, string | undefined>;
  querySelector?(selector: string): VirtualDpadElement | null;
  querySelectorAll(selector: string): Iterable<VirtualButtonElement>;
  addEventListener(type: string, listener: (event: any) => void): void;
  removeEventListener(type: string, listener: (event: any) => void): void;
}

export interface ToggleButtonElement {
  setAttribute(name: string, value: string): void;
  addEventListener(type: string, listener: (event: any) => void): void;
  removeEventListener(type: string, listener: (event: any) => void): void;
}

export interface EventTargetLike {
  dispatchEvent(event: Event): boolean;
  addEventListener(type: string, listener: (event: any) => void): void;
  removeEventListener(type: string, listener: (event: any) => void): void;
}

export interface DocumentLike extends EventTargetLike {
  hidden: boolean;
}

export interface VirtualGamepadControllerOptions {
  panel: VirtualGamepadPanelElement;
  toggleButton?: ToggleButtonElement | null;
  getEventTarget: () => { dispatchEvent(event: Event): boolean } | null;
  onPressStart?: (source: VirtualGamepadPressSource) => void;
  onSyntheticEvent?: (event: KeyboardEvent) => void;
  dpadDeadzoneRatio?: number;
  aimPadDeadzoneRatio?: number;
  announce?: (message: string) => void;
  getAnnouncement?: (visible: boolean) => string;
  announcements?: {
    shown: string;
    hidden: string;
  };
  win?: TouchDetectionEnv & EventTargetLike;
  doc?: DocumentLike;
  storage?: StorageLike | null;
  EventCtor?: typeof KeyboardEvent;
  clickReleaseDelayMs?: number;
}

export interface VirtualGamepadController {
  isVisible(): boolean;
  setVisible(visible: boolean, options?: { persist?: boolean; announceChange?: boolean }): void;
  toggle(): boolean;
  releaseAllKeys(): void;
  getActiveKeyIds(): string[];
  destroy(): void;
}

function normalizeActivationKey(key: string): 'Enter' | 'Space' | null {
  if (key === 'Enter') return 'Enter';
  if (key === ' ') return 'Space';
  return null;
}

export function createVirtualGamepadController(
  options: VirtualGamepadControllerOptions,
): VirtualGamepadController {
  const {
    panel,
    toggleButton = null,
    getEventTarget,
    onPressStart,
    onSyntheticEvent,
    dpadDeadzoneRatio = DEFAULT_DPAD_DEADZONE_RATIO,
    aimPadDeadzoneRatio = DEFAULT_AIM_PAD_DEADZONE_RATIO,
    announce,
    getAnnouncement,
    announcements = {
      shown: 'Controles táctiles mostrados.',
      hidden: 'Controles táctiles ocultos.',
    },
    win = window,
    doc = document,
    storage = typeof window !== 'undefined' ? window.sessionStorage : null,
    EventCtor = KeyboardEvent,
    clickReleaseDelayMs = DEFAULT_CLICK_RELEASE_DELAY_MS,
  } = options;

  const activePointers = new Map<number, { button: VirtualButtonElement; keyDef: VirtualKeyDefinition }>();
  const activeKeyboardHolds = new Map<
    VirtualButtonElement,
    Map<'Enter' | 'Space', VirtualKeyDefinition>
  >();
  const activeClickReleases = new Map<
    VirtualButtonElement,
    { timer: ReturnType<typeof setTimeout>; keyDef: VirtualKeyDefinition }
  >();
  const suppressNextClick = new Map<VirtualButtonElement, number>();
  const dpadButtons: VirtualButtonElement[] = [];
  const aimButtons: VirtualButtonElement[] = [];
  const keyPressCounts = new Map<string, number>();
  const buttonPressCounts = new Map<VirtualButtonElement, number>();
  const cleanupFns: Array<() => void> = [];

  const dpadEl = panel.querySelector?.('[data-virtual-dpad]') ?? null;
  const dpadThumbEl = dpadEl?.querySelector?.('[data-dpad-thumb]') ?? null;
  const dpadIndicators = dpadEl?.querySelectorAll
    ? Array.from(dpadEl.querySelectorAll('[data-dpad-key], [data-dpad-dir]'))
    : [];

  const aimPadEl = panel.querySelector?.('[data-virtual-aim-pad]') ?? null;
  const aimThumbEl = aimPadEl?.querySelector?.('[data-aim-thumb]') ?? null;
  const aimIndicators = aimPadEl?.querySelectorAll
    ? Array.from(aimPadEl.querySelectorAll('[data-aim-key], [data-aim-dir]'))
    : [];

  let activeDpadPointerId: number | null = null;
  let activeDpadKeys = new Set<DpadKeyId>();
  let cachedDpadRect: ReturnType<VirtualDpadElement['getBoundingClientRect']> | null = null;
  let activeAimPointerId: number | null = null;
  let activeAimKey: AimPadKeyId | null = null;
  let cachedAimRect: ReturnType<VirtualDpadElement['getBoundingClientRect']> | null = null;
  let visible = false;

  function dispatchKey(type: 'keydown' | 'keyup', keyDef: VirtualKeyDefinition): void {
    const target = getEventTarget() ?? doc;
    if (!target) return;
    const event = createSyntheticKeyboardEvent(type, keyDef, EventCtor);
    onSyntheticEvent?.(event);
    target.dispatchEvent(event);
  }

  function acquireKey(keyDef: VirtualKeyDefinition): void {
    const prevKeyCount = keyPressCounts.get(keyDef.id) ?? 0;
    keyPressCounts.set(keyDef.id, prevKeyCount + 1);
    if (prevKeyCount === 0) {
      dispatchKey('keydown', keyDef);
    }
  }

  function releaseKey(keyDef: VirtualKeyDefinition): void {
    const nextKeyCount = (keyPressCounts.get(keyDef.id) ?? 1) - 1;
    if (nextKeyCount <= 0) {
      keyPressCounts.delete(keyDef.id);
      dispatchKey('keyup', keyDef);
    } else {
      keyPressCounts.set(keyDef.id, nextKeyCount);
    }
  }

  function syncDpadKeyIndicators(): void {
    for (const indicator of dpadIndicators) {
      const keyAttr = indicator.dataset.dpadKey?.toLowerCase();
      if (!keyAttr) continue;
      const isLit = (keyPressCounts.get(keyAttr) ?? 0) > 0;
      if (isLit) {
        indicator.classList.add('is-active');
      } else {
        indicator.classList.remove('is-active');
      }
      indicator.setAttribute?.('aria-pressed', isLit ? 'true' : 'false');
    }
  }

  function getRadialPadPointerOffsets(
    padEl: VirtualDpadElement | null,
    e: PointerLikeEvent,
    cachedRect?: ReturnType<VirtualDpadElement['getBoundingClientRect']> | null,
  ): { dx: number; dy: number; radius: number } | null {
    if (!padEl || typeof e.clientX !== 'number' || typeof e.clientY !== 'number') {
      return null;
    }
    const rect = cachedRect ?? padEl.getBoundingClientRect();
    const cx = rect.left + rect.width / 2;
    const cy = rect.top + rect.height / 2;
    const radius = Math.min(rect.width, rect.height) / 2;
    return { dx: e.clientX - cx, dy: e.clientY - cy, radius };
  }

  function updateRadialPadThumbVisuals(
    padEl: VirtualDpadElement,
    thumbEl: DpadThumbElement | null,
    thumbX: number,
    thumbY: number,
    pressed: boolean,
  ): void {
    if (pressed) {
      padEl.classList.add('is-active');
    } else {
      padEl.classList.remove('is-active');
    }

    if (thumbEl) {
      const tx = pressed ? Math.round(thumbX * 10) / 10 : 0;
      const ty = pressed ? Math.round(thumbY * 10) / 10 : 0;
      thumbEl.style.transform = `translate(${tx}px, ${ty}px)`;
    }
  }

  function syncAimKeyIndicators(): void {
    for (const indicator of aimIndicators) {
      const keyAttr = indicator.dataset.aimKey?.toLowerCase();
      if (!keyAttr) continue;
      const isLit = (keyPressCounts.get(keyAttr) ?? 0) > 0;
      if (isLit) {
        indicator.classList.add('is-active');
      } else {
        indicator.classList.remove('is-active');
      }
      indicator.setAttribute?.('aria-pressed', isLit ? 'true' : 'false');
    }
  }

  function updateDpadVisuals(resolution: DpadResolution, pressed: boolean): void {
    if (!dpadEl) return;

    updateRadialPadThumbVisuals(dpadEl, dpadThumbEl, resolution.thumbX, resolution.thumbY, pressed);

    const activeDir = pressed ? resolution.direction : 'neutral';
    for (const indicator of dpadIndicators) {
      const dirAttr = indicator.dataset.dpadDir?.toLowerCase();
      if (!dirAttr) continue;
      if (dirAttr === activeDir) {
        indicator.classList.add('is-active');
      } else {
        indicator.classList.remove('is-active');
      }
    }

    syncDpadKeyIndicators();
  }

  function applyDpadResolution(resolution: DpadResolution, pressed: boolean): void {
    const nextKeys = new Set<DpadKeyId>(pressed ? resolution.keys : []);

    for (const prevKeyId of activeDpadKeys) {
      if (!nextKeys.has(prevKeyId)) {
        const keyDef = VIRTUAL_KEYS[prevKeyId];
        if (keyDef) releaseKey(keyDef);
      }
    }

    for (const nextKeyId of nextKeys) {
      if (!activeDpadKeys.has(nextKeyId)) {
        const keyDef = VIRTUAL_KEYS[nextKeyId];
        if (keyDef) acquireKey(keyDef);
      }
    }

    activeDpadKeys = nextKeys;
    updateDpadVisuals(resolution, pressed);
  }

  function resolveDpadFromEvent(e: PointerLikeEvent): DpadResolution {
    if (!dpadEl || typeof e.clientX !== 'number' || typeof e.clientY !== 'number') {
      return { keys: [], direction: 'neutral', thumbX: 0, thumbY: 0, active: false };
    }
    const rect = cachedDpadRect ?? (cachedDpadRect = dpadEl.getBoundingClientRect());
    const offsets = getRadialPadPointerOffsets(dpadEl, e, rect);
    if (!offsets) {
      return { keys: [], direction: 'neutral', thumbX: 0, thumbY: 0, active: false };
    }
    return resolveDpadDirections(offsets.dx, offsets.dy, offsets.radius, dpadDeadzoneRatio);
  }

  function releaseDpadPointer(): void {
    cachedDpadRect = null;
    if (activeDpadPointerId === null && activeDpadKeys.size === 0) return;
    activeDpadPointerId = null;
    applyDpadResolution(
      { keys: [], direction: 'neutral', thumbX: 0, thumbY: 0, active: false },
      false,
    );
  }

  function updateAimVisuals(resolution: AimPadResolution, pressed: boolean): void {
    if (!aimPadEl) return;

    updateRadialPadThumbVisuals(aimPadEl, aimThumbEl, resolution.thumbX, resolution.thumbY, pressed);

    const activeDir = pressed ? resolution.direction : 'neutral';
    for (const indicator of aimIndicators) {
      if (indicator.dataset.aimKey) continue;
      const dirAttr = indicator.dataset.aimDir?.toLowerCase();
      if (!dirAttr) continue;
      if (dirAttr === activeDir) {
        indicator.classList.add('is-active');
      } else {
        indicator.classList.remove('is-active');
      }
    }

    syncAimKeyIndicators();
  }

  function applyAimResolution(resolution: AimPadResolution, pressed: boolean): void {
    const nextKey: AimPadKeyId | null = pressed ? resolution.key : null;

    if (activeAimKey !== null && activeAimKey !== nextKey) {
      const prevDef = VIRTUAL_KEYS[activeAimKey];
      if (prevDef) releaseKey(prevDef);
    }

    if (nextKey !== null && nextKey !== activeAimKey) {
      const nextDef = VIRTUAL_KEYS[nextKey];
      if (nextDef) acquireKey(nextDef);
    }

    activeAimKey = nextKey;
    updateAimVisuals(resolution, pressed);
  }

  function resolveAimFromEvent(e: PointerLikeEvent): AimPadResolution {
    if (!aimPadEl || typeof e.clientX !== 'number' || typeof e.clientY !== 'number') {
      return { key: null, direction: 'neutral', thumbX: 0, thumbY: 0, active: false };
    }
    const rect = cachedAimRect ?? (cachedAimRect = aimPadEl.getBoundingClientRect());
    const offsets = getRadialPadPointerOffsets(aimPadEl, e, rect);
    if (!offsets) {
      return { key: null, direction: 'neutral', thumbX: 0, thumbY: 0, active: false };
    }
    return resolveAimPadDirection(offsets.dx, offsets.dy, offsets.radius, aimPadDeadzoneRatio);
  }

  function releaseAimPointer(): void {
    cachedAimRect = null;
    if (activeAimPointerId === null && activeAimKey === null) return;
    activeAimPointerId = null;
    applyAimResolution(
      { key: null, direction: 'neutral', thumbX: 0, thumbY: 0, active: false },
      false,
    );
  }

  function incrementPress(
    button: VirtualButtonElement,
    keyDef: VirtualKeyDefinition,
    source: VirtualGamepadPressSource,
  ): void {
    onPressStart?.(source);

    const prevButtonCount = buttonPressCounts.get(button) ?? 0;
    buttonPressCounts.set(button, prevButtonCount + 1);
    if (prevButtonCount === 0) {
      button.classList.add('is-pressed');
    }

    acquireKey(keyDef);
    syncDpadKeyIndicators();
    syncAimKeyIndicators();
  }

  function decrementPress(button: VirtualButtonElement, keyDef: VirtualKeyDefinition): void {
    const nextButtonCount = (buttonPressCounts.get(button) ?? 1) - 1;
    if (nextButtonCount <= 0) {
      buttonPressCounts.delete(button);
      button.classList.remove('is-pressed');
    } else {
      buttonPressCounts.set(button, nextButtonCount);
    }

    releaseKey(keyDef);
    syncDpadKeyIndicators();
    syncAimKeyIndicators();
  }

  function hasActivePointerForButton(button: VirtualButtonElement): boolean {
    for (const active of activePointers.values()) {
      if (active.button === button) return true;
    }
    return false;
  }

  function armClickSuppression(button: VirtualButtonElement): void {
    suppressNextClick.set(button, Date.now());
  }

  function consumeClickSuppression(button: VirtualButtonElement): boolean {
    const armedAt = suppressNextClick.get(button);
    if (armedAt === undefined) return false;
    suppressNextClick.delete(button);
    return Date.now() - armedAt <= CLICK_SUPPRESSION_WINDOW_MS;
  }

  function pressPointer(pointerId: number, button: VirtualButtonElement, keyDef: VirtualKeyDefinition): void {
    if (activePointers.has(pointerId)) {
      releasePointer(pointerId);
    }

    armClickSuppression(button);
    activePointers.set(pointerId, { button, keyDef });
    incrementPress(button, keyDef, 'pointer');
  }

  function releasePointer(pointerId: number): void {
    const active = activePointers.get(pointerId);
    if (!active) return;

    activePointers.delete(pointerId);
    decrementPress(active.button, active.keyDef);
  }

  function pressKeyboard(
    button: VirtualButtonElement,
    activationKey: 'Enter' | 'Space',
    keyDef: VirtualKeyDefinition,
  ): void {
    let heldKeys = activeKeyboardHolds.get(button);
    if (heldKeys?.has(activationKey)) return;

    if (!heldKeys) {
      heldKeys = new Map();
      activeKeyboardHolds.set(button, heldKeys);
    }
    heldKeys.set(activationKey, keyDef);
    armClickSuppression(button);
    incrementPress(button, keyDef, 'keyboard');
  }

  function releaseKeyboardKey(button: VirtualButtonElement, activationKey: 'Enter' | 'Space'): boolean {
    const heldKeys = activeKeyboardHolds.get(button);
    const keyDef = heldKeys?.get(activationKey);
    if (!heldKeys || !keyDef) return false;

    heldKeys.delete(activationKey);
    if (heldKeys.size === 0) {
      activeKeyboardHolds.delete(button);
    }
    armClickSuppression(button);
    decrementPress(button, keyDef);
    return true;
  }

  function releaseKeyboardButton(button: VirtualButtonElement): void {
    const heldKeys = activeKeyboardHolds.get(button);
    if (!heldKeys) return;

    const entries = Array.from(heldKeys.values());
    activeKeyboardHolds.delete(button);
    for (const keyDef of entries) {
      decrementPress(button, keyDef);
    }
  }

  function releaseClick(button: VirtualButtonElement): void {
    const active = activeClickReleases.get(button);
    if (!active) return;

    clearTimeout(active.timer);
    activeClickReleases.delete(button);
    decrementPress(button, active.keyDef);
  }

  function pressClick(button: VirtualButtonElement, keyDef: VirtualKeyDefinition): void {
    if (activeClickReleases.has(button)) {
      releaseClick(button);
    }

    incrementPress(button, keyDef, 'click');
    const timer = setTimeout(() => {
      activeClickReleases.delete(button);
      decrementPress(button, keyDef);
    }, clickReleaseDelayMs);
    activeClickReleases.set(button, { timer, keyDef });
  }

  function releaseAllKeys(): void {
    cachedDpadRect = null;
    cachedAimRect = null;
    for (const { timer } of activeClickReleases.values()) {
      clearTimeout(timer);
    }
    activeClickReleases.clear();
    suppressNextClick.clear();

    if (
      activePointers.size === 0 &&
      activeKeyboardHolds.size === 0 &&
      keyPressCounts.size === 0 &&
      activeDpadPointerId === null &&
      activeAimPointerId === null
    ) {
      return;
    }

    const heldKeys = Array.from(keyPressCounts.keys());
    const pressedButtons = Array.from(buttonPressCounts.keys());

    activePointers.clear();
    activeKeyboardHolds.clear();
    activeDpadPointerId = null;
    activeDpadKeys.clear();
    activeAimPointerId = null;
    activeAimKey = null;
    keyPressCounts.clear();
    buttonPressCounts.clear();

    for (const button of pressedButtons) {
      button.classList.remove('is-pressed');
    }

    updateDpadVisuals(
      { keys: [], direction: 'neutral', thumbX: 0, thumbY: 0, active: false },
      false,
    );
    updateAimVisuals(
      { key: null, direction: 'neutral', thumbX: 0, thumbY: 0, active: false },
      false,
    );

    for (const keyId of heldKeys) {
      const keyDef = VIRTUAL_KEYS[keyId];
      if (keyDef) {
        dispatchKey('keyup', keyDef);
      }
    }
  }

  function setVisible(
    nextVisible: boolean,
    opts: { persist?: boolean; announceChange?: boolean } = {},
  ): void {
    const { persist = false, announceChange = false } = opts;
    visible = nextVisible;
    panel.hidden = !nextVisible;
    toggleButton?.setAttribute('aria-pressed', nextVisible ? 'true' : 'false');

    if (!nextVisible) {
      releaseAllKeys();
    }

    if (persist) {
      writeTouchPreference(nextVisible, storage);
    }

    if (announceChange) {
      const message = getAnnouncement
        ? getAnnouncement(nextVisible)
        : nextVisible
          ? announcements.shown
          : announcements.hidden;
      announce?.(message);
    }
  }

  function toggle(): boolean {
    const next = !visible;
    setVisible(next, { persist: true, announceChange: true });
    return next;
  }

  const onContextMenu = (e: { preventDefault(): void }) => {
    e.preventDefault();
  };
  panel.addEventListener('contextmenu', onContextMenu);
  cleanupFns.push(() => panel.removeEventListener('contextmenu', onContextMenu));

  function bindRadialPadPointerEvents(
    padEl: VirtualDpadElement,
    handlers: {
      getActivePointerId: () => number | null;
      setActivePointerId: (pointerId: number) => void;
      onCacheRect: (rect: ReturnType<VirtualDpadElement['getBoundingClientRect']>) => void;
      getPadButtons: () => readonly VirtualButtonElement[];
      onUpdate: (e: PointerLikeEvent) => void;
      onRelease: () => void;
    },
  ): () => void {
    const onPointerDown = (e: PointerLikeEvent) => {
      if (e.pointerType === 'mouse' && typeof e.button === 'number' && e.button !== 0) {
        return;
      }
      const activePointerId = handlers.getActivePointerId();
      if (activePointerId !== null && activePointerId !== e.pointerId) {
        return;
      }
      e.preventDefault();
      try {
        padEl.setPointerCapture?.(e.pointerId);
      } catch {
        // Synthetic events or unsupported environments may reject capture.
      }
      handlers.setActivePointerId(e.pointerId);
      handlers.onCacheRect(padEl.getBoundingClientRect());
      onPressStart?.('pointer');
      handlers.onUpdate(e);
    };

    const onPointerMove = (e: PointerLikeEvent) => {
      if (e.pointerId !== handlers.getActivePointerId()) return;
      e.preventDefault();
      handlers.onUpdate(e);
    };

    const onPointerEnd = (e: PointerLikeEvent) => {
      if (e.pointerId !== handlers.getActivePointerId()) return;
      e.preventDefault();
      const padButtons = handlers.getPadButtons();
      if (e.type === 'pointerup') {
        for (const button of padButtons) {
          armClickSuppression(button);
        }
      } else if (e.type === 'pointercancel') {
        for (const button of padButtons) {
          suppressNextClick.delete(button);
        }
      }
      handlers.onRelease();
    };

    padEl.addEventListener('pointerdown', onPointerDown);
    padEl.addEventListener('pointermove', onPointerMove);
    padEl.addEventListener('pointerup', onPointerEnd);
    padEl.addEventListener('pointercancel', onPointerEnd);
    padEl.addEventListener('lostpointercapture', onPointerEnd);

    return () => {
      padEl.removeEventListener('pointerdown', onPointerDown);
      padEl.removeEventListener('pointermove', onPointerMove);
      padEl.removeEventListener('pointerup', onPointerEnd);
      padEl.removeEventListener('pointercancel', onPointerEnd);
      padEl.removeEventListener('lostpointercapture', onPointerEnd);
    };
  }

  if (dpadEl) {
    cleanupFns.push(
      bindRadialPadPointerEvents(dpadEl, {
        getActivePointerId: () => activeDpadPointerId,
        setActivePointerId: (pointerId) => {
          activeDpadPointerId = pointerId;
        },
        onCacheRect: (rect) => {
          cachedDpadRect = rect;
        },
        getPadButtons: () => dpadButtons,
        onUpdate: (e) => applyDpadResolution(resolveDpadFromEvent(e), true),
        onRelease: releaseDpadPointer,
      }),
    );
  }

  if (aimPadEl) {
    cleanupFns.push(
      bindRadialPadPointerEvents(aimPadEl, {
        getActivePointerId: () => activeAimPointerId,
        setActivePointerId: (pointerId) => {
          activeAimPointerId = pointerId;
        },
        onCacheRect: (rect) => {
          cachedAimRect = rect;
        },
        getPadButtons: () => aimButtons,
        onUpdate: (e) => applyAimResolution(resolveAimFromEvent(e), true),
        onRelease: releaseAimPointer,
      }),
    );
  }

  for (const button of panel.querySelectorAll('[data-virtual-key]')) {
    const keyId = button.dataset.virtualKey?.toLowerCase();
    const keyDef = keyId ? VIRTUAL_KEYS[keyId] : undefined;
    if (!keyDef) continue;

    const isDpadButton = Boolean(button.dataset.dpadKey);
    const isAimButton = Boolean(button.dataset.aimKey);
    const isPadButton = isDpadButton || isAimButton;
    if (isDpadButton) {
      dpadButtons.push(button);
    }
    if (isAimButton) {
      aimButtons.push(button);
    }

    const onPointerDown = (e: PointerLikeEvent) => {
      if (e.pointerType === 'mouse' && typeof e.button === 'number' && e.button !== 0) {
        return;
      }
      e.preventDefault();
      try {
        button.setPointerCapture?.(e.pointerId);
      } catch {
        // Synthetic events or unsupported environments may reject capture.
      }
      pressPointer(e.pointerId, button, keyDef);
    };

    const onPointerEnd = (e: PointerLikeEvent) => {
      if (activePointers.has(e.pointerId)) {
        e.preventDefault();
        if (e.type === 'pointerup') {
          armClickSuppression(button);
        } else if (e.type === 'pointercancel') {
          suppressNextClick.delete(button);
        }
        releasePointer(e.pointerId);
      }
    };

    const onKeyDown = (e: KeyboardLikeEvent) => {
      const activationKey = normalizeActivationKey(e.key);
      if (!activationKey) return;
      e.preventDefault();
      e.stopPropagation?.();
      if (e.repeat) return;
      pressKeyboard(button, activationKey, keyDef);
    };

    const onKeyUp = (e: KeyboardLikeEvent) => {
      const activationKey = normalizeActivationKey(e.key);
      if (!activationKey) return;
      if (releaseKeyboardKey(button, activationKey)) {
        e.preventDefault();
        e.stopPropagation?.();
      }
    };

    const onBlur = () => {
      releaseKeyboardButton(button);
    };

    const onClick = () => {
      if (hasActivePointerForButton(button) || activeKeyboardHolds.has(button)) {
        suppressNextClick.delete(button);
        return;
      }
      if (consumeClickSuppression(button)) {
        return;
      }
      pressClick(button, keyDef);
    };

    if (!isPadButton) {
      button.addEventListener('pointerdown', onPointerDown);
      button.addEventListener('pointerup', onPointerEnd);
      button.addEventListener('pointercancel', onPointerEnd);
      button.addEventListener('lostpointercapture', onPointerEnd);
    }
    button.addEventListener('keydown', onKeyDown);
    button.addEventListener('keyup', onKeyUp);
    button.addEventListener('blur', onBlur);
    button.addEventListener('click', onClick);

    cleanupFns.push(() => {
      if (!isPadButton) {
        button.removeEventListener('pointerdown', onPointerDown);
        button.removeEventListener('pointerup', onPointerEnd);
        button.removeEventListener('pointercancel', onPointerEnd);
        button.removeEventListener('lostpointercapture', onPointerEnd);
      }
      button.removeEventListener('keydown', onKeyDown);
      button.removeEventListener('keyup', onKeyUp);
      button.removeEventListener('blur', onBlur);
      button.removeEventListener('click', onClick);
    });
  }

  const onWindowPointerEnd = (e: PointerLikeEvent) => {
    if (e.pointerId === activeDpadPointerId) {
      releaseDpadPointer();
    }
    if (e.pointerId === activeAimPointerId) {
      releaseAimPointer();
    }
    if (activePointers.has(e.pointerId)) {
      releasePointer(e.pointerId);
    }
  };
  const onWindowBlur = () => releaseAllKeys();
  const onPageHide = () => releaseAllKeys();
  const onVisibilityChange = () => {
    if (doc.hidden) {
      releaseAllKeys();
    }
  };
  const onFullscreenChange = () => releaseAllKeys();
  const onViewportGeometryChange = () => {
    cachedDpadRect = null;
    cachedAimRect = null;
  };

  win.addEventListener('pointerup', onWindowPointerEnd);
  win.addEventListener('pointercancel', onWindowPointerEnd);
  win.addEventListener('blur', onWindowBlur);
  win.addEventListener('pagehide', onPageHide);
  win.addEventListener('resize', onViewportGeometryChange);
  win.addEventListener('orientationchange', onViewportGeometryChange);
  doc.addEventListener('visibilitychange', onVisibilityChange);
  doc.addEventListener('fullscreenchange', onFullscreenChange);

  cleanupFns.push(() => {
    win.removeEventListener('pointerup', onWindowPointerEnd);
    win.removeEventListener('pointercancel', onWindowPointerEnd);
    win.removeEventListener('blur', onWindowBlur);
    win.removeEventListener('pagehide', onPageHide);
    win.removeEventListener('resize', onViewportGeometryChange);
    win.removeEventListener('orientationchange', onViewportGeometryChange);
    doc.removeEventListener('visibilitychange', onVisibilityChange);
    doc.removeEventListener('fullscreenchange', onFullscreenChange);
  });

  if (toggleButton) {
    const onToggleClick = () => {
      toggle();
    };
    toggleButton.addEventListener('click', onToggleClick);
    cleanupFns.push(() => toggleButton.removeEventListener('click', onToggleClick));
  }

  const savedPreference = readTouchPreference(storage);
  const initialVisible = savedPreference !== null ? savedPreference : detectTouchDevice(win);
  setVisible(initialVisible, { persist: false, announceChange: false });

  return {
    isVisible: () => visible,
    setVisible,
    toggle,
    releaseAllKeys,
    getActiveKeyIds: () => Array.from(keyPressCounts.keys()),
    destroy() {
      releaseAllKeys();
      for (const cleanup of cleanupFns) {
        cleanup();
      }
      cleanupFns.length = 0;
    },
  };
}
