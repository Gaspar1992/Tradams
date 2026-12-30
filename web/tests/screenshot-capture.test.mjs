import assert from 'node:assert/strict';
import { describe, it } from 'node:test';

import * as screenshotCaptureModule from '../src/utils/screenshotCapture.ts';
import {
  captureWebGLScreenshot,
  dataUrlToPngBlob,
  formatScreenshotFilename,
} from '../src/utils/screenshotCapture.ts';

describe('formatScreenshotFilename', () => {
  it('formats zero-padded local timestamps as tradams-YYYYMMDD-HHMMSS.png', () => {
    const sampleDate = new Date(2026, 0, 5, 7, 8, 9);
    assert.equal(formatScreenshotFilename(sampleDate), 'tradams-20260105-070809.png');

    const lateDate = new Date(2026, 11, 22, 23, 35, 0);
    assert.equal(formatScreenshotFilename(lateDate), 'tradams-20261222-233500.png');
  });
});

describe('screenshotCapture exports', () => {
  it('does not export withPreservedWebGLDrawingBuffer', () => {
    assert.equal('withPreservedWebGLDrawingBuffer' in screenshotCaptureModule, false);
  });
});

describe('captureWebGLScreenshot', () => {
  it('hooks controller.render as a one-shot wrapper, exports synchronously before returning, restores render, downloads, and copies to clipboard', async () => {
    const order = [];
    const pngBlob = new Blob([new Uint8Array([137, 80, 78, 71])], { type: 'image/png' });
    const downloads = [];
    const clipboardWrites = [];
    let rafCalls = 0;
    let timerCleared = false;
    let capturedThis = null;
    let capturedArgs = null;

    class FakeClipboardItem {
      constructor(items) {
        this.items = items;
      }
    }

    const originalRender = function (...args) {
      capturedThis = this;
      capturedArgs = args;
      order.push('render');
      return 'frame-ok';
    };
    const controller = { render: originalRender };

    const capturePromise = captureWebGLScreenshot({
      canvas: {
        toBlob(cb, type) {
          order.push(`toBlob:${type}`);
          queueMicrotask(() => cb(pngBlob));
        },
      },
      controller,
      now: new Date(2026, 11, 22, 23, 35, 0),
      requestFrame(cb) {
        rafCalls += 1;
        cb();
      },
      setTimeoutImpl() {
        return 42;
      },
      clearTimeoutImpl(id) {
        assert.equal(id, 42);
        timerCleared = true;
      },
      download(payload) {
        order.push('download');
        downloads.push(payload);
      },
      clipboard: {
        async write(items) {
          order.push('clipboard');
          clipboardWrites.push(items);
        },
      },
      ClipboardItemCtor: FakeClipboardItem,
    });

    assert.notEqual(controller.render, originalRender, 'Expected controller.render to be wrapped while armed');

    const renderReturn = controller.render(16.67, 'frame-1');
    order.push('after-render-return');

    assert.equal(renderReturn, 'frame-ok');
    assert.equal(capturedThis, controller);
    assert.deepEqual(capturedArgs, [16.67, 'frame-1']);
    assert.equal(controller.render, originalRender, 'Expected controller.render to be restored immediately');
    assert.equal(timerCleared, true, 'Expected fallback timer to be cleared on render capture');
    assert.equal(rafCalls, 0, 'Expected active render capture not to use requestFrame fallback');

    // Subsequent render calls must invoke originalRender directly without re-triggering capture.
    controller.render(33.33, 'frame-2');

    const result = await capturePromise;

    assert.deepEqual(result, {
      ok: true,
      filename: 'tradams-20261222-233500.png',
      copiedToClipboard: true,
      method: 'toBlob',
    });
    assert.deepEqual(order, [
      'render',
      'toBlob:image/png',
      'after-render-return',
      'render',
      'download',
      'clipboard',
    ]);
    assert.equal(downloads.length, 1);
    assert.equal(downloads[0].filename, 'tradams-20261222-233500.png');
    assert.equal(downloads[0].blob, pngBlob);
    assert.equal(clipboardWrites.length, 1);
    assert.equal(clipboardWrites[0][0].items['image/png'], pngBlob);
  });

  it('restores prototype-inherited controller.render cleanly and restores in finally even if render throws', async () => {
    const pngBlob = new Blob([new Uint8Array([1, 2, 3])], { type: 'image/png' });
    const proto = {
      render() {
        throw new Error('render boom');
      },
    };
    const controller = Object.create(proto);

    const capturePromise = captureWebGLScreenshot({
      canvas: {
        toBlob(cb) {
          cb(pngBlob);
        },
      },
      controller,
      now: new Date(2026, 5, 1, 12, 0, 0),
      setTimeoutImpl() {
        return 7;
      },
      clearTimeoutImpl() {},
      download() {},
      clipboard: null,
    });

    assert.equal(Object.prototype.hasOwnProperty.call(controller, 'render'), true);
    assert.throws(() => controller.render(), /render boom/);
    assert.equal(Object.prototype.hasOwnProperty.call(controller, 'render'), false);
    assert.equal(controller.render, proto.render);

    const result = await capturePromise;
    assert.equal(result.ok, true);
  });

  it('falls back to requestAnimationFrame export after bounded timeout when paused without calling controller.render', async () => {
    const order = [];
    const pngBlob = new Blob([new Uint8Array([9, 8, 7])], { type: 'image/png' });
    let scheduledCallback = null;
    let scheduledDelay = null;
    let renderCalls = 0;

    const originalRender = () => {
      renderCalls += 1;
    };
    const controller = { render: originalRender };

    const capturePromise = captureWebGLScreenshot({
      canvas: {
        toBlob(cb) {
          order.push('toBlob');
          cb(pngBlob);
        },
      },
      controller,
      now: new Date(2026, 6, 15, 10, 20, 30),
      renderFallbackTimeoutMs: 75,
      setTimeoutImpl(cb, ms) {
        scheduledCallback = cb;
        scheduledDelay = ms;
        return 99;
      },
      clearTimeoutImpl() {},
      requestFrame(cb) {
        order.push('raf-fallback');
        cb();
      },
      download() {
        order.push('download');
      },
      clipboard: null,
    });

    assert.equal(scheduledDelay, 75);
    assert.notEqual(controller.render, originalRender);

    // Simulate paused emulator: timeout elapses without controller.render firing.
    scheduledCallback();

    const result = await capturePromise;
    assert.equal(controller.render, originalRender, 'Expected controller.render to be restored on fallback');
    assert.equal(renderCalls, 0, 'Expected fallback not to call controller.render manually');
    assert.deepEqual(order, ['raf-fallback', 'toBlob', 'download']);
    assert.deepEqual(result, {
      ok: true,
      filename: 'tradams-20260715-102030.png',
      copiedToClipboard: false,
      method: 'toBlob',
    });
  });

  it('disarms and restores controller.render cleanly when aborted during emulator teardown', async () => {
    let timerCleared = false;
    let exportCalls = 0;
    const originalRender = () => {};
    const controller = { render: originalRender };
    const abortController = new AbortController();

    const capturePromise = captureWebGLScreenshot({
      canvas: {
        toBlob(cb) {
          exportCalls += 1;
          cb(new Blob([new Uint8Array([1])], { type: 'image/png' }));
        },
      },
      controller,
      signal: abortController.signal,
      setTimeoutImpl() {
        return 123;
      },
      clearTimeoutImpl(id) {
        assert.equal(id, 123);
        timerCleared = true;
      },
      download() {},
    });

    assert.notEqual(controller.render, originalRender);
    abortController.abort();

    const result = await capturePromise;
    assert.deepEqual(result, { ok: false, reason: 'export-failed' });
    assert.equal(controller.render, originalRender);
    assert.equal(timerCleared, true);
    assert.equal(exportCalls, 0);
  });

  it('falls back to toDataURL when toBlob returns null or is unavailable', async () => {
    const tinyPngDataUrl =
      'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=';
    const downloads = [];

    const result = await captureWebGLScreenshot({
      canvas: {
        toBlob(cb) {
          cb(null);
        },
        toDataURL(type) {
          assert.equal(type, 'image/png');
          return tinyPngDataUrl;
        },
      },
      now: new Date(2026, 5, 1, 12, 0, 0),
      requestFrame(cb) {
        cb();
      },
      download(payload) {
        downloads.push(payload);
      },
      clipboard: null,
    });

    assert.deepEqual(result, {
      ok: true,
      filename: 'tradams-20260601-120000.png',
      copiedToClipboard: false,
      method: 'toDataURL',
    });
    assert.equal(downloads.length, 1);
    assert.equal(downloads[0].filename, 'tradams-20260601-120000.png');
    assert.equal(downloads[0].dataUrl, tinyPngDataUrl);
    assert.ok(downloads[0].blob instanceof Blob);
    assert.equal(downloads[0].blob.type, 'image/png');
  });

  it('isolates clipboard errors so PNG download still completes cleanly', async () => {
    const pngBlob = new Blob([new Uint8Array([1, 2, 3])], { type: 'image/png' });
    const clickedLinks = [];
    const createdUrls = [];

    class FakeClipboardItem {
      constructor(items) {
        this.items = items;
      }
    }

    const result = await captureWebGLScreenshot({
      canvas: {
        toBlob(cb) {
          cb(pngBlob);
        },
      },
      now: new Date(2026, 3, 10, 9, 15, 30),
      requestFrame(cb) {
        cb();
      },
      clipboard: {
        async write() {
          throw new Error('Clipboard permission denied');
        },
      },
      ClipboardItemCtor: FakeClipboardItem,
      urlApi: {
        createObjectURL() {
          const url = 'blob:tradams-test';
          createdUrls.push(url);
          return url;
        },
        revokeObjectURL() {},
      },
      doc: {
        createElement(tag) {
          assert.equal(tag, 'a');
          const link = {
            href: '',
            download: '',
            style: {},
            click() {
              clickedLinks.push({ href: link.href, download: link.download });
            },
            remove() {},
          };
          return link;
        },
        body: {
          appendChild() {},
          removeChild() {},
        },
      },
    });

    assert.deepEqual(result, {
      ok: true,
      filename: 'tradams-20260410-091530.png',
      copiedToClipboard: false,
      method: 'toBlob',
    });
    assert.deepEqual(createdUrls, ['blob:tradams-test']);
    assert.deepEqual(clickedLinks, [
      { href: 'blob:tradams-test', download: 'tradams-20260410-091530.png' },
    ]);
  });

  it('returns export-failed when canvas is missing or exports empty data', async () => {
    const noCanvasResult = await captureWebGLScreenshot({
      canvas: null,
      requestFrame(cb) {
        cb();
      },
    });
    assert.deepEqual(noCanvasResult, { ok: false, reason: 'no-canvas' });

    const emptyCanvasResult = await captureWebGLScreenshot({
      canvas: {
        toBlob(cb) {
          cb(null);
        },
        toDataURL() {
          return 'data:,';
        },
      },
      requestFrame(cb) {
        cb();
      },
    });
    assert.deepEqual(emptyCanvasResult, { ok: false, reason: 'export-failed' });
    assert.equal(dataUrlToPngBlob('data:,'), null);
  });

  it('synchronously blits the WebGL canvas onto an offscreen 2D canvas right after render, exports via toBlob, and releases the temporary canvas', async () => {
    const order = [];
    const pngBlob = new Blob([new Uint8Array([137, 80, 78, 71])], { type: 'image/png' });
    const downloads = [];
    let webglToBlobCalls = 0;
    let webglToDataUrlCalls = 0;
    let createdSnapshot = null;
    let blitDimensions = null;

    const webglCanvas = {
      width: 384,
      height: 272,
      toBlob() {
        webglToBlobCalls += 1;
      },
      toDataURL() {
        webglToDataUrlCalls += 1;
        return 'data:,';
      },
    };

    const controller = {
      render() {
        order.push('render');
      },
    };

    const capturePromise = captureWebGLScreenshot({
      canvas: webglCanvas,
      controller,
      now: new Date(2026, 7, 1, 14, 5, 6),
      setTimeoutImpl() {
        return 11;
      },
      clearTimeoutImpl() {},
      download(payload) {
        order.push('download');
        downloads.push(payload);
      },
      clipboard: null,
      doc: {
        createElement(tag) {
          assert.equal(tag, 'canvas');
          const snapshot = {
            width: 0,
            height: 0,
            getContext(kind) {
              assert.equal(kind, '2d');
              return {
                drawImage(source, dx, dy) {
                  assert.equal(source, webglCanvas);
                  assert.equal(dx, 0);
                  assert.equal(dy, 0);
                  blitDimensions = { width: snapshot.width, height: snapshot.height };
                  order.push('drawImage');
                },
              };
            },
            toBlob(cb, type) {
              order.push(`snapshot:toBlob:${type}`);
              queueMicrotask(() => cb(pngBlob));
            },
          };
          createdSnapshot = snapshot;
          return snapshot;
        },
      },
    });

    controller.render();
    order.push('after-render-return');

    const result = await capturePromise;

    assert.deepEqual(result, {
      ok: true,
      filename: 'tradams-20260801-140506.png',
      copiedToClipboard: false,
      method: 'toBlob',
    });
    assert.deepEqual(order, [
      'render',
      'drawImage',
      'snapshot:toBlob:image/png',
      'after-render-return',
      'download',
    ]);
    assert.deepEqual(blitDimensions, { width: 384, height: 272 });
    assert.equal(webglToBlobCalls, 0, 'Expected export to read from 2D snapshot canvas instead of WebGL canvas');
    assert.equal(webglToDataUrlCalls, 0);
    assert.equal(createdSnapshot.width, 0, 'Expected temporary 2D canvas width to be released after export');
    assert.equal(createdSnapshot.height, 0, 'Expected temporary 2D canvas height to be released after export');
    assert.equal(downloads.length, 1);
    assert.equal(downloads[0].blob, pngBlob);
  });

  it('falls back to toDataURL on the retained 2D snapshot canvas when toBlob returns null asynchronously after WebGL buffer is cleared', async () => {
    const tinyPngDataUrl =
      'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=';
    const downloads = [];
    let webglBufferCleared = false;
    let webglReadAfterClear = false;
    let createdSnapshot = null;

    const webglCanvas = {
      width: 320,
      height: 200,
      toDataURL() {
        if (webglBufferCleared) {
          webglReadAfterClear = true;
          return 'data:,';
        }
        return tinyPngDataUrl;
      },
    };

    const controller = {
      render() {
        webglBufferCleared = false;
      },
    };

    const capturePromise = captureWebGLScreenshot({
      canvas: webglCanvas,
      controller,
      now: new Date(2026, 7, 2, 8, 9, 10),
      setTimeoutImpl() {
        return 12;
      },
      clearTimeoutImpl() {},
      download(payload) {
        downloads.push(payload);
      },
      clipboard: null,
      doc: {
        createElement(tag) {
          assert.equal(tag, 'canvas');
          let retainedPixels = false;
          const snapshot = {
            width: 0,
            height: 0,
            getContext(kind) {
              assert.equal(kind, '2d');
              return {
                drawImage(source) {
                  assert.equal(source, webglCanvas);
                  assert.equal(webglBufferCleared, false, 'Expected drawImage before WebGL buffer clear');
                  retainedPixels = true;
                },
              };
            },
            toBlob(cb) {
              queueMicrotask(() => cb(null));
            },
            toDataURL(type) {
              assert.equal(type, 'image/png');
              assert.equal(retainedPixels, true, 'Expected retained 2D buffer to still hold blitted frame');
              return tinyPngDataUrl;
            },
          };
          createdSnapshot = snapshot;
          return snapshot;
        },
      },
    });

    controller.render();
    // Simulate browser compositor clearing the WebGL drawing buffer after the frame turn ends.
    webglBufferCleared = true;

    const result = await capturePromise;

    assert.deepEqual(result, {
      ok: true,
      filename: 'tradams-20260802-080910.png',
      copiedToClipboard: false,
      method: 'toDataURL',
    });
    assert.equal(webglReadAfterClear, false, 'Expected fallback not to read from cleared WebGL canvas');
    assert.equal(createdSnapshot.width, 0);
    assert.equal(createdSnapshot.height, 0);
    assert.equal(downloads.length, 1);
    assert.equal(downloads[0].dataUrl, tinyPngDataUrl);
    assert.ok(downloads[0].blob instanceof Blob);
  });

  it('falls back to synchronous canvas.toDataURL in the same frame turn when offscreen 2D canvas or drawImage is unavailable', async () => {
    const tinyPngDataUrl =
      'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=';
    const order = [];
    const downloads = [];
    let failedSnapshot = null;

    const webglCanvas = {
      width: 384,
      height: 272,
      toDataURL(type) {
        order.push(`webgl:toDataURL:${type}`);
        return tinyPngDataUrl;
      },
    };

    const controller = {
      render() {
        order.push('render');
      },
    };

    const capturePromise = captureWebGLScreenshot({
      canvas: webglCanvas,
      controller,
      now: new Date(2026, 7, 3, 11, 22, 33),
      setTimeoutImpl() {
        return 13;
      },
      clearTimeoutImpl() {},
      download(payload) {
        order.push('download');
        downloads.push(payload);
      },
      clipboard: null,
      doc: {
        createElement(tag) {
          assert.equal(tag, 'canvas');
          const snapshot = {
            width: 0,
            height: 0,
            getContext() {
              return {
                drawImage() {
                  order.push('drawImage:throws');
                  throw new Error('2D blit unavailable');
                },
              };
            },
          };
          failedSnapshot = snapshot;
          return snapshot;
        },
      },
    });

    controller.render();
    order.push('after-render-return');

    const result = await capturePromise;

    assert.deepEqual(result, {
      ok: true,
      filename: 'tradams-20260803-112233.png',
      copiedToClipboard: false,
      method: 'toDataURL',
    });
    assert.deepEqual(order, [
      'render',
      'drawImage:throws',
      'webgl:toDataURL:image/png',
      'after-render-return',
      'download',
    ]);
    assert.equal(failedSnapshot.width, 0, 'Expected failed temporary 2D canvas to be cleaned up');
    assert.equal(failedSnapshot.height, 0);
    assert.equal(downloads.length, 1);
    assert.equal(downloads[0].dataUrl, tinyPngDataUrl);
  });

  it('synchronously blits onto an offscreen 2D canvas during paused requestAnimationFrame fallback', async () => {
    const order = [];
    const pngBlob = new Blob([new Uint8Array([4, 5, 6])], { type: 'image/png' });
    let scheduledCallback = null;

    const webglCanvas = {
      width: 384,
      height: 272,
    };

    const capturePromise = captureWebGLScreenshot({
      canvas: webglCanvas,
      controller: { render() {} },
      now: new Date(2026, 7, 4, 15, 16, 17),
      renderFallbackTimeoutMs: 50,
      setTimeoutImpl(cb) {
        scheduledCallback = cb;
        return 14;
      },
      clearTimeoutImpl() {},
      requestFrame(cb) {
        order.push('raf-start');
        cb();
        order.push('raf-end');
      },
      download() {
        order.push('download');
      },
      clipboard: null,
      doc: {
        createElement(tag) {
          assert.equal(tag, 'canvas');
          return {
            width: 0,
            height: 0,
            getContext() {
              return {
                drawImage() {
                  order.push('drawImage');
                },
              };
            },
            toBlob(cb) {
              order.push('snapshot:toBlob');
              queueMicrotask(() => cb(pngBlob));
            },
          };
        },
      },
    });

    scheduledCallback();
    const result = await capturePromise;

    assert.deepEqual(result, {
      ok: true,
      filename: 'tradams-20260804-151617.png',
      copiedToClipboard: false,
      method: 'toBlob',
    });
    assert.deepEqual(order, [
      'raf-start',
      'drawImage',
      'snapshot:toBlob',
      'raf-end',
      'download',
    ]);
  });
});
