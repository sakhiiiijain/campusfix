// The working phone on the front page. It plays by itself until someone taps it.
(() => {
  const phone = $("phone");
  const panes = [...phone.querySelectorAll("[data-pane]")];
  const dots = [...phone.querySelectorAll(".ph-dots b")];
  const steps = [...$("ph-steps").children];
  const note = $("ph-note");
  const back = $("ph-back");
  const finger = $("ph-finger");
  const use = $("prop").querySelector("use");
  let at = 0;
  let turn = 0; // goes up whenever the story restarts, so old timers give up
  let used = false;

  const NEWS = ["We have it. The plumber will too.", "Suresh has your report.", "Suresh is on the way with a toolbox.", "Fixed. Happy with it?"];

  function show(n, focus) {
    at = n;
    turn += 1;
    panes.forEach((pane, i) => (pane.hidden = i !== n));
    dots.forEach((dot, i) => dot.classList.toggle("on", i === n));
    back.hidden = n === 0 || n === 4;
    if (focus) {
      const title = panes[n].querySelector("h3");
      title.tabIndex = -1;
      title.focus({ preventScroll: true });
    }
    if (n === 4) follow(turn);
  }

  function prop(name) {
    use.setAttribute("href", `${use.dataset.sheet}#${name}`);
    if (calm.matches) return;
    gsap.fromTo("#prop", { y: -700, rotation: -140, scale: 1 }, { y: 0, rotation: -10, scale: 1, duration: 1.2, ease: "bounce.out" });
  }

  async function follow(mine) {
    $("ph-title").textContent = "Sent";
    $("ph-again").hidden = true;
    note.textContent = "";
    steps.forEach((step) => step.classList.remove("on"));
    for (let i = 0; i < 4; i++) {
      await new Promise((done) => setTimeout(done, i ? 1900 : 350));
      if (mine !== turn) return;
      steps[i].classList.add("on");
      $("ph-title").textContent = ["Sent", "Assigned", "On it", "Fixed!"][i];
      note.textContent = i === 0 ? "We have it. You’ll hear at every step." : NEWS[i];
      i === 3 ? sfx.win() : sfx.fixed(i);
      if (!calm.matches) gsap.fromTo(note, { y: -30, rotation: -4 }, { y: 0, rotation: 0, duration: 0.8, ease: "bounce.out" });
    }
    if (!calm.matches) {
      gsap.to("#prop", { rotation: 710, scale: 1.12, duration: 1.3, ease: "back.out(1.4)" });
      if (showing(phone)) confetti(phone.getBoundingClientRect(), 60);
    }
    $("ph-again").hidden = false;
  }

  function choose(button, focus) {
    if (button.dataset.place) $("ph-place").textContent = button.dataset.place;
    if (button.dataset.thing) { $("ph-what").textContent = button.dataset.label; prop(button.dataset.thing); }
    if (button.dataset.level) $("ph-level").textContent = button.lastChild.textContent;
    sfx.pop();
    show(at + 1, focus);
  }

  phone.addEventListener("click", (event) => {
    const button = event.target.closest("button");
    if (!button) return;
    const keys = event.detail === 0;
    if (button === back) return show(at - 1, keys);
    if (button.id === "ph-again") return show(0, keys);
    choose(button, keys);
  });
  const mine = () => {
    if (used) return;
    used = true;
    note.setAttribute("role", "status");
    if (window.gsap) { gsap.killTweensOf(finger); gsap.set(finger, { opacity: 0 }); }
  };
  phone.addEventListener("pointerdown", mine);
  phone.addEventListener("focusin", (event) => event.target.matches(":focus-visible") && mine());

  show(0);
  if (calm.matches || !window.gsap) return;

  // A finger shows the way: same story twice at most.
  gsap.set("#prop", { y: -900 });
  const press = (button) => new Promise((done) => {
    const box = phone.getBoundingClientRect();
    const b = button.getBoundingClientRect();
    const zoom = box.width / phone.offsetWidth || 1;
    const x = (b.left - box.left + b.width * 0.62) / zoom - 36;
    const y = (b.top - box.top + b.height * 0.55) / zoom - 36;
    gsap.timeline({ onComplete: done })
      .to(finger, { x, y, opacity: 1, duration: 0.75, ease: "power2.inOut" })
      .add(() => !used && button.classList.add("tap"))
      .to(finger, { scale: 0.7, duration: 0.14, yoyo: true, repeat: 1 })
      .add(() => { button.classList.remove("tap"); if (!used) choose(button); }, "-=0.1");
  });
  when(phone, async () => {
    gsap.set(finger, { x: 230, y: 480 });
    for (const [place, thing, level] of [[1, 1, 2], [0, 3, 1]]) {
      for (const n of [place, thing, level, 0]) {
        await wait(1150);
        while (!used && !showing(phone)) await wait(500);
        if (used) return;
        await press(panes[at].querySelectorAll("[data-next]")[n]);
      }
      gsap.to(finger, { opacity: 0, duration: 0.3 });
      await wait(11000);
      if (used) return;
      show(0);
    }
  }, 0.3);
})();
