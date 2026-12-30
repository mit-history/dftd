import { csvFormat } from "d3-dsv";
import { readFileSync } from "fs";
import { parse } from "csv-parse/sync";

const rows = parse(readFileSync("src/data/london/All-DL-Receipts.csv", "utf8"), {
  columns: true,
  bom: true,
  skip_empty_lines: true,
  relax_column_count: true
});

const pounds = r =>
  Number(r["Total Pounds"] || 0) + Number(r["Total Shillings"] || 0) / 20 + Number(r["Total Pence"] || 0) / 240;

const out = rows
  .filter(r => r["Category"] === "Door Receipts")
  .map(r => ({date: r["Payment Date"], receipts: pounds(r)}));

process.stdout.write(csvFormat(out));
