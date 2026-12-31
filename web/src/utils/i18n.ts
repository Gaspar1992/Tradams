import {
  getLocalStorage,
  readStorageItem,
  writeStorageItem,
  type StorageLike,
} from './storage.ts';

export type { StorageLike };

export type Locale = 'es' | 'en';

export const LOCALE_STORAGE_KEY = 'tradams.locale.v1';
export const LOCALE_CHANGE_EVENT = 'tradams:localechange';

const ES_TRANSLATIONS = {
  // Layout & Navigation
  'skip.main': 'Saltar al contenido principal',
  'nav.aria': 'Navegación principal',
  'nav.play': 'Jugar CPC 6128',
  'nav.guide': 'Guía',
  'nav.releases': 'Evolutivo & Devlog',
  'nav.testing': 'Testing & Benchmarks',
  'nav.engineering': 'Ingeniería Z80',
  'nav.githubReleases': 'Lanzamientos en GitHub',
  'nav.langSwitcher': 'Selector de idioma',
  'footer.tagline': 'TradAms · Roguelike Z80 para Amstrad CPC 6128',
  'footer.repo': 'Repositorio GitHub',
  'footer.docs': 'Documentación Académica',

  // Hero & Stage
  'hero.subtitle': 'Roguelike en ensamblador Z80 para Amstrad CPC 6128 · CPCtelera · Mode 1 · AY-3-8912',
  'stage.screenAria': 'Pantalla del emulador Amstrad CPC 6128',
  'stage.overlayAria': 'Inicio del emulador Amstrad CPC 6128',

  // Launch overlay
  'launch.subtitle': 'AMSTRAD CPC 6128 · AUDIO AY-3-8912',
  'launch.cta': 'Jugar en CPC 6128',
  'launch.hintPrefix': 'Haz clic o pulsa',
  'launch.hintSuffix': 'para iniciar con audio y teclado activos',
  'launch.keysAria': 'Resumen de controles',
  'launch.keyMove': 'Moverse',
  'launch.keyShoot': 'Disparar',
  'launch.keyMine': 'Mina',
  'launch.keyDash': 'Dash',
  'launch.footerReady': 'CPC 6128 listo',
  'launch.footerBooting': 'Arrancando CPC 6128...',

  // Boot phases
  'boot.starting': 'Iniciando Amstrad CPC 6128...',
  'boot.restarting': 'Reiniciando Amstrad CPC 6128...',
  'boot.running': 'Ejecutando run"tradams...',
  'boot.syncing': 'Sincronizando audio y teclado...',

  // Virtual gamepad
  'vpad.sectionAria': 'Controles táctiles virtuales',
  'vpad.slidingDpadAria': 'Cruceta direccional deslizante de 8 direcciones WASD',
  'vpad.dirUpAria': 'Arriba (W)',
  'vpad.dirDownAria': 'Abajo (S)',
  'vpad.dirLeftAria': 'Izquierda (A)',
  'vpad.dirRightAria': 'Derecha (D)',
  'vpad.actionsAria': 'Botones de acción',
  'vpad.shootSub': 'Disparar',
  'vpad.mineSub': 'Mina',
  'vpad.mineDesc': 'Colocar mina',
  'vpad.dashSub': 'Dash',
  'vpad.dashDesc': 'Dash defensivo',
  'vpad.pauseSub': 'Pausa',
  'vpad.pauseDesc': 'Pausa y minimapa',
  'vpad.codeSub': 'Código',
  'vpad.codeDesc': 'Introducir código en menú',
  'vpad.audioSub': 'Audio',
  'vpad.audioDesc': 'Silenciar audio',
  'vpad.aimPadAria': 'Pad de apuntado y disparo en 4 direcciones',
  'vpad.aimUpAria': 'Apuntar y disparar arriba',
  'vpad.aimDownAria': 'Apuntar y disparar abajo',
  'vpad.aimLeftAria': 'Apuntar y disparar izquierda',
  'vpad.aimRightAria': 'Apuntar y disparar derecha',
  'vpad.aimLabel': 'AIM',
  'vpad.opacityLabel': 'Opacidad',
  'vpad.scaleLabel': 'Escala',
  'vpad.shownAnnounce': 'Controles táctiles mostrados.',
  'vpad.hiddenAnnounce': 'Controles táctiles ocultos.',

  // Audio controls
  'audio.groupAria': 'Controles de audio',
  'audio.muteAction': 'Silenciar',
  'audio.unmuteAction': 'Activar',
  'audio.volumeAria': 'Volumen de audio',
  'audio.mutedValueText': 'Silenciado (0%)',
  'audio.fallbackTitle': 'Control de volumen no disponible en modo de respaldo; usa el botón Silenciar.',

  // Toolbar
  'toolbar.aria': 'Controles del emulador y descargas',
  'toolbar.focus': 'Activar Audio & Teclado',
  'toolbar.controls': 'Configurar Controles',
  'toolbar.restart': 'Reiniciar CPC',
  'toolbar.pause': 'Pausar / Minimapa (P)',
  'toolbar.fullscreenEnter': 'Pantalla Completa',
  'toolbar.fullscreenExit': 'Salir de Pantalla Completa',
  'toolbar.exitFullscreenAria': 'Salir de pantalla completa',
  'toolbar.exitFullscreenShort': 'Salir',
  'toolbar.crtMode': 'Modo CRT',
  'toolbar.pixelCrispMode': 'Modo Píxel Nítido',
  'toolbar.crtModeOnAnnounce': 'Modo CRT activado.',
  'toolbar.crtModeOffAnnounce': 'Modo Píxel Nítido activado.',
  'toolbar.screenshot': 'Capturar pantalla (F12)',
  'toolbar.guide': 'Guía de Objetos',
  'toolbar.downloadDsk': 'Descargar .DSK',
  'toolbar.downloadCdt': 'Descargar .CDT',
  'toolbar.changelogCount': 'Ver Evolutivo ({count} Releases)',
  'toolbar.touchControls': 'Controles Táctiles',
  'toolbar.hintPrefix': 'Atajo en pantalla completa:',
  'toolbar.hintOr': 'o',
  'toolbar.hintPause': 'para Pausa & minimapa',
  'toolbar.hintRestartKey': 'reiniciar',
  'toolbar.hintMenuKey': 'menú',
  'toolbar.hintMute': 'para silenciar audio',
  'toolbar.hintScreenshot': 'para capturar pantalla',
  'toolbar.hintFooter': '«Reiniciar CPC» reinicia en frío la RAM · El foco vuelve automáticamente al juego',

  // Offline status badge
  'offline.ready': 'Listo sin conexión',
  'offline.mode': 'Modo sin conexión',

  // Screenshot capture feedback
  'screenshot.booting': 'Espera a que termine de arrancar el emulador antes de capturar pantalla.',
  'screenshot.notStarted': 'Inicia primero el emulador para capturar pantalla.',
  'screenshot.savedClipboard': 'Captura guardada: {filename} · Copiada al portapapeles',
  'screenshot.saved': 'Captura guardada: {filename}',
  'screenshot.failed': 'No se pudo capturar la pantalla del emulador.',

  // Guide drawer chrome
  'guide.title': 'GUÍA DE OBJETOS Y JEFES',
  'guide.openExternal': 'Abrir en nueva pestaña',
  'guide.closeAria': 'Cerrar guía (Escape)',
  'guide.tablistAria': 'Secciones de la guía',
  'guide.tabItems': 'Objetos ({count})',
  'guide.tabBosses': 'Jefes ({count})',
  'guide.tabHud': 'Indicadores HUD',
  'guide.searchLabel': 'Buscar objeto, reliquia o efecto',
  'guide.searchPlaceholder': 'Buscar objeto, reliquia o efecto...',
  'guide.filterGroupAria': 'Filtrar objetos por categoría',
  'guide.filterAll': 'Todos ({count})',
  'guide.filterBase': 'Base',
  'guide.filterTier1': 'Tier 1',
  'guide.filterTier2': 'Tier 2',
  'guide.filterTier3': 'Tier 3',
  'guide.filterTier4': 'Tier 4',
  'guide.filterBossRelic': 'Reliquias de Jefe',
  'guide.resultsStatus': 'Mostrando {visible} de {total} objetos',
  'guide.emptyMessage': 'No hay objetos que coincidan con la búsqueda o el filtro activo.',
  'guide.resetFilters': 'Mostrar todos los objetos',
  'guide.hudFlagTitle': 'Indicador HUD {flag}',
  'guide.bossesIntro':
    'Derrotar a cualquier jefe desbloquea la sala y suelta una reliquia exclusiva sin repetición del pool de partida (IDs #25–#36).',
  'guide.bossPattern': 'Patrón',
  'guide.bossDamageWindow': 'Ventana de daño',
  'guide.bossTip': 'Consejo',
  'guide.hudPreviewAria': 'Vista previa del banner de recogida en el HUD Mode 1',
  'guide.hudCaption':
    'Banner centrado en fila 2 durante 1 s al recoger objetos, comprar en tienda o reclamar reliquias.',
  'guide.pauseRunning': 'Emulador en pausa · RAM intacta',
  'guide.pauseIdle': 'Guía rápida · Amstrad CPC 6128',
  'guide.resumeBtn': 'Volver al juego',
  'guide.openedAnnounce': 'Guía de objetos y jefes abierta.',
  'guide.loadErrorAnnounce': 'No se pudo cargar la guía de objetos y jefes. Inténtalo de nuevo.',
  'guide.loadCancelledAnnounce': 'Carga de la guía cancelada.',

  // Restart dialog
  'restart.title': '¿Reiniciar el Amstrad CPC?',
  'restart.body': 'Se perderá la partida actual y el progreso en memoria RAM, pero podrás restaurar tus tiers guardados en el portal tras el reinicio.',
  'restart.hint': 'Pulsa Escape o Cancelar para volver al teclado del emulador.',
  'restart.cancel': 'Cancelar',
  'restart.confirm': 'Confirmar reinicio',
  'restart.cancelledAnnounce': 'Reinicio cancelado.',

  // Telemetry strip
  'telemetry.latestVersion': 'Última versión:',
  'telemetry.readDevlog': 'Leer devlog técnico →',
  'telemetry.binary': 'Binario (.bin)',
  'telemetry.maxAddr': 'Dirección máxima',
  'telemetry.freeRam': 'RAM Libre',
  'telemetry.z80Tests': 'Tests Z80',
  'telemetry.passed': 'superados',

  // Controls & Tier codes cards
  'controls.heading': 'CONTROLES',
  'controls.move': ' — Moverse',
  'controls.shoot': ' — Disparar',
  'controls.mine': ' — Colocar mina',
  'controls.dash': ' — Dash defensivo',
  'controls.pause': ' — Pausa & minimapa',
  'controls.restartPause': ' (en pausa) — Reiniciar partida (mantiene tiers)',
  'controls.menuPause': ' (en pausa) — Volver al menú principal',
  'controls.code': ' (en menú) — Introducir código',
  'controls.mute': ' — Silenciar audio',
  'controls.screenshot': ' — Capturar pantalla (PNG)',
  'tiers.heading': 'PROGRESO DE TIERS',
  'tiers.savedLabel': 'Progreso guardado:',
  'tiers.savedNone': 'Sin tiers guardados',
  'tiers.savedValue': 'Nivel {level} desbloqueado ({code})',
  'tiers.restoreBtn': 'Restaurar en CPC',
  'tiers.restoreBtnBusy': 'Enviando...',
  'tiers.recordLabel': 'Registrar código de Victoria',
  'tiers.saveBtn': 'Guardar',
  'tiers.levelLabel': 'Nivel {level}',
  'tiers.statusUnlocked': 'Desbloqueado',
  'tiers.statusLocked': 'Bloqueado',
  'tiers.hintNoProgress': 'Guarda un código de Victoria para restaurarlo tras recargar.',
  'tiers.hintStartEmulator': 'Inicia el emulador CPC para restaurar {code}.',
  'tiers.hintPaused': 'Reanuda el emulador en el menú principal para restaurar {code}.',
  'tiers.hintReady': 'Listo en el menú principal del CPC',
  'tiers.statusInjecting': 'Introduciendo {code} en el CPC...',
  'tiers.statusRestored': 'Código {code} enviado al CPC. Si no estabas en el menú principal, pulsa X en pausa y reintenta.',
  'tiers.statusCancelled': 'Restauración cancelada.',
  'tiers.statusSaved': 'Progreso guardado localmente ({code}). Listo en el menú principal del CPC.',
  'tiers.statusSavedStart': 'Progreso guardado localmente ({code}). Inicia el CPC para restaurarlo.',
  'tiers.statusAlreadySaved': 'Nivel {level} ({code}) ya estaba desbloqueado en tu progreso guardado.',
  'tiers.statusInvalid': 'Código no válido. Usa T1R4, T2R8, T312 o T416.',

  // Controls modal
  'modal.title': 'CONFIGURAR CONTROLES',
  'modal.closeAria': 'Cerrar modal',
  'modal.presetsAria': 'Preajustes de teclado',
  'modal.presetArrows': 'Flechas',
  'modal.presetCustom': 'Personalizado',
  'modal.gamepadNone': 'Sin mando conectado',
  'modal.gamepadDetected': 'Mando detectado: {label}',
  'modal.inputTabsAria': 'Modo de entrada',
  'modal.tabKeyboard': 'Teclado',
  'modal.tabGamepad': 'Mando (Gamepad)',
  'modal.tabTouch': 'Táctil',
  'modal.touchAimModeLabel': 'Modo de disparo táctil',
  'modal.touchAimTwinStick': 'Doble stick',
  'modal.touchAimClassic': 'Clásico',
  'modal.touchAimNote': 'Doble stick permite moverte y disparar en 4 direcciones a la vez. Clásico restaura el botón único SPACE.',
  'modal.touchOpacityLabel': 'Opacidad de controles táctiles',
  'modal.touchScaleLabel': 'Escala de controles táctiles',
  'modal.touchOpacityAnnounce': 'Opacidad táctil ajustada al {pct}%.',
  'modal.touchScaleAnnounce': 'Escala táctil ajustada al {pct}%.',
  'modal.touchAimModeAnnounce': 'Modo táctil cambiado a {mode}.',
  'modal.colAction': 'Acción',
  'modal.colKey': 'Tecla asignada',
  'modal.colButton': 'Botón asignado',
  'modal.deadzoneLabel': 'Zona muerta stick izquierdo',
  'modal.gamepadNote': 'El stick izquierdo y la cruceta (D-Pad) controlan el movimiento automáticamente.',
  'modal.reset': 'Restablecer',
  'modal.save': 'Guardar',
  'modal.openedAnnounce': 'Modal de configuración de controles abierto.',
  'modal.savedAnnounce': 'Configuración de controles guardada.',
  'modal.resetFeedback': 'Controles restablecidos a los valores por defecto (QWERTY).',
  'modal.resetAnnounce': 'Controles restablecidos a QWERTY por defecto.',
  'modal.presetApplied': 'Preajuste {label} aplicado.',
  'modal.presetAppliedAnnounce': 'Preajuste de teclado {label} aplicado.',
  'modal.promptKey': 'Pulsa una tecla para "{action}"...',
  'modal.promptButton': 'Pulsa un botón del mando para "{action}"...',
  'modal.connectGamepadHint': 'Conecta un mando y pulsa un botón para reasignar.',
  'modal.noGamepadAnnounce': 'No hay ningún mando conectado.',
  'modal.deadzoneAnnounce': 'Zona muerta ajustada al {pct}%.',
  'modal.assigned': '{action} asignado a {input}.',
  'modal.assignedSwapped': '{action} asignado a {input} (intercambiado con {swapped}).',
  'modal.gamepadConnectedAnnounce': 'Mando conectado: {label}.',
  'modal.gamepadDisconnectedAnnounce': 'Mando desconectado.',
  'modal.autoPauseOnBlur': 'Pausar al cambiar de pestaña o ventana',

  // Auto-pause overlay
  'autoPause.heading': 'Juego en pausa',
  'autoPause.subtitle': 'Pausado automáticamente al salir de la pestaña',
  'autoPause.resume': 'Reanudar partida',
  'autoPause.hintPrefix': 'Haz clic o pulsa',
  'autoPause.hintSuffix': 'para continuar con audio activo',
  'autoPause.footer': 'Auto-pausa activa · Configurable en Configurar Controles',
  'autoPause.announced': 'Juego pausado automáticamente.',

  // Action names
  'action.up': 'Arriba',
  'action.down': 'Abajo',
  'action.left': 'Izquierda',
  'action.right': 'Derecha',
  'action.shoot': 'Disparar',
  'action.shootUp': 'Disparar arriba',
  'action.shootDown': 'Disparar abajo',
  'action.shootLeft': 'Disparar izquierda',
  'action.shootRight': 'Disparar derecha',
  'action.mine': 'Colocar mina',
  'action.dash': 'Dash defensivo',
  'action.pause': 'Pausa & minimapa',
  'action.mute': 'Silenciar audio',

  // Recovery panels & runtime feedback
  'recovery.retry': 'Reintentar carga',
  'recovery.retrying': 'Reintentando...',
  'recovery.retryingRvmAnnounce': 'Reintentando carga de RVMPlayer...',
  'recovery.networkError': 'error de red',
  'recovery.webglTitle': 'WebGL no disponible en este navegador',
  'recovery.webglMessage':
    'RVMPlayer requiere WebGL para renderizar el Amstrad CPC 6128. Habilita WebGL en tu navegador o descarga el juego para emulador local.',
  'recovery.webglStatus': 'WebGL no está disponible; usa los enlaces de descarga DSK o CDT.',
  'recovery.cdnTitle': 'No se pudo cargar el emulador RVMPlayer',
  'recovery.cdnMessage':
    'No se pudo conectar con cdn.rvmplayer.org. Comprueba tu conexión o bloqueador de contenido, reintenta la carga o descarga el juego para emulador local.',
  'recovery.cdnStatus': 'No se pudo cargar el emulador RVMPlayer desde cdn.rvmplayer.org.',
  'recovery.diskTitle': 'No se pudo descargar la imagen de disco (.DSK)',
  'recovery.diskMessage':
    'No se pudo obtener TradAms.dsk ({detail}). Comprueba tu conexión, reintenta la carga o descarga el juego para emulador local.',
  'recovery.diskStatus': 'No se pudo descargar TradAms.dsk ({detail}).',
  'recovery.runtimeTitle': 'Error al iniciar el emulador Amstrad CPC 6128',
  'recovery.runtimeMessage':
    'RVMPlayer encontró un error inesperado al arrancar TradAms. Reintenta la carga o descarga el juego para emulador local.',
  'recovery.runtimeStatus': 'Error al iniciar el emulador Amstrad CPC 6128.',

  // Emulator a11y & runtime announcements
  'emu.canvasAria': 'Pantalla interactiva del emulador Amstrad CPC 6128 TradAms',
  'emu.logoActivated': 'Emulador Amstrad CPC 6128 activado.',
  'emu.volumeAria': 'Volumen del emulador Amstrad CPC',
  'emu.ctrlPause': 'Pausar emulador',
  'emu.ctrlMute': 'Silenciar audio',
  'emu.ctrlCrt': 'Alternar filtro CRT',
  'emu.ctrlAbout': 'Acerca de RVMPlayer',
  'emu.ctrlFullscreen': 'Pantalla completa',
  'emu.ctrlUnknown': 'Control del emulador',
  'emu.pausedAnnounce': 'Emulador en pausa.',
  'emu.resumedAnnounce': 'Emulador reanudado.',
  'emu.mutedAnnounce': 'Audio silenciado.',
  'emu.unmutedAnnounce': 'Audio activado.',
  'emu.crtOnAnnounce': 'Filtro CRT activado.',
  'emu.crtOffAnnounce': 'Filtro CRT desactivado.',
  'emu.aboutDialogAria': 'Acerca de Retro Virtual Machine Player',
  'emu.aboutClose': 'Cerrar',
  'emu.aboutOpenedAnnounce': 'Cuadro de diálogo Acerca de RVMPlayer abierto.',
  'emu.aboutClosedAnnounce': 'Cuadro de diálogo Acerca de RVMPlayer cerrado.',
  'emu.fullscreenOnAnnounce': 'Pantalla completa activada.',
  'emu.fullscreenOffAnnounce': 'Pantalla completa desactivada.',
  'emu.startedAnnounce': 'Emulador Amstrad CPC 6128 iniciado.',
  'emu.readyAnnounce':
    'Emulador Amstrad CPC 6128 listo. Puedes jugar con teclado, mando o controles táctiles.',
  'emu.focusActiveAnnounce': 'Teclado y audio del emulador activados.',
  'emu.focusIdleAnnounce': 'Pulsa Jugar en CPC 6128 para iniciar el emulador.',
  'emu.focusBootingAnnounce': 'El emulador Amstrad CPC 6128 se está iniciando.',
  'emu.pauseToggledAnnounce': 'Pausa y minimapa alternados (tecla P).',
  'emu.fullscreenUnsupported': 'Tu navegador no admite el modo de pantalla completa.',
  'emu.fullscreenError': 'No se pudo cambiar el modo de pantalla completa en este navegador.',
} as const;

