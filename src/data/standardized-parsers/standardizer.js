import { readFileSync } from "node:fs";
import { csvParse } from "d3-dsv";
import XLSX from "xlsx";

const file = name => new URL("../" + name, import.meta.url);
const json = name => JSON.parse(readFileSync(file(name), "utf8"));
const csv = name => csvParse(readFileSync(file(name), "utf8").replace(/^\uFEFF/, ""));
function sheet(book, name) {
  if (!book.Sheets[name]) throw new Error(`Missing worksheet: ${name}`);
  return XLSX.utils.sheet_to_json(book.Sheets[name]);
}
const workbook = name => XLSX.read(readFileSync(file(name)));

function text(value) {
  const s = String(value ?? "").trim();
  return /^(?:null|unknown|none|n\/a|ull\]|…)?$/i.test(s) ? null : s;
}

function dateParts(year, month, day) {
  const y = Number(year), m = Number(month), d = Number(day);
  if (!Number.isInteger(y) || y < 1000 || y > 9999) return { date: null, year: null };
  const dt = new Date(Date.UTC(y, m - 1, d));
  const valid = dt.getUTCFullYear() === y && dt.getUTCMonth() === m - 1 && dt.getUTCDate() === d;
  return { date: valid ? dt.toISOString().slice(0, 10) : null, year: y };
}

function iso(value) {
  const match = /^(\d{4})-?(\d{2})-?(\d{2})(?:T.*| AD)?$/.exec(String(value).trim());
  return dateParts(...(match?.slice(1) ?? []));
}

function record(source, when, title, credit, genre, place, separator = /[;|]/) {
  const credits = Array.isArray(credit) ? credit : [credit];
  // Madrid occasionally has a year in an author column.
  const names = credits.flatMap(c => String(c ?? "").split(separator))
    .map(text).filter(name => name && /\p{L}/u.test(name));
  return { source, ...when, title: text(title), authors: [...new Set(names)],
    genre: text(genre), place: text(place) };
}

export { file, json, csv, workbook, sheet, text, dateParts, iso, record };

// Keep long identifiers as strings. Ignore query strings and fragments on VIAF links.
function viafId(value) {
  const raw = text(value);
  if (!raw) return null;
  if (typeof value === "number" && !Number.isSafeInteger(value)) {
    throw new Error("VIAF ID must be supplied as a string: " + raw);
  }
  const match = raw.match(/^(?:https?:\/\/(?:www\.)?viaf\.org\/viaf\/)?([1-9]\d*)\/?(?:[?#].*)?$/i);
  if (!match) throw new Error("Invalid VIAF identifier: " + raw);
  return match[1];
}

function wikidataId(value) {
  const raw = text(value);
  if (!raw || raw === "DNE") return null;
  const match = raw.match(/^(?:https?:\/\/(?:www\.)?wikidata\.org\/(?:wiki|entity)\/)?(Q[1-9]\d*)\/?(?:[?#].*)?$/i);
  if (!match) throw new Error("Invalid Wikidata identifier: " + raw);
  return match[1].toUpperCase();
}

// Keep both columns aligned with authors, including unlinked collaborators.
export function withAuthorLinks(row, people = []) {
  const ids = row.authors.map(name => {
    const matches = people.filter(p => text(p.name) === name);
    const viafs = new Set(), qids = new Set();
    for (const person of matches) {
      const viaf = viafId(person.viaf_id ?? person.VIAF ?? person.SameAs?.link_viaf);
      const qid = wikidataId(person.wikidata_id ?? person.Wikidata ?? person.SameAs?.link_wikidata);
      if (viaf) viafs.add(viaf);
      if (qid) qids.add(qid);
    }
    return [viafs.size === 1 ? [...viafs][0] : null, qids.size === 1 ? [...qids][0] : null];
  });
  const column = i => ids.some(pair => pair[i]) ? ids.map(pair => pair[i]).join(";") : null;
  row.viaf_id = column(0);
  row.wikidata_id = column(1);
  return row;
}
