export interface ScreenshotCanvas2DContextLike {
  drawImage: (image: unknown, dx: number, dy: number) => void;
}

export interface ScreenshotCanvasLike {
  width?: number;
  height?: number;
  getContext?: (contextId: '2d') => ScreenshotCanvas2DContextLike | null;
  toBlob?: (callback: (blob: Blob | null) => void, type?: string, quality?: number) => void;
  toDataURL?: (type?: string, quality?: number) => string;
}

export interface ScreenshotControllerLike {
  render?: (...args: unknown[]) => unknown;
}

export interface ScreenshotClipboardLike {
  write?: (items: unknown[]) => Promise<void>;
}

export interface ScreenshotUrlApiLike {
  createObjectURL: (blob: Blob) => string;
  revokeObjectURL: (url: string) => void;
}

export interface ScreenshotAnchorLike {
  href: string;
  download: string;
  rel?: string;
  style?: { display?: string };
  click: () => void;
  remove?: () => void;
}

export interface ScreenshotDocumentLike {
  createElement: (tagName: string) => ScreenshotAnchorLike | ScreenshotCanvasLike;
  body?: {
    appendChild?: (node: unknown) => unknown;
    removeChild?: (node: unknown) => unknown;
  } | null;
}

export interface CaptureScreenshotOptions {
  canvas: ScreenshotCanvasLike | null | undefined;
  controller?: ScreenshotControllerLike | null;
  now?: Date;
  requestFrame?: (callback: () => void) => void;
  renderFallbackTimeoutMs?: number;
  setTimeoutImpl?: (callback: () => void, ms: number) => ReturnType<typeof setTimeout> | number;
  clearTimeoutImpl?: (id: ReturnType<typeof setTimeout> | number) => void;
  signal?: AbortSignal | null;
  download?: (payload: { blob: Blob | null; dataUrl: string | null; filename: string }) => void;
  clipboard?: ScreenshotClipboardLike | null;
  ClipboardItemCtor?: new (items: Record<string, Blob>) => unknown;
  urlApi?: ScreenshotUrlApiLike | null;
  doc?: ScreenshotDocumentLike | null;
}

export type CaptureScreenshotResult =
  | {
      ok: true;
      filename: string;
      copiedToClipboard: boolean;
      method: 'toBlob' | 'toDataURL';
    }
  | {
      ok: false;
      reason: 'no-canvas' | 'export-failed';
    };

const DEFAULT_RENDER_FALLBACK_TIMEOUT_MS = 120;

function pad2(value: number): string {
  return String(value).padStart(2, '0');
}

export function formatScreenshotFilename(date: Date = new Date()): string {
  const year = date.getFullYear();
  const month = pad2(date.getMonth() + 1);
  const day = pad2(date.getDate());
  const hours = pad2(date.getHours());
  const minutes = pad2(date.getMinutes());
  const seconds = pad2(date.getSeconds());
  return `tradams-${year}${month}${day}-${hours}${minutes}${seconds}.png`;
}

export function dataUrlToPngBlob(dataUrl: string): Blob | null {
  if (!dataUrl || !dataUrl.startsWith('data:') || dataUrl === 'data:,') {
    return null;
  }
  const commaIndex = dataUrl.indexOf(',');
  if (commaIndex === -1) return null;

  const header = dataUrl.slice(0, commaIndex);
  const payload = dataUrl.slice(commaIndex + 1);
  if (!payload) return null;

  const mimeMatch = /^data:([^;,]+)/i.exec(header);
  const mimeType = mimeMatch?.[1] || 'image/png';

  try {
    if (header.includes(';base64')) {
      const decodeBase64 =
        typeof atob === 'function'
          ? atob
          : (input: string) => Buffer.from(input, 'base64').toString('binary');
      const binary = decodeBase64(payload);
      const bytes = new Uint8Array(binary.length);
      for (let i = 0; i < binary.length; i += 1) {
        bytes[i] = binary.charCodeAt(i);
      }
      return new Blob([bytes], { type: mimeType });
    }
    return new Blob([decodeURIComponent(payload)], { type: mimeType });
  } catch {
    return null;
  }
}

function triggerBrowserDownload(
  blob: Blob | null,
  dataUrl: string | null,
  filename: string,
  doc: ScreenshotDocumentLike | null | undefined,
  urlApi: ScreenshotUrlApiLike | null | undefined,
): boolean {
  if (!doc || typeof doc.createElement !== 'function') {
    return false;
  }

  let href = dataUrl;
  let objectUrl: string | null = null;

  if (blob && urlApi && typeof urlApi.createObjectURL === 'function') {
    objectUrl = urlApi.createObjectURL(blob);
    href = objectUrl;
  }

  if (!href) {
    return false;
  }

  const link = doc.createElement('a') as ScreenshotAnchorLike;
  link.href = href;
  link.download = filename;
  if ('rel' in link) {
    link.rel = 'noopener';
  }
  if (link.style) {
    link.style.display = 'none';
  }

  doc.body?.appendChild?.(link);
  try {
    link.click();
  } finally {
    if (typeof link.remove === 'function') {
      link.remove();
    } else {
      doc.body?.removeChild?.(link);
    }
    if (objectUrl && urlApi && typeof urlApi.revokeObjectURL === 'function') {
      const urlToRevoke = objectUrl;
      const timer = setTimeout(() => {
        try {
          urlApi.revokeObjectURL(urlToRevoke);
        } catch {
          // Ignore revocation failures.
        }
      }, 1000);
      if (typeof timer === 'object' && timer !== null && 'unref' in timer && typeof timer.unref === 'function') {
        timer.unref();
      }
    }
  }

  return true;
}

