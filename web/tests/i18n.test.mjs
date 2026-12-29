import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { describe, it } from 'node:test';

import {
  CHROME_LANG_SELECTOR,
  HOME_TRANSLATIONS,
  LAYOUT_TRANSLATIONS,
  LOCALE_CHANGE_EVENT,
  LOCALE_STORAGE_KEY,
  TRANSLATIONS,
  applyDocumentTranslations,
  applyHomeTranslations,
  applyLayoutTranslations,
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
    const guideDrawerSource = readFileSync(
      new URL('../src/components/GuideDrawer.astro', import.meta.url).pathname,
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
    assert.match(indexSource, /LOCALE_CHANGE_EVENT[\s\S]*?applyGuideFilters\(\)/);
    assert.match(indexSource, /LOCALE_CHANGE_EVENT[\s\S]*?syncGuidePauseIndicator\(\)/);
    assert.match(indexSource, /LOCALE_CHANGE_EVENT[\s\S]*?syncAudioUI\(\)/);

    assert.match(guideDrawerSource, /id="guide-drawer-search"[\s\S]*?data-i18n-placeholder="guide\.searchPlaceholder"/);
    assert.match(guideDrawerSource, /class="guide-item-card"[\s\S]*?data-i18n-lang-part="es"/);
    assert.match(guideDrawerSource, /class="guide-boss-card"[^>]*data-i18n-lang-part="es"/);
    assert.match(guideDrawerSource, /class="guide-cue-card"[^>]*data-i18n-lang-part="es"/);
  });
});

