import { csv, iso, record } from "./standardizer.js";

export function london(rows) {
  return rows.filter(r => ["Covent Garden", "Drury Lane"].includes(r.Theatre))
    .map(r => record(r.Theatre.toLowerCase(), iso(r.EventDate), r.PerformanceTitle,
      r.AuthorName, r.TheatronomicsGenreLabel, r.Theatre));
}

export default function load() {
  return london(csv("london/LSDB-TransnationalStages-Sample.csv"));
}
