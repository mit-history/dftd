import { withAuthorLinks, iso, json, record } from "./standardizer.js";

export function danish(rows, works) {
  const roles = new Set(["Playwright", "Librettist", "Author", "Composer", "Choreographer"]);
  const byPerformance = new Map();
  for (const work of works) {
    for (const production of work.productions ?? []) {
      for (const perf of production.performances ?? []) {
        const id = String(perf.id);
        if (!byPerformance.has(id)) byPerformance.set(id, new Set());
        byPerformance.get(id).add(work);
      }
    }
  }
  return rows.flatMap(r => {
    const linked = byPerformance.get(String(r.id));
    const fallback = (r.formatted_title || r.production?.formatted_title)?.split(/ by The Royal Danish Theatre| by Italian/)[0];
    const items = linked?.size ? [...linked] : [...(r.production?.works ?? [])];
    if (!items.length) items.push({});
    return items.map(work => {
      const people = (work.contributors ?? []).filter(c => c.roles?.some(role => roles.has(role.title)))
        .map(c => c.person).filter(p => p?.name);
      const genre = work.genres?.map(g => g.name).filter(Boolean).join("; ") || work.genre?.name;
      return withAuthorLinks(record("danish", iso(r.date), work.title || fallback,
        people.length ? people.map(p => p.name) : work.author?.name ?? work.author, genre, r.place?.name),
        people.length ? people : work.author?.name ? [work.author] : []);
    });
  });
}

export default function load() {
  return danish(json("danish-performances.json"), json("danish-works.json"));
}
