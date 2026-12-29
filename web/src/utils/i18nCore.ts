import {
  getLocalStorage,
  readStorageItem,
  writeStorageItem,
  type StorageLike,
} from './storage.ts';

export type { StorageLike };

export type Locale = 'es' | 'en';

export const LOCALE_STORAGE_KEY = 'tradams.locale.v1';
export const LOCALE_CHANGE_EVENT = 'tradams:localechange';
export const CHROME_LANG_SELECTOR = '.skip-link, .site-header, .site-footer';

const ES_LAYOUT_TRANSLATIONS = {
  // Layout & Navigation
  'skip.main': 'Saltar al contenido principal',
  'nav.aria': 'Navegación principal',
  'nav.play': 'Jugar CPC 6128',
  'nav.guide': 'Guía',
  'nav.releases': 'Evolutivo & Devlog',
  'nav.testing': 'Testing & Benchmarks',
  'nav.engineering': 'Ingeniería Z80',
  'nav.githubReleases': 'Lanzamientos en GitHub',
  'nav.langSwitcher': 'Selector de idioma',
  'footer.tagline': 'TradAms · Roguelike Z80 para Amstrad CPC 6128',
  'footer.repo': 'Repositorio GitHub',
  'footer.docs': 'Documentación Académica',
} as const;

export type LayoutTranslationKey = keyof typeof ES_LAYOUT_TRANSLATIONS;

const EN_LAYOUT_TRANSLATIONS: Record<LayoutTranslationKey, string> = {
  // Layout & Navigation
  'skip.main': 'Skip to main content',
  'nav.aria': 'Main navigation',
  'nav.play': 'Play CPC 6128',
  'nav.guide': 'Guide',
  'nav.releases': 'Changelog & Devlog',
  'nav.testing': 'Testing & Benchmarks',
  'nav.engineering': 'Z80 Engineering',
  'nav.githubReleases': 'GitHub Releases',
  'nav.langSwitcher': 'Language switcher',
  'footer.tagline': 'TradAms · Z80 Roguelike for Amstrad CPC 6128',
  'footer.repo': 'GitHub Repository',
  'footer.docs': 'Academic Documentation',
};

export type TranslationDictionary<K extends string = string> = Readonly<
  Record<Locale, Readonly<Record<K, string>>>
>;

export const LAYOUT_TRANSLATIONS: TranslationDictionary<LayoutTranslationKey> = {
  es: ES_LAYOUT_TRANSLATIONS,
  en: EN_LAYOUT_TRANSLATIONS,
};

export function normalizeLocale(raw: string | null | undefined): Locale | null {
  if (typeof raw !== 'string') return null;
  const cleaned = raw.trim().toLowerCase();
  if (cleaned === 'es' || cleaned === 'en') {
    return cleaned;
  }
  return null;
}

export function detectBrowserLocale(browserLang?: string | null): Locale {
  if (typeof browserLang === 'string') {
    const cleaned = browserLang.trim().toLowerCase();
    if (cleaned === 'es' || cleaned.startsWith('es-') || cleaned.startsWith('es_')) {
      return 'es';
    }
  }
  return 'en';
}

export function readStoredLocale(storage?: StorageLike | null): Locale | null {
  const target = storage === undefined ? getLocalStorage() : storage;
  return normalizeLocale(readStorageItem(LOCALE_STORAGE_KEY, target));
}

export function writeStoredLocale(locale: Locale, storage?: StorageLike | null): void {
  const target = storage === undefined ? getLocalStorage() : storage;
  writeStorageItem(LOCALE_STORAGE_KEY, locale, target);
}

export function resolveInitialLocale(options: {
  storage?: StorageLike | null;
  browserLang?: string | null;
} = {}): Locale {
  const stored = readStoredLocale(options.storage);
  if (stored) return stored;

  const browserLang =
    options.browserLang !== undefined
      ? options.browserLang
      : typeof navigator !== 'undefined'
        ? navigator.language
        : '';
  return detectBrowserLocale(browserLang);
}

export function parseSupportedLocales(raw: string | null | undefined): Locale[] {
  if (typeof raw !== 'string' || !raw.trim()) {
    return ['es'];
  }
  const seen = new Set<Locale>();
  for (const token of raw.split(',')) {
    const normalized = normalizeLocale(token);
    if (normalized) {
      seen.add(normalized);
    }
  }
  return seen.size > 0 ? Array.from(seen) : ['es'];
}

