function setupLogoPreview() {
    const form = document.querySelector(".o_medilab_logo_form");
    if (!form) {
        return;
    }
    const input = form.querySelector("input[type='file']");
    const upload = form.querySelector("button[type='submit']");
    const filename = form.querySelector(".o_medilab_logo_filename");
    let previewUrl;
    upload.hidden = !input.files.length;
    input.addEventListener("change", () => {
        const file = input.files[0];
        filename.textContent = file?.name || "";
        upload.hidden = !file;
        if (previewUrl) {
            URL.revokeObjectURL(previewUrl);
        }
        if (file && ["image/png", "image/jpeg"].includes(file.type)) {
            const frame = document.querySelector(".o_medilab_profile_logo");
            const preview = document.createElement("img");
            preview.alt = input.getAttribute("aria-label");
            previewUrl = URL.createObjectURL(file);
            preview.src = previewUrl;
            frame.replaceChildren(preview);
        }
    });
}

if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", setupLogoPreview, { once: true });
} else {
    setupLogoPreview();
}
