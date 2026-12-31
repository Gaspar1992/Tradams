import assert from 'node:assert/strict';
import { describe, it } from 'node:test';

import {
  bindPortalDialogController,
  bindRovingTablistController,
} from '../src/utils/portalDialog.ts';

function createFakeFocusable(name, focusLog) {
  return {
    name,
    focus() {
      focusLog.push(name);
    },
  };
}

function createFakeDialog({ supportsShowModal = true, supportsClose = true } = {}) {
  const listeners = new Map();
  const attributes = new Map();
  const calls = [];

  const dialog = {
    open: false,
    attributes,
    calls,
    setAttribute(name, value) {
      attributes.set(name, value);
      calls.push(`setAttribute:${name}=${value}`);
    },
    removeAttribute(name) {
      attributes.delete(name);
      calls.push(`removeAttribute:${name}`);
    },
    addEventListener(type, listener) {
      if (!listeners.has(type)) {
        listeners.set(type, []);
      }
      listeners.get(type).push(listener);
    },
    dispatch(type, event = {}) {
      for (const listener of listeners.get(type) ?? []) {
        listener(event);
      }
    },
  };

  if (supportsShowModal) {
    dialog.showModal = () => {
      dialog.open = true;
      calls.push('showModal');
    };
  }

  if (supportsClose) {
    dialog.close = () => {
      dialog.open = false;
      calls.push('close');
      dialog.dispatch('close');
    };
  }

  return dialog;
}

function createFakeTabButton(tabKey, value, { initialSelected = false } = {}) {
  const listeners = new Map();
  const classes = new Set(initialSelected ? ['active'] : []);
  const attrs = new Map([
    ['aria-selected', initialSelected ? 'true' : 'false'],
    ['tabindex', initialSelected ? '0' : '-1'],
  ]);
  let focusCount = 0;

  return {
    dataset: { [tabKey]: value },
    classes,
    attrs,
    get focusCount() {
      return focusCount;
    },
    classList: {
      toggle(token, force) {
        const next = force === undefined ? !classes.has(token) : Boolean(force);
        if (next) classes.add(token);
        else classes.delete(token);
        return next;
      },
    },
    getAttribute(name) {
      return attrs.get(name) ?? null;
    },
    setAttribute(name, val) {
      attrs.set(name, val);
    },
    addEventListener(type, listener) {
      if (!listeners.has(type)) listeners.set(type, []);
      listeners.get(type).push(listener);
    },
    click() {
      for (const listener of listeners.get('click') ?? []) {
        listener();
      }
    },
    focus() {
      focusCount += 1;
    },
  };
}

function createFakeTablist() {
  const listeners = new Map();
  return {
    addEventListener(type, listener) {
      if (!listeners.has(type)) listeners.set(type, []);
      listeners.get(type).push(listener);
    },
    dispatchKeydown(key) {
      let prevented = false;
      const event = {
        key,
        preventDefault() {
          prevented = true;
        },
      };
      for (const listener of listeners.get('keydown') ?? []) {
        listener(event);
      }
      return { prevented };
    },
  };
}

