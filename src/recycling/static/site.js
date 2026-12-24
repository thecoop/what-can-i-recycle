// Decoration only: moves the spotlight on cards and tiles to the pointer. Pages work without it.
document.addEventListener("pointermove", (e) => {
  const el = e.target.closest && e.target.closest(".card, .tile");
  if (!el) return;
  const r = el.getBoundingClientRect();
  el.style.setProperty("--mx", e.clientX - r.left + "px");
  el.style.setProperty("--my", e.clientY - r.top + "px");
});
