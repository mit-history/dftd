import {csvFormat} from "d3-dsv";
import {readFile} from "fs";
import {parse} from "csv-parse/sync";

readFile("src/data/french_performances.csv", "utf8", (err, data) => {
    const parsed = parse(data, { columns: true });
    const transformed = parsed.map((record) => ({
        year: (new Date(record.date)).getFullYear(),
        date: record.date,
        title: record.play_title,
        genre: record.genre,
        author: record.author,
        wikidata: record.wikidata_id,
        receipts: record.receipts,
    }))
    process.stdout.write(csvFormat(transformed));
});


/*
Query used to extract the CSV file from https://qlever-rcf.demo.logilab.fr/

PREFIX : <https://ontology.cfregisters.org/2.0/>
PREFIX w3: <http://www.w3.org/2002/07/owl#>
PREFIX rdf: <http://www.w3.org/2000/01/rdf-schema#>
SELECT ?date ?play_title ?genre ?author ?wikidata_id ?receipts
WHERE {
   ?seance :date ?date ;
           :contientLaRepresentation ?representation ;
		   :recetteTotale ?recette .
   ?representation :piece ?piece .
   ?piece :titre ?play_title ;
          :aPourAuteur ?auteur ;
		  :genreDetaille ?genre .
   ?auteur rdf:label ?author ;
		   w3:sameAs ?id .
   ?recette :livres ?receipts .
   BIND(STRAFTER(STR(?id), "entity/") AS ?wikidata_id)
   FILTER CONTAINS(STR(?id), "wikidata")
}
*/
