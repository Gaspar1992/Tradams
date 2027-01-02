import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { describe, it } from 'node:test';

import {
  CORE_EN_TRANSLATIONS,
  CORE_ES_TRANSLATIONS,
  CORE_TRANSLATIONS,
  applyChromeTranslations,
  tCore,
} from '../src/utils/i18nCore.ts';
import {
  PLAY_EN_TRANSLATIONS,
  PLAY_ES_TRANSLATIONS,
} from '../src/utils/i18nPlay.ts';
import {
  CHROME_LANG_SELECTOR,
  LOCALE_STORAGE_KEY,
  TRANSLATIONS,
  applyDocumentTranslations,
  detectBrowserLocale,
  normalizeLocale,
  parseSupportedLocales,
  readStoredLocale,
  resolveInitialLocale,
  resolvePageLang,
  syncChromeLangAttributes,
  syncLangPartAttributes,
  t,
  writeStoredLocale,
} from '../src/utils/i18n.ts';
import { ACTIONS, getActionLabel } from '../src/utils/controlsConfig.ts';
import { bindGuideFilterController } from '../src/utils/guideDrawer.ts';
import { createVirtualGamepadController } from '../src/utils/virtualGamepad.ts';
import {
  createMemoryStorage,
  createThrowingStorage,
} from './helpers/mockStorage.mjs';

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

  it('keeps the dynamically referenced action.* translation keys defined in both locales', () => {
    const coreActionIds = ['up', 'down', 'left', 'right', 'shoot', 'mine', 'dash', 'pause'];
    for (const actionId of coreActionIds) {
      const key = `action.${actionId}`;
      assert.ok(key in TRANSLATIONS.es, `Expected Spanish translation for ${key}`);
      assert.ok(key in TRANSLATIONS.en, `Expected English translation for ${key}`);
      assert.equal(TRANSLATIONS.es[key], getActionLabel(actionId, 'es'));
      assert.equal(TRANSLATIONS.en[key], getActionLabel(actionId, 'en'));
    }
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

  it('provides Spanish and English translations for nav.guide, virtual gamepad, and audio controls', () => {
    assert.equal(t('nav.guide', 'es'), 'Guía');
    assert.equal(t('nav.guide', 'en'), 'Guide');

    assert.equal(t('vpad.slidingDpadAria', 'es'), 'Cruceta direccional deslizante de 8 direcciones WASD');
    assert.equal(t('vpad.slidingDpadAria', 'en'), '8-way sliding WASD directional pad');
    assert.equal(t('vpad.audioSub', 'es'), 'Audio');
    assert.equal(t('vpad.audioSub', 'en'), 'Audio');
    assert.equal(t('vpad.mineDesc', 'en'), 'Place mine');
    assert.equal(t('vpad.dashDesc', 'en'), 'Defensive dash');
    assert.equal(t('vpad.pauseDesc', 'en'), 'Pause and minimap');
    assert.equal(t('vpad.codeDesc', 'en'), 'Enter code in menu');
    assert.equal(t('vpad.audioDesc', 'en'), 'Mute audio');

    assert.equal(t('audio.groupAria', 'en'), 'Audio controls');
    assert.equal(t('audio.muteAction', 'en'), 'Mute');
    assert.equal(t('audio.unmuteAction', 'en'), 'Unmute');
    assert.equal(t('audio.volumeAria', 'en'), 'Audio volume');
    assert.equal(t('audio.mutedValueText', 'es'), 'Silenciado (0%)');
    assert.equal(t('audio.mutedValueText', 'en'), 'Muted (0%)');
    assert.match(t('audio.fallbackTitle', 'en'), /Mute button/);
  });

  it('resolves emu.readyAnnounce and newly localized toolbar, offline, screenshot, D-pad, and guide keys', () => {
    assert.notEqual(t('emu.readyAnnounce', 'es'), 'emu.readyAnnounce');
    assert.notEqual(t('emu.readyAnnounce', 'en'), 'emu.readyAnnounce');
    assert.match(t('emu.readyAnnounce', 'es'), /Amstrad CPC 6128/);
    assert.match(t('emu.readyAnnounce', 'en'), /Amstrad CPC 6128/);

    assert.equal(t('toolbar.fullscreenExit', 'es'), 'Salir de Pantalla Completa');
    assert.equal(t('toolbar.fullscreenExit', 'en'), 'Exit Fullscreen');
    assert.equal(t('toolbar.crtMode', 'en'), 'CRT Mode');
    assert.equal(t('toolbar.pixelCrispMode', 'en'), 'Crisp Pixel Mode');
    assert.equal(t('toolbar.screenshot', 'en'), 'Take Screenshot (F12)');
    assert.equal(t('toolbar.guide', 'en'), 'Item Guide');
    assert.equal(t('offline.ready', 'en'), 'Ready offline');
    assert.equal(t('offline.mode', 'en'), 'Offline mode');
    assert.equal(t('vpad.dirUpAria', 'en'), 'Up (W)');
    assert.equal(t('vpad.dirDownAria', 'en'), 'Down (S)');
    assert.equal(t('vpad.dirLeftAria', 'en'), 'Left (A)');
    assert.equal(t('vpad.dirRightAria', 'en'), 'Right (D)');
    assert.equal(t('guide.resultsStatus', 'en', { visible: 12, total: 40 }), 'Showing 12 of 40 items');
    assert.equal(
      t('screenshot.savedClipboard', 'en', { filename: 'tradams.png' }),
      'Screenshot saved: tradams.png · Copied to clipboard',
    );

    assert.equal(t('modal.captureKeyPrompt', 'es'), 'Pulsa tecla...');
    assert.equal(t('modal.captureKeyPrompt', 'en'), 'Press key...');
    assert.equal(t('modal.captureButtonPrompt', 'es'), 'Pulsa botón...');
    assert.equal(t('modal.captureButtonPrompt', 'en'), 'Press button...');
    assert.equal(t('modal.keycapChangeKey', 'es', { action: 'Disparar' }), 'Cambiar tecla para Disparar');
    assert.equal(t('modal.keycapChangeKey', 'en', { action: 'Shoot' }), 'Change key for Shoot');
    assert.equal(t('modal.keycapWaitingKey', 'en', { action: 'Shoot' }), 'Waiting for key for Shoot');
    assert.equal(t('modal.keycapChangeButton', 'en', { action: 'Shoot' }), 'Change gamepad button for Shoot');
    assert.equal(t('modal.keycapWaitingButton', 'en', { action: 'Shoot' }), 'Waiting for gamepad button for Shoot');
    assert.equal(t('modal.cancelKeyCaptureAnnounce', 'en', { action: 'Shoot' }), 'Key capture cancelled for Shoot.');
    assert.equal(t('modal.cancelButtonCaptureAnnounce', 'en', { action: 'Shoot' }), 'Gamepad button capture cancelled for Shoot.');
    assert.equal(t('modal.cancelKeyAssignment', 'en', { action: 'Shoot' }), 'Key assignment for Shoot cancelled.');
    assert.equal(t('modal.unbindableKey', 'en'), 'That key cannot be assigned. Press another key or Esc to cancel.');
    assert.equal(t('emu.launchLabel', 'es'), 'Iniciar emulador Amstrad CPC 6128');
    assert.equal(t('emu.launchLabel', 'en'), 'Launch Amstrad CPC 6128 emulator');
  });

  it('syncs data-i18n-placeholder, data-i18n-title, and data-i18n-lang-part via applyDocumentTranslations and syncLangPartAttributes', () => {
    const createAttrEl = (dataset = {}) => {
      const attrs = new Map();
      return {
        dataset,
        textContent: '',
        setAttribute(name, value) {
          attrs.set(name, String(value));
        },
        removeAttribute(name) {
          attrs.delete(name);
        },
        getAttribute(name) {
          return attrs.has(name) ? attrs.get(name) : null;
        },
      };
    };

    const searchInput = createAttrEl({ i18nPlaceholder: 'guide.searchPlaceholder' });
    const flagPill = createAttrEl({ i18nTitle: 'guide.hudFlagTitle', i18nFlag: 'P' });
    const itemCard = createAttrEl({ i18nLangPart: 'es' });
    const bossTerm = createAttrEl({ i18n: 'guide.bossPattern', i18nLangPart: 'page' });

    const root = {
      querySelectorAll(selector) {
        if (selector === '[data-i18n]') return [bossTerm];
        if (selector === '[data-i18n-placeholder]') return [searchInput];
        if (selector === '[data-i18n-title]') return [flagPill];
        if (selector === '[data-i18n-lang-part]') return [itemCard, bossTerm];
        return [];
      },
    };

    applyDocumentTranslations(root, 'en');
    assert.equal(searchInput.getAttribute('placeholder'), 'Search item, relic, or effect...');
    assert.equal(flagPill.getAttribute('title'), 'HUD indicator P');
    assert.equal(bossTerm.textContent, 'Pattern');
    assert.equal(itemCard.getAttribute('lang'), 'es');
    assert.equal(bossTerm.getAttribute('lang'), 'en');

    applyDocumentTranslations(root, 'es');
    assert.equal(searchInput.getAttribute('placeholder'), 'Buscar objeto, reliquia o efecto...');
    assert.equal(flagPill.getAttribute('title'), 'Indicador HUD P');
    assert.equal(bossTerm.textContent, 'Patrón');
    assert.equal(itemCard.getAttribute('lang'), null);
    assert.equal(bossTerm.getAttribute('lang'), null);

    // Spanish-only route in EN chrome mode keeps pageLang='es' -> no redundant lang="es"
    syncLangPartAttributes(root, 'es');
    assert.equal(itemCard.getAttribute('lang'), null);
    assert.equal(bossTerm.getAttribute('lang'), null);
  });
});