export type TranslationKey = keyof typeof ES_TRANSLATIONS;

const EN_TRANSLATIONS: Record<TranslationKey, string> = {
  // Layout & Navigation
  'skip.main': 'Skip to main content',
  'nav.aria': 'Main navigation',
  'nav.play': 'Play CPC 6128',
  'nav.guide': 'Guide',
  'nav.releases': 'Changelog & Devlog',
  'nav.testing': 'Testing & Benchmarks',
  'nav.engineering': 'Z80 Engineering',
  'nav.githubReleases': 'GitHub Releases',
  'nav.langSwitcher': 'Language switcher',
  'footer.tagline': 'TradAms · Z80 Roguelike for Amstrad CPC 6128',
  'footer.repo': 'GitHub Repository',
  'footer.docs': 'Academic Documentation',

  // Hero & Stage
  'hero.subtitle': 'Z80 Assembly Roguelike for Amstrad CPC 6128 · CPCtelera · Mode 1 · AY-3-8912',
  'stage.screenAria': 'Amstrad CPC 6128 emulator screen',
  'stage.overlayAria': 'Amstrad CPC 6128 emulator launcher',

  // Launch overlay
  'launch.subtitle': 'AMSTRAD CPC 6128 · AY-3-8912 AUDIO',
  'launch.cta': 'Play on CPC 6128',
  'launch.hintPrefix': 'Click or press',
  'launch.hintSuffix': 'to start with audio and keyboard active',
  'launch.keysAria': 'Controls summary',
  'launch.keyMove': 'Move',
  'launch.keyShoot': 'Shoot',
  'launch.keyMine': 'Mine',
  'launch.keyDash': 'Dash',
  'launch.footerReady': 'CPC 6128 ready',
  'launch.footerBooting': 'Booting CPC 6128...',

  // Boot phases
  'boot.starting': 'Starting Amstrad CPC 6128...',
  'boot.restarting': 'Restarting Amstrad CPC 6128...',
  'boot.running': 'Running run"tradams...',
  'boot.syncing': 'Syncing audio and keyboard...',

  // Virtual gamepad
  'vpad.sectionAria': 'Virtual touch controls',
  'vpad.slidingDpadAria': '8-way sliding WASD directional pad',
  'vpad.dirUpAria': 'Up (W)',
  'vpad.dirDownAria': 'Down (S)',
  'vpad.dirLeftAria': 'Left (A)',
  'vpad.dirRightAria': 'Right (D)',
  'vpad.actionsAria': 'Action buttons',
  'vpad.shootSub': 'Shoot',
  'vpad.mineSub': 'Mine',
  'vpad.mineDesc': 'Place mine',
  'vpad.dashSub': 'Dash',
  'vpad.dashDesc': 'Defensive dash',
  'vpad.pauseSub': 'Pause',
  'vpad.pauseDesc': 'Pause and minimap',
  'vpad.codeSub': 'Code',
  'vpad.codeDesc': 'Enter code in menu',
  'vpad.audioSub': 'Audio',
  'vpad.audioDesc': 'Mute audio',
  'vpad.aimPadAria': '4-way directional aim and fire pad',
  'vpad.aimUpAria': 'Aim and fire up',
  'vpad.aimDownAria': 'Aim and fire down',
  'vpad.aimLeftAria': 'Aim and fire left',
  'vpad.aimRightAria': 'Aim and fire right',
  'vpad.aimLabel': 'AIM',
  'vpad.opacityLabel': 'Opacity',
  'vpad.scaleLabel': 'Scale',
  'vpad.shownAnnounce': 'Touch controls shown.',
  'vpad.hiddenAnnounce': 'Touch controls hidden.',

  // Audio controls
  'audio.groupAria': 'Audio controls',
  'audio.muteAction': 'Mute',
  'audio.unmuteAction': 'Unmute',
  'audio.volumeAria': 'Audio volume',
  'audio.mutedValueText': 'Muted (0%)',
  'audio.fallbackTitle': 'Volume control unavailable in fallback mode; use the Mute button.',

  // Toolbar
  'toolbar.aria': 'Emulator controls and downloads',
  'toolbar.focus': 'Activate Audio & Keyboard',
  'toolbar.controls': 'Configure Controls',
  'toolbar.restart': 'Restart CPC',
  'toolbar.pause': 'Pause / Minimap (P)',
  'toolbar.fullscreenEnter': 'Fullscreen',
  'toolbar.fullscreenExit': 'Exit Fullscreen',
  'toolbar.exitFullscreenAria': 'Exit fullscreen',
  'toolbar.exitFullscreenShort': 'Exit',
  'toolbar.crtMode': 'CRT Mode',
  'toolbar.pixelCrispMode': 'Crisp Pixel Mode',
  'toolbar.crtModeOnAnnounce': 'CRT Mode enabled.',
  'toolbar.crtModeOffAnnounce': 'Crisp Pixel Mode enabled.',
  'toolbar.screenshot': 'Take Screenshot (F12)',
  'toolbar.guide': 'Item Guide',
  'toolbar.downloadDsk': 'Download .DSK',
  'toolbar.downloadCdt': 'Download .CDT',
  'toolbar.changelogCount': 'View Changelog ({count} Releases)',
  'toolbar.touchControls': 'Touch Controls',
  'toolbar.hintPrefix': 'Fullscreen shortcut:',
  'toolbar.hintOr': 'or',
  'toolbar.hintPause': 'for Pause & minimap',
  'toolbar.hintRestartKey': 'restart',
  'toolbar.hintMenuKey': 'menu',
  'toolbar.hintMute': 'to mute audio',
  'toolbar.hintScreenshot': 'to take a screenshot',
  'toolbar.hintFooter': '"Restart CPC" cold-reboots RAM · Focus returns to the game automatically',

  // Offline status badge
  'offline.ready': 'Ready offline',
  'offline.mode': 'Offline mode',

  // Screenshot capture feedback
  'screenshot.booting': 'Wait for the emulator to finish booting before taking a screenshot.',
  'screenshot.notStarted': 'Start the emulator first to take a screenshot.',
  'screenshot.savedClipboard': 'Screenshot saved: {filename} · Copied to clipboard',
  'screenshot.saved': 'Screenshot saved: {filename}',
  'screenshot.failed': 'Could not capture the emulator screen.',

  // Guide drawer chrome
  'guide.title': 'ITEMS & BOSSES GUIDE',
  'guide.openExternal': 'Open in new tab',
  'guide.closeAria': 'Close guide (Escape)',
  'guide.tablistAria': 'Guide sections',
  'guide.tabItems': 'Items ({count})',
  'guide.tabBosses': 'Bosses ({count})',
  'guide.tabHud': 'HUD Indicators',
  'guide.searchLabel': 'Search item, relic, or effect',
  'guide.searchPlaceholder': 'Search item, relic, or effect...',
  'guide.filterGroupAria': 'Filter items by category',
  'guide.filterAll': 'All ({count})',
  'guide.filterBase': 'Base',
  'guide.filterTier1': 'Tier 1',
  'guide.filterTier2': 'Tier 2',
  'guide.filterTier3': 'Tier 3',
  'guide.filterTier4': 'Tier 4',
  'guide.filterBossRelic': 'Boss Relics',
  'guide.resultsStatus': 'Showing {visible} of {total} items',
  'guide.emptyMessage': 'No items match the current search or active filter.',
  'guide.resetFilters': 'Show all items',
  'guide.hudFlagTitle': 'HUD indicator {flag}',
  'guide.bossesIntro':
    'Defeating any boss unlocks the room and drops an exclusive non-repeating relic from the run pool (IDs #25–#36).',
  'guide.bossPattern': 'Pattern',
  'guide.bossDamageWindow': 'Damage window',
  'guide.bossTip': 'Tip',
  'guide.hudPreviewAria': 'Mode 1 HUD pickup banner preview',
  'guide.hudCaption':
    'Centered banner on row 2 for 1 s when picking up items, buying in the shop, or claiming relics.',
  'guide.pauseRunning': 'Emulator paused · RAM intact',
  'guide.pauseIdle': 'Quick guide · Amstrad CPC 6128',
  'guide.resumeBtn': 'Back to game',
  'guide.openedAnnounce': 'Items and bosses guide opened.',
  'guide.loadErrorAnnounce': 'Could not load the items and bosses guide. Please try again.',
  'guide.loadCancelledAnnounce': 'Guide loading cancelled.',

  // Restart dialog
  'restart.title': 'Restart the Amstrad CPC?',
  'restart.body': 'Your current run and progress in RAM will be lost, but you can restore your saved portal tiers after restarting.',
  'restart.hint': 'Press Escape or Cancel to return to the emulator keyboard.',
  'restart.cancel': 'Cancel',
  'restart.confirm': 'Confirm restart',
  'restart.cancelledAnnounce': 'Restart cancelled.',

  // Telemetry strip
  'telemetry.latestVersion': 'Latest release:',
  'telemetry.readDevlog': 'Read technical devlog →',
  'telemetry.binary': 'Binary (.bin)',
  'telemetry.maxAddr': 'Highest address',
  'telemetry.freeRam': 'Free RAM',
  'telemetry.z80Tests': 'Z80 Tests',
  'telemetry.passed': 'passed',

  // Controls & Tier codes cards
  'controls.heading': 'CONTROLS',
  'controls.move': ' — Move',
  'controls.shoot': ' — Shoot',
  'controls.mine': ' — Place mine',
  'controls.dash': ' — Defensive dash',
  'controls.pause': ' — Pause & minimap',
  'controls.restartPause': ' (while paused) — Restart run (keeps tiers)',
  'controls.menuPause': ' (while paused) — Return to main menu',
  'controls.code': ' (in menu) — Enter code',
  'controls.mute': ' — Mute audio',
  'controls.screenshot': ' — Take screenshot (PNG)',
  'tiers.heading': 'TIER PROGRESSION',
  'tiers.savedLabel': 'Saved progress:',
  'tiers.savedNone': 'No tiers saved yet',
  'tiers.savedValue': 'Level {level} unlocked ({code})',
  'tiers.restoreBtn': 'Restore in CPC',
  'tiers.restoreBtnBusy': 'Restoring...',
  'tiers.recordLabel': 'Record Victory code',
  'tiers.saveBtn': 'Save',
  'tiers.levelLabel': 'Level {level}',
  'tiers.statusUnlocked': 'Unlocked',
  'tiers.statusLocked': 'Locked',
  'tiers.hintNoProgress': 'Save a Victory code to restore it after reloading.',
  'tiers.hintStartEmulator': 'Start the CPC emulator to restore {code}.',
  'tiers.hintPaused': 'Resume the emulator on the main menu to restore {code}.',
  'tiers.hintReady': 'Ready on CPC main menu',
  'tiers.statusInjecting': 'Entering {code} into CPC...',
  'tiers.statusRestored': 'Sent {code} to CPC. If you were not on the main menu, press X in pause and try again.',
  'tiers.statusCancelled': 'Restore cancelled.',
  'tiers.statusSaved': 'Progress saved locally ({code}). Ready on CPC main menu.',
  'tiers.statusSavedStart': 'Progress saved locally ({code}). Start the CPC to restore it.',
  'tiers.statusAlreadySaved': 'Level {level} ({code}) is already unlocked in your saved progress.',
  'tiers.statusInvalid': 'Invalid code. Expected T1R4, T2R8, T312 or T416.',

  // Controls modal
  'modal.title': 'CONFIGURE CONTROLS',
  'modal.closeAria': 'Close modal',
  'modal.presetsAria': 'Keyboard presets',
  'modal.presetArrows': 'Arrows',
  'modal.presetCustom': 'Custom',
  'modal.gamepadNone': 'No gamepad connected',
  'modal.gamepadDetected': 'Gamepad detected: {label}',
  'modal.inputTabsAria': 'Input mode',
  'modal.tabKeyboard': 'Keyboard',
  'modal.tabGamepad': 'Gamepad',
  'modal.tabTouch': 'Touch',
  'modal.touchAimModeLabel': 'Touch fire mode',
  'modal.touchAimTwinStick': 'Twin-stick',
  'modal.touchAimClassic': 'Classic',
  'modal.touchAimNote': 'Twin-stick lets you move and fire in 4 directions simultaneously. Classic restores the single SPACE fire button.',
  'modal.touchOpacityLabel': 'Touch controls opacity',
  'modal.touchScaleLabel': 'Touch controls scale',
  'modal.touchOpacityAnnounce': 'Touch opacity set to {pct}%.',
  'modal.touchScaleAnnounce': 'Touch scale set to {pct}%.',
  'modal.touchAimModeAnnounce': 'Touch mode switched to {mode}.',
  'modal.colAction': 'Action',
  'modal.colKey': 'Assigned key',
  'modal.colButton': 'Assigned button',
  'modal.deadzoneLabel': 'Left stick deadzone',
  'modal.gamepadNote': 'The left stick and D-Pad control movement automatically.',
  'modal.reset': 'Reset',
  'modal.save': 'Save',
  'modal.openedAnnounce': 'Controls configuration modal opened.',
  'modal.savedAnnounce': 'Controls configuration saved.',
  'modal.resetFeedback': 'Controls reset to default values (QWERTY).',
  'modal.resetAnnounce': 'Controls reset to QWERTY defaults.',
  'modal.presetApplied': 'Preset {label} applied.',
  'modal.presetAppliedAnnounce': 'Keyboard preset {label} applied.',
  'modal.promptKey': 'Press a key for "{action}"...',
  'modal.promptButton': 'Press a gamepad button for "{action}"...',
  'modal.connectGamepadHint': 'Connect a gamepad and press a button to remap.',
  'modal.noGamepadAnnounce': 'No gamepad is connected.',
  'modal.deadzoneAnnounce': 'Deadzone set to {pct}%.',
  'modal.assigned': '{action} assigned to {input}.',
  'modal.assignedSwapped': '{action} assigned to {input} (swapped with {swapped}).',
  'modal.gamepadConnectedAnnounce': 'Gamepad connected: {label}.',
  'modal.gamepadDisconnectedAnnounce': 'Gamepad disconnected.',
  'modal.autoPauseOnBlur': 'Pause when switching tab or window',

  // Auto-pause overlay
  'autoPause.heading': 'Game Paused',
  'autoPause.subtitle': 'Automatically paused when leaving the tab',
  'autoPause.resume': 'Resume game',
  'autoPause.hintPrefix': 'Click or press',
  'autoPause.hintSuffix': 'to continue with active audio',
  'autoPause.footer': 'Auto-pause active · Configurable in Configure Controls',
  'autoPause.announced': 'Game automatically paused.',

  // Action names
  'action.up': 'Up',
  'action.down': 'Down',
  'action.left': 'Left',
  'action.right': 'Right',
  'action.shoot': 'Shoot',
  'action.shootUp': 'Shoot up',
  'action.shootDown': 'Shoot down',
  'action.shootLeft': 'Shoot left',
  'action.shootRight': 'Shoot right',
  'action.mine': 'Place mine',
  'action.dash': 'Defensive dash',
  'action.pause': 'Pause & minimap',
  'action.mute': 'Mute audio',

  // Recovery panels & runtime feedback
  'recovery.retry': 'Retry loading',
  'recovery.retrying': 'Retrying...',
  'recovery.retryingRvmAnnounce': 'Retrying RVMPlayer load...',
  'recovery.networkError': 'network error',
  'recovery.webglTitle': 'WebGL unavailable in this browser',
  'recovery.webglMessage':
    'RVMPlayer requires WebGL to render the Amstrad CPC 6128. Enable WebGL in your browser or download the game for a local emulator.',
  'recovery.webglStatus': 'WebGL is unavailable; use the DSK or CDT download links.',
  'recovery.cdnTitle': 'Could not load the RVMPlayer emulator',
  'recovery.cdnMessage':
    'Could not connect to cdn.rvmplayer.org. Check your connection or content blocker, retry loading, or download the game for a local emulator.',
  'recovery.cdnStatus': 'Could not load the RVMPlayer emulator from cdn.rvmplayer.org.',
  'recovery.diskTitle': 'Could not download disk image (.DSK)',
  'recovery.diskMessage':
    'Could not fetch TradAms.dsk ({detail}). Check your connection, retry loading, or download the game for a local emulator.',
  'recovery.diskStatus': 'Could not download TradAms.dsk ({detail}).',
  'recovery.runtimeTitle': 'Error starting the Amstrad CPC 6128 emulator',
  'recovery.runtimeMessage':
    'RVMPlayer encountered an unexpected error while booting TradAms. Retry loading or download the game for a local emulator.',
  'recovery.runtimeStatus': 'Error starting the Amstrad CPC 6128 emulator.',

  // Emulator a11y & runtime announcements
  'emu.canvasAria': 'Interactive Amstrad CPC 6128 TradAms emulator screen',
  'emu.logoActivated': 'Amstrad CPC 6128 emulator activated.',
  'emu.volumeAria': 'Amstrad CPC emulator volume',
  'emu.ctrlPause': 'Pause emulator',
  'emu.ctrlMute': 'Mute audio',
  'emu.ctrlCrt': 'Toggle CRT filter',
  'emu.ctrlAbout': 'About RVMPlayer',
  'emu.ctrlFullscreen': 'Fullscreen',
  'emu.ctrlUnknown': 'Emulator control',
  'emu.pausedAnnounce': 'Emulator paused.',
  'emu.resumedAnnounce': 'Emulator resumed.',
  'emu.mutedAnnounce': 'Audio muted.',
  'emu.unmutedAnnounce': 'Audio unmuted.',
  'emu.crtOnAnnounce': 'CRT filter enabled.',
  'emu.crtOffAnnounce': 'CRT filter disabled.',
  'emu.aboutDialogAria': 'About Retro Virtual Machine Player',
  'emu.aboutClose': 'Close',
  'emu.aboutOpenedAnnounce': 'About RVMPlayer dialog opened.',
  'emu.aboutClosedAnnounce': 'About RVMPlayer dialog closed.',
  'emu.fullscreenOnAnnounce': 'Fullscreen enabled.',
  'emu.fullscreenOffAnnounce': 'Fullscreen exited.',
  'emu.startedAnnounce': 'Amstrad CPC 6128 emulator started.',
  'emu.readyAnnounce':
    'Amstrad CPC 6128 emulator ready. You can play with keyboard, gamepad, or touch controls.',
  'emu.focusActiveAnnounce': 'Emulator keyboard and audio activated.',
  'emu.focusIdleAnnounce': 'Press Play on CPC 6128 to start the emulator.',
  'emu.focusBootingAnnounce': 'The Amstrad CPC 6128 emulator is starting.',
  'emu.pauseToggledAnnounce': 'Pause and minimap toggled (P key).',
  'emu.fullscreenUnsupported': 'Your browser does not support fullscreen mode.',
  'emu.fullscreenError': 'Could not toggle fullscreen mode in this browser.',
};

