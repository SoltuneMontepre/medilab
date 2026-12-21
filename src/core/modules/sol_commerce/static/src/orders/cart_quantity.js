// Optimistically updates cart line quantities, subtotals and the total on + / - clicks,
// then syncs with /cart/line and refreshes only the expected samples card in place.
import { showAmount } from "@sol_commerce/orders/money";

const pendingByLine = new Map();

function currentSurcharge(total) {
  const surchargeRow = document.querySelector(".o_medilab_priority_surcharge");
  if (!surchargeRow || surchargeRow.classList.contains("d-none")) {
    return 0;
  }
  return Number(total.dataset.surcharge || 0);
}

function updateTotals(total, baseDelta) {
  if (!total) {
    return;
  }
  const base = Number(total.dataset.base || 0) + baseDelta;
  total.dataset.base = String(base);
  showAmount(total, base + currentSurcharge(total));
}

function applyQuantity(item, qty) {
  const prevQty = Number(item.dataset.qty || 1);
  const unitPrice = Number(item.dataset.unitPrice || 0);
  item.dataset.qty = String(qty);

  const qtyText = item.querySelector(".o_medilab_cart_qty_value");
  if (qtyText) {
    qtyText.textContent = String(qty);
  }
  const minus = item.querySelector("button[data-delta='-1']");
  const plus = item.querySelector("button[data-delta='1']");
  if (minus) {
    minus.value = String(qty - 1);
    minus.disabled = qty <= 1;
  }
  if (plus) {
    plus.value = String(qty + 1);
  }
  const subtotal = item.querySelector(".o_medilab_cart_line_subtotal");
  if (subtotal) {
    showAmount(subtotal, unitPrice * qty);
  }
  const total = document.querySelector(".o_medilab_cart_total");
  updateTotals(total, (qty - prevQty) * unitPrice);
}

async function syncLine(form, qty, lineKey, item, prevQty) {
  const previous = pendingByLine.get(lineKey);
  if (previous) {
    previous.abort();
  }
  const controller = new AbortController();
  pendingByLine.set(lineKey, controller);

  const body = new FormData(form);
  body.set("quantity", String(qty));

  try {
    const response = await fetch(form.action, {
      method: "POST",
      body,
      credentials: "same-origin",
      signal: controller.signal,
    });
    if (!response.ok) {
      throw new Error(`HTTP ${response.status}`);
    }
    const html = await response.text();
    if (controller.signal.aborted) {
      return;
    }
    const doc = new DOMParser().parseFromString(html, "text/html");
    const nextSamples = doc.querySelector(".o_medilab_samples_to_hand_over");
    const currentSamples = document.querySelector(".o_medilab_samples_to_hand_over");
    if (nextSamples && currentSamples) {
      currentSamples.replaceWith(nextSamples);
    }
    const nextTotal = doc.querySelector(".o_medilab_cart_total");
    const currentTotal = document.querySelector(".o_medilab_cart_total");
    if (nextTotal && currentTotal) {
      currentTotal.dataset.base = nextTotal.dataset.base;
      currentTotal.dataset.surcharge = nextTotal.dataset.surcharge;
      showAmount(currentTotal, Number(currentTotal.dataset.base || 0) + currentSurcharge(currentTotal));
    }
  } catch (error) {
    if (error.name !== "AbortError") {
      applyQuantity(item, prevQty);
    }
  } finally {
    if (pendingByLine.get(lineKey) === controller) {
      pendingByLine.delete(lineKey);
    }
  }
}

document.addEventListener("click", (event) => {
  const button = event.target.closest(".o_medilab_cart_line_form button[data-delta]");
  if (!button || button.disabled) {
    return;
  }
  event.preventDefault();
  const form = button.closest("form");
  const item = button.closest("li[data-line-id]");
  if (!form || !item) {
    return;
  }
  const prevQty = Number(item.dataset.qty || 1);
  const delta = Number(button.dataset.delta || 0);
  const nextQty = Math.max(1, prevQty + delta);
  if (nextQty === prevQty) {
    return;
  }
  applyQuantity(item, nextQty);
  void syncLine(form, nextQty, item.dataset.lineId, item, prevQty);
});
