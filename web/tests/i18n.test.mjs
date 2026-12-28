import assert from 'node:assert/strict';
import { describe, it } from 'node:test';

import {
  LOCALE_STORAGE_KEY,
  TRANSLATIONS,
  applyDocumentTranslations,
  detectBrowserLocale,
  normalizeLocale,
  readStoredLocale,
  resolveInitialLocale,
  t,
  writeStoredLocale,
} from '../src/utils/i18n.ts';
import { ACTIONS, getActionLabel } from '../src/utils/controlsConfig.ts';
import { createVirtualGamepadController } from '../src/utils/virtualGamepad.ts';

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

describe('i18n locale detection and storage helpers', () => {
  it('detects Spanish for es* browser tags and English for all other locales', () => {
    assert.equal(detectBrowserLocale('es-ES'), 'es');
    assert.equal(detectBrowserLocale('es-419'), 'es');
    assert.equal(detectBrowserLocale('es'), 'es');
    assert.equal(detectBrowserLocale('ES-MX'), 'es');
    assert.equal(detectBrowserLocale('es_AR'), 'es');

    assert.equal(detectBrowserLocale('en-US'), 'en');
    assert.equal(detectBrowserLocale('en-GB'), 'en');
    assert.equal(detectBrowserLocale('fr-FR'), 'en');
    assert.equal(detectBrowserLocale('de-DE'), 'en');
    assert.equal(detectBrowserLocale(''), 'en');
    assert.equal(detectBrowserLocale(null), 'en');
    assert.equal(detectBrowserLocale(undefined), 'en');
  });

  it('normalizes valid locale strings and rejects unknown values', () => {
    assert.equal(normalizeLocale('es'), 'es');
    assert.equal(normalizeLocale('EN'), 'en');
    assert.equal(normalizeLocale(' en '), 'en');
    assert.equal(normalizeLocale('fr'), null);
    assert.equal(normalizeLocale(''), null);
    assert.equal(normalizeLocale(null), null);
  });

  it('persists and reads locale from storage, prioritizing stored locale over browser language', () => {
    const storage = createMemoryStorage();
    assert.equal(readStoredLocale(storage), null);

    writeStoredLocale('en', storage);
    assert.equal(storage.getItem(LOCALE_STORAGE_KEY), 'en');
    assert.equal(readStoredLocale(storage), 'en');
    assert.equal(resolveInitialLocale({ storage, browserLang: 'es-ES' }), 'en');

    writeStoredLocale('es', storage);
    assert.equal(resolveInitialLocale({ storage, browserLang: 'en-US' }), 'es');
  });

  it('falls back gracefully when localStorage throws or contains invalid data', () => {
    const throwingStorage = createThrowingStorage();
    assert.equal(readStoredLocale(throwingStorage), null);
    assert.doesNotThrow(() => writeStoredLocale('en', throwingStorage));
    assert.equal(resolveInitialLocale({ storage: throwingStorage, browserLang: 'es-419' }), 'es');
    assert.equal(resolveInitialLocale({ storage: throwingStorage, browserLang: 'fr-FR' }), 'en');

    const corruptedStorage = createMemoryStorage({ [LOCALE_STORAGE_KEY]: 'ja-JP' });
    assert.equal(readStoredLocale(corruptedStorage), null);
    assert.equal(resolveInitialLocale({ storage: corruptedStorage, browserLang: 'en-US' }), 'en');
  });
});

