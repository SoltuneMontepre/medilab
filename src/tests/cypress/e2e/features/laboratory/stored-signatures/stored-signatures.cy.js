import { enteredResult } from "../backup-signers/setup";

const ACTIONS = ".o_form_view .o_statusbar_buttons";
const SIGNING_CONFIRMATION = "medilab.signing.confirmation";

// A code the demo authenticator does not show now.
function wrongCode() {
  return cy.task("signingCode", null, { log: false }).then((code) => `${code.slice(0, 5)}${(Number(code[5]) + 5) % 10}`);
}

function openMySignature() {
  cy.visit("/odoo");
  cy.get("button.o_user_menu").click();
  cy.get('.dropdown-item[data-menu="medilab_my_signature"]').click();
  return cy.get(".modal .o_medilab_my_signature").should("be.visible");
}

describe("Stored signatures", () => {
  it("asks for a signing code once per session and refuses a wrong one", () => {
    enteredResult().as("first");
    enteredResult().as("second");
    cy.signInAs("tester");

    cy.get("@first").then((result) => cy.openRecord(result));
    cy.intercept("POST", "/web/dataset/call_button/**").as("signing");
    cy.get(`${ACTIONS} button[name=action_request_sign]:visible`).click();
    cy.wait("@signing").its("response.body.result.res_model").should("eq", SIGNING_CONFIRMATION);
    cy.get(".modal:visible").should("contain", "Confirm Your Signature");

    wrongCode().then((code) => {
      cy.get('.modal:visible [name="code"] input').type(code);
      cy.get('.modal:visible button[name="action_confirm"]').click();
    });
    cy.contains(".modal:visible .alert-danger", "The code is wrong or expired.").should("be.visible");
    cy.get("@first").then((result) => cy.readRecord(result, ["status"]).its("status").should("eq", "none"));

    cy.enterSigningCode();
    cy.get(`${ACTIONS} button[name=action_withdraw]:visible`).should("exist");

    cy.get("@second").then((result) => cy.openRecord(result));
    cy.intercept("POST", "/web/dataset/call_button/**").as("again");
    cy.get(`${ACTIONS} button[name=action_request_sign]:visible`).click();
    cy.wait("@again").its("response.body.result").should("eq", false);
    cy.get(".modal").should("not.exist");
    cy.get(`${ACTIONS} button[name=action_withdraw]:visible`).should("exist");
  });

  it("keeps an uploaded signature with a code on My Signature", () => {
    cy.signInAs("chemistry_tester");
    openMySignature().within(() => {
      cy.contains("Your signing authenticator is set up.").should("be.visible");
      cy.get('[name="current_signature"] img').should("be.visible");
      cy.get('[name="new_signature"] .o_signature').click();
    });
    cy.get(".modal:visible").last().within(() => {
      cy.contains("button, a", "Load").click();
      cy.get("input[type=file]").selectFile("cypress/fixtures/signature.png", { force: true });
      cy.contains("button", "Adopt & Sign").click();
    });
    cy.task("signingCode", null, { log: false }).then((code) => {
      cy.get('.modal .o_medilab_my_signature [name="code"] input').type(code);
    });
    cy.get('.modal button[name="action_save_signature"]').click();
    cy.contains(".modal .alert-success", "Your signature is kept.").should("be.visible");
    cy.get('.modal [name="current_signature"] img').should("be.visible");
  });
});
