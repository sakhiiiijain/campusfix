// Small behaviours shared by every page. The site works without them.
document.addEventListener("submit", (event) => {
  const form = event.target;
  if (form.dataset.confirm && !window.confirm(form.dataset.confirm)) {
    event.preventDefault();
    return;
  }
  // Stop double clicks. Done after submit starts so the clicked button's value is still sent.
  setTimeout(() => {
    if (event.defaultPrevented || form.method !== "post") return;
    form.querySelectorAll("button").forEach((button) => (button.disabled = true));
  });
});
// Coming back with the Back button restores the page as it was, disabled buttons included.
window.addEventListener("pageshow", () =>
  document.querySelectorAll("form button:disabled").forEach((button) => (button.disabled = false)),
);
document.querySelectorAll("[data-select]").forEach((el) => el.addEventListener("focus", () => el.select()));
document.querySelectorAll("[data-print]").forEach((el) => el.addEventListener("click", () => window.print()));

// --- Motion ------------------------------------------------------------------
const root = document.documentElement;
const still = () => root.hasAttribute("data-still") || matchMedia("(prefers-reduced-motion: reduce)").matches;
const store = {
  get: () => { try { return localStorage.getItem("still"); } catch { return null; } },
  set: (on) => { try { localStorage.setItem("still", on ? "1" : ""); } catch { /* private window */ } },
};
const label = () =>
  document.querySelectorAll("[data-motion]").forEach((b) => (b.textContent = root.hasAttribute("data-still") ? "Play motion" : "Pause motion"));
root.toggleAttribute("data-still", Boolean(store.get()));
label();
document.querySelectorAll("[data-motion]").forEach((button) =>
  button.addEventListener("click", () => {
    store.set(root.toggleAttribute("data-still"));
    label();
  }),
);

// Numbers count up to their value.
document.querySelectorAll("[data-count]").forEach((el) => {
  const text = el.textContent.trim();
  const found = text.match(/^(\d+(?:\.\d+)?)(.*)$/);
  if (!found || still()) return;
  const [, goal, tail] = found;
  const places = (goal.split(".")[1] || "").length;
  const began = performance.now();
  const tick = (now) => {
    const t = Math.min(1, Math.max(0, now - began) / 900);
    el.textContent = t < 1 ? (goal * (1 - (1 - t) ** 4)).toFixed(places) + tail : text;
    if (t < 1) requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
});

// Eyes follow the pointer.
const pupils = document.querySelectorAll(".pupil");
if (pupils.length)
  addEventListener("pointermove", (event) =>
    pupils.forEach((el) => {
      if (still()) return;
      const box = el.getBoundingClientRect();
      const x = event.clientX - box.left - box.width / 2;
      const y = event.clientY - box.top - box.height / 2;
      const far = Math.hypot(x, y) || 1;
      const reach = Math.min(1, far / 160) * (el.closest(".lost") ? 4 : 12);
      el.style.setProperty("--px", `${(x / far) * reach}px`);
      el.style.setProperty("--py", `${(y / far) * reach}px`);
    }),
  );

// Confetti when something good happens.
const party = document.querySelector("[data-party]");
if (party && !still()) {
  const from = party.getBoundingClientRect();
  const colours = ["#ffc01f", "#f7817b", "#0b6e75", "#5ccb8b", "#8edbe8", "#c42617"];
  for (let i = 0; i < 70; i++) {
    const bit = document.createElement("i");
    bit.className = "bit";
    bit.setAttribute("aria-hidden", "true");
    bit.style.background = colours[i % colours.length];
    bit.style.left = `${from.left + from.width * Math.random()}px`;
    bit.style.top = `${from.top + 20}px`;
    document.body.append(bit);
    const x = (Math.random() - 0.5) * 420;
    const up = -120 - Math.random() * 220;
    bit
      .animate(
        [
          { transform: "none", easing: "cubic-bezier(0.1, 0.8, 0.4, 1)" },
          { transform: `translate(${x * 0.7}px, ${up}px) rotate(${x}deg)`, offset: 0.35, easing: "ease-in" },
          { transform: `translate(${x}px, ${innerHeight * 0.8}px) rotate(${x * 4}deg)`, opacity: 0.9 },
        ],
        { duration: 1700 + Math.random() * 1100, delay: Math.random() * 180, fill: "backwards" },
      )
      .finished.then(() => bit.remove());
  }
}