describe('i18n dictionary parity and interpolation', () => {
  it('maintains identical keys, non-empty values, and matching placeholders between es and en', () => {
    const esKeys = Object.keys(TRANSLATIONS.es).sort();
    const enKeys = Object.keys(TRANSLATIONS.en).sort();
    assert.deepEqual(enKeys, esKeys);

    const placeholderRegex = /\{[a-zA-Z0-9_]+\}/g;
    for (const key of esKeys) {
      const esVal = TRANSLATIONS.es[key];
      const enVal = TRANSLATIONS.en[key];
      assert.equal(typeof esVal, 'string');
      assert.equal(typeof enVal, 'string');
      assert.ok(esVal.trim().length > 0, `Expected non-empty Spanish value for ${key}`);
      assert.ok(enVal.trim().length > 0, `Expected non-empty English value for ${key}`);

      const esPlaceholders = (esVal.match(placeholderRegex) ?? []).sort();
      const enPlaceholders = (enVal.match(placeholderRegex) ?? []).sort();
      assert.deepEqual(
        enPlaceholders,
        esPlaceholders,
        `Placeholder mismatch for key "${key}": es=${JSON.stringify(esPlaceholders)} en=${JSON.stringify(enPlaceholders)}`,
      );
    }
  });

  it('interpolates parameters cleanly in both Spanish and English', () => {
    assert.equal(t('toolbar.changelogCount', 'es', { count: 12 }), 'Ver Evolutivo (12 Releases)');
    assert.equal(t('toolbar.changelogCount', 'en', { count: 12 }), 'View Changelog (12 Releases)');
    assert.equal(
      t('modal.assignedSwapped', 'en', { action: 'Shoot', input: 'Z', swapped: 'Dash' }),
      'Shoot assigned to Z (swapped with Dash).',
    );
  });

  it('provides localized action labels in controlsConfig from i18n for every action', () => {
    for (const action of ACTIONS) {
      const key = `action.${action.id}`;
      assert.ok(key in TRANSLATIONS.es, `Expected ${key} in TRANSLATIONS.es`);
      assert.ok(key in TRANSLATIONS.en, `Expected ${key} in TRANSLATIONS.en`);
      assert.equal(action.label, TRANSLATIONS.es[key]);
      assert.equal(getActionLabel(action.id, 'es'), TRANSLATIONS.es[key]);
      assert.equal(getActionLabel(action.id, 'en'), TRANSLATIONS.en[key]);
    }
    assert.equal(getActionLabel('up', 'en'), 'Up');
    assert.equal(getActionLabel('shootUp', 'en'), 'Shoot up');
    assert.equal(getActionLabel('shootDown', 'en'), 'Shoot down');
    assert.equal(getActionLabel('shootLeft', 'en'), 'Shoot left');
    assert.equal(getActionLabel('shootRight', 'en'), 'Shoot right');
    assert.equal(getActionLabel('mine', 'en'), 'Place mine');
    assert.equal(getActionLabel('pause', 'en'), 'Pause & minimap');
    assert.equal(getActionLabel('mute', 'en'), 'Mute audio');
  });

  it('translates all action data-i18n cells via applyDocumentTranslations', () => {
    const cells = ACTIONS.map((action) => ({
      actionId: action.id,
      dataset: { i18n: `action.${action.id}` },
      textContent: action.label,
    }));
    const root = {
      querySelectorAll(selector) {
        if (selector === '[data-i18n]') return cells;
        return [];
      },
    };

    applyDocumentTranslations(root, 'en');
    for (const cell of cells) {
      assert.equal(cell.textContent, TRANSLATIONS.en[`action.${cell.actionId}`]);
    }

    applyDocumentTranslations(root, 'es');
    for (const cell of cells) {
      assert.equal(cell.textContent, TRANSLATIONS.es[`action.${cell.actionId}`]);
    }
  });

  it('supports localized announcements in createVirtualGamepadController', () => {
    const announcements = [];
    let toggleHandler = null;
    const controller = createVirtualGamepadController({
      panel: {
        hidden: true,
        querySelectorAll: () => [],
        addEventListener() {},
        removeEventListener() {},
      },
      toggleButton: {
        setAttribute() {},
        addEventListener(type, fn) {
          if (type === 'click') toggleHandler = fn;
        },
        removeEventListener() {},
      },
      getEventTarget: () => null,
      announce: (msg) => announcements.push(msg),
      getAnnouncement: (visible) => (visible ? 'Touch controls shown.' : 'Touch controls hidden.'),
      win: {
        matchMedia: () => ({ matches: false }),
        navigator: { maxTouchPoints: 0 },
        dispatchEvent: () => true,
        addEventListener() {},
        removeEventListener() {},
      },
      doc: {
        hidden: false,
        dispatchEvent: () => true,
        addEventListener() {},
        removeEventListener() {},
      },
      storage: createMemoryStorage(),
      EventCtor: class MockKeyboardEvent {},
    });

    toggleHandler();
    toggleHandler();
    assert.deepEqual(announcements, ['Touch controls shown.', 'Touch controls hidden.']);
    controller.destroy();
  });
});
