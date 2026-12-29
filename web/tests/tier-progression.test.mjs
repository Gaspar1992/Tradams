import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { describe, it } from 'node:test';

import {
  TIER_DEFINITIONS,
  TIER_PROGRESSION_STORAGE_KEY,
  applyUnlockedTierCode,
  clampTierLevel,
  createDefaultTierProgression,
  getNextLockedTier,
  getTierDefinition,
  normalizeTierCode,
  parseTierProgression,
  readTierProgression,
  resolveTierByCode,
  serializeTierProgression,
  writeTierProgression,
} from '../src/utils/tierProgression.ts';

function createMemoryStorage(initial = {}) {
  const map = new Map(Object.entries(initial));
  return {
    map,
    getItem(key) {
      return map.has(key) ? map.get(key) : null;
    },
    setItem(key, value) {
      map.set(key, String(value));
    },
  };
}

function createThrowingStorage() {
  return {
    getItem() {
      throw new Error('SecurityError: storage unavailable');
    },
    setItem() {
      throw new Error('QuotaExceededError: storage unavailable');
    },
  };
}

describe('tierProgression storage and code helpers', () => {
  it('defines all 4 canonical CPC tier codes in order', () => {
    assert.deepEqual(
      TIER_DEFINITIONS.map((d) => [d.tier, d.code, d.maxLevel]),
      [
        [1, 'T1R4', 4],
        [2, 'T2R8', 8],
        [3, 'T312', 12],
        [4, 'T416', 16],
      ],
    );
    assert.equal(getTierDefinition(0), null);
    assert.equal(getTierDefinition(5), null);
    assert.equal(getTierDefinition(2)?.code, 'T2R8');
  });

  it('clamps tier levels and normalizes/resolves tier codes case-insensitively', () => {
    assert.equal(clampTierLevel(-2), 0);
    assert.equal(clampTierLevel(0), 0);
    assert.equal(clampTierLevel(2.9), 2);
    assert.equal(clampTierLevel(9), 4);
    assert.equal(clampTierLevel(Number.NaN), 0);

    assert.equal(normalizeTierCode(' t1r4 '), 'T1R4');
    assert.equal(resolveTierByCode(' t2r8 ')?.tier, 2);
    assert.equal(resolveTierByCode('T416')?.maxLevel, 16);
    assert.equal(resolveTierByCode('XXXX'), null);
    assert.equal(resolveTierByCode(''), null);
  });

  it('upgrades highest unlocked tier without downgrading when an earlier code is entered', () => {
    const start = createDefaultTierProgression();
    assert.equal(getNextLockedTier(start)?.code, 'T1R4');

    const r1 = applyUnlockedTierCode(start, 't2r8');
    assert.equal(r1.matched?.tier, 2);
    assert.equal(r1.upgraded, true);
    assert.deepEqual(r1.nextState, { maxUnlockedTier: 2 });
    assert.equal(getNextLockedTier(r1.nextState)?.code, 'T312');

    const r2 = applyUnlockedTierCode(r1.nextState, 'T1R4');
    assert.equal(r2.matched?.tier, 1);
    assert.equal(r2.upgraded, false);
    assert.deepEqual(r2.nextState, { maxUnlockedTier: 2 });

    const r3 = applyUnlockedTierCode(r1.nextState, 'BAD1');
    assert.equal(r3.matched, null);
    assert.equal(r3.upgraded, false);
    assert.deepEqual(r3.nextState, { maxUnlockedTier: 2 });

    const r4 = applyUnlockedTierCode(r1.nextState, 'T416');
    assert.equal(r4.upgraded, true);
    assert.equal(getNextLockedTier(r4.nextState), null);
  });

  it('persists and parses progression in localStorage and falls back safely on corruption or errors', () => {
    const storage = createMemoryStorage();
    assert.deepEqual(readTierProgression(storage), { maxUnlockedTier: 0 });

    writeTierProgression({ maxUnlockedTier: 3 }, storage);
    assert.equal(storage.getItem(TIER_PROGRESSION_STORAGE_KEY), serializeTierProgression({ maxUnlockedTier: 3 }));
    assert.deepEqual(readTierProgression(storage), { maxUnlockedTier: 3 });

    assert.deepEqual(parseTierProgression('{"maxUnlockedTier":99}'), { maxUnlockedTier: 4 });
    assert.deepEqual(parseTierProgression('{"maxUnlockedTier":-1}'), { maxUnlockedTier: 0 });
    assert.deepEqual(parseTierProgression('not-json'), { maxUnlockedTier: 0 });
    assert.deepEqual(parseTierProgression('{"maxUnlockedTier":"2"}'), { maxUnlockedTier: 0 });

    const throwingStorage = createThrowingStorage();
    assert.deepEqual(readTierProgression(throwingStorage), { maxUnlockedTier: 0 });
    assert.doesNotThrow(() => writeTierProgression({ maxUnlockedTier: 2 }, throwingStorage));
  });
});

