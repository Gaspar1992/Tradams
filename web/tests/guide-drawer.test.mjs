import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { describe, it } from 'node:test';

import {
  bindGuideFilterController,
  buildGuideItemSearchBlob,
  matchesGuideItem,
  shouldInterceptGuideNavClick,
} from '../src/utils/guideDrawer.ts';
import { t } from '../src/utils/i18n.ts';

const guideDrawerPath = new URL('../src/components/GuideDrawer.astro', import.meta.url).pathname;
const indexAstroPath = new URL('../src/pages/index.astro', import.meta.url).pathname;
const baseLayoutPath = new URL('../src/layouts/BaseLayout.astro', import.meta.url).pathname;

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
  it('renders native <dialog> drawer with tabs, search, category chips, external link, and 44px touch targets', () => {
    const drawerSource = readFileSync(guideDrawerPath, 'utf8');

    assert.match(
      drawerSource,
      /<dialog\s+id="guide-drawer"\s+class="guide-drawer-dialog"\s+aria-labelledby="guide-drawer-title"\s*>/,
      'Expected native <dialog id="guide-drawer">',
    );
    assert.doesNotMatch(
      drawerSource,
      /role="dialog"/,
      'Expected no redundant role="dialog" on native <dialog>',
    );
    assert.match(
      drawerSource,
      /href=\{`\$\{base\}\/guide`\}[\s\S]*?target="_blank"[\s\S]*?rel="noopener noreferrer"/,
      'Expected secondary external /guide link with target="_blank" and rel="noopener noreferrer"',
    );
    assert.match(drawerSource, /Abrir en nueva pestaña/, 'Expected external tab link copy');
    assert.match(drawerSource, /id="guide-drawer-search"/, 'Expected search input');
    assert.match(drawerSource, /id="guide-tab-items"[\s\S]*?role="tab"/, 'Expected Items tab');
    assert.match(drawerSource, /id="guide-tab-bosses"[\s\S]*?role="tab"/, 'Expected Bosses tab');
    assert.match(drawerSource, /id="guide-tab-hud"[\s\S]*?role="tab"/, 'Expected HUD cues tab');
    assert.match(drawerSource, /id="guide-drawer-resume-btn"[\s\S]*?Volver al juego/, 'Expected Volver al juego CTA');
    assert.match(drawerSource, /GUIDE_ITEMS\.map/, 'Expected GuideDrawer to render GUIDE_ITEMS');
    assert.match(drawerSource, /GUIDE_CATEGORIES\.map/, 'Expected GuideDrawer to render GUIDE_CATEGORIES');
    assert.match(drawerSource, /GUIDE_BOSSES\.map/, 'Expected GuideDrawer to render GUIDE_BOSSES');
    assert.match(drawerSource, /HUD_CUES\.map/, 'Expected GuideDrawer to render HUD_CUES');
    assert.match(drawerSource, /min-height:\s*44px/, 'Expected 44px minimum touch targets');
  });

  it('meets WCAG 2.2 keyboard scrolling, label-in-name, and non-text contrast requirements', () => {
    const drawerSource = readFileSync(guideDrawerPath, 'utf8');

    assert.match(
      drawerSource,
      /<div[^>]*id="guide-drawer-items-list"[^>]*tabindex="0"[^>]*role="region"[^>]*aria-label="Lista de objetos y reliquias"[^>]*>/,
      'Expected #guide-drawer-items-list to be a keyboard-focusable named region',
    );
    assert.match(
      drawerSource,
      /<section[^>]*id="guide-panel-bosses"[^>]*role="tabpanel"[^>]*aria-labelledby="guide-tab-bosses"[^>]*tabindex="0"[^>]*>/,
      'Expected #guide-panel-bosses to keep role="tabpanel" and have tabindex="0"',
    );
    assert.match(
      drawerSource,
      /<section[^>]*id="guide-panel-hud"[^>]*role="tabpanel"[^>]*aria-labelledby="guide-tab-hud"[^>]*tabindex="0"[^>]*>/,
      'Expected #guide-panel-hud to keep role="tabpanel" and have tabindex="0"',
    );
    assert.match(
      drawerSource,
      /\.guide-scroll-list:focus-visible\s*\{[\s\S]*?outline:\s*2px solid var\(--amber\);[\s\S]*?outline-offset:\s*-2px;[\s\S]*?\}/,
      'Expected .guide-scroll-list:focus-visible to use an inset amber focus ring',
    );
    assert.match(
      drawerSource,
      /<button[^>]*id="guide-drawer-close-btn"[^>]*aria-label="Cerrar guía \(Esc\)"[^>]*>\s*Esc\s*<\/button>/,
      'Expected #guide-drawer-close-btn aria-label to contain visible text "Esc"',
    );
    assert.match(
      drawerSource,
      /\.guide-filter-chip\s*\{[\s\S]*?border:\s*1px solid var\(--btn-border\);[\s\S]*?\}/,
      'Expected .guide-filter-chip to use var(--btn-border) for >= 3:1 border contrast',
    );
    const hudPreviewFigureMatch = drawerSource.match(/<figure[^>]*class="guide-hud-preview"[^>]*>/);
    assert.ok(hudPreviewFigureMatch, 'Expected .guide-hud-preview to render as a semantic <figure> element');
    assert.match(
      hudPreviewFigureMatch[0],
      /aria-label="[^"]+"/,
      'Expected figure.guide-hud-preview to retain aria-label',
    );
    assert.match(
      hudPreviewFigureMatch[0],
      /data-i18n-aria="guide\.hudPreviewAria"/,
      'Expected figure.guide-hud-preview to retain data-i18n-aria="guide.hudPreviewAria"',
    );
    assert.match(
      drawerSource,
      /<figcaption[^>]*class="guide-hud-caption"[^>]*data-i18n="guide\.hudCaption"[^>]*>/,
      'Expected .guide-hud-caption to render as a semantic <figcaption> with data-i18n="guide.hudCaption"',
    );
    assert.match(
      drawerSource,
      /\.guide-hud-preview\s*\{[\s\S]*?margin:\s*0;[\s\S]*?\}/,
      'Expected .guide-hud-preview to neutralize default browser <figure> margin',
    );
  });

  it('wires toolbar button, header link interception, modal auto-pause/resume, and keyboard isolation in index.astro', () => {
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
    assert.match(
      indexSource,
      /const guideTablistController = bindRovingTablistController<'items' \| 'bosses' \| 'hud'>\(\{[\s\S]*?tablist:\s*guideTablist,[\s\S]*?tabs:\s*guideTabBtns,[\s\S]*?panels:\s*guidePanels,[\s\S]*?tabDatasetKey:\s*'guideTab',/,
      'Expected GuideDrawer tablist to delegate tab switching and keyboard navigation to bindRovingTablistController',
    );
    assert.match(
      indexSource,
      /const guideDialog = bindPortalDialogController\(\{[\s\S]*?dialog:\s*guideDrawer,[\s\S]*?releaseSyntheticKeys:\s*releaseAllSyntheticKeys,[\s\S]*?releaseVirtualGamepadKeys:\s*\(\)\s*=>\s*virtualGamepadController\?\.releaseAllKeys\(\),[\s\S]*?stopGamepadLoop,[\s\S]*?requestAutoPause:\s*\(\)\s*=>\s*requestAutoPause\('modal'\),[\s\S]*?isModalAutoPaused:\s*\(\)\s*=>\s*autoPausedByPortal === 'modal',[\s\S]*?resumeFromAutoPause,/,
      'Expected guideDialog to delegate synthetic/virtual key release, gamepad stop, modal auto-pause, and resume to bindPortalDialogController',
    );
    assert.match(
      indexSource,
      /navGuideLink\?\.addEventListener\('click'[\s\S]*?shouldInterceptGuideNavClick\(e\)[\s\S]*?e\.preventDefault\(\)[\s\S]*?guideDialog\.open\(navGuideLink\)/,
      'Expected unmodified clicks on header Guía link to open drawer without navigation',
    );
    assert.match(
      indexSource,
      /if \(guideDialog\.isOpen\(\)\) \{[\s\S]*?guideDialog\.handleEscapeFallback\(e\);[\s\S]*?return;\s*\}/,
      'Expected capture-phase keydown handler to isolate keystrokes while GuideDrawer is open',
    );
  });
});
