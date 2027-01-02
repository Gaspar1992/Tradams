export function createMockScreenElement(overrides = {}) {
  const attrs = new Map();
  return {
    inert: false,
    getAttribute: (name) => attrs.get(name) ?? null,
    hasAttribute: (name) => attrs.has(name),
    setAttribute: (name, value) => attrs.set(name, String(value)),
    removeAttribute: (name) => attrs.delete(name),
    ...overrides,
  };
}

export function setAttrIfChanged(el, name, value) {
  if (value === null || value === undefined) {
    if (el.hasAttribute(name)) el.removeAttribute(name);
    return;
  }
  const next = String(value);
  if (el.getAttribute(name) !== next) {
    el.setAttribute(name, next);
  }
}
