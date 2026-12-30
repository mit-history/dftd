// taken from https://observablehq.com/framework/data-loaders

import {csvFormat} from "d3-dsv";
import {readFile} from "fs";
import {parse} from "csv-parse/sync";

readFile("src/data/dutch_data_with_receipts.csv", "utf8", (err, data) => {
    const parsed = parse(data, { columns: true });
    const transformed = parsed.map((record) => ({
        year: (new Date(record.date)).getFullYear(),
        date: record.date,
        receipts: record.receipts,
    }))
    process.stdout.write(csvFormat(transformed));
});

`Query made to https://lod.uba.uva.nl/CREATE/ONSTAGE/sparql to get this data:

PREFIX schema: <https://schema.org/>
PREFIX owl: <http://www.w3.org/2002/07/owl#>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>

SELECT
  ?date
  ?playTitle
  (SAMPLE(?firstAuthorName) AS ?authorName)
  ?originalTitle
  (SAMPLE(?firstOriginalAuthorName) AS ?originalAuthorName)
  ?receipts
WHERE {
  VALUES (?theaterEvent) { (schema:TheatreEvent) (schema:TheaterEvent) }


  ?work schema:headline ?playTitle ;
        schema:creator ?author .
  ?author schema:name ?firstAuthorName .
  ?revenue schema:value ?receipts .

  ?performance schema:workPerformed ?work .
  ?show a ?theaterEvent ;
        schema:subEvent ?performance ;
        schema:startDate ?date ;
        schema:result ?revenue .
  OPTIONAL {
    ?work schema:isBasedOn ?original .
    ?original schema:creator ?originalAuthor .
    ?originalAuthor schema:name ?firstOriginalAuthorName .
    ?original schema:headline ?originalTitle .
  }

  FILTER (
    ?date >= "1638-01-01"^^xsd:date &&
    ?date <= "1815-12-31"^^xsd:date
  )
}
GROUP BY ?date ?playTitle ?authorName ?originalTitle ?receipts
ORDER BY ?date`
