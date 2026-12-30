---
title: Explore the Data
toc: false
sidebar: false
header: false
footer: false
pager: false
---


```js
const yearBounds = await FileAttachment("data/timeline-ranges.json").json();
const minGraphYear = yearBounds.minYear;
const maxGraphYear = yearBounds.maxYear;
function withinGraphBounds(row) {
  const year = row.year ?? asDate(row.date)?.getUTCFullYear();
  return year >= minGraphYear && year <= maxGraphYear;
}

//TODO: move to data_loaders file in data/ and import combined data
const french = await FileAttachment("data/french-performances-new.csv").csv({typed: true})
const dutch = await FileAttachment("data/dutch-performances.csv").csv({typed: true});
const saintDomingue = await FileAttachment("data/saint_domingue/formatted_saint_domingue.json").json();
const london = await FileAttachment('data/london/formatted_london.json').json()

const coventGarden = london.filter(d => d.place == "Covent Garden").map(d =>{
  d.origin = 'covent garden';
  d.author = d.author||'unknown'
  return d;
});
const druryLane = london.filter(d => d.place == "Drury Lane").map(d =>{
  d.origin = 'drury lane';
  d.author = d.author||'unknown'
  return d;
});
const newOrleans = await FileAttachment("data/new_orleans/new_o_frequent_performances.csv").csv({typed: false});
const madrid = await FileAttachment("data/madrid-performances.json").json();
console.log(madrid);
const teatroDeLaCruz = madrid['Teatro de la Cruz'].filter(d => d.title).map(d => {
  d.origin = 'teatro de la cruz';
  d.author = d.author||'unknown';
  return d;
});
const teatroDelPrincipe = madrid['Teatro del Príncipe'].filter(d => d.title).map(d => {
  d.origin = 'teatro del principe';
  d.author = d.author||'unknown';
  return d;
});


//TODO: move to utilities file in components/ and import
const color_map = {
  'french': '#FF725C',
  'dutch': '#EFB119',
  'danish': '#4269D0',
  'saint-domingue': '#6BC5B0',
  'new orleans': '#A855F7',
  'covent garden': '#4DA011',
  'drury lane': '#DF789A',
  'teatro de la cruz': '#97BBF5',
  'teatro del principe': '#9C6B4E',
  // 'incoming data': '#B2C400',
};

const name_map = {
  'french': 'Comédie-Française (Paris)',
  'dutch': 'Schouwburg Theater (Amsterdam)',
  'danish': 'Royal Danish Theater (Copenhagen)',
  'saint-domingue': 'Saint-Domingue (All theaters)',
  'covent garden': 'Covent Garden (London)',
  'drury lane': 'Drury Lane (London)',
  'new orleans': 'New Orleans (All theaters)',
  'teatro de la cruz': 'Teatro de la Cruz (Madrid)',
  'teatro del principe': 'Teatro del Príncipe (Madrid)'
};

const name_and_currency_map = {
  'french': 'Receipt amounts / livres/francs',
  'dutch': 'Receipt amounts / guilders',
  'danish': 'Receipt amounts',
  'saint-domingue': 'Receipt amounts',
  'covent garden': 'Receipt amounts / pounds',
  'drury lane': 'Receipt amounts / pounds',
  'new orleans': 'Receipt amounts',
  'teatro de la cruz': 'Receipt amounts / reales',
  'teatro del principe': 'Receipt amounts / reales'
};

//TODO: move to data_loaders file
// Load & normalize the Danish performances directly from the raw JSON
const danish_raw = await FileAttachment("data/danish-performances.json").json();

// Load Danish works to look up missing authors
const danish_works = await FileAttachment("data/danish-works.json").json();
const danishPerfAuthors = new Map();
const danishPerfGenres = new Map();
for (const work of danish_works) {
  const authors = (work.contributors || [])
    .filter(c => c.roles?.some(r => ["Playwright", "Librettist", "Author"].includes(r.title)))
    .map(c => c.person?.name)
    .filter(Boolean)
    .join(" ; ");

  const genres = (work.genres || [])
    .map(g => g.name)
    .filter(Boolean)
    .join(" ; ");

  if (work.productions) {
    for (const prod of work.productions) {
      if (prod.performances) {
        for (const perf of prod.performances) {
          if (authors) danishPerfAuthors.set(String(perf.id), authors);
          if (genres) danishPerfGenres.set(String(perf.id), genres);
        }
      }
    }
  }
}

const danish = danish_raw.map((perf) => {
  const d = asDate(perf.date);
  const year = d ? d.getUTCFullYear() : null;

  // try to get a title, fall back to Strapi's formatted_title
  const works = perf.production?.works ?? [];
  const titleFromWorks = works.map((w) => w.title).filter(Boolean).join("; ");
  let authorFromWorks = works.map((w) => w.author?.name || w.author).filter(Boolean).join(" ; ");
  if (!authorFromWorks) {
    authorFromWorks = danishPerfAuthors.get(String(perf.id));
  }
  let genreFromWorks = works.map((w) => w.genre?.name || w.genre).filter(Boolean).join(" ; ");
  if (!genreFromWorks) {
    genreFromWorks = danishPerfGenres.get(String(perf.id));
  }

  return {
    id: typeof perf.id === "string" ? perf.id : String(perf.id),
    date: d,                     // <-- real Date object
    year,                        // <-- number, e.g. 1748
    title:
      titleFromWorks ||
      perf.formatted_title ||
      perf.production?.formatted_title ||
      null,
    genre: genreFromWorks || null,
    place: perf.place?.name ?? null,
    author: authorFromWorks || 'unknown',
    origin: "danish",
  };
});

console.log(`danish: ${danish.filter(d=> d.author.includes('Holberg')).length}`)
```

<!-- handles date formatting -->
```js
function asDate(x) {
  if (x instanceof Date) return x;
  if (typeof x === "number") return new Date(x);
  if (typeof x === "string") return new Date(x.replace(" AD", ""));
  return null;
}
```


<!-- styling of notebook -->
```js
html`<style>
/* Remove Observable default centered column & padding */
body {
  margin: 0;
  padding: 0;
}

/* Kill any extra top margin on the very first element */
.observablehq > *:first-child {
  margin-top: 0 !important;
}

/* Make sure the first card (Filters) starts flush at the top */
.observablehq .card:first-of-type {
  margin-top: 0 !important;
}

/* Override any default card margins globally */
.card {
  margin: 0 0 1rem 0 !important;   /* no top margin, small bottom gap */
  padding-top: 0.75rem !important;
}

#observablehq-main .observablehq--block:empty,
#observablehq-main .observablehq--block:has(> [hidden]):not(:has(> :not([hidden]))) {
  display: none !important;
}

/* Allow wide sections with side margins */
.full-bleed {
  width: 100% !important;
  margin-left: 0 !important;
  min-width: 0;
}

/* Keep chart SVGs inside the available canvas, including packed bubbles. */
#observablehq-main .observablehq--block > svg,
#observablehq-main .full-bleed svg,
svg.plot {
  max-width: 100% !important;
}

