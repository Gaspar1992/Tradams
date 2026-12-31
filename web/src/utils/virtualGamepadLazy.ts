import virtualGamepadCssUrl from '../styles/virtualGamepad.css?url';
import { createLazyStylesheetLoader } from './lazyStylesheet';
import {
  createVirtualGamepadController,
  type VirtualGamepadController,
  type VirtualGamepadOptions,
} from './virtualGamepad';

export const ensureVirtualGamepadStylesheet = createLazyStylesheetLoader({
  href: virtualGamepadCssUrl,
  dataAttr: 'data-virtual-gamepad-styles',
});

export async function loadAndCreateVirtualGamepadController(
  options: VirtualGamepadOptions,
): Promise<VirtualGamepadController> {
  const doc =
    options.doc && 'head' in options.doc && 'createElement' in options.doc
      ? (options.doc as unknown as Document)
      : document;
  await ensureVirtualGamepadStylesheet(doc);
  return createVirtualGamepadController(options);
}

export {
  createVirtualGamepadController,
  type VirtualGamepadController,
  type VirtualGamepadOptions,
};