describe('page-level html lang scoping and shared chrome lang overrides', () => {
  function createMockChromeRoot() {
    const createEl = () => {
      const attrs = new Map();
      return {
        attrs,
        setAttribute(name, value) {
          attrs.set(name, String(value));
        },
        removeAttribute(name) {
          attrs.delete(name);
        },
        getAttribute(name) {
          return attrs.has(name) ? attrs.get(name) : null;
        },
      };
    };

    const skipLink = createEl();
    const header = createEl();
    const footer = createEl();
    const elements = [skipLink, header, footer];
    const queriedSelectors = [];

    return {
      skipLink,
      header,
      footer,
      queriedSelectors,
      root: {
        querySelectorAll(selector) {
          queriedSelectors.push(selector);
          return selector === CHROME_LANG_SELECTOR ? elements : [];
        },
      },
    };
  }

  it('parses data-i18n-supported values with deduplication and Spanish fallback', () => {
    assert.deepEqual(parseSupportedLocales('es,en'), ['es', 'en']);
    assert.deepEqual(parseSupportedLocales(' es , EN , es , fr '), ['es', 'en']);
    assert.deepEqual(parseSupportedLocales('es'), ['es']);
    assert.deepEqual(parseSupportedLocales(''), ['es']);
    assert.deepEqual(parseSupportedLocales('fr,de'), ['es']);
    assert.deepEqual(parseSupportedLocales(null), ['es']);
    assert.deepEqual(parseSupportedLocales(undefined), ['es']);
  });

  it('keeps page lang as es on Spanish-only routes and switches on bilingual routes', () => {
    assert.equal(resolvePageLang('en', ['es']), 'es');
    assert.equal(resolvePageLang('es', ['es']), 'es');
    assert.equal(resolvePageLang('en', ['es', 'en']), 'en');
    assert.equal(resolvePageLang('es', ['es', 'en']), 'es');
    assert.equal(resolvePageLang('en', []), 'es');
  });

  it('applies lang override on chrome landmarks only when chrome locale differs from page lang', () => {
    const mock = createMockChromeRoot();

    // Spanish-only sub-page in EN mode: <html lang="es">, chrome gets lang="en"
    syncChromeLangAttributes(mock.root, 'en', 'es');
    assert.equal(mock.queriedSelectors[0], '.skip-link, .site-header, .site-footer');
    assert.equal(mock.skipLink.getAttribute('lang'), 'en');
    assert.equal(mock.header.getAttribute('lang'), 'en');
    assert.equal(mock.footer.getAttribute('lang'), 'en');

    // Switching back to ES mode removes overrides
    syncChromeLangAttributes(mock.root, 'es', 'es');
    assert.equal(mock.skipLink.getAttribute('lang'), null);
    assert.equal(mock.header.getAttribute('lang'), null);
    assert.equal(mock.footer.getAttribute('lang'), null);

    // Bilingual home page in EN mode: <html lang="en">, chrome matches page lang so no override
    syncChromeLangAttributes(mock.root, 'en', 'en');
    assert.equal(mock.skipLink.getAttribute('lang'), null);
    assert.equal(mock.header.getAttribute('lang'), null);
    assert.equal(mock.footer.getAttribute('lang'), null);
  });

  it('wires BaseLayout.astro and index.astro for scoped html lang and complete home i18n', () => {
    const baseLayoutSource = readFileSync(
      new URL('../src/layouts/BaseLayout.astro', import.meta.url).pathname,
      'utf8',
    );
    const indexSource = readFileSync(
      new URL('../src/pages/index.astro', import.meta.url).pathname,
      'utf8',
    );
    const guideDrawerClientSource = readFileSync(
      new URL('../src/utils/guideDrawerClient.ts', import.meta.url).pathname,
      'utf8',
    );

    assert.match(baseLayoutSource, /supportedLocales\?:\s*readonly Locale\[\]/);
    assert.match(baseLayoutSource, /supportedLocales\s*=\s*\['es'\]/);
    assert.match(baseLayoutSource, /<html lang="es" data-i18n-supported=\{supportedLocales\.join\(','\)\}>/);
    assert.match(baseLayoutSource, /data-i18n="nav\.guide">Guía<\/a>/);
    assert.match(baseLayoutSource, /resolvePageLang\(locale,\s*supportedLocales\)/);
    assert.match(baseLayoutSource, /syncChromeLangAttributes\(document,\s*locale,\s*pageLang\)/);
    assert.match(baseLayoutSource, /syncLangPartAttributes\(document,\s*pageLang\)/);

    assert.match(indexSource, /supportedLocales=\{\['es',\s*'en'\]\}/);
    assert.match(indexSource, /id="virtual-gamepad"[\s\S]*?data-i18n-aria="vpad\.sectionAria"/);
    assert.match(indexSource, /data-virtual-dpad[\s\S]*?data-i18n-aria="vpad\.slidingDpadAria"/);
    assert.match(indexSource, /class="action-pad"[\s\S]*?data-i18n-aria="vpad\.actionsAria"/);
    assert.match(indexSource, /id="vgp-desc-m" class="sr-only" data-i18n="vpad\.audioDesc"/);
    assert.match(indexSource, /class="audio-control-group"[\s\S]*?data-i18n-aria="audio\.groupAria"/);
    assert.match(indexSource, /id="volume-slider"[\s\S]*?data-i18n-aria="audio\.volumeAria"/);
    assert.match(indexSource, /function syncFullscreenState[\s\S]*?tr\(nextKey\)/);
    assert.match(indexSource, /function syncCrtUi[\s\S]*?tr\(nextKey\)/);
    assert.match(indexSource, /LOCALE_CHANGE_EVENT[\s\S]*?syncFullscreenState\(\)/);
    assert.match(indexSource, /LOCALE_CHANGE_EVENT[\s\S]*?syncCrtUi\(displayConfig\.crtEnabled\)/);
    assert.match(indexSource, /LOCALE_CHANGE_EVENT[\s\S]*?syncOfflineIndicator\(\)/);
    assert.match(indexSource, /LOCALE_CHANGE_EVENT[\s\S]*?mountedGuideDrawer\?\.applyFilters\(\)/);
    assert.match(indexSource, /LOCALE_CHANGE_EVENT[\s\S]*?syncGuidePauseIndicator\(\)/);
    assert.match(indexSource, /LOCALE_CHANGE_EVENT[\s\S]*?syncAudioUI\(\)/);

    assert.match(
      guideDrawerClientSource,
      /const filterController = bindGuideFilterController\(\{[\s\S]*?formatStatus:\s*\(visible,\s*total\)\s*=>\s*t\('guide\.resultsStatus',\s*getLocale\(\),\s*\{\s*visible,\s*total\s*\}\)/,
    );
    assert.match(guideDrawerClientSource, /searchInput\.id = 'guide-drawer-search'[\s\S]*?searchInput\.dataset\.i18nPlaceholder = 'guide\.searchPlaceholder'/);
    assert.match(guideDrawerClientSource, /article\.className = 'guide-item-card'[\s\S]*?article\.dataset\.i18nLangPart = 'es'/);
    assert.match(guideDrawerClientSource, /bossCard\.className = 'guide-boss-card'[\s\S]*?bossCard\.dataset\.i18nLangPart = 'es'/);
    assert.match(guideDrawerClientSource, /cueCard\.className = 'guide-cue-card'[\s\S]*?cueCard\.dataset\.i18nLangPart = 'es'/);
  });

  it('localizes guide filter status text across an ES to EN locale switch without throwing', () => {
    let activeLocale = 'es';
    const statusEl = { textContent: 'Mostrando 2 de 2 objetos' };
    const cards = [
      { dataset: { category: 'Base', search: 'botiquín #1' }, hidden: false },
      { dataset: { category: 'Reliquia de Jefe', search: 'cañón railgun #28' }, hidden: false },
    ];

    const guideFilterController = bindGuideFilterController({
      searchInput: null,
      filterChips: [],
      itemCards: cards,
      statusEl,
      emptyStateEl: null,
      resetBtn: null,
      chipDatasetKey: 'guideFilter',
      formatStatus: (visible, total) => t('guide.resultsStatus', activeLocale, { visible, total }),
    });

    assert.equal(guideFilterController.applyFilters(), 2);
    assert.equal(statusEl.textContent, 'Mostrando 2 de 2 objetos');

    activeLocale = 'en';
    assert.doesNotThrow(() => {
      guideFilterController.applyFilters();
    });
    assert.equal(statusEl.textContent, 'Showing 2 of 2 items');

    guideFilterController.setCategory('Reliquia de Jefe');
    assert.equal(statusEl.textContent, 'Showing 1 of 2 items');
  });

  it('splits 12 layout chrome keys into i18nCore and 295 play-page keys into i18nPlay with zero overlap', () => {
    const coreEsKeys = Object.keys(CORE_ES_TRANSLATIONS).sort();
    const coreEnKeys = Object.keys(CORE_EN_TRANSLATIONS).sort();
    const playEsKeys = Object.keys(PLAY_ES_TRANSLATIONS).sort();
    const playEnKeys = Object.keys(PLAY_EN_TRANSLATIONS).sort();

    assert.deepEqual(coreEnKeys, coreEsKeys);
    assert.deepEqual(playEnKeys, playEsKeys);
    assert.equal(coreEsKeys.length, 12);
    assert.equal(playEsKeys.length, 295);

    const coreSet = new Set(coreEsKeys);
    for (const key of playEsKeys) {
      assert.ok(!coreSet.has(key), `Unexpected overlapping key "${key}" between i18nCore and i18nPlay`);
    }

    assert.equal(Object.keys(TRANSLATIONS.es).length, 307);
    assert.equal(Object.keys(TRANSLATIONS.en).length, 307);
    assert.equal(tCore('nav.play', 'es'), 'Jugar CPC 6128');
    assert.equal(tCore('nav.play', 'en'), 'Play CPC 6128');
    assert.deepEqual(Object.keys(CORE_TRANSLATIONS.es).sort(), coreEsKeys);
    assert.deepEqual(Object.keys(CORE_TRANSLATIONS.en).sort(), coreEnKeys);

    assert.equal(
      t('modal.loadErrorAnnounce', 'es'),
      'No se pudo cargar la configuración de controles. Inténtalo de nuevo.',
    );
    assert.equal(
      t('modal.loadErrorAnnounce', 'en'),
      'Could not load controls configuration. Please try again.',
    );
    assert.equal(t('modal.loadCancelledAnnounce', 'es'), 'Carga de la configuración de controles cancelada.');
    assert.equal(t('modal.loadCancelledAnnounce', 'en'), 'Controls configuration loading cancelled.');
    assert.equal(
      t('vpad.loadErrorAnnounce', 'es'),
      'No se pudieron cargar los controles táctiles. Inténtalo de nuevo.',
    );
    assert.equal(
      t('vpad.loadErrorAnnounce', 'en'),
      'Could not load touch controls. Please try again.',
    );
    assert.equal(t('vpad.loadCancelledAnnounce', 'es'), 'Carga de los controles táctiles cancelada.');
    assert.equal(t('vpad.loadCancelledAnnounce', 'en'), 'Touch controls loading cancelled.');

    // Runtime boot, audio, fullscreen exit, and guide items list keys
    assert.equal(t('boot.disk', 'es'), 'Cargando disco TradAms.dsk...');
    assert.equal(t('boot.disk', 'en'), 'Loading TradAms.dsk disk...');
    assert.equal(t('audio.unmutedVolumeAnnounce', 'es', { pct: 75 }), 'Audio activado al 75%.');
    assert.equal(t('audio.unmutedVolumeAnnounce', 'en', { pct: 75 }), 'Audio unmuted at 75%.');
    assert.equal(t('audio.mutedZeroAnnounce', 'es'), 'Audio silenciado (0%).');
    assert.equal(t('audio.mutedZeroAnnounce', 'en'), 'Audio muted (0%).');
    assert.equal(t('audio.volumeSetAnnounce', 'es', { pct: 40 }), 'Volumen ajustado al 40%.');
    assert.equal(t('audio.volumeSetAnnounce', 'en', { pct: 40 }), 'Volume set to 40%.');
    assert.equal(t('guide.itemsListAria', 'es'), 'Lista de objetos y reliquias');
    assert.equal(t('guide.itemsListAria', 'en'), 'Items and relics list');
    assert.equal(
      t('emu.fullscreenExitUnsupported', 'es'),
      'Tu navegador no permite salir de pantalla completa desde este botón.',
    );
    assert.equal(
      t('emu.fullscreenExitUnsupported', 'en'),
      'Your browser does not allow exiting fullscreen from this button.',
    );
    assert.equal(
      t('emu.fullscreenExitError', 'es'),
      'No se pudo salir del modo de pantalla completa en este navegador.',
    );
    assert.equal(
      t('emu.fullscreenExitError', 'en'),
      'Could not exit fullscreen mode in this browser.',
    );
  });

  it('translates only chrome keys in applyChromeTranslations and leaves play-page keys untouched', () => {
    const createEl = (dataset = {}, textContent = '') => {
      const attrs = new Map();
      return {
        dataset,
        textContent,
        setAttribute(name, value) {
          attrs.set(name, String(value));
        },
        removeAttribute(name) {
          attrs.delete(name);
        },
        getAttribute(name) {
          return attrs.has(name) ? attrs.get(name) : null;
        },
      };
    };

    const navPlay = createEl({ i18n: 'nav.play' }, 'Jugar CPC 6128');
    const heroSubtitle = createEl({ i18n: 'hero.subtitle' }, 'Original ES hero');
    const navLandmark = createEl({ i18nAria: 'nav.aria' });
    const stageScreen = createEl({ i18nAria: 'stage.screenAria' });

    const root = {
      querySelectorAll(selector) {
        if (selector === '[data-i18n]') return [navPlay, heroSubtitle];
        if (selector === '[data-i18n-aria]') return [navLandmark, stageScreen];
        return [];
      },
    };

    applyChromeTranslations(root, 'en', 'es');
    assert.equal(navPlay.textContent, 'Play CPC 6128');
    assert.equal(heroSubtitle.textContent, 'Original ES hero');
    assert.equal(navLandmark.getAttribute('aria-label'), 'Main navigation');
    assert.equal(stageScreen.getAttribute('aria-label'), null);
  });

  it('wires BaseLayout.astro to i18nCore with skipped initial Spanish sweep and index.astro to full applyDocumentTranslations', () => {
    const baseLayoutSource = readFileSync(
      new URL('../src/layouts/BaseLayout.astro', import.meta.url).pathname,
      'utf8',
    );
    const indexSource = readFileSync(
      new URL('../src/pages/index.astro', import.meta.url).pathname,
      'utf8',
    );

    assert.match(baseLayoutSource, /from '\.\.\/utils\/i18nCore'/);
    assert.doesNotMatch(baseLayoutSource, /from '\.\.\/utils\/i18n'/);
    assert.match(baseLayoutSource, /applyChromeTranslations\(document,\s*locale,\s*pageLang\)/);
    assert.match(baseLayoutSource, /if\s*\(initialLocale === 'es'\)/);

    assert.match(indexSource, /LOCALE_CHANGE_EVENT[\s\S]*?applyDocumentTranslations\(document,\s*currentLocale,\s*currentLocale\)/);
    assert.match(indexSource, /if\s*\(currentLocale === 'en'\)\s*\{\s*applyDocumentTranslations\(document,\s*currentLocale,\s*currentLocale\);/);
  });

  it('localizes boot disk milestone, audio mute/volume announcements, and fullscreen exit errors in index.astro', () => {
    const indexSource = readFileSync(
      new URL('../src/pages/index.astro', import.meta.url).pathname,
      'utf8',
    );

    assert.match(
      indexSource,
      /if\s*\(stage === 'disk'\)\s*\{\s*activeBootPhaseKey = 'boot\.disk';\s*updateBootProgress\(25,\s*tr\('boot\.disk'\)\);\s*\}/,
      'Expected disk milestone to set activeBootPhaseKey and localize via tr("boot.disk")',
    );
    assert.match(
      indexSource,
      /btnMute\?\.addEventListener\('click',[\s\S]*?next\.muted\s*\?\s*tr\('emu\.mutedAnnounce'\)\s*:\s*tr\('audio\.unmutedVolumeAnnounce',\s*\{\s*pct:\s*getDisplayVolume\(next\)\s*\}\)/,
      'Expected btnMute click handler to localize mute/unmute announcements',
    );
    assert.match(
      indexSource,
      /volumeSlider\?\.addEventListener\('change',[\s\S]*?audioConfig\.muted\s*\?\s*tr\('audio\.mutedZeroAnnounce'\)\s*:\s*tr\('audio\.volumeSetAnnounce',\s*\{\s*pct\s*\}\)/,
      'Expected volumeSlider change handler to localize muted/volume announcements',
    );
    assert.match(
      indexSource,
      /async function exitStageFullscreen\(\)[\s\S]*?announce\(tr\('emu\.fullscreenExitUnsupported'\)\)[\s\S]*?announce\(tr\('emu\.fullscreenExitError'\)\)/,
      'Expected exitStageFullscreen() to localize unsupported and error announcements',
    );

    assert.doesNotMatch(indexSource, /updateBootProgress\(25,\s*'Cargando disco TradAms\.dsk\.\.\.'\)/);
    assert.doesNotMatch(indexSource, /Audio activado al \$\{/);
    assert.doesNotMatch(indexSource, /Volumen ajustado al \$\{/);
    assert.doesNotMatch(indexSource, /Audio silenciado \(0%\)\./);
    assert.doesNotMatch(indexSource, /Tu navegador no permite salir de pantalla completa desde este botón\./);
    assert.doesNotMatch(indexSource, /No se pudo salir del modo de pantalla completa en este navegador\./);
  });
});
