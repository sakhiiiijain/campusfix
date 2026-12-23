// The front page: repair the hostel, then try the queue, the matcher and the score.
const $ = (id) => document.getElementById(id);
// "Pause motion" counts as well as the system setting.
const calm = {
  get matches() {
    return document.documentElement.hasAttribute("data-still") || matchMedia("(prefers-reduced-motion: reduce)").matches;
  },
};
const wait = (ms) => new Promise((done) => setTimeout(done, calm.matches ? 0 : ms));

// --- The hostel --------------------------------------------------------------
const hero = $("hero");
const hostel = $("hostel");
const rig = hostel.querySelector(".rig");
const say = $("game-say");
const marks = [...hero.querySelectorAll(".tally i")];
const spots = [...hostel.querySelectorAll(".spot")];
const START = say.textContent;
// Where the platform stops for each room, in the drawing's own units.
const STOPS = { fan: [163, 328], light: [479, 328], tap: [321, 494], wifi: [637, 494], door: [400, 700] };
let queue = Promise.resolve();
let mended = 0;
let round = 0;

function drive(x, y) {
  rig.style.setProperty("--gx", `${x}px`);
  rig.style.setProperty("--gy", `${y}px`);
  rig.style.setProperty("--gs", Math.max(0, (y - 146) / 100));
}

async function mend(spot, mine) {
  if (mine !== round) return;
  drive(...STOPS[spot.dataset.fix]);
  await wait(1100);
  rig.classList.add("work");
  await wait(800);
  rig.classList.remove("work");
  if (mine !== round) return;
  hostel.querySelector(`[data-room="${spot.dataset.fix}"]`).classList.remove("broken");
  marks[mended].classList.add("on");
  mended += 1;
  rig.classList.add("cheer");
  if (mended < spots.length) {
    say.textContent = `${spot.dataset.done} ${mended} of ${spots.length} fixed.`;
    await wait(450);
  } else {
    await wait(700);
    drive(455, 98);
    hero.classList.add("night");
    say.textContent = "All five fixed. Real repairs take a bit longer, but you’ll see every step.";
    $("again").hidden = false;
  }
  rig.classList.remove("cheer");
}

spots.forEach((spot) =>
  spot.addEventListener("click", () => {
    const next = spots.find((other) => !other.disabled && other !== spot);
    if (document.activeElement === spot && spot.matches(":focus-visible")) next?.focus();
    spot.disabled = true;
    const mine = round;
    queue = queue.then(() => mend(spot, mine));
  }),
);
$("again").addEventListener("click", () => {
  round += 1;
  mended = 0;
  hero.classList.remove("night");
  marks.forEach((mark) => mark.classList.remove("on"));
  spots.forEach((spot) => {
    spot.disabled = false;
    hostel.querySelector(`[data-room="${spot.dataset.fix}"]`).classList.add("broken");
  });
  say.textContent = START;
  $("again").hidden = true;
  spots[0].focus({ preventScroll: true });
});

// --- The queue: press "Me too" and it climbs ---------------------------------
const climb = $("climb");
climb.addEventListener("click", (event) => {
  const button = event.target.closest("button");
  if (!button) return;
  const item = button.closest("li");
  const before = new Map([...climb.children].map((li) => [li, li.getBoundingClientRect().top]));
  const count = item.querySelector("[data-n]");
  count.textContent = +count.textContent + 1;
  count.nextSibling.textContent = " students";
  item.dataset.score = +item.dataset.score + 2;
  item.querySelector("[data-s]").textContent = item.dataset.score;
  [...climb.children].sort((a, b) => b.dataset.score - a.dataset.score).forEach((li) => climb.append(li));
  button.focus({ preventScroll: true });
  if (calm.matches) return;
  const plus = document.createElement("span");
  plus.className = "plus";
  plus.textContent = "+2";
  plus.setAttribute("aria-hidden", "true");
  item.append(plus);
  plus.addEventListener("animationend", () => plus.remove());
  for (const [li, top] of before) {
    const moved = top - li.getBoundingClientRect().top;
    if (moved) li.animate([{ transform: `translateY(${moved}px)` }, { transform: "none" }], { duration: 520, easing: "cubic-bezier(0.3, 1.4, 0.5, 1)" });
  }
});

