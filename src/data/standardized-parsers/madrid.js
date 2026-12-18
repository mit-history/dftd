import { dateParts, record, sheet, text, workbook } from "./standardizer.js";

const months = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split(" ");

const normalize = value => value.trim().replace(/\s+/g, " ").toLowerCase();

function authorCredits(value, titles) {
  if (!value) return [];
  const parts = value.split(/[;|]/).map(part => part.trim());
  const heading = normalize(parts[0]).replace(/\s*\(miscelánea\)$/, "");
  if (titles.some(a => titles.some(b => a !== b && heading === a + " y " + b))) return [];
  return parts.filter(part => !titles.includes(normalize(part)));
}

export function madrid(rows, place) {
  const source = place === "Teatro de la Cruz" ? "teatro de la cruz" : "teatro del principe";
  const result = [];
  for (const r of rows) {
    const [, d, month, y] = /^(\d{1,2})\s*([a-z]+)\s*(\d{4})$/i.exec(
      String(r["Performance Date"]).trim()) ?? [];
    const when = dateParts(y, months.indexOf(month?.toLowerCase()) + 1, d);
    const titles = [1, 2, 3].map(i => text(r[`Play ${i} Title`]));
    const program = titles.filter(Boolean).map(normalize);
    for (const [index, title] of titles.entries()) {
      const i = index + 1;
      if (!title) continue;
      const credits = [1, 2].flatMap(n => authorCredits(text(r[`Author ${n} Play ${i} Name`]), program));
      result.push(record(source, when, title, credits, r[`Play ${i} Genre`], place, /[,;|]/));
    }
  }
  return result;
}

export default function load() {
  const book = workbook("madrid-database.xlsx");
  return ["Teatro de la Cruz", "Teatro del Príncipe"].flatMap(place => madrid(sheet(book, place), place));
}