export function resolvePageLang(
  requestedLocale: Locale,
  supportedLocales: readonly Locale[],
): Locale {
  if (supportedLocales.includes(requestedLocale)) {
    return requestedLocale;
  }
  return supportedLocales[0] ?? 'es';
}

export function syncChromeLangAttributes(
  root: ParentNode,
  chromeLocale: Locale,
  pageLang: Locale,
): void {
  const needsOverride = chromeLocale !== pageLang;
  root.querySelectorAll<HTMLElement>(CHROME_LANG_SELECTOR).forEach((el) => {
    if (needsOverride) {
      el.setAttribute('lang', chromeLocale);
    } else {
      el.removeAttribute('lang');
    }
  });
}

export function syncLangPartAttributes(root: ParentNode, pageLang: Locale): void {
  root.querySelectorAll<HTMLElement>('[data-i18n-lang-part]').forEach((el) => {
    const rawPart = el.dataset.i18nLangPart?.trim().toLowerCase();
    if (!rawPart) return;
    if (rawPart === 'page') {
      if (pageLang !== 'es') {
        el.setAttribute('lang', pageLang);
      } else {
        el.removeAttribute('lang');
      }
      return;
    }
    const partLang = normalizeLocale(rawPart);
    if (!partLang) return;
    if (partLang !== pageLang) {
      el.setAttribute('lang', partLang);
    } else {
      el.removeAttribute('lang');
    }
  });
}

export function translateFromDictionary<K extends string>(
  dictionary: TranslationDictionary<K>,
  key: K,
  locale: Locale,
  params?: Record<string, string | number>,
): string {
  const dict = dictionary[locale] ?? dictionary.es;
  let value = dict[key] ?? dictionary.es[key] ?? key;
  if (params) {
    for (const [paramKey, paramValue] of Object.entries(params)) {
      value = value.replaceAll(`{${paramKey}}`, String(paramValue));
    }
  }
  return value;
}

export function applyTranslations<K extends string>(
  root: ParentNode,
  locale: Locale,
  dictionary: TranslationDictionary<K>,
): void {
  root.querySelectorAll<HTMLElement>('[data-i18n]').forEach((el) => {
    const key = el.dataset.i18n as K | undefined;
    if (!key || !(key in dictionary.es)) return;
    const params =
      el.dataset.i18nCount !== undefined ? { count: el.dataset.i18nCount } : undefined;
    el.textContent = translateFromDictionary(dictionary, key, locale, params);
  });

  root.querySelectorAll<HTMLElement>('[data-i18n-aria]').forEach((el) => {
    const key = el.dataset.i18nAria as K | undefined;
    if (!key || !(key in dictionary.es)) return;
    el.setAttribute('aria-label', translateFromDictionary(dictionary, key, locale));
  });

  root.querySelectorAll<HTMLInputElement | HTMLTextAreaElement>('[data-i18n-placeholder]').forEach((el) => {
    const key = el.dataset.i18nPlaceholder as K | undefined;
    if (!key || !(key in dictionary.es)) return;
    el.setAttribute('placeholder', translateFromDictionary(dictionary, key, locale));
  });

  root.querySelectorAll<HTMLElement>('[data-i18n-title]').forEach((el) => {
    const key = el.dataset.i18nTitle as K | undefined;
    if (!key || !(key in dictionary.es)) return;
    const params =
      el.dataset.i18nFlag !== undefined ? { flag: el.dataset.i18nFlag } : undefined;
    el.setAttribute('title', translateFromDictionary(dictionary, key, locale, params));
  });

  root.querySelectorAll<HTMLElement>('[data-i18n-suffix]').forEach((el) => {
    const key = el.dataset.i18nSuffix as K | undefined;
    if (!key || !(key in dictionary.es)) return;
    const translated = translateFromDictionary(dictionary, key, locale);
    const lastNode = el.lastChild;
    if (lastNode && lastNode.nodeType === 3) {
      lastNode.textContent = translated;
    } else {
      el.appendChild(document.createTextNode(translated));
    }
  });
}

export function applyLayoutTranslations(root: ParentNode, locale: Locale): void {
  applyTranslations(root, locale, LAYOUT_TRANSLATIONS);
}
