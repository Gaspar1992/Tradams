import assert from 'node:assert/strict';
import { existsSync, readdirSync, readFileSync } from 'node:fs';
import { register } from 'node:module';
import { join } from 'node:path';
import { describe, it } from 'node:test';

import {
  bindGuideFilterController,
  buildGuideItemSearchBlob,
  matchesGuideItem,
  shouldInterceptGuideNavClick,
} from '../src/utils/guideDrawer.ts';
import { getItemIconKind } from '../src/utils/guideDrawerClient.ts';
import { GUIDE_ITEMS } from '../src/data/guideCatalog.ts';
import { t } from '../src/utils/i18n.ts';

const guideDrawerPath = new URL('../src/components/GuideDrawer.astro', import.meta.url).pathname;
const guideDrawerClientPath = new URL('../src/utils/guideDrawerClient.ts', import.meta.url).pathname;
const guideDrawerLazyPath = new URL('../src/utils/guideDrawerLazy.ts', import.meta.url).pathname;
const guideDrawerCssPath = new URL('../src/styles/guideDrawer.css', import.meta.url).pathname;
const indexAstroPath = new URL('../src/pages/index.astro', import.meta.url).pathname;
const baseLayoutPath = new URL('../src/layouts/BaseLayout.astro', import.meta.url).pathname;
const distDirPath = new URL('../dist', import.meta.url).pathname;

describe('guideDrawer pure helpers', () => {
  it('builds a searchable lowercase blob and filters by category and query', () => {
    const sampleItem = {
      id: 28,
      asmName: 'railgun_pierce',
      name: 'Cañón Railgun',
      banner: 'RAILGUN PIERCE',
      category: 'Reliquia de Jefe',
      affects: 0,
      objective: 9,
      value: 1,
      statSummary: 'Perforación (P)',
      shotFlags: ['P'],
      description: 'Los disparos atraviesan múltiples enemigos en línea recta.',
    };

    const blob = buildGuideItemSearchBlob(sampleItem);
    assert.ok(blob.includes('railgun pierce'));
    assert.ok(blob.includes('#28'));

    assert.equal(matchesGuideItem('Reliquia de Jefe', blob, 'all', ''), true);
    assert.equal(matchesGuideItem('Reliquia de Jefe', blob, 'Reliquia de Jefe', 'railgun'), true);
    assert.equal(matchesGuideItem('Reliquia de Jefe', blob, 'Base', 'railgun'), false);
    assert.equal(matchesGuideItem('Reliquia de Jefe', blob, 'all', 'PERFORACIÓN'), true);
    assert.equal(matchesGuideItem('Reliquia de Jefe', blob, 'all', '#28'), true);
    assert.equal(matchesGuideItem('Reliquia de Jefe', blob, 'all', 'inexistente'), false);
  });

  it('intercepts only unmodified primary clicks on the header Guía link', () => {
    assert.equal(
      shouldInterceptGuideNavClick({
        defaultPrevented: false,
        button: 0,
        metaKey: false,
        ctrlKey: false,
        shiftKey: false,
        altKey: false,
      }),
      true,
    );

    assert.equal(
      shouldInterceptGuideNavClick({
        defaultPrevented: false,
        button: 1,
        metaKey: false,
        ctrlKey: false,
        shiftKey: false,
        altKey: false,
      }),
      false,
    );

    for (const modifier of ['metaKey', 'ctrlKey', 'shiftKey', 'altKey']) {
      assert.equal(
        shouldInterceptGuideNavClick({
          defaultPrevented: false,
          button: 0,
          metaKey: false,
          ctrlKey: false,
          shiftKey: false,
          altKey: false,
          [modifier]: true,
        }),
        false,
        `Expected ${modifier} click to preserve native link navigation`,
      );
    }

    assert.equal(
      shouldInterceptGuideNavClick({
        defaultPrevented: true,
        button: 0,
        metaKey: false,
        ctrlKey: false,
        shiftKey: false,
        altKey: false,
      }),
      false,
    );
  });
});

function createFakeChip(dataset) {
  const classes = new Set();
  const attrs = new Map();
  const listeners = new Map();
  return {
    dataset,
    classList: {
      toggle(token, force) {
        const next = force === undefined ? !classes.has(token) : Boolean(force);
        if (next) classes.add(token);
        else classes.delete(token);
        return next;
      },
      contains(token) {
        return classes.has(token);
      },
    },
    setAttribute(name, value) {
      attrs.set(name, value);
    },
    getAttribute(name) {
      return attrs.get(name) ?? null;
    },
    addEventListener(type, listener) {
      listeners.set(type, listener);
    },
    click() {
      listeners.get('click')?.();
    },
  };
}

