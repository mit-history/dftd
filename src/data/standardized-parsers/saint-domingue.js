import { iso, record, sheet, workbook } from "./standardizer.js";

export function saintDomingue(rows) {
  return rows.filter(r => r["date of performance"] != null).map(r => {
    const raw = r["date of performance"];
    // Excel serial dates here predate 1900 and are negative.
    const day = typeof raw === "number"
      ? new Date(Date.UTC(1899, 11, 30) + Math.floor(raw) * 86400000).toISOString() : raw;
    return record("saint-domingue", iso(day), r["Works mentioned"], r.author,
      r.genre, r["Performance Location"], /[,;|]/);
  });
}

export default function load() {
  return saintDomingue(sheet(workbook("saint_domingue/saint_domingue.xlsx"), "export"));
}
