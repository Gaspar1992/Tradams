import assert from 'node:assert/strict';
import { describe, it } from 'node:test';

import {
  createDiskBlobCache,
  waitForEmulatorReady,
} from '../src/utils/emulatorBoot.ts';

describe('createDiskBlobCache', () => {
  it('fetches disk once on initial launch, reads Blob, and reuses cached blob URL on restarts', async () => {
    let fetchCount = 0;
    const createdBlobs = [];
    const revokedUrls = [];
    const payload = new Uint8Array([0x4d, 0x56, 0x20, 0x2d]);

    const cache = createDiskBlobCache({
      fetchImpl: async (url) => {
        fetchCount += 1;
        assert.equal(url, '/TradAms.dsk');
        return new Response(payload, { status: 200 });
      },
      createObjectURL: (blob) => {
        createdBlobs.push(blob);
        return `blob:https://tradams.local/disk-${createdBlobs.length}`;
      },
      revokeObjectURL: (url) => {
        revokedUrls.push(url);
      },
    });

    const first = await cache.fetchAndCacheDisk('/TradAms.dsk');
    assert.deepEqual(first, {
      ok: true,
      diskUrl: 'blob:https://tradams.local/disk-1',
      isBlobUrl: true,
      fromCache: false,
    });
    assert.equal(fetchCount, 1);
    assert.equal(createdBlobs.length, 1);
    assert.equal(createdBlobs[0].size, payload.byteLength);

    // Subsequent restarts issue 0 network requests
    const second = await cache.fetchAndCacheDisk('/TradAms.dsk');
    assert.deepEqual(second, {
      ok: true,
      diskUrl: 'blob:https://tradams.local/disk-1',
      isBlobUrl: true,
      fromCache: true,
    });
    assert.equal(fetchCount, 1);
    assert.equal(cache.getCachedUrl('/TradAms.dsk'), 'blob:https://tradams.local/disk-1');

    // Invalidation (e.g. on pagehide) revokes the object URL
    cache.invalidate();
    assert.deepEqual(revokedUrls, ['blob:https://tradams.local/disk-1']);
    assert.equal(cache.getCachedUrl('/TradAms.dsk'), null);

    // Fetching again after invalidation downloads fresh and creates a new blob URL
    const third = await cache.fetchAndCacheDisk('/TradAms.dsk');
    assert.deepEqual(third, {
      ok: true,
      diskUrl: 'blob:https://tradams.local/disk-2',
      isBlobUrl: true,
      fromCache: false,
    });
    assert.equal(fetchCount, 2);
  });

  it('falls back to original dskUrl when URL.createObjectURL throws', async () => {
    let fetchCount = 0;
    const cache = createDiskBlobCache({
      fetchImpl: async () => {
        fetchCount += 1;
        return new Response(new Uint8Array([1, 2, 3]), { status: 200 });
      },
      createObjectURL: () => {
        throw new Error('createObjectURL unavailable');
      },
    });

    const result = await cache.fetchAndCacheDisk('/TradAms.dsk');
    assert.deepEqual(result, {
      ok: true,
      diskUrl: '/TradAms.dsk',
      isBlobUrl: false,
      fromCache: false,
    });
    assert.equal(fetchCount, 1);
    assert.equal(cache.getCachedUrl('/TradAms.dsk'), null);
  });

  it('returns HTTP status on failed disk response and does not cache failures', async () => {
    let attempts = 0;
    const cache = createDiskBlobCache({
      fetchImpl: async () => {
        attempts += 1;
        if (attempts === 1) {
          return new Response('Not Found', { status: 404 });
        }
        return new Response(new Uint8Array([1, 2]), { status: 200 });
      },
      createObjectURL: () => 'blob:https://tradams.local/retry-ok',
    });

    const failed = await cache.fetchAndCacheDisk('/TradAms.dsk');
    assert.deepEqual(failed, { ok: false, status: 404 });
    assert.equal(cache.getCachedUrl('/TradAms.dsk'), null);

    const retried = await cache.fetchAndCacheDisk('/TradAms.dsk');
    assert.equal(retried.ok, true);
    assert.equal(attempts, 2);
  });

  it('returns network error result when fetch rejects or times out', async () => {
    const cache = createDiskBlobCache({
      fetchImpl: async (_url, init) =>
        new Promise((_resolve, reject) => {
          if (init?.signal?.aborted) {
            reject(new Error('aborted'));
            return;
          }
          init?.signal?.addEventListener('abort', () => reject(new Error('aborted')));
        }),
      setTimeoutImpl: (cb) => {
        queueMicrotask(cb);
        return 1;
      },
      clearTimeoutImpl: () => {},
    });

    const result = await cache.fetchAndCacheDisk('/TradAms.dsk', 50);
    assert.deepEqual(result, { ok: false });
  });
});

