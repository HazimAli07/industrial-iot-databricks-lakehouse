const el = id => document.getElementById(id);
const number = new Intl.NumberFormat("en-CA");
const percent = new Intl.NumberFormat("en-CA", { style: "percent", minimumFractionDigits: 2, maximumFractionDigits: 2 });
const dayFormat = new Intl.DateTimeFormat("en-CA", { month: "short", day: "numeric", timeZone: "UTC" });
const date = iso => dayFormat.format(new Date(iso + "T12:00:00Z"));
const afr = (failures, driveDays) => driveDays ? percent.format(365 * failures / driveDays) : "—";
const numberText = value => number.format(value);
let data, dayRows = [], tableRows = [], chartInfo;

function selectDay(index) {
  const row = dayRows[index];
  if (!row) return;
  el("day-index").value = index;
  el("day-index").setAttribute("aria-valuetext", date(row[0]));
  el("selection").textContent = `${date(row[0])} · ${numberText(row[1])} drive-days · ${numberText(row[2])} failures`;
  draw();
}

function applyWindow() {
  const model = el("scope").value;
  const month = el("month").value;
  const series = model ? new Map(data.series[model].map(row => [row[0], row.slice(1)])) : null;
  dayRows = data.daily
    .map((row, index) => series ? [row[0], ...(series.get(index) ?? [0, 0, 0, 0])] : row)
    .filter(row => month === "all" || row[0].slice(5, 7) === month);
  const totals = dayRows.reduce(([exposure, failures, measured], row) =>
    [exposure + row[1], failures + row[2], measured + row[3]], [0, 0, 0]);
  const [exposure, failures, measured] = totals;
  el("exposure").textContent = numberText(exposure);
  el("failures").textContent = numberText(failures);
  el("afr").textContent = afr(failures, exposure);
  el("scope-description").textContent = exposure
    ? `${numberText(measured)} drive-days have a plausible SMART 194 temperature reading in this scope. Sensor coverage varies by model.`
    : "This model did not report any accepted drive-days in the selected period.";
  el("chart-sub").textContent = `${model || "Full fleet"} · ${date(dayRows[0][0])}–${date(dayRows.at(-1)[0])} · each bar is one source day`;
  el("day-index").min = 0;
  el("day-index").max = dayRows.length - 1;
  selectDay(Math.floor(dayRows.length / 2));
}

function draw() {
  const canvas = el("timeline");
  const { width, height } = canvas.getBoundingClientRect();
  const context = canvas.getContext("2d");
  if (!width || !height || !dayRows.length || !context) return;
  const ratio = Math.min(2, window.devicePixelRatio || 1);
  canvas.width = Math.round(width * ratio);
  canvas.height = Math.round(height * ratio);
  context.setTransform(ratio, 0, 0, ratio, 0, 0);
  const metric = el("metric").value === "exposure" ? 1 : 2;
  const maximum = Math.max(1, ...dayRows.map(row => row[metric]));
  const step = 10 ** Math.floor(Math.log10(maximum));
  const ceiling = Math.ceil(maximum / step) * step;
  const margin = ceiling >= 10000 ? 65 : 38, right = width - 5, top = 15, bottom = height - 29;
  const barStep = (right - margin) / dayRows.length;
  chartInfo = { margin, right, barStep };
  const y = n => bottom - (bottom - top) * n / ceiling;
  const picked = Number(el("day-index").value);
  context.font = "11px ui-monospace, monospace";
  context.fillStyle = "#bed5c6";
  const marks = [...new Set(Array.from({ length: 5 }, (_, i) => Math.round(ceiling * i / 4)))];
  for (const tick of marks) {
    const offset = y(tick);
    context.strokeStyle = "#354e44";
    context.beginPath();
    context.moveTo(margin, offset);
    context.lineTo(right, offset);
    context.stroke();
    context.fillText(numberText(tick), 2, offset + 4);
  }
  for (const [i, row] of dayRows.entries()) {
    const pixels = bottom - y(row[metric]);
    context.fillStyle = i === picked ? "#fff0be" : (metric === 2 ? "#a6e5a5" : "#80bbb1");
    if (pixels > 0) context.fillRect(margin + i * barStep, bottom - pixels, Math.max(1, barStep - 1.1), pixels);
    if (i === picked) {
      context.strokeStyle = "#e9bb7c";
      context.beginPath();
      context.moveTo(margin + (i + .5) * barStep, top);
      context.lineTo(margin + (i + .5) * barStep, bottom);
      context.stroke();
    }
  }
  context.fillStyle = "#bed5c6";
  const count = width < 440 ? 3 : 5;
  for (let i = 0; i < count; i++) {
    const index = Math.round((dayRows.length - 1) * i / (count - 1));
    const text = date(dayRows[index][0]);
    const max = context.measureText(text).width;
    context.fillText(text, Math.max(margin, Math.min(right - max, margin + index * barStep - max / 2)), height - 9);
  }
}

