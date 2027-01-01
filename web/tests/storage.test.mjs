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
    const hadWindow = Object.prototype.hasOwnProperty.call(globalThis, 'window');
    const originalDescriptor = Object.getOwnPropertyDescriptor(globalThis, 'window');

    try {
      delete globalThis.window;
      assert.equal(getLocalStorage(), null);

      const memoryStorage = createMemoryStorage();
      Object.defineProperty(globalThis, 'window', {
        configurable: true,
        writable: true,
        value: { localStorage: memoryStorage },
      });
      assert.strictEqual(getLocalStorage(), memoryStorage);

      const restrictedWindow = {};
      Object.defineProperty(restrictedWindow, 'localStorage', {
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
      assert.equal(getLocalStorage(), null);
    } finally {
      if (hadWindow && originalDescriptor) {
        Object.defineProperty(globalThis, 'window', originalDescriptor);
      } else {
        delete globalThis.window;
      }
    }
  });

  it('resolves window.sessionStorage safely via getSessionStorage and catches restricted getters', () => {
    const hadWindow = Object.prototype.hasOwnProperty.call(globalThis, 'window');
    const originalDescriptor = Object.getOwnPropertyDescriptor(globalThis, 'window');

    try {
      delete globalThis.window;
      assert.equal(getSessionStorage(), null);

      const memoryStorage = createMemoryStorage();
      Object.defineProperty(globalThis, 'window', {
        configurable: true,
        writable: true,
        value: { sessionStorage: memoryStorage },
      });
      assert.strictEqual(getSessionStorage(), memoryStorage);

      const restrictedWindow = {};
      Object.defineProperty(restrictedWindow, 'sessionStorage', {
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
      assert.equal(getSessionStorage(), null);
    } finally {
      if (hadWindow && originalDescriptor) {
        Object.defineProperty(globalThis, 'window', originalDescriptor);
      } else {
        delete globalThis.window;
      }
    }
  });

  it('keeps StorageLike declared only once across web/src/', () => {
    const srcDir = new URL('../src', import.meta.url).pathname;
    const declarations = collectFiles(srcDir).filter((filePath) =>
      /\binterface\s+StorageLike\b/.test(readFileSync(filePath, 'utf8')),
    );

    assert.equal(declarations.length, 1);
    assert.ok(
      declarations[0].endsWith('/utils/storage.ts'),
      `Expected sole StorageLike declaration in utils/storage.ts, found: ${declarations.join(', ')}`,
    );
  });

  it('prevents direct window.localStorage access outside web/src/utils/storage.ts', () => {
    const srcDir = new URL('../src', import.meta.url).pathname;
    const directAccesses = collectFiles(srcDir).filter((filePath) =>
      /\bwindow\.localStorage\b/.test(readFileSync(filePath, 'utf8')),
    );

    assert.equal(directAccesses.length, 1);
    assert.ok(
      directAccesses[0].endsWith('/utils/storage.ts'),
      `Expected sole window.localStorage access in utils/storage.ts, found: ${directAccesses.join(', ')}`,
    );
  });

  it('prevents direct window.sessionStorage access outside web/src/utils/storage.ts', () => {
    const srcDir = new URL('../src', import.meta.url).pathname;
    const directAccesses = collectFiles(srcDir).filter((filePath) =>
      /\bwindow\.sessionStorage\b/.test(readFileSync(filePath, 'utf8')),
    );

    assert.equal(directAccesses.length, 1);
    assert.ok(
      directAccesses[0].endsWith('/utils/storage.ts'),
      `Expected sole window.sessionStorage access in utils/storage.ts, found: ${directAccesses.join(', ')}`,
    );
  });
});
