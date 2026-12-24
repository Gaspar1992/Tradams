export interface ScreenshotCanvasLike {
  toBlob?: (callback: (blob: Blob | null) => void, type?: string, quality?: number) => void;
  toDataURL?: (type?: string, quality?: number) => string;
}

export interface ScreenshotControllerLike {
  render?: () => void;
}

export interface ScreenshotClipboardLike {
  write?: (items: unknown[]) => Promise<void>;
}

export interface ScreenshotUrlApiLike {
  createObjectURL: (blob: Blob) => string;
  revokeObjectURL: (url: string) => void;
}

export interface ScreenshotDocumentLike {
  createElement: (tagName: string) => {
    href: string;
    download: string;
    rel?: string;
    style?: { display?: string };
    click: () => void;
    remove?: () => void;
  };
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

const WEBGL_CONTEXT_IDS = new Set(['webgl', 'webgl2', 'experimental-webgl']);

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

export function withPreservedWebGLDrawingBuffer<T>(
  fn: () => T,
  canvasProto?: { getContext: (...args: any[]) => any },
): T {
  const targetProto =
    canvasProto ??
    (typeof HTMLCanvasElement !== 'undefined'
      ? (HTMLCanvasElement.prototype as unknown as { getContext: (...args: any[]) => any })
      : undefined);

  if (!targetProto || typeof targetProto.getContext !== 'function') {
    return fn();
  }

  const originalGetContext = targetProto.getContext;
  targetProto.getContext = function wrappedGetContext(
    this: unknown,
    contextId: string,
    options?: Record<string, unknown>,
    ...rest: unknown[]
  ) {
    if (typeof contextId === 'string' && WEBGL_CONTEXT_IDS.has(contextId)) {
      const mergedOptions =
        options && typeof options === 'object'
          ? { ...options, preserveDrawingBuffer: true }
          : { preserveDrawingBuffer: true };
      return originalGetContext.call(this, contextId, mergedOptions, ...rest);
    }
    return originalGetContext.call(this, contextId, options, ...rest);
  };

  try {
    return fn();
  } finally {
    targetProto.getContext = originalGetContext;
  }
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

  const link = doc.createElement('a');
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

async function exportCanvasFrame(
  canvas: ScreenshotCanvasLike,
): Promise<{ blob: Blob | null; dataUrl: string | null; method: 'toBlob' | 'toDataURL' } | null> {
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

  if (typeof canvas.toDataURL === 'function') {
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
  }

  return null;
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

  const exported = await new Promise<{
    blob: Blob | null;
    dataUrl: string | null;
    method: 'toBlob' | 'toDataURL';
  } | null>((resolve) => {
    requestFrame(() => {
      try {
        controller?.render?.();
      } catch {
        // Continue attempting export even if render throws.
      }
      void exportCanvasFrame(canvas).then(resolve, () => resolve(null));
    });
  });

  if (!exported) {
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
