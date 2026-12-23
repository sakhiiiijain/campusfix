// Plain SVG charts with hover tooltips. Data comes from the page, not from another request.
const data = JSON.parse(document.getElementById("chart-data").textContent);
const NS = "http://www.w3.org/2000/svg";
const OPENED = "#0b6e75";
const RESOLVED = "#f7817b";

function el(name, attributes, text) {
  const node = document.createElementNS(NS, name);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
  if (text !== undefined) node.textContent = text;
  return node;
}

function tooltip(box) {
  const tip = document.createElement("div");
  tip.className = "tip";
  tip.hidden = true;
  box.append(tip);
  return (target, text) => {
    const show = (event) => {
      tip.textContent = text;
      tip.hidden = false;
      const frame = box.getBoundingClientRect();
      const x = Math.min(event.clientX - frame.left + 12, frame.width - tip.offsetWidth);
      tip.style.left = `${Math.max(0, x)}px`;
      tip.style.top = `${event.clientY - frame.top - 40}px`;
    };
    target.addEventListener("pointermove", show);
    target.addEventListener("pointerdown", show);
    target.addEventListener("pointerleave", () => (tip.hidden = true));
  };
}

// Rounded at the data end, square on the baseline.
function column(x, y, width, height, fill) {
  const r = Math.min(4, height, width / 2);
  const d = `M${x},${y + height}v${-(height - r)}q0,${-r} ${r},${-r}h${width - 2 * r}q${r},0 ${r},${r}v${height - r}z`;
  return el("path", { d, fill, class: "up" });
}
function bar(x, y, width, height, fill) {
  const r = Math.min(4, width, height / 2);
  const d = `M${x},${y}h${width - r}q${r},0 ${r},${r}v${height - 2 * r}q0,${r} ${-r},${r}h${-(width - r)}z`;
  return el("path", { d, fill, class: "along" });
}

function niceMax(value) {
  for (const step of [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000])
    if (value <= step * 4) return [step * 4, step];
  return [value, value / 4];
}

function weekly(box, rows) {
  const W = box.clientWidth, H = 240, left = 34, bottom = 26, top = 8;
  const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, height: H });
  const [max, step] = niceMax(Math.max(1, ...rows.flatMap((r) => [r.opened, r.resolved])));
  const y = (v) => top + (H - top - bottom) * (1 - v / max);
  for (let v = 0; v <= max; v += step) {
    svg.append(el("line", { x1: left, x2: W, y1: y(v), y2: y(v), stroke: v ? "#e6eaee" : "#a9b3bf" }));
    svg.append(el("text", { x: left - 8, y: y(v) + 4, "text-anchor": "end" }, v));
  }
  box.append(svg);
  const hover = tooltip(box);
  const slotWidth = (W - left) / rows.length;
  const width = Math.min(22, slotWidth / 2 - 5);
  const every = Math.ceil(52 / slotWidth);
  rows.forEach((row, i) => {
    const middle = left + slotWidth * (i + 0.5);
    if (row.opened) svg.append(column(middle - width - 1, y(row.opened), width, y(0) - y(row.opened), OPENED));
    if (row.resolved) svg.append(column(middle + 1, y(row.resolved), width, y(0) - y(row.resolved), RESOLVED));
    if ((rows.length - 1 - i) % every === 0)
      svg.append(el("text", { x: middle, y: H - 6, "text-anchor": "middle" }, row.label));
    const hit = el("rect", { x: middle - slotWidth / 2, y: top, width: slotWidth, height: H - top, fill: "transparent" });
    hover(hit, `Week of ${row.label}: ${row.opened} opened, ${row.resolved} resolved`);
    svg.append(hit);
  });
}

function bars(box, rows) {
  const W = box.clientWidth, line = 46, H = rows.length * line;
  const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, height: H });
  const max = Math.max(...rows.map((r) => r.value));
  box.append(svg);
  const hover = tooltip(box);
  rows.forEach((row, i) => {
    const y = i * line;
    const width = Math.max(4, ((W - 44) * row.value) / max);
    svg.append(el("text", { x: 0, y: y + 13 }, row.label));
    svg.append(bar(0, y + 20, width, 14, OPENED));
    svg.append(el("text", { x: width + 8, y: y + 32, class: "value" }, row.value));
    const hit = el("rect", { x: 0, y, width: W, height: line, fill: "transparent" });
    hover(hit, `${row.label}: ${row.value}${row.active === undefined ? "" : `, ${row.active} still open`}`);
    svg.append(hit);
  });
}

const draw = () =>
  document.querySelectorAll("[data-chart]").forEach((box) => {
    box.replaceChildren();
    const rows = data[box.dataset.chart];
    (box.dataset.chart === "weekly" ? weekly : bars)(box, rows);
  });
draw();
let timer;
window.addEventListener("resize", () => {
  clearTimeout(timer);
  timer = setTimeout(draw, 150);
});
