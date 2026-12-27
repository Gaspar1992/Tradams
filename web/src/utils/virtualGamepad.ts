export interface VirtualKeyDefinition {
  id: string;
  key: string;
  code: string;
  keyCode: number;
}

export const VIRTUAL_KEYS: Readonly<Record<string, VirtualKeyDefinition>> = {
  w: { id: 'w', key: 'w', code: 'KeyW', keyCode: 87 },
  a: { id: 'a', key: 'a', code: 'KeyA', keyCode: 65 },
  s: { id: 's', key: 's', code: 'KeyS', keyCode: 83 },
  d: { id: 'd', key: 'd', code: 'KeyD', keyCode: 68 },
  space: { id: 'space', key: ' ', code: 'Space', keyCode: 32 },
  e: { id: 'e', key: 'e', code: 'KeyE', keyCode: 69 },
  q: { id: 'q', key: 'q', code: 'KeyQ', keyCode: 81 },
  escape: { id: 'escape', key: 'Escape', code: 'Escape', keyCode: 27 },
  c: { id: 'c', key: 'c', code: 'KeyC', keyCode: 67 },
  m: { id: 'm', key: 'm', code: 'KeyM', keyCode: 77 },
};

export const TOUCH_PREF_STORAGE_KEY = 'tradams:touch-controls';

export interface TouchDetectionEnv {
  matchMedia?: (query: string) => { matches: boolean };
  navigator?: { maxTouchPoints?: number };
}

export function detectTouchDevice(env: TouchDetectionEnv = window): boolean {
  const hasCoarsePointer = Boolean(env.matchMedia?.('(pointer: coarse)').matches);
  const maxTouchPoints = env.navigator?.maxTouchPoints ?? 0;
  return hasCoarsePointer || maxTouchPoints > 0;
}

export interface StorageLike {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
}

export function readTouchPreference(storage?: StorageLike | null): boolean | null {
  if (!storage) return null;
  try {
    const value = storage.getItem(TOUCH_PREF_STORAGE_KEY);
    if (value === 'shown') return true;
    if (value === 'hidden') return false;
  } catch {
    // Ignore storage access errors in private browsing or restricted contexts.
  }
  return null;
}

