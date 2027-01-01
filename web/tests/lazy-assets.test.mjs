import assert from 'node:assert/strict';
import { existsSync, readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, it } from 'node:test';
import { createLazyStylesheetLoader } from '../src/utils/lazyStylesheet.ts';
import { createMockStylesheetDocument } from './helpers/mockStylesheetDocument.mjs';

const indexAstroPath = new URL('../src/pages/index.astro', import.meta.url).pathname;
const controlsModalPath = new URL('../src/components/ControlsModal.astro', import.meta.url).pathname;
const virtualGamepadLazyPath = new URL('../src/utils/virtualGamepadLazy.ts', import.meta.url).pathname;
const controlsModalStylesPath = new URL('../src/utils/controlsModalStyles.ts', import.meta.url).pathname;
const guideDrawerLazyPath = new URL('../src/utils/guideDrawerLazy.ts', import.meta.url).pathname;
const distDirPath = new URL('../dist', import.meta.url).pathname;

describe('createLazyStylesheetLoader', () => {
  it('injects a single <link rel="stylesheet">, deduplicates concurrent loads, and caches success', async () => {
    const { doc, appendedLinks } = createMockStylesheetDocument();
    const ensureStyles = createLazyStylesheetLoader({
      href: '/Tradams/_astro/controlsModal.hash.css',
      dataAttr: 'data-controls-modal-styles',
    });

    const p1 = ensureStyles(doc);
    const p2 = ensureStyles(doc);

    assert.strictEqual(p1, p2, 'Expected concurrent loads to share the same promise');
    assert.equal(appendedLinks.length, 1);
    assert.equal(appendedLinks[0].rel, 'stylesheet');
    assert.equal(appendedLinks[0].href, '/Tradams/_astro/controlsModal.hash.css');
    assert.equal(appendedLinks[0].attrs.get('data-controls-modal-styles'), 'true');

    appendedLinks[0].dispatch('load');
    await Promise.all([p1, p2]);

    await ensureStyles(doc);
    assert.equal(appendedLinks.length, 1, 'Expected cached promise not to inject duplicate <link>');
  });

  it('short-circuits when matching stylesheet link already exists in document', async () => {
    const { doc, appendedLinks } = createMockStylesheetDocument();
    const existing = doc.createElement('link');
    existing.setAttribute('data-virtual-gamepad-styles', 'true');
    doc.head.appendChild(existing);

    const ensureStyles = createLazyStylesheetLoader({
      href: '/Tradams/_astro/virtualGamepad.hash.css',
      dataAttr: 'data-virtual-gamepad-styles',
    });

    await ensureStyles(doc);
    assert.equal(appendedLinks.length, 1, 'Expected existing <link> to be reused');
  });

  it('rejects on <link> error, removes failed <link>, resets cached promise, and allows retry', async () => {
    const { doc, appendedLinks } = createMockStylesheetDocument();
    const ensureStyles = createLazyStylesheetLoader({
      href: '/Tradams/_astro/virtualGamepad.hash.css',
      dataAttr: 'data-virtual-gamepad-styles',
    });

    const firstAttempt = ensureStyles(doc);
    assert.equal(appendedLinks.length, 1);
    appendedLinks[0].dispatch('error');
    await assert.rejects(
      firstAttempt,
      /Failed to load stylesheet: \/Tradams\/_astro\/virtualGamepad\.hash\.css/,
    );

    assert.equal(appendedLinks[0].removed, true, 'Expected failed <link> to be removed');

    const retryAttempt = ensureStyles(doc);
    assert.equal(appendedLinks.length, 2, 'Expected retry after error to inject a fresh <link>');
    appendedLinks[1].dispatch('load');
    await retryAttempt;
    assert.equal(appendedLinks[1].removed, false);
  });

  it('rejects with configured errorMessage on error, removes failed <link>, and allows retry', async () => {
    const { doc, appendedLinks } = createMockStylesheetDocument();
    const ensureStyles = createLazyStylesheetLoader({
      href: '/Tradams/_astro/guideDrawer.hash.css',
      dataAttr: 'data-guide-drawer-styles',
      errorMessage: 'Failed to load GuideDrawer stylesheet',
    });

    const firstAttempt = ensureStyles(doc);
    assert.equal(appendedLinks.length, 1);
    appendedLinks[0].dispatch('error');
    await assert.rejects(firstAttempt, /Failed to load GuideDrawer stylesheet/);

    assert.equal(appendedLinks[0].removed, true, 'Expected failed <link> to be removed');
    assert.equal(doc.querySelector('link[data-guide-drawer-styles]'), null);

    const retryAttempt = ensureStyles(doc);
    assert.equal(appendedLinks.length, 2, 'Expected retry after rejection to inject a fresh <link>');
    appendedLinks[1].dispatch('load');
    await retryAttempt;
    assert.equal(appendedLinks[1].removed, false);

    await ensureStyles(doc);
    assert.equal(appendedLinks.length, 2, 'Expected cached promise after retry not to inject duplicate <link>');
  });
});

