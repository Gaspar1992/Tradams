export type CpcKeyId =
  | 'w'
  | 'a'
  | 's'
  | 'd'
  | 'space'
  | 'arrowup'
  | 'arrowdown'
  | 'arrowleft'
  | 'arrowright'
  | 'e'
  | 'q'
  | 'escape'
  | 'c'
  | 'p'
  | 'm'
  | 't'
  | 'r'
  | '1'
  | '2'
  | '3'
  | '4'
  | '6'
  | '8'
  | 'enter';

export interface SyntheticKeySpec {
  readonly key: string;
  readonly code: string;
  readonly keyCode: number;
}

export interface CpcKeySpec extends SyntheticKeySpec {
  readonly id: CpcKeyId;
  readonly normalizedKey: string;
}

export type KeyboardEventConstructor = new (
  type: string,
  eventInitDict?: KeyboardEventInit,
) => KeyboardEvent;

export interface DispatchTargetLike {
  dispatchEvent(event: Event): boolean;
}

export interface EmulatorContainerLike extends DispatchTargetLike {
  querySelector(selector: string): DispatchTargetLike | null;
}

export const CPC_KEYS: Readonly<Record<CpcKeyId, CpcKeySpec>> = {
  w: { id: 'w', key: 'w', code: 'KeyW', keyCode: 87, normalizedKey: 'W' },
  a: { id: 'a', key: 'a', code: 'KeyA', keyCode: 65, normalizedKey: 'A' },
  s: { id: 's', key: 's', code: 'KeyS', keyCode: 83, normalizedKey: 'S' },
  d: { id: 'd', key: 'd', code: 'KeyD', keyCode: 68, normalizedKey: 'D' },
  space: { id: 'space', key: ' ', code: 'Space', keyCode: 32, normalizedKey: 'Space' },
  arrowup: { id: 'arrowup', key: 'ArrowUp', code: 'ArrowUp', keyCode: 38, normalizedKey: 'ArrowUp' },
  arrowdown: { id: 'arrowdown', key: 'ArrowDown', code: 'ArrowDown', keyCode: 40, normalizedKey: 'ArrowDown' },
  arrowleft: { id: 'arrowleft', key: 'ArrowLeft', code: 'ArrowLeft', keyCode: 37, normalizedKey: 'ArrowLeft' },
  arrowright: { id: 'arrowright', key: 'ArrowRight', code: 'ArrowRight', keyCode: 39, normalizedKey: 'ArrowRight' },
  e: { id: 'e', key: 'e', code: 'KeyE', keyCode: 69, normalizedKey: 'E' },
  q: { id: 'q', key: 'q', code: 'KeyQ', keyCode: 81, normalizedKey: 'Q' },
  escape: { id: 'escape', key: 'Escape', code: 'Escape', keyCode: 27, normalizedKey: 'Escape' },
  c: { id: 'c', key: 'c', code: 'KeyC', keyCode: 67, normalizedKey: 'C' },
  p: { id: 'p', key: 'p', code: 'KeyP', keyCode: 80, normalizedKey: 'P' },
  m: { id: 'm', key: 'm', code: 'KeyM', keyCode: 77, normalizedKey: 'M' },
  t: { id: 't', key: 't', code: 'KeyT', keyCode: 84, normalizedKey: 'T' },
  r: { id: 'r', key: 'r', code: 'KeyR', keyCode: 82, normalizedKey: 'R' },
  '1': { id: '1', key: '1', code: 'Digit1', keyCode: 49, normalizedKey: '1' },
  '2': { id: '2', key: '2', code: 'Digit2', keyCode: 50, normalizedKey: '2' },
  '3': { id: '3', key: '3', code: 'Digit3', keyCode: 51, normalizedKey: '3' },
  '4': { id: '4', key: '4', code: 'Digit4', keyCode: 52, normalizedKey: '4' },
  '6': { id: '6', key: '6', code: 'Digit6', keyCode: 54, normalizedKey: '6' },
  '8': { id: '8', key: '8', code: 'Digit8', keyCode: 56, normalizedKey: '8' },
  enter: { id: 'enter', key: 'Enter', code: 'Enter', keyCode: 13, normalizedKey: 'Enter' },
};

export const DEFAULT_SEQUENCE_PRESS_MS = 80;
export const DEFAULT_SEQUENCE_RELEASE_MS = 100;
export const DEFAULT_SEQUENCE_FIRST_KEY_RELEASE_MS = 180;

export type TimerHandle = ReturnType<typeof setTimeout>;

export interface KeySequenceInjectorOptions {
  target: DispatchTargetLike;
  keys: readonly SyntheticKeySpec[];
  pressDurationMs?: number;
  releaseDelayMs?: number;
  firstKeyReleaseDelayMs?: number;
  EventCtor?: KeyboardEventConstructor;
  onBeforeDispatch?: (event: KeyboardEvent) => void;
  schedule?: (fn: () => void, ms: number) => TimerHandle;
  cancel?: (id: TimerHandle) => void;
  signal?: AbortSignal;
}

export interface KeySequenceInjectionResult {
  completed: boolean;
  dispatchedCount: number;
}

