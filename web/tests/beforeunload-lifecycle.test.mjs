import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { describe, it } from 'node:test';

const indexAstroPath = new URL('../src/pages/index.astro', import.meta.url).pathname;

function extractFunctionBody(source, fnName) {
  const signatureRe = new RegExp(`function\\s+${fnName}\\s*\\([^)]*\\)\\s*\\{`);
  const match = signatureRe.exec(source);
  assert.ok(match, `Expected function ${fnName}() to be defined in index.astro`);

  let depth = 1;
  let i = match.index + match[0].length;
  while (i < source.length && depth > 0) {
    const ch = source[i];
    if (ch === '{') depth += 1;
    else if (ch === '}') depth -= 1;
    i += 1;
  }
  assert.equal(depth, 0, `Unbalanced braces while parsing function ${fnName}()`);
  return source.slice(match.index, i);
}

describe('beforeunload listener lifecycle for bfcache compatibility', () => {
  const source = readFileSync(indexAstroPath, 'utf8');

  it('does not register an unconditional anonymous beforeunload listener', () => {
    assert.doesNotMatch(
      source,
      /addEventListener\(\s*['"]beforeunload['"]\s*,\s*(?:function\b|\([^)]*\)\s*=>|[A-Za-z_$][\w$]*\s*=>)/,
      'Expected no anonymous beforeunload listener registration',
    );
  });

  it('defines a named handleBeforeUnload handler guarded on sessionActive', () => {
    const handlerBody = extractFunctionBody(source, 'handleBeforeUnload');
    assert.match(handlerBody, /if\s*\(!sessionActive\)\s*return;/);
    assert.match(handlerBody, /event\.preventDefault\(\)/);
    assert.match(handlerBody, /event\.returnValue\s*=\s*['"]['"]/);
  });

  it('pairs addEventListener and removeEventListener on handleBeforeUnload inside setSessionActive', () => {
    const helperBody = extractFunctionBody(source, 'setSessionActive');
    assert.match(helperBody, /if\s*\(sessionActive\s*===\s*active\)\s*return;/);
    assert.match(
      helperBody,
      /window\.addEventListener\(\s*['"]beforeunload['"]\s*,\s*handleBeforeUnload\s*\)/,
    );
    assert.match(
      helperBody,
      /window\.removeEventListener\(\s*['"]beforeunload['"]\s*,\s*handleBeforeUnload\s*\)/,
    );

    const addMatches = source.match(/addEventListener\(\s*['"]beforeunload['"]/g) ?? [];
    const removeMatches = source.match(/removeEventListener\(\s*['"]beforeunload['"]/g) ?? [];
    assert.equal(addMatches.length, 1, 'Expected exactly one beforeunload addEventListener call');
    assert.equal(removeMatches.length, 1, 'Expected exactly one beforeunload removeEventListener call');
  });

  it('routes markSessionActive, executeRestart, and teardownEmulator through setSessionActive', () => {
    const markBody = extractFunctionBody(source, 'markSessionActive');
    assert.match(markBody, /setSessionActive\(\s*true\s*\)/);
    assert.doesNotMatch(markBody, /\bsessionActive\s*=\s*true\b/);

    const restartBody = extractFunctionBody(source, 'executeRestart');
    assert.match(restartBody, /setSessionActive\(\s*false\s*\)/);
    assert.doesNotMatch(restartBody, /\bsessionActive\s*=\s*false\b/);

    const teardownBody = extractFunctionBody(source, 'teardownEmulator');
    assert.match(teardownBody, /setSessionActive\(\s*false\s*\)/);

    assert.match(
      source,
      /window\.addEventListener\(\s*['"]pagehide['"]\s*,\s*\(\)\s*=>\s*\{\s*teardownEmulator\(\);/,
    );
  });

  it('clears pauseReleaseTimer and resets emulatorState in teardownEmulator while preserving booting', () => {
    const teardownBody = extractFunctionBody(source, 'teardownEmulator');
    assert.match(teardownBody, /if\s*\(pauseReleaseTimer\s*!==\s*undefined\)/);
    assert.match(teardownBody, /window\.clearTimeout\(\s*pauseReleaseTimer\s*\)/);
    assert.match(teardownBody, /pauseReleaseTimer\s*=\s*undefined/);
    assert.match(
      teardownBody,
      /if\s*\(emulatorState\s*!==\s*['"]booting['"]\)\s*\{\s*emulatorState\s*=\s*['"]idle['"];\s*\}/,
    );
  });

  it('registers a single unified pagehide listener without calling requestAutoPause', () => {
    const pagehideMatches = source.match(/addEventListener\(\s*['"]pagehide['"]/g) ?? [];
    assert.equal(pagehideMatches.length, 1, 'Expected exactly one pagehide listener in index.astro');

    const pagehideBlockMatch = source.match(
      /window\.addEventListener\(\s*['"]pagehide['"]\s*,\s*\(\)\s*=>\s*\{[\s\S]*?\}\s*\);/,
    );
    assert.ok(pagehideBlockMatch, 'Expected unified pagehide listener block');
    const pagehideBody = pagehideBlockMatch[0];

    assert.doesNotMatch(pagehideBody, /\brequestAutoPause\b/);
    assert.match(pagehideBody, /\bteardownEmulator\(\)/);
    assert.match(pagehideBody, /\bcancelTierRestore\(\)/);
    assert.match(pagehideBody, /\breleaseAllSyntheticKeys\(\)/);
    assert.match(pagehideBody, /\bclearBootTimers\(\)/);
    assert.match(pagehideBody, /\bactiveBootGeneration\s*\+=\s*1|\+\+activeBootGeneration/);
    assert.match(pagehideBody, /\bactiveBootPhaseKey\s*=\s*null/);
    assert.match(pagehideBody, /\bemulatorState\s*=\s*['"]idle['"]/);
    assert.match(pagehideBody, /\bdiskBlobCache\.invalidate\(\)/);
  });

  it('recovers idle launch overlay on BFCache pageshow without duplicating offline indicator listeners', () => {
    const offlineBody = extractFunctionBody(source, 'initOfflineIndicator');
    assert.match(offlineBody, /if\s*\(offlineIndicatorInitialized\)\s*return;/);
    assert.match(offlineBody, /offlineIndicatorInitialized\s*=\s*true;/);

    const resetBody = extractFunctionBody(source, 'resetStageToIdle');
    assert.match(resetBody, /\bclearBootTimers\(\)/);
    assert.match(resetBody, /\bclearAutoPauseState\(\)/);
    assert.match(resetBody, /\bcancelTierRestore\(\)/);
    assert.match(resetBody, /\bactiveRecovery\s*=\s*null/);
    assert.match(resetBody, /screenEl\.innerHTML\s*=\s*['"]['"]/);
    assert.match(resetBody, /\binitStage\(\)/);
    assert.match(resetBody, /\bsyncTierProgressionUi\(\)/);

    const pageshowMatches = source.match(/addEventListener\(\s*['"]pageshow['"]/g) ?? [];
    assert.equal(pageshowMatches.length, 1, 'Expected exactly one pageshow listener in index.astro');

    const pageshowBlockMatch = source.match(
      /window\.addEventListener\(\s*['"]pageshow['"]\s*,\s*\(event\)\s*=>\s*\{[\s\S]*?\}\s*\);/,
    );
    assert.ok(pageshowBlockMatch, 'Expected pageshow listener block');
    const pageshowBody = pageshowBlockMatch[0];
    assert.match(pageshowBody, /if\s*\(!event\.persisted\)\s*return;/);
    assert.match(pageshowBody, /\bresetStageToIdle\(\)/);
  });
});