function createFakeInput() {
  const listeners = new Map();
  let focusCalls = 0;
  return {
    value: '',
    addEventListener(type, listener) {
      listeners.set(type, listener);
    },
    input(nextValue) {
      this.value = nextValue;
      listeners.get('input')?.();
    },
    focus() {
      focusCalls += 1;
    },
    get focusCalls() {
      return focusCalls;
    },
  };
}

function createFakeButton() {
  const listeners = new Map();
  return {
    addEventListener(type, listener) {
      listeners.set(type, listener);
    },
    click() {
      listeners.get('click')?.();
    },
  };
}

describe('bindGuideFilterController', () => {
  it('handles category selection, search filtering, status text, empty state, and reset', () => {
    const searchInput = createFakeInput();
    const resetBtn = createFakeButton();
    const statusEl = { textContent: '' };
    const emptyStateEl = { hidden: true };

    const allChip = createFakeChip({ filter: 'all' });
    const baseChip = createFakeChip({ filter: 'Base' });
    const relicChip = createFakeChip({ filter: 'Reliquia de Jefe' });
    const missingDatasetChip = createFakeChip({});

    const cards = [
      {
        dataset: { category: 'Base', search: 'botiquín extra vida #1' },
        hidden: false,
      },
      {
        dataset: { category: 'Reliquia de Jefe', search: 'cañón railgun perforación #28' },
        hidden: false,
      },
      {
        dataset: { category: 'Reliquia de Jefe', search: 'escudo cuántico #31' },
        hidden: false,
      },
    ];

    const controller = bindGuideFilterController({
      searchInput,
      filterChips: [allChip, baseChip, relicChip, missingDatasetChip],
      itemCards: cards,
      statusEl,
      emptyStateEl,
      resetBtn,
      chipDatasetKey: 'filter',
    });

    // Category chip selection
    relicChip.click();
    assert.equal(controller.getActiveCategory(), 'Reliquia de Jefe');
    assert.equal(relicChip.classList.contains('active'), true);
    assert.equal(relicChip.getAttribute('aria-pressed'), 'true');
    assert.equal(allChip.classList.contains('active'), false);
    assert.equal(allChip.getAttribute('aria-pressed'), 'false');
    assert.deepEqual(
      cards.map((c) => c.hidden),
      [true, false, false],
    );
    assert.equal(statusEl.textContent, 'Mostrando 2 de 3 objetos');
    assert.equal(emptyStateEl.hidden, true);

    // Search within active category
    searchInput.input('RAILGUN');
    assert.deepEqual(
      cards.map((c) => c.hidden),
      [true, false, true],
    );
    assert.equal(statusEl.textContent, 'Mostrando 1 de 3 objetos');
    assert.equal(emptyStateEl.hidden, true);

    // Empty state when no items match
    searchInput.input('inexistente');
    assert.deepEqual(
      cards.map((c) => c.hidden),
      [true, true, true],
    );
    assert.equal(statusEl.textContent, 'Mostrando 0 de 3 objetos');
    assert.equal(emptyStateEl.hidden, false);

    // Reset button restores all cards, clears input, hides empty state, and focuses search input
    resetBtn.click();
    assert.equal(searchInput.value, '');
    assert.equal(controller.getActiveCategory(), 'all');
    assert.equal(allChip.classList.contains('active'), true);
    assert.equal(allChip.getAttribute('aria-pressed'), 'true');
    assert.equal(relicChip.classList.contains('active'), false);
    assert.equal(relicChip.getAttribute('aria-pressed'), 'false');
    assert.deepEqual(
      cards.map((c) => c.hidden),
      [false, false, false],
    );
    assert.equal(statusEl.textContent, 'Mostrando 3 de 3 objetos');
    assert.equal(emptyStateEl.hidden, true);
    assert.equal(searchInput.focusCalls, 1);

    // Missing chip dataset key defaults to 'all'
    baseChip.click();
    assert.equal(controller.getActiveCategory(), 'Base');
    missingDatasetChip.click();
    assert.equal(controller.getActiveCategory(), 'all');
    assert.equal(missingDatasetChip.classList.contains('active'), true);
    assert.equal(missingDatasetChip.getAttribute('aria-pressed'), 'true');
  });

  it('guards missing optional DOM nodes and supports guideFilter dataset key', () => {
    const relicChip = createFakeChip({ guideFilter: 'Reliquia de Jefe' });
    const cards = [
      { dataset: { category: 'Base', search: 'item 1' }, hidden: false },
      { dataset: { category: 'Reliquia de Jefe', search: 'item 2' }, hidden: false },
    ];

    const controller = bindGuideFilterController({
      searchInput: null,
      filterChips: [relicChip],
      itemCards: cards,
      statusEl: null,
      emptyStateEl: null,
      resetBtn: null,
      chipDatasetKey: 'guideFilter',
    });

    relicChip.click();
    assert.equal(controller.getActiveCategory(), 'Reliquia de Jefe');
    assert.deepEqual(
      cards.map((c) => c.hidden),
      [true, false],
    );

    controller.reset();
    assert.equal(controller.getActiveCategory(), 'all');
    assert.deepEqual(
      cards.map((c) => c.hidden),
      [false, false],
    );
  });

  it('uses custom formatStatus with i18n guide.resultsStatus across ES to EN switches and skips formatting when statusEl is null', () => {
    const searchInput = createFakeInput();
    const relicChip = createFakeChip({ guideFilter: 'Reliquia de Jefe' });
    const statusEl = { textContent: 'Mostrando 3 de 3 objetos' };
    const cards = [
      { dataset: { category: 'Base', search: 'botiquín #1' }, hidden: false },
      { dataset: { category: 'Reliquia de Jefe', search: 'cañón railgun #28' }, hidden: false },
      { dataset: { category: 'Reliquia de Jefe', search: 'escudo cuántico #31' }, hidden: false },
    ];

    let locale = 'es';
    const controller = bindGuideFilterController({
      searchInput,
      filterChips: [relicChip],
      itemCards: cards,
      statusEl,
      chipDatasetKey: 'guideFilter',
      formatStatus: (visible, total) => t('guide.resultsStatus', locale, { visible, total }),
    });

    assert.equal(controller.applyFilters(), 3);
    assert.equal(statusEl.textContent, 'Mostrando 3 de 3 objetos');

    locale = 'en';
    assert.doesNotThrow(() => {
      assert.equal(controller.applyFilters(), 3);
    });
    assert.equal(statusEl.textContent, 'Showing 3 of 3 items');

    relicChip.click();
    assert.equal(statusEl.textContent, 'Showing 2 of 3 items');

    locale = 'es';
    assert.equal(controller.applyFilters(), 2);
    assert.equal(statusEl.textContent, 'Mostrando 2 de 3 objetos');

    let formatCalls = 0;
    const nullStatusController = bindGuideFilterController({
      filterChips: [],
      itemCards: cards,
      statusEl: null,
      chipDatasetKey: 'guideFilter',
      formatStatus: (visible, total) => {
        formatCalls += 1;
        return t('guide.resultsStatus', locale, { visible, total });
      },
    });
    assert.equal(nullStatusController.applyFilters(), 3);
    assert.equal(formatCalls, 0);
  });
});