export function writeTouchPreference(visible: boolean, storage?: StorageLike | null): void {
  if (!storage) return;
  try {
    storage.setItem(TOUCH_PREF_STORAGE_KEY, visible ? 'shown' : 'hidden');
  } catch {
    // Ignore storage access errors in private browsing or restricted contexts.
  }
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

export function resolveDpadDirections(
  dx: number,
  dy: number,
  radius: number,
  deadzoneRatio: number = DEFAULT_DPAD_DEADZONE_RATIO,
): DpadResolution {
  if (!Number.isFinite(dx) || !Number.isFinite(dy) || !Number.isFinite(radius) || radius <= 0) {
    return { keys: [], direction: 'neutral', thumbX: 0, thumbY: 0, active: false };
  }

  const dist = Math.hypot(dx, dy);
  const maxThumbRadius = radius * 0.48;
  const clampedDist = Math.min(dist, maxThumbRadius);
  const thumbX = dist > 0 ? (dx / dist) * clampedDist : 0;
  const thumbY = dist > 0 ? (dy / dist) * clampedDist : 0;

  const deadzone = radius * Math.max(0, Math.min(0.9, deadzoneRatio));
  if (dist < deadzone) {
    return { keys: [], direction: 'neutral', thumbX, thumbY, active: false };
  }

  const angleDeg = (Math.atan2(dy, dx) * 180) / Math.PI;
  const norm = ((angleDeg % 360) + 360) % 360;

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

export function createSyntheticKeyboardEvent(
  type: 'keydown' | 'keyup',
  keyDef: VirtualKeyDefinition,
  EventCtor: typeof KeyboardEvent = KeyboardEvent,
): KeyboardEvent {
  const event = new EventCtor(type, {
    key: keyDef.key,
    code: keyDef.code,
    keyCode: keyDef.keyCode,
    which: keyDef.keyCode,
    bubbles: true,
    cancelable: true,
    composed: true,
  });
  if (event.keyCode !== keyDef.keyCode) {
    Object.defineProperty(event, 'keyCode', { value: keyDef.keyCode });
  }
  if (event.which !== keyDef.keyCode) {
    Object.defineProperty(event, 'which', { value: keyDef.keyCode });
  }
  return event;
}

export interface PointerLikeEvent {
  pointerId: number;
  pointerType?: string;
  button?: number;
  clientX?: number;
  clientY?: number;
  preventDefault(): void;
}

export interface ClassListLike {
  add(token: string): void;
  remove(token: string): void;
}

export interface VirtualButtonElement {
  dataset: Record<string, string | undefined>;
  classList: ClassListLike;
  setPointerCapture?(pointerId: number): void;
  releasePointerCapture?(pointerId: number): void;
  addEventListener(type: string, listener: (event: any) => void): void;
  removeEventListener(type: string, listener: (event: any) => void): void;
}

export interface DpadIndicatorElement {
  dataset: Record<string, string | undefined>;
  classList: ClassListLike;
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
  onPressStart?: () => void;
  onSyntheticEvent?: (event: KeyboardEvent) => void;
  dpadDeadzoneRatio?: number;
  announce?: (message: string) => void;
  win?: TouchDetectionEnv & EventTargetLike;
  doc?: DocumentLike;
  storage?: StorageLike | null;
  EventCtor?: typeof KeyboardEvent;
}

export interface VirtualGamepadController {
  isVisible(): boolean;
  setVisible(visible: boolean, options?: { persist?: boolean; announceChange?: boolean }): void;
  toggle(): boolean;
  releaseAllKeys(): void;
  getActiveKeyIds(): string[];
  destroy(): void;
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
    announce,
    win = window,
    doc = document,
    storage = typeof window !== 'undefined' ? window.sessionStorage : null,
    EventCtor = KeyboardEvent,
  } = options;

  const activePointers = new Map<number, { button: VirtualButtonElement; keyDef: VirtualKeyDefinition }>();
  const keyPressCounts = new Map<string, number>();
  const buttonPressCounts = new Map<VirtualButtonElement, number>();
  const cleanupFns: Array<() => void> = [];

  const dpadEl = panel.querySelector?.('[data-virtual-dpad]') ?? null;
  const dpadThumbEl = dpadEl?.querySelector?.('[data-dpad-thumb]') ?? null;
  const dpadIndicators = dpadEl?.querySelectorAll
    ? Array.from(dpadEl.querySelectorAll('[data-dpad-key], [data-dpad-dir]'))
    : [];

  let activeDpadPointerId: number | null = null;
  let activeDpadKeys = new Set<DpadKeyId>();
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

  function updateDpadVisuals(resolution: DpadResolution, pressed: boolean): void {
    if (!dpadEl) return;

    if (pressed) {
      dpadEl.classList.add('is-active');
    } else {
      dpadEl.classList.remove('is-active');
    }

    if (dpadThumbEl) {
      const tx = pressed ? Math.round(resolution.thumbX * 10) / 10 : 0;
      const ty = pressed ? Math.round(resolution.thumbY * 10) / 10 : 0;
      dpadThumbEl.style.transform = `translate(${tx}px, ${ty}px)`;
    }

    const activeKeySet = new Set<string>(pressed ? resolution.keys : []);
    const activeDir = pressed ? resolution.direction : 'neutral';
    for (const indicator of dpadIndicators) {
      const keyAttr = indicator.dataset.dpadKey?.toLowerCase();
      const dirAttr = indicator.dataset.dpadDir?.toLowerCase();
      const isLit = keyAttr
        ? activeKeySet.has(keyAttr)
        : Boolean(dirAttr && dirAttr === activeDir);
      if (isLit) {
        indicator.classList.add('is-active');
      } else {
        indicator.classList.remove('is-active');
      }
    }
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
    const rect = dpadEl.getBoundingClientRect();
    const cx = rect.left + rect.width / 2;
    const cy = rect.top + rect.height / 2;
    const radius = Math.min(rect.width, rect.height) / 2;
    return resolveDpadDirections(e.clientX - cx, e.clientY - cy, radius, dpadDeadzoneRatio);
  }

  function releaseDpadPointer(): void {
    if (activeDpadPointerId === null && activeDpadKeys.size === 0) return;
    activeDpadPointerId = null;
    applyDpadResolution(
      { keys: [], direction: 'neutral', thumbX: 0, thumbY: 0, active: false },
      false,
    );
  }

  function pressPointer(pointerId: number, button: VirtualButtonElement, keyDef: VirtualKeyDefinition): void {
    if (activePointers.has(pointerId)) {
      releasePointer(pointerId);
    }

    onPressStart?.();
    activePointers.set(pointerId, { button, keyDef });

    const prevButtonCount = buttonPressCounts.get(button) ?? 0;
    buttonPressCounts.set(button, prevButtonCount + 1);
    if (prevButtonCount === 0) {
      button.classList.add('is-pressed');
    }

    acquireKey(keyDef);
  }

  function releasePointer(pointerId: number): void {
    const active = activePointers.get(pointerId);
    if (!active) return;

    activePointers.delete(pointerId);
    const { button, keyDef } = active;

    const nextButtonCount = (buttonPressCounts.get(button) ?? 1) - 1;
    if (nextButtonCount <= 0) {
      buttonPressCounts.delete(button);
      button.classList.remove('is-pressed');
    } else {
      buttonPressCounts.set(button, nextButtonCount);
    }

    releaseKey(keyDef);
  }

  function releaseAllKeys(): void {
    if (activePointers.size === 0 && keyPressCounts.size === 0 && activeDpadPointerId === null) {
      return;
    }

    const heldKeys = Array.from(keyPressCounts.keys());
    const pressedButtons = Array.from(buttonPressCounts.keys());

    activePointers.clear();
    activeDpadPointerId = null;
    activeDpadKeys.clear();
    keyPressCounts.clear();
    buttonPressCounts.clear();

    for (const button of pressedButtons) {
      button.classList.remove('is-pressed');
    }

    updateDpadVisuals(
      { keys: [], direction: 'neutral', thumbX: 0, thumbY: 0, active: false },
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
      announce?.(nextVisible ? 'Controles táctiles mostrados.' : 'Controles táctiles ocultos.');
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

  if (dpadEl) {
    const onDpadPointerDown = (e: PointerLikeEvent) => {
      if (e.pointerType === 'mouse' && typeof e.button === 'number' && e.button !== 0) {
        return;
      }
      if (activeDpadPointerId !== null && activeDpadPointerId !== e.pointerId) {
        return;
      }
      e.preventDefault();
      try {
        dpadEl.setPointerCapture?.(e.pointerId);
      } catch {
        // Synthetic events or unsupported environments may reject capture.
      }
      activeDpadPointerId = e.pointerId;
      onPressStart?.();
      applyDpadResolution(resolveDpadFromEvent(e), true);
    };

    const onDpadPointerMove = (e: PointerLikeEvent) => {
      if (e.pointerId !== activeDpadPointerId) return;
      e.preventDefault();
      applyDpadResolution(resolveDpadFromEvent(e), true);
    };

    const onDpadPointerEnd = (e: PointerLikeEvent) => {
      if (e.pointerId !== activeDpadPointerId) return;
      e.preventDefault();
      releaseDpadPointer();
    };

    dpadEl.addEventListener('pointerdown', onDpadPointerDown);
    dpadEl.addEventListener('pointermove', onDpadPointerMove);
    dpadEl.addEventListener('pointerup', onDpadPointerEnd);
    dpadEl.addEventListener('pointercancel', onDpadPointerEnd);
    dpadEl.addEventListener('lostpointercapture', onDpadPointerEnd);

    cleanupFns.push(() => {
      dpadEl.removeEventListener('pointerdown', onDpadPointerDown);
      dpadEl.removeEventListener('pointermove', onDpadPointerMove);
      dpadEl.removeEventListener('pointerup', onDpadPointerEnd);
      dpadEl.removeEventListener('pointercancel', onDpadPointerEnd);
      dpadEl.removeEventListener('lostpointercapture', onDpadPointerEnd);
    });
  }

  for (const button of panel.querySelectorAll('[data-virtual-key]')) {
    const keyId = button.dataset.virtualKey?.toLowerCase();
    const keyDef = keyId ? VIRTUAL_KEYS[keyId] : undefined;
    if (!keyDef) continue;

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
        releasePointer(e.pointerId);
      }
    };

    button.addEventListener('pointerdown', onPointerDown);
    button.addEventListener('pointerup', onPointerEnd);
    button.addEventListener('pointercancel', onPointerEnd);
    button.addEventListener('lostpointercapture', onPointerEnd);

    cleanupFns.push(() => {
      button.removeEventListener('pointerdown', onPointerDown);
      button.removeEventListener('pointerup', onPointerEnd);
      button.removeEventListener('pointercancel', onPointerEnd);
      button.removeEventListener('lostpointercapture', onPointerEnd);
    });
  }

  const onWindowPointerEnd = (e: PointerLikeEvent) => {
    if (e.pointerId === activeDpadPointerId) {
      releaseDpadPointer();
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

  win.addEventListener('pointerup', onWindowPointerEnd);
  win.addEventListener('pointercancel', onWindowPointerEnd);
  win.addEventListener('blur', onWindowBlur);
  win.addEventListener('pagehide', onPageHide);
  doc.addEventListener('visibilitychange', onVisibilityChange);
  doc.addEventListener('fullscreenchange', onFullscreenChange);

  cleanupFns.push(() => {
    win.removeEventListener('pointerup', onWindowPointerEnd);
    win.removeEventListener('pointercancel', onWindowPointerEnd);
    win.removeEventListener('blur', onWindowBlur);
    win.removeEventListener('pagehide', onPageHide);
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
