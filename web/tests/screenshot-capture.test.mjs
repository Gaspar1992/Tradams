import assert from 'node:assert/strict';
import { describe, it } from 'node:test';

import {
  captureWebGLScreenshot,
  dataUrlToPngBlob,
  formatScreenshotFilename,
  withPreservedWebGLDrawingBuffer,
} from '../src/utils/screenshotCapture.ts';

describe('formatScreenshotFilename', () => {
  it('formats zero-padded local timestamps as tradams-YYYYMMDD-HHMMSS.png', () => {
    const sampleDate = new Date(2026, 0, 5, 7, 8, 9);
    assert.equal(formatScreenshotFilename(sampleDate), 'tradams-20260105-070809.png');

    const lateDate = new Date(2026, 11, 22, 23, 35, 0);
    assert.equal(formatScreenshotFilename(lateDate), 'tradams-20261222-233500.png');
  });
});

describe('withPreservedWebGLDrawingBuffer', () => {
  it('enables preserveDrawingBuffer for WebGL contexts while leaving 2d untouched and restoring getContext', () => {
    const calls = [];
    const originalGetContext = function (contextId, options) {
      calls.push({ contextId, options });
      return { contextId, options };
    };
    const proto = { getContext: originalGetContext };

    const result = withPreservedWebGLDrawingBuffer(() => {
      proto.getContext('webgl2', { antialias: false });
      proto.getContext('webgl');
      proto.getContext('experimental-webgl', { alpha: true });
      proto.getContext('2d', { alpha: false });
      return 'booted';
    }, proto);

    assert.equal(result, 'booted');
    assert.equal(proto.getContext, originalGetContext);
    assert.deepEqual(calls, [
      { contextId: 'webgl2', options: { antialias: false, preserveDrawingBuffer: true } },
      { contextId: 'webgl', options: { preserveDrawingBuffer: true } },
      { contextId: 'experimental-webgl', options: { alpha: true, preserveDrawingBuffer: true } },
      { contextId: '2d', options: { alpha: false } },
    ]);
  });

  it('restores the original getContext prototype even if the wrapped callback throws', () => {
    const originalGetContext = function () {
      return null;
    };
    const proto = { getContext: originalGetContext };

    assert.throws(() => {
      withPreservedWebGLDrawingBuffer(() => {
        assert.notEqual(proto.getContext, originalGetContext);
        throw new Error('rvmPlayer boot failure');
      }, proto);
    }, /rvmPlayer boot failure/);

    assert.equal(proto.getContext, originalGetContext);
  });
});

describe('captureWebGLScreenshot', () => {
  it('synchronizes with requestAnimationFrame, calls controller.render, exports via toBlob, downloads, and copies to clipboard', async () => {
    const order = [];
    const pngBlob = new Blob([new Uint8Array([137, 80, 78, 71])], { type: 'image/png' });
    const downloads = [];
    const clipboardWrites = [];

    class FakeClipboardItem {
      constructor(items) {
        this.items = items;
      }
    }

    const result = await captureWebGLScreenshot({
      canvas: {
        toBlob(cb, type) {
          order.push(`toBlob:${type}`);
          cb(pngBlob);
        },
      },
      controller: {
        render() {
          order.push('render');
        },
      },
      now: new Date(2026, 11, 22, 23, 35, 0),
      requestFrame(cb) {
        order.push('raf');
        cb();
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

    assert.deepEqual(result, {
      ok: true,
      filename: 'tradams-20261222-233500.png',
      copiedToClipboard: true,
      method: 'toBlob',
    });
    assert.deepEqual(order, ['raf', 'render', 'toBlob:image/png', 'download', 'clipboard']);
    assert.equal(downloads.length, 1);
    assert.equal(downloads[0].filename, 'tradams-20261222-233500.png');
    assert.equal(downloads[0].blob, pngBlob);
    assert.equal(clipboardWrites.length, 1);
    assert.equal(clipboardWrites[0][0].items['image/png'], pngBlob);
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
});