describe('split layout/home dictionaries and startup locale guards', () => {
  it('keeps LAYOUT_TRANSLATIONS and HOME_TRANSLATIONS disjoint and merged into TRANSLATIONS', () => {
    const layoutEsKeys = Object.keys(LAYOUT_TRANSLATIONS.es).sort();
    const layoutEnKeys = Object.keys(LAYOUT_TRANSLATIONS.en).sort();
    const homeEsKeys = Object.keys(HOME_TRANSLATIONS.es).sort();
    const homeEnKeys = Object.keys(HOME_TRANSLATIONS.en).sort();

    assert.deepEqual(layoutEnKeys, layoutEsKeys);
    assert.deepEqual(homeEnKeys, homeEsKeys);

    const layoutSet = new Set(layoutEsKeys);
    for (const homeKey of homeEsKeys) {
      assert.equal(layoutSet.has(homeKey), false, `Key "${homeKey}" must not be duplicated across layout and home`);
    }

    const mergedKeys = [...layoutEsKeys, ...homeEsKeys].sort();
    assert.deepEqual(mergedKeys, Object.keys(TRANSLATIONS.es).sort());
    assert.deepEqual(mergedKeys, Object.keys(TRANSLATIONS.en).sort());
  });

  it('keeps BaseLayout.astro importing only i18nCore and covering every layout data-i18n* key', () => {
    const baseLayoutSource = readFileSync(
      new URL('../src/layouts/BaseLayout.astro', import.meta.url).pathname,
      'utf8',
    );

    assert.match(baseLayoutSource, /from '\.\.\/utils\/i18nCore'/);
    assert.doesNotMatch(baseLayoutSource, /from '\.\.\/utils\/i18n'/);
    assert.doesNotMatch(baseLayoutSource, /from '\.\.\/utils\/i18nHome'/);

    const attrRegex = /data-i18n(?:-(?:aria|suffix))?="([^"]+)"/g;
    const layoutAttrKeys = new Set();
    let match;
    while ((match = attrRegex.exec(baseLayoutSource)) !== null) {
      layoutAttrKeys.add(match[1]);
    }
    assert.ok(layoutAttrKeys.size >= 11, 'Expected layout chrome data-i18n* attributes in BaseLayout.astro');
    for (const key of layoutAttrKeys) {
      assert.ok(key in LAYOUT_TRANSLATIONS.es, `Expected BaseLayout key "${key}" in LAYOUT_TRANSLATIONS.es`);
      assert.ok(key in LAYOUT_TRANSLATIONS.en, `Expected BaseLayout key "${key}" in LAYOUT_TRANSLATIONS.en`);
    }
  });

  it('scopes applyLayoutTranslations to chrome keys and applyHomeTranslations to home keys', () => {
    const navEl = { dataset: { i18n: 'nav.play' }, textContent: LAYOUT_TRANSLATIONS.es['nav.play'] };
    const navAriaEl = {
      dataset: { i18nAria: 'nav.aria' },
      ariaLabel: LAYOUT_TRANSLATIONS.es['nav.aria'],
      setAttribute(name, val) {
        if (name === 'aria-label') this.ariaLabel = val;
      },
    };
    const heroEl = { dataset: { i18n: 'hero.subtitle' }, textContent: HOME_TRANSLATIONS.es['hero.subtitle'] };
    const modalEl = { dataset: { i18n: 'modal.title' }, textContent: HOME_TRANSLATIONS.es['modal.title'] };

    const root = {
      querySelectorAll(selector) {
        if (selector === '[data-i18n]') return [navEl, heroEl, modalEl];
        if (selector === '[data-i18n-aria]') return [navAriaEl];
        return [];
      },
    };

    applyLayoutTranslations(root, 'en');
    assert.equal(navEl.textContent, LAYOUT_TRANSLATIONS.en['nav.play']);
    assert.equal(navAriaEl.ariaLabel, LAYOUT_TRANSLATIONS.en['nav.aria']);
    assert.equal(heroEl.textContent, HOME_TRANSLATIONS.es['hero.subtitle']);
    assert.equal(modalEl.textContent, HOME_TRANSLATIONS.es['modal.title']);

    applyHomeTranslations(root, 'en');
    assert.equal(heroEl.textContent, HOME_TRANSLATIONS.en['hero.subtitle']);
    assert.equal(modalEl.textContent, HOME_TRANSLATIONS.en['modal.title']);
    assert.equal(navEl.textContent, LAYOUT_TRANSLATIONS.en['nav.play']);
  });

  it('wires BaseLayout.astro and index.astro to skip Spanish startup sweep and ignore duplicate locale events', () => {
    const baseLayoutSource = readFileSync(
      new URL('../src/layouts/BaseLayout.astro', import.meta.url).pathname,
      'utf8',
    );
    const indexSource = readFileSync(
      new URL('../src/pages/index.astro', import.meta.url).pathname,
      'utf8',
    );

    assert.match(baseLayoutSource, /let renderedLocale:\s*Locale\s*=\s*'es'/);
    assert.match(baseLayoutSource, /if\s*\(locale === renderedLocale\)\s*\{\s*return;\s*\}/);
    assert.match(baseLayoutSource, /applyLayoutTranslations\(document,\s*locale\)/);
    assert.match(baseLayoutSource, /if\s*\(initialLocale !== renderedLocale\)\s*\{\s*applyLocale\(initialLocale,\s*false\);\s*\}/);

    assert.match(
      indexSource,
      /let currentLocale:\s*Locale\s*=\s*resolveInitialLocale\(\);\s*if\s*\(currentLocale === 'en'\)\s*\{\s*applyHomeTranslations\(document,\s*currentLocale\);\s*\}/,
    );
    assert.match(
      indexSource,
      /window\.addEventListener\(LOCALE_CHANGE_EVENT[\s\S]*?if\s*\(nextLocale === currentLocale\)\s*return;[\s\S]*?applyHomeTranslations\(document,\s*currentLocale\);/,
    );
  });

  it('skips DOM sweeps and LOCALE_CHANGE_EVENT on Spanish startup and translates cleanly on English startup without duplicating home hydration', () => {
    function runStartupSimulation({ storage, browserLang, supportedLocales = ['es', 'en'] }) {
      let queryCalls = 0;
      let ariaPressedWrites = 0;
      let localeEventCount = 0;
      let homeHydrationRuns = 0;
      let htmlLang = 'es';

      const navEl = { dataset: { i18n: 'nav.play' }, textContent: LAYOUT_TRANSLATIONS.es['nav.play'] };
      const homeEl = { dataset: { i18n: 'toolbar.controls' }, textContent: HOME_TRANSLATIONS.es['toolbar.controls'] };
      const root = {
        querySelectorAll(selector) {
          queryCalls += 1;
          if (selector === '[data-i18n]') return [navEl, homeEl];
          return [];
        },
      };

      const buttons = [
        {
          dataset: { localeBtn: 'es' },
          ariaPressed: 'true',
          setAttribute(name, val) {
            if (name === 'aria-pressed') {
              ariaPressedWrites += 1;
              this.ariaPressed = val;
            }
          },
        },
        {
          dataset: { localeBtn: 'en' },
          ariaPressed: 'false',
          setAttribute(name, val) {
            if (name === 'aria-pressed') {
              ariaPressedWrites += 1;
              this.ariaPressed = val;
            }
          },
        },
      ];

      // 1. index.astro runs first
      let currentLocale = resolveInitialLocale({ storage, browserLang });
      if (currentLocale === 'en') {
        applyHomeTranslations(root, currentLocale);
      }
      homeHydrationRuns += 1;

      const onLocaleChange = (nextLocale) => {
        if (nextLocale !== 'es' && nextLocale !== 'en') return;
        if (nextLocale === currentLocale) return;
        currentLocale = nextLocale;
        applyHomeTranslations(root, currentLocale);
        homeHydrationRuns += 1;
      };

      // 2. BaseLayout.astro runs second
      let renderedLocale = 'es';
      const applyLocale = (locale, persist = false) => {
        if (persist) {
          writeStoredLocale(locale, storage);
        }
        if (locale === renderedLocale) return;
        renderedLocale = locale;
        htmlLang = resolvePageLang(locale, supportedLocales);
        buttons.forEach((btn) => {
          btn.setAttribute('aria-pressed', btn.dataset.localeBtn === locale ? 'true' : 'false');
        });
        applyLayoutTranslations(root, locale);
        localeEventCount += 1;
        onLocaleChange(locale);
      };

      const initialLocale = resolveInitialLocale({ storage, browserLang });
      if (initialLocale !== renderedLocale) {
        applyLocale(initialLocale, false);
      }

      return {
        getState: () => ({
          htmlLang,
          navText: navEl.textContent,
          homeText: homeEl.textContent,
          esPressed: buttons[0].ariaPressed,
          enPressed: buttons[1].ariaPressed,
          queryCalls,
          ariaPressedWrites,
          localeEventCount,
          homeHydrationRuns,
          storedLocale: readStoredLocale(storage),
        }),
        clickLocale: (locale) => applyLocale(locale, true),
      };
    }

    // Default Spanish startup: zero DOM sweeps, zero aria-pressed writes, zero events, single hydration
    const esStorage = createMemoryStorage();
    const esSim = runStartupSimulation({ storage: esStorage, browserLang: 'es-ES' });
    assert.deepEqual(esSim.getState(), {
      htmlLang: 'es',
      navText: LAYOUT_TRANSLATIONS.es['nav.play'],
      homeText: HOME_TRANSLATIONS.es['toolbar.controls'],
      esPressed: 'true',
      enPressed: 'false',
      queryCalls: 0,
      ariaPressedWrites: 0,
      localeEventCount: 0,
      homeHydrationRuns: 1,
      storedLocale: null,
    });

    // Clicking EN translates both layout and home and persists to storage
    esSim.clickLocale('en');
    assert.equal(esSim.getState().htmlLang, 'en');
    assert.equal(esSim.getState().navText, LAYOUT_TRANSLATIONS.en['nav.play']);
    assert.equal(esSim.getState().homeText, HOME_TRANSLATIONS.en['toolbar.controls']);
    assert.equal(esSim.getState().esPressed, 'false');
    assert.equal(esSim.getState().enPressed, 'true');
    assert.equal(esSim.getState().storedLocale, 'en');
    assert.equal(esSim.getState().homeHydrationRuns, 2);

    // English startup: translates both layout and home, single home hydration (no duplicate on startup event)
    const enStorage = createMemoryStorage();
    const enSim = runStartupSimulation({ storage: enStorage, browserLang: 'en-US' });
    assert.equal(enSim.getState().htmlLang, 'en');
    assert.equal(enSim.getState().navText, LAYOUT_TRANSLATIONS.en['nav.play']);
    assert.equal(enSim.getState().homeText, HOME_TRANSLATIONS.en['toolbar.controls']);
    assert.equal(enSim.getState().esPressed, 'false');
    assert.equal(enSim.getState().enPressed, 'true');
    assert.equal(enSim.getState().localeEventCount, 1);
    assert.equal(enSim.getState().homeHydrationRuns, 1);

    // Switching back to ES updates both layout and home and persists
    enSim.clickLocale('es');
    assert.equal(enSim.getState().htmlLang, 'es');
    assert.equal(enSim.getState().navText, LAYOUT_TRANSLATIONS.es['nav.play']);
    assert.equal(enSim.getState().homeText, HOME_TRANSLATIONS.es['toolbar.controls']);
    assert.equal(enSim.getState().esPressed, 'true');
    assert.equal(enSim.getState().enPressed, 'false');
    assert.equal(enSim.getState().storedLocale, 'es');
    assert.equal(enSim.getState().homeHydrationRuns, 2);
    assert.equal(LOCALE_CHANGE_EVENT, 'tradams:localechange');
  });
});