/* Keep native Plot legend placement and spacing; change only the swatch shape. */
.origin-chart [class*="-swatch"]::before {
  border-radius: 50%;
}

/* Optional: soften background inside iframe */
body {
  background: #f5f5f4;
}

</style><link rel="stylesheet" href=${FileAttachment("./components/visualization-controls.css").href}>`

```

```js
const combined_data = [
  ...danish,
  ...french.map(d => ({ ...d, origin: "french", author: d.author||'unknown' })),
  ...dutch.map(d => ({ ...d, origin: "dutch", author: d.author||'unknown'  })),
  ...saintDomingue.map(d => ({ ...d, origin: "saint-domingue", author: d.author||'unknown'  })),
  ...coventGarden,
  ...druryLane,
  ...newOrleans.map(d=>({
    date: new Date(d['date of performance']),
    title: d['works mentioned'],
    genre: d.genre,
    place: d['Performance Location'],
    author: d.author||'unknown',
    year: Number(d.year),
    origin: 'new orleans'
  })),
  ...teatroDeLaCruz,
  ...teatroDelPrincipe
].filter(withinGraphBounds);

```

```js
const coventGardenReceipts = (await FileAttachment("data/london/cg_receipts.csv").csv({typed: true}))
  .map(d => ({...d, origin: "covent garden", year: d.date.getUTCFullYear(), receipts: d.receipts}));
const druryLaneReceipts = (await FileAttachment("data/london/dl_receipts.csv").csv({typed: true}))
  .map(d => ({...d, origin: "drury lane", year: d.date.getUTCFullYear(), receipts: d.receipts}));
const dutchReceipts = (await FileAttachment("data/dutch-performances-receipts.csv").csv({typed: true}))
  .map(d => ({...d, origin: "dutch", year: d.year, receipts: d.receipts}));
const frenchPerformanceNights = [...new Map(french.map(d => [+d.date, d])).values()];
const receiptEntries = [
  ...teatroDeLaCruz,
  ...teatroDelPrincipe,
  ...coventGardenReceipts,
  ...druryLaneReceipts,
  ...dutchReceipts,
  ...frenchPerformanceNights.map(d => ({...d, origin: "french", author: d.author||'unknown'})),
]
  .filter(d => d.receipts != null && d.date)
  .map(d => ({origin: d.origin, year: Number(d.year), date: d.date, receipts: d.receipts}));
const receiptOrigins = originOptions.filter(o => receiptEntries.some(d => d.origin === o));
```

<div>

<div class="controls-workspace" data-panel="visualizations">
<nav class="controls-rail" aria-label="Visualization tools">
<button type="button" data-panel-button="visualizations" aria-controls="visualization-settings" aria-expanded="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><path d="M4 3v17h17M8 16v-5m5 5V6m5 10V9"/></svg><span>Visualizations</span></button>
<button type="button" data-panel-button="filters" aria-controls="visualization-settings" aria-expanded="false"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><path d="M3 4h18l-7 8v7l-4 2v-9Z"/></svg><span>Filters</span></button>
</nav>
<aside class="controls-popup" id="visualization-settings" aria-labelledby="controls-panel-title">
<header class="controls-panel-header"><h2 id="controls-panel-title">Visualizations</h2><button type="button" data-close-panel aria-label="Close settings">×</button></header>
<div class="controls-popup-content">

<section class="visualization-selector" data-controls-panel="visualizations">
<h3 class="controls-section-title">Visualizations</h3>

<!-- toggle to go to visualizations -->
```js

// Map route IDs / query params -> internal labels in the toggle list
//TODO: move to utilities file
const vizLabelById = {
  "over-time": "Number of Performances",
  "genres": "Diverging Genres",
  "authors": "By Author",
  "days": "Days with Performances",
  "heat-map": "Heat Map",

  // Author share variants
  "authorShare": "Author Share",
  "author-shares": "Author Share",

  // Author bubble variants
  "author_bubble": "Author Bubble",
  "author-bubble": "Author Bubble",
  "authorBubble": "Author Bubble",

  "calendar": "Calendar",
  "nola-genre-bubble": "NOLA Genre Bubble",

  // receipts
  "receipts": "Receipts"
};


const urlParams = new URLSearchParams(typeof window === "undefined" ? "" : window.location.search);
const vizParam = urlParams.get("viz");

import { createVisualizationInput, setupControlsPanel, observeChartWidth, notifyEmbedReady } from "./components/visualization-controls.js";
const vizInput = createVisualizationInput(Inputs, vizParam, vizLabelById);
const viz = view(vizInput);
```

```js
const overTime = viz.includes("Number of Performances");
// const divergingGenres = viz.includes("Diverging Genres");
// const byAuthor = viz.includes("By Author");
const performanceDays = viz.includes("Days with Performances");
const authorShare = viz.includes("Author Share");
const bubble = viz.includes("Author Bubble");
const calendar = viz.includes("Calendar");
const nolaBubble = viz.includes("NOLA Genre Bubble");
const heatMap = viz.includes("Heat Map");
const receipts = viz.includes("Receipts");

const vizFilterConfig = {
  "Number of Performances": { yearRange: true, origins: true },
  "Heat Map": { exactDateRange: true, origins: true },
  "Days with Performances": { yearRange: true, origins: true },
  "Author Share": { yearRange: true, origins: true },
  "Author Bubble": { yearRange: true, authorBubbleControls: true, origins: true },
  "Calendar": { calendarControls: true, origins: true },
  "NOLA Genre Bubble": { nolaGenres: true },
  "Receipts": { yearRange: true, receiptsControls: true }
};

const activeFilters = Object.assign(
  {},
  ...viz.map(label => vizFilterConfig[label] ?? {})
);

// prioritize year slider when different date selection types are activated in sandbox mode
activeFilters.exactDateRange = activeFilters.exactDateRange && !activeFilters.yearRange;

```

</section>

<section data-controls-panel="filters">
<div class="filter-controls">

```js
import { rangeInput } from "./components/range_input.js";
```

<section class="shared-filter-section">
<h3 class="controls-section-title">Date Range</h3>

```js
  const rangeMinYear = Math.max(minGraphYear, Number(urlParams.get("startYear")) || minGraphYear);
  const rangeMaxYear = Math.min(maxGraphYear, Number(urlParams.get("endYear")) || maxGraphYear);
  const rangeStart = `${rangeMinYear}-01-01`;
  const rangeEnd = `${rangeMaxYear}-12-31`;
  const start_date_input = Inputs.date({label: "Start", min: rangeStart, max: rangeEnd, value: rangeStart})
  const end_date_input = Inputs.date({label: "End", min: rangeStart, max: rangeEnd, value: rangeEnd})
  const date_range = rangeInput({
    min: rangeMinYear,
    max: rangeMaxYear,
    step: 1,
    value: [rangeMinYear, rangeMaxYear],
    enableTextInput: true
  });
  const defaultDateRange = [rangeMinYear, rangeMaxYear];
  if (activeFilters.yearRange) display(html`<span style="margin-right: 1rem">Year Range</span>`);
  const date_range_val = activeFilters.yearRange
    ? view(date_range)
    : defaultDateRange;
```
```js

  const start_date = activeFilters.exactDateRange
    ? Generators.input(start_date_input)
    : new Date(`${date_range_val[0]}-01-01`);
  const end_date = activeFilters.exactDateRange
    ? Generators.input(end_date_input)
    : new Date(`${date_range_val[1]}-12-31`);
  activeFilters.exactDateRange
    ? html`<div style="display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:.5rem;">${start_date_input}${end_date_input}</div>`
    : null;


```
</section>

