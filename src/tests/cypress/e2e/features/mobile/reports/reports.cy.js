import { callAs, signIn } from "../../../../support/odoo";
import { confirmSigningOnPhone, onPhone, signedInPhone } from "../../../../support/mobile";
import { LAB_HEAD, PARAMETERS, draftReport } from "../../../flows/wf-06-report-release/setup";

// Waits until the background preparation job has stored the report's current PDF candidate.
function waitUntilPrepared(reportId, attempts = 30) {
  return callAs(LAB_HEAD, "medilab.test.report", "read", [[reportId], ["has_candidate", "candidate_current"]]).then(([row]) => {
    if (row.has_candidate && row.candidate_current) return reportId;
    if (attempts <= 0) throw new Error(`Report ${reportId} did not get a prepared PDF in time.`);
    return cy.wait(500, { log: false }).then(() => waitUntilPrepared(reportId, attempts - 1));
  });
}

// A new draft test report whose single lead result is approved and whose PDF is prepared for review. Yields its id.
function preparedDraftReport() {
  return draftReport({ samples: [[PARAMETERS.lead]] }).then(({ report }) => waitUntilPrepared(report.id));
}

// The report's prepared PDF waiting for review.
function reviewedCandidate(reportId) {
  return callAs(
    LAB_HEAD,
    "medilab.test.report.candidate",
    "search_read",
    [
      [
        ["report_id", "=", reportId],
        ["status", "=", "review"],
      ],
    ],
    { fields: ["id"] },
  ).then(([candidate]) => candidate);
}

describe("Medilab Mobile test report signing on the web", () => {
  it("TC-LH02-M1 shows a test report the lab head signed on the phone, after reading its prepared PDF, as issued on the web", () => {
    preparedDraftReport().then((reportId) => {
      reviewedCandidate(reportId).then((candidate) => {
        signedInPhone(LAB_HEAD).then((key) => {
          const reviewed = { confirmed: true, candidate_id: candidate.id };
          onPhone(key, "GET", "/me").then(({ status, body: me }) => {
            expect(status).to.eq(200);
            expect(me.can.sign_reports).to.eq(true);
            expect(me.can.sign_change_requests).to.eq(true);
          });
          onPhone(key, "GET", `/test-reports/${reportId}`).then(({ status, body: draft }) => {
            expect(status).to.eq(200);
            expect(draft.actions).to.deep.eq({ sign: true, reject: true });
            expect(draft.results).to.have.length(1);
            expect(draft.candidate_id).to.eq(candidate.id);
          });
          onPhone(key, "GET", `/test-reports/${reportId}/pdf`).then(({ status, headers, body }) => {
            expect(status).to.eq(200);
            expect(headers["content-type"]).to.eq("application/pdf");
            expect(body).not.to.contain("Draft, not digitally signed");
          });
          onPhone(key, "POST", `/test-reports/${reportId}/sign`, reviewed).then(({ status, body }) => {
            expect(status).to.eq(428);
            expect(body.error.code).to.eq("confirmation_required");
          });
          confirmSigningOnPhone(key);
          onPhone(key, "POST", `/test-reports/${reportId}/sign`, reviewed).then(({ status, body: issued }) => {
            expect(status).to.eq(200);
            expect(issued.status).to.eq("issued");
            expect(issued.candidate_id).to.eq(null);
            expect(issued.actions).to.deep.eq({ sign: false, reject: false });

            signIn(LAB_HEAD);
            cy.visit(`/odoo/test-reports/${reportId}`);
            cy.get(".o_statusbar_status button[data-value=issued]").should("have.class", "o_arrow_button_current");
            cy.get(".o_field_widget[name=attachment_id]").should("contain", `${issued.code.replace("/", "-")}.pdf`);
            cy.get(".o_form_view .o_statusbar_buttons button[name=action_request_sign]:visible").should("not.exist");
          });
        });
      });
    });
  });
});
