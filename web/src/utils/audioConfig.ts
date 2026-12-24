export const AUDIO_STORAGE_KEY = 'tradams.audio.v1';
export const DEFAULT_AUDIO_VOLUME = 100;
export const MIN_AUDIO_VOLUME = 0;
export const MAX_AUDIO_VOLUME = 100;

export interface AudioConfig {
  muted: boolean;
  volume: number;
}

export interface StorageLike {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
}

export function createDefaultAudioConfig(): AudioConfig {
  return {
    muted: false,
    volume: DEFAULT_AUDIO_VOLUME,
  };
}

export function clampAudioVolume(value: number): number {
  if (!Number.isFinite(value)) return DEFAULT_AUDIO_VOLUME;
  return Math.round(Math.min(MAX_AUDIO_VOLUME, Math.max(MIN_AUDIO_VOLUME, value)));
}

export function getDisplayVolume(config: Readonly<AudioConfig>): number {
  return config.muted ? 0 : clampAudioVolume(config.volume);
}

export function getEffectiveGain(config: Readonly<AudioConfig>): number {
  if (config.muted) return 0;
  return clampAudioVolume(config.volume) / 100;
}

export function toggleAudioMute(config: Readonly<AudioConfig>): AudioConfig {
  const safeVolume = clampAudioVolume(config.volume);
  if (config.muted) {
    return {
      muted: false,
      volume: safeVolume > 0 ? safeVolume : DEFAULT_AUDIO_VOLUME,
    };
  }
  return {
    muted: true,
    volume: safeVolume > 0 ? safeVolume : DEFAULT_AUDIO_VOLUME,
  };
}

export function setAudioVolume(config: Readonly<AudioConfig>, nextVolume: number): AudioConfig {
  const clamped = clampAudioVolume(nextVolume);
  if (clamped === 0) {
    const preserved = clampAudioVolume(config.volume);
    return {
      muted: true,
      volume: preserved > 0 ? preserved : DEFAULT_AUDIO_VOLUME,
    };
  }
  return {
    muted: false,
    volume: clamped,
  };
}

export function serializeAudioConfig(config: Readonly<AudioConfig>): string {
  const safeVolume = clampAudioVolume(config.volume);
  return JSON.stringify({
    muted: Boolean(config.muted),
    volume: safeVolume > 0 ? safeVolume : DEFAULT_AUDIO_VOLUME,
  });
}

export function parseAudioConfig(raw: string | null | undefined): AudioConfig {
  const fallback = createDefaultAudioConfig();
  if (!raw || typeof raw !== 'string') return fallback;

  try {
    const parsed = JSON.parse(raw) as Record<string, unknown>;
    if (!parsed || typeof parsed !== 'object') return fallback;

    const rawVolume = typeof parsed.volume === 'number' ? clampAudioVolume(parsed.volume) : fallback.volume;
    const rawMuted = typeof parsed.muted === 'boolean' ? parsed.muted : rawVolume === 0;

    return {
      muted: rawMuted,
      volume: rawVolume > 0 ? rawVolume : fallback.volume,
    };
  } catch {
    return fallback;
  }
}

export function readAudioConfig(storage?: StorageLike | null): AudioConfig {
  if (!storage) return createDefaultAudioConfig();
  try {
    return parseAudioConfig(storage.getItem(AUDIO_STORAGE_KEY));
  } catch {
    return createDefaultAudioConfig();
  }
}

export function writeAudioConfig(
  config: Readonly<AudioConfig>,
  storage?: StorageLike | null,
): void {
  if (!storage) return;
  try {
    storage.setItem(AUDIO_STORAGE_KEY, serializeAudioConfig(config));
  } catch {
    // Ignore storage quota or private-browsing errors.
  }
}
