import { csv, iso, record, text } from "./standardizer.js";

export function dutch(rows) {
  return rows.map(r => record("dutch", iso(r.date), text(r.originalTitle) ?? r.playTitle,
    text(r.originalAuthorName) ?? r.authorName, r.genre, null));
}

export default function load() {
  return dutch(csv("dutch_data_1638_1815.csv"));
}
