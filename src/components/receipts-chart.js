import * as d3 from "npm:d3";
import * as Plot from "npm:@observablehq/plot";

export function yearly_receipts(entries, {origins, start_year, end_year}) {
  const theaters = [...new Set(origins.filter(Boolean))];
  const yearly = d3.rollup(
    entries.filter(d => theaters.includes(d.origin)),
    v => ({total: d3.sum(v, d => d.receipts), days: v.length}),
    d => d.origin,
    d => d.year
  );
  return theaters.flatMap(origin =>
    d3.range(start_year, end_year + 1).map(year => {
      const s = yearly.get(origin)?.get(year);
      return {
        origin,
        year,
        value: s ? (s.total) : null
      };
    })
  );
}

export function yearly_receipts_avg(entries, performance_days, {origins, start_year, end_year}) {
  const count_of = new Map(performance_days.map(d => [`${d.origin}|${d.year}`, d.count]));
  return yearly_receipts(entries, {origins, start_year, end_year}).map(d => {
    const days = count_of.get(`${d.origin}|${d.year}`);
    return {...d, count: days, value: d.value != null && days > 0 ? d.value / days : null};
  });
}

function axis(origin, entries, anchor, {color_map, name_and_currency_map, ticks = 6, label, color}) {
  const mx = d3.max(entries, d => d.value) || 1;
  const scale = d3.scaleLinear([0, mx], [0, 1]);
  return Plot.axisY(d3.ticks(0, mx, ticks), {
    anchor,
    y: scale,
    tickFormat: d3.format(",.0f"),
    color: color ?? color_map[origin] ?? "#999",
    label: label ?? name_and_currency_map[origin] ?? origin,
    grid: anchor === "left"
  });
}

export function receipts_chart_yearly(
  entries,
  {origins, start_year, end_year, color_map = {}, name_map = {}, name_and_currency_map = {}, width = 900} = {}
) {
  const theaters = [...new Set(origins.filter(Boolean))];
  const data = yearly_receipts(entries, {origins: theaters, start_year: start_year, end_year: end_year});
  const currencies_used = new Set(theaters.map(o => name_and_currency_map[o]));
  const same_currency = theaters.length > 1 && currencies_used.size === 1 && !currencies_used.has(undefined);
  const shared_max = d3.max(data, d => d.value) || 1;
  const groups = theaters.map(origin => ({
    origin,
    entries: data.filter(d => d.origin === origin),
    color: color_map[origin] ?? "#999"
  }));

  const subtitle = document.createElement("h3");
  subtitle.textContent = "Each theater's receipts are expressed in its own currency; the relative heights of the lines do not necessarily reflect the true relationship between different theaters' receipts. \n Note: the currency of the Comédie-Française receipts changed from livres (1680-1793) to francs (1799-1815).";
  subtitle.style.whiteSpace = "pre-line";
  subtitle.style.fontSize = "0.8rem";

  return Plot.plot({
    title: `Yearly Box Office Receipts, ${start_year}–${end_year}`,
    subtitle,
    width,
    marginLeft: 80,
    marginRight: 80,
    marginBottom: 40,
    x: {label: null, tickFormat: "d"},
    y: {axis: null, domain: [0, 1]},
    color: {
      domain: theaters,
      range: theaters.map(o => color_map[o] ?? "#999"),
      tickFormat: d => name_map[d] || d,
      legend: true
    },
    marks: [
      Plot.ruleY([0]),
      ...groups.flatMap(({origin, entries, color}) => {
        const mx = same_currency ? shared_max : d3.max(entries, d => d.value) || 1;
        return [
          Plot.lineY(entries, {
            x: "year",
            y: d => (d.value == null ? null : d.value / mx),
            stroke: color,
            strokeWidth: 2,
            title: d => `${name_and_currency_map[origin] || origin}\n${d.year}: ${d3.format(",.0f")(d.value)}`,
            tip: true
          }),
          Plot.dot(entries, {x: "year", y: d => (d.value == null ? null : d.value / mx), fill: color, r: 2.5})
        ];
      }),
      ...(same_currency
        ? [axis(null, data, "left", {
            color_map,
            name_and_currency_map,
            label: `${[...currencies_used][0]}`,
            color: "#666"
          })]
        : groups.map(({origin, entries}, i) =>
            axis(origin, entries, i === 0 ? "left" : "right", {color_map, name_and_currency_map})
          )),
    ]
  });
}

