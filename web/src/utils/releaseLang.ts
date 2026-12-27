export const DOCUMENT_LANG = 'es' as const;

export type ReleaseTitleLang = 'es' | 'en';

/**
 * Returns the HTML `lang` attribute value for a release title inside
 * `<html lang="es">` pages. Returns `undefined` when the title is in the
 * document language (`es`) so Astro omits the redundant `lang` attribute,
 * and returns `'en'` for English titles per WCAG 2.2 SC 3.1.2 / Technique H58.
 */
export function getTitleLangAttr(
  titleLang: ReleaseTitleLang | undefined = DOCUMENT_LANG,
): 'en' | undefined {
  return titleLang === DOCUMENT_LANG ? undefined : 'en';
}
