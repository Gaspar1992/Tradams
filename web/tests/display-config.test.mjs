import assert from 'node:assert/strict';
import { describe, it } from 'node:test';

import {
  DISPLAY_STORAGE_KEY,
  createDefaultDisplayConfig,
  parseDisplayConfig,
  serializeDisplayConfig,
} from '../src/utils/displayConfig.ts';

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
});
