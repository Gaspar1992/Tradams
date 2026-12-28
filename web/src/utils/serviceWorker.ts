export const SW_READY_EVENT = 'tradams:sw-ready';

export interface OfflineBadgeState {
  visible: boolean;
  mode: 'hidden' | 'ready' | 'offline';
  label: string;
}

export function normalizeSwBasePath(baseUrl = '/Tradams/'): string {
  let normalized = String(baseUrl || '/').trim();
  if (!normalized.startsWith('/')) {
    normalized = `/${normalized}`;
  }
  if (!normalized.endsWith('/')) {
    normalized = `${normalized}/`;
  }
  return normalized;
}

export function resolveOfflineBadgeState(input: {
  swReady: boolean;
  online: boolean;
}): OfflineBadgeState {
  if (!input.online) {
    return {
      visible: true,
      mode: 'offline',
      label: 'Modo sin conexión',
    };
  }
  if (input.swReady) {
    return {
      visible: true,
      mode: 'ready',
      label: 'Listo sin conexión',
    };
  }
  return {
    visible: false,
    mode: 'hidden',
    label: '',
  };
}

declare global {
  interface Window {
    __tradamsSwReady?: boolean;
  }
}

export function markServiceWorkerReady(): void {
  if (typeof window === 'undefined') return;
  if (window.__tradamsSwReady) return;
  window.__tradamsSwReady = true;
  window.dispatchEvent(new CustomEvent(SW_READY_EVENT));
}

export async function registerTradamsServiceWorker(
  baseUrl = '/Tradams/',
): Promise<ServiceWorkerRegistration | null> {
  if (typeof navigator === 'undefined' || !('serviceWorker' in navigator)) {
    return null;
  }

  const scope = normalizeSwBasePath(baseUrl);
  const swUrl = `${scope}sw.js`;

  const trackWorker = (worker: ServiceWorker | null | undefined) => {
    if (!worker) return;
    if (worker.state === 'activated') {
      markServiceWorkerReady();
      return;
    }
    worker.addEventListener('statechange', () => {
      if (worker.state === 'activated') {
        markServiceWorkerReady();
      }
    });
  };

  navigator.serviceWorker.addEventListener('message', (event: MessageEvent) => {
    if (event.data && event.data.type === 'TRADAMS_SW_READY') {
      markServiceWorkerReady();
    }
  });

  navigator.serviceWorker.addEventListener('controllerchange', () => {
    markServiceWorkerReady();
  });

  navigator.serviceWorker.ready
    .then((readyReg) => {
      if (readyReg.active) {
        markServiceWorkerReady();
      }
    })
    .catch(() => {
      // Ignore ready promise rejection in restricted contexts.
    });

  try {
    const registration = await navigator.serviceWorker.register(swUrl, { scope });

    if (registration.active) {
      markServiceWorkerReady();
    }
    trackWorker(registration.installing);
    trackWorker(registration.waiting);

    registration.addEventListener('updatefound', () => {
      trackWorker(registration.installing);
    });

    return registration;
  } catch {
    return null;
  }
}
