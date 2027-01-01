import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { describe, it } from 'node:test';
import {
  createLazyOverlayLoader,
  hasFocusMovedElsewhere,
} from '../src/utils/lazyOverlayLoader.ts';

const indexAstroPath = new URL('../src/pages/index.astro', import.meta.url).pathname;

function createMockElement(id, children = []) {
  const attrs = new Map();
  return {
    id,
    attrs,
    setAttribute(name, value) {
      attrs.set(name, String(value));
    },
    removeAttribute(name) {
      attrs.delete(name);
    },
    getAttribute(name) {
      return attrs.has(name) ? attrs.get(name) : null;
    },
    contains(other) {
      return children.includes(other);
    },
  };
}

function createDeferred() {
  let resolve;
  let reject;
  const promise = new Promise((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

describe('hasFocusMovedElsewhere', () => {
  it('returns false when focus stays on trigger, a child of trigger, body, or documentElement', () => {
    const childIcon = createMockElement('icon');
    const triggerBtn = createMockElement('btn-controls', [childIcon]);
    const body = createMockElement('body');
    const docEl = createMockElement('html');
    const doc = { body, documentElement: docEl };

    assert.equal(hasFocusMovedElsewhere(triggerBtn, triggerBtn, doc), false);
    assert.equal(hasFocusMovedElsewhere(childIcon, triggerBtn, doc), false);
    assert.equal(hasFocusMovedElsewhere(body, triggerBtn, doc), false);
    assert.equal(hasFocusMovedElsewhere(docEl, triggerBtn, doc), false);
    assert.equal(hasFocusMovedElsewhere(null, triggerBtn, doc), false);
    assert.equal(hasFocusMovedElsewhere(triggerBtn, null, doc), false);
  });

  it('returns true when focus moved to another interactive control', () => {
    const triggerBtn = createMockElement('btn-controls');
    const restartBtn = createMockElement('btn-restart');
    const doc = { body: createMockElement('body'), documentElement: createMockElement('html') };

    assert.equal(hasFocusMovedElsewhere(restartBtn, triggerBtn, doc), true);
  });
});

describe('createLazyOverlayLoader', () => {
  it('sets aria-busy="true" during load, clears it on success, and invokes onSuccess', async () => {
    const triggerBtn = createMockElement('btn-controls');
    const deferred = createDeferred();
    const calls = [];

    const loader = createLazyOverlayLoader({
      busyTarget: triggerBtn,
      load: () => deferred.promise,
      onSuccess: (value, { trigger }) => {
        calls.push({ value, triggerId: trigger?.id ?? null });
      },
    });

    assert.equal(loader.isLoading(), false);
    assert.equal(triggerBtn.getAttribute('aria-busy'), null);

    const pending = loader.trigger(triggerBtn);
    assert.equal(loader.isLoading(), true);
    assert.equal(triggerBtn.getAttribute('aria-busy'), 'true');

    deferred.resolve('loaded');
    const opened = await pending;

    assert.equal(opened, true);
    assert.equal(loader.isLoading(), false);
    assert.equal(triggerBtn.getAttribute('aria-busy'), null);
    assert.deepEqual(calls, [{ value: 'loaded', triggerId: 'btn-controls' }]);
  });

  it('cancels in-flight load on Escape, clears aria-busy, announces cancellation, and ignores stale resolution', async () => {
    const triggerBtn = createMockElement('btn-controls');
    const deferred = createDeferred();
    let successCalls = 0;
    const cancelEvents = [];
    let signalRef = null;

    const loader = createLazyOverlayLoader({
      busyTarget: triggerBtn,
      load: ({ signal }) => {
        signalRef = signal;
        return deferred.promise;
      },
      onSuccess: () => {
        successCalls += 1;
      },
      onCancel: (ctx) => {
        cancelEvents.push(ctx);
      },
    });

    const pending = loader.trigger(triggerBtn);
    assert.equal(loader.isLoading(), true);
    assert.equal(signalRef.isCancelled(), false);

    let prevented = false;
    let stopped = false;
    const nonEscapeHandled = loader.handleEscape({
      key: 'Enter',
      preventDefault: () => {
        prevented = true;
      },
    });
    assert.equal(nonEscapeHandled, false);
    assert.equal(prevented, false);

    const escapeHandled = loader.handleEscape({
      key: 'Escape',
      preventDefault: () => {
        prevented = true;
      },
      stopImmediatePropagation: () => {
        stopped = true;
      },
    });

    assert.equal(escapeHandled, true);
    assert.equal(prevented, true);
    assert.equal(stopped, true);
    assert.equal(loader.isLoading(), false);
    assert.equal(triggerBtn.getAttribute('aria-busy'), null);
    assert.equal(signalRef.isCancelled(), true);
    assert.equal(cancelEvents.length, 1);
    assert.equal(cancelEvents[0].announceCancel, true);

    // Resolving the stale load promise must NOT invoke onSuccess
    deferred.resolve('stale');
    const opened = await pending;
    assert.equal(opened, false);
    assert.equal(successCalls, 0);
  });

  it('cancels in-flight load when re-triggered by default', async () => {
    const triggerBtn = createMockElement('btn-guide');
    const deferred = createDeferred();
    let cancelCount = 0;
    let successCount = 0;

    const loader = createLazyOverlayLoader({
      busyTarget: triggerBtn,
      load: () => deferred.promise,
      onSuccess: () => {
        successCount += 1;
      },
      onCancel: ({ announceCancel }) => {
        if (announceCancel) cancelCount += 1;
      },
    });

    const first = loader.trigger(triggerBtn);
    assert.equal(loader.isLoading(), true);

    const second = await loader.trigger(triggerBtn);
    assert.equal(second, false);
    assert.equal(loader.isLoading(), false);
    assert.equal(triggerBtn.getAttribute('aria-busy'), null);
    assert.equal(cancelCount, 1);

    deferred.resolve('late');
    assert.equal(await first, false);
    assert.equal(successCount, 0);
  });

  it('aborts opening when focus shifts to another control during load', async () => {
    const triggerBtn = createMockElement('btn-controls');
    const restartBtn = createMockElement('btn-restart');
    const doc = {
      activeElement: triggerBtn,
      body: createMockElement('body'),
      documentElement: createMockElement('html'),
    };
    const deferred = createDeferred();
    let successCount = 0;
    const abortReasons = [];

    const loader = createLazyOverlayLoader({
      busyTarget: triggerBtn,
      getDocument: () => doc,
      checkFocusShift: true,
      load: () => deferred.promise,
      onSuccess: () => {
        successCount += 1;
      },
      onAbort: ({ reason }) => {
        abortReasons.push(reason);
      },
    });

    const pending = loader.trigger(triggerBtn);
    assert.equal(triggerBtn.getAttribute('aria-busy'), 'true');

    // User tabs to #btn-restart while CSS is loading
    doc.activeElement = restartBtn;
    deferred.resolve(undefined);

    const opened = await pending;
    assert.equal(opened, false);
    assert.equal(successCount, 0);
    assert.deepEqual(abortReasons, ['focus-moved']);
    assert.equal(triggerBtn.getAttribute('aria-busy'), null);
  });

  it('clears aria-busy, invokes onError, and retries cleanly after a load failure', async () => {
    const triggerBtn = createMockElement('btn-touch-controls');
    let attempt = 0;
    const errors = [];
    let successes = 0;

    const loader = createLazyOverlayLoader({
      busyTarget: triggerBtn,
      load: async () => {
        attempt += 1;
        if (attempt === 1) {
          throw new Error('network aborted');
        }
        return 'ok';
      },
      onSuccess: () => {
        successes += 1;
      },
      onError: (err) => {
        errors.push(err instanceof Error ? err.message : String(err));
      },
    });

    const first = await loader.trigger(triggerBtn);
    assert.equal(first, false);
    assert.equal(loader.isLoading(), false);
    assert.equal(triggerBtn.getAttribute('aria-busy'), null);
    assert.deepEqual(errors, ['network aborted']);
    assert.equal(successes, 0);

    const retry = await loader.trigger(triggerBtn);
    assert.equal(retry, true);
    assert.equal(loader.isLoading(), false);
    assert.equal(triggerBtn.getAttribute('aria-busy'), null);
    assert.equal(successes, 1);
  });

  it('ignores stale rejections after Escape cancellation', async () => {
    const triggerBtn = createMockElement('btn-touch-controls');
    const deferred = createDeferred();
    let errorCalls = 0;

    const loader = createLazyOverlayLoader({
      busyTarget: triggerBtn,
      load: () => deferred.promise,
      onSuccess: () => {},
      onError: () => {
        errorCalls += 1;
      },
    });

    const pending = loader.trigger(triggerBtn);
    loader.cancel({ announceCancel: true });

    deferred.reject(new Error('aborted after cancel'));
    assert.equal(await pending, false);
    assert.equal(errorCalls, 0);
  });

  it('respects isBlocked both before starting and after load resolves', async () => {
    const triggerBtn = createMockElement('btn-controls');
    let blocked = true;
    let loadCalls = 0;
    let successCalls = 0;
    const abortReasons = [];
    const deferred = createDeferred();

    const loader = createLazyOverlayLoader({
      busyTarget: triggerBtn,
      isBlocked: () => blocked,
      load: () => {
        loadCalls += 1;
        return deferred.promise;
      },
      onSuccess: () => {
        successCalls += 1;
      },
      onAbort: ({ reason }) => {
        abortReasons.push(reason);
      },
    });

    assert.equal(await loader.trigger(triggerBtn), false);
    assert.equal(loadCalls, 0);

    blocked = false;
    const pending = loader.trigger(triggerBtn);
    assert.equal(loadCalls, 1);

    // Another dialog opens while loading
    blocked = true;
    deferred.resolve(undefined);

    assert.equal(await pending, false);
    assert.equal(successCalls, 0);
    assert.deepEqual(abortReasons, ['blocked']);
    assert.equal(triggerBtn.getAttribute('aria-busy'), null);
  });
});

describe('index.astro unified lazy overlay loader wiring', () => {
  it('wires Controls modal, Virtual Gamepad, and GuideDrawer through createLazyOverlayLoader and Escape handling', () => {
    const indexSource = readFileSync(indexAstroPath, 'utf8');

    assert.match(indexSource, /from '\.\.\/utils\/lazyOverlayLoader'/);
    assert.match(indexSource, /const controlsOverlayLoader = createLazyOverlayLoader</);
    assert.match(indexSource, /const virtualGamepadOverlayLoader = createLazyOverlayLoader</);
    assert.match(indexSource, /const guideOverlayLoader = createLazyOverlayLoader</);
    assert.match(indexSource, /controlsOverlayLoader\.handleEscape\(e\)/);
    assert.match(indexSource, /virtualGamepadOverlayLoader\.handleEscape\(e\)/);
    assert.match(indexSource, /guideOverlayLoader\.handleEscape\(e\)/);
    assert.match(indexSource, /announce\(tr\('modal\.loadErrorAnnounce'\)\)/);
    assert.match(indexSource, /announce\(tr\('modal\.loadCancelledAnnounce'\)\)/);
    assert.match(indexSource, /announce\(tr\('vpad\.loadErrorAnnounce'\)\)/);
    assert.match(indexSource, /announce\(tr\('vpad\.loadCancelledAnnounce'\)\)/);
  });
});
