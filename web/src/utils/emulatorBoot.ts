export type DiskFetchResult =
  | {
      ok: true;
      diskUrl: string;
      isBlobUrl: boolean;
      fromCache: boolean;
    }
  | {
      ok: false;
      status?: number;
    };

export interface DiskBlobCacheDeps {
  fetchImpl?: typeof fetch;
  createObjectURL?: (obj: Blob) => string;
  revokeObjectURL?: (url: string) => void;
  setTimeoutImpl?: (cb: () => void, ms: number) => number;
  clearTimeoutImpl?: (id: number) => void;
}

export interface DiskBlobCache {
  fetchAndCacheDisk: (url: string, timeoutMs?: number) => Promise<DiskFetchResult>;
  invalidate: (url?: string) => void;
  getCachedUrl: (url: string) => string | null;
}

export function createDiskBlobCache(deps: DiskBlobCacheDeps = {}): DiskBlobCache {
  const fetchImpl = deps.fetchImpl ?? ((...args: Parameters<typeof fetch>) => fetch(...args));
  const createObjectURL =
    deps.createObjectURL ??
    (typeof URL !== 'undefined' && typeof URL.createObjectURL === 'function'
      ? (blob: Blob) => URL.createObjectURL(blob)
      : undefined);
  const revokeObjectURL =
    deps.revokeObjectURL ??
    (typeof URL !== 'undefined' && typeof URL.revokeObjectURL === 'function'
      ? (url: string) => URL.revokeObjectURL(url)
      : undefined);
  const setTimeoutImpl =
    deps.setTimeoutImpl ??
    ((cb: () => void, ms: number) => globalThis.setTimeout(cb, ms) as unknown as number);
  const clearTimeoutImpl =
    deps.clearTimeoutImpl ??
    ((id: number) => globalThis.clearTimeout(id as unknown as ReturnType<typeof setTimeout>));

  let cachedSourceUrl: string | null = null;
  let cachedBlobUrl: string | null = null;

  function revokeCurrent() {
    if (cachedBlobUrl && revokeObjectURL) {
      try {
        revokeObjectURL(cachedBlobUrl);
      } catch {
        // Ignore revocation errors on already-released object URLs.
      }
    }
    cachedSourceUrl = null;
    cachedBlobUrl = null;
  }

  function invalidate(url?: string) {
    if (url !== undefined && cachedSourceUrl !== url) {
      return;
    }
    revokeCurrent();
  }

  function getCachedUrl(url: string): string | null {
    if (!url || cachedSourceUrl !== url) {
      return null;
    }
    return cachedBlobUrl;
  }

  async function fetchAndCacheDisk(url: string, timeoutMs = 10000): Promise<DiskFetchResult> {
    if (!url) {
      return { ok: false };
    }

    if (cachedSourceUrl === url && cachedBlobUrl) {
      return {
        ok: true,
        diskUrl: cachedBlobUrl,
        isBlobUrl: true,
        fromCache: true,
      };
    }

    const controller = new AbortController();
    const timerId = setTimeoutImpl(() => controller.abort(), timeoutMs);

    try {
      const response = await fetchImpl(url, { signal: controller.signal });
      if (!response.ok) {
        return { ok: false, status: response.status };
      }

      const blob = await response.blob();
      if (typeof createObjectURL === 'function') {
        try {
          const blobUrl = createObjectURL(blob);
          if (blobUrl) {
            revokeCurrent();
            cachedSourceUrl = url;
            cachedBlobUrl = blobUrl;
            return {
              ok: true,
              diskUrl: blobUrl,
              isBlobUrl: true,
              fromCache: false,
            };
          }
        } catch {
          // Fall back to the original disk URL if object URL creation fails.
        }
      }

      return {
        ok: true,
        diskUrl: url,
        isBlobUrl: false,
        fromCache: false,
      };
    } catch {
      return { ok: false };
    } finally {
      clearTimeoutImpl(timerId);
    }
  }

  return {
    fetchAndCacheDisk,
    invalidate,
    getCachedUrl,
  };
}

export type BootReadinessMilestone = 'mount' | 'render' | 'ready';

export type BootReadinessReason = 'rendered' | 'animation-frame' | 'timeout' | 'cancelled';

export interface BootReadinessResult {
  ready: boolean;
  reason: BootReadinessReason;
}

export interface RenderableController {
  render?: (...args: unknown[]) => unknown;
}

export interface ScreenContainerLike {
  querySelector: (selector: string) => Element | null;
}

export interface MutationObserverLike {
  observe: (target: unknown, options?: MutationObserverInit) => void;
  disconnect: () => void;
}

export interface WaitForEmulatorReadyOptions {
  screenEl: ScreenContainerLike | null;
  controller: RenderableController | null;
  fallbackTimeoutMs: number;
  requiredRenderFrames?: number;
  onMilestone?: (milestone: BootReadinessMilestone) => void;
  requestAnimationFrameImpl?: (cb: FrameRequestCallback) => number;
  cancelAnimationFrameImpl?: (id: number) => void;
  setTimeoutImpl?: (cb: () => void, ms: number) => number;
  clearTimeoutImpl?: (id: number) => void;
  createMutationObserver?: (cb: () => void) => MutationObserverLike;
}

export interface EmulatorReadinessHandle {
  promise: Promise<BootReadinessResult>;
  cancel: () => void;
}