describe('Lazy-loading contracts for virtual gamepad, screenshot capture, and controls modal', () => {
  it('excludes static virtualGamepad controller and screenshotCapture imports from index.astro', () => {
    const indexSource = readFileSync(indexAstroPath, 'utf8');
    const modalSource = readFileSync(controlsModalPath, 'utf8');
    const vgpLazySource = readFileSync(virtualGamepadLazyPath, 'utf8');
    const modalStylesSource = readFileSync(controlsModalStylesPath, 'utf8');

    assert.doesNotMatch(
      indexSource,
      /import\s*\{[\s\S]*?\bcreateVirtualGamepadController\b[\s\S]*?\}\s*from\s*'\.\.\/utils\/virtualGamepad'/,
      'Expected index.astro not to statically import createVirtualGamepadController',
    );
    assert.doesNotMatch(
      indexSource,
      /import\s*\{[\s\S]*?\bcaptureWebGLScreenshot\b[\s\S]*?\}\s*from\s*'\.\.\/utils\/screenshotCapture'/,
      'Expected index.astro not to statically import captureWebGLScreenshot',
    );
    assert.match(
      indexSource,
      /import\('\.\.\/utils\/virtualGamepadLazy'\)/,
      'Expected index.astro to dynamically import virtualGamepadLazy',
    );
    assert.match(
      indexSource,
      /import\('\.\.\/utils\/screenshotCapture'\)/,
      'Expected index.astro to dynamically import screenshotCapture',
    );
    assert.match(
      indexSource,
      /\.virtual-gamepad\[hidden\]\s*\{\s*display:\s*none\s*!important;\s*\}/,
      'Expected index.astro to retain minimal .virtual-gamepad[hidden] rule',
    );
    assert.match(
      modalSource,
      /dialog\.controls-modal-dialog:not\(\[open\]\)\s*\{\s*display:\s*none;\s*\}/,
      'Expected ControlsModal.astro to retain minimal closed-state hiding rule',
    );
    assert.match(
      vgpLazySource,
      /\.\.\/styles\/virtualGamepad\.css\?url/,
      'Expected virtualGamepadLazy.ts to import virtualGamepad.css?url',
    );
    assert.match(
      modalStylesSource,
      /\.\.\/styles\/controlsModal\.css\?url/,
      'Expected controlsModalStyles.ts to import controlsModal.css?url',
    );
    const guideDrawerLazySource = readFileSync(guideDrawerLazyPath, 'utf8');
    assert.match(
      guideDrawerLazySource,
      /createLazyStylesheetLoader\(/,
      'Expected guideDrawerLazy.ts to reuse createLazyStylesheetLoader',
    );
    assert.match(
      vgpLazySource,
      /createLazyStylesheetLoader\(/,
      'Expected virtualGamepadLazy.ts to reuse createLazyStylesheetLoader',
    );
    assert.match(
      modalStylesSource,
      /createLazyStylesheetLoader\(/,
      'Expected controlsModalStyles.ts to reuse createLazyStylesheetLoader',
    );
  });

  it('aligns virtual gamepad pre-mount check and lazy controller on getSessionStorage and guards toggleVirtualGamepadLazy', () => {
    const indexSource = readFileSync(indexAstroPath, 'utf8');

    assert.match(
      indexSource,
      /import\s*\{[^}]*\bgetSessionStorage\b[^}]*\}\s*from\s*'\.\.\/utils\/storage'/,
      'Expected index.astro to import getSessionStorage from ../utils/storage',
    );
    assert.match(
      indexSource,
      /const\s+touchPreferenceStorage\s*=\s*getSessionStorage\(\)/,
      'Expected index.astro to resolve shared touchPreferenceStorage via getSessionStorage()',
    );
    assert.match(
      indexSource,
      /createVirtualGamepadController\(\{[\s\S]*?\bstorage:\s*touchPreferenceStorage\b/,
      'Expected ensureVirtualGamepadMounted to pass touchPreferenceStorage to createVirtualGamepadController',
    );
    assert.match(
      indexSource,
      /readTouchPreference\(touchPreferenceStorage\)/,
      'Expected pre-mount check in index.astro to read touch preference from touchPreferenceStorage',
    );
    assert.doesNotMatch(
      indexSource,
      /readTouchPreference\(getLocalStorage\(\)\)/,
      'Expected index.astro not to read touch preference from getLocalStorage()',
    );
    assert.match(
      indexSource,
      /virtualGamepadOverlayLoader\s*=\s*createLazyOverlayLoader[\s\S]*?onSuccess:\s*\(controller\)\s*=>\s*\{\s*if\s*\(controller\s*&&\s*!controller\.isVisible\(\)\)\s*\{\s*controller\.setVisible\(true,\s*\{\s*persist:\s*true,\s*announceChange:\s*true\s*\}\);\s*\}\s*\}/,
      'Expected virtualGamepadOverlayLoader to only show controller when !controller.isVisible()',
    );
    assert.doesNotMatch(
      indexSource,
      /virtualGamepadOverlayLoader\s*=\s*createLazyOverlayLoader[\s\S]*?controller\?\.toggle\(\)/,
      'Expected virtualGamepadOverlayLoader not to call controller?.toggle() unconditionally',
    );
  });

  it('emits separate lazy JS/CSS chunks, excludes optional CSS from index.css, and precaches them in sw.js', () => {
    const indexHtmlPath = join(distDirPath, 'index.html');
    if (!existsSync(indexHtmlPath)) {
      return;
    }

    const indexHtml = readFileSync(indexHtmlPath, 'utf8');
    assert.doesNotMatch(
      indexHtml,
      /virtualGamepad[^"']*\.css/,
      'Expected dist/index.html not to statically link virtualGamepad CSS',
    );
    assert.doesNotMatch(
      indexHtml,
      /controlsModal[^"']*\.css/,
      'Expected dist/index.html not to statically link controlsModal CSS',
    );

    const astroDir = join(distDirPath, '_astro');
    const astroFiles = readdirSync(astroDir);
    const indexCssFile = astroFiles.find((f) => /^index\.[^.]+\.css$/.test(f));
    const vgpCssFile = astroFiles.find((f) => /^virtualGamepad\.[^.]+\.css$/.test(f));
    const modalCssFile = astroFiles.find((f) => /^controlsModal\.[^.]+\.css$/.test(f));
    const vgpJsFile = astroFiles.find((f) => /^virtualGamepadLazy\.[^.]+\.js$/.test(f));
    const screenshotJsFile = astroFiles.find((f) => /^screenshotCapture\.[^.]+\.js$/.test(f));

    assert.ok(indexCssFile, 'Expected index.*.css in dist/_astro');
    assert.ok(vgpCssFile, 'Expected lazy virtualGamepad.*.css in dist/_astro');
    assert.ok(modalCssFile, 'Expected lazy controlsModal.*.css in dist/_astro');
    assert.ok(vgpJsFile, 'Expected lazy virtualGamepadLazy.*.js in dist/_astro');
    assert.ok(screenshotJsFile, 'Expected lazy screenshotCapture.*.js in dist/_astro');

    const indexCss = readFileSync(join(astroDir, indexCssFile), 'utf8');
    assert.doesNotMatch(indexCss, /\.virtual-gamepad-controls/, 'Expected index.css to omit virtual gamepad styles');
    assert.doesNotMatch(indexCss, /\.dpad-ring/, 'Expected index.css to omit D-pad styles');
    assert.doesNotMatch(indexCss, /\.controls-modal-header/, 'Expected index.css to omit controls modal styles');
    assert.doesNotMatch(indexCss, /\.keycap-btn/, 'Expected index.css to omit controls modal keycap styles');
    assert.match(
      indexCss,
      /\.virtual-gamepad(?:\[data-astro-cid-[^\]]+\])?\[hidden\]/,
      'Expected index.css to keep .virtual-gamepad[hidden]',
    );
    assert.match(
      indexCss,
      /dialog(?:\[data-astro-cid-[^\]]+\])?\.controls-modal-dialog(?:\[data-astro-cid-[^\]]+\])?:not\(\[open\]\)/,
      'Expected index.css to keep dialog.controls-modal-dialog:not([open])',
    );

    const swPath = join(distDirPath, 'sw.js');
    assert.ok(existsSync(swPath), 'Expected dist/sw.js to exist');
    const swSource = readFileSync(swPath, 'utf8');
    assert.ok(swSource.includes(`/Tradams/_astro/${vgpCssFile}`), 'Expected sw.js to precache virtualGamepad CSS');
    assert.ok(swSource.includes(`/Tradams/_astro/${modalCssFile}`), 'Expected sw.js to precache controlsModal CSS');
    assert.ok(swSource.includes(`/Tradams/_astro/${vgpJsFile}`), 'Expected sw.js to precache virtualGamepadLazy JS');
    assert.ok(
      swSource.includes(`/Tradams/_astro/${screenshotJsFile}`),
      'Expected sw.js to precache screenshotCapture JS',
    );
  });
});
