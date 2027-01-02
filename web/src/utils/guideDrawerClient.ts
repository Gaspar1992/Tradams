import {
  GUIDE_BOSSES,
  GUIDE_CATEGORIES,
  GUIDE_ITEMS,
  HUD_CUES,
  type GuideItem,
} from '../data/guideCatalog.ts';
import {
  bindGuideFilterController,
  buildGuideItemSearchBlob,
  type GuideFilterController,
} from './guideDrawer.ts';
import {
  applyDocumentTranslations,
  t,
  type Locale,
  type TranslationKey,
} from './i18n.ts';

export type GuideTabId = 'items' | 'bosses' | 'hud';
export type GuideItemIconKind = 'heart' | 'bolt' | 'relic' | 'shot' | 'chip';

const SVG_NS = 'http://www.w3.org/2000/svg';

const CATEGORY_I18N_KEY: Record<(typeof GUIDE_CATEGORIES)[number]['id'], TranslationKey> = {
  all: 'guide.filterAll',
  Base: 'guide.filterBase',
  'Tier 1': 'guide.filterTier1',
  'Tier 2': 'guide.filterTier2',
  'Tier 3': 'guide.filterTier3',
  'Tier 4': 'guide.filterTier4',
  'Reliquia de Jefe': 'guide.filterBossRelic',
};

const ICON_SYMBOL_IDS: Record<GuideItemIconKind, string> = {
  heart: 'guide-icon-heart',
  bolt: 'guide-icon-bolt',
  relic: 'guide-icon-relic',
  shot: 'guide-icon-shot',
  chip: 'guide-icon-chip',
};

export interface MountGuideDrawerOptions {
  dialog: HTMLDialogElement;
  base: string;
  getLocale: () => Locale;
  onRequestClose: () => void;
}

export interface GuideDrawerController {
  focusInitial: () => void;
  syncPauseIndicator: (isPausedRunning: boolean) => void;
  applyFilters: () => number;
  syncLocale: (locale: Locale) => void;
  switchTab: (nextTab: GuideTabId, focusTab?: boolean) => void;
  getActiveTab: () => GuideTabId;
  filterController: GuideFilterController;
}

const mountedControllers = new WeakMap<HTMLDialogElement, GuideDrawerController>();

export function getItemIconKind(item: GuideItem): GuideItemIconKind {
  if (item.category === 'Reliquia de Jefe') return 'relic';
  if (item.shotFlags.length > 0) return 'shot';
  if (item.statSummary.includes('Vida')) return 'heart';
  if (item.statSummary.includes('Cadencia') || item.statSummary.includes('Vel.')) return 'bolt';
  return 'chip';
}

function createSvgElement<K extends keyof SVGElementTagNameMap>(
  doc: Document,
  tag: K,
  attrs: Record<string, string> = {},
): SVGElementTagNameMap[K] {
  const el = doc.createElementNS(SVG_NS, tag);
  for (const [name, value] of Object.entries(attrs)) {
    el.setAttribute(name, value);
  }
  return el;
}