// --- The matcher -------------------------------------------------------------
const verdict = $("verdict");
let typing = 0;
$("match").querySelector(".picks").addEventListener("click", async (event) => {
  const pick = event.target.closest("button");
  if (!pick) return;
  const mine = ++typing;
  $("match").querySelectorAll(".picks button").forEach((b) => b.setAttribute("aria-pressed", b === pick));
  for (let i = 1; i <= pick.dataset.say.length; i++) {
    if (mine !== typing) return;
    $("typed").textContent = pick.dataset.say.slice(0, i);
    await wait(28);
  }
  await wait(160);
  if (mine !== typing) return;
  verdict.classList.toggle("no", !pick.dataset.same);
  verdict.firstElementChild.textContent = pick.dataset.same ? "Same problem" : "Different problem";
  verdict.lastElementChild.textContent = pick.dataset.why;
  verdict.classList.remove("go");
  void verdict.offsetWidth;
  verdict.classList.add("go");
});

// --- The van follows the page down the road ----------------------------------
const road = $("road");
const route = $("route");
const van = $("van");
const stops = [...road.querySelectorAll(".stops li")];
const length = route.getTotalLength();
let due = false;
function roll() {
  due = false;
  const box = road.getBoundingClientRect();
  const along = calm.matches ? 1 : Math.min(1, Math.max(0, (innerHeight * 0.85 - box.top) / (box.height * 0.5 + innerHeight * 0.35)));
  const at = route.getPointAtLength(length * along);
  const ahead = route.getPointAtLength(Math.min(length, length * along + 4));
  const back = route.getPointAtLength(Math.max(0, length * along - 4));
  const turn = (Math.atan2(ahead.y - back.y, ahead.x - back.x) * 180) / Math.PI;
  van.setAttribute("transform", `translate(${at.x} ${at.y - 6}) rotate(${turn}) scale(1.35)`);
  stops.forEach((stop, i) => stop.classList.toggle("here", along >= 0.08 + i * 0.28));
}
const ask = () => {
  if (!due) requestAnimationFrame(roll);
  due = true;
};
addEventListener("scroll", ask, { passive: true });
addEventListener("resize", ask);
roll();

// --- The score ---------------------------------------------------------------
const [d, s, w] = ["r-d", "r-s", "r-w"].map($);
$("sum").addEventListener("input", () => {
  const score = d.value * 10 + s.value * 2 + w.value * 2;
  $("o-d").value = d.value;
  $("o-s").value = s.value;
  $("o-w").value = w.value;
  $("g-n").textContent = score;
  $("g-f").textContent = `${d.value} × 10 + ${s.value} × 2 + ${w.value} × 2`;
  const share = Math.min(1, score / 120);
  $("gauge").style.setProperty("--gv", share * 100);
  $("gauge").style.setProperty("--ga", `${share * 180 - 90}deg`);
  $("gauge").classList.toggle("hot", d.value === "5");
  $("g-e").hidden = d.value !== "5";
});

// --- Who it is for -----------------------------------------------------------
const roles = [...$("roles").children];
const open = (role) =>
  roles.forEach((other) => {
    other.toggleAttribute("data-open", other === role);
    other.querySelector("button").setAttribute("aria-expanded", other === role);
  });
roles.forEach((role) => {
  role.addEventListener("click", () => open(role));
  role.addEventListener("pointerenter", (event) => event.pointerType === "mouse" && open(role));
});

// --- Headings stretch open as they arrive ------------------------------------
const seen = new IntersectionObserver(
  (entries) => entries.forEach((entry) => entry.isIntersecting && (entry.target.classList.add("in"), seen.unobserve(entry.target))),
  { rootMargin: "0px 0px -8% 0px" },
);
document.querySelectorAll("[data-reveal]").forEach((el) => seen.observe(el));
