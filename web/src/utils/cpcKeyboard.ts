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
  | 'm';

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
};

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
