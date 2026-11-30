// The cart asks whether the customer wants the results by a date, shows the date picker one month at a time when they
// do, and tells them, as they pick a date, whether it is earlier than the standard return date and so a priority
// request, adding its surcharge to the total.
function formatPrice(amount) {
  const language = document.documentElement.lang || "vi-VN";
  return new Intl.NumberFormat(language, { style: "currency", currency: "VND" }).format(amount);
}

function showPriority(picker, priority) {
  picker.querySelector(".o_medilab_priority_notice")?.classList.toggle("d-none", !priority);
  document.querySelector(".o_medilab_priority_surcharge")?.classList.toggle("d-none", !priority);
  const total = document.querySelector(".o_medilab_cart_total");
  if (total) {
    const amount = Number(total.dataset.base || 0) + (priority ? Number(total.dataset.surcharge || 0) : 0);
    total.textContent = formatPrice(amount);
  }
}

document.addEventListener("change", (event) => {
  const picker = event.target.closest(".o_medilab_requested_date");
  if (!picker) {
    return;
  }
  const months = picker.querySelector(".o_medilab_date_months");
  const choosing = picker.querySelector(".o_medilab_date_pick");
  if (event.target === choosing) {
    // Choosing to pick a date clears "no particular date" until a day is picked.
    picker.querySelector("#requested_date_none").checked = false;
    months.hidden = false;
    return;
  }
  if (event.target.name !== "requested_date") {
    return;
  }
  if (!event.target.value) {
    choosing.checked = false;
    months.hidden = true;
    showPriority(picker, false);
    return;
  }
  // ISO dates compare in calendar order as text.
  showPriority(picker, Boolean(picker.dataset.standard) && event.target.value < picker.dataset.standard);
});

// The browser may restore the radios as they were when the customer comes back to the page, so the picker and the
// total follow the radios that are checked, not only the ones the server rendered.
function sync() {
  const picker = document.querySelector(".o_medilab_requested_date");
  if (!picker) {
    return;
  }
  const date = picker.querySelector("input[name='requested_date']:checked");
  const choosing = picker.querySelector(".o_medilab_date_pick");
  if (date?.value) {
    choosing.checked = true;
  }
  picker.querySelector(".o_medilab_date_months").hidden = !choosing.checked;
  showPriority(picker, Boolean(date?.value && picker.dataset.standard && date.value < picker.dataset.standard));
}

window.addEventListener("pageshow", sync);
if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", sync);
} else {
  sync();
}

document.addEventListener("click", (event) => {
  const button = event.target.closest(".o_medilab_requested_date .o_medilab_date_switch");
  if (!button) {
    return;
  }
  const month = button.closest(".o_medilab_date_month");
  const target = Number(button.dataset.step) < 0 ? month.previousElementSibling : month.nextElementSibling;
  if (target?.classList.contains("o_medilab_date_month")) {
    month.hidden = true;
    target.hidden = false;
  }
});
