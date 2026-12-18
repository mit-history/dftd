import { existsSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { execFileSync } from "node:child_process";
import { file, json, iso, record } from "./standardizer.js";

export function french(rows) {
  return rows.map(r => record("french", iso(r.date), r.title, r.author_name ?? r.author,
    r.genre, null, /[;|]|\s+\/\s+/));
}

function frenchRows() {
  // Reuse the project's API loader and local snapshot when available.
  const cache = "../.observablehq/cache/data/french-performances.json";
  const rows = existsSync(file(cache)) ? json(cache) : JSON.parse(execFileSync(process.execPath,
    [fileURLToPath(file("french-performances.json.js"))],
    { cwd: fileURLToPath(file("../../")), maxBuffer: 64 * 1024 * 1024 }));
  if (!rows.length) throw new Error("French performance data unavailable");
  return rows;
}

export default function load() {
  return french(frenchRows());
}
