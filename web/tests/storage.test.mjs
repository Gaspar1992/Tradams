import assert from 'node:assert/strict';
import { readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, it } from 'node:test';

import {
  getLocalStorage,
  getSessionStorage,
  readStorageItem,
  writeStorageItem,
} from '../src/utils/storage.ts';
import {
  createMemoryStorage,
  createThrowingStorage,
} from './helpers/mockStorage.mjs';

function collectFiles(dir) {
  const results = [];
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    const fullPath = join(dir, entry.name);
    if (entry.isDirectory()) {
      results.push(...collectFiles(fullPath));
    } else if (entry.isFile()) {
      results.push(fullPath);
    }
  }
  return results;
}

const srcDir = new URL('../src', import.meta.url).pathname;

function assertWindowStorageGetter(storageKey, getStorage) {
  const hadWindow = Object.prototype.hasOwnProperty.call(globalThis, 'window');
  const originalDescriptor = Object.getOwnPropertyDescriptor(globalThis, 'window');

  try {
    delete globalThis.window;
    assert.equal(getStorage(), null);

    const memoryStorage = createMemoryStorage();
    Object.defineProperty(globalThis, 'window', {
      configurable: true,
      writable: true,
      value: { [storageKey]: memoryStorage },
    });
    assert.strictEqual(getStorage(), memoryStorage);

    const restrictedWindow = {};
    Object.defineProperty(restrictedWindow, storageKey, {
      configurable: true,
      get() {
        throw new Error('SecurityError');
      },
    });
    Object.defineProperty(globalThis, 'window', {
      configurable: true,
      writable: true,
      value: restrictedWindow,
    });
    assert.equal(getStorage(), null);
  } finally {
    if (hadWindow && originalDescriptor) {
      Object.defineProperty(globalThis, 'window', originalDescriptor);
    } else {
      delete globalThis.window;
    }
  }
}

function assertSoleStorageSrcMatch(pattern, label) {
  const matches = collectFiles(srcDir).filter((filePath) =>
    pattern.test(readFileSync(filePath, 'utf8')),
  );

  assert.equal(matches.length, 1);
  assert.ok(
    matches[0].endsWith('/utils/storage.ts'),
    `Expected sole ${label} in utils/storage.ts, found: ${matches.join(', ')}`,
  );
}

describe('shared storage helper', () => {
  it('reads and writes values cleanly with a valid StorageLike backend', () => {
    const storage = createMemoryStorage();
    assert.equal(readStorageItem('tradams.test.key', storage), null);

    assert.equal(writeStorageItem('tradams.test.key', 'hello', storage), true);
    assert.equal(readStorageItem('tradams.test.key', storage), 'hello');
  });

  it('handles null and undefined storage without throwing', () => {
    assert.equal(readStorageItem('tradams.test.key', null), null);
    assert.equal(readStorageItem('tradams.test.key', undefined), null);
    assert.equal(readStorageItem('tradams.test.key'), null);

    assert.equal(writeStorageItem('tradams.test.key', 'value', null), false);
    assert.equal(writeStorageItem('tradams.test.key', 'value', undefined), false);
    assert.equal(writeStorageItem('tradams.test.key', 'value'), false);
  });

  it('catches getItem and setItem exceptions silently', () => {
    const throwingStorage = createThrowingStorage();

    assert.equal(readStorageItem('tradams.test.key', throwingStorage), null);
    assert.equal(writeStorageItem('tradams.test.key', 'value', throwingStorage), false);
  });

  it('resolves window.localStorage safely via getLocalStorage and catches restricted getters', () => {
    assertWindowStorageGetter('localStorage', getLocalStorage);
  });

  it('resolves window.sessionStorage safely via getSessionStorage and catches restricted getters', () => {
    assertWindowStorageGetter('sessionStorage', getSessionStorage);
  });

  it('keeps StorageLike declared only once across web/src/', () => {
    assertSoleStorageSrcMatch(/\binterface\s+StorageLike\b/, 'StorageLike declaration');
  });

  it('prevents direct window.localStorage access outside web/src/utils/storage.ts', () => {
    assertSoleStorageSrcMatch(/\bwindow\.localStorage\b/, 'window.localStorage access');
  });

  it('prevents direct window.sessionStorage access outside web/src/utils/storage.ts', () => {
    assertSoleStorageSrcMatch(/\bwindow\.sessionStorage\b/, 'window.sessionStorage access');
  });
});
