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
}

/**
 * Creates a deduplicated `<link rel="stylesheet">` loader with error recovery,
 * matching the pattern in `guideDrawerLazy.ts`.
 */
export function createLazyStylesheetLoader(
  options: LazyStylesheetOptions,
): (doc?: LazyStylesheetDocumentLike) => Promise<void> {
  const { href, dataAttr } = options;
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
    stylesheetPromise = new Promise<void>((resolve) => {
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
          resolve();
        },
        { once: true },
      );
      doc.head.appendChild(link);
    });
    return stylesheetPromise;
  };
}
