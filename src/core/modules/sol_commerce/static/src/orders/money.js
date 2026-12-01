// An amount the page changes as the customer edits keeps the money format the server rendered: only the number inside
// it changes, so the currency symbol and its place stay as on the rest of the page.
export function showAmount(element, amount) {
    const language = document.documentElement.lang || "vi-VN";
    // ponytail: the browser's digit grouping for the page language, which is Odoo's for English and Vietnamese, and no
    // decimals, as for VND; read the language's separators from the server if another currency or language needs it.
    element.querySelector(".oe_currency_value").textContent = new Intl.NumberFormat(language, {
        maximumFractionDigits: 0,
    }).format(amount);
}