function cell(text, header = false) {
  const node = document.createElement(header ? "th" : "td");
  if (header) node.scope = "row";
  node.textContent = text;
  return node;
}

function showModels() {
  const name = el("search").value.trim().toLowerCase();
  const cutoff = Number(el("threshold").value);
  const mode = el("sort").value;
  const method = mode === "failures" ? (a, b) => b[2] - a[2]
    : mode === "rate" ? (a,b) => b[2] / b[1] - a[2] / a[1] : (a,b) => b[1] - a[1];
  tableRows = data.models.filter(row => row[1] >= cutoff && row[0].toLowerCase().includes(name))
    .sort((a,b) => method(a,b) || b[1] - a[1] || a[0].localeCompare(b[0]));
  const rendered = tableRows.slice(0, 45);
  el("table-count").textContent = `${numberText(tableRows.length)} models match · ${numberText(rendered.length)} shown in the table`;
  el("export").disabled = tableRows.length === 0;
  el("rows").replaceChildren(...rendered.map(([model, driveDays, failures]) => {
    const tr = document.createElement("tr");
    const th = cell(model, true);
    th.className = "model-key";
    const action = cell("");
    if (Object.hasOwn(data.series, model)) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "view-button";
      button.textContent = "Inspect";
      button.setAttribute("aria-label", "Inspect daily data for " + model);
      button.addEventListener("click", () => {
        el("scope").value = model;
        el("month").value = "all";
        applyWindow();
        el("scope").focus();
      });
      action.append(button);
    } else {
      action.textContent = "Quarter only";
      action.className = "no-view";
    }
    tr.append(th, cell(numberText(driveDays)), cell(numberText(failures)), cell(afr(failures, driveDays)), action);
    return tr;
  }));
}

function exportTable() {
  const csvCell = value => {
    const text = String(value);
    const safe = /^[\s\uFEFF]*[=+@-]|^[\t\r\n]/u.test(text) ? "'" + text : text;
    return '"' + safe.replaceAll('"', '""') + '"';
  };
  const lines = ["model,drive_days,failure_flags,annualized_rate_percent,temperature_readings"];
  for (const [model, driveDays, failures, temperatureReadings] of tableRows)
    lines.push([csvCell(model), driveDays, failures, (36500 * failures / driveDays).toFixed(6), temperatureReadings].join(","));
  const href = URL.createObjectURL(new Blob([lines.join("\r\n") + "\r\n"], { type: "text/csv;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = href;
  link.download = "backblaze-q3-2025-model-comparison.csv";
  link.click();
  setTimeout(() => URL.revokeObjectURL(href), 1000);
}

async function start() {
  try {
    const resp = await fetch(new URL("quarter.json", import.meta.url));
    if (!resp.ok) throw new Error(String(resp.status));
    data = await resp.json();
    el("snapshot-note").textContent = `${numberText(data.physicalSerials)} unique drive serials · ${data.files} source days`;
    for (const model of Object.keys(data.series)) el("scope").add(new Option(model, model));
    for (const field of ["scope", "month", "metric", "day-index"]) el(field).disabled = false;
    for (const field of ["scope", "month"]) el(field).addEventListener("change", applyWindow);
    el("metric").addEventListener("change", draw);
    el("day-index").addEventListener("input", event => selectDay(Number(event.target.value)));
    el("timeline").addEventListener("pointermove", event => {
      if (!chartInfo || event.pointerType === "touch") return;
      const x = event.clientX - event.currentTarget.getBoundingClientRect().x;
      const idx = Math.floor((x - chartInfo.margin) / chartInfo.barStep);
      if (idx !== Number(el("day-index").value)) selectDay(idx);
    });
    for (const [id, value] of Object.entries({ ...data.quality, accepted: data.driveDays }))
      el(id).textContent = numberText(value);
    el("quality-note").textContent = data.missingDays.length
      ? `The archive omits ${data.missingDays.join(", ")}. Those dates are outside the exposure denominator.`
      : "The archive contains every day of the quarter. All daily files passed row reconciliation.";
    for (const field of ["search", "threshold", "sort"]) el(field).addEventListener("input", showModels);
    el("export").addEventListener("click", exportTable);
    new ResizeObserver(draw).observe(el("timeline"));
    applyWindow();
    showModels();
  } catch {
    el("snapshot-note").textContent = "The quarter could not load. Try reloading or open the source manifest.";
  }
}
start();