function createItemIconSprite(doc: Document): SVGSVGElement {
  const sprite = createSvgElement(doc, 'svg', {
    class: 'guide-svg-sprite',
    'aria-hidden': 'true',
  });

  const defs = createSvgElement(doc, 'defs');

  const heartSymbol = createSvgElement(doc, 'symbol', {
    id: ICON_SYMBOL_IDS.heart,
    viewBox: '0 0 20 20',
  });
  heartSymbol.appendChild(
    createSvgElement(doc, 'path', {
      d: 'M10 16.5s-6-3.7-6-8.1A3.4 3.4 0 0 1 10 6.1a3.4 3.4 0 0 1 6 2.3c0 4.4-6 8.1-6 8.1z',
    }),
  );
  defs.appendChild(heartSymbol);

  const boltSymbol = createSvgElement(doc, 'symbol', {
    id: ICON_SYMBOL_IDS.bolt,
    viewBox: '0 0 20 20',
  });
  boltSymbol.appendChild(
    createSvgElement(doc, 'path', {
      d: 'M11 2.5L4.5 11h5l-1 6.5L15.5 9h-5l.5-6.5z',
    }),
  );
  defs.appendChild(boltSymbol);

  const relicSymbol = createSvgElement(doc, 'symbol', {
    id: ICON_SYMBOL_IDS.relic,
    viewBox: '0 0 20 20',
  });
  relicSymbol.appendChild(
    createSvgElement(doc, 'path', {
      d: 'M10 2.5l2.3 4.7 5.2.8-3.8 3.6.9 5.2L10 14.3 5.4 16.8l.9-5.2L2.5 8l5.2-.8L10 2.5z',
    }),
  );
  defs.appendChild(relicSymbol);

  const shotSymbol = createSvgElement(doc, 'symbol', {
    id: ICON_SYMBOL_IDS.shot,
    viewBox: '0 0 20 20',
  });
  shotSymbol.appendChild(createSvgElement(doc, 'circle', { cx: '10', cy: '10', r: '6' }));
  shotSymbol.appendChild(createSvgElement(doc, 'circle', { cx: '10', cy: '10', r: '2' }));
  shotSymbol.appendChild(
    createSvgElement(doc, 'path', {
      d: 'M10 2v2.5M10 15.5V18M2 10h2.5M15.5 10H18',
    }),
  );
  defs.appendChild(shotSymbol);

  const chipSymbol = createSvgElement(doc, 'symbol', {
    id: ICON_SYMBOL_IDS.chip,
    viewBox: '0 0 20 20',
  });
  chipSymbol.appendChild(
    createSvgElement(doc, 'rect', { x: '5', y: '5', width: '10', height: '10', rx: '1.5' }),
  );
  chipSymbol.appendChild(
    createSvgElement(doc, 'rect', { x: '8', y: '8', width: '4', height: '4' }),
  );
  chipSymbol.appendChild(
    createSvgElement(doc, 'path', {
      d: 'M8 2.5V5M12 2.5V5M8 15v2.5M12 15v2.5M2.5 8H5M2.5 12H5M15 8h2.5M15 12h2.5',
    }),
  );
  defs.appendChild(chipSymbol);

  sprite.appendChild(defs);
  return sprite;
}

function createExternalIcon(doc: Document): SVGSVGElement {
  const svg = createSvgElement(doc, 'svg', {
    class: 'guide-external-icon',
    'aria-hidden': 'true',
    viewBox: '0 0 16 16',
    fill: 'none',
    stroke: 'currentColor',
    'stroke-width': '1.6',
    'stroke-linecap': 'round',
    'stroke-linejoin': 'round',
  });
  svg.appendChild(createSvgElement(doc, 'path', { d: 'M9.5 2.5h4v4' }));
  svg.appendChild(createSvgElement(doc, 'path', { d: 'M6.5 9.5l7-7' }));
  svg.appendChild(
    createSvgElement(doc, 'path', {
      d: 'M12.5 9v4a1 1 0 0 1-1 1h-8a1 1 0 0 1-1-1v-8a1 1 0 0 1 1-1h4',
    }),
  );
  return svg;
}

function createSearchIcon(doc: Document): SVGSVGElement {
  const svg = createSvgElement(doc, 'svg', {
    class: 'guide-search-icon',
    'aria-hidden': 'true',
    viewBox: '0 0 20 20',
    fill: 'none',
    stroke: 'currentColor',
    'stroke-width': '1.8',
    'stroke-linecap': 'round',
    'stroke-linejoin': 'round',
  });
  svg.appendChild(createSvgElement(doc, 'circle', { cx: '9', cy: '9', r: '5.5' }));
  svg.appendChild(createSvgElement(doc, 'path', { d: 'M13.5 13.5L17 17' }));
  return svg;
}

