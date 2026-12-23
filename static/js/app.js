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
const still = () => !root.hasAttribute("data-move");
document.querySelectorAll("[data-motion]").forEach((button) => {
  button.textContent = still() ? "Play motion" : "Pause motion";
  button.addEventListener("click", () => window.setMotion(still()));
});

// Things further down the page drop in when you reach them.
const DROP = "linear(0, 0.009, 0.035 2.1%, 0.141, 0.281 6.7%, 0.723 12.9%, 0.938 16.7%, 1.017, 1.077, 1.121, 1.149 24.3%, 1.159, 1.163, 1.161, 1.154 29.9%, 1.129 32.8%, 1.051 39.6%, 1.017 43.1%, 0.991, 0.977 51%, 0.974 53.8%, 0.975 57.1%, 0.997 69.8%, 1.003 76.9%, 1.004 83.8%, 1)";
if (!still() && !document.body.classList.contains("landing")) {
  const below = [...document.querySelectorAll("main .card, main .row, main .number, main tbody tr")].filter((el) => el.getBoundingClientRect().top > innerHeight);
  const arrive = new IntersectionObserver((entries) => {
    let n = 0;
    for (const { target, isIntersecting } of entries) {
      if (!isIntersecting) continue;
      arrive.unobserve(target);
      target.animate([{ opacity: 0, translate: "0 60px", rotate: `${n % 2 ? 2 : -2}deg` }, { opacity: 1, offset: 0.2 }, { opacity: 1, translate: "0 0", rotate: "0deg" }], { duration: 900, delay: n++ * 60, easing: DROP, fill: "backwards" });
    }
  });
  below.forEach((el) => arrive.observe(el));
}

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
function confetti(from, amount = 70) {
  const colours = ["#ffc01f", "#f7817b", "#0b6e75", "#5ccb8b", "#8edbe8", "#c42617"];
  for (let i = 0; i < amount; i++) {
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
const party = document.querySelector("[data-party]");
if (party && !still()) confetti(party.getBoundingClientRect());
