import {
  CORE_EN_TRANSLATIONS,
  CORE_ES_TRANSLATIONS,
  interpolateTranslation,
  syncLangPartAttributes,
  type Locale,
} from './i18nCore.ts';
import { PLAY_EN_TRANSLATIONS, PLAY_ES_TRANSLATIONS } from './i18nPlay.ts';

export {
  CHROME_LANG_SELECTOR,
  CORE_EN_TRANSLATIONS,
  CORE_ES_TRANSLATIONS,
  CORE_TRANSLATIONS,
  LOCALE_CHANGE_EVENT,
  LOCALE_STORAGE_KEY,
  applyChromeTranslations,
  detectBrowserLocale,
  normalizeLocale,
  parseSupportedLocales,
  readStoredLocale,
  resolveInitialLocale,
  resolvePageLang,
  syncChromeLangAttributes,
  syncLangPartAttributes,
  tCore,
  writeStoredLocale,
  type CoreTranslationKey,
  type Locale,
  type StorageLike,
} from './i18nCore.ts';

export {
  PLAY_EN_TRANSLATIONS,
  PLAY_ES_TRANSLATIONS,
  type PlayTranslationKey,
} from './i18nPlay.ts';

const ES_TRANSLATIONS = {
  ...CORE_ES_TRANSLATIONS,
  ...PLAY_ES_TRANSLATIONS,
} as const;

export type TranslationKey = keyof typeof ES_TRANSLATIONS;

const EN_TRANSLATIONS: Record<TranslationKey, string> = {
  ...CORE_EN_TRANSLATIONS,
  ...PLAY_EN_TRANSLATIONS,
};

export const TRANSLATIONS: Readonly<Record<Locale, Readonly<Record<TranslationKey, string>>>> = {
  es: ES_TRANSLATIONS,
  en: EN_TRANSLATIONS,
};

export function t(
  key: TranslationKey,
  locale: Locale,
  params?: Record<string, string | number>,
): string {
  const dict = TRANSLATIONS[locale] ?? TRANSLATIONS.es;
  const value = dict[key] ?? TRANSLATIONS.es[key] ?? key;
  return interpolateTranslation(value, params);
}

export function applyDocumentTranslations(
  root: ParentNode,
  locale: Locale,
  pageLang: Locale = locale,
): void {
  root.querySelectorAll<HTMLElement>('[data-i18n]').forEach((el) => {
    const key = el.dataset.i18n as TranslationKey | undefined;
    if (!key || !(key in TRANSLATIONS.es)) return;
    const params =
      el.dataset.i18nCount !== undefined ? { count: el.dataset.i18nCount } : undefined;
    el.textContent = t(key, locale, params);
  });

  root.querySelectorAll<HTMLElement>('[data-i18n-aria]').forEach((el) => {
    const key = el.dataset.i18nAria as TranslationKey | undefined;
    if (!key || !(key in TRANSLATIONS.es)) return;
    el.setAttribute('aria-label', t(key, locale));
  });

  root.querySelectorAll<HTMLInputElement | HTMLTextAreaElement>('[data-i18n-placeholder]').forEach((el) => {
    const key = el.dataset.i18nPlaceholder as TranslationKey | undefined;
    if (!key || !(key in TRANSLATIONS.es)) return;
    el.setAttribute('placeholder', t(key, locale));
  });

  root.querySelectorAll<HTMLElement>('[data-i18n-title]').forEach((el) => {
    const key = el.dataset.i18nTitle as TranslationKey | undefined;
    if (!key || !(key in TRANSLATIONS.es)) return;
    const params =
      el.dataset.i18nFlag !== undefined ? { flag: el.dataset.i18nFlag } : undefined;
    el.setAttribute('title', t(key, locale, params));
  });

  root.querySelectorAll<HTMLElement>('[data-i18n-suffix]').forEach((el) => {
    const key = el.dataset.i18nSuffix as TranslationKey | undefined;
    if (!key || !(key in TRANSLATIONS.es)) return;
    const translated = t(key, locale);
    const lastNode = el.lastChild;
    if (lastNode && lastNode.nodeType === 3) {
      lastNode.textContent = translated;
    } else {
      el.appendChild(document.createTextNode(translated));
    }
  });

  syncLangPartAttributes(root, pageLang);
}
