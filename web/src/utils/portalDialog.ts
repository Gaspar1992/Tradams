export interface PortalFocusableLike {
  focus(): void;
}

export interface PortalCancelEventLike {
  preventDefault(): void;
}

export interface PortalBackdropClickEventLike {
  target: unknown;
}

export interface PortalKeyboardEventLike {
  key: string;
  preventDefault(): void;
}

export interface PortalDialogElementLike {
  open: boolean;
  showModal?: () => void;
  close?: () => void;
  setAttribute(name: string, value: string): void;
  removeAttribute(name: string): void;
  addEventListener(type: 'cancel', listener: (event: PortalCancelEventLike) => void): void;
  addEventListener(type: 'close', listener: () => void): void;
  addEventListener(type: 'click', listener: (event: PortalBackdropClickEventLike) => void): void;
}

export interface PortalDialogResumeOptions {
  focusCanvas: boolean;
  announceResume?: boolean;
}

export interface PortalDialogCloseResult {
  announceResume?: boolean;
  skipRestore?: boolean;
}

export interface PortalDialogControllerOptions {
  dialog: PortalDialogElementLike | null;
  fallbackFocusEl?: PortalFocusableLike | null;
  initialFocusEl?: PortalFocusableLike | null;
  getInitialFocusTarget?: () => PortalFocusableLike | null | undefined;
  getActiveElement?: () => PortalFocusableLike | null;
  isBlocked?: () => boolean;
  onBeforeOpen?: () => void;
  releaseSyntheticKeys?: () => void;
  releaseVirtualGamepadKeys?: () => void;
  stopGamepadLoop?: () => void;
  requestAutoPause?: () => void;
  onBeforeShow?: () => void;
  onAfterOpen?: () => void;
  shouldPreventCancel?: (event: PortalCancelEventLike) => boolean;
  onClose?: () => PortalDialogCloseResult | void;
  isModalAutoPaused?: () => boolean;
  resumeFromAutoPause?: (options: PortalDialogResumeOptions) => void;
  canPollGamepad?: () => boolean;
  ensureGamepadLoop?: () => void;
}

export interface PortalDialogController {
  isOpen: () => boolean;
  open: (triggerEl?: PortalFocusableLike | null) => void;
  close: () => void;
  handleEscapeFallback: (event: PortalKeyboardEventLike) => boolean;
}

export interface RovingTabButtonLike {
  dataset: Record<string, string | undefined>;
  classList: {
    toggle(token: string, force?: boolean): boolean;
  };
  getAttribute?(name: string): string | null;
  setAttribute(name: string, value: string): void;
  addEventListener(type: 'click', listener: () => void): void;
  focus(): void;
}

export interface RovingTabPanelLike {
  hidden: boolean;
}

export interface RovingTablistElementLike {
  addEventListener(type: 'keydown', listener: (event: PortalKeyboardEventLike) => void): void;
}

export interface RovingTablistControllerOptions<TTab extends string> {
  tablist?: RovingTablistElementLike | null;
  tabs: Iterable<RovingTabButtonLike>;
  panels: Partial<Record<TTab, RovingTabPanelLike | null | undefined>>;
  tabDatasetKey: string;
  initialTab: TTab;
  resolveTab: (raw: string | undefined) => TTab | null;
  getActiveElement?: () => unknown;
  onBeforeSelect?: (nextTab: TTab) => void;
  onAfterSelect?: (nextTab: TTab) => void;
}

export interface RovingTablistController<TTab extends string> {
  selectTab: (nextTab: TTab, options?: { focusTab?: boolean }) => void;
  getActiveTab: () => TTab;
}

/**
 * Binds shared native <dialog> lifecycle management for portal overlays
 * (ControlsModal and GuideDrawer), including mutual exclusion, focus capture
 * and restoration, input release, modal auto-pause, showModal/open fallback,
 * backdrop click dismissal, and non-showModal Escape fallback.
 */
