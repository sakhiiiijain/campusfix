// The front page: repair the hostel, then try the queue, the matcher and the score.
const $ = (id) => document.getElementById(id);
const calm = { get matches() { return !document.documentElement.hasAttribute("data-move"); } };
const clamp = (n, low = 0, high = 1) => Math.min(high, Math.max(low, n));
const when = (el, run, share = 0.4) => {
  const eye = new IntersectionObserver(([entry]) => entry.isIntersecting && (eye.disconnect(), run()), { rootMargin: `0px 0px -${share * 100}% 0px` });
  eye.observe(el);
};
// Is this section on screen and not covered by the next one?
const showing = (el) => {
  const slab = el.closest(".slab");
  const box = slab.getBoundingClientRect();
  const next = slab.nextElementSibling?.getBoundingClientRect().top ?? innerHeight * 2;
  return box.top < innerHeight * 0.6 && box.bottom > innerHeight * 0.3 && next > innerHeight * 0.4 && !document.hidden;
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
let alone = true; // nobody has touched the game yet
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
  sfx.wrench();
  await wait(800);
  rig.classList.remove("work");
  if (mine !== round) return;
  hostel.querySelector(`[data-room="${spot.dataset.fix}"]`).classList.remove("broken");
  marks[mended].classList.add("on");
  sfx.fixed(mended);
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
  spot.addEventListener("click", (event) => {
    if (event.isTrusted) alone = false;
    const next = spots.find((other) => !other.disabled && other !== spot);
    if (document.activeElement === spot && spot.matches(":focus-visible")) next?.focus();
    spot.disabled = true;
    const mine = round;
    queue = queue.then(() => mend(spot, mine));
  }),
);
$("again").addEventListener("click", () => {
  alone = false;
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
  if (event.isTrusted) climb.dataset.used = "1";
  const item = button.closest("li");
  const before = new Map([...climb.children].map((li) => [li, li.getBoundingClientRect().top]));
  const count = item.querySelector("[data-n]");
  count.textContent = +count.textContent + 1;
  count.nextSibling.textContent = " students";
  item.dataset.score = +item.dataset.score + 2;
  sfx.pop();
  item.querySelector("[data-s]").textContent = item.dataset.score;
  [...climb.children].sort((a, b) => b.dataset.score - a.dataset.score).forEach((li) => climb.append(li));
  if (event.isTrusted) button.focus({ preventScroll: true });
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
  if (event.isTrusted) $("match").dataset.used = "1";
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
  if (calm.matches) return;
  // Same problem: the two sentences bump and stick. Different: they bounce apart.
  const narrow = innerWidth < 640;
  const way = narrow ? "y" : "x";
  const [left, right] = $("match").querySelectorAll(".bubble");
  gsap.killTweensOf([left, right]);
  const near = pick.dataset.same ? 8 : 0;
  gsap.timeline()
    .to(left, { [way]: -26, rotation: -2, duration: 0.22, ease: "power2.out" })
    .to(right, { [way]: 26, rotation: 2, duration: 0.22, ease: "power2.out" }, "<")
    .to([left, right], { [way]: (n) => (n ? -near : near), rotation: (n) => (pick.dataset.same ? 0 : n ? 4 : -4), duration: 0.8, ease: "elastic.out(1, 0.45)" });
});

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

// --- Everything below only runs when things may move ---------------------------
const chars = (el) => {
  // Screen readers get the sentence once; the loose letters are decoration.
  const text = el.textContent.replace(/\s+/g, " ").trim();
  for (const node of [...el.childNodes]) {
    if (node.nodeType !== 3 && node.nodeName !== "SPAN") continue;
    const holder = document.createDocumentFragment();
    for (const part of node.textContent.split(/(\s+)/)) {
      if (!part) continue;
      if (/^\s+$/.test(part)) { holder.append(" "); continue; }
      const word = document.createElement("span");
      word.className = "wrd";
      for (const letter of part) {
        const ch = document.createElement("span");
        ch.className = "ch";
        ch.textContent = letter;
        word.append(ch);
      }
      holder.append(word);
    }
    node.replaceWith(holder);
  }
  const shown = document.createElement("span");
  shown.setAttribute("aria-hidden", "true");
  shown.append(...el.childNodes);
  const read = document.createElement("span");
  read.className = "sr-only";
  read.textContent = text;
  el.append(read, shown);
  return [...shown.querySelectorAll(".ch")];
};