describe('index.astro Tier Progression card & cold-restart dialog', () => {
  const indexSource = readFileSync(new URL('../src/pages/index.astro', import.meta.url), 'utf8');

  it('renders interactive Tier Progression card with restore button, code form, ARIA status, and 4 tier rows', () => {
    assert.match(indexSource, /id="tier-progression-card"/);
    assert.match(indexSource, /id="restore-cpc-btn"/);
    assert.match(indexSource, /id="restore-status-text"[^>]*role="status"[^>]*aria-live="polite"/);
    assert.match(indexSource, /id="victory-code-form"/);
    assert.match(indexSource, /id="victory-code-input"[^>]*maxlength="4"/);
    assert.match(indexSource, /data-tier-code="T1R4"/);
    assert.match(indexSource, /data-tier-code="T2R8"/);
    assert.match(indexSource, /data-tier-code="T312"/);
    assert.match(indexSource, /data-tier-code="T416"/);
  });

  it('notes in the cold-restart dialog that saved portal tiers can be restored after restart', () => {
    assert.match(indexSource, /id="restart-dialog-desc"[^>]*data-i18n="restart\.body"/);
    assert.match(indexSource, /restaurar tus tiers guardados en el portal tras el reinicio/);
  });

  it('uses shared high-contrast palette tokens for locked rows, placeholder, and form borders', () => {
    assert.match(indexSource, /\.tier-row\s*\{[^}]*color:\s*var\(--muted\);/);
    assert.match(indexSource, /\.tier-code-input::placeholder\s*\{[^}]*color:\s*var\(--muted\);/);
    assert.match(indexSource, /\.tier-code-input\s*\{[^}]*border:\s*1px solid var\(--btn-border\);/);
    assert.match(indexSource, /\.tier-save-btn\s*\{[^}]*border:\s*1px solid var\(--btn-border\);/);
    assert.match(
      indexSource,
      /\.tier-code-input\[aria-invalid='true'\]\s*\{[^}]*border-color:\s*var\(--btn-danger-border\);/,
    );
  });

  it('derives #victory-code-input accessible name from its visible label without aria-label override', () => {
    const inputMatch = indexSource.match(/<input[^>]*id="victory-code-input"[^>]*\/>/);
    assert.ok(inputMatch, 'Expected #victory-code-input element in index.astro');
    assert.doesNotMatch(inputMatch[0], /\baria-label=/);
    assert.doesNotMatch(inputMatch[0], /\bdata-i18n-aria=/);
    assert.match(indexSource, /<label[^>]*for="victory-code-input"[^>]*data-i18n="tiers\.recordLabel"/);
  });

  it('binds and clears aria-invalid and aria-describedby="restore-status-text" during code validation', () => {
    assert.match(indexSource, /victoryCodeInput\.setAttribute\('aria-invalid',\s*'true'\)/);
    assert.match(indexSource, /victoryCodeInput\.setAttribute\('aria-describedby',\s*'restore-status-text'\)/);
    assert.match(indexSource, /victoryCodeInput\?\.removeAttribute\('aria-invalid'\)/);
    assert.match(indexSource, /victoryCodeInput\?\.removeAttribute\('aria-describedby'\)/);
    assert.match(indexSource, /victoryCodeInput\?\.addEventListener\('input',/);
  });
});