function createItemCard(doc: Document, item: GuideItem): HTMLElement {
  const isBossRelic = item.category === 'Reliquia de Jefe';
  const isTier = item.category.startsWith('Tier ');
  const iconKind = getItemIconKind(item);
  const searchBlob = buildGuideItemSearchBlob(item);

  const article = doc.createElement('article');
  article.className = 'guide-item-card';
  article.dataset.category = item.category;
  article.dataset.search = searchBlob;
  article.dataset.i18nLangPart = 'es';

  const iconWrap = doc.createElement('div');
  iconWrap.className = isBossRelic ? 'guide-item-icon relic' : 'guide-item-icon';
  iconWrap.setAttribute('aria-hidden', 'true');

  const iconSvg = createSvgElement(doc, 'svg', {
    viewBox: '0 0 20 20',
    fill: 'none',
    stroke: 'currentColor',
    'stroke-width': '1.7',
    'stroke-linecap': 'round',
    'stroke-linejoin': 'round',
  });
  iconSvg.appendChild(
    createSvgElement(doc, 'use', {
      href: `#${ICON_SYMBOL_IDS[iconKind]}`,
    }),
  );
  iconWrap.appendChild(iconSvg);
  article.appendChild(iconWrap);

  const body = doc.createElement('div');
  body.className = 'guide-item-body';

  const head = doc.createElement('div');
  head.className = 'guide-item-head';

  const title = doc.createElement('h3');
  title.textContent = item.name;
  head.appendChild(title);

  const hudBadge = doc.createElement('span');
  hudBadge.className = 'guide-hud-badge';
  hudBadge.appendChild(doc.createTextNode('HUD: '));
  const bannerCode = doc.createElement('code');
  bannerCode.textContent = item.banner;
  hudBadge.appendChild(bannerCode);
  head.appendChild(hudBadge);
  body.appendChild(head);

  const tags = doc.createElement('div');
  tags.className = 'guide-item-tags';

  const catPill = doc.createElement('span');
  catPill.className = isBossRelic
    ? 'guide-cat-pill relic'
    : isTier
      ? 'guide-cat-pill tier'
      : 'guide-cat-pill';
  catPill.textContent = item.category;
  tags.appendChild(catPill);

  const statPill = doc.createElement('span');
  statPill.className = 'guide-stat-pill';
  statPill.textContent = item.statSummary;
  tags.appendChild(statPill);

  for (const flag of item.shotFlags) {
    const flagPill = doc.createElement('span');
    flagPill.className = 'guide-flag-pill';
    flagPill.title = `Indicador HUD ${flag}`;
    flagPill.dataset.i18nTitle = 'guide.hudFlagTitle';
    flagPill.dataset.i18nFlag = flag;
    flagPill.textContent = flag;
    tags.appendChild(flagPill);
  }

  const idTag = doc.createElement('span');
  idTag.className = 'guide-id-tag';
  idTag.textContent = `#${item.id}`;
  tags.appendChild(idTag);

  body.appendChild(tags);

  const desc = doc.createElement('p');
  desc.className = 'guide-item-desc';
  desc.textContent = item.description;
  body.appendChild(desc);

  article.appendChild(body);
  return article;
}

