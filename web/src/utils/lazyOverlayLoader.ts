export interface LazyOverlayBusyTargetLike {
  setAttribute(name: string, value: string): void;
  removeAttribute(name: string): void;
}

export interface LazyOverlayTriggerLike extends LazyOverlayBusyTargetLike {
  contains?: (other: unknown) => boolean;
}

export interface LazyOverlayDocumentLike {
  activeElement?: unknown;
  body?: unknown;
  documentElement?: unknown;
}

export interface LazyOverlayEscapeEventLike {
  key: string;
  preventDefault(): void;
  stopImmediatePropagation?: () => void;
}

export interface LazyOverlayLoadSignal {
  readonly requestId: number;
  isCancelled: () => boolean;
}

export interface LazyOverlayLoaderOptions<
  TResult,
  TTrigger extends LazyOverlayTriggerLike = LazyOverlayTriggerLike,
> {
  busyTarget?: LazyOverlayBusyTargetLike | null;
  getBusyTarget?: (trigger: TTrigger | null) => LazyOverlayBusyTargetLike | null | undefined;
  getDocument?: () => LazyOverlayDocumentLike | null | undefined;
  isBlocked?: () => boolean;
  cancelOnRetrigger?: boolean;
  checkFocusShift?: boolean;
  onBeforeLoad?: (ctx: { trigger: TTrigger | null }) => void;
  load: (ctx: { signal: LazyOverlayLoadSignal; trigger: TTrigger | null }) => Promise<TResult>;
  onSuccess: (result: TResult, ctx: { trigger: TTrigger | null }) => void;
  onAbort?: (ctx: { reason: 'blocked' | 'focus-moved'; trigger: TTrigger | null }) => void;
  onError?: (error: unknown, ctx: { trigger: TTrigger | null }) => void;
  onCancel?: (ctx: { announceCancel: boolean; trigger: TTrigger | null }) => void;
}

export interface LazyOverlayLoader<
  TTrigger extends LazyOverlayTriggerLike = LazyOverlayTriggerLike,
> {
  isLoading: () => boolean;
  getRequestId: () => number;
  trigger: (triggerEl?: TTrigger | null) => Promise<boolean>;
  cancel: (options?: { announceCancel?: boolean }) => boolean;
  handleEscape: (event: LazyOverlayEscapeEventLike) => boolean;
}

/**
 * Returns true when keyboard/programmatic focus moved to another interactive
 * element outside the original trigger while an overlay was loading.
 * Ignores `document.body` and `document.documentElement` so pointer clicks
 * that do not focus the trigger button on Safari/WebKit still open normally.
 */
export function hasFocusMovedElsewhere(
  activeEl: unknown,
  triggerEl: LazyOverlayTriggerLike | null | undefined,
  doc?: LazyOverlayDocumentLike | null,
): boolean {
  if (!activeEl || typeof activeEl !== 'object' || !triggerEl) {
    return false;
  }
  const resolvedDoc = doc ?? (typeof document !== 'undefined' ? document : null);
  if (
    resolvedDoc &&
    (activeEl === resolvedDoc.body || activeEl === resolvedDoc.documentElement)
  ) {
    return false;
  }
  if (activeEl === triggerEl) {
    return false;
  }
  if (typeof triggerEl.contains === 'function' && triggerEl.contains(activeEl)) {
    return false;
  }
  return true;
}

/**
 * Shared accessible async loader for lazy-loaded overlays (Controls modal,
 * Virtual Gamepad, and GuideDrawer).
 *
 * Manages:
 * - `aria-busy="true"` on the trigger while loading (WCAG 2.2 SC 4.1.2)
 * - Monotonic request IDs to ignore stale resolutions/rejections
 * - Escape and re-trigger cancellation (WCAG 2.2 SC 2.1.1)
 * - Focus-shift guard before opening modal overlays (WCAG 2.2 SC 2.4.3)
 * - Error and cancellation callbacks for polite status announcements (WCAG 2.2 SC 4.1.3)
 */
export function createLazyOverlayLoader<
  TResult,
  TTrigger extends LazyOverlayTriggerLike = LazyOverlayTriggerLike,
>(options: LazyOverlayLoaderOptions<TResult, TTrigger>): LazyOverlayLoader<TTrigger> {
  const {
    busyTarget = null,
    getBusyTarget,
    getDocument,
    isBlocked,
    cancelOnRetrigger = true,
    checkFocusShift = false,
    onBeforeLoad,
    load,
    onSuccess,
    onAbort,
    onError,
    onCancel,
  } = options;

  let loading = false;
  let requestId = 0;
  let activeBusyTarget: LazyOverlayBusyTargetLike | null = null;
  let activeTrigger: TTrigger | null = null;

  function clearBusyState(): void {
    loading = false;
    activeBusyTarget?.removeAttribute('aria-busy');
    activeBusyTarget = null;
  }

  function resolveDoc(): LazyOverlayDocumentLike | null {
    if (getDocument) {
      return getDocument() ?? null;
    }
    return typeof document !== 'undefined' ? document : null;
  }

  function cancel(cancelOptions: { announceCancel?: boolean } = {}): boolean {
    if (!loading) {
      return false;
    }
    const triggerForCancel = activeTrigger;
    requestId += 1;
    clearBusyState();
    activeTrigger = null;
    onCancel?.({
      announceCancel: Boolean(cancelOptions.announceCancel),
      trigger: triggerForCancel,
    });
    return true;
  }

  function handleEscape(event: LazyOverlayEscapeEventLike): boolean {
    if (!loading || event.key !== 'Escape') {
      return false;
    }
    event.preventDefault();
    event.stopImmediatePropagation?.();
    cancel({ announceCancel: true });
    return true;
  }

  async function trigger(triggerEl: TTrigger | null = null): Promise<boolean> {
    if (loading) {
      if (cancelOnRetrigger) {
        cancel({ announceCancel: true });
      }
      return false;
    }
    if (isBlocked?.()) {
      return false;
    }

    const currentRequestId = ++requestId;
    const resolvedBusyTarget =
      (getBusyTarget ? getBusyTarget(triggerEl) : undefined) ?? busyTarget ?? triggerEl ?? null;

    loading = true;
    activeTrigger = triggerEl;
    activeBusyTarget = resolvedBusyTarget;
    activeBusyTarget?.setAttribute('aria-busy', 'true');

    onBeforeLoad?.({ trigger: triggerEl });

    const signal: LazyOverlayLoadSignal = {
      requestId: currentRequestId,
      isCancelled: () => currentRequestId !== requestId,
    };

    let result: TResult;
    try {
      result = await load({ signal, trigger: triggerEl });
    } catch (error) {
      if (currentRequestId === requestId) {
        clearBusyState();
        activeTrigger = null;
        onError?.(error, { trigger: triggerEl });
      }
      return false;
    }

    if (currentRequestId !== requestId) {
      return false;
    }

    clearBusyState();
    activeTrigger = null;

    if (isBlocked?.()) {
      onAbort?.({ reason: 'blocked', trigger: triggerEl });
      return false;
    }

    if (checkFocusShift) {
      const doc = resolveDoc();
      if (hasFocusMovedElsewhere(doc?.activeElement, triggerEl, doc)) {
        onAbort?.({ reason: 'focus-moved', trigger: triggerEl });
        return false;
      }
    }

    onSuccess(result, { trigger: triggerEl });
    return true;
  }

  return {
    isLoading: () => loading,
    getRequestId: () => requestId,
    trigger,
    cancel,
    handleEscape,
  };
}
