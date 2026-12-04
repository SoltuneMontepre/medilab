import { becomeVisitor, callAs, refAs } from "../../../support/odoo";
import { step } from "../../../support/steps";
import { ADMIN, BY_EMAIL, REISSUED } from "./setup";

// The report's number, status and verification token, as the administrator reads them.
const readReport = (xmlId) =>
  refAs(ADMIN, xmlId).then(({ id }) =>
    callAs(ADMIN, "medilab.test.report", "read", [[id], ["code", "status", "verification_token", "replaces_id"]]).its(0),
  );

describe("WF-06 Report verification", () => {
  it("TC-WF06-A7 opens an issued report's verification page from the address of its QR code, without signing in", () => {
    readReport(BY_EMAIL).then((report) => {
      expect(report.status, "sent to the customer").to.equal("delivered");
      step("A visitor scans the QR code of the issued report");
      becomeVisitor();
      cy.visit(`/verify/${report.verification_token}`);
      cy.contains("h1", "Verify a test report");
      cy.contains("The laboratory issued this report.");
      cy.contains("Sent to Customer").should("not.exist");
      cy.contains("td", report.code);
      step("The visitor opens the issued PDF");
      cy.contains("a", "View PDF")
        .should("have.attr", "href", `/verify/${report.verification_token}/pdf`)
        .invoke("attr", "href")
        .then((href) => cy.request(href))
        .then((response) => {
          expect(response.headers["content-type"]).to.equal("application/pdf");
          expect(response.body.slice(0, 4)).to.equal("%PDF");
        });
    });
  });

  it("TC-WF06-A7 warns on a replaced report's page and gives the replacement's number", () => {
    readReport(REISSUED).then((replacement) => {
      expect(replacement.status).to.be.oneOf(["issued", "delivered"]);
      callAs(ADMIN, "medilab.test.report", "read", [[replacement.replaces_id[0]], ["verification_token", "status"]])
        .its(0)
        .then((replaced) => {
          expect(replaced.status).to.equal("replaced");
          becomeVisitor();
          cy.visit(`/verify/${replaced.verification_token}`);
          cy.contains(".alert-warning", `This report was replaced by report ${replacement.code}`);
          cy.contains("a", "Download PDF");
        });
    });
  });

  it("TC-WF06-A7 shows that no report matches an unknown address", () => {
    becomeVisitor();
    cy.visit("/verify/not-a-report-token", { failOnStatusCode: false });
    cy.contains("No test report matches this address.");
    cy.contains("a", "View PDF").should("not.exist");
  });
});