export function mountGuideDrawer(options: MountGuideDrawerOptions): GuideDrawerController {
  const { dialog, base, getLocale, onRequestClose } = options;

  const existing = mountedControllers.get(dialog);
  if (existing) {
    return existing;
  }

  const doc = dialog.ownerDocument;
  const fragment = doc.createDocumentFragment();

  // Single SVG <symbol> sprite for item icon shapes
  fragment.appendChild(createItemIconSprite(doc));

  const panel = doc.createElement('div');
  panel.className = 'guide-drawer-panel';
  panel.dataset.purpose = 'guide-drawer';

  // Header
  const header = doc.createElement('header');
  header.className = 'guide-drawer-header';

  const headerCopy = doc.createElement('div');
  headerCopy.className = 'guide-header-copy';

  const titleEl = doc.createElement('h2');
  titleEl.id = 'guide-drawer-title';
  titleEl.dataset.i18n = 'guide.title';
  titleEl.textContent = 'GUÍA DE OBJETOS Y JEFES';
  headerCopy.appendChild(titleEl);

  const externalLink = doc.createElement('a');
  externalLink.id = 'guide-drawer-external-link';
  externalLink.className = 'guide-external-link';
  externalLink.href = `${base}/guide`;
  externalLink.target = '_blank';
  externalLink.rel = 'noopener noreferrer';

  const externalSpan = doc.createElement('span');
  externalSpan.dataset.i18n = 'guide.openExternal';
  externalSpan.textContent = 'Abrir en nueva pestaña';
  externalLink.appendChild(externalSpan);
  externalLink.appendChild(createExternalIcon(doc));
  headerCopy.appendChild(externalLink);
  header.appendChild(headerCopy);

  const closeBtn = doc.createElement('button');
  closeBtn.type = 'button';
  closeBtn.id = 'guide-drawer-close-btn';
  closeBtn.className = 'guide-esc-btn';
  closeBtn.setAttribute('aria-label', 'Cerrar guía (Esc)');
  closeBtn.dataset.i18nAria = 'guide.closeAria';
  closeBtn.textContent = 'Esc';
  header.appendChild(closeBtn);
  panel.appendChild(header);

  // Tabs
  const tablist = doc.createElement('div');
  tablist.id = 'guide-drawer-tablist';
  tablist.className = 'guide-drawer-tabs';
  tablist.setAttribute('role', 'tablist');
  tablist.setAttribute('aria-label', 'Secciones de la guía');
  tablist.dataset.i18nAria = 'guide.tablistAria';

  const tabSpecs: Array<{
    id: string;
    tab: GuideTabId;
    controls: string;
    i18nKey: TranslationKey;
    count?: number;
    defaultText: string;
    active: boolean;
  }> = [
    {
      id: 'guide-tab-items',
      tab: 'items',
      controls: 'guide-panel-items',
      i18nKey: 'guide.tabItems',
      count: GUIDE_ITEMS.length,
      defaultText: `Objetos (${GUIDE_ITEMS.length})`,
      active: true,
    },
    {
      id: 'guide-tab-bosses',
      tab: 'bosses',
      controls: 'guide-panel-bosses',
      i18nKey: 'guide.tabBosses',
      count: GUIDE_BOSSES.length,
      defaultText: `Jefes (${GUIDE_BOSSES.length})`,
      active: false,
    },
    {
      id: 'guide-tab-hud',
      tab: 'hud',
      controls: 'guide-panel-hud',
      i18nKey: 'guide.tabHud',
      defaultText: 'Indicadores HUD',
      active: false,
    },
  ];

  const tabBtns: HTMLButtonElement[] = [];
  for (const spec of tabSpecs) {
    const btn = doc.createElement('button');
    btn.type = 'button';
    btn.id = spec.id;
    btn.className = spec.active ? 'guide-tab-btn active' : 'guide-tab-btn';
    btn.setAttribute('role', 'tab');
    btn.setAttribute('aria-selected', spec.active ? 'true' : 'false');
    btn.setAttribute('aria-controls', spec.controls);
    btn.setAttribute('tabindex', spec.active ? '0' : '-1');
    btn.dataset.guideTab = spec.tab;
    btn.dataset.i18n = spec.i18nKey;
    if (spec.count !== undefined) {
      btn.dataset.i18nCount = String(spec.count);
    }
    btn.textContent = spec.defaultText;
    tablist.appendChild(btn);
    tabBtns.push(btn);
  }
  panel.appendChild(tablist);

  // Content wrapper
  const content = doc.createElement('div');
  content.className = 'guide-drawer-content';

  // Panel 1: Items
  const itemsPanel = doc.createElement('section');
  itemsPanel.id = 'guide-panel-items';
  itemsPanel.className = 'guide-tabpanel guide-tabpanel-items';
  itemsPanel.setAttribute('role', 'tabpanel');
  itemsPanel.setAttribute('aria-labelledby', 'guide-tab-items');

  const stickyFilters = doc.createElement('div');
  stickyFilters.className = 'guide-filters-sticky';

  const searchWrap = doc.createElement('div');
  searchWrap.className = 'guide-search-wrap';

  const searchLabel = doc.createElement('label');
  searchLabel.className = 'sr-only';
  searchLabel.setAttribute('for', 'guide-drawer-search');
  searchLabel.dataset.i18n = 'guide.searchLabel';
  searchLabel.textContent = 'Buscar objeto, reliquia o efecto';
  searchWrap.appendChild(searchLabel);
  searchWrap.appendChild(createSearchIcon(doc));

  const searchInput = doc.createElement('input');
  searchInput.id = 'guide-drawer-search';
  searchInput.className = 'guide-search-input';
  searchInput.type = 'text';
  searchInput.setAttribute('autocomplete', 'off');
  searchInput.setAttribute('spellcheck', 'false');
  searchInput.placeholder = 'Buscar objeto, reliquia o efecto...';
  searchInput.dataset.i18nPlaceholder = 'guide.searchPlaceholder';
  searchWrap.appendChild(searchInput);
  stickyFilters.appendChild(searchWrap);

  const chipGroup = doc.createElement('div');
  chipGroup.className = 'guide-chip-group';
  chipGroup.setAttribute('role', 'group');
  chipGroup.setAttribute('aria-label', 'Filtrar objetos por categoría');
  chipGroup.dataset.i18nAria = 'guide.filterGroupAria';

  const filterChips: HTMLButtonElement[] = [];
  for (const cat of GUIDE_CATEGORIES) {
    const chip = doc.createElement('button');
    chip.type = 'button';
    chip.className = cat.id === 'all' ? 'guide-filter-chip active' : 'guide-filter-chip';
    chip.dataset.guideFilter = cat.id;
    chip.dataset.i18n = CATEGORY_I18N_KEY[cat.id];
    if (cat.id === 'all') {
      chip.dataset.i18nCount = String(GUIDE_ITEMS.length);
    }
    chip.setAttribute('aria-pressed', cat.id === 'all' ? 'true' : 'false');
    chip.textContent = cat.label;
    chipGroup.appendChild(chip);
    filterChips.push(chip);
  }
  stickyFilters.appendChild(chipGroup);

  const statusEl = doc.createElement('p');
  statusEl.id = 'guide-drawer-status';
  statusEl.className = 'guide-results-status';
  statusEl.setAttribute('aria-live', 'polite');
  statusEl.textContent = `Mostrando ${GUIDE_ITEMS.length} de ${GUIDE_ITEMS.length} objetos`;
  stickyFilters.appendChild(statusEl);
  itemsPanel.appendChild(stickyFilters);

  const itemsList = doc.createElement('div');
  itemsList.id = 'guide-drawer-items-list';
  itemsList.className = 'guide-scroll-list';
  itemsList.setAttribute('tabindex', '0');
  itemsList.setAttribute('role', 'region');
  itemsList.setAttribute('aria-label', 'Lista de objetos y reliquias');
  itemsList.dataset.i18nAria = 'guide.itemsListAria';

  const itemCards: HTMLElement[] = [];
  for (const item of GUIDE_ITEMS) {
    const card = createItemCard(doc, item);
    itemsList.appendChild(card);
    itemCards.push(card);
  }

  const emptyStateEl = doc.createElement('div');
  emptyStateEl.id = 'guide-drawer-empty';
  emptyStateEl.className = 'guide-empty-state';
  emptyStateEl.hidden = true;

  const emptyMsg = doc.createElement('p');
  emptyMsg.dataset.i18n = 'guide.emptyMessage';
  emptyMsg.textContent = 'No hay objetos que coincidan con la búsqueda o el filtro activo.';
  emptyStateEl.appendChild(emptyMsg);

  const resetBtn = doc.createElement('button');
  resetBtn.type = 'button';
  resetBtn.id = 'guide-drawer-reset-btn';
  resetBtn.className = 'btn';
  resetBtn.dataset.i18n = 'guide.resetFilters';
  resetBtn.textContent = 'Mostrar todos los objetos';
  emptyStateEl.appendChild(resetBtn);

  itemsList.appendChild(emptyStateEl);
  itemsPanel.appendChild(itemsList);
  content.appendChild(itemsPanel);

  // Panel 2: Bosses
  const bossesPanel = doc.createElement('section');
  bossesPanel.id = 'guide-panel-bosses';
  bossesPanel.className = 'guide-tabpanel guide-scroll-list';
  bossesPanel.setAttribute('role', 'tabpanel');
  bossesPanel.setAttribute('aria-labelledby', 'guide-tab-bosses');
  bossesPanel.setAttribute('tabindex', '0');
  bossesPanel.hidden = true;

  const bossesIntro = doc.createElement('p');
  bossesIntro.className = 'guide-section-intro';
  bossesIntro.dataset.i18n = 'guide.bossesIntro';
  bossesIntro.textContent =
    'Derrotar a cualquier jefe desbloquea la sala y suelta una reliquia exclusiva sin repetición del pool de partida (IDs #25–#36).';
  bossesPanel.appendChild(bossesIntro);

  for (const boss of GUIDE_BOSSES) {
    const bossCard = doc.createElement('article');
    bossCard.className = 'guide-boss-card';
    bossCard.dataset.i18nLangPart = 'es';

    const bossHead = doc.createElement('div');
    bossHead.className = 'guide-boss-head';

    const bossName = doc.createElement('h3');
    bossName.textContent = boss.name;
    bossHead.appendChild(bossName);

    const levelsBadge = doc.createElement('span');
    levelsBadge.className = 'badge cyan';
    levelsBadge.textContent = boss.levels;
    bossHead.appendChild(levelsBadge);
    bossCard.appendChild(bossHead);

    const bossRole = doc.createElement('p');
    bossRole.className = 'guide-boss-role';
    bossRole.appendChild(doc.createTextNode(`${boss.role} · `));
    const hpStrong = doc.createElement('strong');
    hpStrong.textContent = boss.hpFormula;
    bossRole.appendChild(hpStrong);
    bossCard.appendChild(bossRole);

    const specs = doc.createElement('dl');
    specs.className = 'guide-boss-specs';

    const specRows: Array<{ key: TranslationKey; defaultLabel: string; value: string }> = [
      { key: 'guide.bossPattern', defaultLabel: 'Patrón', value: boss.phases },
      { key: 'guide.bossDamageWindow', defaultLabel: 'Ventana de daño', value: boss.vulnerability },
      { key: 'guide.bossTip', defaultLabel: 'Consejo', value: boss.tip },
    ];

    for (const row of specRows) {
      const rowWrap = doc.createElement('div');
      const dt = doc.createElement('dt');
      dt.dataset.i18n = row.key;
      dt.dataset.i18nLangPart = 'page';
      dt.textContent = row.defaultLabel;
      const dd = doc.createElement('dd');
      dd.textContent = row.value;
      rowWrap.appendChild(dt);
      rowWrap.appendChild(dd);
      specs.appendChild(rowWrap);
    }

    bossCard.appendChild(specs);
    bossesPanel.appendChild(bossCard);
  }
  content.appendChild(bossesPanel);

  // Panel 3: HUD cues
  const hudPanel = doc.createElement('section');
  hudPanel.id = 'guide-panel-hud';
  hudPanel.className = 'guide-tabpanel guide-scroll-list';
  hudPanel.setAttribute('role', 'tabpanel');
  hudPanel.setAttribute('aria-labelledby', 'guide-tab-hud');
  hudPanel.setAttribute('tabindex', '0');
  hudPanel.hidden = true;

  const hudPreview = doc.createElement('figure');
  hudPreview.className = 'guide-hud-preview';
  hudPreview.setAttribute('aria-label', 'Vista previa del banner de recogida en el HUD Mode 1');
  hudPreview.dataset.i18nAria = 'guide.hudPreviewAria';

  const hudPreviewTop = doc.createElement('div');
  hudPreviewTop.className = 'guide-hud-preview-top';

  const hudHp = doc.createElement('span');
  hudHp.className = 'guide-hud-hp';
  const heartSpan = doc.createElement('span');
  heartSpan.setAttribute('aria-hidden', 'true');
  heartSpan.textContent = '♥';
  hudHp.appendChild(heartSpan);
  hudHp.appendChild(doc.createTextNode(' HP 4/5'));
  hudPreviewTop.appendChild(hudHp);

  const hudMode = doc.createElement('span');
  hudMode.className = 'guide-hud-mode';
  hudMode.textContent = 'MODE 1 · HUD';
  hudPreviewTop.appendChild(hudMode);
  hudPreview.appendChild(hudPreviewTop);

  const hudBanner = doc.createElement('div');
  hudBanner.className = 'guide-hud-banner';
  const hudBannerText = doc.createElement('span');
  hudBannerText.textContent = 'RAILGUN PIERCE';
  hudBanner.appendChild(hudBannerText);
  hudPreview.appendChild(hudBanner);

  const hudCaption = doc.createElement('figcaption');
  hudCaption.className = 'guide-hud-caption';
  hudCaption.dataset.i18n = 'guide.hudCaption';
  hudCaption.textContent =
    'Banner centrado en fila 2 durante 1 s al recoger objetos, comprar en tienda o reclamar reliquias.';
  hudPreview.appendChild(hudCaption);
  hudPanel.appendChild(hudPreview);

  const cuesList = doc.createElement('div');
  cuesList.className = 'guide-cues-list';

  for (const cue of HUD_CUES) {
    const cueCard = doc.createElement('article');
    cueCard.className = 'guide-cue-card';
    cueCard.dataset.i18nLangPart = 'es';

    const cueKey = doc.createElement('kbd');
    cueKey.className = 'guide-cue-key';
    cueKey.textContent = cue.key;
    cueCard.appendChild(cueKey);

    const cueCopy = doc.createElement('div');
    cueCopy.className = 'guide-cue-copy';

    const cueTitle = doc.createElement('h3');
    cueTitle.textContent = cue.title;
    cueCopy.appendChild(cueTitle);

    const cueDetail = doc.createElement('p');
    cueDetail.textContent = cue.detail;
    cueCopy.appendChild(cueDetail);

    cueCard.appendChild(cueCopy);
    cuesList.appendChild(cueCard);
  }
  hudPanel.appendChild(cuesList);
  content.appendChild(hudPanel);
  panel.appendChild(content);

  // Footer
  const footer = doc.createElement('footer');
  footer.className = 'guide-drawer-footer';

  const pauseIndicator = doc.createElement('div');
  pauseIndicator.className = 'guide-pause-indicator';

  const pauseDot = doc.createElement('span');
  pauseDot.className = 'guide-pause-dot';
  pauseDot.setAttribute('aria-hidden', 'true');
  pauseIndicator.appendChild(pauseDot);

  const pauseStatusEl = doc.createElement('span');
  pauseStatusEl.id = 'guide-drawer-pause-status';
  pauseStatusEl.dataset.i18n = 'guide.pauseRunning';
  pauseStatusEl.textContent = 'Emulador en pausa · RAM intacta';
  pauseIndicator.appendChild(pauseStatusEl);
  footer.appendChild(pauseIndicator);

  const resumeBtn = doc.createElement('button');
  resumeBtn.type = 'button';
  resumeBtn.id = 'guide-drawer-resume-btn';
  resumeBtn.className = 'guide-resume-btn';
  resumeBtn.dataset.i18n = 'guide.resumeBtn';
  resumeBtn.textContent = 'Volver al juego';
  footer.appendChild(resumeBtn);
  panel.appendChild(footer);

  fragment.appendChild(panel);
  dialog.appendChild(fragment);

  const panels: Record<GuideTabId, HTMLElement> = {
    items: itemsPanel,
    bosses: bossesPanel,
    hud: hudPanel,
  };

  let activeTab: GuideTabId = 'items';

  function switchTab(nextTab: GuideTabId, focusTab = false): void {
    activeTab = nextTab;
    for (const btn of tabBtns) {
      const isSelected = btn.dataset.guideTab === nextTab;
      btn.classList.toggle('active', isSelected);
      btn.setAttribute('aria-selected', isSelected ? 'true' : 'false');
      btn.setAttribute('tabindex', isSelected ? '0' : '-1');
      if (isSelected && focusTab) {
        btn.focus();
      }
    }
    (Object.keys(panels) as GuideTabId[]).forEach((key) => {
      panels[key].hidden = key !== nextTab;
    });
  }

  const filterController = bindGuideFilterController({
    searchInput,
    filterChips,
    itemCards,
    statusEl,
    emptyStateEl,
    resetBtn,
    chipDatasetKey: 'guideFilter',
    formatStatus: (visible, total) => t('guide.resultsStatus', getLocale(), { visible, total }),
  });

  function syncLocale(locale: Locale): void {
    applyDocumentTranslations(dialog, locale, locale);
    filterController.applyFilters();
  }

  function syncPauseIndicator(isPausedRunning: boolean): void {
    const nextKey: TranslationKey = isPausedRunning ? 'guide.pauseRunning' : 'guide.pauseIdle';
    pauseStatusEl.dataset.i18n = nextKey;
    pauseStatusEl.textContent = t(nextKey, getLocale());
  }

  function focusInitial(): void {
    if (activeTab === 'items') {
      searchInput.focus();
    } else {
      closeBtn.focus();
    }
  }

  closeBtn.addEventListener('click', onRequestClose);
  resumeBtn.addEventListener('click', onRequestClose);

  for (const tabBtn of tabBtns) {
    tabBtn.addEventListener('click', () => {
      const tab = tabBtn.dataset.guideTab;
      if (tab === 'items' || tab === 'bosses' || tab === 'hud') {
        switchTab(tab, false);
      }
    });
  }

  tablist.addEventListener('keydown', (e: KeyboardEvent) => {
    const order: GuideTabId[] = ['items', 'bosses', 'hud'];
    const currentIdx = order.indexOf(activeTab);
    if (e.key === 'ArrowRight') {
      e.preventDefault();
      switchTab(order[(currentIdx + 1) % order.length], true);
    } else if (e.key === 'ArrowLeft') {
      e.preventDefault();
      switchTab(order[(currentIdx - 1 + order.length) % order.length], true);
    } else if (e.key === 'Home') {
      e.preventDefault();
      switchTab(order[0], true);
    } else if (e.key === 'End') {
      e.preventDefault();
      switchTab(order[order.length - 1], true);
    }
  });

  // Apply active locale translations and initial filter count scoped to #guide-drawer
  syncLocale(getLocale());

  const controller: GuideDrawerController = {
    focusInitial,
    syncPauseIndicator,
    applyFilters: filterController.applyFilters,
    syncLocale,
    switchTab,
    getActiveTab: () => activeTab,
    filterController,
  };

  mountedControllers.set(dialog, controller);
  return controller;
}