export const TRANSLATIONS: Readonly<Record<Locale, Readonly<Record<TranslationKey, string>>>> = {
  es: ES_TRANSLATIONS,
  en: EN_TRANSLATIONS,
};

export function normalizeLocale(raw: string | null | undefined): Locale | null {
  if (typeof raw !== 'string') return null;
  const cleaned = raw.trim().toLowerCase();
  if (cleaned === 'es' || cleaned === 'en') {
    return cleaned;
  }
  return null;
}

export function detectBrowserLocale(browserLang?: string | null): Locale {
  if (typeof browserLang === 'string') {
    const cleaned = browserLang.trim().toLowerCase();
    if (cleaned === 'es' || cleaned.startsWith('es-') || cleaned.startsWith('es_')) {
      return 'es';
    }
  }
  return 'en';
}

export function readStoredLocale(storage?: StorageLike | null): Locale | null {
  const target = storage === undefined ? getLocalStorage() : storage;
  return normalizeLocale(readStorageItem(LOCALE_STORAGE_KEY, target));
}

export function writeStoredLocale(locale: Locale, storage?: StorageLike | null): void {
  const target = storage === undefined ? getLocalStorage() : storage;
  writeStorageItem(LOCALE_STORAGE_KEY, locale, target);
}

export function resolveInitialLocale(options: {
  storage?: StorageLike | null;
  browserLang?: string | null;
} = {}): Locale {
  const stored = readStoredLocale(options.storage);
  if (stored) return stored;

  const browserLang =
    options.browserLang !== undefined
      ? options.browserLang
      : typeof navigator !== 'undefined'
        ? navigator.language
        : '';
  return detectBrowserLocale(browserLang);
}

