const JSON_LD_ESCAPE_MAP: Record<string, string> = {
  '<': '\\u003c',
  '>': '\\u003e',
  '&': '\\u0026',
  '\u2028': '\\u2028',
  '\u2029': '\\u2029',
};

const JSON_LD_ESCAPE_REGEX = /[<>&\u2028\u2029]/g;

/**
 * Serializes a value to valid RFC 8259 JSON safe for embedding inside
 * a <script type="application/ld+json"> HTML element by escaping
 * HTML-sensitive characters and JS line separators as Unicode escapes.
 */
export function serializeJsonLd(value: unknown): string {
  const serialized = JSON.stringify(value);
  if (serialized === undefined) {
    throw new TypeError('JSON-LD value cannot be serialized to JSON');
  }

  return serialized.replace(JSON_LD_ESCAPE_REGEX, (char) => JSON_LD_ESCAPE_MAP[char]);
}