```js

const originOptions = ["danish", "dutch", "french", "saint-domingue", 'covent garden', 'drury lane', 'new orleans', 'teatro de la cruz', 'teatro del principe'];
const datasetToOrigin = {
  french: 'french', dutch: 'dutch', danish: 'danish',
  madridCruz: 'teatro de la cruz', madridPrincipe: 'teatro del principe',
  coventGarden: 'covent garden', druryLane: 'drury lane',
  saintDomingue: 'saint-domingue', newOrleans: 'new orleans'
};
const requestedOrigins = (urlParams.get("origins") || "").split(",");
const initialOrigins = [...new Set(requestedOrigins.map(key => datasetToOrigin[key] ?? key)
  .filter(origin => originOptions.includes(origin)))];
const reactiveOrigins = Inputs.input(initialOrigins.length ? initialOrigins : ["danish", "dutch", "french"]);
const react = Generators.input(reactiveOrigins)

```

```js
// Calendar-specific controls only
const modeIn       = Inputs.radio(["Month","Week","Day"], { label: "Calendar view", value: "Month" });
const overlayIn    = Inputs.toggle({ label: "Overlay major events", value: true });
const anchorIn     = Inputs.date({ label: "Date displayed", value: start_date });
const includeNola  = Inputs.toggle({ label: "Include New Orleans (NOLA)", value: true });

const nav = html`<div style="display:flex; gap:.5rem; align-items:center; margin:.25rem 0;">
  <button id="prev">◀ Prev</button><button id="next">Next ▶</button>
</div>`;

// Dedicated mount nodes so we *replace* contents instead of appending
const venuesMount = html`<div id="venues-mount"></div>`;
const legendMount = html`<div id="legend-mount"></div>`;

const nolaMainGenres = ["drame", "tragedy", "comedy", "vaudeville", "opera", "other"];

const nolaGenreInput = Inputs.checkbox(nolaMainGenres, {
  label: "Filter NOLA Genres",
  value: nolaMainGenres,
  format: d => d.charAt(0).toUpperCase() + d.slice(1)
});

const nolaSelectedGenres = Generators.input(nolaGenreInput);
```

<section class="shared-filter-section">
<h3 class="controls-section-title">Origins</h3>

```js
const originsInput = Inputs.checkbox(originOptions, {
    label: null,
    value: reactiveOrigins,
    format:  d => html`<span class="cal-key"><span class="cal-dot" style="background:${color_map[d] || '#999'}"></span>${name_map[d] || d}</span>`,
    disabled: originOptions.filter((o) => (!overTime? false:(3 <= react.length) && !react.includes(o)))
  })
const originList = originsInput.querySelector("div");
if (originList) {
  originList.style.cssText = "display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:.45rem .6rem; min-width:0;";
  for (const optionLabel of originList.querySelectorAll("label")) {
    optionLabel.style.cssText = "display:flex; align-items:flex-start; gap:.35rem; min-width:0; margin:0;";
    const key = optionLabel.querySelector(".cal-key");
    if (key) key.style.cssText = "display:grid; grid-template-columns:12px minmax(0,1fr); align-items:center; gap:.35rem; min-width:0; line-height:1.25;";
    const dot = optionLabel.querySelector(".cal-dot");
    if (dot) dot.style.cssText += "; flex:none; width:12px; height:12px; border-radius:50%; display:inline-block;";
  }
}
const bindedInput = Inputs.bind(
  originsInput,
  reactiveOrigins
);
const updateEmptyOrigins = () => originsInput.toggleAttribute("data-empty-selection", activeFilters.origins && originsInput.value.length === 0);
originsInput.addEventListener("input", updateEmptyOrigins);
updateEmptyOrigins();
const origins = activeFilters.origins ? view(originsInput) : originOptions;

const toggleButtonContent = !overTime? [["Select All", v => v], ["Clear All", v => v]]: [["Clear All", v => v]];
const toggleButtons = Inputs.button(toggleButtonContent);

const selectAll = overTime? null: toggleButtons.firstElementChild;
const clearAll = toggleButtons.lastElementChild;

activeFilters.origins ? toggleButtons : null


function toggleAll(event, clear){
  if (!event.bubbles) return;
  originsInput.value = clear? []: originOptions;
  originsInput.dispatchEvent(new Event("input", { bubbles: true }));
}

clearAll.onclick = (event) => toggleAll(event, true);
if(!overTime)
  selectAll.onclick = (event) => toggleAll(event, false);

```
</section>

```js
// filter for comparing receipts of 2 theaters
const receipts_theater_1 = Inputs.select(receiptOrigins, {
  label: "Theater 1", value: receiptOrigins[0], format: d => name_map[d] || d
});
const receipts_theater_2 = Inputs.select(receiptOrigins, {
  label: "Theater 2", value: receiptOrigins[1] ?? receiptOrigins[0], format: d => name_map[d] || d
});
const receipts_1 = Generators.input(receipts_theater_1);
const receipts_2 = Generators.input(receipts_theater_2);
```

```js
const percent_absolute = Inputs.radio(["percentage", "absolute"], {label: "Mode", value: "percentage"});
const percent_absolute_val = Generators.input(percent_absolute);
```

```js
const threshold = rangeInput({
  min: 0,
  max: percent_absolute_val=="percentage"?100:Math.max(...Object.values(maxes)),
  step: 1,
  value: [0, percent_absolute_val=="percentage"?100:Math.max(...Object.values(maxes))],
  enableTextInput: true,
});
const threshold_val = Generators.input(threshold);
```
```js
const sideBySideInput = Inputs.toggle({label: "Side by Side View", value: false});
const hideNullInput = Inputs.toggle({label: "Hide Unknown", value: false});
const sideBySide = Generators.input(sideBySideInput);
const hideNull = Generators.input(hideNullInput);
```

```js
const combinedHeatmapInput = Inputs.toggle({ label: "Combined Heat Map", value: true });
const combinedHeatmap = Generators.input(combinedHeatmapInput);
```

```js
function visualizationFilterSection(title, controls) {
  return html`<section class="visualization-filters">
    <h3 class="controls-section-title">${title}</h3>
    <div class="visualization-filter-fields">${controls}</div>
  </section>`;
}
```

```js
bubble
  ? visualizationFilterSection("Author Bubble", [
      percent_absolute,
      html`<div><div class="filter-label">Threshold</div>${threshold}</div>`,
      sideBySideInput,
      hideNullInput
    ])
  : html`<span hidden></span>`
```

```js
heatMap
  ? visualizationFilterSection("Heat Map", [combinedHeatmapInput])
  : html`<span hidden></span>`
```