export function t(
  key: TranslationKey,
  locale: Locale,
  params?: Record<string, string | number>,
): string {
  const dict = TRANSLATIONS[locale] ?? TRANSLATIONS.es;
  let value = dict[key] ?? TRANSLATIONS.es[key] ?? key;
  if (params) {
    for (const [paramKey, paramValue] of Object.entries(params)) {
      value = value.replaceAll(`{${paramKey}}`, String(paramValue));
    }
  }
  return value;
}

export const CHROME_LANG_SELECTOR = '.skip-link, .site-header, .site-footer';

export function parseSupportedLocales(raw: string | null | undefined): Locale[] {
  if (typeof raw !== 'string' || !raw.trim()) {
    return ['es'];
  }
  const seen = new Set<Locale>();
  for (const token of raw.split(',')) {
    const normalized = normalizeLocale(token);
    if (normalized) {
      seen.add(normalized);
    }
  }
  return seen.size > 0 ? Array.from(seen) : ['es'];
}

export function resolvePageLang(
  requestedLocale: Locale,
  supportedLocales: readonly Locale[],
): Locale {
  if (supportedLocales.includes(requestedLocale)) {
    return requestedLocale;
  }
  return supportedLocales[0] ?? 'es';
}

export function syncChromeLangAttributes(
  root: ParentNode,
  chromeLocale: Locale,
  pageLang: Locale,
): void {
  const needsOverride = chromeLocale !== pageLang;
  root.querySelectorAll<HTMLElement>(CHROME_LANG_SELECTOR).forEach((el) => {
    if (needsOverride) {
      el.setAttribute('lang', chromeLocale);
    } else {
      el.removeAttribute('lang');
    }
  });
}