export function waitForEmulatorReady(
  options: WaitForEmulatorReadyOptions,
): EmulatorReadinessHandle {
  const {
    screenEl,
    controller,
    fallbackTimeoutMs,
    requiredRenderFrames = 2,
    onMilestone,
  } = options;

  const rafImpl =
    options.requestAnimationFrameImpl ??
    (typeof globalThis.requestAnimationFrame === 'function'
      ? (cb: FrameRequestCallback) => globalThis.requestAnimationFrame(cb)
      : (cb: FrameRequestCallback) =>
          globalThis.setTimeout(() => cb(Date.now()), 0) as unknown as number);
  const cancelRafImpl =
    options.cancelAnimationFrameImpl ??
    (typeof globalThis.cancelAnimationFrame === 'function'
      ? (id: number) => globalThis.cancelAnimationFrame(id)
      : (id: number) => globalThis.clearTimeout(id as unknown as ReturnType<typeof setTimeout>));
  const setTimeoutImpl =
    options.setTimeoutImpl ??
    ((cb: () => void, ms: number) => globalThis.setTimeout(cb, ms) as unknown as number);
  const clearTimeoutImpl =
    options.clearTimeoutImpl ??
    ((id: number) => globalThis.clearTimeout(id as unknown as ReturnType<typeof setTimeout>));
  const createMutationObserver =
    options.createMutationObserver ??
    (typeof MutationObserver !== 'undefined'
      ? (cb: () => void) => new MutationObserver(cb)
      : undefined);

  let settled = false;
  let canvasMounted = false;
  let renderMilestoneEmitted = false;
  let renderFramesSeen = 0;
  let finishingWithRaf = false;
  let rafId: number | null = null;
  let fallbackTimerId: number | null = null;
  let observer: MutationObserverLike | null = null;
  let savedRender: ((...args: unknown[]) => unknown) | null = null;
  let hadOwnRender = false;
  let wrappedRender: ((...args: unknown[]) => unknown) | null = null;
  let resolvePromise!: (result: BootReadinessResult) => void;

  const hasControllerRender = Boolean(controller && typeof controller.render === 'function');

  function cleanup() {
    if (fallbackTimerId !== null) {
      clearTimeoutImpl(fallbackTimerId);
      fallbackTimerId = null;
    }
    if (rafId !== null) {
      cancelRafImpl(rafId);
      rafId = null;
    }
    if (observer) {
      observer.disconnect();
      observer = null;
    }
    if (controller && wrappedRender && controller.render === wrappedRender) {
      if (hadOwnRender && savedRender) {
        controller.render = savedRender;
      } else {
        delete controller.render;
      }
    }
    wrappedRender = null;
  }

  function settle(result: BootReadinessResult) {
    if (settled) return;
    settled = true;
    cleanup();
    if (result.ready) {
      onMilestone?.('ready');
    }
    resolvePromise(result);
  }

  function emitRenderMilestone() {
    if (!renderMilestoneEmitted) {
      renderMilestoneEmitted = true;
      onMilestone?.('render');
    }
  }

  function scheduleFinalFrame(reason: 'rendered' | 'animation-frame') {
    if (settled || finishingWithRaf) return;
    finishingWithRaf = true;
    rafId = rafImpl(() => {
      rafId = null;
      settle({ ready: true, reason });
    });
  }

  function startAnimationFrameFallback() {
    if (settled || finishingWithRaf || rafId !== null) return;
    let remainingFrames = Math.max(1, requiredRenderFrames);
    const step = () => {
      rafId = null;
      if (settled) return;
      emitRenderMilestone();
      remainingFrames -= 1;
      if (remainingFrames <= 0) {
        settle({ ready: true, reason: 'animation-frame' });
        return;
      }
      rafId = rafImpl(step);
    };
    rafId = rafImpl(step);
  }

  function maybeComplete() {
    if (settled || !canvasMounted) return;
    if (hasControllerRender) {
      if (renderFramesSeen >= Math.max(1, requiredRenderFrames)) {
        scheduleFinalFrame('rendered');
      }
    } else {
      startAnimationFrameFallback();
    }
  }

  function checkCanvasMounted() {
    if (settled || canvasMounted) return;
    if (screenEl?.querySelector('canvas')) {
      canvasMounted = true;
      if (observer) {
        observer.disconnect();
        observer = null;
      }
      onMilestone?.('mount');
      maybeComplete();
    }
  }

  const promise = new Promise<BootReadinessResult>((resolve) => {
    resolvePromise = resolve;
  });

  if (hasControllerRender && controller && typeof controller.render === 'function') {
    hadOwnRender = Object.prototype.hasOwnProperty.call(controller, 'render');
    const originalRender = controller.render;
    savedRender = originalRender;
    wrappedRender = function (this: unknown, ...args: unknown[]) {
      const result = originalRender.apply(this, args);
      if (!settled) {
        renderFramesSeen += 1;
        emitRenderMilestone();
        maybeComplete();
      }
      return result;
    };
    controller.render = wrappedRender;
  }

  fallbackTimerId = setTimeoutImpl(() => {
    fallbackTimerId = null;
    settle({ ready: true, reason: 'timeout' });
  }, fallbackTimeoutMs);

  checkCanvasMounted();

  if (!settled && !canvasMounted && screenEl && createMutationObserver) {
    observer = createMutationObserver(() => {
      checkCanvasMounted();
    });
    observer.observe(screenEl, { childList: true, subtree: true });
  }

  return {
    promise,
    cancel: () => settle({ ready: false, reason: 'cancelled' }),
  };
}