```js
calendar
  ? visualizationFilterSection("Calendar", [anchorIn, nav, modeIn, overlayIn, includeNola, venuesMount])
  : html`<span hidden></span>`
```

```js
nolaBubble
  ? visualizationFilterSection("NOLA Genre Bubble", [nolaGenreInput])
  : html`<span hidden></span>`
```

```js
receipts
  ? visualizationFilterSection("Receipts", [receipts_theater_1, receipts_theater_2])
  : html`<span hidden></span>`
```

</div>
</section>
</div>
</aside>
</div>

</div>

```js
invalidation.then(setupControlsPanel());
const chartWidth = Generators.observe(observeChartWidth);
```

```js
const formatted_data = combined_data.filter(d => {
  const dt = asDate(d.date);
  return dt && dt >= start_date && dt <= end_date && origins.includes(d.origin);
});
```

```js
const unique_formatted_data = []
for (const origin of originOptions){
  const dates = new Set()
  for (const event of formatted_data.filter(d=>d.origin === origin)){
    if (!dates.has(event.date)){
      unique_formatted_data.push(event);
      dates.add(event.date)
    }
  }
}
```


```js
//TODO: move to separate file in components/ and import
function countPerformances(data) {
  return d3.rollup(
    data,
    rows => rows.length,
    row => asDate(row.date).getUTCFullYear(),
    row => row.origin
  );
}

function annualPerformanceCounts(data) {
  const years = d3.range(start_date.getUTCFullYear(), end_date.getUTCFullYear() + 1);
  const counts = countPerformances(data);
  return years.flatMap(year => origins.map(origin => ({
    year,
    origin,
    count: counts.get(year)?.get(origin) ?? 0
  })));
}

function compareYearsChart(yearCounts) {
  const years = d3.range(start_date.getUTCFullYear(), end_date.getUTCFullYear() + 1);
  const n = years.length;
  const step =
    n > 60 ? 10 :
    n > 40 ? 5 :
    n > 25 ? 2 : 1;
  const yearTicks = years.filter((_, i) => i % step === 0);

  const plot = Plot.plot({
    title: `Number of Performances, ${start_date.getUTCFullYear()}–${end_date.getUTCFullYear()}`,
    fx: { label: "Year", tickFormat: d => String(d), padding: 0.1, round: false, domain: d3.range(start_date.getUTCFullYear(), end_date.getUTCFullYear() + 1) },
    x: { axis: null, domain: origins, paddingOuter: 0.2, round: false },
    y: { grid: true, label: "Performances" },
    color: {
      domain: Object.keys(color_map),
      range: Object.values(color_map),
      tickFormat: d => name_map[d] || d,
      legend: true
    },
    width: chartWidth,
    marginBottom: 60,
    marks: [
      Plot.axisY({facetAnchor: "left"}),
      Plot.barY(yearCounts, {
        y: "count",
        inset: 0,
        x: "origin",
        fx: "year",
        fill: { value: "origin", label: "Origin" },
        tip: {
          channels: { Year: "year", Performances: "count" },
          format: { Year: value => String(value), x: false, y: false }
        }
      }),
      Plot.ruleY([0]),
      // 👇 labels below instead of above
      Plot.axisFx({
        ticks: yearTicks,
        tickFormat: d => String(d),
        anchor: "bottom"
      })
    ]
  });
  plot.classList.add("origin-chart");
  return plot;
}

function downloadCsv(rows, filename) {
  const blob = new Blob([d3.csvFormat(rows)], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 0);
}



```

```js
if (overTime) {
  const yearCounts = annualPerformanceCounts(formatted_data);
  const frenchIsDisplayed = formatted_data.some(d => d.origin === "french");
  const saveCsvButton = frenchIsDisplayed
    ? html`<button type="button">Save CSV</button>`
    : html`<span hidden></span>`;
  saveCsvButton.addEventListener("click", () => {
    downloadCsv(
      yearCounts
        .filter(d => d.origin === "french")
        .map(({year, origin, count}) => ({year, origin, performances: count})),
      "french-performances-by-year.csv"
    );
  });

  display(
    formatted_data.length > 0
      ? html`<div class="full-bleed" id="french-graph-container">
          ${compareYearsChart(yearCounts)}
          ${saveCsvButton}
        </div>`
      : html`<div>No data.</div>`
  );
} else {
  display(html`<span hidden></span>`);
}

```

```js
import {
  authorShareChart,
  emitAuthorsToCompare,
  addAuthorToCompare,
  clearAuthorsToCompare,
  authorsCompareBus,
  latestAuthorsToCompare
} from "./components/author-share.js";

```

```js

if (authorShare) {
  display(html`<div class="full-bleed">
    <h2>Author Performance Contribution Per Days</h2>
    ${authorShareChart("No author", unique_formatted_data, color_map, name_map, { width: chartWidth })}
  </div>`);
} else {
  display(html`<span hidden></span>`)
}
```

```js
import { BubbleChart, authorBubble } from "./components/bubble_chart.js";
```

```js
const maxes = {}
for(const loc of Object.values(combined_data.reduce((acc, d) => {
  if (!acc[d.origin]) acc[d.origin] = []
  acc[d.origin].push(d)
  return acc
}, {}))){
  maxes[loc[0].origin] = Math.max(...Object.values(loc.reduce((acc, d) => {
      acc[d.author] = (acc[d.author] || 0) + 1;
      return acc;
  }, {})))
}
```

```js
const bubbleContainer = document.createElement("div");
bubbleContainer.hidden = !bubble;
if(bubble){
  console.log(combined_data)
  const style = sideBySide
    ? "display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:1rem;"
    : "display:grid; grid-template-columns:minmax(0,1fr);";
  bubbleContainer.id = "bubbleContainer";
  bubbleContainer.style.cssText = style;
  for(const origin of origins){
    const newDiv = document.createElement("div")
    const title = document.createElement("h2");
    title.innerHTML = name_map[origin]
    const bubble = authorBubble(
            combined_data.filter(p=>(hideNull?p.author != 'unknown':true)),
            origin,
            0,
          threshold_val,
            date_range_val[0],
            date_range_val[1],
            percent_absolute_val
          )
    newDiv.appendChild(title);
    newDiv.appendChild(bubble);

    bubbleContainer.appendChild(newDiv)
  }
}
display(bubbleContainer);
console.log(`madrid: ${teatroDeLaCruz.filter(p=>(p.author != 'Unknown')).length}`)
console.log(teatroDeLaCruz)
```

