import { withAuthorLinks, csv, iso, record } from "./standardizer.js";

export function london(rows) {
  return rows.filter(r => ["Covent Garden", "Drury Lane"].includes(r.Theatre))
    .map(r => withAuthorLinks(record(r.Theatre.toLowerCase(), iso(r.EventDate), r.PerformanceTitle,
      r.AuthorName, r.TheatronomicsGenreLabel, r.Theatre),
      [{ name: r.AuthorName, viaf_id: r.AuthorVIAF, wikidata_id: r.AuthorWikidata }]));
}

export default function load() {
  return london(csv("london/LSDB-TransnationalStages-Sample.csv"));
}
