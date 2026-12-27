import assert from 'node:assert/strict';
import { describe, it } from 'node:test';

import {
  AUDIO_STORAGE_KEY,
  DEFAULT_AUDIO_VOLUME,
  clampAudioVolume,
  createDefaultAudioConfig,
  getDisplayVolume,
  getEffectiveGain,
  parseAudioConfig,
  readAudioConfig,
  serializeAudioConfig,
  setAudioVolume,
  toggleAudioMute,
  writeAudioConfig,
} from '../src/utils/audioConfig.ts';

function createMemoryStorage() {
  const map = new Map();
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

describe('audioConfig state transitions and gain calculation', () => {
  it('clamps volume to 0..100 integers and defaults non-finite values', () => {
    assert.equal(clampAudioVolume(42.6), 43);
    assert.equal(clampAudioVolume(-10), 0);
    assert.equal(clampAudioVolume(150), 100);
    assert.equal(clampAudioVolume(Number.NaN), DEFAULT_AUDIO_VOLUME);
    assert.equal(clampAudioVolume(Number.POSITIVE_INFINITY), DEFAULT_AUDIO_VOLUME);
  });

  it('mutes to 0 gain while preserving previous non-zero volume and restores on unmute', () => {
    const at40 = setAudioVolume(createDefaultAudioConfig(), 40);
    assert.deepEqual(at40, { muted: false, volume: 40 });
    assert.equal(getEffectiveGain(at40), 0.4);
    assert.equal(getDisplayVolume(at40), 40);

    const muted = toggleAudioMute(at40);
    assert.deepEqual(muted, { muted: true, volume: 40 });
    assert.equal(getEffectiveGain(muted), 0);
    assert.equal(getDisplayVolume(muted), 0);

    const restored = toggleAudioMute(muted);
    assert.deepEqual(restored, { muted: false, volume: 40 });
    assert.equal(getEffectiveGain(restored), 0.4);
    assert.equal(getDisplayVolume(restored), 40);
  });

  it('mutes when slider is dragged to 0 and unmutes when dragged above 0', () => {
    const at75 = setAudioVolume(createDefaultAudioConfig(), 75);
    const atZero = setAudioVolume(at75, 0);
    assert.deepEqual(atZero, { muted: true, volume: 75 });
    assert.equal(getEffectiveGain(atZero), 0);
    assert.equal(getDisplayVolume(atZero), 0);

    const draggedUp = setAudioVolume(atZero, 55);
    assert.deepEqual(draggedUp, { muted: false, volume: 55 });
    assert.equal(getEffectiveGain(draggedUp), 0.55);
  });
});

describe('audioConfig localStorage persistence and error resilience', () => {
  it('round-trips audio config through tradams.audio.v1 and handles invalid payloads', () => {
    const storage = createMemoryStorage();
    const state = { muted: true, volume: 65 };
    writeAudioConfig(state, storage);
    assert.equal(storage.map.has(AUDIO_STORAGE_KEY), true);
    assert.deepEqual(readAudioConfig(storage), state);

    assert.deepEqual(parseAudioConfig('{corrupt json'), createDefaultAudioConfig());
    assert.deepEqual(parseAudioConfig(null), createDefaultAudioConfig());
    assert.deepEqual(
      parseAudioConfig(serializeAudioConfig({ muted: false, volume: 180 })),
      { muted: false, volume: 100 },
    );
  });

  it('catches storage exceptions cleanly in restricted contexts', () => {
    const throwingStorage = {
      getItem() {
        throw new Error('SecurityError');
      },
      setItem() {
        throw new Error('QuotaExceededError');
      },
    };

    assert.deepEqual(readAudioConfig(throwingStorage), createDefaultAudioConfig());
    assert.doesNotThrow(() => writeAudioConfig({ muted: true, volume: 50 }, throwingStorage));
    assert.deepEqual(readAudioConfig(null), createDefaultAudioConfig());
  });
});