describe('bindPortalDialogController', () => {
  it('executes open side effects in exact order on showModal() path and resumes auto-pause on close', () => {
    const events = [];
    const focusLog = [];
    const dialog = createFakeDialog({ supportsShowModal: true, supportsClose: true });
    const triggerEl = createFakeFocusable('trigger', focusLog);
    const initialFocusEl = createFakeFocusable('close-btn', focusLog);

    let modalAutoPaused = false;
    const resumeCalls = [];

    const controller = bindPortalDialogController({
      dialog,
      fallbackFocusEl: triggerEl,
      initialFocusEl,
      getActiveElement: () => triggerEl,
      onBeforeOpen: () => events.push('onBeforeOpen'),
      releaseSyntheticKeys: () => events.push('releaseSyntheticKeys'),
      releaseVirtualGamepadKeys: () => events.push('releaseVirtualGamepadKeys'),
      stopGamepadLoop: () => events.push('stopGamepadLoop'),
      requestAutoPause: () => {
        modalAutoPaused = true;
        events.push('requestAutoPause');
      },
      onBeforeShow: () => {
        assert.equal(modalAutoPaused, true, 'Expected onBeforeShow to run after requestAutoPause');
        assert.equal(dialog.open, false, 'Expected onBeforeShow to run before showModal()');
        events.push('onBeforeShow');
      },
      onAfterOpen: () => events.push('onAfterOpen'),
      onClose: () => {
        events.push('onClose');
        return { announceResume: false };
      },
      isModalAutoPaused: () => modalAutoPaused,
      resumeFromAutoPause: (opts) => {
        resumeCalls.push(opts);
        modalAutoPaused = false;
      },
    });

    assert.equal(controller.isOpen(), false);
    controller.open();

    assert.equal(controller.isOpen(), true);
    assert.equal(dialog.open, true);
    assert.deepEqual(events, [
      'onBeforeOpen',
      'releaseSyntheticKeys',
      'releaseVirtualGamepadKeys',
      'stopGamepadLoop',
      'requestAutoPause',
      'onBeforeShow',
      'onAfterOpen',
    ]);
    assert.deepEqual(dialog.calls, ['showModal']);
    assert.deepEqual(focusLog, ['close-btn']);

    // Re-opening while already open is a no-op.
    controller.open();
    assert.deepEqual(dialog.calls, ['showModal']);

    controller.close();
    assert.equal(controller.isOpen(), false);
    assert.equal(dialog.open, false);
    assert.deepEqual(dialog.calls, ['showModal', 'close']);
    assert.deepEqual(resumeCalls, [{ focusCanvas: true, announceResume: false }]);
    assert.deepEqual(focusLog, ['close-btn']);
  });

  it('supports attribute fallback and Escape fallback when showModal()/close() are unavailable', () => {
    const focusLog = [];
    const dialog = createFakeDialog({ supportsShowModal: false, supportsClose: false });
    const activeEl = createFakeFocusable('active-trigger', focusLog);
    const fallbackEl = createFakeFocusable('fallback-trigger', focusLog);
    const initialEl = createFakeFocusable('search-input', focusLog);

    let ensureCalls = 0;
    let stopCalls = 0;

    const controller = bindPortalDialogController({
      dialog,
      fallbackFocusEl: fallbackEl,
      getInitialFocusTarget: () => initialEl,
      getActiveElement: () => activeEl,
      stopGamepadLoop: () => {
        stopCalls += 1;
      },
      isModalAutoPaused: () => false,
      canPollGamepad: () => true,
      ensureGamepadLoop: () => {
        ensureCalls += 1;
      },
    });

    controller.open();
    assert.equal(controller.isOpen(), true);
    assert.equal(dialog.attributes.get('open'), '');
    assert.deepEqual(focusLog, ['search-input']);
    assert.equal(stopCalls, 1);

    // Non-Escape key does nothing.
    let preventedOther = false;
    assert.equal(
      controller.handleEscapeFallback({
        key: 'Enter',
        preventDefault() {
          preventedOther = true;
        },
      }),
      false,
    );
    assert.equal(preventedOther, false);
    assert.equal(controller.isOpen(), true);

    // Escape closes via removeAttribute('open') and restores captured activeElement focus.
    let preventedEsc = false;
    assert.equal(
      controller.handleEscapeFallback({
        key: 'Escape',
        preventDefault() {
          preventedEsc = true;
        },
      }),
      true,
    );
    assert.equal(preventedEsc, true);
    assert.equal(controller.isOpen(), false);
    assert.equal(dialog.attributes.has('open'), false);
    assert.deepEqual(focusLog, ['search-input', 'active-trigger']);
    assert.equal(ensureCalls, 1);
  });

  it('ignores Escape fallback when native showModal() is available', () => {
    const dialog = createFakeDialog({ supportsShowModal: true, supportsClose: true });
    const controller = bindPortalDialogController({ dialog });

    controller.open();
    let prevented = false;
    const handled = controller.handleEscapeFallback({
      key: 'Escape',
      preventDefault() {
        prevented = true;
      },
    });

    assert.equal(handled, false);
    assert.equal(prevented, false);
    assert.equal(controller.isOpen(), true);
  });

  it('respects mutual exclusion guard, backdrop dismissal, cancel guard, and trigger/fallback focus restoration', () => {
    const focusLog = [];
    const dialog = createFakeDialog({ supportsShowModal: true, supportsClose: true });
    const fallbackEl = createFakeFocusable('btn-guide', focusLog);
    const navLinkEl = createFakeFocusable('nav-guide', focusLog);

    let blocked = true;
    let blockCancel = true;
    let stopCalls = 0;

    const controller = bindPortalDialogController({
      dialog,
      fallbackFocusEl: fallbackEl,
      isBlocked: () => blocked,
      shouldPreventCancel: () => blockCancel,
      isModalAutoPaused: () => false,
      canPollGamepad: () => false,
      stopGamepadLoop: () => {
        stopCalls += 1;
      },
    });

    // Blocked while another overlay is open.
    controller.open(navLinkEl);
    assert.equal(controller.isOpen(), false);
    assert.deepEqual(dialog.calls, []);

    blocked = false;
    controller.open(navLinkEl);
    assert.equal(controller.isOpen(), true);
    assert.equal(stopCalls, 1);

    // Cancel event prevented while guard returns true.
    let cancelPrevented = false;
    dialog.dispatch('cancel', {
      preventDefault() {
        cancelPrevented = true;
      },
    });
    assert.equal(cancelPrevented, true);

    // Cancel event allowed once guard returns false.
    blockCancel = false;
    let secondCancelPrevented = false;
    dialog.dispatch('cancel', {
      preventDefault() {
        secondCancelPrevented = true;
      },
    });
    assert.equal(secondCancelPrevented, false);

    // Clicking an inner child element does not dismiss the dialog.
    dialog.dispatch('click', { target: { inner: true } });
    assert.equal(controller.isOpen(), true);

    // Clicking the dialog backdrop dismisses it and restores trigger focus.
    dialog.dispatch('click', { target: dialog });
    assert.equal(controller.isOpen(), false);
    assert.deepEqual(focusLog, ['nav-guide']);
    assert.equal(stopCalls, 2);

    // Opening without trigger or activeElement falls back to fallbackFocusEl on close.
    controller.open();
    controller.close();
    assert.deepEqual(focusLog, ['nav-guide', 'btn-guide']);
  });

  it('calls resumeFromAutoPause with { focusCanvas: true } when onClose returns void', () => {
    const dialog = createFakeDialog({ supportsShowModal: true, supportsClose: true });
    const resumeCalls = [];

    const controller = bindPortalDialogController({
      dialog,
      isModalAutoPaused: () => true,
      resumeFromAutoPause: (opts) => resumeCalls.push(opts),
    });

    controller.open();
    controller.close();

    assert.deepEqual(resumeCalls, [{ focusCanvas: true }]);
  });

  it('skips resumeFromAutoPause, focus restoration, and gamepad loop restart when onClose returns { skipRestore: true }', () => {
    const focusLog = [];
    const dialog = createFakeDialog({ supportsShowModal: true, supportsClose: true });
    const triggerEl = createFakeFocusable('btn-restart', focusLog);
    const cancelBtn = createFakeFocusable('btn-restart-cancel', focusLog);

    let modalAutoPaused = false;
    let resumeCalls = 0;
    let ensureCalls = 0;
    let stopCalls = 0;
    let onCloseCalls = 0;

    const controller = bindPortalDialogController({
      dialog,
      fallbackFocusEl: triggerEl,
      initialFocusEl: cancelBtn,
      getActiveElement: () => triggerEl,
      stopGamepadLoop: () => {
        stopCalls += 1;
      },
      requestAutoPause: () => {
        modalAutoPaused = true;
      },
      onClose: () => {
        onCloseCalls += 1;
        return { skipRestore: true };
      },
      isModalAutoPaused: () => modalAutoPaused,
      resumeFromAutoPause: () => {
        resumeCalls += 1;
        modalAutoPaused = false;
      },
      canPollGamepad: () => true,
      ensureGamepadLoop: () => {
        ensureCalls += 1;
      },
    });

    // Case 1: modal auto-paused (running game -> confirmed restart)
    controller.open();
    assert.equal(controller.isOpen(), true);
    assert.equal(stopCalls, 1);
    assert.deepEqual(focusLog, ['btn-restart-cancel']);

    controller.close();
    assert.equal(controller.isOpen(), false);
    assert.equal(onCloseCalls, 1);
    assert.equal(resumeCalls, 0, 'Expected skipRestore to skip resumeFromAutoPause');
    assert.equal(ensureCalls, 0, 'Expected skipRestore to skip ensureGamepadLoop');
    assert.equal(stopCalls, 1, 'Expected skipRestore not to call stopGamepadLoop again on close');
    assert.deepEqual(focusLog, ['btn-restart-cancel'], 'Expected skipRestore not to restore trigger focus');

    // Case 2: not modal auto-paused (manually paused / focus-paused -> confirmed restart)
    modalAutoPaused = false;
    controller.open();
    modalAutoPaused = false;
    assert.equal(stopCalls, 2);

    controller.close();
    assert.equal(controller.isOpen(), false);
    assert.equal(onCloseCalls, 2);
    assert.equal(resumeCalls, 0);
    assert.equal(ensureCalls, 0);
    assert.equal(stopCalls, 2);
    assert.deepEqual(focusLog, ['btn-restart-cancel', 'btn-restart-cancel']);
  });
});