describe('GuideDrawer component and play-page modal auto-pause integration', () => {
  it('renders only a minimal native <dialog> shell in GuideDrawer.astro and defers catalog, sprite, and styles to the lazy chunk', () => {
    const drawerSource = readFileSync(guideDrawerPath, 'utf8');
    const clientSource = readFileSync(guideDrawerClientPath, 'utf8');
    const lazySource = readFileSync(guideDrawerLazyPath, 'utf8');
    const cssSource = readFileSync(guideDrawerCssPath, 'utf8');

    assert.match(
      drawerSource,
      /<dialog\s+id="guide-drawer"\s+class="guide-drawer-dialog"\s+aria-labelledby="guide-drawer-title"\s+data-guide-base=\{base\}\s*><\/dialog>/,
      'Expected minimal native <dialog id="guide-drawer"> shell',
    );
    assert.doesNotMatch(
      drawerSource,
      /role="dialog"/,
      'Expected no redundant role="dialog" on native <dialog>',
    );
    assert.doesNotMatch(
      drawerSource,
      /guide-item-card|guide-boss-card|guide-cue-card|<svg|<style/,
      'Expected GuideDrawer.astro shell to exclude catalog cards, SVGs, and drawer styles',
    );

    // Verify lazy module renders full catalog safely with SVG <symbol>/<use> sprite and no innerHTML
    assert.doesNotMatch(clientSource, /\.innerHTML\s*=/, 'Expected no innerHTML assembly in guideDrawerClient.ts');
    assert.match(clientSource, /createSvgElement\(doc,\s*'symbol'/, 'Expected SVG <symbol> sprite in guideDrawerClient.ts');
    assert.match(clientSource, /createSvgElement\(doc,\s*'use'/, 'Expected <use> icon references in guideDrawerClient.ts');
    assert.match(
      clientSource,
      /externalLink\.href = `\$\{base\}\/guide`[\s\S]*?externalLink\.target = '_blank'[\s\S]*?externalLink\.rel = 'noopener noreferrer'/,
      'Expected secondary external /guide link with target="_blank" and rel="noopener noreferrer"',
    );
    assert.match(clientSource, /Abrir en nueva pestaña/, 'Expected external tab link copy');
    assert.match(clientSource, /searchInput\.id = 'guide-drawer-search'/, 'Expected search input');
    assert.match(clientSource, /id:\s*'guide-tab-items'/, 'Expected Items tab');
    assert.match(clientSource, /id:\s*'guide-tab-bosses'/, 'Expected Bosses tab');
    assert.match(clientSource, /id:\s*'guide-tab-hud'/, 'Expected HUD cues tab');
    assert.match(clientSource, /resumeBtn\.id = 'guide-drawer-resume-btn'[\s\S]*?Volver al juego/, 'Expected Volver al juego CTA');
    assert.match(clientSource, /for \(const item of GUIDE_ITEMS\)/, 'Expected guideDrawerClient.ts to render GUIDE_ITEMS');
    assert.match(clientSource, /for \(const cat of GUIDE_CATEGORIES\)/, 'Expected guideDrawerClient.ts to render GUIDE_CATEGORIES');
    assert.match(clientSource, /for \(const boss of GUIDE_BOSSES\)/, 'Expected guideDrawerClient.ts to render GUIDE_BOSSES');
    assert.match(clientSource, /for \(const cue of HUD_CUES\)/, 'Expected guideDrawerClient.ts to render HUD_CUES');
    assert.match(clientSource, /applyDocumentTranslations\(dialog,\s*locale,\s*locale\)/, 'Expected scoped applyDocumentTranslations on #guide-drawer');

    // Verify lazy entrypoint bundles the extracted CSS via Vite asset URL
    assert.match(lazySource, /\.\.\/styles\/guideDrawer\.css\?url/, 'Expected guideDrawerLazy.ts to reference extracted guideDrawer.css');
    assert.match(cssSource, /min-height:\s*44px/, 'Expected 44px minimum touch targets in guideDrawer.css');

    // Verify icon kind mapping covers all 40 items
    const kinds = new Set(GUIDE_ITEMS.map((item) => getItemIconKind(item)));
    assert.ok(kinds.has('heart') && kinds.has('bolt') && kinds.has('relic') && kinds.has('chip'));
  });

  it('meets WCAG 2.2 keyboard scrolling, label-in-name, and non-text contrast requirements', () => {
    const clientSource = readFileSync(guideDrawerClientPath, 'utf8');
    const cssSource = readFileSync(guideDrawerCssPath, 'utf8');

    assert.match(
      clientSource,
      /itemsList\.id = 'guide-drawer-items-list'[\s\S]*?itemsList\.setAttribute\('tabindex',\s*'0'\)[\s\S]*?itemsList\.setAttribute\('role',\s*'region'\)[\s\S]*?itemsList\.setAttribute\('aria-label',\s*'Lista de objetos y reliquias'\)/,
      'Expected #guide-drawer-items-list to be a keyboard-focusable named region',
    );
    assert.match(
      clientSource,
      /bossesPanel\.id = 'guide-panel-bosses'[\s\S]*?bossesPanel\.setAttribute\('role',\s*'tabpanel'\)[\s\S]*?bossesPanel\.setAttribute\('aria-labelledby',\s*'guide-tab-bosses'\)[\s\S]*?bossesPanel\.setAttribute\('tabindex',\s*'0'\)/,
      'Expected #guide-panel-bosses to keep role="tabpanel" and have tabindex="0"',
    );
    assert.match(
      clientSource,
      /hudPanel\.id = 'guide-panel-hud'[\s\S]*?hudPanel\.setAttribute\('role',\s*'tabpanel'\)[\s\S]*?hudPanel\.setAttribute\('aria-labelledby',\s*'guide-tab-hud'\)[\s\S]*?hudPanel\.setAttribute\('tabindex',\s*'0'\)/,
      'Expected #guide-panel-hud to keep role="tabpanel" and have tabindex="0"',
    );
    assert.match(
      cssSource,
      /\.guide-scroll-list:focus-visible\s*\{[\s\S]*?outline:\s*2px solid var\(--amber\);[\s\S]*?outline-offset:\s*-2px;[\s\S]*?\}/,
      'Expected .guide-scroll-list:focus-visible to use an inset amber focus ring',
    );
    assert.match(
      clientSource,
      /closeBtn\.id = 'guide-drawer-close-btn'[\s\S]*?closeBtn\.setAttribute\('aria-label',\s*'Cerrar guía \(Esc\)'\)[\s\S]*?closeBtn\.textContent = 'Esc'/,
      'Expected #guide-drawer-close-btn aria-label to contain visible text "Esc"',
    );
    assert.match(
      cssSource,
      /\.guide-filter-chip\s*\{[\s\S]*?border:\s*1px solid var\(--btn-border\);[\s\S]*?\}/,
      'Expected .guide-filter-chip to use var(--btn-border) for >= 3:1 border contrast',
    );
    assert.match(
      clientSource,
      /const hudPreview = doc\.createElement\('figure'\);[\s\S]*?hudPreview\.className = 'guide-hud-preview';[\s\S]*?hudPreview\.setAttribute\('aria-label', '[^']+'\);[\s\S]*?hudPreview\.dataset\.i18nAria = 'guide\.hudPreviewAria';/,
      'Expected .guide-hud-preview to render as a semantic <figure> element with aria-label and data-i18n-aria',
    );
    assert.match(
      clientSource,
      /const hudCaption = doc\.createElement\('figcaption'\);[\s\S]*?hudCaption\.className = 'guide-hud-caption';[\s\S]*?hudCaption\.dataset\.i18n = 'guide\.hudCaption';/,
      'Expected .guide-hud-caption to render as a semantic <figcaption> with data-i18n="guide.hudCaption"',
    );
    assert.match(
      cssSource,
      /\.guide-hud-preview\s*\{[\s\S]*?margin:\s*0;[\s\S]*?\}/,
      'Expected .guide-hud-preview to neutralize default browser <figure> margin',
    );
  });

  it('wires toolbar button, header link interception, lazy dynamic import, modal auto-pause/resume, and keyboard isolation in index.astro', () => {
    const indexSource = readFileSync(indexAstroPath, 'utf8');
    const layoutSource = readFileSync(baseLayoutPath, 'utf8');

    assert.match(
      layoutSource,
      /<a href=\{`\$\{base\}\/guide`\}[^>]*data-nav-guide[^>]*>Guía<\/a>/,
      'Expected data-nav-guide hook on header Guía link in BaseLayout.astro',
    );
    assert.match(
      indexSource,
      /<button[\s\S]*?id="btn-guide"[\s\S]*?Guía de Objetos[\s\S]*?<\/button>/,
      'Expected toolbar Guía de Objetos control to be a <button id="btn-guide">',
    );
    assert.match(indexSource, /<GuideDrawer \/>/, 'Expected <GuideDrawer /> mounted in index.astro');
    assert.doesNotMatch(
      indexSource,
      /querySelectorAll<HTMLElement>\('\.guide-item-card'\)/,
      'Expected index.astro startup not to query .guide-item-card elements',
    );
    assert.doesNotMatch(
      indexSource,
      /bindGuideFilterController/,
      'Expected index.astro startup not to import or call bindGuideFilterController eagerly',
    );
    assert.match(
      indexSource,
      /import\('\.\.\/utils\/guideDrawerLazy'\)/,
      'Expected index.astro to dynamically import guideDrawerLazy on first open',
    );
    assert.match(
      indexSource,
      /const guideDialog = \{[\s\S]*?isOpen:\s*\(\)\s*=>\s*isGuideDrawerOpen,[\s\S]*?open:\s*\([^)]*\)\s*=>[\s\S]*?close:\s*\(\)\s*=>\s*closeGuideDrawer\(\),[\s\S]*?handleEscapeFallback:/,
      'Expected guideDialog facade over lazy GuideDrawer state in index.astro',
    );
    assert.match(
      indexSource,
      /navGuideLink\?\.addEventListener\('click'[\s\S]*?shouldInterceptGuideNavClick\(e\)[\s\S]*?e\.preventDefault\(\)[\s\S]*?openGuideDrawer\(navGuideLink\)/,
      'Expected unmodified clicks on header Guía link to open drawer without navigation',
    );
    assert.match(
      indexSource,
      /if \(guideDialog\.isOpen\(\)\) \{[\s\S]*?guideDialog\.handleEscapeFallback\(e\);[\s\S]*?return;\s*\}/,
      'Expected capture-phase keydown handler to isolate keystrokes while GuideDrawer is open',
    );
  });

  it('excludes catalog cards and drawer CSS from built dist/index.html and precaches lazy _astro chunks in sw.js', () => {
    const indexHtmlPath = join(distDirPath, 'index.html');
    if (!existsSync(indexHtmlPath)) {
      return;
    }

    const indexHtml = readFileSync(indexHtmlPath, 'utf8');
    assert.doesNotMatch(indexHtml, /guide-item-card/, 'Expected zero .guide-item-card in initial dist/index.html');
    assert.doesNotMatch(indexHtml, /guide-boss-card/, 'Expected zero .guide-boss-card in initial dist/index.html');
    assert.doesNotMatch(indexHtml, /guide-cue-card/, 'Expected zero .guide-cue-card in initial dist/index.html');
    assert.doesNotMatch(indexHtml, /guideDrawer[^"']*\.css/, 'Expected dist/index.html to omit drawer stylesheet link');

    const astroDir = join(distDirPath, '_astro');
    const astroFiles = readdirSync(astroDir);
    const indexCssFile = astroFiles.find((f) => /^index\.[^.]+\.css$/.test(f));
    const lazyCssFile = astroFiles.find((f) => /^guideDrawer\.[^.]+\.css$/.test(f));
    const lazyJsFile = astroFiles.find((f) => /^guideDrawerLazy\.[^.]+\.js$/.test(f));

    assert.ok(indexCssFile, 'Expected index.*.css in dist/_astro');
    assert.ok(lazyCssFile, 'Expected lazy guideDrawer.*.css in dist/_astro');
    assert.ok(lazyJsFile, 'Expected lazy guideDrawerLazy.*.js in dist/_astro');

    const indexCss = readFileSync(join(astroDir, indexCssFile), 'utf8');
    assert.doesNotMatch(indexCss, /\.guide-drawer-dialog/, 'Expected dist/_astro/index.*.css to omit GuideDrawer CSS');

    const swPath = join(distDirPath, 'sw.js');
    assert.ok(existsSync(swPath), 'Expected dist/sw.js to exist');
    const swSource = readFileSync(swPath, 'utf8');
    assert.ok(swSource.includes(`/Tradams/_astro/${lazyCssFile}`), 'Expected sw.js to precache lazy guideDrawer CSS');
    assert.ok(swSource.includes(`/Tradams/_astro/${lazyJsFile}`), 'Expected sw.js to precache lazy guideDrawerLazy JS');
  });

  it('provides localized ES and EN status messages for GuideDrawer load error and cancellation', () => {
    assert.equal(
      t('guide.loadErrorAnnounce', 'es'),
      'No se pudo cargar la guía de objetos y jefes. Inténtalo de nuevo.',
    );
    assert.equal(
      t('guide.loadErrorAnnounce', 'en'),
      'Could not load the items and bosses guide. Please try again.',
    );
    assert.equal(t('guide.loadCancelledAnnounce', 'es'), 'Carga de la guía cancelada.');
    assert.equal(t('guide.loadCancelledAnnounce', 'en'), 'Guide loading cancelled.');
  });

  it('tracks loading state, cancellation, focus preservation, and error announcements in index.astro', () => {
    const indexSource = readFileSync(indexAstroPath, 'utf8');

    assert.match(
      indexSource,
      /const guideOverlayLoader = createLazyOverlayLoader<GuideDrawerController,\s*HTMLElement>\(\{/,
      'Expected guideOverlayLoader to use shared createLazyOverlayLoader',
    );
    assert.match(
      indexSource,
      /busyTarget:\s*guideBtn,/,
      'Expected guideOverlayLoader to manage aria-busy on guideBtn',
    );
    assert.match(
      indexSource,
      /checkFocusShift:\s*true,/,
      'Expected guideOverlayLoader to guard against focus shift while loading',
    );
    assert.match(
      indexSource,
      /function cancelPendingGuideDrawerOpen\(/,
      'Expected cancelPendingGuideDrawerOpen helper',
    );
    assert.match(
      indexSource,
      /guideOverlayLoader\.handleEscape\(e\)/,
      'Expected capture-phase Escape handling while GuideDrawer is loading',
    );
    assert.match(
      indexSource,
      /announce\(tr\('guide\.loadErrorAnnounce'\)\)/,
      'Expected localized error announcement on GuideDrawer load failure',
    );
    assert.match(
      indexSource,
      /announce\(tr\('guide\.loadCancelledAnnounce'\)\)/,
      'Expected localized cancellation announcement on GuideDrawer load cancel',
    );
  });
});

describe('ensureGuideDrawerStylesheet lazy CSS loader', () => {
  it('rejects on <link> error, removes failed link, and retries cleanly on a subsequent call', async () => {
    const cssUrlLoaderSource = `
      export async function resolve(specifier, context, nextResolve) {
        if (specifier.endsWith('/styles/guideDrawer.css?url')) {
          return { url: 'guide-drawer-css-url:mock', shortCircuit: true };
        }
        if (specifier === './guideDrawerClient') {
          return nextResolve('./guideDrawerClient.ts', context);
        }
        if (specifier === './lazyStylesheet') {
          return nextResolve('./lazyStylesheet.ts', context);
        }
        return nextResolve(specifier, context);
      }
      export async function load(url, context, nextLoad) {
        if (url === 'guide-drawer-css-url:mock') {
          return {
            format: 'module',
            source: "export default '/Tradams/_astro/guideDrawer.test.css';",
            shortCircuit: true,
          };
        }
        return nextLoad(url, context);
      }
    `;
    register(`data:text/javascript,${encodeURIComponent(cssUrlLoaderSource)}`);

    const { ensureGuideDrawerStylesheet } = await import(
      `../src/utils/guideDrawerLazy.ts?test=${Date.now()}`
    );

    const appendedLinks = [];
    const fakeDoc = {
      querySelector(selector) {
        if (selector === 'link[data-guide-drawer-styles]') {
          return appendedLinks.find((link) => link.dataset.guideDrawerStyles === 'true') ?? null;
        }
        return null;
      },
      createElement(tag) {
        assert.equal(tag, 'link');
        const listeners = new Map();
        const link = {
          rel: '',
          href: '',
          dataset: {},
          attrs: new Map(),
          removed: false,
          setAttribute(name, value) {
            this.attrs.set(name, String(value));
            if (name === 'data-guide-drawer-styles') {
              this.dataset.guideDrawerStyles = String(value);
            }
          },
          addEventListener(type, fn) {
            listeners.set(type, fn);
          },
          dispatch(type) {
            listeners.get(type)?.();
          },
          remove() {
            this.removed = true;
            const idx = appendedLinks.indexOf(this);
            if (idx >= 0) appendedLinks.splice(idx, 1);
          },
        };
        return link;
      },
      head: {
        appendChild(link) {
          appendedLinks.push(link);
          return link;
        },
      },
    };

    // First attempt fails with <link> error
    const firstAttempt = ensureGuideDrawerStylesheet(fakeDoc);
    assert.equal(appendedLinks.length, 1);
    const failedLink = appendedLinks[0];
    assert.equal(failedLink.rel, 'stylesheet');
    assert.equal(failedLink.href, '/Tradams/_astro/guideDrawer.test.css');
    assert.equal(failedLink.dataset.guideDrawerStyles, 'true');

    failedLink.dispatch('error');
    await assert.rejects(firstAttempt, /Failed to load GuideDrawer stylesheet/);
    assert.equal(failedLink.removed, true);
    assert.equal(appendedLinks.length, 0);

    // Second attempt retries cleanly and resolves on <link> load
    const secondAttempt = ensureGuideDrawerStylesheet(fakeDoc);
    assert.equal(appendedLinks.length, 1);
    const retryLink = appendedLinks[0];
    retryLink.dispatch('load');
    await secondAttempt;
    assert.equal(retryLink.removed, false);
    assert.equal(appendedLinks.length, 1);

    // Third attempt reuses the resolved cached promise without appending another link
    await ensureGuideDrawerStylesheet(fakeDoc);
    assert.equal(appendedLinks.length, 1);
  });
});