// Letters hop when the pointer runs over them.
function hoppy(el) {
  el.addEventListener("pointerover", (event) => {
    const ch = event.target.closest(".ch");
    if (!ch || ch.dataset.up || gsap.isTweening(ch)) return;
    ch.dataset.up = "1";
    gsap.timeline({ onComplete: () => delete ch.dataset.up })
      .to(ch, { yPercent: -28, rotation: gsap.utils.random(-14, 14), duration: 0.16, ease: "power2.out" })
      .to(ch, { yPercent: 0, rotation: 0, duration: 0.75, ease: "bounce.out" });
  });
}

// The last scene: the same hostel with everything repaired, at night.
const spare = hostel.querySelector(".hostel-art").cloneNode(true);
function finale() {
  const box = $("finale");
  spare.querySelectorAll(".broken").forEach((room) => room.classList.remove("broken"));
  spare.removeAttribute("role");
  spare.removeAttribute("aria-label");
  box.classList.add("night");
  box.append(spare);
  $("finale-sky").classList.add("night");
  $("finale-sky").append(hero.querySelector(".fireworks").cloneNode(true));
  gsap.set(spare, { yPercent: 70 });
  when(box, () => { gsap.to(spare, { yPercent: 0, duration: 1.6, ease: "back.out(1.3)" }); sfx.win(); }, 0.1);
}

