document.addEventListener("invalid", ({ target }) => {
    if (target.matches(".o_medilab_local_required") && target.validity.valueMissing) {
        target.setCustomValidity(target.title);
    }
}, true);

document.addEventListener("input", ({ target }) => {
    if (target.matches(".o_medilab_local_required")) {
        target.setCustomValidity("");
    }
});
