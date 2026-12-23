// Runs before the page is drawn. Decides whether things move: the visitor's choice first, then the device setting.
(() => {
  const root = document.documentElement;
  const quiet = matchMedia("(prefers-reduced-motion: reduce)");
  const read = () => { try { return localStorage.getItem("motion"); } catch { return null; } };
  const save = (value) => { try { localStorage.setItem("motion", value); } catch { /* private window */ } };
  const apply = () => root.toggleAttribute("data-move", read() ? read() === "on" : !quiet.matches);
  apply();
  quiet.addEventListener("change", apply);
  // The sky on the dashboard follows the clock.
  const hour = new Date().getHours();
  root.dataset.sky = hour < 6 || hour >= 19 ? "night" : hour >= 17 ? "dusk" : "day";
  // Doors: they close on the way out of the front page and open on the next one.
  try {
    if (sessionStorage.getItem("door")) root.toggleAttribute("data-enter", true);
    sessionStorage.removeItem("door");
  } catch { /* private window */ }
  addEventListener("pageshow", (event) => event.persisted && (root.removeAttribute("data-leave"), root.removeAttribute("data-enter")));
  addEventListener("click", (event) => {
    const link = event.target.closest?.(".landing a[href^='/'], a.logo");
    if (!link || !root.hasAttribute("data-move") || event.defaultPrevented || event.button || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    try { sessionStorage.setItem("door", "1"); } catch { /* private window */ }
    root.toggleAttribute("data-leave", true);
    window.sfx?.door();
    setTimeout(() => (location.href = link.href), 430);
  });
  window.setMotion = (on) => {
    save(on ? "on" : "off");
    location.reload();
  };
  // Many laptops switch animation off to save battery. Say so instead of looking broken.
  addEventListener("DOMContentLoaded", () => {
    if (read() || !quiet.matches) return;
    const ask = document.createElement("div");
    ask.className = "motion-ask no-print";
    const text = document.createElement("p");
    text.textContent = "Your device has animations switched off, so this site is holding still.";
    const button = (label, className, on) => {
      const el = document.createElement("button");
      el.type = "button";
      el.className = className;
      el.textContent = label;
      el.addEventListener("click", on);
      return el;
    };
    ask.append(
      text,
      button("Play animations", "btn btn-sign", () => window.setMotion(true)),
      button("Keep it still", "ask-no", () => { save("off"); ask.remove(); }),
    );
    document.querySelector("header")?.before(ask);
  });
})();
