// Keep native keyboard events and focus styles independent of the foreground desktop window.
export function emulateFocusedPage(enabled) {
  return cy.then(() => {
    if (Cypress.browser.family === "chromium") {
      return Cypress.automation("remote:debugger:protocol", {
        command: "Emulation.setFocusEmulationEnabled",
        params: { enabled },
      });
    }
  });
}
