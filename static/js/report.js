// Report form: location picker, photo previews, emergency notice and the duplicate check.
const form = document.getElementById("report-form");
const hidden = form.elements.location;
const selects = [...form.querySelectorAll("[data-level]")];
const slot = document.getElementById("match-slot");
const send = document.getElementById("send");

// --- Location picker ---------------------------------------------------------
let tree = {};
const keysAt = (level) => {
  let node = tree;
  for (let i = 0; i < level; i++) node = node?.[selects[i].value];
  if (!node) return [];
  return level === 3 ? node.map(([id, room]) => [String(id), room]) : Object.keys(node).map((k) => [k, k]);
};

function fill(level, wanted) {
  selects.slice(level).forEach((select) => {
    select.replaceChildren();
    select.disabled = true;
  });
  hidden.value = "";
  const options = keysAt(level);
  const select = selects[level];
  if (!options.length) return;
  options.sort((a, b) => a[1].localeCompare(b[1], undefined, { numeric: true }));
  select.append(new Option("Choose one", "\u0000"));
  options.forEach(([value, label]) => select.append(new Option(label || "Not divided", value)));
  select.disabled = false;
  const only = options.length === 1 ? options[0][0] : undefined;
  const pick = wanted?.[level] ?? only;
  if (pick !== undefined && options.some(([value]) => value === pick)) {
    select.value = pick;
    chosen(level, wanted);
  }
}

function chosen(level, wanted) {
  if (level < 3) fill(level + 1, wanted);
  else hidden.value = selects[3].value === "\u0000" ? "" : selects[3].value;
  paintPlate();
  clearMatches();
}

// The door plate fills in as the place is chosen.
function paintPlate() {
  const box = document.getElementById("plate");
  const [building, ...rest] = selects.map((select) =>
    !select.value || select.value === "\u0000" ? "" : select.selectedOptions[0].textContent,
  );
  box.hidden = !building;
  box.querySelector("b").textContent = building;
  box.querySelector(".plate div").replaceChildren(
    ...["Block", "Floor", "Room"].flatMap((name, i) => {
      if (!rest[i] || rest[i] === "Not divided") return [];
      const part = document.createElement("span");
      const label = document.createElement("i");
      label.textContent = name;
      part.append(label, rest[i]);
      return [part];
    }),
  );
}

function pathTo(id) {
  for (const [b, blocks] of Object.entries(tree))
    for (const [k, floors] of Object.entries(blocks))
      for (const [f, rooms] of Object.entries(floors))
        if (rooms.some(([room]) => String(room) === id)) return [b, k, f, id];
}

selects.forEach((select, level) => select.addEventListener("change", () => chosen(level)));
const keepMatches = slot.children.length > 0;
fetch(form.dataset.locations)
  .then((response) => response.json())
  .then((data) => {
    tree = data;
    const saved = slot.innerHTML;
    fill(0, pathTo(hidden.value));
    if (keepMatches) showMatches(saved);
  })
  .catch(() => {
    selects[0].replaceChildren(new Option("Could not load places. Reload the page."));
  });

// --- Photos and danger -------------------------------------------------------
form.elements.photos.addEventListener("change", (event) => {
  const box = document.getElementById("previews");
  box.replaceChildren();
  [...event.target.files].slice(0, 4).forEach((file) => {
    const img = new Image();
    img.src = URL.createObjectURL(file);
    img.alt = file.name;
    img.onload = () => URL.revokeObjectURL(img.src);
    box.append(img);
  });
});
const emergency = document.getElementById("emergency");
const showEmergency = () => (emergency.hidden = form.elements.danger.value !== "5");
form.addEventListener("change", showEmergency);
showEmergency();

// --- Duplicate check ---------------------------------------------------------
// Runs before the form is sent, so attached photos survive. The server repeats the check
// under a lock, which is what actually prevents duplicates.
let checked = keepMatches;
function clearMatches() {
  slot.replaceChildren();
  send.hidden = false;
  checked = false;
}
function showMatches(html) {
  slot.innerHTML = html;
  send.hidden = true;
  checked = true;
}
form.addEventListener("input", (event) => {
  if (["category", "title"].includes(event.target.name)) clearMatches();
});

// With suggestions on screen, Enter would press "Same problem". Make people choose.
form.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && event.target.matches("input") && slot.children.length) event.preventDefault();
});

form.addEventListener("submit", async (event) => {
  if (!hidden.value) {
    event.preventDefault();
    const missing = selects.find((s) => !s.disabled && s.value === "\u0000") ?? selects[0];
    missing.focus();
    missing.setCustomValidity("Choose where the problem is.");
    missing.reportValidity();
    missing.addEventListener("change", () => missing.setCustomValidity(""), { once: true });
    return;
  }
  if (checked) return;
  event.preventDefault();
  send.disabled = true;
  const data = new FormData(form);
  data.delete("photos");
  try {
    const response = await fetch(form.dataset.check, { method: "POST", body: data });
    if (response.status === 200) {
      showMatches(await response.text());
      document.getElementById("matches").focus();
      send.disabled = false;
      return;
    }
  } catch {
    // Offline or a server hiccup: submit anyway, the server checks again.
  }
  checked = true;
  form.requestSubmit(); // a disabled button cannot be the submitter, so none is passed
});
