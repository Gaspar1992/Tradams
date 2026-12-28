export const TIER_PROGRESSION_STORAGE_KEY = 'tradams.progression.v1';

export type TierLevel = 0 | 1 | 2 | 3 | 4;

export interface TierDefinition {
  readonly tier: 1 | 2 | 3 | 4;
  readonly code: string;
  readonly maxLevel: number;
}

export interface TierProgressionState {
  maxUnlockedTier: TierLevel;
}

export interface StorageLike {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
}

export interface ApplyTierCodeResult {
  readonly matched: TierDefinition | null;
  readonly nextState: TierProgressionState;
  readonly upgraded: boolean;
}

export const TIER_DEFINITIONS: readonly TierDefinition[] = [
  { tier: 1, code: 'T1R4', maxLevel: 4 },
  { tier: 2, code: 'T2R8', maxLevel: 8 },
  { tier: 3, code: 'T312', maxLevel: 12 },
  { tier: 4, code: 'T416', maxLevel: 16 },
];

export function createDefaultTierProgression(): TierProgressionState {
  return { maxUnlockedTier: 0 };
}

export function clampTierLevel(value: number): TierLevel {
  if (!Number.isFinite(value)) return 0;
  const rounded = Math.trunc(value);
  if (rounded <= 0) return 0;
  if (rounded >= 4) return 4;
  return rounded as TierLevel;
}

export function normalizeTierCode(raw: string | null | undefined): string {
  if (typeof raw !== 'string') return '';
  return raw.trim().toUpperCase();
}

export function resolveTierByCode(raw: string | null | undefined): TierDefinition | null {
  const normalized = normalizeTierCode(raw);
  if (!normalized) return null;
  return TIER_DEFINITIONS.find((entry) => entry.code === normalized) ?? null;
}

export function getTierDefinition(tier: number): TierDefinition | null {
  if (!Number.isInteger(tier) || tier < 1 || tier > 4) return null;
  return TIER_DEFINITIONS[tier - 1] ?? null;
}

export function getNextLockedTier(state: Readonly<TierProgressionState>): TierDefinition | null {
  const safeTier = clampTierLevel(state.maxUnlockedTier);
  return TIER_DEFINITIONS.find((entry) => entry.tier > safeTier) ?? null;
}

export function applyUnlockedTierCode(
  state: Readonly<TierProgressionState>,
  rawCode: string | null | undefined,
): ApplyTierCodeResult {
  const currentTier = clampTierLevel(state.maxUnlockedTier);
  const matched = resolveTierByCode(rawCode);
  if (!matched) {
    return {
      matched: null,
      nextState: { maxUnlockedTier: currentTier },
      upgraded: false,
    };
  }

  const nextTier = (matched.tier > currentTier ? matched.tier : currentTier) as TierLevel;
  return {
    matched,
    nextState: { maxUnlockedTier: nextTier },
    upgraded: nextTier > currentTier,
  };
}

export function serializeTierProgression(state: Readonly<TierProgressionState>): string {
  return JSON.stringify({
    maxUnlockedTier: clampTierLevel(state.maxUnlockedTier),
  });
}

export function parseTierProgression(raw: string | null | undefined): TierProgressionState {
  const fallback = createDefaultTierProgression();
  if (!raw || typeof raw !== 'string') return fallback;

  try {
    const parsed = JSON.parse(raw) as Record<string, unknown>;
    if (!parsed || typeof parsed !== 'object') return fallback;
    if (typeof parsed.maxUnlockedTier !== 'number') return fallback;
    return {
      maxUnlockedTier: clampTierLevel(parsed.maxUnlockedTier),
    };
  } catch {
    return fallback;
  }
}

export function readTierProgression(storage?: StorageLike | null): TierProgressionState {
  if (!storage) return createDefaultTierProgression();
  try {
    return parseTierProgression(storage.getItem(TIER_PROGRESSION_STORAGE_KEY));
  } catch {
    return createDefaultTierProgression();
  }
}

export function writeTierProgression(
  state: Readonly<TierProgressionState>,
  storage?: StorageLike | null,
): void {
  if (!storage) return;
  try {
    storage.setItem(TIER_PROGRESSION_STORAGE_KEY, serializeTierProgression(state));
  } catch {
    // Ignore storage quota or private-browsing errors.
  }
}
