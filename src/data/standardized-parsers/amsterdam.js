import { withAuthorLinks, csv, iso, record, text } from "./standardizer.js";

export function dutch(rows) {
  return rows.map(r => {
    const prefix = text(r.originalAuthorName) ? "originalAuthor" : "author";
    const credit = r[prefix + "Name"];
    const names = (credit ?? "").split(/[;|]/);
    const ids = field => {
      const raw = r[prefix + field];
      if (!raw) return [];
      const values = raw.split(";");
      if (values.length !== names.length) throw new Error(`Misaligned ${field} for ${credit}`);
      return values;
    };
    const viafs = ids("VIAF"), qids = ids("Wikidata");
    const people = names.map((name, i) => ({ name, viaf_id: viafs[i], wikidata_id: qids[i] }));
    return withAuthorLinks(record("dutch", iso(r.date), text(r.originalTitle) ?? r.playTitle,
      credit, r.genre, null), people);
  });
}

export default function load() {
  return dutch(csv("dutch_data_1638_1815.csv"));
}