export function bindPortalDialogController(
  options: PortalDialogControllerOptions,
): PortalDialogController {
  const {
    dialog,
    fallbackFocusEl = null,
    initialFocusEl = null,
    getInitialFocusTarget,
    getActiveElement,
    isBlocked,
    onBeforeOpen,
    releaseSyntheticKeys,
    releaseVirtualGamepadKeys,
    stopGamepadLoop,
    requestAutoPause,
    onBeforeShow,
    onAfterOpen,
    shouldPreventCancel,
    onClose,
    isModalAutoPaused,
    resumeFromAutoPause,
    canPollGamepad,
    ensureGamepadLoop,
  } = options;

  let openState = false;
  let lastFocused: PortalFocusableLike | null = null;

  function handleClosed(): void {
    if (!openState) return;
    openState = false;

    const closeResult = onClose?.();
    if (closeResult?.skipRestore) return;

    if (isModalAutoPaused?.()) {
      if (closeResult && closeResult.announceResume !== undefined) {
        resumeFromAutoPause?.({
          focusCanvas: true,
          announceResume: closeResult.announceResume,
        });
      } else {
        resumeFromAutoPause?.({ focusCanvas: true });
      }
    } else {
      (lastFocused ?? fallbackFocusEl)?.focus();
      if (canPollGamepad?.()) {
        ensureGamepadLoop?.();
      } else {
        stopGamepadLoop?.();
      }
    }
  }

  function open(triggerEl: PortalFocusableLike | null = null): void {
    if (!dialog || openState || isBlocked?.()) return;

    lastFocused = triggerEl ?? getActiveElement?.() ?? fallbackFocusEl ?? null;
    openState = true;

    onBeforeOpen?.();
    releaseSyntheticKeys?.();
    releaseVirtualGamepadKeys?.();
    stopGamepadLoop?.();
    requestAutoPause?.();
    onBeforeShow?.();

    if (typeof dialog.showModal === 'function') {
      if (!dialog.open) {
        dialog.showModal();
      }
    } else {
      dialog.setAttribute('open', '');
    }

    const focusTarget = getInitialFocusTarget ? getInitialFocusTarget() : initialFocusEl;
    focusTarget?.focus();
    onAfterOpen?.();
  }

  function close(): void {
    if (!dialog || !openState) return;
    if (typeof dialog.close === 'function' && dialog.open) {
      dialog.close();
    } else {
      dialog.removeAttribute('open');
      handleClosed();
    }
  }

  function handleEscapeFallback(event: PortalKeyboardEventLike): boolean {
    if (!openState) return false;
    if (
      event.key === 'Escape' &&
      (!dialog || typeof dialog.showModal !== 'function')
    ) {
      event.preventDefault();
      close();
      return true;
    }
    return false;
  }

  if (dialog) {
    if (shouldPreventCancel) {
      dialog.addEventListener('cancel', (event) => {
        if (shouldPreventCancel(event)) {
          event.preventDefault();
        }
      });
    }

    dialog.addEventListener('close', handleClosed);

    dialog.addEventListener('click', (event) => {
      if (event.target === dialog) {
        close();
      }
    });
  }

  return {
    isOpen: () => openState,
    open,
    close,
    handleEscapeFallback,
  };
}

/**
 * Binds WAI-ARIA roving tabindex tab switching and cyclic keyboard navigation
 * (ArrowRight, ArrowLeft, Home, End) for portal overlay tablists.
 */
export function bindRovingTablistController<TTab extends string>(
  options: RovingTablistControllerOptions<TTab>,
): RovingTablistController<TTab> {
  const {
    tablist = null,
    panels,
    tabDatasetKey,
    resolveTab,
    getActiveElement,
    onBeforeSelect,
    onAfterSelect,
  } = options;
  const tabs = Array.from(options.tabs);

  let activeTab: TTab = options.initialTab;

  function selectTab(nextTab: TTab, selectOptions: { focusTab?: boolean } = {}): void {
    activeTab = nextTab;
    onBeforeSelect?.(nextTab);

    let selectedBtn: RovingTabButtonLike | null = null;
    for (const btn of tabs) {
      const isSelected = resolveTab(btn.dataset[tabDatasetKey]) === nextTab;
      btn.classList.toggle('active', isSelected);
      btn.setAttribute('aria-selected', isSelected ? 'true' : 'false');
      btn.setAttribute('tabindex', isSelected ? '0' : '-1');
      if (isSelected) {
        selectedBtn = btn;
      }
    }

    for (const [tabId, panel] of Object.entries(panels) as Array<
      [TTab, RovingTabPanelLike | null | undefined]
    >) {
      if (panel) {
        panel.hidden = tabId !== nextTab;
      }
    }

    onAfterSelect?.(nextTab);

    if (selectOptions.focusTab) {
      selectedBtn?.focus();
    }
  }

  for (const btn of tabs) {
    btn.addEventListener('click', () => {
      const resolved = resolveTab(btn.dataset[tabDatasetKey]);
      if (resolved !== null) {
        selectTab(resolved, { focusTab: false });
      }
    });
  }

  tablist?.addEventListener('keydown', (event) => {
    if (tabs.length === 0) return;

    const activeEl = getActiveElement ? getActiveElement() : null;
    let currentIndex = activeEl != null ? tabs.findIndex((btn) => btn === activeEl) : -1;
    if (currentIndex < 0) {
      currentIndex = tabs.findIndex((btn) => btn.getAttribute?.('aria-selected') === 'true');
    }
    if (currentIndex < 0) {
      currentIndex = tabs.findIndex((btn) => resolveTab(btn.dataset[tabDatasetKey]) === activeTab);
    }
    if (currentIndex < 0) {
      currentIndex = 0;
    }

    let nextIndex: number | null = null;
    if (event.key === 'ArrowRight') {
      nextIndex = (currentIndex + 1) % tabs.length;
    } else if (event.key === 'ArrowLeft') {
      nextIndex = (currentIndex - 1 + tabs.length) % tabs.length;
    } else if (event.key === 'Home') {
      nextIndex = 0;
    } else if (event.key === 'End') {
      nextIndex = tabs.length - 1;
    }
    if (nextIndex === null) return;

    event.preventDefault();
    const nextTab = resolveTab(tabs[nextIndex]?.dataset[tabDatasetKey]);
    if (nextTab !== null) {
      selectTab(nextTab, { focusTab: true });
    }
  });

  return {
    selectTab,
    getActiveTab: () => activeTab,
  };
}
