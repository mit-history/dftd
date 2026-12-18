import { dateParts, record, sheet, text, workbook } from "./standardizer.js";

const months = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split(" ");
export function madrid(rows, place) {
  const source = place === "Teatro de la Cruz" ? "teatro de la cruz" : "teatro del principe";
  const result = [];
  for (const r of rows) {
    const [, d, month, y] = /^(\d{1,2})\s*([a-z]+)\s*(\d{4})$/i.exec(
      String(r["Performance Date"]).trim()) ?? [];
    const when = dateParts(y, months.indexOf(month?.toLowerCase()) + 1, d);
    // Only the first three slots are structured. "Play 4" contains free-form program notes.
    for (const i of [1, 2, 3]) {
      const title = text(r[`Play ${i} Title`]);
      if (!title) continue;
      const credits = [1, 2].map(n => r[`Author ${n} Play ${i} Name`]);
      result.push(record(source, when, title, credits, r[`Play ${i} Genre`], place));
    }
  }
  return result;
}

export default function load() {
  const book = workbook("madrid-database.xlsx");
  return ["Teatro de la Cruz", "Teatro del Príncipe"].flatMap(place => madrid(sheet(book, place), place));
}
