import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, it } from 'node:test';

const __dirname = dirname(fileURLToPath(import.meta.url));
const repoRoot = resolve(__dirname, '..', '..');
const itemPoolsPath = resolve(repoRoot, 'TradAms', 'src', 'entities', 'item_pools.s');
const guideCatalogPath = resolve(repoRoot, 'web', 'src', 'data', 'guideCatalog.ts');
const guidePagePath = resolve(repoRoot, 'web', 'src', 'pages', 'guide.astro');
const baseLayoutPath = resolve(repoRoot, 'web', 'src', 'layouts', 'BaseLayout.astro');
const indexPagePath = resolve(repoRoot, 'web', 'src', 'pages', 'index.astro');

function parseItemPoolsAsm(src) {
  const items = [];
  const objRegex =
    /^defineObjectAction\s+(\w+)\s*,\s*(\d+)\s*,\s*#\w+\s*,\s*#0x[0-9a-fA-F]+\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(-?\d+)/gm;
  let match;
  while ((match = objRegex.exec(src)) !== null) {
    items.push({
      asmName: match[1],
      id: Number(match[2]),
      affects: Number(match[3]),
      objective: Number(match[4]),
      value: Number(match[5]),
    });
  }

  const banners = new Map();
  const bannerRegex = /^\s*\.db\s+[^;]+;;\s*(\d+):\s*(.+)$/gm;
  while ((match = bannerRegex.exec(src)) !== null) {
    banners.set(Number(match[1]), match[2].trim());
  }

  return { items, banners };
}

