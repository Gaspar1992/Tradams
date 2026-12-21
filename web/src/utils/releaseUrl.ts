export const ALLOWED_RELEASE_URL_PREFIX = 'https://github.com/Gaspar1992/Tradams/releases/';

const ALLOWED_RELEASE_ORIGIN = 'https://github.com';
const ALLOWED_RELEASE_PATH_PREFIX = '/Gaspar1992/Tradams/releases/';
const CONTROL_CHAR_REGEX = /[\u0000-\u001f\u007f]/;

/**
 * Validates that a release URL is a clean HTTPS URL pointing to the
 * Gaspar1992/Tradams GitHub releases path without credentials,
 * control characters, or path traversal.
 */
export function isValidReleaseUrl(value: string): boolean {
  if (typeof value !== 'string' || value.length === 0) {
    return false;
  }

  if (value !== value.trim() || CONTROL_CHAR_REGEX.test(value)) {
    return false;
  }

  let parsed: URL;
  try {
    parsed = new URL(value);
  } catch {
    return false;
  }

  return (
    parsed.protocol === 'https:' &&
    parsed.origin === ALLOWED_RELEASE_ORIGIN &&
    parsed.username === '' &&
    parsed.password === '' &&
    parsed.pathname.startsWith(ALLOWED_RELEASE_PATH_PREFIX) &&
    parsed.href.startsWith(ALLOWED_RELEASE_URL_PREFIX)
  );
}

/**
 * Asserts that a release URL is valid and returns it, throwing an Error
 * at build time if a non-HTTPS or off-origin URL reaches a template.
 */
export function assertValidReleaseUrl(value: string): string {
  if (!isValidReleaseUrl(value)) {
    throw new Error(
      `Invalid releaseUrl "${String(value)}": must be an HTTPS URL starting with ${ALLOWED_RELEASE_URL_PREFIX}`,
    );
  }

  return value;
}
