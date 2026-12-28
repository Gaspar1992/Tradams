import type { GuideItem, ItemCategory } from '../data/guideCatalog';

export type GuideFilterCategory = 'all' | ItemCategory;

export interface GuideClickEventLike {
  defaultPrevented: boolean;
  button: number;
  metaKey: boolean;
  ctrlKey: boolean;
  shiftKey: boolean;
  altKey: boolean;
}

/**
 * Builds a lowercase searchable text blob for a guide item so search matches
 * item names, assembly identifiers, HUD pickup banners, categories, stat summaries,
 * shot flags, descriptions, and numeric IDs.
 */
export function buildGuideItemSearchBlob(item: GuideItem): string {
  return [
    item.name,
    item.asmName,
    item.banner,
    item.category,
    item.statSummary,
    item.shotFlags.join(' '),
    item.description,
    `#${item.id}`,
  ]
    .join(' ')
    .toLowerCase();
}

/**
 * Returns whether an item with the given category and normalized search blob
 * matches the active category filter and user query.
 */
export function matchesGuideItem(
  itemCategory: string,
  searchBlob: string,
  activeCategory: GuideFilterCategory,
  rawQuery: string,
): boolean {
  const matchesCategory = activeCategory === 'all' || itemCategory === activeCategory;
  if (!matchesCategory) {
    return false;
  }
  const normalizedQuery = rawQuery.trim().toLowerCase();
  if (!normalizedQuery) {
    return true;
  }
  return searchBlob.includes(normalizedQuery);
}

/**
 * Determines whether a click on the top-bar "Guía" anchor on the play page
 * should be intercepted to open the in-page drawer instead of navigating away.
 * Modifier clicks (Ctrl/Cmd/Shift/Alt) and non-primary clicks preserve native navigation.
 */
export function shouldInterceptGuideNavClick(event: GuideClickEventLike): boolean {
  if (event.defaultPrevented) return false;
  if (event.button !== 0) return false;
  if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return false;
  return true;
}