```js
import {receipts_chart_yearly_avg} from "./components/receipts-chart.js";
if(receipts) {
  const start_year = start_date.getUTCFullYear();
  const end_year = end_date.getUTCFullYear();
  const rows = receiptEntries.filter(d =>
    d.year >= start_year && d.year <= end_year && [receipts_1, receipts_2].includes(d.origin)
  );
  const performance_days = [...d3.rollup(
    rows,
    v => new Set(
      v.map(d => asDate(d.date)).filter(dt => dt && !isNaN(dt)).map(dt => dt.toISOString().slice(0, 10))
    ).size,
    d => d.origin,
    d => d.year
  )].flatMap(([origin, by_year]) => [...by_year].map(([year, count]) => ({origin, year, count})));
  display(
    rows.length > 0
      ? html`<div class="full-bleed">
          <h2>Yearly Box Office Receipts (Average per Performance Night)</h2>
          ${receipts_chart_yearly_avg(rows, {
            origins: [receipts_1, receipts_2],
            start_year,
            end_year,
            performance_days: performance_days,
            color_map: color_map,
            name_map: name_map,
            name_and_currency_map: name_and_currency_map,
            width: chartWidth,
          })}
        </div>`
      : html`<div>No data.</div>`
  );
}
else {
  display(html`<span hidden></span>`);
}
```

```js
const genre_data = formatted_data
```

```js
//TODO: remove unused imports
import {
  createAnimatedLineChart,
  createMultipleAnimatedLines,
  createHeatmap,
  createGenreProportionChart,
  createGenreStackedBar,
  createGenreStackedBarVertical,
} from "./components/barchart.js";



function summarize(dataset, label) {
  const map = new Map();
  dataset.forEach(d => {
    const dt = asDate(d.date);
    if (!dt) return;
    if (dt < start_date || dt > end_date) return;
    const year = d.year ?? dt.getUTCFullYear();
    if (!map.has(year)) map.set(year, new Set());
    map.get(year).add(dt.toISOString().slice(0, 10));
  });
  const summary = Array.from(map, ([year, dates]) => ({
    year,
    count: dates.size,
  })).sort((a, b) => a.year - b.year);
  return { label, data: summary };
}

// The animated lines count performance days by origin; genre filtering is reserved for the heat map.
const originToData = Object.fromEntries(
  originOptions.map(origin => [
    origin,
    formatted_data.filter(d => d.origin === origin)
  ])
);

// build the list in the order the user selected
const summarized_data = origins.map(origin =>
  summarize(originToData[origin] ?? [], origin)
);


const containerWidth = chartWidth;
const containerHeight = window.innerHeight;

const lineChartContainer = document.createElement("div");
lineChartContainer.className = "full-bleed";
lineChartContainer.hidden = !performanceDays;

if (origins.length > 0 && performanceDays) {
  lineChartContainer.replaceChildren(createMultipleAnimatedLines(summarized_data, {
    width: containerWidth,
    height: containerHeight,
    colorMap: color_map,
    nameMap: name_map
  }));
} else if (performanceDays) {
  lineChartContainer.append(html`<div>No data.</div>`);
}
display(lineChartContainer);

```

```js
const heatMapOutput = document.createElement("div");
heatMapOutput.hidden = !heatMap;
if(heatMap){
  if (combinedHeatmap) {
    heatMapOutput.append(html`<h2>Combined Heat Map</h2>`);
    heatMapOutput.append(origins.length > 0
      ? createHeatmap(genre_data, { width: containerWidth, height: containerHeight })
      : html`<div>No data.</div>`);
  }
  for(const origin of origins){
    heatMapOutput.append(html`<h2>${name_map[origin]}</h2>`);
    const data = formatted_data.filter(d=>d.origin===origin);
    heatMapOutput.append(data.length > 0
      ? createHeatmap(data, { width: containerWidth, height: containerHeight })
      : html`<div>No data.</div>`);
  }
}
display(heatMapOutput);


```

