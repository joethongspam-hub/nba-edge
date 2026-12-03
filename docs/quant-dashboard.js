"use strict";

const $ = id => document.getElementById(id);
const format = (n, digits=3) => Number.isFinite(n) ? n.toFixed(digits) : "—";
const pct = n => Number.isFinite(n) ? format(100*n, 1)+"%" : "—";
const units = n => Number.isFinite(n) ? format(n, 2)+"u" : "—";

function fillTable(id, rows, empty, columns=3) {
  const target = $(id);
  target.replaceChildren();
  if (!rows.length) {
    const tr = document.createElement("tr"), td = document.createElement("td");
    td.colSpan = columns;
    td.textContent = empty;
    tr.append(td); target.append(tr);
  }
  for (const row of rows) {
    const tr = document.createElement("tr");
    row.forEach((value, i) => {
      const cell = document.createElement(i ? "td" : "th");
      if (!i) cell.scope = "row";
      cell.textContent = value; tr.append(cell);
    });
    target.append(tr);
  }
}

function chart(curve) {
  const root = $("curve");
  root.replaceChildren();
  if (!curve.length) {
    root.textContent = "No matched, settled games to chart.";
    return;
  }
  const pts = [{model_units:0,market_units:0}, ...curve];
  const values = pts.flatMap(p => [p.model_units,p.market_units]);
  const lo = Math.min(-1, ...values), hi = Math.max(1, ...values);
  const x = i => 52 + 526*i/(pts.length-1), y = v => 12 + 164*(hi-v)/(hi-lo);
  function svg(tag, attrs) {
    const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const [k,v] of Object.entries(attrs)) el.setAttribute(k, v);
    return el;
  }
  const graph = svg("svg", {viewBox:"0 0 600 202",class:"chart",role:"img",
    "aria-label":"Cumulative paper units for Sports Edge and the market favorite. Exact values in the table below."});
  for (const v of new Set([lo,0,hi])) {
    graph.append(svg("line",{x1:52,x2:578,y1:y(v),y2:y(v),stroke:"#53657e","stroke-dasharray":"4 3"}));
    const label = svg("text",{x:46,y:y(v)+4,"text-anchor":"end",fill:"#b4c5db","font-size":11});
    label.textContent = format(v,1)+"u"; graph.append(label);
  }
  for (const [key, color] of [["model_units","#66dcc3"],["market_units","#ffc785"]]) {
    graph.append(svg("polyline",{points:pts.map((p,i)=>x(i)+","+y(p[key])).join(" "),
      fill:"none",stroke:color,"stroke-width":2.5,"stroke-linejoin":"round"}));
  }
  const end = svg("text",{x:578,y:195,"text-anchor":"end",fill:"#b4c5db","font-size":11});
  end.textContent=curve[curve.length-1].date;
  graph.append(end); root.append(graph);
}

function render(data) {
  const r = data.reports[$("sport").value][$("market").value];
  const m = r.model, b = r.market, interval = r.interval95;
  $("report").hidden = false;
  const local = date => date ? new Intl.DateTimeFormat("en-US",{dateStyle:"medium",timeStyle:"short",timeZone:"America/Chicago"}).format(new Date(date))+" CT" : "not recorded";
  $("status").textContent = "FanDuel only · Forecast archive: "+local(data.archive_updated)+
    (data.settled_updated ? " · Final-score check: "+local(data.settled_updated) : "");
  $("coverage").textContent = r.scored+" scored across "+r.scored_dates+" game dates · "+r.matched_pushes+
    " matched pushes · "+r.unmatched+" unmatched settled · "+r.unsettled+" unsettled.";
  fillTable("summary", [
    ["Brier ↓",format(m.brier),format(b.brier)],["Log loss ↓",format(m.log_loss),format(b.log_loss)],
    ["Paper W–L–P", ...[m,b].map(x=>x.paper.games ? [x.paper.wins,x.paper.losses,x.paper.pushes].join("–") : "—")],
    ["Paper win rate",pct(m.paper.win_rate),pct(b.paper.win_rate)],
    ["Paper units",units(m.paper.units),units(b.paper.units)],["Paper ROI",pct(m.paper.roi),pct(b.paper.roi)],
    ["Max drawdown",units(m.paper.max_drawdown_units),units(b.paper.max_drawdown_units)]
  ]);
  $("uncertainty").textContent = interval ?
    "Model improvement (positive is better), estimated 95% intervals: Brier "+interval.brier.map(x=>format(x)).join(" to ")+
    "; log loss "+interval.log_loss.map(x=>format(x)).join(" to ")+". Intervals that cross zero are inconclusive." :
    "At least "+data.min_bootstrap_dates+" scored game dates are needed to show uncertainty intervals.";
  for (const [id, bins] of [["modelBins",m.calibration],["marketBins",b.calibration]]) {
    fillTable(id,bins.map(v=>[Math.round(100*v.low)+"–"+Math.round(100*v.high)+"%",v.n,pct(v.expected),pct(v.observed)]),"No scored games",4);
  }
  chart(r.daily_curve);
  fillTable("daily",r.daily_curve.map(v=>[v.date,units(v.model_units),units(v.market_units)]),"No matched, settled games");
}

fetch("quant_performance.json",{cache:"no-store"}).then(res=>{
  if (!res.ok) throw Error("Report unavailable");
  return res.json();
}).then(data=>{
  if (data.schema_version !== 1 || data.book !== "fanduel") throw Error("Unsupported report");
  render(data);
  for (const id of ["sport","market"]) $(id).addEventListener("change",()=>render(data));
}).catch(()=>{
  $("report").hidden=true;
  $("status").textContent="Quant report unavailable. Try reloading the page.";
});
