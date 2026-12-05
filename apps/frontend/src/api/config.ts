/** Where the backend lives. Read at call time from /config.js so one build runs anywhere. */
export function apiBaseUrl(): string {
  const url = window.__APP_CONFIG__?.apiBaseUrl ?? "";
  return url.replace(/\/$/, "");
}
