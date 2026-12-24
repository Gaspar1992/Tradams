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

export function createSyntheticKeyboardEvent(
  type: 'keydown' | 'keyup',
  keyDef: VirtualKeyDefinition,
  EventCtor: typeof KeyboardEvent = KeyboardEvent,
): KeyboardEvent {
  return new EventCtor(type, {
    key: keyDef.key,
    code: keyDef.code,
    keyCode: keyDef.keyCode,
    which: keyDef.keyCode,
    bubbles: true,
    cancelable: true,
    composed: true,
  });
}

export type VirtualGamepadPressSource = 'pointer' | 'keyboard' | 'click';

export const DEFAULT_CLICK_RELEASE_DELAY_MS = 80;
const CLICK_SUPPRESSION_WINDOW_MS = 400;

export interface PointerLikeEvent {
  type?: string;
  pointerId: number;
  pointerType?: string;
  button?: number;
  preventDefault(): void;
}

export interface KeyboardLikeEvent {
  key: string;
  repeat?: boolean;
  preventDefault(): void;
  stopPropagation?(): void;
}

export interface VirtualButtonElement {
  dataset: Record<string, string | undefined>;
  classList: {
    add(token: string): void;
    remove(token: string): void;
  };
  setPointerCapture?(pointerId: number): void;
  releasePointerCapture?(pointerId: number): void;
  addEventListener(type: string, listener: (event: any) => void): void;
  removeEventListener(type: string, listener: (event: any) => void): void;
}

export interface VirtualGamepadPanelElement {
  hidden: boolean;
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
  announce?: (message: string) => void;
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
  if (key === ' ' || key === 'Spacebar') return 'Space';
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
    announce,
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
  const keyPressCounts = new Map<string, number>();
  const buttonPressCounts = new Map<VirtualButtonElement, number>();
  const cleanupFns: Array<() => void> = [];

  let visible = false;

  function dispatchKey(type: 'keydown' | 'keyup', keyDef: VirtualKeyDefinition): void {
    const target = getEventTarget() ?? doc;
    if (!target) return;
    target.dispatchEvent(createSyntheticKeyboardEvent(type, keyDef, EventCtor));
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

    const prevKeyCount = keyPressCounts.get(keyDef.id) ?? 0;
    keyPressCounts.set(keyDef.id, prevKeyCount + 1);
    if (prevKeyCount === 0) {
      dispatchKey('keydown', keyDef);
    }
  }

  function decrementPress(button: VirtualButtonElement, keyDef: VirtualKeyDefinition): void {
    const nextButtonCount = (buttonPressCounts.get(button) ?? 1) - 1;
    if (nextButtonCount <= 0) {
      buttonPressCounts.delete(button);
      button.classList.remove('is-pressed');
    } else {
      buttonPressCounts.set(button, nextButtonCount);
    }

    const nextKeyCount = (keyPressCounts.get(keyDef.id) ?? 1) - 1;
    if (nextKeyCount <= 0) {
      keyPressCounts.delete(keyDef.id);
      dispatchKey('keyup', keyDef);
    } else {
      keyPressCounts.set(keyDef.id, nextKeyCount);
    }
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
    for (const { timer } of activeClickReleases.values()) {
      clearTimeout(timer);
    }
    activeClickReleases.clear();
    suppressNextClick.clear();

    if (
      activePointers.size === 0 &&
      activeKeyboardHolds.size === 0 &&
      keyPressCounts.size === 0
    ) {
      return;
    }

    const heldKeys = Array.from(keyPressCounts.keys());
    const pressedButtons = Array.from(buttonPressCounts.keys());

    activePointers.clear();
    activeKeyboardHolds.clear();
    keyPressCounts.clear();
    buttonPressCounts.clear();

    for (const button of pressedButtons) {
      button.classList.remove('is-pressed');
    }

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

    button.addEventListener('pointerdown', onPointerDown);
    button.addEventListener('pointerup', onPointerEnd);
    button.addEventListener('pointercancel', onPointerEnd);
    button.addEventListener('lostpointercapture', onPointerEnd);
    button.addEventListener('keydown', onKeyDown);
    button.addEventListener('keyup', onKeyUp);
    button.addEventListener('blur', onBlur);
    button.addEventListener('click', onClick);

    cleanupFns.push(() => {
      button.removeEventListener('pointerdown', onPointerDown);
      button.removeEventListener('pointerup', onPointerEnd);
      button.removeEventListener('pointercancel', onPointerEnd);
      button.removeEventListener('lostpointercapture', onPointerEnd);
      button.removeEventListener('keydown', onKeyDown);
      button.removeEventListener('keyup', onKeyUp);
      button.removeEventListener('blur', onBlur);
      button.removeEventListener('click', onClick);
    });
  }

  const onWindowPointerEnd = (e: PointerLikeEvent) => {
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

  win.addEventListener('pointerup', onWindowPointerEnd);
  win.addEventListener('pointercancel', onWindowPointerEnd);
  win.addEventListener('blur', onWindowBlur);
  win.addEventListener('pagehide', onPageHide);
  doc.addEventListener('visibilitychange', onVisibilityChange);

  cleanupFns.push(() => {
    win.removeEventListener('pointerup', onWindowPointerEnd);
    win.removeEventListener('pointercancel', onWindowPointerEnd);
    win.removeEventListener('blur', onWindowBlur);
    win.removeEventListener('pagehide', onPageHide);
    doc.removeEventListener('visibilitychange', onVisibilityChange);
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
