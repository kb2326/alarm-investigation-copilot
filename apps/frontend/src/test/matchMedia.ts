/**
 * jsdom has no matchMedia. This installs a stand-in that answers `(min-width: Npx)` and
 * `(max-width: Npx)` queries (the only forms the app uses) for a fixed viewport width.
 */
export function mockMatchMedia(width: number): void {
  const matches = (query: string): boolean => {
    const clauses = [...query.matchAll(/\((min|max)-width:\s*(\d+)px\)/g)];
    if (clauses.length === 0) return false;
    return clauses.every(([, kind, px]) => {
      const limit = Number(px);
      return kind === "min" ? width >= limit : width <= limit;
    });
  };
  window.matchMedia = (query: string): MediaQueryList =>
    ({
      matches: matches(query),
      media: query,
      onchange: null,
      addEventListener: () => {},
      removeEventListener: () => {},
      addListener: () => {},
      removeListener: () => {},
      dispatchEvent: () => false,
    }) as MediaQueryList;
}
