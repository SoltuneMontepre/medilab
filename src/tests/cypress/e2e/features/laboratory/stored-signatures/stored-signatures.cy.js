import { call, callAs } from "../../../../support/odoo";
import { enteredResult } from "../backup-signers/setup";

const ACTIONS = ".o_form_view .o_statusbar_buttons";
const SIGNING_CONFIRMATION = "medilab.signing.confirmation";
const ADMIN = "demo.administrator";
const UNLINKED = "demo.unlinked";
const RESET_LOGIN = "demo.microbiology_tester";
const MY_SIGNATURE = "medilab.my.signature";
const PERSON = "medilab.person";
const SUCCESS_ALERT = ".modal .alert-success";
let authenticatorReset = false;

// A code the demo authenticator does not show now.
function wrongCode() {
  return cy.task("wrongSigningCode", null, { log: false });
}

// Logs in as the demo tester through the login form, which then asks for their signing code.
function logInThroughTheForm() {
  cy.visit("/web/login");
  cy.get("input[name=login]").type("demo.tester");
  cy.env(["demoPassword"], { log: false }).then(({ demoPassword }) =>
    cy.get("input[name=password]").type(`${demoPassword}{enter}`, { log: false }),
  );
  cy.location("pathname").should("eq", "/web/login/signing");
  return cy.contains("h5", "Signing Code").should("be.visible");
}

function requestSign(alias) {
  cy.intercept("POST", "/web/dataset/call_button/**").as(alias);
  cy.get(`${ACTIONS} button[name=action_request_sign]:visible`).click();
  return cy.wait(`@${alias}`).its("response.body.result");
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
        .trigger("pointerdown", { button: 0, buttons: 1, pointerId: 1, clientX: rect.left + 30, clientY: y })
        .trigger("pointermove", { button: 0, buttons: 1, pointerId: 1, clientX: rect.left + 120, clientY: y - 15 })
        .trigger("pointermove", { button: 0, buttons: 1, pointerId: 1, clientX: rect.left + 210, clientY: y + 10 })
        .trigger("pointerup", { button: 0, buttons: 0, pointerId: 1, clientX: rect.left + 210, clientY: y + 10 });
    });
}

// Gives the reset tester back the demo authenticator, set up in their browser session, so later specs sign with it.
function restoreDemoAuthenticator() {
  cy.signInAs("microbiology_tester");
  cy.task("demoSigningSecret", null, { log: false }).then((secret) =>
    cy.task("signingCode", { secret, login: RESET_LOGIN }, { log: false }).then((code) =>
      cy.env(["demoPassword"], { log: false }).then(({ demoPassword }) =>
        call(MY_SIGNATURE, "create", [{}]).then((pageId) => {
          call(MY_SIGNATURE, "write", [[pageId], { authenticator_secret: secret, authenticator_code: code, password: demoPassword }]);
          call(MY_SIGNATURE, "action_save_authenticator", [[pageId]]);
          call(MY_SIGNATURE, "read", [[pageId], ["error", "has_signing_authenticator"]]).then(([page]) => {
            expect(page.error).to.equal(false);
            expect(page.has_signing_authenticator).to.equal(true);
          });
          call(MY_SIGNATURE, "action_close", [[pageId]]);
        }),
      ),
    ),
  );
}