function enter() {
  const letters = chars(hero.querySelector("h1"));
  hoppy(hero.querySelector("h1"));
  // Put a wrapper round each piece of the drawing, so its own movement stays untouched.
  const art = hostel.querySelector(".hostel-art");
  const wrap = (el) => {
    const g = document.createElementNS("http://www.w3.org/2000/svg", "g");
    el.replaceWith(g);
    g.append(el);
    return g;
  };
  const all = [...art.children].filter((el) => el.tagName !== "defs");
  const walls = all.filter((el) => el.tagName === "rect" && +el.getAttribute("height") > 500);
  const at = all.findIndex((el) => el.tagName === "rect" && el.getAttribute("width") === "704");
  const rooms = all.filter((el) => el.matches(".room")).map(wrap);
  const flowers = all.filter((el) => /^translate\((241|399|557) /.test(el.getAttribute("transform") || "")).map(wrap);
  const flag = wrap(art.querySelector(".flag"));
  const parapet = [wrap(all[at]), ...[...all[at + 1].children].map(wrap)];
  const [tank, domeA, domeB] = all.slice(0, 3).map(wrap);
  const rig = wrap(art.querySelector(".rig"));
  const [bike, dog, tree] = all.slice(-3).map(wrap);
  const lines = all.filter((el) => el.tagName === "path" && /^M60/.test(el.getAttribute("d")));
  const step = all.find((el) => /^M310 700/.test(el.getAttribute("d") || ""));
  // Far enough to start above the top of the screen, in the drawing's own units.
  const box = art.getBoundingClientRect();
  const up = -Math.max(900, ((box.bottom + 80) * 800) / box.width);
  const drop = "bounce.out";
  hero.classList.add("ready");
  hostel.classList.add("ready");
  gsap.timeline({ defaults: { duration: 0.95, ease: drop } })
    .from(letters, { y: () => -innerHeight * 0.9, rotation: () => gsap.utils.random(-70, 70), duration: 1.15, stagger: { each: 0.028, from: "random" } }, 0)
    .from(walls, { scaleY: 0, transformOrigin: "50% 100%", duration: 0.8, ease: "back.out(1.6)" }, 0.1)
    .from(step, { scaleX: 0, transformOrigin: "50% 50%", duration: 0.5, ease: "back.out(2)" }, 0.35)
    .from(lines, { scaleX: 0, transformOrigin: "0% 50%", duration: 0.5, ease: "power3.out" }, 0.5)
    .from([...rooms.slice(8), ...rooms.slice(4, 8), ...rooms.slice(0, 4)], { y: up, stagger: 0.075 }, 0.45)
    .from(flowers, { scale: 0, transformOrigin: "50% 90%", stagger: 0.05, duration: 0.6, ease: "back.out(3)" }, 1.5)
    .from(parapet, { y: up, stagger: 0.03, duration: 0.8 }, 1.25)
    .from([domeA, tank, domeB], { y: up, stagger: 0.12 }, 1.65)
    .from(flag, { scaleY: 0, transformOrigin: "50% 100%", duration: 0.6, ease: "back.out(2.5)" }, 2.2)
    .from(tree, { scale: 0, transformOrigin: "50% 100%", duration: 1.1, ease: "elastic.out(1, 0.5)" }, 1.1)
    .from(bike, { x: 900, duration: 1.3, ease: "power3.out" }, 1.4)
    .from(dog, { x: -900, duration: 1.4, ease: "power2.out" }, 1.5)
    .from(rig, { y: -500, duration: 1.1 }, 2.1)
    .from(".sun", { y: 500, duration: 1.4, ease: "back.out(1.4)" }, 0.1)
    .from(".hero-copy > p, .hero-act > *, .hero-game", { y: 60, opacity: 0, stagger: 0.09, duration: 0.8, ease: "back.out(2)", clearProps: "all" }, 0.85)
    .from(".spot", { scale: 0, stagger: 0.09, duration: 0.5, ease: "back.out(3)", clearProps: "all" }, 2.6);

  // The dog and the cat do not mind being poked.
  const dogBody = art.querySelector(".wag").parentNode;
  const cat = [...art.querySelectorAll(".room")].find((room) => room.dataset.room === "cat");
  for (const [pet, cry] of [[dogBody, "bark"], [cat, "meow"]]) {
    if (!pet) continue;
    pet.classList.add("pet");
    pet.addEventListener("click", () => {
      sfx[cry]();
      const mover = pet.parentNode;
      if (!gsap.isTweening(mover)) gsap.timeline().to(mover, { y: -46, duration: 0.22, ease: "power2.out" }).to(mover, { y: 0, duration: 0.6, ease: "bounce.out" });
    });
  }

  // The repairs start by themselves until someone takes over.
  const next = () => {
    if (!alone || calm.matches) return say.setAttribute("role", "status");
    const spot = spots.find((one) => !one.disabled);
    if (!spot) return say.setAttribute("role", "status");
    if (showing(hero)) spot.click();
    setTimeout(next, 3600);
  };
  say.removeAttribute("role");
  setTimeout(next, 4600);

  // The scene leans towards the pointer.
  hero.addEventListener("pointermove", (event) => {
    if (event.pointerType !== "mouse") return;
    const x = event.clientX / innerWidth - 0.5;
    const y = event.clientY / innerHeight - 0.5;
    gsap.to(".clouds", { x: x * -70, y: y * -20, duration: 1.2, overwrite: "auto" });
    gsap.to(hostel, { x: x * 22, duration: 1.2, overwrite: "auto" });
  });
}

// --- The pile: real falling objects you can grab -------------------------------
function pileUp() {
  const { Engine, Bodies, Body, Composite, Constraint, Sleeping } = Matter;
  const pit = $("pit");
  const pile = $("pile");
  const SIZE = { tap: [120, 96], fan: [130, 130], bulb: [84, 116], router: [136, 96], chair: [96, 128], lock: [92, 112], socket: [104, 104], bucket: [108, 104], duck: [116, 100], roach: [120, 84], loo: [104, 124], spanner: [150, 56] };
  const ROUND = new Set(["fan", "bulb", "duck"]);
  const engine = Engine.create({ enableSleeping: true });
  engine.gravity.y = 1.25;
  const letters = chars($("pit-word"));
  let things = [];
  let edges = [];
  let grip = null;
  let running = false;
  let started = false;
  let width = 0;

  function ground() {
    Composite.remove(engine.world, edges);
    const box = pit.getBoundingClientRect();
    const [w, h] = [pit.offsetWidth, pit.offsetHeight];
    const zoom = box.width / w || 1;
    const still = { isStatic: true, friction: 0.7 };
    edges = [Bodies.rectangle(w / 2, h + 50, w * 3, 100, still), Bodies.rectangle(-50, h / 2 - 1500, 100, h + 4000, still), Bodies.rectangle(w + 50, h / 2 - 1500, 100, h + 4000, still)];
    // Things land on the letters themselves, tall ones and short ones.
    const pen = document.createElement("canvas").getContext("2d");
    const style = getComputedStyle($("pit-word"));
    pen.font = `${style.fontWeight} ${style.fontSize} ${style.fontFamily}`;
    for (const ch of letters) {
      const c = ch.getBoundingClientRect();
      const m = pen.measureText(ch.textContent);
      const left = (c.left - box.left) / zoom;
      const base = (c.top - box.top) / zoom + (c.height / zoom - m.fontBoundingBoxAscent - m.fontBoundingBoxDescent) / 2 + m.fontBoundingBoxAscent;
      edges.push(Bodies.rectangle(left + c.width / zoom / 2, base - m.actualBoundingBoxAscent / 2, c.width / zoom, m.actualBoundingBoxAscent, still));
    }
    Composite.add(engine.world, edges);
    width = w;
  }

  // Knocks, louder for harder hits. The duck squeaks.
  let quiet = 0;
  Matter.Events.on(engine, "collisionStart", ({ pairs }) => {
    if (performance.now() < quiet) return;
    for (const { bodyA, bodyB } of pairs) {
      const force = Math.hypot(bodyA.velocity.x - bodyB.velocity.x, bodyA.velocity.y - bodyB.velocity.y);
      if (force < 5) continue;
      quiet = performance.now() + 55;
      const duck = [bodyA.label, bodyB.label].includes("duck");
      return duck ? sfx.squeak() : sfx.knock(force);
    }
  });

  function fill() {
    ground();
    const small = width < 640;
    const scale = small ? 0.66 : clamp(width / 1300, 0.85, 1.35);
    [...pile.children].forEach((el, i) => {
      if (small && i > 13) return el.remove();
      const [w, h] = SIZE[el.dataset.t].map((n) => n * scale);
      el.style.width = `${w}px`;
      el.style.height = `${h}px`;
      const x = width * (0.1 + 0.8 * Math.random());
      const look = { restitution: 0.38, friction: 0.5, density: 0.0012, angle: Math.random() * 6 };
      const body = ROUND.has(el.dataset.t) ? Bodies.circle(x, 0, Math.min(w, h) * 0.47, look) : Bodies.rectangle(x, 0, w * 0.92, h * 0.92, { ...look, chamfer: { radius: 10 * scale } });
      body.label = el.dataset.t;
      Body.setPosition(body, { x, y: -150 - i * (small ? 120 : 105) });
      Body.setAngularVelocity(body, (Math.random() - 0.5) * 0.2);
      things.push({ el, body, w, h });
      Composite.add(engine.world, body);
    });
  }

  let before = 0;
  function frame(now) {
    if (!running) return;
    const gap = Math.min(34, now - before || 16);
    before = now;
    Engine.update(engine, gap / 2);
    Engine.update(engine, gap / 2);
    for (const { el, body, w, h } of things) {
      if (body.position.y > pit.offsetHeight + 300 || body.position.x < -300 || body.position.x > width + 300) Body.setPosition(body, { x: width / 2, y: -200 });
      el.style.transform = `translate(${body.position.x - w / 2}px, ${body.position.y - h / 2}px) rotate(${body.angle}rad)`;
      el.style.opacity = 1;
    }
    requestAnimationFrame(frame);
  }
  new IntersectionObserver(([entry]) => {
    const go = entry.isIntersecting && !pit.classList.contains("gone");
    if (go && !started) return;
    if (go && !running) { running = true; before = 0; requestAnimationFrame(frame); }
    running = go;
  }).observe(pit);
  when(pit, () => { started = true; fill(); running = true; requestAnimationFrame(frame); }, 0.45);

  const wake = (jump) => things.forEach(({ body }) => {
    Sleeping.set(body, false);
    Body.setVelocity(body, { x: (Math.random() - 0.5) * jump, y: -jump * (0.5 + Math.random() * 0.6) });
    Body.setAngularVelocity(body, (Math.random() - 0.5) * 0.5);
  });
  $("shake").addEventListener("click", () => {
    wake(24);
    gsap.fromTo(letters, { y: 0 }, { y: -34, duration: 0.14, yoyo: true, repeat: 1, stagger: 0.012, ease: "power2.out" });
  });

  const spot = (event) => {
    const box = pile.getBoundingClientRect();
    const zoom = box.width / width || 1;
    return { x: (event.clientX - box.left) / zoom, y: (event.clientY - box.top) / zoom };
  };
  let last = null;
  pile.addEventListener("pointerdown", (event) => {
    const thing = things.find(({ el }) => el.contains(event.target));
    if (!thing) return;
    event.preventDefault();
    const at = spot(event);
    Sleeping.set(thing.body, false);
    const dx = at.x - thing.body.position.x, dy = at.y - thing.body.position.y;
    grip = { thing, at, id: event.pointerId, moved: false, hold: Constraint.create({ pointA: at, bodyB: thing.body, pointB: { x: dx, y: dy }, length: 0, stiffness: 0.16, damping: 0.08 }) };
    Composite.add(engine.world, grip.hold);
    thing.el.classList.add("held");
    pile.setPointerCapture(event.pointerId);
  });
  pile.addEventListener("pointermove", (event) => {
    const at = spot(event);
    if (grip && grip.id === event.pointerId) {
      grip.moved ||= Math.hypot(at.x - grip.at.x, at.y - grip.at.y) > 6;
      grip.hold.pointA = at;
      Sleeping.set(grip.thing.body, false);
    } else if (event.pointerType === "mouse" && last) {
      // Brushing past things nudges them.
      const push = { x: clamp((at.x - last.x) * 0.22, -9, 9), y: clamp((at.y - last.y) * 0.22, -9, 9) };
      if (Math.hypot(push.x, push.y) > 1)
        for (const { body } of things)
          if (Math.hypot(body.position.x - at.x, body.position.y - at.y) < 75) {
            Sleeping.set(body, false);
            Body.setVelocity(body, { x: body.velocity.x * 0.5 + push.x, y: body.velocity.y * 0.5 + push.y });
          }
    }
    last = at;
  });
  const drop = (event) => {
    if (!grip || grip.id !== event.pointerId) return;
    Composite.remove(engine.world, grip.hold);
    const { body, el } = grip.thing;
    el.classList.remove("held");
    if (!grip.moved && event.type === "pointerup") { Body.setVelocity(body, { x: (Math.random() - 0.5) * 9, y: -19 }); Body.setAngularVelocity(body, 0.25); }
    const fast = Math.hypot(body.velocity.x, body.velocity.y);
    if (fast > 42) Body.setVelocity(body, { x: (body.velocity.x / fast) * 42, y: (body.velocity.y / fast) * 42 });
    grip = null;
  };
  pile.addEventListener("pointerup", drop);
  pile.addEventListener("pointercancel", drop);
  addEventListener("resize", () => {
    if (!started || pit.offsetWidth === width) return;
    ground();
    things.forEach(({ body }) => { Sleeping.set(body, false); Body.setPosition(body, { x: clamp(body.position.x, 60, width - 60), y: Math.min(body.position.y, pit.offsetHeight * 0.4) }); });
  });
}

// --- Scrolling: sheets slide over each other, the van drives, words run ---------
function scrolling() {
  const main = document.querySelector("main");
  const slabs = [...main.querySelectorAll(":scope > .slab")];
  const ride = $("ride");
  const inner = ride.querySelector(".ride-in");
  const van = $("van");
  const stops = [...ride.querySelectorAll(".stops li")];
  const moving = ride.querySelectorAll(".hills, .town, .stops");
  const lane = ride.querySelector(".lane");
  const people = [...document.querySelectorAll("#roles svg")];
  [people[0], people[2], people[1], people[0]].forEach((who, i) => {
    const copy = who.cloneNode(true);
    copy.setAttribute("class", "who");
    stops[i].append(copy);
  });
  const words = $("words");
  const lines = [...document.querySelectorAll(".line")].map((el, i) => ({ el, way: i % 2 ? 1 : -1, x: 0, part: 0 }));
  const wheels = [...van.querySelectorAll(".wheel")];
  let gap = 0;
  let cheered = false;
  let lastY = scrollY;
  let speed = 0;
  let shownX = 0;

  // The ride starts in the morning and ends at night.
  const sky = gsap.utils.interpolate(["#8edbe8", "#8edbe8", "#c9ecdf", "#ffe2a3", "#ffc27a", "#f7937b", "#a84a4c", "#123f50", "#0b2f3a"]);
  const [sun, stars, dusk] = [".ride-sun", ".night-stars", ".dusk"].map((name) => ride.querySelector(name));
  function sunset(part) {
    inner.style.backgroundColor = sky(part);
    sun.style.transform = `translate(${part * -45}vw, ${part * part * 90}svh)`;
    sun.style.backgroundColor = part > 0.45 ? "#f7817b" : "";
    stars.style.opacity = clamp((part - 0.74) * 5);
    dusk.style.opacity = clamp((part - 0.55) * 1.6, 0, 0.6);
    ride.classList.toggle("late", part > 0.68);
  }

  function measure() {
    const h = innerHeight;
    slabs.forEach((slab) => slab.style.setProperty("--stick", `${Math.min(0, h - slab.offsetHeight)}px`));
    gap = Math.max(innerWidth * 0.82, innerWidth < 700 ? innerWidth * 0.95 : 640);
    const first = innerWidth < 700 ? innerWidth * 0.1 : innerWidth * 0.34;
    stops.forEach((stop, i) => stop.style.setProperty("--at", `${first + gap * i + gap * 0.55}px`));
    inner.style.setProperty("--wide", `${innerWidth + gap * 1.9}px`);
    lines.forEach((line) => (line.part = line.el.firstElementChild.offsetWidth));
  }

  function frame() {
    if (calm.matches) return;
    const h = innerHeight;
    const y = scrollY;
    speed += (y - lastY - speed) * 0.2;
    lastY = y;
    // A shrunk sheet keeps its bottom edge, so work out the top it would have at full size.
    const tops = slabs.map((slab) => {
      const { bottom } = slab.getBoundingClientRect();
      return { bottom, top: bottom - slab.offsetHeight };
    });
    slabs.forEach((slab, i) => {
      const away = tops[i].top > h * 1.1;
      if (slab.away !== away) slab.classList.toggle("away", (slab.away = away));
      if (i === slabs.length - 1) return;
      const under = clamp(1 - tops[i + 1].top / h);
      if (slab.under === under) return;
      slab.under = under;
      slab.style.setProperty("--under", under.toFixed(4));
      slab.style.setProperty("--veil", under > 0 ? "block" : "none");
      slab.classList.toggle("gone", under >= 1);
    });
    // The ride
    const box = tops[slabs.indexOf(ride)];
    if (box.top < h && box.bottom > 0) {
      const part = clamp(-box.top / (ride.offsetHeight - h));
      const along = part * gap * 3.55;
      sunset(part);
      shownX += (along - shownX) * 0.14;
      const moved = along - shownX;
      for (const part of moving) part.style.setProperty("--go-x", `${shownX.toFixed(1)}px`);
      lane.style.setProperty("--lane", `${(-(shownX % 120)).toFixed(1)}px`);
      if (Math.abs(moved) > 3) van.style.setProperty("--face", moved < 0 ? -1 : 1);
      van.style.setProperty("--lean", `${clamp(moved * -0.02, -7, 7).toFixed(2)}deg`);
      wheels.forEach((wheel) => (wheel.style.rotate = `${shownX * 1.4}deg`));
      stops.forEach((stop, i) => stop.classList.toggle("here", parseFloat(stop.style.getPropertyValue("--at")) - shownX < innerWidth * 0.78));
      if (!cheered && along > gap * 3.3) { cheered = true; confetti(stops[3].getBoundingClientRect(), 90); sfx.win(); }
    }
    // The running words speed up with the scroll
    for (const line of lines) {
      if (!line.part) continue;
      line.x = (line.x + line.way * (1.1 + Math.abs(speed) * 0.35)) % line.part;
      if (words.away || words.under === 1) break;
      line.el.style.transform = `translateX(${line.x > 0 ? line.x - line.part : line.x}px) skewX(${clamp(speed * line.way * 0.12, -10, 10).toFixed(2)}deg)`;
    }
    $("hoist").classList.toggle("on", y > 200);
    $("hoist").style.setProperty("--down", clamp(y / (document.documentElement.scrollHeight - h)).toFixed(4));
    requestAnimationFrame(frame);
  }
  measure();
  addEventListener("resize", measure);
  addEventListener("load", measure);
  document.fonts.ready.then(measure);
  requestAnimationFrame(frame);

  // A covered sheet still counts as "in view" to the browser, so bring keyboard users to it.
  document.addEventListener("focusin", ({ target }) => {
    const slab = target.closest?.(".slab");
    if (!slab || !target.matches(":focus-visible")) return;
    const next = slab.nextElementSibling?.getBoundingClientRect().top ?? innerHeight;
    if (next > target.getBoundingClientRect().bottom) return;
    let top = main.offsetTop;
    for (const one of slabs) { if (one === slab) break; top += one.offsetHeight; }
    const inside = target.getBoundingClientRect().top - slab.getBoundingClientRect().top;
    scrollTo({ top: Math.max(0, top + Math.min(inside - innerHeight / 2, slab.offsetHeight - innerHeight)), behavior: "instant" });
  });
}

// --- Each section plays its own part when you reach it --------------------------
function scenes() {
  document.querySelectorAll(".big, .close h2").forEach((title) => {
    const letters = chars(title);
    hoppy(title);
    const far = title.closest(".close") ? -innerHeight : -260;
    gsap.set(letters, { y: far, opacity: 0, rotation: () => gsap.utils.random(-50, 50) });
    when(title, () => {
      gsap.to(letters, { y: 0, rotation: 0, duration: 1.05, ease: "bounce.out", stagger: 0.022 });
      gsap.to(letters, { opacity: 1, duration: 0.1, stagger: 0.022 });
    }, 0.12);
  });
  const slideIn = (list, from) => {
    const items = gsap.utils.toArray(list);
    gsap.set(items, from);
    when(items[0].parentElement, () => gsap.to(items, { x: 0, y: 0, rotation: 0, duration: 1.1, ease: "elastic.out(1, 0.7)", stagger: 0.11, clearProps: "transform" }), 0.15);
  };
  slideIn("#climb li", { x: () => innerWidth, rotation: 10 });
  gsap.set(".b-left", { x: () => -innerWidth }); gsap.set(".b-right", { x: () => innerWidth });
  when($("match"), () => gsap.to(".bubble", { x: 0, duration: 1.2, ease: "elastic.out(1, 0.6)" }), 0.2);
  slideIn("#roles .role", { y: 500 });

  // The queue votes for itself, lowest first, until someone joins in.
  when(climb, () => {
    let left = 9;
    const vote = () => {
      if (climb.dataset.used || left-- === 0) return;
      if (showing(climb)) {
        const item = left % 3 ? climb.lastElementChild : climb.children[1];
        item.classList.add("press");
        setTimeout(() => { item.classList.remove("press"); if (!climb.dataset.used) item.querySelector("button").click(); }, 170);
      } else left++;
      setTimeout(vote, 1150);
    };
    setTimeout(vote, 1700);
  }, 0.3);
  when($("match"), () => {
    const picks = [...$("match").querySelectorAll(".picks button")];
    let n = 0;
    verdict.removeAttribute("role");
    const turn = () => {
      if ($("match").dataset.used) return verdict.setAttribute("role", "status");
      if (showing(verdict)) picks[++n % picks.length].click();
      if (n < 7) setTimeout(turn, 3300);
    };
    setTimeout(turn, 1900);
  }, 0.3);
  // The sliders play once.
  const sum = $("sum");
  let mine = null;
  sum.addEventListener("pointerdown", () => mine?.kill());
  sum.addEventListener("keydown", () => mine?.kill());
  when(sum, () => {
    const hand = { d: 1, s: 1, w: 0 };
    const put = () => {
      $("r-d").value = Math.round(hand.d);
      $("r-s").value = Math.round(hand.s);
      $("r-w").value = Math.round(hand.w);
      sum.dispatchEvent(new Event("input"));
    };
    put();
    mine = gsap.timeline({ onUpdate: put }).to(hand, { d: 4, duration: 0.9, ease: "back.out(1.4)" }, 0.4).to(hand, { s: 24, duration: 1.2, ease: "power2.inOut" }, 1).to(hand, { w: 9, duration: 1, ease: "power2.inOut" }, 1.9).to(hand, { d: 3, s: 10, w: 4, duration: 1.2, ease: "back.inOut(1.5)" }, 3.4);
  }, 0.3);
}

// --- The door: wipe the desert off ----------------------------------------------
function dust() {
  const leaf = $("leaf");
  const [sand, air] = leaf.querySelectorAll("canvas");
  const pen = sand.getContext("2d");
  const sky = air.getContext("2d");
  const w = leaf.clientWidth, h = leaf.clientHeight, dense = Math.min(2, devicePixelRatio || 1);
  for (const c of [sand, air]) { c.width = w * dense; c.height = h * dense; c.getContext("2d").scale(dense, dense); }
  pen.fillStyle = "#e9b85f";
  pen.fillRect(0, 0, w, h);
  pen.lineWidth = 7;
  for (let y = -20; y < h + 40; y += 24) {
    pen.strokeStyle = "rgb(199 143 54 / 0.35)";
    pen.beginPath();
    for (let x = 0; x <= w; x += 8) pen.lineTo(x, y + Math.sin(x / 46 + y / 60) * 9 + Math.sin(x / 19) * 2);
    pen.stroke();
  }
  for (let i = 0; i < w * h * 0.05; i++) {
    pen.fillStyle = ["#d49a3f", "#f7d58d", "#c08430"][i % 3];
    pen.fillRect(Math.random() * w, Math.random() * h, 1.7, 1.7);
  }
  const seen = new Set();
  const grains = [];
  let last = null;
  let done = false;
  let falling = false;
  let touched = false;

  const fly = () => {
    sky.clearRect(0, 0, w, h);
    for (let i = grains.length - 1; i >= 0; i--) {
      const g = grains[i];
      g.vy += 0.42; g.x += g.vx; g.y += g.vy;
      if (g.y > h) { grains.splice(i, 1); continue; }
      sky.fillStyle = g.c;
      sky.fillRect(g.x, g.y, g.s, g.s);
    }
    falling = grains.length > 0;
    if (falling) requestAnimationFrame(fly);
  };
  const finish = () => {
    if (done) return;
    done = true;
    sand.classList.add("off");
    gsap.fromTo(".sticker", { scale: 1 }, { scale: 1.12, rotation: 6, duration: 0.25, yoyo: true, repeat: 1, delay: 0.5, ease: "power2.out" });
    setTimeout(() => showing(leaf) && confetti(leaf.getBoundingClientRect(), 40), 600);
  };
  const rub = (x, y) => {
    if (done) return;
    const from = last || { x, y };
    const steps = Math.ceil(Math.hypot(x - from.x, y - from.y) / 7) || 1;
    pen.globalCompositeOperation = "destination-out";
    for (let i = 1; i <= steps; i++) {
      const px = from.x + ((x - from.x) * i) / steps, py = from.y + ((y - from.y) * i) / steps;
      pen.beginPath();
      pen.arc(px + (Math.random() - 0.5) * 9, py + (Math.random() - 0.5) * 9, 25 + Math.random() * 10, 0, 7);
      pen.fill();
      for (let a = -1; a < 2; a++) for (let b = -1; b < 2; b++) seen.add(`${clamp(Math.floor(((px + a * 24) / w) * 12), 0, 11)},${clamp(Math.floor(((py + b * 24) / h) * 15), 0, 14)}`);
      if (grains.length < 320) for (let k = 0; k < 2; k++) grains.push({ x: px + (Math.random() - 0.5) * 44, y: py, vx: (Math.random() - 0.5) * 5, vy: -Math.random() * 4, s: 2 + Math.random() * 3, c: ["#e9b85f", "#c08430", "#f7d58d"][k] || "#d49a3f" });
    }
    last = { x, y };
    sfx.brush();
    if (!falling) { falling = true; requestAnimationFrame(fly); }
    if (seen.size > 12 * 15 * 0.66) finish();
  };
  sand.addEventListener("pointermove", (event) => {
    touched = true;
    const box = sand.getBoundingClientRect();
    rub(((event.clientX - box.left) / box.width) * w, ((event.clientY - box.top) / box.height) * h);
  });
  sand.addEventListener("pointerleave", () => (last = null));
  sand.addEventListener("pointerdown", () => (last = null));
  // A first sweep shows how it works. If nobody rubs, the sand slides off anyway.
  when(leaf, () => {
    const hand = { t: 0 };
    const sweep = (to, time) => gsap.to(hand, { t: to, duration: time, ease: "sine.inOut", onUpdate: () => !touched && rub(w * (0.5 + 0.36 * Math.sin(hand.t * 9)), h * (0.24 + hand.t * 0.6)) });
    sweep(0.5, 1.5).delay(0.5);
    setTimeout(() => !touched && sweep(1.1, 2.4).then(finish), 5200);
    setTimeout(finish, 16000);
  }, 0.35);
}

if (!calm.matches && window.gsap && window.Matter) {
  enter();
  scenes();
  scrolling();
  pileUp();
  dust();
  finale();
} else hero.classList.add("ready"), hostel.classList.add("ready");
