import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { describe, it } from 'node:test';

import {
  buildGuideItemSearchBlob,
  matchesGuideItem,
  shouldInterceptGuideNavClick,
} from '../src/utils/guideDrawer.ts';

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
      /function openGuideDrawer\([\s\S]*?releaseAllSyntheticKeys\(\);[\s\S]*?stopGamepadLoop\(\);[\s\S]*?requestAutoPause\('modal'\);[\s\S]*?guideDrawer\.showModal\(\)/,
      'Expected openGuideDrawer() to release keys, stop gamepad loop, request modal auto-pause, and call showModal()',
    );
    assert.match(
      indexSource,
      /function handleGuideDrawerClosed\(\)[\s\S]*?autoPausedByPortal === 'modal'[\s\S]*?resumeFromAutoPause\(\{ focusCanvas: true \}\)/,
      'Expected handleGuideDrawerClosed() to resume only when autoPausedByPortal === "modal"',
    );
    assert.match(
      indexSource,
      /navGuideLink\?\.addEventListener\('click'[\s\S]*?shouldInterceptGuideNavClick\(e\)[\s\S]*?e\.preventDefault\(\)[\s\S]*?openGuideDrawer\(navGuideLink\)/,
      'Expected unmodified clicks on header Guía link to open drawer without navigation',
    );
    assert.match(
      indexSource,
      /if \(isGuideDrawerOpen\) \{[\s\S]*?return;\s*\}/,
      'Expected capture-phase keydown handler to isolate keystrokes while GuideDrawer is open',
    );
  });
});