describe("Stored signatures", () => {
  afterEach(() => {
    if (!authenticatorReset) return;
    authenticatorReset = false;
    restoreDemoAuthenticator();
  });

  it("asks for a signing code once per session and refuses a wrong one", () => {
    enteredResult().as("first");
    enteredResult().as("second");
    cy.signInAs("tester");

    cy.get("@first").then((result) => cy.openRecord(result));
    cy.intercept("POST", "/web/dataset/call_button/**").as("signing");
    cy.get(`${ACTIONS} button[name=action_request_sign]:visible`).click();
    cy.wait("@signing").its("response.body.result.res_model").should("eq", SIGNING_CONFIRMATION);
    cy.get(".modal:visible").should("contain", "Confirm Your Signature");
    cy.get(".modal:visible .o_field_invalid").should("not.exist");
    cy.get(".modal:visible .o_medilab_signing_code_label").should(($label) => {
      expect(getComputedStyle($label[0], "::after").content).to.contain("*");
    });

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

  it("asks for a signing code at login, refuses a wrong one and then signs without another", () => {
    enteredResult().as("result");
    logInThroughTheForm();

    wrongCode().then((code) => cy.get("input[name=code]").type(`${code}{enter}`));
    cy.contains(".alert-danger", "The code is wrong or expired.").should("be.visible");
    cy.task("signingCode", { login: "demo.tester" }, { log: false }).then((code) =>
      cy.get("input[name=code]").type(`${code}{enter}`),
    );
    cy.location("pathname").should("match", /^\/odoo/);

    cy.get("@result").then((result) => cy.openRecord(result));
    requestSign("signing").should("eq", false);
    cy.get(`${ACTIONS} button[name=action_withdraw]:visible`).should("exist");
  });

  it("lets a person skip the signing code at login and asks for it at the first signature", () => {
    enteredResult().as("result");
    logInThroughTheForm();

    cy.contains("button", "Skip").click();
    cy.location("pathname").should("match", /^\/odoo/);

    cy.get("@result").then((result) => cy.openRecord(result));
    requestSign("signing").its("res_model").should("eq", SIGNING_CONFIRMATION);
    cy.enterSigningCode();
    cy.get(`${ACTIONS} button[name=action_withdraw]:visible`).should("exist");
  });

  it("keeps an uploaded signature with a code on My Signature", () => {
    cy.signInAs("chemistry_tester");
    openMySignature().within(() => {
      cy.contains("Your signing authenticator is set up.").should("be.visible");
      cy.get('[name="current_signature"] img').should("be.visible");
      cy.get('[name="new_signature"] .o_signature').click();
    });
    cy.get(".modal:visible")
      .last()
      .within(() => {
        cy.contains("button, a", "Load").click();
        cy.get("input[type=file]").selectFile("cypress/fixtures/signature.png", { force: true });
        cy.contains("button", "Adopt & Sign").click();
      });
    cy.task("signingCode", { login: "demo.chemistry_tester" }, { log: false }).then((code) => {
      cy.get('.modal .o_medilab_my_signature [name="code"] input').type(code);
    });
    cy.get('.modal button[name="action_save_signature"]').click();
    cy.contains(SUCCESS_ALERT, "Your signature is kept.").should("be.visible");
    cy.get('.modal [name="current_signature"] img').should("be.visible");
  });

  it("keeps a drawn signature with a code on My Signature", () => {
    cy.signInAs("microbiology_tester");
    openMySignature().within(() => {
      cy.get('[name="new_signature"] .o_signature').click();
    });
    cy.get(".modal:visible")
      .last()
      .within(() => {
        cy.get(".o_web_sign_draw_button").click();
        drawSignatureStroke();
        cy.contains("button", "Adopt & Sign").should("be.enabled").click();
      });
    cy.task("signingCode", { login: RESET_LOGIN }, { log: false }).then((code) => {
      cy.get('.modal .o_medilab_my_signature [name="code"] input').type(code);
    });
    cy.get('.modal button[name="action_save_signature"]').click();
    cy.contains(SUCCESS_ALERT, "Your signature is kept.").should("be.visible");
    cy.get('.modal [name="current_signature"] img').should("be.visible");
  });

  it("hides My Signature from an unlinked user and asks for the sign-in password on authenticator setup", () => {
    callAs(ADMIN, PERSON, "search", [[["user_id.login", "=", UNLINKED]]], {
      context: { active_test: false },
    }).then((ids) => {
      if (ids.length) callAs(ADMIN, PERSON, "unlink", [ids]);
    });
    cy.signInAs("unlinked");
    cy.visit("/odoo");
    cy.get("button.o_user_menu").click();
    cy.get('.dropdown-item[data-menu="preferences"]').should("be.visible");
    cy.get('.dropdown-item[data-menu="medilab_my_signature"]').should("not.exist");

    callAs(ADMIN, PERSON, "search", [[["user_id.login", "=", RESET_LOGIN]]]).then(([personId]) => {
      authenticatorReset = true;
      return callAs(ADMIN, PERSON, "action_reset_signing_authenticator", [[personId]]);
    });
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
    cy.contains(SUCCESS_ALERT, "Your signing authenticator is set up.").should("be.visible");
  });
});
