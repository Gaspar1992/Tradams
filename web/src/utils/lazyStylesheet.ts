export interface LazyStylesheetLinkLike {
  rel: string;
  href: string;
  setAttribute(name: string, value: string): void;
  addEventListener(type: 'load' | 'error', listener: () => void, options?: { once?: boolean }): void;
  remove(): void;
}

export interface LazyStylesheetDocumentLike {
  querySelector(selector: string): unknown;
  createElement(tagName: 'link'): LazyStylesheetLinkLike;
  head: {
    appendChild(node: LazyStylesheetLinkLike): unknown;
  };
}

export interface LazyStylesheetOptions {
  href: string;
  dataAttr: string;
  errorMessage?: string;
}

/**
 * Creates a deduplicated `<link rel="stylesheet">` loader with error recovery
 * shared across lazy stylesheet callers.
 *
 * When `errorMessage` is provided, load failures reject with `new Error(errorMessage)`;
 * otherwise they resolve after cleanup so callers can degrade gracefully.
 */
export function createLazyStylesheetLoader(
  options: LazyStylesheetOptions,
): (doc?: LazyStylesheetDocumentLike) => Promise<void> {
  const { href, dataAttr, errorMessage } = options;
  let stylesheetPromise: Promise<void> | null = null;

  return function ensureStylesheet(
    doc: LazyStylesheetDocumentLike = document,
  ): Promise<void> {
    if (stylesheetPromise) {
      return stylesheetPromise;
    }
    const existing = doc.querySelector(`link[${dataAttr}]`);
    if (existing) {
      stylesheetPromise = Promise.resolve();
      return stylesheetPromise;
    }
    stylesheetPromise = new Promise<void>((resolve, reject) => {
      const link = doc.createElement('link');
      link.rel = 'stylesheet';
      link.href = href;
      link.setAttribute(dataAttr, 'true');
      link.addEventListener('load', () => resolve(), { once: true });
      link.addEventListener(
        'error',
        () => {
          link.remove();
          stylesheetPromise = null;
          if (errorMessage !== undefined) {
            reject(new Error(errorMessage));
          } else {
            resolve();
          }
        },
        { once: true },
      );
      doc.head.appendChild(link);
    });
    return stylesheetPromise;
  };
}
