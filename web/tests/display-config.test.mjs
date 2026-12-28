import assert from 'node:assert/strict';
import { describe, it } from 'node:test';

import {
  DISPLAY_STORAGE_KEY,
  createDefaultDisplayConfig,
  parseDisplayConfig,
  readDisplayConfig,
  serializeDisplayConfig,
  writeDisplayConfig,
} from '../src/utils/displayConfig.ts';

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

describe('displayConfig persistence helpers', () => {
  it('uses tradams.display.v1 storage key and enables CRT by default', () => {
    assert.equal(DISPLAY_STORAGE_KEY, 'tradams.display.v1');
    assert.deepEqual(createDefaultDisplayConfig(), { crtEnabled: true });
  });

  it('round-trips valid CRT preferences through serialize and parse', () => {
    const crtOn = { crtEnabled: true };
    const crtOff = { crtEnabled: false };

    assert.deepEqual(parseDisplayConfig(serializeDisplayConfig(crtOn)), crtOn);
    assert.deepEqual(parseDisplayConfig(serializeDisplayConfig(crtOff)), crtOff);
  });

  it('falls back to defaults on empty, malformed, or invalid JSON payloads', () => {
    const defaults = createDefaultDisplayConfig();

    assert.deepEqual(parseDisplayConfig(null), defaults);
    assert.deepEqual(parseDisplayConfig(undefined), defaults);
    assert.deepEqual(parseDisplayConfig(''), defaults);
    assert.deepEqual(parseDisplayConfig('{not-valid-json'), defaults);
    assert.deepEqual(parseDisplayConfig('null'), defaults);
    assert.deepEqual(parseDisplayConfig('[]'), defaults);
    assert.deepEqual(parseDisplayConfig('{}'), defaults);
    assert.deepEqual(parseDisplayConfig('{"crtEnabled":"false"}'), defaults);
    assert.deepEqual(parseDisplayConfig('{"crtEnabled":0}'), defaults);
  });

  it('reads and writes display config via DISPLAY_STORAGE_KEY and survives storage errors', () => {
    const storage = createMemoryStorage();
    const crtOff = { crtEnabled: false };

    writeDisplayConfig(crtOff, storage);
    assert.equal(storage.map.has(DISPLAY_STORAGE_KEY), true);
    assert.deepEqual(readDisplayConfig(storage), crtOff);

    const throwingStorage = {
      getItem() {
        throw new Error('SecurityError');
      },
      setItem() {
        throw new Error('QuotaExceededError');
      },
    };

    assert.deepEqual(readDisplayConfig(throwingStorage), createDefaultDisplayConfig());
    assert.doesNotThrow(() => writeDisplayConfig(crtOff, throwingStorage));
    assert.deepEqual(readDisplayConfig(null), createDefaultDisplayConfig());
    assert.doesNotThrow(() => writeDisplayConfig(crtOff, null));
    assert.deepEqual(readDisplayConfig(undefined), createDefaultDisplayConfig());
    assert.doesNotThrow(() => writeDisplayConfig(crtOff, undefined));
  });
});
