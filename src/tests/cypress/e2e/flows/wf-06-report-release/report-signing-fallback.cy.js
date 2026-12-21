import { step } from "../../../support/steps";
import { callAs, refAs } from "../../../support/odoo";
import { releaseFixtures } from "../wf-03-testing-scheduling/setup";
import { sentResult } from "../wf-04-result-approval/setup";
import { ADMIN, HEAD, LAB_HEAD, REPORT } from "./setup";

const ACTIONS = ".o_form_view .o_statusbar_buttons";
const CONFIRMATION = "medilab.signing.confirmation";
const PENDING = "sol_demo.demo_test_report_pending";

// The digital signing setting the run found, set back after each test.
let original;

// The administrator turns digital signing on or off in the Laboratory settings.
function setDigitalSigning(enabled) {
  return callAs(ADMIN, "res.config.settings", "create", [{ digital_signing_enabled: enabled }]).then((id) =>
    callAs(ADMIN, "res.config.settings", "execute", [[id]]),
  );
}

// Signs in as the role in a new browser session, whose signing window is closed.
function signInFresh(role) {
  cy.then(() => Cypress.session.clearAllSavedSessions());
  return cy.signInAs(role);
}

describe("WF-06 Lab Head signing when VNPT SmartCA fails", () => {
  beforeEach(() => {
    callAs(ADMIN, "res.config.settings", "default_get", [["digital_signing_enabled"]]).then(({ digital_signing_enabled: enabled }) => {
      original = Boolean(enabled);
      setDigitalSigning(true);
    });
  });

  afterEach(() => {
    releaseFixtures();
    setDigitalSigning(original);
  });

  it("TC-WF06-E1 lets only the lab head issue a report pending digital signing with their signing code", () => {
    refAs(ADMIN, PENDING).then((report) => {
      callAs(ADMIN, REPORT, "read", [[report.id], ["status", "code", "candidate_current"]]).then(([read]) => {
        expect(read.status, "the demo report waits for its digital signature").to.equal("pending_signing");
        expect(read.candidate_current, "its prepared PDF still stands").to.equal(true);
      });

      step("A head of department does not get the action");
      callAs(HEAD, REPORT, "read", [[report.id], ["can_issue_with_signing_code"]])
        .its("0.can_issue_with_signing_code")
        .should("eq", false);
      callAs(LAB_HEAD, REPORT, "read", [[report.id], ["can_issue_with_signing_code"]])
        .its("0.can_issue_with_signing_code")
        .should("eq", true);

      step("The lab head opens the pending report and issues it with their signing code");
      signInFresh("lab_head");
      cy.openRecord(report);
      cy.get(`${ACTIONS} button[name=action_retry_digital_signing]:visible`).should("exist");
      cy.signRecord("action_issue_with_signing_code");
      cy.get(`${ACTIONS} button[name=action_issue_with_signing_code]`).should("not.exist");

      step("The report is issued without a digital signature, and nothing waits for VNPT SmartCA");
      cy.readRecord(report, ["status", "attachment_id", "digital_signature_id", "digital_signing_pending"]).should((read) => {
        expect(read.status).to.equal("issued");
        expect(read.attachment_id).not.to.equal(false);
        expect(read.digital_signature_id).to.equal(false);
        expect(read.digital_signing_pending).to.equal(false);
      });
      callAs(ADMIN, "medilab.audit.entry", "search_read", [[["document_model", "=", REPORT], ["document_id", "=", report.id], ["action", "=", "integration"]]], {
        fields: ["note"],
      }).should((entries) => expect(entries.map((entry) => entry.note).join("\n")).to.contain("because VNPT SmartCA could not sign the PDF"));
    });
  });

  it("TC-WF06-E1 still asks a head of department for the signing code before approving a result", () => {
    sentResult().then(({ result }) => {
      signInFresh("head_of_chemistry");
      cy.openRecord(result);
      cy.intercept("POST", "/web/dataset/call_button/medilab.test.result/action_request_sign").as("sign");
      cy.get(`${ACTIONS} button[name=action_request_sign]:visible`).click();
      cy.wait("@sign").its("response.body.result.res_model").should("eq", CONFIRMATION);
      cy.get(".modal:visible [name=code] input").should("be.visible");
      cy.get(".modal:visible").should("not.contain.text", "VNPT SmartCA");
      cy.readRecord(result, ["status"]).its("status").should("not.eq", "approved");
      cy.enterSigningCode();
      cy.readRecord(result, ["status"]).its("status").should("eq", "approved");
    });
  });
});