export function buildTierCodeKeySequence(rawCode: string): CpcKeySpec[] | null {
  const normalized = rawCode.trim().toLowerCase();
  if (normalized.length !== 4) return null;

  const charSpecs: CpcKeySpec[] = [];
  for (const ch of normalized) {
    if (!Object.prototype.hasOwnProperty.call(CPC_KEYS, ch)) {
      return null;
    }
    charSpecs.push(CPC_KEYS[ch as CpcKeyId]);
  }

  return [CPC_KEYS.c, ...charSpecs, CPC_KEYS.enter];
}

export function injectCpcKeySequence(
  options: KeySequenceInjectorOptions,
): Promise<KeySequenceInjectionResult> {
  const {
    target,
    keys,
    pressDurationMs = DEFAULT_SEQUENCE_PRESS_MS,
    releaseDelayMs = DEFAULT_SEQUENCE_RELEASE_MS,
    firstKeyReleaseDelayMs = DEFAULT_SEQUENCE_FIRST_KEY_RELEASE_MS,
    EventCtor = KeyboardEvent,
    onBeforeDispatch,
    schedule = (fn, ms) => setTimeout(fn, ms),
    cancel = (id) => clearTimeout(id),
    signal,
  } = options;

  if (keys.length === 0 || signal?.aborted) {
    return Promise.resolve({ completed: keys.length === 0 && !signal?.aborted, dispatchedCount: 0 });
  }

  return new Promise<KeySequenceInjectionResult>((resolve) => {
    let index = 0;
    let heldKey: SyntheticKeySpec | null = null;
    let timerId: TimerHandle | null = null;
    let settled = false;
    let dispatchedCount = 0;

    const dispatch = (type: 'keydown' | 'keyup', keySpec: SyntheticKeySpec) => {
      const event = createSyntheticKeyboardEvent(type, keySpec, EventCtor);
      onBeforeDispatch?.(event);
      target.dispatchEvent(event);
    };

    const cleanup = () => {
      if (timerId !== null) {
        cancel(timerId);
        timerId = null;
      }
      signal?.removeEventListener('abort', onAbort);
    };

    const finish = (completed: boolean) => {
      if (settled) return;
      settled = true;
      cleanup();
      resolve({ completed, dispatchedCount });
    };

    const onAbort = () => {
      if (heldKey) {
        const keyToRelease = heldKey;
        heldKey = null;
        dispatch('keyup', keyToRelease);
      }
      finish(false);
    };

    signal?.addEventListener('abort', onAbort, { once: true });

    const stepPress = () => {
      if (settled || signal?.aborted) {
        finish(false);
        return;
      }
      const keySpec = keys[index];
      heldKey = keySpec;
      dispatch('keydown', keySpec);

      timerId = schedule(() => {
        timerId = null;
        if (settled || signal?.aborted) {
          onAbort();
          return;
        }
        heldKey = null;
        dispatch('keyup', keySpec);
        dispatchedCount += 1;

        const isLast = index === keys.length - 1;
        if (isLast) {
          finish(true);
          return;
        }

        const gapMs = index === 0 ? firstKeyReleaseDelayMs : releaseDelayMs;
        index += 1;
        timerId = schedule(() => {
          timerId = null;
          stepPress();
        }, gapMs);
      }, pressDurationMs);
    };

    stepPress();
  });
}

export function createSyntheticKeyboardEvent(
  type: 'keydown' | 'keyup',
  keySpec: SyntheticKeySpec,
  EventCtor: KeyboardEventConstructor = KeyboardEvent,
): KeyboardEvent {
  const event = new EventCtor(type, {
    key: keySpec.key,
    code: keySpec.code,
    keyCode: keySpec.keyCode,
    which: keySpec.keyCode,
    bubbles: true,
    cancelable: true,
    composed: true,
  });

  if (event.keyCode !== keySpec.keyCode) {
    Object.defineProperty(event, 'keyCode', { value: keySpec.keyCode });
  }
  if (event.which !== keySpec.keyCode) {
    Object.defineProperty(event, 'which', { value: keySpec.keyCode });
  }

  return event;
}

export function resolveEmulatorDispatchTarget(
  container: EmulatorContainerLike | null | undefined,
  fallback: DispatchTargetLike,
): DispatchTargetLike;
export function resolveEmulatorDispatchTarget(
  container: EmulatorContainerLike | null | undefined,
  fallback?: DispatchTargetLike | null,
): DispatchTargetLike | null;
export function resolveEmulatorDispatchTarget(
  container: EmulatorContainerLike | null | undefined,
  fallback?: DispatchTargetLike | null,
): DispatchTargetLike | null {
  const canvas = container?.querySelector('canvas');
  if (canvas) return canvas;
  if (container) return container;
  if (fallback !== undefined) return fallback;
  return typeof window !== 'undefined' ? window : null;
}

export interface EmulatorKeydownGuardInput {
  readonly key: string;
  readonly ctrlKey?: boolean;
  readonly metaKey?: boolean;
  readonly altKey?: boolean;
  readonly isSynthetic?: boolean;
  readonly isDialogOpen?: boolean;
  readonly isEmulatorStageFocused: boolean;
  readonly isInteractiveControlFocused?: boolean;
}

export function shouldBlockEmulatorKeydown(input: EmulatorKeydownGuardInput): boolean {
  if (input.isSynthetic) return false;
  if (input.isDialogOpen) return true;
  if (input.isInteractiveControlFocused) return true;
  if (!input.isEmulatorStageFocused) return true;
  if (input.ctrlKey || input.metaKey || input.altKey) return true;
  if (input.key === 'Tab' || input.key === 'F6') return true;
  return false;
}
