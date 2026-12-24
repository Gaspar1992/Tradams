import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import { describe, it } from 'node:test';

import { verifyDistDirectory } from '../scripts/verify-security.mjs';

const indexSourcePath = new URL('../src/pages/index.astro', import.meta.url).pathname;
const distDirPath = new URL('../dist', import.meta.url).pathname;

describe('click-to-play launch overlay and focus cue', () => {
  const source = readFileSync(indexSourcePath, 'utf8');

  it('preserves the external RVMPlayer CDN script and SRI integrity hash', () => {
    assert.match(source, /src="https:\/\/cdn\.rvmplayer\.org\/rvmplayer\.cpc6128\.0\.1\.1\.min\.js"/);
    assert.match(
      source,
      /integrity="sha384-ER0dSKLmwUDvv9BG7ahNkpKukQFsRp\+P\/3qRyEyf0mAE3tc1Esp\/Zt3I8ADpO4LS"/,
    );
    assert.match(source, /crossorigin="anonymous"/);
  });

  it('renders Spanish click-to-play launch overlay with key hints and boot progressbar', () => {
    assert.match(source, /id="launch-overlay"/);
    assert.match(source, /id="btn-launch-cpc"/);
    assert.match(source, /Jugar en CPC 6128/);
    assert.match(source, /WASD/);
    assert.match(source, /SPACE/);
    assert.match(source, /<kbd>E<\/kbd>/);
    assert.match(source, /<kbd>Q<\/kbd>/);
    assert.match(source, /role="progressbar"/);
    assert.match(source, /Iniciando Amstrad CPC 6128\.\.\./);
  });

  it('does not auto-boot RVMPlayer on DOMContentLoaded and keeps 400-frame warp startup', () => {
    assert.doesNotMatch(source, /addEventListener\('DOMContentLoaded',\s*bootEmulator\)/);
    assert.match(source, /addEventListener\('DOMContentLoaded',\s*initStage\)/);
    assert.match(source, /const WARP_FRAMES = 50 \* 8;/);
    assert.match(source, /warpFrames:\s*WARP_FRAMES/);
  });

  it('defines stage :focus-within styling and inset canvas focus outline', () => {
    assert.match(source, /\.stage:focus-within\s*\{/);
    assert.match(source, /#cpc-screen :global\(canvas:focus\)/);
    assert.match(source, /outline-offset:\s*-2px/);
  });

  it('uses CSS grid flow on .stage and relative positioning on .launch-overlay to prevent reflow clipping', () => {
    const stageBlock = source.match(/\.stage\s*\{[^}]*\}/)?.[0] ?? '';
    const screenBlock = source.match(/#cpc-screen\s*\{[^}]*\}/)?.[0] ?? '';
    const overlayBlock = source.match(/\.launch-overlay\s*\{[^}]*\}/)?.[0] ?? '';

    assert.match(stageBlock, /display:\s*grid;/);
    assert.match(screenBlock, /grid-area:\s*1\s*\/\s*1;/);
    assert.match(overlayBlock, /grid-area:\s*1\s*\/\s*1;/);
    assert.match(overlayBlock, /position:\s*relative;/);
    assert.doesNotMatch(overlayBlock, /position:\s*absolute;/);
  });

  it('constrains mounted .rvmLogo and its image responsively inside #cpc-screen', () => {
    const logoBlock = source.match(/#cpc-screen :global\(\.rvmLogo\)\s*\{[^}]*\}/)?.[0] ?? '';
    const logoImgBlock = source.match(/#cpc-screen :global\(\.rvmLogo img\)\s*\{[^}]*\}/)?.[0] ?? '';
    const logoPBlock = source.match(/#cpc-screen :global\(\.rvmLogo p\)\s*\{[^}]*\}/)?.[0] ?? '';

    assert.match(logoBlock, /max-height:\s*calc\(100%\s*-\s*16px\);/);
    assert.match(logoBlock, /max-width:\s*calc\(100%\s*-\s*16px\);/);
    assert.match(logoBlock, /padding:\s*clamp\(10px,\s*3vw,\s*30px\);/);
    assert.match(logoImgBlock, /width:\s*clamp\(64px,\s*24vw,\s*200px\);/);
    assert.match(logoImgBlock, /max-height:\s*100%;/);
    assert.match(logoImgBlock, /object-fit:\s*contain;/);
    assert.match(logoPBlock, /font-size:\s*clamp\(0\.75rem,\s*2\.5vw,\s*1rem\);/);
  });

  it('passes security verification on built dist directory when present', () => {
    if (!existsSync(distDirPath)) return;
    const result = verifyDistDirectory(distDirPath);
    assert.equal(result.ok, true, `Security verification failed: ${result.errors.join('; ')}`);
  });
});
