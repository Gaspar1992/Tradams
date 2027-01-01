import guideDrawerCssUrl from '../styles/guideDrawer.css?url';
import { createLazyStylesheetLoader } from './lazyStylesheet';
import {
  getItemIconKind,
  mountGuideDrawer,
  type GuideDrawerController,
  type GuideItemIconKind,
  type GuideTabId,
  type MountGuideDrawerOptions,
} from './guideDrawerClient';

export const ensureGuideDrawerStylesheet = createLazyStylesheetLoader({
  href: guideDrawerCssUrl,
  dataAttr: 'data-guide-drawer-styles',
  errorMessage: 'Failed to load GuideDrawer stylesheet',
});

export async function loadAndMountGuideDrawer(
  options: MountGuideDrawerOptions,
): Promise<GuideDrawerController> {
  await ensureGuideDrawerStylesheet(options.dialog.ownerDocument);
  return mountGuideDrawer(options);
}

export {
  getItemIconKind,
  mountGuideDrawer,
  type GuideDrawerController,
  type GuideItemIconKind,
  type GuideTabId,
  type MountGuideDrawerOptions,
};
