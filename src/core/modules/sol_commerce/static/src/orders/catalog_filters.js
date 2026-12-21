// Auto-submits filter forms when a portal filter select changes.
document.addEventListener("change", (event) => {
  const select = event.target.closest("select.o_medilab_catalog_filter");
  if (!select || !select.form) {
    return;
  }
  select.form.requestSubmit();
});
