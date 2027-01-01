import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { describe, it } from 'node:test';

import {
  DEFAULT_EMULATOR_LAUNCH_LABEL,
  buildAccessibleName,
  buildEmulatorLaunchLabel,
  buildKeycapAccessibleName,
  normalizeVisibleText,
} from '../src/utils/controlsA11y.ts';
import {
  ACTIONS,
  DEFAULT_GAMEPAD_BINDINGS,
  KEYBOARD_PRESETS,
  formatGamepadButton,
  formatKeyLabel,
  getActionLabel,
} from '../src/utils/controlsConfig.ts';
import { t } from '../src/utils/i18n.ts';

const controlsModalPath = new URL('../src/components/ControlsModal.astro', import.meta.url).pathname;
const indexAstroPath = new URL('../src/pages/index.astro', import.meta.url).pathname;

describe('controlsA11y shared accessible-name helpers', () => {
  it('normalizes multiline and repeated whitespace in visible labels', () => {
    assert.equal(normalizeVisibleText('  SPACE \n\t Disparar  '), 'SPACE Disparar');
    assert.equal(normalizeVisibleText('   '), '');
    assert.equal(normalizeVisibleText(null), '');
    assert.equal(normalizeVisibleText(undefined), '');
  });

  it('places visible label text at the start of expanded accessible names (WCAG 2.5.3 G208)', () => {
    assert.equal(
      buildAccessibleName('SPACE', 'Cambiar tecla para Disparar'),
      'SPACE — Cambiar tecla para Disparar',
    );
    assert.equal(buildAccessibleName('  ', 'Solo descripción'), 'Solo descripción');
    assert.equal(buildAccessibleName('SPACE', ''), 'SPACE');
    assert.equal(
      buildAccessibleName('Iniciar emulador Amstrad CPC 6128', 'Iniciar emulador Amstrad CPC 6128'),
      'Iniciar emulador Amstrad CPC 6128',
    );
  });

  it('formats keyboard and gamepad keycap accessible names for both idle and capture states', () => {
    for (const action of ACTIONS) {
      const keyLabel = formatKeyLabel(KEYBOARD_PRESETS.qwerty[action.id]);
      const kbIdle = buildKeycapAccessibleName({
        visibleText: keyLabel,
        actionLabel: action.label,
        inputType: 'keyboard',
      });
      assert.equal(kbIdle.startsWith(keyLabel), true);
      assert.match(kbIdle, new RegExp(action.label));

      const kbCapture = buildKeycapAccessibleName({
        visibleText: 'Pulsa tecla...',
        actionLabel: action.label,
        inputType: 'keyboard',
        isCapturing: true,
      });
      assert.equal(kbCapture.startsWith('Pulsa tecla...'), true);
      assert.match(kbCapture, new RegExp(action.label));

      const gpLabel = formatGamepadButton(DEFAULT_GAMEPAD_BINDINGS[action.id]);
      const gpIdle = buildKeycapAccessibleName({
        visibleText: gpLabel,
        actionLabel: action.label,
        inputType: 'gamepad',
      });
      assert.equal(gpIdle.startsWith(gpLabel), true);
      assert.match(gpIdle, new RegExp(action.label));

      const gpCapture = buildKeycapAccessibleName({
        visibleText: 'Pulsa botón...',
        actionLabel: action.label,
        inputType: 'gamepad',
        isCapturing: true,
      });
      assert.equal(gpCapture.startsWith('Pulsa botón...'), true);
      assert.match(gpCapture, new RegExp(action.label));
    }
  });

  it('formats English keyboard and gamepad keycap accessible names for both idle and capture states', () => {
    const kbPrompt = t('modal.captureKeyPrompt', 'en');
    const gpPrompt = t('modal.captureButtonPrompt', 'en');
    assert.equal(kbPrompt, 'Press key...');
    assert.equal(gpPrompt, 'Press button...');

    for (const action of ACTIONS) {
      const enActionLabel = getActionLabel(action.id, 'en');
      const keyLabel = formatKeyLabel(KEYBOARD_PRESETS.qwerty[action.id]);

      const kbIdle = buildKeycapAccessibleName({
        visibleText: keyLabel,
        actionLabel: enActionLabel,
        inputType: 'keyboard',
        locale: 'en',
      });
      assert.equal(kbIdle, `${keyLabel} — Change key for ${enActionLabel}`);
      assert.equal(kbIdle.startsWith(keyLabel), true);

      const kbCapture = buildKeycapAccessibleName({
        visibleText: kbPrompt,
        actionLabel: enActionLabel,
        inputType: 'keyboard',
        isCapturing: true,
        locale: 'en',
      });
      assert.equal(kbCapture, `${kbPrompt} — Waiting for key for ${enActionLabel}`);
      assert.equal(kbCapture.startsWith(kbPrompt), true);

      const gpLabel = formatGamepadButton(DEFAULT_GAMEPAD_BINDINGS[action.id]);
      const gpIdle = buildKeycapAccessibleName({
        visibleText: gpLabel,
        actionLabel: enActionLabel,
        inputType: 'gamepad',
        locale: 'en',
      });
      assert.equal(gpIdle, `${gpLabel} — Change gamepad button for ${enActionLabel}`);
      assert.equal(gpIdle.startsWith(gpLabel), true);

      const gpCapture = buildKeycapAccessibleName({
        visibleText: gpPrompt,
        actionLabel: enActionLabel,
        inputType: 'gamepad',
        isCapturing: true,
        locale: 'en',
      });
      assert.equal(gpCapture, `${gpPrompt} — Waiting for gamepad button for ${enActionLabel}`);
      assert.equal(gpCapture.startsWith(gpPrompt), true);
    }
  });

  it('prefixes .rvmLogo visible text before the emulator launch description and falls back when empty', () => {
    assert.equal(
      buildEmulatorLaunchLabel('  Retro Virtual Machine\nClick to start '),
      `Retro Virtual Machine Click to start — ${DEFAULT_EMULATOR_LAUNCH_LABEL}`,
    );
    assert.equal(buildEmulatorLaunchLabel(''), DEFAULT_EMULATOR_LAUNCH_LABEL);
    assert.equal(buildEmulatorLaunchLabel('   \n\t '), DEFAULT_EMULATOR_LAUNCH_LABEL);
    assert.equal(buildEmulatorLaunchLabel(null), DEFAULT_EMULATOR_LAUNCH_LABEL);

    const enLaunchLabel = t('emu.launchLabel', 'en');
    assert.equal(
      buildEmulatorLaunchLabel('CLICK TO PLAY', enLaunchLabel),
      `CLICK TO PLAY — ${enLaunchLabel}`,
    );
    assert.equal(buildEmulatorLaunchLabel('', enLaunchLabel), enLaunchLabel);
  });
});