describe('waitForEmulatorReady', () => {
  it('resolves as soon as canvas mounts and controller.render ticks without waiting for fallback timeout', async () => {
    let hasCanvas = false;
    let observerCallback = null;
    let observerDisconnected = false;
    let timeoutCleared = false;
    const rafQueue = [];
    const milestones = [];
    let origRenderCalls = 0;

    const originalRender = () => {
      origRenderCalls += 1;
    };
    const controller = { render: originalRender };

    const handle = waitForEmulatorReady({
      screenEl: {
        querySelector: (sel) => (sel === 'canvas' && hasCanvas ? {} : null),
      },
      controller,
      fallbackTimeoutMs: 8000,
      requiredRenderFrames: 2,
      onMilestone: (m) => milestones.push(m),
      createMutationObserver: (cb) => {
        observerCallback = cb;
        return {
          observe: () => {},
          disconnect: () => {
            observerDisconnected = true;
          },
        };
      },
      requestAnimationFrameImpl: (cb) => {
        rafQueue.push(cb);
        return rafQueue.length;
      },
      cancelAnimationFrameImpl: () => {},
      setTimeoutImpl: () => 42,
      clearTimeoutImpl: (id) => {
        if (id === 42) timeoutCleared = true;
      },
    });

    // Canvas mounts asynchronously via MutationObserver
    hasCanvas = true;
    observerCallback();
    assert.deepEqual(milestones, ['mount']);
    assert.equal(observerDisconnected, true);

    // Controller render loop ticks twice
    controller.render();
    assert.deepEqual(milestones, ['mount', 'render']);
    assert.equal(rafQueue.length, 0);

    controller.render();
    assert.equal(origRenderCalls, 2);
    assert.equal(rafQueue.length, 1);

    // Final rAF paint completes readiness
    rafQueue.shift()(16);
    const result = await handle.promise;

    assert.deepEqual(result, { ready: true, reason: 'rendered' });
    assert.deepEqual(milestones, ['mount', 'render', 'ready']);
    assert.equal(timeoutCleared, true);
    assert.equal(controller.render, originalRender);
  });

  it('falls back to animation frames when controller.render is unavailable', async () => {
    const rafQueue = [];
    const milestones = [];

    const handle = waitForEmulatorReady({
      screenEl: {
        querySelector: (sel) => (sel === 'canvas' ? {} : null),
      },
      controller: null,
      fallbackTimeoutMs: 8000,
      requiredRenderFrames: 2,
      onMilestone: (m) => milestones.push(m),
      requestAnimationFrameImpl: (cb) => {
        rafQueue.push(cb);
        return rafQueue.length;
      },
      cancelAnimationFrameImpl: () => {},
      setTimeoutImpl: () => 7,
      clearTimeoutImpl: () => {},
    });

    assert.deepEqual(milestones, ['mount']);
    assert.equal(rafQueue.length, 1);

    rafQueue.shift()(16);
    assert.deepEqual(milestones, ['mount', 'render']);
    assert.equal(rafQueue.length, 1);

    rafQueue.shift()(32);
    const result = await handle.promise;
    assert.deepEqual(result, { ready: true, reason: 'animation-frame' });
    assert.deepEqual(milestones, ['mount', 'render', 'ready']);
  });

  it('falls back safely at fallbackTimeoutMs if readiness signals never fire', async () => {
    let scheduledTimeout = null;
    const milestones = [];

    const handle = waitForEmulatorReady({
      screenEl: {
        querySelector: () => null,
      },
      controller: { render: () => {} },
      fallbackTimeoutMs: 8000,
      onMilestone: (m) => milestones.push(m),
      createMutationObserver: () => ({
        observe: () => {},
        disconnect: () => {},
      }),
      requestAnimationFrameImpl: () => 1,
      cancelAnimationFrameImpl: () => {},
      setTimeoutImpl: (cb, ms) => {
        assert.equal(ms, 8000);
        scheduledTimeout = cb;
        return 99;
      },
      clearTimeoutImpl: () => {},
    });

    assert.ok(scheduledTimeout);
    scheduledTimeout();
    const result = await handle.promise;
    assert.deepEqual(result, { ready: true, reason: 'timeout' });
    assert.deepEqual(milestones, ['ready']);
  });

  it('does not overwrite teardownEmulator no-op render when cancelled after teardown', async () => {
    const originalRender = () => {};
    const noopRender = () => {};
    const controller = { render: originalRender };

    const handle = waitForEmulatorReady({
      screenEl: { querySelector: () => null },
      controller,
      fallbackTimeoutMs: 8000,
      createMutationObserver: () => ({
        observe: () => {},
        disconnect: () => {},
      }),
      setTimeoutImpl: () => 1,
      clearTimeoutImpl: () => {},
    });

    // Simulate teardownEmulator() stopping the render loop
    controller.render = noopRender;
    handle.cancel();

    const result = await handle.promise;
    assert.deepEqual(result, { ready: false, reason: 'cancelled' });
    assert.equal(controller.render, noopRender);
  });

  it('keeps in-flight bound render callbacks forwarding after settlement (RVMPlayer rAF loop)', async () => {
    const queue = [];
    let renderCalls = 0;
    const proto = {
      render() {
        renderCalls += 1;
        queue.push(this.render.bind(this));
      },
    };
    const controller = Object.create(proto);
    const canvas = {};

    const handle = waitForEmulatorReady({
      screenEl: { querySelector: (sel) => (sel === 'canvas' ? canvas : null) },
      controller,
      fallbackTimeoutMs: 8000,
      requiredRenderFrames: 2,
      requestAnimationFrameImpl: (cb) => {
        queue.push(cb);
        return queue.length;
      },
      cancelAnimationFrameImpl: () => {},
      setTimeoutImpl: () => 1,
      clearTimeoutImpl: () => {},
    });

    // Trigger initial render calls while wrapper is installed; this queues wrappedRender.bind(controller)
    controller.render();
    controller.render();

    // Flush the readiness final-frame callback so cleanup() runs while bound wrappedRender is still queued
    let safety = 0;
    while (queue.length > 0 && safety < 20) {
      safety += 1;
      const cb = queue.shift();
      cb(performance.now());
      if (safety === 6) break;
    }

    const result = await handle.promise;
    assert.deepEqual(result, { ready: true, reason: 'rendered' });
    assert.equal(Object.prototype.hasOwnProperty.call(controller, 'render'), false, 'Expected own wrapper property to be deleted');
    assert.equal(controller.render, proto.render);

    // Drain 5 more frames using the queued callbacks; render loop must stay alive
    const callsBefore = renderCalls;
    for (let i = 0; i < 5; i += 1) {
      assert.ok(queue.length > 0, `Expected queued rAF callback on frame ${i + 1}`);
      queue.shift()(performance.now());
    }
    assert.ok(renderCalls >= callsBefore + 5, `Expected render loop to stay alive (${renderCalls} vs ${callsBefore})`);
  });
});
