import { call, callAs } from "../../../../support/odoo";
import { enteredResult } from "../backup-signers/setup";

const ACTIONS = ".o_form_view .o_statusbar_buttons";
const SIGNING_CONFIRMATION = "medilab.signing.confirmation";
const ADMIN = "demo.administrator";
const UNLINKED = "demo.unlinked";
const RESET_LOGIN = "demo.microbiology_tester";

// A code the demo authenticator does not show now.
function wrongCode() {
  return cy.task("wrongSigningCode", null, { log: false });
}

function openMySignature() {
  cy.visit("/odoo");
  cy.get("button.o_user_menu").click();
  cy.get('.dropdown-item[data-menu="medilab_my_signature"]').click();
  return cy.get(".modal .o_medilab_my_signature").should("be.visible");
}

function drawSignatureStroke() {
  cy.get("canvas.o_web_sign_signature")
    .should("be.visible")
    .then(($canvas) => {
      const rect = $canvas[0].getBoundingClientRect();
      const y = rect.top + rect.height / 2;
      cy.wrap($canvas)
        .trigger("pointerdown", { button: 0, buttons: 1, clientX: rect.left + 30, clientY: y, force: true })
        .trigger("pointermove", { button: 0, buttons: 1, clientX: rect.left + 120, clientY: y - 15, force: true })
        .trigger("pointermove", { button: 0, buttons: 1, clientX: rect.left + 210, clientY: y + 10, force: true })
        .trigger("pointerup", { button: 0, buttons: 0, clientX: rect.left + 210, clientY: y + 10, force: true });
    });
}

function restoreDemoAuthenticator() {
  let demoSecret;
  let restoreCode;
  let pageId;
  cy.task("demoSigningSecret", null, { log: false }).then((secret) => {
    demoSecret = secret;
  });
  cy.then(() => cy.task("signingCode", { secret: demoSecret, login: `${RESET_LOGIN}:restore` }, { log: false })).then(
    (code) => {
      restoreCode = code;
    },
  );
  cy.then(() => call("medilab.my.signature", "create", [{}])).then((id) => {
    pageId = id;
  });
  cy.then(() =>
    call("medilab.my.signature", "write", [
      [pageId],
      { authenticator_secret: demoSecret, authenticator_code: restoreCode },
    ]),
  );
  return cy.then(() => call("medilab.my.signature", "action_save_authenticator", [[pageId]]));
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
    cy.task("signingCode", { login: "demo.chemistry_tester" }, { log: false }).then((code) => {
      cy.get('.modal .o_medilab_my_signature [name="code"] input').type(code);
    });
    cy.get('.modal button[name="action_save_signature"]').click();
    cy.contains(".modal .alert-success", "Your signature is kept.").should("be.visible");
    cy.get('.modal [name="current_signature"] img').should("be.visible");
  });

  it("keeps a drawn signature with a code on My Signature", () => {
    cy.signInAs("microbiology_tester");
    openMySignature().within(() => {
      cy.get('[name="new_signature"] .o_signature').click();
    });
    cy.get(".modal:visible").last().within(() => {
      cy.get(".o_web_sign_draw_button").click();
      drawSignatureStroke();
      cy.contains("button", "Adopt & Sign").should("be.enabled").click();
    });
    cy.task("signingCode", { login: RESET_LOGIN }, { log: false }).then((code) => {
      cy.get('.modal .o_medilab_my_signature [name="code"] input').type(code);
    });
    cy.get('.modal button[name="action_save_signature"]').click();
    cy.contains(".modal .alert-success", "Your signature is kept.").should("be.visible");
    cy.get('.modal [name="current_signature"] img').should("be.visible");
  });

  it("hides My Signature from an unlinked user and asks for the sign-in password on authenticator setup", () => {
    callAs(ADMIN, "medilab.person", "search", [[["user_id.login", "=", UNLINKED]]], {
      context: { active_test: false },
    }).then((ids) => {
      if (ids.length) callAs(ADMIN, "medilab.person", "unlink", [ids]);
    });
    cy.signInAs("unlinked");
    cy.visit("/odoo");
    cy.get("button.o_user_menu").click();
    cy.get('.dropdown-item[data-menu="preferences"]').should("be.visible");
    cy.get('.dropdown-item[data-menu="medilab_my_signature"]').should("not.exist");

    callAs(ADMIN, "medilab.person", "search", [[["user_id.login", "=", RESET_LOGIN]]]).then(([personId]) =>
      callAs(ADMIN, "medilab.person", "action_reset_signing_authenticator", [[personId]]),
    );
    cy.signInAs("microbiology_tester");
    openMySignature().within(() => {
      cy.get('button[name="action_start_authenticator"]:visible').click();
    });
    let secret;
    let code;
    cy.get('.modal .o_medilab_my_signature [name="authenticator_secret"]')
      .invoke("text")
      .then((rawSecret) => {
        secret = rawSecret.trim();
      });
    cy.then(() => cy.task("signingCode", { secret, login: `${RESET_LOGIN}:new` }, { log: false })).then((nextCode) => {
      code = nextCode;
    });
    cy.then(() => {
      cy.get('.modal .o_medilab_my_signature [name="authenticator_code"] input').type(code);
      cy.get('.modal .o_medilab_my_signature [name="password"] input').type(`${secret}-wrong`);
      cy.get('.modal button[name="action_save_authenticator"]').click();
      cy.contains(".modal .alert-danger", "password").should("be.visible");
    });
    cy.env(["demoPassword"], { log: false }).then(({ demoPassword }) => {
      cy.get('.modal .o_medilab_my_signature [name="authenticator_code"] input').type(code);
      cy.get('.modal .o_medilab_my_signature [name="password"] input').type(demoPassword, { log: false });
      cy.get('.modal button[name="action_save_authenticator"]').click();
    });
    cy.contains(".modal .alert-success", "Your signing authenticator is set up.").should("be.visible");
    restoreDemoAuthenticator();
  });
});