describe('ControlsModal and index.astro accessibility contracts', () => {
  it('keeps #controls-feedback permanently mounted with status semantics and CSS empty state', () => {
    const modalSource = readFileSync(controlsModalPath, 'utf8');
    const modalCssPath = new URL('../src/styles/controlsModal.css', import.meta.url).pathname;
    const modalCssSource = readFileSync(modalCssPath, 'utf8');

    assert.match(
      modalSource,
      /<p[\s\S]*?id="controls-feedback"[\s\S]*?role="status"[\s\S]*?aria-live="polite"[\s\S]*?aria-atomic="true"[\s\S]*?>/,
      'Expected #controls-feedback with role="status", aria-live="polite", and aria-atomic="true"',
    );
    assert.doesNotMatch(
      modalSource,
      /<p[^>]*id="controls-feedback"[^>]*\bhidden\b/,
      'Expected #controls-feedback not to use the hidden attribute',
    );
    assert.match(
      modalCssSource,
      /\.controls-feedback:empty\s*\{/,
      'Expected .controls-feedback:empty visual collapse style in controlsModal.css',
    );
    assert.doesNotMatch(
      modalCssSource,
      /\.controls-feedback\[hidden\]/,
      'Expected .controls-feedback[hidden] rule to be removed',
    );
  });

  it('sets initial aria-pressed="false" and shared accessible-name helper on ControlsModal keycap buttons', () => {
    const modalSource = readFileSync(controlsModalPath, 'utf8');

    assert.match(modalSource, /import\s*\{\s*buildKeycapAccessibleName\s*\}\s*from\s*'\.\.\/utils\/controlsA11y'/);
    assert.equal(
      (modalSource.match(/class="keycap-btn"[\s\S]*?aria-pressed="false"/g) ?? []).length,
      2,
      'Expected both keyboard and gamepad .keycap-btn templates to expose initial aria-pressed="false"',
    );
    assert.doesNotMatch(
      modalSource,
      /aria-label=\{`Cambiar (?:tecla|botón de mando) para /,
      'Expected static mismatching aria-label templates to be removed from ControlsModal.astro',
    );
  });

  it('derives virtual gamepad action button names natively and keeps supplemental descriptions via aria-describedby', () => {
    const indexSource = readFileSync(indexAstroPath, 'utf8');
    const actionPadMatch = indexSource.match(/<div class="action-pad"[\s\S]*?<\/section>/);
    assert.ok(actionPadMatch, 'Expected .action-pad section in index.astro');
    const actionSection = actionPadMatch[0];

    const allButtons = actionSection.match(/<button[\s\S]*?<\/button>/g) ?? [];
    const aimButtons = allButtons.filter((btn) => /\bdata-aim-key=/.test(btn));
    const actionButtons = allButtons.filter((btn) => !/\bdata-aim-key=/.test(btn));

    assert.equal(aimButtons.length, 4, 'Expected 4 aim pad directional buttons in #virtual-gamepad');
    for (const btn of aimButtons) {
      assert.match(
        btn,
        /\baria-label="[^"]+"/,
        `Expected icon-only aim pad button to expose an accessible aria-label: ${btn}`,
      );
    }

    assert.equal(actionButtons.length, 6, 'Expected 6 action buttons in #virtual-gamepad');
    for (const btn of actionButtons) {
      assert.doesNotMatch(
        btn,
        /\baria-label=/,
        `Expected virtual gamepad action button to derive its name from visible spans instead of aria-label: ${btn}`,
      );
    }

    for (const id of ['vgp-desc-e', 'vgp-desc-q', 'vgp-desc-escape', 'vgp-desc-c']) {
      assert.match(actionSection, new RegExp(`aria-describedby="${id}"`));
      assert.match(actionSection, new RegExp(`id="${id}"\\s+class="sr-only"`));
    }
  });

  it('syncs aria-pressed, aria-label, always-mounted feedback, capture announcements, and .rvmLogo label in index.astro', () => {
    const indexSource = readFileSync(indexAstroPath, 'utf8');

    assert.match(
      indexSource,
      /import\s*\{\s*buildEmulatorLaunchLabel,\s*buildKeycapAccessibleName\s*\}\s*from\s*'\.\.\/utils\/controlsA11y'/,
    );
    assert.match(
      indexSource,
      /buildEmulatorLaunchLabel\(logo\.textContent,\s*tr\('emu\.launchLabel'\)\)/,
      'Expected patchEmulatorA11y to compute .rvmLogo aria-label via buildEmulatorLaunchLabel with localized fallback',
    );
    assert.doesNotMatch(
      indexSource,
      /feedbackEl\.hidden\s*=/,
      'Expected setFeedback not to toggle feedbackEl.hidden',
    );
    assert.match(
      indexSource,
      /btn\.setAttribute\('aria-pressed',\s*isCapturing \? 'true' : 'false'\)/,
      'Expected renderModalState to update aria-pressed on .keycap-btn controls',
    );
    assert.match(
      indexSource,
      /buildKeycapAccessibleName\(\{[\s\S]*?locale:\s*currentLocale,[\s\S]*?\}\)/,
      'Expected renderKeycapButtons to pass locale: currentLocale into buildKeycapAccessibleName',
    );
    assert.match(
      indexSource,
      /tr\('modal\.captureKeyPrompt'\)/,
      'Expected renderModalState to use localized keyboard capture prompt',
    );
    assert.match(
      indexSource,
      /tr\('modal\.captureButtonPrompt'\)/,
      'Expected renderModalState to use localized gamepad capture prompt',
    );
    assert.match(
      indexSource,
      /announce\(tr\('modal\.cancelKeyCaptureAnnounce',\s*\{\s*action:\s*actionLabel\s*\}\)\)/,
      'Expected keyboard capture cancel handler to call announce() with localized key',
    );
    assert.match(
      indexSource,
      /announce\(tr\('modal\.cancelButtonCaptureAnnounce',\s*\{\s*action:\s*actionLabel\s*\}\)\)/,
      'Expected gamepad capture cancel handler to call announce() with localized key',
    );
    assert.match(
      indexSource,
      /tr\('modal\.cancelKeyAssignment',\s*\{\s*action:\s*cancelledLabel\s*\}\)/,
      'Expected Escape/Tab capture cancel handlers to use localized key',
    );
    assert.match(
      indexSource,
      /tr\('modal\.unbindableKey'\)/,
      'Expected unbindable key handler to use localized key',
    );
  });

  it('keeps the global focus outline and adds a dark contrast backing on .exit-fullscreen-btn:focus-visible', () => {
    const indexSource = readFileSync(indexAstroPath, 'utf8');
    const styleBlockMatch = indexSource.match(/<style>([\s\S]*?)<\/style>/);
    assert.ok(styleBlockMatch, 'Expected <style> block in index.astro');

    const focusRules = Array.from(
      styleBlockMatch[1].matchAll(/([^{}]*\.exit-fullscreen-btn:focus-visible[^{}]*)\{([^}]*)\}/g),
    );
    assert.ok(
      focusRules.length > 0,
      'Expected at least one CSS rule targeting .exit-fullscreen-btn:focus-visible',
    );

    for (const [fullRule, , declarations] of focusRules) {
      assert.doesNotMatch(
        declarations,
        /\boutline\s*:\s*(?:none|0(?:px)?)\b/i,
        `Expected .exit-fullscreen-btn:focus-visible not to suppress the global focus outline: ${fullRule}`,
      );
    }

    assert.match(
      styleBlockMatch[1],
      /\.exit-fullscreen-btn:focus-visible\s*\{[^}]*box-shadow\s*:[^;]*var\(--bg\)[^;]*;/,
      'Expected .exit-fullscreen-btn:focus-visible to apply a dark var(--bg) box-shadow contrast backing',
    );
  });
});
