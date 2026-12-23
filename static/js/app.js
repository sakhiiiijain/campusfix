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
