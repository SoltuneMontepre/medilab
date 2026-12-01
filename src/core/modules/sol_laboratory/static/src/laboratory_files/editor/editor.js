/* The editor configuration is data, never executable code. Upstream events may contain credentials: never log them. */
(() => {
    "use strict";
    const page = document.getElementById("laboratory-editor");
    if (!page?.dataset.editorConfig) return;
    const status = document.getElementById("editor-status");
    const retry = document.getElementById("editor-retry");
    const banner = page.querySelector("header");
    const messages = Object.fromEntries(
        [...document.querySelectorAll("[data-message]")].map((node) => [node.dataset.message, node.textContent]),
    );
    const SLIM_STATES = new Set(["editing", "sent", "saved"]);
    const SAVE_CHECK_MILLISECONDS = 5000;
    // Changes the person is still making, and changes MediLab has not confirmed it stored.
    let dirty = false;
    let unsaved = false;
    let savedAt = page.dataset.savedAt || "";
    let saveCheck;
    let timer;
    function show(state, canRetry = false) {
        status.textContent = messages[state];
        retry.hidden = !canRetry;
        // Once the document is open the editor fills the page and the banner stays for assistive technology; while
        // changes are edited, sent or saved it shrinks to its status line, which says whether MediLab stored them.
        banner.classList.toggle("quiet", state === "ready");
        banner.classList.toggle("slim", SLIM_STATES.has(state));
    }
    function failed() {
        clearTimeout(timer);
        show("failed", true);
    }
    function expired() {
        clearTimeout(timer);
        show("expired", true);
    }
    function showChanges() {
        if (dirty) return show("editing");
        show(unsaved ? "sent" : "saved");
    }
    // The editor reports no event when MediLab stores a save, so the page asks MediLab while changes are unconfirmed.
    async function checkSaved() {
        if (document.hidden) return;
        try {
            const response = await fetch(page.dataset.savedUrl, {
                cache: "no-store",
                credentials: "same-origin",
                headers: { Accept: "application/json" },
            });
            if (!response.ok) return;
            const latest = (await response.json()).saved_at || "";
            if (!latest || latest === savedAt) return;
            savedAt = latest;
            // Changes still being made are in no save yet.
            unsaved = dirty;
            if (!unsaved) clearInterval(saveCheck);
            showChanges();
        } catch {
            // Asked again at the next interval.
        }
    }
    window.onbeforeunload = (event) => {
        if (dirty || unsaved) {
            event.preventDefault();
            return "true";
        }
        return undefined;
    };
    const script = document.createElement("script");
    script.src = page.dataset.scriptUrl;
    script.referrerPolicy = "no-referrer";
    script.onerror = failed;
    script.onload = () => {
        try {
            if (!window.DocsAPI?.DocEditor) return failed();
            const config = JSON.parse(page.dataset.editorConfig);
            config.width = "100%";
            config.height = "100%";
            config.events = {
                onAppReady: () => show("connecting"),
                onDocumentReady: () => {
                    clearTimeout(timer);
                    show("ready");
                },
                onDocumentStateChange: (event) => {
                    dirty = event.data === true;
                    if (dirty && !unsaved) {
                        unsaved = true;
                        saveCheck = window.setInterval(checkSaved, SAVE_CHECK_MILLISECONDS);
                    }
                    showChanges();
                },
                onError: failed,
                onWarning: failed,
                onRequestRefreshFile: expired,
                onOutdatedVersion: expired,
            };
            new window.DocsAPI.DocEditor("onlyoffice-editor", config);
        } catch {
            failed();
        }
    };
    timer = window.setTimeout(() => show("timeout", true), 30000);
    document.head.append(script);
})();
