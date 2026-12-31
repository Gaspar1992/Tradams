import controlsModalCssUrl from '../styles/controlsModal.css?url';
import { createLazyStylesheetLoader } from './lazyStylesheet';

export const ensureControlsModalStylesheet = createLazyStylesheetLoader({
  href: controlsModalCssUrl,
  dataAttr: 'data-controls-modal-styles',
});
