// The − and + buttons beside a quantity lower and raise it by one, never below its minimum, and tell the page the
// quantity changed so totals follow.
document.addEventListener("click", (event) => {
    const button = event.target.closest(".o_medilab_quantity button[data-step]");
    if (!button) {
        return;
    }
    const input = button.closest(".o_medilab_quantity").querySelector("input[name='quantity']");
    const minimum = Number.parseInt(input.min, 10) || 1;
    const current = Number.parseInt(input.value, 10) || minimum;
    input.value = Math.max(minimum, current + Number.parseInt(button.dataset.step, 10));
    input.dispatchEvent(new Event("input", { bubbles: true }));
});
