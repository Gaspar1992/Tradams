import {
  getLocalStorage,
  readStorageItem,
  writeStorageItem,
  type StorageLike,
} from './storage.ts';

export interface DisplayConfig {
  crtEnabled: boolean;
}

export const DISPLAY_STORAGE_KEY = 'tradams.display.v1';

export function createDefaultDisplayConfig(): DisplayConfig {
  return {
    crtEnabled: true,
  };
}

export function serializeDisplayConfig(config: Readonly<DisplayConfig>): string {
  return JSON.stringify({
    crtEnabled: Boolean(config.crtEnabled),
  });
}

export function parseDisplayConfig(raw: string | null | undefined): DisplayConfig {
  const fallback = createDefaultDisplayConfig();
  if (!raw || typeof raw !== 'string') return fallback;

  try {
    const parsed = JSON.parse(raw) as unknown;
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
      return fallback;
    }

    const record = parsed as Record<string, unknown>;
    if (typeof record.crtEnabled !== 'boolean') {
      return fallback;
    }

    return {
      crtEnabled: record.crtEnabled,
    };
  } catch {
    return fallback;
  }
}

export function readDisplayConfig(storage?: StorageLike | null): DisplayConfig {
  const target = storage === undefined ? getLocalStorage() : storage;
  return parseDisplayConfig(readStorageItem(DISPLAY_STORAGE_KEY, target));
}

export function writeDisplayConfig(
  config: Readonly<DisplayConfig>,
  storage?: StorageLike | null,
): void {
  const target = storage === undefined ? getLocalStorage() : storage;
  writeStorageItem(DISPLAY_STORAGE_KEY, serializeDisplayConfig(config), target);
}
