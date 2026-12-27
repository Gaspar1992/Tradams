export type ControlInputType = 'keyboard' | 'gamepad';

export interface KeycapAccessibleNameOptions {
  readonly visibleText: string | null | undefined;
  readonly actionLabel: string;
  readonly inputType: ControlInputType;
  readonly isCapturing?: boolean;
}

export const DEFAULT_EMULATOR_LAUNCH_LABEL = 'Iniciar emulador Amstrad CPC 6128';

/**
 * Collapses runs of whitespace and trims leading/trailing whitespace from visible DOM text.
 */
export function normalizeVisibleText(text: string | null | undefined): string {
  if (typeof text !== 'string') return '';
  return text.replace(/\s+/g, ' ').trim();
}

/**
 * Builds a WCAG 2.2 SC 2.5.3 (Techniques G208 / G211) compliant accessible name by placing
 * the exact visible label text at the start of any expanded accessible name.
 */
export function buildAccessibleName(
  visibleText: string | null | undefined,
  description: string | null | undefined,
): string {
  const visible = normalizeVisibleText(visibleText);
  const context = normalizeVisibleText(description);

  if (!visible) return context;
  if (!context) return visible;
  if (visible.toLowerCase() === context.toLowerCase()) return visible;

  return `${visible} — ${context}`;
}

/**
 * Builds the accessible name for a `.keycap-btn` control in ControlsModal so that the
 * visible key/button label or capture prompt always appears at the start of the name.
 */
export function buildKeycapAccessibleName({
  visibleText,
  actionLabel,
  inputType,
  isCapturing = false,
}: KeycapAccessibleNameOptions): string {
  const cleanAction = normalizeVisibleText(actionLabel);
  const context =
    inputType === 'gamepad'
      ? isCapturing
        ? `Esperando botón de mando para ${cleanAction}`
        : `Cambiar botón de mando para ${cleanAction}`
      : isCapturing
        ? `Esperando tecla para ${cleanAction}`
        : `Cambiar tecla para ${cleanAction}`;

  return buildAccessibleName(visibleText, context);
}

/**
 * Builds the accessible name for the mounted RVMPlayer `.rvmLogo` launcher control,
 * starting with its visible text when present and falling back to the Spanish launch label
 * only when visible text is empty.
 */
export function buildEmulatorLaunchLabel(
  visibleText: string | null | undefined,
  fallback: string = DEFAULT_EMULATOR_LAUNCH_LABEL,
): string {
  return buildAccessibleName(visibleText, fallback);
}
