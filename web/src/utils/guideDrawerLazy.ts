import guideDrawerCssUrl from '../styles/guideDrawer.css?url';
import {
  getItemIconKind,
  mountGuideDrawer,
  type GuideDrawerController,
  type GuideItemIconKind,
  type GuideTabId,
  type MountGuideDrawerOptions,
} from './guideDrawerClient';

let stylesheetPromise: Promise<void> | null = null;

export function ensureGuideDrawerStylesheet(doc: Document = document): Promise<void> {
  if (stylesheetPromise) {
    return stylesheetPromise;
  }
  const existing = doc.querySelector<HTMLLinkElement>('link[data-guide-drawer-styles]');
  if (existing) {
    stylesheetPromise = Promise.resolve();
    return stylesheetPromise;
  }
  stylesheetPromise = new Promise<void>((resolve, reject) => {
    const link = doc.createElement('link');
    link.rel = 'stylesheet';
    link.href = guideDrawerCssUrl;
    link.dataset.guideDrawerStyles = 'true';
    link.addEventListener('load', () => resolve(), { once: true });
    link.addEventListener(
      'error',
      () => {
        link.remove();
        stylesheetPromise = null;
        reject(new Error('Failed to load GuideDrawer stylesheet'));
      },
      { once: true },
    );
    doc.head.appendChild(link);
  });
  return stylesheetPromise;
}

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
