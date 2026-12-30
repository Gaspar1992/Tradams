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

export interface GuideSearchInputLike {
  value: string;
  addEventListener(type: 'input', listener: () => void): void;
  focus(): void;
}

export interface GuideFilterChipLike {
  dataset: Record<string, string | undefined>;
  classList: {
    toggle(token: string, force?: boolean): boolean;
  };
  setAttribute(name: string, value: string): void;
  addEventListener(type: 'click', listener: () => void): void;
}

export interface GuideItemCardLike {
  dataset: Record<string, string | undefined>;
  hidden: boolean;
}

export interface GuideStatusElementLike {
  textContent: string | null;
}

export interface GuideEmptyStateElementLike {
  hidden: boolean;
}

export interface GuideResetButtonLike {
  addEventListener(type: 'click', listener: () => void): void;
}

export interface GuideFilterControllerOptions {
  searchInput?: GuideSearchInputLike | null;
  filterChips: Iterable<GuideFilterChipLike>;
  itemCards: Iterable<GuideItemCardLike>;
  statusEl?: GuideStatusElementLike | null;
  emptyStateEl?: GuideEmptyStateElementLike | null;
  resetBtn?: GuideResetButtonLike | null;
  chipDatasetKey: string;
  formatStatus?: (visible: number, total: number) => string;
}

export interface GuideFilterController {
  applyFilters: () => number;
  setCategory: (nextCategory: GuideFilterCategory) => void;
  reset: () => void;
  getActiveCategory: () => GuideFilterCategory;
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

/**
 * Binds shared category-chip, search-input, status-count, empty-state, and reset-button
 * filtering behavior for both the standalone /guide page and the in-game GuideDrawer.
 */
export function bindGuideFilterController(
  options: GuideFilterControllerOptions,
): GuideFilterController {
  const {
    searchInput = null,
    statusEl = null,
    emptyStateEl = null,
    resetBtn = null,
    chipDatasetKey,
    formatStatus,
  } = options;
  const filterChips = Array.from(options.filterChips);
  const itemCards = Array.from(options.itemCards);

  let activeCategory: GuideFilterCategory = 'all';

  function applyFilters(): number {
    const query = searchInput?.value ?? '';
    let visibleCount = 0;

    for (const card of itemCards) {
      const category = card.dataset.category ?? '';
      const haystack = card.dataset.search ?? '';
      const visible = matchesGuideItem(category, haystack, activeCategory, query);
      card.hidden = !visible;
      if (visible) visibleCount += 1;
    }

    if (statusEl) {
      statusEl.textContent = formatStatus
        ? formatStatus(visibleCount, itemCards.length)
        : `Mostrando ${visibleCount} de ${itemCards.length} objetos`;
    }
    if (emptyStateEl) {
      emptyStateEl.hidden = visibleCount > 0;
    }

    return visibleCount;
  }

  function setCategory(nextCategory: GuideFilterCategory): void {
    activeCategory = nextCategory;
    for (const chip of filterChips) {
      const isSelected = (chip.dataset[chipDatasetKey] || 'all') === activeCategory;
      chip.classList.toggle('active', isSelected);
      chip.setAttribute('aria-pressed', isSelected ? 'true' : 'false');
    }
    applyFilters();
  }

  function reset(): void {
    if (searchInput) {
      searchInput.value = '';
    }
    setCategory('all');
    searchInput?.focus();
  }

  searchInput?.addEventListener('input', applyFilters);
  for (const chip of filterChips) {
    chip.addEventListener('click', () => {
      setCategory((chip.dataset[chipDatasetKey] as GuideFilterCategory) || 'all');
    });
  }
  resetBtn?.addEventListener('click', reset);

  return {
    applyFilters,
    setCategory,
    reset,
    getActiveCategory: () => activeCategory,
  };
}
