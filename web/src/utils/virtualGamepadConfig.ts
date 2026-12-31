import {
  readStorageItem,
  writeStorageItem,
  type StorageLike,
} from './storage.ts';

export type { StorageLike };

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
