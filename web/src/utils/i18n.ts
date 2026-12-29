export * from './i18nCore.ts';
export {
  HOME_TRANSLATIONS,
  applyHomeTranslations,
  type HomeTranslationKey,
} from './i18nHome.ts';

import {
  LAYOUT_TRANSLATIONS,
  applyTranslations,
  syncLangPartAttributes,
  translateFromDictionary,
  type LayoutTranslationKey,
  type Locale,
} from './i18nCore.ts';
import { HOME_TRANSLATIONS, type HomeTranslationKey } from './i18nHome.ts';

export type TranslationKey = LayoutTranslationKey | HomeTranslationKey;

export const TRANSLATIONS: Readonly<Record<Locale, Readonly<Record<TranslationKey, string>>>> = {
  es: {
    ...LAYOUT_TRANSLATIONS.es,
    ...HOME_TRANSLATIONS.es,
  },
  en: {
    ...LAYOUT_TRANSLATIONS.en,
    ...HOME_TRANSLATIONS.en,
  },
};

export function t(
  key: TranslationKey,
  locale: Locale,
  params?: Record<string, string | number>,
): string {
  return translateFromDictionary(TRANSLATIONS, key, locale, params);
}

export function applyDocumentTranslations(
  root: ParentNode,
  locale: Locale,
  pageLang: Locale = locale,
): void {
  applyTranslations(root, locale, TRANSLATIONS);
  syncLangPartAttributes(root, pageLang);
}