interface ExportedCanvasFrame {
  blob: Blob | null;
  dataUrl: string | null;
  method: 'toBlob' | 'toDataURL';
}

function releaseOffscreenCanvas(snapshotCanvas: ScreenshotCanvasLike): void {
  try {
    snapshotCanvas.width = 0;
    snapshotCanvas.height = 0;
  } catch {
    // Ignore read-only dimensions on mock canvases.
  }
}

function blitCanvasToOffscreen2D(
  sourceCanvas: ScreenshotCanvasLike,
  doc: ScreenshotDocumentLike | null | undefined,
): ScreenshotCanvasLike | null {
  if (!doc || typeof doc.createElement !== 'function') {
    return null;
  }
  const width = sourceCanvas.width;
  const height = sourceCanvas.height;
  if (typeof width !== 'number' || typeof height !== 'number' || width <= 0 || height <= 0) {
    return null;
  }

  let snapshotCanvas: ScreenshotCanvasLike | null = null;
  try {
    const candidate = doc.createElement('canvas') as ScreenshotCanvasLike | null | undefined;
    if (!candidate || typeof candidate.getContext !== 'function') {
      return null;
    }
    snapshotCanvas = candidate;
    snapshotCanvas.width = width;
    snapshotCanvas.height = height;
    const ctx2d = candidate.getContext('2d');
    if (!ctx2d || typeof ctx2d.drawImage !== 'function') {
      releaseOffscreenCanvas(snapshotCanvas);
      return null;
    }
    ctx2d.drawImage(sourceCanvas, 0, 0);
    return snapshotCanvas;
  } catch {
    if (snapshotCanvas) {
      releaseOffscreenCanvas(snapshotCanvas);
    }
    return null;
  }
}

function exportCanvasViaDataUrl(canvas: ScreenshotCanvasLike): ExportedCanvasFrame | null {
  if (typeof canvas.toDataURL !== 'function') {
    return null;
  }
  try {
    const dataUrl = canvas.toDataURL('image/png');
    if (dataUrl && dataUrl.startsWith('data:') && dataUrl !== 'data:,') {
      return {
        blob: dataUrlToPngBlob(dataUrl),
        dataUrl,
        method: 'toDataURL',
      };
    }
  } catch {
    return null;
  }
  return null;
}

async function exportCanvasFrame(
  canvas: ScreenshotCanvasLike,
): Promise<ExportedCanvasFrame | null> {
  if (typeof canvas.toBlob === 'function') {
    const blob = await new Promise<Blob | null>((resolve) => {
      try {
        canvas.toBlob!((result) => resolve(result), 'image/png');
      } catch {
        resolve(null);
      }
    });
    if (blob) {
      return { blob, dataUrl: null, method: 'toBlob' };
    }
  }

  return exportCanvasViaDataUrl(canvas);
}

function captureAndExportFrame(
  canvas: ScreenshotCanvasLike,
  doc: ScreenshotDocumentLike | null | undefined,
): Promise<ExportedCanvasFrame | null> {
  const snapshotCanvas = blitCanvasToOffscreen2D(canvas, doc);
  if (snapshotCanvas) {
    return exportCanvasFrame(snapshotCanvas).finally(() => {
      releaseOffscreenCanvas(snapshotCanvas);
    });
  }

  // Fallback when offscreen 2D canvas creation or drawImage is unavailable:
  // read synchronously via toDataURL within the same frame turn before the compositor clears WebGL.
  const syncDataUrlExport = exportCanvasViaDataUrl(canvas);
  if (syncDataUrlExport) {
    return Promise.resolve(syncDataUrlExport);
  }

  if (typeof canvas.toBlob === 'function') {
    return new Promise<ExportedCanvasFrame | null>((resolve) => {
      try {
        canvas.toBlob!((blob) => {
          resolve(blob ? { blob, dataUrl: null, method: 'toBlob' } : null);
        }, 'image/png');
      } catch {
        resolve(null);
      }
    });
  }

  return Promise.resolve(null);
}

