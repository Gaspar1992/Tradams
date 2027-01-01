import assert from 'node:assert/strict';

export function createMockStylesheetDocument() {
  const appendedLinks = [];

  const doc = {
    querySelector(selector) {
      const match = selector.match(/^link\[([^\]]+)\]$/);
      if (!match) return null;
      const attr = match[1];
      return appendedLinks.find((link) => !link.removed && link.attrs.has(attr)) ?? null;
    },
    createElement(tagName) {
      assert.equal(tagName, 'link');
      const listeners = new Map();
      const link = {
        rel: '',
        href: '',
        attrs: new Map(),
        removed: false,
        setAttribute(name, value) {
          this.attrs.set(name, value);
        },
        addEventListener(type, listener) {
          const list = listeners.get(type) ?? [];
          list.push(listener);
          listeners.set(type, list);
        },
        dispatch(type) {
          const list = listeners.get(type) ?? [];
          listeners.set(type, []);
          for (const listener of list) {
            listener();
          }
        },
        remove() {
          this.removed = true;
        },
      };
      return link;
    },
    head: {
      appendChild(node) {
        appendedLinks.push(node);
        return node;
      },
    },
  };

  return { doc, appendedLinks };
}
