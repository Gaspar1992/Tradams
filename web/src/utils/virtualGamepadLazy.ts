import virtualGamepadCssUrl from '../styles/virtualGamepad.css?url';
import { createLazyStylesheetLoader } from './lazyStylesheet';

export const ensureVirtualGamepadStylesheet = createLazyStylesheetLoader({
  href: virtualGamepadCssUrl,
  dataAttr: 'data-virtual-gamepad-styles',
});

export { createVirtualGamepadController } from './virtualGamepad';