function parseCatalogTs(src) {
  const items = [];
  const itemBlockRegex =
    /\{\s*id:\s*(\d+),\s*asmName:\s*'([^']+)',\s*name:\s*'([^']+)',\s*banner:\s*'([^']+)',\s*category:\s*'([^']+)',\s*affects:\s*(\d+),\s*objective:\s*(\d+),\s*value:\s*(-?\d+),/g;
  let match;
  while ((match = itemBlockRegex.exec(src)) !== null) {
    items.push({
      id: Number(match[1]),
      asmName: match[2],
      name: match[3],
      banner: match[4],
      category: match[5],
      affects: Number(match[6]),
      objective: Number(match[7]),
      value: Number(match[8]),
    });
  }
  return items;
}

describe('guideCatalog.ts sync with TradAms/src/entities/item_pools.s', () => {
  it('matches all 40 item descriptors, stat deltas, shot flags, and HUD banners', () => {
    const asmSrc = readFileSync(itemPoolsPath, 'utf8');
    const tsSrc = readFileSync(guideCatalogPath, 'utf8');

    const { items: asmItems, banners: asmBanners } = parseItemPoolsAsm(asmSrc);
    const tsItems = parseCatalogTs(tsSrc);

    assert.equal(asmItems.length, 40, 'Expected 40 items in item_pools.s');
    assert.equal(tsItems.length, 40, 'Expected 40 items in guideCatalog.ts');
    assert.equal(asmBanners.size, 40, 'Expected 40 pickup banners in item_pools.s');

    const tsById = new Map(tsItems.map((item) => [item.id, item]));
    for (const asmItem of asmItems) {
      const tsItem = tsById.get(asmItem.id);
      assert.ok(tsItem, `Missing item ID ${asmItem.id} (${asmItem.asmName}) in guideCatalog.ts`);
      assert.equal(tsItem.asmName, asmItem.asmName, `asmName mismatch for ID ${asmItem.id}`);
      assert.equal(tsItem.affects, asmItem.affects, `affects mismatch for ID ${asmItem.id}`);
      assert.equal(tsItem.objective, asmItem.objective, `objective mismatch for ID ${asmItem.id}`);
      assert.equal(tsItem.value, asmItem.value, `value mismatch for ID ${asmItem.id}`);
      assert.equal(
        tsItem.banner,
        asmBanners.get(asmItem.id),
        `banner mismatch for ID ${asmItem.id}`,
      );
    }
  });

  it('assigns exact pool categories across Base, Tiers 1-4, and Reliquia de Jefe', () => {
    const tsItems = parseCatalogTs(readFileSync(guideCatalogPath, 'utf8'));
    const byCategory = new Map();
    for (const item of tsItems) {
      const ids = byCategory.get(item.category) ?? [];
      ids.push(item.id);
      byCategory.set(item.category, ids);
    }

    assert.deepEqual(byCategory.get('Base'), [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16]);
    assert.deepEqual(byCategory.get('Tier 1'), [17, 18, 19]);
    assert.deepEqual(byCategory.get('Tier 2'), [20, 21, 22]);
    assert.deepEqual(byCategory.get('Tier 3'), [23, 24, 37]);
    assert.deepEqual(byCategory.get('Tier 4'), [38, 39, 40]);
    assert.deepEqual(
      byCategory.get('Reliquia de Jefe'),
      [25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36],
    );
  });

  it('documents all 4 bosses and Q/P/A/B HUD cues and wires navigation links', () => {
    const catalogSrc = readFileSync(guideCatalogPath, 'utf8');
    const guidePageSrc = readFileSync(guidePagePath, 'utf8');
    const layoutSrc = readFileSync(baseLayoutPath, 'utf8');
    const indexSrc = readFileSync(indexPagePath, 'utf8');

    for (const bossName of ['Jumper', 'Burrower', 'Snake', 'Mainframe Overlord']) {
      assert.ok(catalogSrc.includes(`name: '${bossName}'`), `Missing boss ${bossName}`);
    }
    for (const cueKey of ['Q', 'P', 'A', 'B']) {
      assert.ok(catalogSrc.includes(`key: '${cueKey}'`), `Missing HUD cue ${cueKey}`);
    }

    assert.ok(guidePageSrc.includes('id="item-search"'), 'guide.astro missing search input');
    assert.ok(guidePageSrc.includes('class="items-grid"'), 'guide.astro missing items grid');
    assert.ok(
      guidePageSrc.includes('buildGuideItemSearchBlob'),
      'guide.astro must reuse buildGuideItemSearchBlob from guideDrawer.ts',
    );
    assert.ok(
      guidePageSrc.includes('bindGuideFilterController'),
      'guide.astro must reuse bindGuideFilterController from guideDrawer.ts',
    );
    assert.ok(
      !guidePageSrc.includes('guide-filter.js'),
      'guide.astro must not load deprecated guide-filter.js',
    );

    assert.ok(layoutSrc.includes('href={`${base}/guide`}'), 'BaseLayout.astro missing /guide link');
    assert.ok(indexSrc.includes('id="btn-guide"'), 'index.astro toolbar missing #btn-guide drawer trigger');
    const drawerClientSrc = readFileSync(
      resolve(repoRoot, 'web', 'src', 'utils', 'guideDrawerClient.ts'),
      'utf8',
    );
    assert.ok(
      drawerClientSrc.includes('`${base}/guide`') &&
        drawerClientSrc.includes("externalLink.target = '_blank'") &&
        drawerClientSrc.includes("externalLink.rel = 'noopener noreferrer'"),
      'guideDrawerClient.ts missing new-tab /guide link with rel="noopener noreferrer"',
    );
  });

  it('uses accessible control borders, global focus ring, and semantic figure markup on guide.astro', () => {
    const guidePageSrc = readFileSync(guidePagePath, 'utf8');

    const searchInputRule = guidePageSrc.match(/\.search-input\s*\{([^}]*)\}/);
    assert.ok(searchInputRule, 'guide.astro missing .search-input CSS rule');
    assert.match(
      searchInputRule[1],
      /border:\s*1px\s+solid\s+var\(--btn-border\)\s*;/,
      '.search-input must use var(--btn-border) for >=3:1 non-text contrast',
    );

    const filterChipRule = guidePageSrc.match(/\.filter-chip\s*\{([^}]*)\}/);
    assert.ok(filterChipRule, 'guide.astro missing .filter-chip CSS rule');
    assert.match(
      filterChipRule[1],
      /border:\s*1px\s+solid\s+var\(--btn-border\)\s*;/,
      '.filter-chip must use var(--btn-border) for >=3:1 non-text contrast',
    );

    const searchFocusRule = guidePageSrc.match(/\.search-input:focus\s*\{([^}]*)\}/);
    assert.ok(searchFocusRule, 'guide.astro missing .search-input:focus CSS rule');
    assert.match(
      searchFocusRule[1],
      /border-color:\s*var\(--accent\)\s*;/,
      '.search-input:focus should keep border-color: var(--accent) for pointer focus feedback',
    );
    assert.doesNotMatch(
      searchFocusRule[1],
      /\boutline(?:-offset)?\s*:/,
      '.search-input:focus must not override the global :focus-visible outline',
    );

    assert.match(
      guidePageSrc,
      /<figure\s+class="hud-preview"\s+aria-label="[^"]+"/,
      '.hud-preview must use a semantic <figure> element for aria-label',
    );
    assert.match(
      guidePageSrc,
      /<figcaption\s+class="hud-preview-caption">/,
      '.hud-preview-caption must use a semantic <figcaption> element',
    );
    assert.doesNotMatch(
      guidePageSrc,
      /<div\s+class="hud-preview"/,
      '.hud-preview must not use a generic <div>',
    );

    const hudPreviewRule = guidePageSrc.match(/\.hud-preview\s*\{([^}]*)\}/);
    assert.ok(hudPreviewRule, 'guide.astro missing .hud-preview CSS rule');
    assert.match(
      hudPreviewRule[1],
      /margin:\s*0\s*;/,
      '.hud-preview must reset default <figure> margin to 0',
    );
  });
});
