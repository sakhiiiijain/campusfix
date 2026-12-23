// Runs before the page is drawn. Decides whether things move: the visitor's choice first, then the device setting.
(() => {
  const root = document.documentElement;
  const quiet = matchMedia("(prefers-reduced-motion: reduce)");
  const read = () => { try { return localStorage.getItem("motion"); } catch { return null; } };
  const save = (value) => { try { localStorage.setItem("motion", value); } catch { /* private window */ } };
  const apply = () => root.toggleAttribute("data-move", read() ? read() === "on" : !quiet.matches);
  apply();
  quiet.addEventListener("change", apply);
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
