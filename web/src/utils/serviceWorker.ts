export const SW_READY_EVENT = 'tradams:sw-ready';

export interface OfflineBadgeState {
  visible: boolean;
  mode: 'hidden' | 'ready' | 'offline';
  label: string;
}

export interface OfflineRecoveryMessage {
  title: string;
  message: string;
  statusMessage: string;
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

export function getOfflineRecoveryConfig(
  stage: 'cdn' | 'disk',
  options: { online: boolean; status?: number },
): OfflineRecoveryMessage {
  if (stage === 'cdn') {
    if (!options.online) {
      return {
        title: 'Sin conexión: el emulador aún no está en caché',
        message:
          'TradAms necesita una primera visita con conexión a internet para guardar en caché el emulador RVMPlayer y el disco TradAms.dsk. Cuando recuperes la conexión, pulsa Reintentar carga para descargarlo y habilitar el juego sin conexión.',
        statusMessage:
          'Sin conexión y sin copia en caché del emulador RVMPlayer. Conéctate una vez y pulsa Reintentar carga.',
      };
    }
    return {
      title: 'No se pudo cargar el emulador RVMPlayer',
      message:
        'No se pudo conectar con cdn.rvmplayer.org. Comprueba tu conexión o bloqueador de contenido, reintenta la carga o descarga el juego para emulador local.',
      statusMessage: 'No se pudo cargar el emulador RVMPlayer desde cdn.rvmplayer.org.',
    };
  }

  if (!options.online) {
    return {
      title: 'Sin conexión: TradAms.dsk aún no está en caché',
      message:
        'TradAms requiere una visita previa con conexión a internet para almacenar la imagen de disco TradAms.dsk en caché. Recupera la conexión y pulsa Reintentar carga para jugar sin conexión.',
      statusMessage:
        'Sin conexión y sin copia en caché de TradAms.dsk. Conéctate una vez y pulsa Reintentar carga.',
    };
  }

  const detail = options.status ? `HTTP ${options.status}` : 'error de red';
  return {
    title: 'No se pudo descargar la imagen de disco (.DSK)',
    message: `No se pudo obtener TradAms.dsk (${detail}). Comprueba tu conexión, reintenta la carga o descarga el juego para emulador local.`,
    statusMessage: `No se pudo descargar TradAms.dsk (${detail}).`,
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
