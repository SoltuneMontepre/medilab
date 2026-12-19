import { readRecord, recordRef, signIn } from "./odoo";
import { assertNoPriorRefusal, assertRefusalOutcome } from "./refusal";
import { quietly } from "./steps";

const ACTIONS = ".o_form_view .o_statusbar_buttons";
const SIGNING_CONFIRMATION = "medilab.signing.confirmation";
const REFUSAL_MESSAGES = ".o_error_dialog, .o_notification, .modal .alert";
const REFUSALS = new Set(["odoo.exceptions.UserError", "odoo.exceptions.ValidationError", "odoo.exceptions.AccessError"]);

function clickAction(name) {
  return cy.get(`${ACTIONS} button[name="${name}"]:visible`)
    .should("have.length", 1)
    .and("be.enabled")
    .click();
}

function confirmSigningDialog(beforeConfirm) {
  beforeConfirm?.();
  return cy.get('.modal:visible button[name="action_confirm"]').last().should("be.visible").then((button) => {
    if (button.closest(".modal").find('[name="code"] input:visible').length) {
      return cy.enterSigningCode();
    }
    cy.wrap(button).click();
    return cy.get('.modal:visible button[name="action_confirm"]').should("not.exist");
  });
}

// Shows as one line with the login; the role's check shows only when it fails.
Cypress.Commands.add("signInAs", (role) => {
  if (!/^[a-z][a-z0-9_]*$/.test(role)) expect(role, "demo role").to.match(/^[a-z][a-z0-9_]*$/);
  return quietly("signInAs", `demo.${role}`, () => signIn(`demo.${role}`));
});

Cypress.Commands.add("openRecord", (record) => {
  return recordRef(record).then((record) => {
    cy.visit(`/odoo/${record.model}/${record.id}`);
    cy.get(".o_form_view").should("be.visible");
    return cy.wrap(record, { log: false });
  });
});

Cypress.Commands.add("readRecord", readRecord);

// Enters the demo signing code in the open code dialog, which then signs.
Cypress.Commands.add("enterSigningCode", () => {
  const alias = `signingCode_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`;
  cy.intercept("POST", `/web/dataset/call_button/${SIGNING_CONFIRMATION}/action_confirm`).as(alias);
  cy.window({ log: false })
    .then((win) => cy.task("signingCode", { login: win.odoo?.__session_info__?.username || "" }, { log: false }))
    .then((code) => {
      cy.get(".modal:visible").last().within(() => {
        cy.get('[name="code"] input').clear().type(code);
        cy.get('button[name="action_confirm"]').click();
      });
    });
  cy.wait(`@${alias}`);
  return cy.get('.modal [name="code"]').should("not.exist");
});

// Signs and, when the session's signing window is closed, enters the code the server asks for. `confirm` accepts the
// dialog a button asks to confirm in first.
Cypress.Commands.add("signRecord", (action = "action_request_sign", { confirm = false, beforeConfirm } = {}) => {
  const alias = `signing_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`;
  cy.intercept("POST", `/web/dataset/call_button/*/${action}`).as(alias);
  clickAction(action);
  if (confirm) cy.get(".modal-footer .btn-primary").click();
  return cy.wait(`@${alias}`).then(({ response }) => {
    if (response.body?.result?.res_model !== SIGNING_CONFIRMATION) return undefined;
    return confirmSigningDialog(beforeConfirm);
  });
});
// Signs the open test report from the window its Review PDF opens, which shows the prepared PDF the signature binds.
Cypress.Commands.add("signReviewedReport", ({ beforeConfirm } = {}) => {
  const alias = `review_signing_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`;
  cy.intercept("POST", "/web/dataset/call_button/medilab.test.report.review/action_sign").as(alias);
  clickAction("action_open_candidate");
  cy.get(".modal:visible .modal-footer button[name=action_sign]").should("be.visible").click();
  return cy.wait(`@${alias}`).then(({ response }) => {
    if (response.body?.result?.res_model !== SIGNING_CONFIRMATION) return undefined;
    return confirmSigningDialog(beforeConfirm);
  });
});
Cypress.Commands.add("sendRecord", (action = "action_send") => clickAction(action));

// Sends the open order's quotation through its dialog.
Cypress.Commands.add("sendQuotation", (beforeSend) => {
  clickAction("action_send_quotation");
  cy.get(".modal:visible").should("be.visible");
  if (beforeSend) {
    beforeSend();
  }
  cy.get(".modal:visible button[name=action_send]").click();
});

Cypress.Commands.add("rejectRecord", (reason, {
  button = `${ACTIONS} button.btn-danger:visible`,
  reasonField = '[name="reason"] textarea',
  action = "action_reject",
} = {}) => {
  expect(reason, "rejection reason").to.be.a("string");
  expect(reason.trim(), "rejection reason").not.to.be.empty;
  cy.get(button).should("have.length", 1).and("be.enabled").click();
  cy.get(".modal:visible").last().within(() => {
    cy.get(reasonField).clear().type(reason, { parseSpecialCharSequences: false });
    cy.get(`button[name="${action}"]`).should("be.enabled").click();
  });
  // The dialog closes on the server's answer, which gets the time a response gets: rejecting a result recalculates
  // the plan of its department.
  return cy.get(".modal", { timeout: Cypress.config("responseTimeout") }).should("not.exist");
});

Cypress.Commands.add("expectRefusal", ({
  action,
  message,
  read,
  messageSelector = REFUSAL_MESSAGES,
}) => {
  expect(action, "refused action").to.be.a("function");
  expect(read, "record snapshot reader").to.be.a("function");
  expect(message, "refusal message").to.be.a("string").and.not.be.empty;
  // Odoo shows a refusal in a dialog and also rejects the page's request; only that rejection is expected.
  const expectedRejection = (error) => {
    const exceptionName = error.exceptionName ?? error.data?.name;
    // Odoo's web client sometimes raises only the generic RPC_ERROR; the exact refusal text and unchanged record
    // are checked below before this is treated as an expected business refusal.
    return !REFUSALS.has(exceptionName) && error.message !== "RPC_ERROR";
  };
  cy.on("uncaught:exception", expectedRejection);
  let snapshot;
  cy.then(read).then((before) => {
    expect(before, "record snapshot").not.to.be.oneOf([null, undefined]);
    snapshot = Cypress._.cloneDeep(before);
  });
  cy.get("body").then(($body) => assertNoPriorRefusal($body.find(messageSelector).filter(":visible").text(), message));
  cy.then(action);
  let displayedMessage;
  cy.contains(messageSelector, message)
    .should("be.visible")
    .then(($message) => {
      displayedMessage = $message.text();
    });
  cy.then(read).then((after) => assertRefusalOutcome({ displayedMessage, message, before: snapshot, after }));
  cy.then(() => cy.removeListener("uncaught:exception", expectedRejection));
});
