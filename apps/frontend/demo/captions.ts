import type { Page } from "@playwright/test";

/** Browser-side hooks the init script defines. */
interface CaptionWindow {
  __setCaption?: (text: string) => void;
}

/**
 * Adds a dark-slate caption bar along the bottom of every page the demo opens. Test-only: it is
 * injected with `addInitScript`, so nothing here ships in the product bundle. The page area is
 * shortened by the bar's height so the app's own footer (the composer) is never covered.
 */
export async function installCaptions(page: Page): Promise<void> {
  await page.addInitScript(() => {
    const BAR_PX = 104;
    const KEY = "__demo_caption";
    const style = document.createElement("style");
    style.textContent = `
      html { height: calc(100vh - ${BAR_PX}px) !important; overflow: hidden; }
      #demo-caption {
        position: fixed; left: 0; right: 0; bottom: 0; height: ${BAR_PX}px; z-index: 2147483647;
        box-sizing: border-box; padding: 0 48px; display: flex; align-items: center;
        background: #1e293b; color: #f8fafc; border-top: 4px solid #38bdf8;
        font: 600 32px/1.25 system-ui, -apple-system, "Segoe UI", sans-serif;
      }`;
    const bar = document.createElement("div");
    bar.id = "demo-caption";
    bar.setAttribute("aria-hidden", "true");
    bar.textContent = sessionStorage.getItem(KEY) ?? "";
    // At init time the document may have no root element yet, so mount once it exists.
    const mount = () => document.documentElement.append(style, bar);
    if (document.documentElement) mount();
    else document.addEventListener("DOMContentLoaded", mount, { once: true });
    (window as unknown as CaptionWindow).__setCaption = (text: string) => {
      sessionStorage.setItem(KEY, text);
      bar.textContent = text;
    };
  });
}

/** Shows "N · text" in the bar. Keep the text short and plain: it has to be read in seconds. */
export async function caption(page: Page, step: number, text: string): Promise<void> {
  const line = `${step} · ${text}`;
  await page.evaluate((t) => (window as unknown as CaptionWindow).__setCaption?.(t), line);
}
