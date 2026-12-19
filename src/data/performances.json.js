// Standardized data for Observable and the author compiler.
// node src/data/performances.json.js --write       regenerate the combined JSON
// node src/data/performances.json.js --csv         export every source
// node src/data/performances.json.js --csv madrid  export just Madrid
import { mkdirSync, writeFileSync } from "node:fs";
import { pathToFileURL } from "node:url";
import { csvFormat } from "d3-dsv";
import { file } from "./standardized-parsers/standardizer.js";
import loadDutch from "./standardized-parsers/amsterdam.js";
import loadFrench from "./standardized-parsers/paris.js";
import loadLondon from "./standardized-parsers/london.js";
import loadNewOrleans from "./standardized-parsers/new-orleans.js";
import loadSaintDomingue from "./standardized-parsers/saint-domingue.js";
import loadMadrid from "./standardized-parsers/madrid.js";
import loadDanish from "./standardized-parsers/copenhagen.js";

const sources = new Map([
  ["amsterdam", loadDutch],
  ["paris", loadFrench],
  ["london", loadLondon],
  ["new-orleans", loadNewOrleans],
  ["saint-domingue", loadSaintDomingue],
  ["madrid", loadMadrid],
  ["copenhagen", loadDanish]
]);

export function load() {
  return [...sources.values()].flatMap(parse => parse());
}

const columns = ["source", "date", "year", "title", "authors", "genre", "place"];

function exportCsv(keys) {
  for (const key of keys) {
    if (!sources.has(key)) throw new Error(`Unknown source "${key}". Choose from ${[...sources.keys()].join(", ")}`);
  }
  const output = file("standardized-data/");
  mkdirSync(output, { recursive: true });
  for (const key of keys) {
    const rows = sources.get(key)();
    if (!rows.length) throw new Error(`No records returned for ${key}`);
    // Keep surname commas intact. Multiple authors share one cell, as in Amsterdam.
    const values = rows.map(row => ({ ...row, authors: row.authors.join("; ") }));
    const fields = "viaf_id" in rows[0] ? [...columns, "viaf_id", "wikidata_id"] : columns;
    writeFileSync(new URL(`${key}.csv`, output), csvFormat(values, fields) + "\n");
    console.log(`${key}.csv: ${rows.length} records`);
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const [mode, ...keys] = process.argv.slice(2);
  if (mode === "--csv") {
    exportCsv(keys.length ? keys : [...sources.keys()]);
  } else if (mode === "--write") {
    const rows = load();
    mkdirSync(file("../../dist/"), { recursive: true });
    writeFileSync(file("../../dist/performances.json"), JSON.stringify(rows));
    console.log(`Wrote ${rows.length} records to dist/performances.json`);
  } else if (!mode) {
    process.stdout.write(JSON.stringify(load()));
  } else {
    throw new Error("Expected --csv [source ...], --write or no arguments");
  }
}