export async function captureWebGLScreenshot(
  options: CaptureScreenshotOptions,
): Promise<CaptureScreenshotResult> {
  const {
    canvas,
    controller = null,
    now = new Date(),
    requestFrame = typeof window !== 'undefined' && typeof window.requestAnimationFrame === 'function'
      ? (cb: () => void) => window.requestAnimationFrame(() => cb())
      : (cb: () => void) => cb(),
    renderFallbackTimeoutMs = DEFAULT_RENDER_FALLBACK_TIMEOUT_MS,
    setTimeoutImpl = (cb: () => void, ms: number) => globalThis.setTimeout(cb, ms),
    clearTimeoutImpl = (id: ReturnType<typeof setTimeout> | number) =>
      globalThis.clearTimeout(id as ReturnType<typeof setTimeout>),
    signal = null,
    download,
    clipboard = typeof navigator !== 'undefined'
      ? (navigator.clipboard as ScreenshotClipboardLike | undefined) ?? null
      : null,
    ClipboardItemCtor = typeof globalThis !== 'undefined'
      ? (globalThis as { ClipboardItem?: new (items: Record<string, Blob>) => unknown }).ClipboardItem
      : undefined,
    urlApi = typeof URL !== 'undefined' ? URL : null,
    doc = typeof document !== 'undefined'
      ? (document as unknown as ScreenshotDocumentLike)
      : null,
  } = options;

  if (!canvas) {
    return { ok: false, reason: 'no-canvas' };
  }

  if (signal?.aborted) {
    return { ok: false, reason: 'export-failed' };
  }

  const exported = await new Promise<{
    blob: Blob | null;
    dataUrl: string | null;
    method: 'toBlob' | 'toDataURL';
  } | null>((resolve) => {
    let settled = false;
    let captureStarted = false;
    let fallbackTimerId: ReturnType<typeof setTimeout> | number | null = null;
    let hadOwnRender = false;
    let savedRender: ((...args: unknown[]) => unknown) | null = null;
    let wrappedRender: ((...args: unknown[]) => unknown) | null = null;

    const finish = (
      result: { blob: Blob | null; dataUrl: string | null; method: 'toBlob' | 'toDataURL' } | null,
    ) => {
      if (settled) return;
      settled = true;
      resolve(result);
    };

    const clearFallbackTimer = () => {
      if (fallbackTimerId !== null) {
        clearTimeoutImpl(fallbackTimerId);
        fallbackTimerId = null;
      }
    };

    const restoreRender = () => {
      if (controller && wrappedRender && controller.render === wrappedRender) {
        if (hadOwnRender && savedRender) {
          controller.render = savedRender;
        } else {
          delete controller.render;
        }
      }
      wrappedRender = null;
    };

    const cleanupHooks = () => {
      clearFallbackTimer();
      restoreRender();
      if (signal) {
        signal.removeEventListener('abort', onAbort);
      }
    };

    const onAbort = () => {
      if (captureStarted) return;
      captureStarted = true;
      cleanupHooks();
      finish(null);
    };

    if (signal) {
      signal.addEventListener('abort', onAbort, { once: true });
    }

    const startExport = () => {
      void captureAndExportFrame(canvas, doc).then(finish, () => finish(null));
    };

    const runRequestFrameFallback = () => {
      if (captureStarted) return;
      captureStarted = true;
      cleanupHooks();
      requestFrame(() => {
        if (signal?.aborted) {
          finish(null);
          return;
        }
        startExport();
      });
    };

    if (controller && typeof controller.render === 'function') {
      hadOwnRender = Object.prototype.hasOwnProperty.call(controller, 'render');
      const originalRender = controller.render;
      savedRender = originalRender;
      wrappedRender = function (this: unknown, ...args: unknown[]) {
        let result: unknown;
        try {
          result = originalRender.apply(this, args);
        } finally {
          cleanupHooks();
          if (!captureStarted) {
            captureStarted = true;
            if (signal?.aborted) {
              finish(null);
            } else {
              // Synchronously initiate canvas export before returning to the browser compositor.
              startExport();
            }
          }
        }
        return result;
      };
      controller.render = wrappedRender;

      const timeoutMs = Math.max(0, renderFallbackTimeoutMs);
      fallbackTimerId = setTimeoutImpl(() => {
        fallbackTimerId = null;
        runRequestFrameFallback();
      }, timeoutMs);
      return;
    }

    runRequestFrameFallback();
  });

  if (!exported || signal?.aborted) {
    return { ok: false, reason: 'export-failed' };
  }

  const filename = formatScreenshotFilename(now);

  if (typeof download === 'function') {
    download({ blob: exported.blob, dataUrl: exported.dataUrl, filename });
  } else {
    const downloaded = triggerBrowserDownload(exported.blob, exported.dataUrl, filename, doc, urlApi);
    if (!downloaded) {
      return { ok: false, reason: 'export-failed' };
    }
  }

  let copiedToClipboard = false;
  if (
    exported.blob &&
    clipboard &&
    typeof clipboard.write === 'function' &&
    typeof ClipboardItemCtor === 'function'
  ) {
    try {
      await clipboard.write([new ClipboardItemCtor({ 'image/png': exported.blob })]);
      copiedToClipboard = true;
    } catch {
      copiedToClipboard = false;
    }
  }

  return {
    ok: true,
    filename,
    copiedToClipboard,
    method: exported.method,
  };
}