describe('bindRovingTablistController', () => {
  it('syncs active class, aria-selected, roving tabindex, and panel hidden on click without stealing focus', () => {
    const tabTeclado = createFakeTabButton('tab', 'teclado', { initialSelected: true });
    const tabMando = createFakeTabButton('tab', 'mando');
    const tabTactil = createFakeTabButton('tab', 'tactil');
    const panels = {
      teclado: { hidden: false },
      mando: { hidden: true },
      tactil: { hidden: true },
    };
    const hookOrder = [];

    const controller = bindRovingTablistController({
      tablist: createFakeTablist(),
      tabs: [tabTeclado, tabMando, tabTactil],
      panels,
      tabDatasetKey: 'tab',
      initialTab: 'teclado',
      resolveTab: (raw) => (raw === 'mando' || raw === 'tactil' ? raw : 'teclado'),
      onBeforeSelect: (tab) => hookOrder.push(`before:${tab}`),
      onAfterSelect: (tab) => hookOrder.push(`after:${tab}`),
    });

    assert.equal(controller.getActiveTab(), 'teclado');
    tabMando.click();

    assert.equal(controller.getActiveTab(), 'mando');
    assert.deepEqual(hookOrder, ['before:mando', 'after:mando']);

    assert.equal(tabTeclado.classes.has('active'), false);
    assert.equal(tabTeclado.getAttribute('aria-selected'), 'false');
    assert.equal(tabTeclado.getAttribute('tabindex'), '-1');

    assert.equal(tabMando.classes.has('active'), true);
    assert.equal(tabMando.getAttribute('aria-selected'), 'true');
    assert.equal(tabMando.getAttribute('tabindex'), '0');
    assert.equal(tabMando.focusCount, 0);

    assert.equal(panels.teclado.hidden, true);
    assert.equal(panels.mando.hidden, false);
    assert.equal(panels.tactil.hidden, true);
  });

  it('supports cyclic ArrowRight, ArrowLeft, Home, and End navigation with preventDefault() and focus transfer', () => {
    const tabItems = createFakeTabButton('guideTab', 'items', { initialSelected: true });
    const tabBosses = createFakeTabButton('guideTab', 'bosses');
    const tabHud = createFakeTabButton('guideTab', 'hud');
    const tablist = createFakeTablist();
    const panels = {
      items: { hidden: false },
      bosses: { hidden: true },
      hud: { hidden: true },
    };

    let activeElement = tabItems;
    const controller = bindRovingTablistController({
      tablist,
      tabs: [tabItems, tabBosses, tabHud],
      panels,
      tabDatasetKey: 'guideTab',
      initialTab: 'items',
      resolveTab: (raw) => (raw === 'items' || raw === 'bosses' || raw === 'hud' ? raw : null),
      getActiveElement: () => activeElement,
    });

    // Unrelated key is ignored.
    assert.equal(tablist.dispatchKeydown('Enter').prevented, false);
    assert.equal(controller.getActiveTab(), 'items');

    // ArrowRight: items -> bosses
    assert.equal(tablist.dispatchKeydown('ArrowRight').prevented, true);
    assert.equal(controller.getActiveTab(), 'bosses');
    assert.equal(tabBosses.focusCount, 1);
    assert.equal(panels.bosses.hidden, false);
    assert.equal(panels.items.hidden, true);
    activeElement = tabBosses;

    // ArrowRight: bosses -> hud
    assert.equal(tablist.dispatchKeydown('ArrowRight').prevented, true);
    assert.equal(controller.getActiveTab(), 'hud');
    assert.equal(tabHud.focusCount, 1);
    activeElement = tabHud;

    // ArrowRight wraps: hud -> items
    assert.equal(tablist.dispatchKeydown('ArrowRight').prevented, true);
    assert.equal(controller.getActiveTab(), 'items');
    assert.equal(tabItems.focusCount, 1);
    activeElement = tabItems;

    // ArrowLeft wraps: items -> hud
    assert.equal(tablist.dispatchKeydown('ArrowLeft').prevented, true);
    assert.equal(controller.getActiveTab(), 'hud');
    assert.equal(tabHud.focusCount, 2);
    activeElement = tabHud;

    // Home jumps to first tab
    assert.equal(tablist.dispatchKeydown('Home').prevented, true);
    assert.equal(controller.getActiveTab(), 'items');
    assert.equal(tabItems.focusCount, 2);
    activeElement = tabItems;

    // End jumps to last tab
    assert.equal(tablist.dispatchKeydown('End').prevented, true);
    assert.equal(controller.getActiveTab(), 'hud');
    assert.equal(tabHud.focusCount, 3);
  });
});
