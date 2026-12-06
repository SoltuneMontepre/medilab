// The package page counts the chosen parameters and totals their prices, today's and from the next price change, as
// the customer ticks or changes the quantity, so the price is shown before the package goes into the cart.
import { showAmount } from "@sol_commerce/orders/money";

function refresh(page) {
    const chosen = [...page.querySelectorAll("input[name='parameter_ids']:checked")];
    const quantity = Math.max(1, Number.parseInt(page.querySelector(".o_medilab_package_quantity").value, 10) || 1);
    const total = chosen.reduce((sum, input) => sum + Number(input.dataset.price || 0), 0) * quantity;
    showAmount(page.querySelector(".o_medilab_package_total"), total);
    const nextTotal = page.querySelector(".o_medilab_package_next_total");
    if (nextTotal) {
        showAmount(nextTotal, chosen.reduce((sum, input) => sum + Number(input.dataset.nextPrice || 0), 0) * quantity);
    }
    page.querySelector(".o_medilab_package_count").textContent = chosen.length;
    for (const button of page.querySelectorAll("button[type='submit']")) {
        button.disabled = chosen.length === 0;
    }
}

function start() {
    const page = document.querySelector(".o_medilab_package_page");
    if (!page) {
        return;
    }
    page.addEventListener("change", () => refresh(page));
    page.addEventListener("input", () => refresh(page));
    refresh(page);
}

// The frontend bundle loads lazily, often after the page is ready.
if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", start);
} else {
    start();
}