```js
//TODO: use first set of loaded data
// Heading for the calendar section – only when calendar viz is active

import { injectCalendarStyles, buildEvents, renderCalendar, ORIGIN_COLOR } from "./components/calendar.js";

// ==============================
// 1) Load data again
// ==============================
const FrenchRaw = await FileAttachment("data/french-performances-new.csv").csv({typed: true})
const DutchRaw  = await FileAttachment("data/dutch-performances.csv").csv({typed: true});
const DanishRaw = await FileAttachment("data/danish-performances.json").json();
const SaintDomingueRaw = await FileAttachment("data/saint_domingue/formatted_saint_domingue.json").json();
const LondonRaw = await FileAttachment('data/london/formatted_london.json').json();
const CoventGardenRaw = LondonRaw.filter(d=>d.place=='Covent Garden').map(d=>({...d, origin: 'covent garden'}));
const DruryLaneRaw = LondonRaw.filter(d=>d.place=='Drury Lane').map(d=>({...d, origin: 'drury lane'}));
const nolaCsv   = await FileAttachment("data/new_orleans/new_o_frequent_performances.csv").csv({typed: false});
const MadridRaw = await FileAttachment("data/madrid-performances.json").json();
const TeatroDeLaCruzRaw = MadridRaw['Teatro de la Cruz'].map(d => {
  d.origin = 'teatro de la cruz';
  return d;
});
const TeatroDelPrincipeRaw = MadridRaw['Teatro del Príncipe'].map(d => {
  d.origin = 'teatro del principe';
  return d;
});


// ==============================
// 2) Helpers
// ==============================
function normKey(k){ return String(k||"").trim().toLowerCase().replace(/\s+/g," "); }

// ==============================
// 3) Normalize datasets
// ==============================
const Danish = DanishRaw.map((perf, i) => {
  const d = asDate(perf.date);
  const works = perf.production?.works ?? [];
  const titleFromWorks = works.map(w => w.title).filter(Boolean).join("; ");
  return {
    id: typeof perf.id === "string" ? perf.id : `Danish-${i}`,
    date: d, year: d ? d.getUTCFullYear() : null,
    title: titleFromWorks || perf.formatted_title.slice(0, perf.formatted_title.indexOf('by The Royal Danish')).slice(0, perf.formatted_title.indexOf('by Italian')) || perf.production?.formatted_title.slice(0, perf.formatted_title.indexOf('by The Royal Danish')).slice(0, perf.formatted_title.indexOf('by Italian')) || "Untitled",
    origin: "danish",
    theater: perf.place?.name ?? perf.theater ?? perf.venue ?? "Unknown venue",
    city: perf.place?.name ?? null
  };
}).filter(d => d.date);

const French = FrenchRaw.map((r,i) => {
  const d = asDate(r.date ?? r.startDate ?? r.start_date);
  return {
    id: r.id ?? `French-${i}`,
    date: d, year: d ? d.getUTCFullYear() : (r.year ?? null),
    title: r.title ?? r.headline ?? r.playTitle ?? r.production?.formatted_title ?? "Untitled",
    origin: "french",
    theater: r.place?.name ?? r.place ?? r.theater ?? r.venue ?? "Unknown venue",
    city: r.city ?? r.place ?? null
  };
}).filter(d => d.date);

const Dutch = DutchRaw.map((r,i) => {
  const d = asDate(r.date ?? r.Date ?? r.performance_date ?? r.start_date);
  return {
    id: r.id ?? r.ID ?? `Dutch-${i}`,
    date: d, year: d ? d.getUTCFullYear() : (r.year ?? r.Year ?? null),
    title: r.title ?? r.Title ?? r.play ?? r.Play ?? "Untitled",
    origin: "dutch",
    theater: r.theater ?? r.Theater ?? r.venue ?? r.Venue ?? r.place ?? r.Place ?? "Unknown venue",
    city: r.city ?? r.City ?? null
  };
}).filter(d => d.date);

const SaintDomingue = SaintDomingueRaw.map((r,i) => {
  const d = asDate(r.date ?? r.Date ?? r.performance_date ?? r.start_date);
  return {
    id: r.id ?? r.ID ?? `Saint-Domingue-${i}`,
    date: d, year: d ? d.getUTCFullYear() : (r.year ?? r.Year ?? null),
    title: r.title ?? r.Title ?? r.play ?? r.Play ?? "Untitled",
    origin: "saint-domingue",
    theater: r.theater ?? r.Theater ?? r.venue ?? r.Venue ?? r.place ?? r.Place ?? "Unknown venue",
    city: r.city ?? r.City ?? null
  };
}).filter(d => d.date);

const CoventGarden = CoventGardenRaw.map((r,i) => {
  const d = asDate(r.date ?? r.Date ?? r.performance_date ?? r.start_date);
  return {
    id: r.id ?? r.ID ?? `Covent-Garden-${i}`,
    date: d, year: d ? d.getUTCFullYear() : (r.year ?? r.Year ?? null),
    title: r.title ?? r.Title ?? r.play ?? r.Play ?? "Untitled",
    origin: "covent garden",
    theater: r.theater ?? r.Theater ?? r.venue ?? r.Venue ?? r.place ?? r.Place ?? "Unknown venue",
    city: r.city ?? r.City ?? null
  };
}).filter(d => d.date);

const DruryLane = DruryLaneRaw.map((r,i) => {
  const d = asDate(r.date ?? r.Date ?? r.performance_date ?? r.start_date);
  return {
    id: r.id ?? r.ID ?? `Drury-Lane-${i}`,
    date: d, year: d ? d.getUTCFullYear() : (r.year ?? r.Year ?? null),
    title: r.title ?? r.Title ?? r.play ?? r.Play ?? "Untitled",
    origin: "drury lane",
    theater: r.theater ?? r.Theater ?? r.venue ?? r.Venue ?? r.place ?? r.Place ?? "Unknown venue",
    city: r.city ?? r.City ?? null
  };
}).filter(d => d.date);

const TeatroDeLaCruz = TeatroDeLaCruzRaw.map((r,i) => {
  const d = asDate(r.date ?? r.Date ?? r.performance_date ?? r.start_date);
  return {
    id: r.id ?? r.ID ?? `Teatro-de-la-Cruz-${i}`,
    date: d, year: d ? d.getUTCFullYear() : (r.year ?? r.Year ?? null),
    title: r.title ?? r.Title ?? r.play ?? r.Play ?? `Untitled ${r.genre? r.genre.toLowerCase():""}`,
    origin: "teatro de la cruz",
    theater: r.theater ?? r.Theater ?? r.venue ?? r.Venue ?? r.place ?? r.Place ?? "Unknown venue",
    city: r.city ?? r.City ?? null
  };
}).filter(d => d.date);
console.log(TeatroDeLaCruz);

const TeatroDelPrincipe = TeatroDelPrincipeRaw.map((r,i) => {
  const d = asDate(r.date ?? r.Date ?? r.performance_date ?? r.start_date);
  return {
    id: r.id ?? r.ID ?? `Teatro-del-Principe-${i}`,
    date: d, year: d ? d.getUTCFullYear() : (r.year ?? r.Year ?? null),
    title: r.title ?? r.Title ?? r.play ?? r.Play ?? `Untitled ${r.genre? r.genre.toLowerCase():""}`,
    origin: "teatro del principe",
    theater: r.theater ?? r.Theater ?? r.venue ?? r.Venue ?? r.place ?? r.Place ?? "Unknown venue",
    city: r.city ?? r.City ?? null
  };
}).filter(d => d.date);

const nolaRows = nolaCsv.map(obj => { const out = {}; for (const k of Object.keys(obj)) out[normKey(k)] = obj[k]; return out; });
const nola = nolaRows.map((r,i) => {
  const d = asDate(r["date of performance"] ?? r["date"]);
  return {
    id: r["issue #"] ?? `nola-${i}`,
    date: d, year: d ? d.getUTCFullYear() : (r["year"] ?? null),
    title: (r["works mentioned"] ?? "Untitled").trim(),
    origin: "new orleans",
    theater: (r["performance location"] ?? r["loc of ad"] ?? "Unknown venue").trim(),
    city: "New Orleans"
  };
}).filter(d => d.date);
// load the two layer genre file
const nolaGenres = await FileAttachment("data/new_orleans/genre_two_level_FIXED.csv").csv({ typed: true });

const allRowsUnfiltered = [
  ...Danish, ...French, ...Dutch, ...SaintDomingue,
  ...CoventGarden, ...DruryLane, ...TeatroDeLaCruz, ...TeatroDelPrincipe, ...nola
].filter(withinGraphBounds);
const allRows = allRowsUnfiltered.filter(d=> origins.includes(d.origin))


//TODO: use original color map
// Color map + legend colors (keys match origin values now)
const COLOR = new Map([
  ["danish",         color_map["danish"]],
  ["french",         color_map["french"]],
  ["dutch",          color_map["dutch"]],
  ["new orleans",    color_map["new orleans"]],
  ["saint-domingue", color_map["saint-domingue"]],
  ["covent garden",  color_map["covent garden"]],
  ["drury lane",     color_map["drury lane"]],
  ["teatro de la cruz", color_map["teatro de la cruz"]],
  ["teatro del principe", color_map["teatro del principe"]]
]);
try { for (const [k,c] of COLOR) ORIGIN_COLOR.set(k, c); } catch {}

// Summary text – only when calendar viz is active
if (calendar) {
  display(html`<div style="font:12px system-ui; margin:.25rem 0;">
    Number of Performances displayed per dataset (within graph bounds) —
    Danish: <b>${Danish.filter(withinGraphBounds).length}</b> ·
    French: <b>${French.filter(withinGraphBounds).length}</b> ·
    Dutch: <b>${Dutch.filter(withinGraphBounds).length}</b> ·
    New Orleans: <b>${nola.filter(withinGraphBounds).length}</b> ·
    total after cap: <b>${allRows.length}</b>
  </div>`);
} else {
  display(html`<span hidden></span>`);
}


// ==============================
// 6) Imperative render with global filters
// ==============================
injectCalendarStyles();

const CAL_ID = "calendar-colored";

// Calendar container only when calendar is active
if (calendar) {
  display(html`<div id="${CAL_ID}"></div>`);
} else {
  display(html`<span hidden></span>`);
}

function capDate(d){
  return new Date(Math.max(Date.UTC(minGraphYear, 0, 1), Math.min(+asDate(d), Date.UTC(maxGraphYear, 11, 31))));
}

function buildVenuesInput(startDate, endDate, originsList) {
  const opts = Array.from(new Set(
    allRows
      .filter(d => d.date >= startDate && d.date <= endDate && originsList.includes(d.origin))
      .map(d => d.theater)
      .filter(Boolean)
  )).sort();
  return Inputs.checkbox(opts, { label: "Venues", value: opts });
}

// Initial venues input, based on global filters
const initialOriginsBase = origins;
const initialOriginsList = includeNola.value
  ? [...initialOriginsBase, "new orleans"]
  : initialOriginsBase;

let venuesIn = buildVenuesInput(capDate(start_date), capDate(end_date), initialOriginsList);
if (calendar) {
  venuesMount.replaceChildren(); //to readd venues mount, add venuesIn here
} else {
  venuesMount.replaceChildren();
  legendMount.replaceChildren();
}

function venuesValue() {
  const v = venuesIn.value;
  return Array.isArray(v) ? v : [];
}

function renderLegend(originsList) {
  const el = html`<div class="cal-legend">
    ${originsList.map(o => html`<span class="cal-key"><span class="cal-dot" style="background:${COLOR.get(o) || '#999'}"></span>${name_map[o] || o}</span>`)}
    <span class="cal-key"><span class="cal-dot" style="background:#dbeafe"></span>major event</span>
  </div>`;
  legendMount.replaceChildren(el);
}

function rerender() {
  if (!calendar) return; // don't do anything if calendar viz isn't active

  // Use global filters
  const start = capDate(start_date);
  const end   = capDate(end_date);

  const baseOrigins = origins;
  const originsList = includeNola.value
    ? [...baseOrigins, "new orleans"]
    : baseOrigins;

  const anchor = capDate(anchorIn.value || start);
  const mode   = modeIn.value;

  // rebuild venues when the available list changes
  const fresh = buildVenuesInput(start, end, originsList);
  const oldOpts = Array.from(venuesIn.options || []).map(x => x.textContent);
  const newOpts = Array.from(fresh.options || []).map(x => x.textContent);
  const changed = oldOpts.length !== newOpts.length || oldOpts.some((o,i)=>o!==newOpts[i]);
  if (changed) {
    const prevSelection = venuesValue();
    venuesIn = fresh;
    // try to preserve previous selection where possible
    const newLabels = Array.from(venuesIn.options || []).map(x => x.textContent);
    const keep = newLabels.filter(v => prevSelection.includes(v));
    venuesIn.value = keep.length ? keep : newLabels;
    venuesIn.addEventListener("input", rerender);
    venuesMount.replaceChildren(venuesIn);
  }

  const selectedVenues = venuesValue();

  // filter rows
  const filtered = allRows.filter(d =>
    d.date >= start && d.date <= end &&
    originsList.includes(d.origin) &&
    (!selectedVenues.length || selectedVenues.includes(d.theater))
  );

  // build events and attach per-origin color
  const events = buildEvents(filtered, asDate, { places: selectedVenues }).map(e => ({
    ...e,
    color: COLOR.get(e.origin) || e.color
  }));

  const overlays = overlayIn.value ? [
    { date: "1755-11-01", name: "Lisbon earthquake" },
    { date: "1763-02-10", name: "Treaty of Paris" },
    { date: "1776-07-04", name: "U.S. Independence" },
    { date: "1803-12-20", name: "Louisiana Purchase (NOLA)" },
    { date: "1815-01-08", name: "Battle of New Orleans" }
  ] : [];

  renderLegend(originsList);

  renderCalendar({ container: CAL_ID, mode, anchor, events, overlays });
}

// Wire controls only when calendar viz is active
if (calendar) {
  [modeIn, overlayIn, anchorIn, includeNola].forEach(inp => {
    inp.addEventListener("input", rerender);
  });
  venuesIn.addEventListener("input", rerender);

  // Prev/Next
  nav.querySelector("#prev").onclick = () => {
    const a = capDate(anchorIn.value || start_date);
    const mode = modeIn.value;
    if (mode === "Month") a.setUTCMonth(a.getUTCMonth() - 1);
    else if (mode === "Week") a.setUTCDate(a.getUTCDate() - 7);
    else a.setUTCDate(a.getUTCDate() - 1);
    anchorIn.value = a; anchorIn.dispatchEvent(new Event("input"));
  };
  nav.querySelector("#next").onclick = () => {
    const a = capDate(anchorIn.value || start_date);
    const mode = modeIn.value;
    if (mode === "Month") a.setUTCMonth(a.getUTCMonth() + 1);
    else if (mode === "Week") a.setUTCDate(a.getUTCDate() + 7);
    else a.setUTCDate(a.getUTCDate() + 1);
    anchorIn.value = a; anchorIn.dispatchEvent(new Event("input"));
  };

  // First render
  rerender();
}
```
```js
// -----------------------------
// NOLA Genre Bubble Chart
// -----------------------------
//TODO: move to separate file, import DOM node
const nolaOutput = html`<div hidden=${!nolaBubble}></div>`;
display(nolaOutput);

if (nolaBubble) {
  nolaOutput.append(html`<h2>New Orleans Genre Bubble Chart</h2>`);

  function stripAccents(value) {
    return String(value || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "");
  }

  function normalizeText(value) {
    return stripAccents(value)
      .toLowerCase()
      .replace(/&/g, " and ")
      .replace(/[\/_,;:()]+/g, " ")
      .replace(/[-–—]+/g, " ")
      .replace(/\s+/g, " ")
      .trim();
  }

  function normalizeOriginalGenre(value) {
    const text = normalizeText(value);
    if (!text) return "other";
    if (/(^|\s)opera(\s|$)|(^|\s)opere(\s|$)|lyrique/.test(text)) return "opera";
    if (/(^|\s)comedy(\s|$)|(^|\s)comedie(\s|$)|(^|\s)comedie ballet(\s|$)|(^|\s)comic(\s|$)|(^|\s)comique(\s|$)/.test(text)) return "comedy";
    if (/(^|\s)tragedy(\s|$)|(^|\s)tragedie(\s|$)|(^|\s)tragic(\s|$)/.test(text)) return "tragedy";
    if (/(^|\s)drame(\s|$)|(^|\s)drama(\s|$)/.test(text)) return "drame";
    if (/(^|\s)vaudeville(\s|$)|(^|\s)vaud(\s|$)|(^|\s)vaud\.(\s|$)/.test(text)) return "vaudeville";
    return text;
  }

  function getMainGenres(value) {
    const text = normalizeText(value);
    const genres = [];
    if (/\bcomedy\b|\bcomedie\b|\bcomedie ballet\b|\bcomic\b|\bcomique\b/.test(text)) genres.push("comedy");
    if (/\bopera\b|\bopera comique\b|\bopere\b|\blyrique\b/.test(text)) genres.push("opera");
    if (/\btragedy\b|\btragedie\b|\btragic\b/.test(text)) genres.push("tragedy");
    if (/\bdrame\b|\bdrama\b/.test(text)) genres.push("drame");
    if (/\bvaudeville\b|\bvaud\b/.test(text)) genres.push("vaudeville");
    return [...new Set(genres)].length ? [...new Set(genres)] : ["other"];
  }

  function formatLabel(value) {
    const text = String(value || "").trim();
    if (!text) return "Other";
    return text.split(" ").map(w => w ? w.charAt(0).toUpperCase() + w.slice(1) : w).join(" ");
  }

  const expandedData = nolaGenres.flatMap(d => {
    const mainGenres = getMainGenres(d.grouped_genre);
    const originalParents = getMainGenres(d.original_genre);
    const normalizedOriginal = normalizeOriginalGenre(d.original_genre);
    return mainGenres.map(main => ({
      work: d.work,
      year: d.year,
      original_genre: normalizedOriginal,
      original_genre_raw: d.original_genre,
      grouped_genre: d.grouped_genre,
      grouped_genre_normalized: normalizeText(d.grouped_genre),
      main_genre: main,
      original_parent_genres: originalParents
    }));
  });

  // --- Expand toggle ---
  const expandToggle = Inputs.toggle({ label: "Expand to specific genres", value: false });
  nolaOutput.append(expandToggle);

  // --- Main chart render function (called on toggle change) ---
  const chartMount = html`<div></div>`;
  const tableMount = html`<div></div>`;
  const inspectMount = html`<div></div>`;
  nolaOutput.append(chartMount);

  nolaOutput.append(html`<h3>Subgenre breakdown</h3>`);
  nolaOutput.append(tableMount);

  nolaOutput.append(html`<h3>Inspect Works</h3>`);
  nolaOutput.append(inspectMount);

  function renderBubble(expanded) {
    const hierarchyData = expanded
      ? {
          name: "genres",
          children: nolaSelectedGenres.map(main => {
            const rows = expandedData.filter(d => d.original_parent_genres.includes(main));
            const children = d3.rollups(
              rows.filter(d => d.original_genre && String(d.original_genre).trim() !== ""),
              v => v.length,
              d => d.original_genre
            )
              .map(([name, value]) => ({ name, value }))
              .sort((a, b) => d3.descending(a.value, b.value));
            return { name: main, children };
          }).filter(d => d.children.length > 0)
        }
      : {
          name: "genres",
          children: d3.rollups(
            expandedData.filter(d => nolaSelectedGenres.includes(d.main_genre)),
            v => v.length,
            d => d.main_genre
          )
            .map(([name, value]) => ({ name, value }))
            .sort((a, b) => d3.descending(a.value, b.value))
        };

    const root = d3.hierarchy(hierarchyData)
      .sum(d => d.value || 0)
      .sort((a, b) => b.value - a.value);

    const width = chartWidth;
    const height = 760;
    const pack = d3.pack().size([width, height]).padding(10);
    const packed = pack(root);
    const leaves = packed.leaves();

    const color = d3.scaleOrdinal().domain(nolaMainGenres).range(d3.schemeTableau10);

    const svg = d3.create("svg")
      .attr("viewBox", [0, 0, width, height])
      .attr("width", width)
      .attr("height", height)
      .style("max-width", "100%")
      .style("height", "auto")
      .style("font-family", "sans-serif");

    const node = svg.selectAll("g").data(leaves).join("g")
      .attr("transform", d => `translate(${d.x},${d.y})`);

    node.append("circle")
      .attr("r", d => d.r)
      .attr("fill", d => {
        const p = d.ancestors().find(a => a.depth === 1);
        return color(p ? p.data.name : d.data.name);
      })
      .attr("fill-opacity", expanded ? 0.75 : 0.9)
      .attr("stroke", "#333")
      .attr("stroke-width", 1);

    node.append("title").text(d => {
      const parent = d.parent?.data?.name;
      if (expanded && parent) {
        return `Main category: ${formatLabel(parent)}\nOriginal genre: ${formatLabel(d.data.name)}\nWorks: ${d.value}`;
      }
      return `Main category: ${formatLabel(d.data.name)}\nWorks: ${d.value}`;
    });

    node.append("text").selectAll("tspan")
      .data(d => {
        if (d.r < 22) return [];
        const label = formatLabel(d.data.name);
        const words = label.split(/\s+/);
        const lines = [];
        const maxChars = Math.max(8, Math.floor(d.r / 3));
        let line = "";
        for (const word of words) {
          const test = line ? `${line} ${word}` : word;
          if (test.length <= maxChars) { line = test; }
          else { if (line) lines.push(line); line = word; }
        }
        if (line) lines.push(line);
        return [...lines.slice(0, 2), String(d.value)];
      })
      .join("tspan")
      .attr("x", 0)
      .attr("y", (d, i, nodes) => `${(i - (nodes.length - 1) / 2) * 1.1}em`)
      .attr("text-anchor", "middle")
      .attr("font-size", d => d.r < 40 ? 10 : 12)
      .attr("fill", "#111")
      .text(d => d);

    chartMount.replaceChildren(svg.node());

    // --- Summary table ---
    const summaryTable = expanded
      ? nolaSelectedGenres.flatMap(main => {
          const rows = expandedData.filter(d => d.original_parent_genres.includes(main));
          return d3.rollups(
            rows.filter(d => d.original_genre && String(d.original_genre).trim() !== ""),
            v => v.length,
            d => d.original_genre
          )
            .map(([subgenre, works]) => ({ main_genre: formatLabel(main), subgenre: formatLabel(subgenre), works }))
            .sort((a, b) => d3.descending(a.works, b.works));
        })
      : d3.rollups(
          expandedData.filter(d => nolaSelectedGenres.includes(d.main_genre)),
          v => v.length,
          d => d.main_genre
        )
          .map(([main_genre, works]) => ({ main_genre: formatLabel(main_genre), works }))
          .sort((a, b) => d3.descending(a.works, b.works));

    tableMount.replaceChildren(Inputs.table(summaryTable));

    // --- Inspect works selector ---
    const selectOptions = nolaSelectedGenres.length > 0 ? nolaSelectedGenres : ["None selected"];
    const genreSelect = Inputs.select(selectOptions, {
      label: "Inspect works in main category:",
      value: selectOptions.includes("comedy") ? "comedy" : selectOptions[0],
      format: d => formatLabel(d)
    });

    function renderInspectTable(selectedMainGenre) {
      const filteredWorks = expandedData
        .filter(d => expanded
          ? d.original_parent_genres.includes(selectedMainGenre)
          : d.main_genre === selectedMainGenre)
        .map(d => ({
          work: d.work,
          year: d.year,
          main_genre: expanded
            ? d.original_parent_genres.map(formatLabel).join(", ")
            : formatLabel(d.main_genre),
          grouped_genre: d.grouped_genre,
          original_genre: formatLabel(d.original_genre)
        }));
      worksTableMount.replaceChildren(Inputs.table(filteredWorks));
    }

    const worksTableMount = html`<div></div>`;
    genreSelect.addEventListener("input", () => renderInspectTable(genreSelect.value));
    inspectMount.replaceChildren(genreSelect, worksTableMount);
    renderInspectTable(genreSelect.value);
  }

  // Initial render
  renderBubble(expandToggle.value);

  // Re-render when toggle changes
  expandToggle.addEventListener("input", () => renderBubble(expandToggle.value));
}
```


```js
invalidation.then(notifyEmbedReady());
```