export function receipts_chart_yearly_avg(
  entries,
  {origins, start_year, end_year, performance_days = [], color_map = {}, name_map = {}, name_and_currency_map = {}, width = 900} = {}
) {
  const theaters = [...new Set(origins.filter(Boolean))];
  const data = yearly_receipts_avg(entries, performance_days, {origins: theaters, start_year: start_year, end_year: end_year});
  const currencies_used = new Set(theaters.map(o => name_and_currency_map[o]));
  const same_currency = theaters.length > 1 && currencies_used.size === 1 && !currencies_used.has(undefined);
  const shared_max = d3.max(data, d => d.value) || 1;
  const groups = theaters.map(origin => ({
    origin,
    entries: data.filter(d => d.origin === origin),
    color: color_map[origin] ?? "#999"
  }));

  const subtitle = document.createElement("h3");
  subtitle.textContent = "Each theater's receipts are expressed in its own currency; the relative heights of the lines do not necessarily reflect the true relationship between different theaters' receipts. \n Note: the currency of the Comédie-Française receipts changed from livres (1680-1793) to francs (1799-1815).";
  subtitle.style.whiteSpace = "pre-line";
  subtitle.style.fontSize = "0.8rem";

  return Plot.plot({
    title: `Yearly Average per Performance Night, ${start_year}–${end_year}`,
    subtitle,
    width,
    marginLeft: 80,
    marginRight: 80,
    marginBottom: 40,
    x: {label: null, tickFormat: "d"},
    y: {axis: null, domain: [0, 1]},
    color: {
      domain: theaters,
      range: theaters.map(o => color_map[o] ?? "#999"),
      tickFormat: d => name_map[d] || d,
      legend: true
    },
    marks: [
      Plot.ruleY([0]),
      ...groups.flatMap(({origin, entries, color}) => {
        const mx = same_currency ? shared_max : d3.max(entries, d => d.value) || 1;
        return [
          Plot.lineY(entries, {
            x: "year",
            y: d => (d.value == null ? null : d.value / mx),
            stroke: color,
            strokeWidth: 2,
            title: d => `${name_and_currency_map[origin] || origin}\n${d.year}: ${d3.format(",.0f")(d.value)}`,
            tip: true
          }),
          Plot.dot(entries, {x: "year", y: d => (d.value == null ? null : d.value / mx), fill: color, r: 2.5})
        ];
      }),
      ...(same_currency
        ? [axis(null, data, "left", {
            color_map,
            name_and_currency_map,
            label: `${[...currencies_used][0]}`,
            color: "#666"
          })]
        : groups.map(({origin, entries}, i) =>
            axis(origin, entries, i === 0 ? "left" : "right", {color_map, name_and_currency_map})
          )),
    ]
  });
}

export function receipts_chart_yearly_w_performances(
  entries,
  {origins, start_year, end_year, performance_days = [], color_map = {}, name_map = {}, name_and_currency_map = {}, width = 900} = {}
) {
  const theaters = [...new Set(origins.filter(Boolean))];
  const count_of = new Map(performance_days.map(d => [`${d.origin}|${d.year}`, d.count]));
  const data = yearly_receipts(entries, {origins: theaters, start_year: start_year, end_year: end_year})
    .map(d => ({...d, count: count_of.get(`${d.origin}|${d.year}`)}));

  const currencies_used = new Set(theaters.map(o => name_and_currency_map[o]));
  const same_currency = theaters.length > 1 && currencies_used.size === 1 && !currencies_used.has(undefined);
  const shared_max = d3.max(data, d => d.value) || 1;
  const show_bars = performance_days.length > 0;
  const count_scale_of = Object.fromEntries(theaters.map(origin => [
    origin,
    d3.scaleLinear([0, d3.max(performance_days.filter(d => d.origin === origin), d => d.count) || 1], [0, 1])
  ]));
  const bar_slot = 0.8 / (theaters.length || 1);
  const groups = theaters.map(origin => ({
    origin,
    entries: data.filter(d => d.origin === origin),
    color: color_map[origin] ?? "#999"
  }));

  const subtitle = document.createElement("h3");
  subtitle.textContent = "Each theater's receipts are expressed in its own currency; the relative heights of the lines do not necessarily reflect the true relationship between different theaters' receipts. \n Note: the currency of the Comédie-Française receipts changed from livres (1680-1793) to francs (1799-1815).";
  subtitle.style.whiteSpace = "pre-line";
  subtitle.style.fontSize = "0.8rem";

  return Plot.plot({
    title: `Yearly Box Office Receipts, ${start_year}–${end_year}`,
    subtitle,
    width,
    marginLeft: 80,
    marginRight: 80,
    marginBottom: 40,
    x: {label: null, tickFormat: "d"},
    y: {axis: null, domain: [0, 1]},
    color: {
      domain: theaters,
      range: theaters.map(o => color_map[o] ?? "#999"),
      tickFormat: d => name_map[d] || d,
      legend: true
    },
    marks: [
      Plot.ruleY([0]),
      ...(show_bars
        ? theaters.map((origin, i) =>
            Plot.rect(performance_days.filter(d => d.origin === origin && d.count > 0), {
              x1: d => d.year - 0.4 + i * bar_slot,
              x2: d => d.year - 0.4 + (i + 1) * bar_slot,
              y1: 0,
              y2: d => count_scale_of[origin](d.count),
              fill: color_map[origin] ?? "#999",
              fillOpacity: 0.25
            })
          )
        : []),
      ...groups.flatMap(({origin, entries, color}) => {
        const mx = same_currency ? shared_max : d3.max(entries, d => d.value) || 1;
        return [
          Plot.lineY(entries, {
            x: "year",
            y: d => (d.value == null ? null : d.value / mx),
            stroke: color,
            strokeWidth: 2,
            title: d => `${name_and_currency_map[origin] || origin}\n${d.year}: ${d3.format(",.0f")(d.value)}`,
            tip: true
          }),
          Plot.dot(entries, {x: "year", y: d => (d.value == null ? null : d.value / mx), fill: color, r: 2.5})
        ];
      }),
      ...(same_currency
        ? [axis(null, data, "left", {
            color_map,
            name_and_currency_map,
            label: `${[...currencies_used][0]}`,
            color: "#666"
          })]
        : groups.map(({origin, entries}, i) =>
            axis(origin, entries, i === 0 ? "left" : "right", {color_map, name_and_currency_map})
          )),
    ]
  });
}
