// taken from https://observablehq.com/framework/data-loaders

import {csvFormat} from "d3-dsv";
import {readFile, writeFile} from "fs";
import {parse} from "csv-parse/sync";

readFile("src/data/dutch_data_1638_1815.csv", "utf8", (err, data) => {
    const parsed = parse(data, { columns: true });
    const transformed = parsed.map((record) => ({
        year: (new Date(record.date)).getFullYear(),
        date: record.date,
        title: record.originalTitle || record.playTitle,
        author: record.originalAuthorName || record.authorName
    }))
    process.stdout.write(csvFormat(transformed));
    // const play_titles = [...new Set(transformed.filter(d=>d.date==="1745-09-22"))];
    // console.log(play_titles)
    // const plays_obj = play_titles.reduce((acc, t)=> { acc[t] = null; return acc;}, {})
    // writeFile(`dutch_plays.json`, JSON.stringify(plays_obj, null, 4), 'utf8', e =>{
    //     if (e){
    //         console.error('error writing to file', e);
    //     }else{
    //         console.log(`done`);
    //     }
    // });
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
WHERE {
  VALUES (?theaterEvent) { (schema:TheatreEvent) (schema:TheaterEvent) }


  ?work schema:headline ?playTitle ;
        schema:creator ?author .
  ?author schema:name ?firstAuthorName .

  ?performance schema:workPerformed ?work .
  ?show a ?theaterEvent ;
        schema:subEvent ?performance ;
        schema:startDate ?date .
  OPTIONAL {
    ?work schema:isBasedOn ?original .
    ?original schema:creator ?originalAuthor .
    ?originalAuthor schema:name ?firstOriginalAuthorName .
    ?original schema:headline ?originalTitle .
  }

  FILTER (
    ?date >= "1748-01-01"^^xsd:date &&
    ?date <= "1798-12-31"^^xsd:date
  )
}
GROUP BY ?date ?playTitle ?authorName ?originalTitle
ORDER BY ?date`
