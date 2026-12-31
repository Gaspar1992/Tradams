export interface RenderableController {
  render?: (...args: unknown[]) => unknown;
}

export interface ControllerRenderHookOptions {
  onAfterRender?: () => void;
  onFinally?: () => void;
}

export interface ControllerRenderHook {
  restore: () => void;
}

export function patchControllerRender(
  controller: RenderableController | null | undefined,
  options: ControllerRenderHookOptions = {},
): ControllerRenderHook | null {
  if (!controller || typeof controller.render !== 'function') {
    return null;
  }

  const target = controller;
  const { onAfterRender, onFinally } = options;
  const hadOwnRender = Object.prototype.hasOwnProperty.call(target, 'render');
  const originalRender = controller.render;
  let restored = false;

  const wrappedRender = function (this: unknown, ...args: unknown[]) {
    let result: unknown;
    try {
      result = originalRender.apply(this, args);
      if (!restored) {
        onAfterRender?.();
      }
    } finally {
      if (!restored) {
        onFinally?.();
      }
    }
    return result;
  };

  target.render = wrappedRender;

  function restore(): void {
    if (restored) return;
    restored = true;
    if (target.render === wrappedRender) {
      if (hadOwnRender) {
        target.render = originalRender;
      } else {
        delete target.render;
      }
    }
  }

  return { restore };
}
