// Remembers the list the reviewer last opened a site from, so the site page can
// offer "Previous" and "Next" through that same list. In memory only.

let current = null;

export function setBrowseList(ids, label, href) {
  current = { ids, label, href };
}

/** Neighbors of a site in the last list, or null when it is not in that list. */
export function browseContext(locationId) {
  if (!current) return null;
  const index = current.ids.indexOf(locationId);
  if (index === -1) return null;
  return {
    label: current.label,
    href: current.href,
    position: index + 1,
    total: current.ids.length,
    previous: index > 0 ? current.ids[index - 1] : null,
    next: index < current.ids.length - 1 ? current.ids[index + 1] : null,
  };
}
