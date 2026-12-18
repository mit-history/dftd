import { csv, dateParts, record, text } from "./standardizer.js";

export function newOrleans(rows) {
  return rows.filter(r => text(r["works mentioned"]) || text(r.author)).map(r => {
    const [m, d, y] = String(r["date of performance"]).trim().split("/");
    return record("new orleans", dateParts(y || r.year, m, d), r["works mentioned"],
      r.author, r.genre, r["Performance Location"], /[;|&]/);
  });
}

export default function load() {
  return newOrleans(csv("new_orleans/new_o_frequent_performances.csv"));
}
