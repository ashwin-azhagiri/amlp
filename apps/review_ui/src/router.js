// Hash router: #/queue, #/sites/159818, #/map?category=High. Hash URLs work
// from any static server and can be shared or bookmarked.

export function parseHash(hash = location.hash) {
  const raw = hash.replace(/^#/, "") || "/queue";
  const [path, queryString = ""] = raw.split("?");
  return { path: path.replace(/\/+$/, "") || "/queue", query: new URLSearchParams(queryString) };
}

/**
 * @param {Array<{pattern: RegExp, name: string, view: Function}>} routes
 * @param {(match: {route, params: string[], query: URLSearchParams}) => void} onRoute
 */
export function startRouter(routes, onRoute) {
  function resolve() {
    const { path, query } = parseHash();
    for (const route of routes) {
      const match = path.match(route.pattern);
      if (match) return onRoute({ route, params: match.slice(1).map(decodeURIComponent), query });
    }
    return onRoute({ route: null, params: [], query });
  }
  window.addEventListener("hashchange", resolve);
  resolve();
}

/** Update the query string of the current route without adding history entries. */
export function replaceQuery(query) {
  const { path } = parseHash();
  const text = query.toString();
  history.replaceState(null, "", `${location.pathname}${location.search}#${path}${text ? `?${text}` : ""}`);
}