export function syncLangPartAttributes(root: ParentNode, pageLang: Locale): void {
  root.querySelectorAll<HTMLElement>('[data-i18n-lang-part]').forEach((el) => {
    const rawPart = el.dataset.i18nLangPart?.trim().toLowerCase();
    if (!rawPart) return;
    if (rawPart === 'page') {
      if (pageLang !== 'es') {
        el.setAttribute('lang', pageLang);
      } else {
        el.removeAttribute('lang');
      }
      return;
    }
    const partLang = normalizeLocale(rawPart);
    if (!partLang) return;
    if (partLang !== pageLang) {
      el.setAttribute('lang', partLang);
    } else {
      el.removeAttribute('lang');
    }
  });
}

export function applyDocumentTranslations(
  root: ParentNode,
  locale: Locale,
  pageLang: Locale = locale,
): void {
  root.querySelectorAll<HTMLElement>('[data-i18n]').forEach((el) => {
    const key = el.dataset.i18n as TranslationKey | undefined;
    if (!key || !(key in TRANSLATIONS.es)) return;
    const params =
      el.dataset.i18nCount !== undefined ? { count: el.dataset.i18nCount } : undefined;
    el.textContent = t(key, locale, params);
  });

  root.querySelectorAll<HTMLElement>('[data-i18n-aria]').forEach((el) => {
    const key = el.dataset.i18nAria as TranslationKey | undefined;
    if (!key || !(key in TRANSLATIONS.es)) return;
    el.setAttribute('aria-label', t(key, locale));
  });

  root.querySelectorAll<HTMLInputElement | HTMLTextAreaElement>('[data-i18n-placeholder]').forEach((el) => {
    const key = el.dataset.i18nPlaceholder as TranslationKey | undefined;
    if (!key || !(key in TRANSLATIONS.es)) return;
    el.setAttribute('placeholder', t(key, locale));
  });

  root.querySelectorAll<HTMLElement>('[data-i18n-title]').forEach((el) => {
    const key = el.dataset.i18nTitle as TranslationKey | undefined;
    if (!key || !(key in TRANSLATIONS.es)) return;
    const params =
      el.dataset.i18nFlag !== undefined ? { flag: el.dataset.i18nFlag } : undefined;
    el.setAttribute('title', t(key, locale, params));
  });

  root.querySelectorAll<HTMLElement>('[data-i18n-suffix]').forEach((el) => {
    const key = el.dataset.i18nSuffix as TranslationKey | undefined;
    if (!key || !(key in TRANSLATIONS.es)) return;
    const translated = t(key, locale);
    const lastNode = el.lastChild;
    if (lastNode && lastNode.nodeType === 3) {
      lastNode.textContent = translated;
    } else {
      el.appendChild(document.createTextNode(translated));
    }
  });

  syncLangPartAttributes(root, pageLang);
}
