import { openMenu, openRow, search } from "../../../support/form";
import { MENU } from "../../../support/menus";
import { step } from "../../../support/steps";
import { callAs, callRefused, portalPostAs, refAs } from "../../../support/odoo";
import { orderAt } from "../wf-01-order-to-test-request/setup";
import { shownDate } from "../wf-05-outsourced-testing/setup";
import { ADMIN, BY_EMAIL, BY_POST, DELIVERY_START, HEAD, LAB_HEAD, REISSUED, REPORT, STAFF, approveTests, assignToTester, claimPosting, deliveryStarter, draftReport, receiveRequest, reportHtml, reviewPdf, startDelivery, testingTasks } from "./setup";

const ACTIONS = ".o_form_view .o_statusbar_buttons";
const CANDIDATE = "medilab.test.report.candidate";
const MENUS = {
  testReports: "sol_laboratory.menu_test_report",
  reportsToSign: "sol_laboratory.menu_test_report_to_sign",
  reportsToDeliver: "sol_laboratory.menu_test_report_to_deliver",
};
const DEMO = {
  draft: "sol_demo.demo_test_report_draft",
  pending: "sol_demo.demo_test_report_pending",
  replaced: "sol_demo.demo_test_report_in_person",
};

// Changes a test makes outside its own records, undone after it whatever its result.
let restore = [];
// True while a test checks the server's answers itself, so the error Odoo's page raises for one is expected.
let serverErrorsChecked = false;
Cypress.on("uncaught:exception", (error) => !(serverErrorsChecked && /RPC_ERROR|Odoo Server Error/.test(`${error.name} ${error.message}`)));

// The record's fields as the administrator reads them.
const readAs = (record, fields) => callAs(ADMIN, record.model, "read", [[record.id], fields]).its(0);

// Today in the lab's timezone plus some days, as Odoo stores a date.
function inDays(days) {
  const today = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Ho_Chi_Minh" }).format(new Date());
  const day = new Date(`${today}T00:00:00Z`);
  day.setUTCDate(day.getUTCDate() + days);
  return day.toISOString().slice(0, 10);
}

// The administrator turns digital signing on or off in the Laboratory settings.
function setDigitalSigning(enabled) {
  return callAs(ADMIN, "res.config.settings", "create", [{ digital_signing_enabled: enabled }]).then((id) =>
    callAs(ADMIN, "res.config.settings", "execute", [[id]]),
  );
}

// Digital signing as the test needs it, set back afterwards.
function withDigitalSigning(enabled) {
  return callAs(ADMIN, "res.config.settings", "default_get", [["digital_signing_enabled"]]).then(({ digital_signing_enabled: original }) => {
    restore.push(() => setDigitalSigning(Boolean(original)));
    return setDigitalSigning(enabled);
  });
}

// A draft report of a completed test request whose prepared PDF waits for the lab head's review and is still current,
// preferably of Nước Uống Sạch, as `{ model, id, code, request }`. The demo draft report stays for its own tests. When
// none is left, MediLab prepares the PDF of a new draft report.
function signableDraft(domain = []) {
  return refAs(ADMIN, DEMO.draft).then((demo) =>
    refAs(ADMIN, "sol_demo.demo_customer_nuoc_sach").then((nuocSach) =>
      callAs(LAB_HEAD, REPORT, "search_read", [[["status", "=", "draft"], ["replaces_id", "=", false], ["id", "!=", demo.id], ...domain]], {
        fields: ["code", "approval_can_sign", "candidate_current", "customer_id", "request_id"],
        order: "id",
      }).then((rows) => {
        const ready = rows.filter((row) => row.approval_can_sign && row.candidate_current);
        const found = ready.find((row) => row.customer_id[0] === nuocSach.id) || ready[0];
        if (found) {
          return {
            model: REPORT,
            id: found.id,
            code: found.code,
            request: { model: "medilab.test.request", id: found.request_id[0], code: found.request_id[1] },
          };
        }
        return draftReport().then(({ report, request }) =>
          preparedNumber(report).then((number) =>
            readAs(request, ["code"]).then(({ code }) => ({ ...report, code: number, request: { ...request, code } })),
          ),
        );
      }),
    ),
  );
}

// The report's number once MediLab prepared its PDF for review; the prepared PDF must exist.
function preparedNumber(report) {
  return reviewPdf(report)
    .then(() => callAs(ADMIN, CANDIDATE, "search_read", [[["report_id", "=", report.id], ["status", "=", "review"]]], { fields: ["report_number"] }))
    .then((rows) => {
      expect(rows, "the PDF MediLab prepared for review").to.have.length(1);
      return rows[0].report_number;
    });
}

// The report's prepared PDF waiting for review.
const reviewCandidate = (report) =>
  callAs(ADMIN, CANDIDATE, "search_read", [[["report_id", "=", report.id], ["status", "=", "review"]]], {
    fields: ["report_number", "attachment_id"],
  }).its(0);

// The lab head signs the report through the API, after reviewing its prepared PDF.
function signedByLabHead(report) {
  return reviewCandidate(report).then((candidate) =>
    callAs(LAB_HEAD, REPORT, "action_sign", [[report.id]], { context: { medilab_reviewed_candidate_id: candidate.id } }),
  );
}

// The lab head opens the report from the reports to sign, reviews its PDF and signs it.
function signFromReportsToSign(report) {
  cy.signInAs("lab_head");
  openMenu(MENU.laboratory, MENU.results, MENUS.reportsToSign);
  openRow(report.code);
  cy.window().then((win) => cy.stub(win, "open").as("open"));
  cy.contains(`${ACTIONS} button:visible`, "Review PDF").click();
  cy.get("@open").should("have.been.called");
  cy.signRecord("action_request_sign", { confirm: true });
}

// The report numbers a list of the Laboratory menu shows, by its path.
function listedCodes(path) {
  cy.visit(`/odoo/${path}`);
  return cy
    .get(".o_list_view")
    .should("be.visible")
    .find(".o_data_row, .o_view_nocontent")
    .should("exist")
    .then(() => Cypress._.map(Cypress.$(".o_list_view .o_data_row"), (row) => Cypress.$(row).find("td").eq(1).text().trim()));
}

// The messages raised for the report by an event: `issued` tells the customer, `delivered` e-mails the PDF.
const reportMessages = (report, event) =>
  callAs(ADMIN, "mail.message", "search_read", [[["notification_key", "=", `test_report:${report.id}:${event}`]]], {
    fields: ["subject", "body", "notification_ids", "partner_ids"],
  });

// An issued report not delivered yet, of the delivery method, whose delivery is started; the lab head issues one of a
// signable draft when none is left.
function issuedUndelivered(method) {
  const domain = [
    ["status", "=", "issued"],
    ["delivered_at", "=", false],
    ["attachment_id", "!=", false],
    ["delivery_method", "=", method],
  ];
  const fields = ["code", "withheld_for_payment", "delivery_started_at", "posting_by_id"];
  return refAs(ADMIN, "sol_demo.demo_person_sample_delivery_staff").then((staff) =>
    callAs(ADMIN, REPORT, "search_read", [domain], { fields, order: "id" }).then((rows) => {
      // A posting task another staff member claimed is theirs to record.
      const found = rows.find((row) => !row.withheld_for_payment && [false, staff.id].includes(row.posting_by_id && row.posting_by_id[0]));
      if (found) {
        const report = { model: REPORT, id: found.id, code: found.code };
        if (!found.delivery_started_at) startDelivery(report, method);
        else claimPosting(report);
        return cy.wrap(report);
      }
      return issuedFromDraft(method);
    }),
  );
}

// A signable draft report the lab head issues with the delivery method, and whose delivery is started.
function issuedFromDraft(method) {
  return signableDraft().then((report) => {
    callAs(ADMIN, "medilab.test.request", "write", [[report.request.id], { delivery_method: method }]);
    signedByLabHead(report);
    return readAs(report, ["status"]).then(({ status }) => {
      expect(status, "the report is issued").to.equal("issued");
      startDelivery(report, method);
      return cy.wrap(report);
    });
  });
}

// A test request of an order whose results are all approved, with its draft report whose PDF waits for review.
function orderReport() {
  return orderAt("paid").then((order) =>
    callAs("demo.sales", "sale.order", "read", [[order.id], ["name", "test_request_id"]]).then(([read]) => {
      const request = { model: "medilab.test.request", id: read.test_request_id[0] };
      return receiveRequest(request.id)
        .then((tests) => approveTests(tests))
        .then(() => callAs(STAFF, "medilab.test.request", "read", [[request.id], ["code"]]))
        .then(([found]) =>
          callAs(LAB_HEAD, REPORT, "search", [[["request_id", "=", request.id]]]).then(([id]) => {
            const report = { model: REPORT, id };
            return preparedNumber(report).then((number) => ({
              report: { ...report, code: number },
              request: { ...request, code: found.code },
              order: { model: "sale.order", id: order.id, name: read.name },
            }));
          }),
        );
    }),
  );
}

// The checkboxes and choices of the customer's notification preferences form, as the portal page shows them.
function preferencesForm(body) {
  const form = new DOMParser().parseFromString(body, "text/html").querySelector("#notification-preferences");
  const values = {};
  form.querySelectorAll("input[type=checkbox]:checked:not([disabled])").forEach((input) => (values[input.name] = "on"));
  form.querySelectorAll("select").forEach((select) => (values[select.name] = select.value));
  return values;
}

describe("WF-06 manual test cases", () => {
  afterEach(() => {
    serverErrorsChecked = false;
    const pending = restore;
    restore = [];
    pending.reverse().forEach((undo) => undo());
  });

  it("MTC-WF06-009 keeps an approved report pending digital signing, unissued, undelivered and unnotified while Viettel Sign is unreachable", () => {
    withDigitalSigning(true);
    signableDraft().then((report) => {
      step("The lab head reviews and signs the report from the reports to sign");
      signFromReportsToSign(report);
      cy.contains(".o_notification", `${report.code} is approved, but Viettel Sign could not sign its PDF. It is retried automatically.`).should("be.visible");

      step("The report is pending digital signing, without a PDF or a digital signature, and the lab head's signature stands");
      cy.reload();
      cy.get(".o_form_view .alert-warning").should(
        "contain.text",
        "The report is approved, but Viettel Sign has not signed its PDF yet, so it is not issued: it cannot be delivered or downloaded",
      );
      cy.get(".o_field_widget[name=attachment_id]").should("not.exist");
      cy.get(".o_field_widget[name=digital_signature_id]").should("not.exist");
      cy.readRecord(report, ["status", "attachment_id", "digital_signature_id", "approval_can_withdraw"]).should((read) => {
        expect(read.status).to.equal("pending_signing");
        expect(read.attachment_id).to.equal(false);
        expect(read.digital_signature_id).to.equal(false);
        expect(read.approval_can_withdraw, "the lab head's signature stands").to.equal(true);
      });

      step("Retrying the digital signing is refused, and the report stays pending");
      cy.expectRefusal({
        read: () => cy.readRecord(report, ["status", "attachment_id", "write_date"]),
        action: () => cy.get(`${ACTIONS} button[name=action_retry_digital_signing]:visible`).click(),
        message: "Viettel Sign could not sign the PDF. It is retried automatically.",
      });
      cy.readRecord(report, ["status"]).its("status").should("eq", "pending_signing");
      listedCodes("reports-to-sign").should("not.include", report.code);

      step("Sample delivery staff do not find it in the reports to deliver");
      cy.signInAs("sample_delivery_staff");
      listedCodes("reports-to-deliver").should("not.include", report.code);

      step("The customer's portal does not list it, and no results released notice exists");
      cy.signInAs("customer");
      cy.visit("/my/test-reports");
      cy.get("main").should("not.contain", report.code);
      cy.visit("/my/notifications");
      cy.get("#notification-preferences").should("exist");
      cy.get("main").should("not.contain", report.code);
      reportMessages(report, "issued").should("be.empty");
      readAs(report.request, ["status"]).its("status").should("not.eq", "reported");
    });
  });

  it("MTC-WF06-013 issues a report still pending digital signing unsigned at its next retry once digital signing is off", () => {
    withDigitalSigning(true);
    signableDraft().then((report) =>
      reviewCandidate(report).then((candidate) => {
        signedByLabHead(report);
        readAs(report, ["status"]).its("status").should("eq", "pending_signing");
        setDigitalSigning(false);

        step("The lab head opens the pending report from the test reports and retries the digital signing");
        cy.signInAs("lab_head");
        openMenu(MENU.laboratory, MENU.results, MENUS.testReports);
        openRow(report.code);
        cy.get(`${ACTIONS} button[name=action_retry_digital_signing]:visible`).click();
        cy.get(`${ACTIONS} button[name=action_retry_digital_signing]`).should("not.exist");
        cy.reload();

        step("The report is issued with the stamped PDF, under its reserved number, without a digital signature");
        readAs({ model: CANDIDATE, id: candidate.id }, ["status", "stamped_attachment_id"]).then((updated) => {
          expect(updated.status).to.equal("issued");
          cy.readRecord(report, ["status", "code", "attachment_id", "digital_signature_id"]).then((read) => {
            expect(read.status).to.equal("issued");
            expect(read.code, "reserved number").to.equal(candidate.report_number);
            expect(read.attachment_id[1]).to.equal(`${candidate.report_number.replace("/", "-")}.pdf`);
            expect(read.digital_signature_id).to.equal(false);
            callAs(ADMIN, "ir.attachment", "read", [[read.attachment_id[0], updated.stamped_attachment_id[0]], ["checksum"]]).should(
              ([issued, stamped]) => expect(issued.checksum, "the stamped PDF").to.equal(stamped.checksum),
            );
          });
        });

        step("The request is reported and one results released notice is sent");
        readAs(report.request, ["status"]).its("status").should("eq", "reported");
        reportMessages(report, "issued").should("have.length", 1);
      }),
    );
  });

  it("MTC-WF06-014 lets the lab head prepare the PDF again or choose another template version, keeping the reserved number", function () {
    // Odoo shows a refused preparation in a dialog; the test checks the server's answer instead.
    serverErrorsChecked = true;
    signableDraft().then((report) =>
      readAs(report, ["template_version_id"]).then(({ template_version_id: current }) => {
        if (!current) this.skip();
        return reviewCandidate(report).then((first) =>
          // The report names the party the order recorded for it, with its own address.
          readAs(report.request, ["report_party_id"])
          .then(({ report_party_id: [partyId] }) =>
            callAs(ADMIN, "medilab.request.party", "read", [[partyId], ["address"]]).then(([{ address }]) => {
              restore.push(() => callAs(ADMIN, "medilab.request.party", "write", [[partyId], { address }]));
              step("A change of the report party's address puts the PDF out of date, and the lab head prepares it again");
              callAs(ADMIN, "medilab.request.party", "write", [[partyId], { address: `${address || ""} (đã đổi ${Date.now()})` }]);
              cy.signInAs("lab_head");
              cy.openRecord(report);
              cy.intercept("POST", `/web/dataset/call_*/${REPORT}/action_prepare_pdf`).as("prepared");
              cy.get(`${ACTIONS} button[name=action_prepare_pdf]:visible`).click();
              cy.wait("@prepared", { timeout: 180000 }).its("response.body.error.data.message").should("not.exist");
              callAs(ADMIN, CANDIDATE, "read", [[first.id], ["status", "invalidated_reason"]]).should(([read]) => {
                expect(read.status).to.equal("obsolete");
                expect(read.invalidated_reason).to.equal("The PDF was prepared again.");
              });
              reviewCandidate(report).its("report_number").should("eq", first.report_number);
              cy.get(".o_notebook .nav-link[name=candidates]").click();
              cy.get(".o_field_widget[name=candidate_ids] .o_data_row").should("contain", "Waiting for Review").and("contain", "Obsolete");

              step("Choosing the version the report already uses is refused");
              readAs(report, ["template_version_id"]).then(({ template_version_id: current }) => {
                expect(current, "the report's template version").to.be.an("array");
                cy.contains(`${ACTIONS} button:visible`, "Change Template").click();
                cy.get(".modal:visible .o_field_widget[name=template_version_id] input").clear().type(current[1].slice(0, 10));
                cy.contains(".o-autocomplete--dropdown-item a", current[1]).click();
                cy.expectRefusal({
                  read: () => cy.readRecord(report, ["template_version_id", "candidate_ids", "write_date"]),
                  action: () => cy.get(".modal:visible button[name=action_apply]").click(),
                  message: "The report already uses this template version.",
                });
                cy.get(".o_error_dialog .btn-close").click();
                cy.get(".modal:visible .modal-footer").contains("button", "Discard").click();

                step("Choosing another available version prepares a new PDF to review with the same number");
                reviewCandidate(report).then((second) => {
                  cy.contains(`${ACTIONS} button:visible`, "Change Template").click();
                  cy.get(".modal:visible .o_field_widget[name=template_version_id] input").clear();
                  cy.get(".o-autocomplete--dropdown-item a").not(`:contains("${current[1]}")`).first().click();
                  cy.get(".modal:visible button[name=action_apply]").click();
                  cy.get(".modal").should("not.exist");
                  callAs(ADMIN, CANDIDATE, "read", [[second.id], ["status", "invalidated_reason"]]).should(([read]) => {
                    expect(read.status).to.equal("obsolete");
                    expect(read.invalidated_reason).to.equal("Another template version was chosen.");
                  });
                  readAs(report, ["code", "template_version_id"]).then((read) => {
                    expect(read.code).to.equal(first.report_number);
                    expect(read.template_version_id[0], "the chosen version").not.to.equal(current[0]);
                    reviewCandidate(report).its("report_number").should("eq", first.report_number);
                    cy.reload();
                    cy.get(".o_notebook .nav-link[name=candidates]").click();
                    cy.contains(".o_field_widget[name=candidate_ids] .o_data_row", "Waiting for Review").should("contain", read.template_version_id[1]);
                  });
                });
              });
            }),
          ),
        );
      }),
    );
  });

  it("MTC-WF06-020 lets the lab head withdraw the signature while digital signing is pending, and locks an issued report", () => {
    withDigitalSigning(true);
    signableDraft().then((report) => {
      signedByLabHead(report);
      readAs(report, ["status"]).its("status").should("eq", "pending_signing");

      step("The lab head withdraws the signature of the pending report");
      cy.signInAs("lab_head");
      cy.openRecord(report);
      cy.get(`${ACTIONS} button[name=action_withdraw]:visible`).click();
      cy.get(`${ACTIONS} button[name=action_withdraw]`).should("not.exist");
      cy.reload();
      cy.readRecord(report, ["status"]).its("status").should("eq", "draft");
      cy.get(".o_form_view").should("be.visible").and("not.contain.text", "Viettel Sign has not signed its PDF yet");
      cy.get(`${ACTIONS} button[name=action_retry_digital_signing]`).should("not.exist");
      cy.visit("/odoo/reports-to-sign");
      search(report.code);
      cy.contains(".o_data_row", report.code).should("be.visible");
      callRefused(REPORT, "action_retry_digital_signing", [[report.id]]).should("be.a", "string");
      cy.readRecord(report, ["status", "attachment_id"]).should((read) => {
        expect(read.status).to.equal("draft");
        expect(read.attachment_id).to.equal(false);
      });

      step("The delivered English report offers no signing or preparation action and no editable field, only its download");
      refAs(ADMIN, BY_EMAIL).then((issued) => {
        cy.openRecord(issued);
        cy.readRecord(issued, ["status"]).its("status").should("eq", "delivered");
        for (const name of ["action_withdraw", "action_request_sign", "action_prepare_pdf", "action_print_draft"]) {
          cy.get(`${ACTIONS} button[name=${name}]`).should("not.exist");
        }
        cy.contains(`${ACTIONS} button`, /^Reject$/).should("not.exist");
        cy.get(`${ACTIONS} button[name=action_download]:visible`).should("exist");
        cy.get(".o_form_sheet input:visible:not([readonly]):not([disabled]), .o_form_sheet textarea:visible:not([readonly])").should("not.exist");
      });
    });
  });

  it("MTC-WF06-022 keeps an expired regulation on the sample and issues the report only after the lab head confirms it as the comparison basis", () => {
    refAs(ADMIN, "sol_demo.demo_regulation_qcvn_6_1").then((regulation) =>
      signableDraft([
        ["request_id.sample_ids.regulation_id", "=", regulation.id],
        ["basis_confirmed_by_id", "=", false],
      ]).then((report) =>
        readAs(regulation, ["valid_until", "code"]).then(({ valid_until: original, code }) => {
          readAs(report.request, ["sample_ids"]).then(({ sample_ids: [sampleId] }) => {
            const sample = { model: "medilab.sample", id: sampleId };
            readAs(sample, ["regulation_id"]).its("regulation_id.0").should("eq", regulation.id);
            restore.push(() => callAs(ADMIN, regulation.model, "write", [[regulation.id], { valid_until: original }]));
            callAs(ADMIN, regulation.model, "write", [[regulation.id], { valid_until: inDays(-1) }]);

            step("The lab head opens the sample, which keeps the regulation that is no longer in force");
            cy.signInAs("lab_head");
            cy.openRecord(sample);
            cy.get(".o_form_view .alert-warning").should(
              "contain.text",
              `${code} is no longer in force: its last valid day was ${shownDate(inDays(-1))}. The sample keeps it.`,
            );
            cy.readRecord(sample, ["regulation_id"]).its("regulation_id.0").should("eq", regulation.id);

            step("The report waits for the lab head to confirm the comparison basis, and cannot be signed before");
            const waiting = `${code} is no longer in force; the lab head confirms it as the comparison basis before signing.`;
            openMenu(MENU.laboratory, MENU.results, MENUS.reportsToSign);
            openRow(report.code);
            cy.get(".o_form_view .alert-warning").should("contain.text", waiting);
            cy.get(`${ACTIONS} button[name=action_request_sign]`).should("not.exist");
            callRefused(REPORT, "action_request_sign", [[report.id]]).should("eq", waiting);
            cy.readRecord(report, ["status", "attachment_id"]).should((read) => {
              expect(read.status, "not issued before the lab head confirms the comparison basis").to.be.oneOf(["draft", "signing"]);
              expect(read.attachment_id).to.equal(false);
            });

            step("The lab head confirms the comparison basis, then signs the report, which is issued");
            cy.contains(`${ACTIONS} button:visible`, "Confirm Comparison Basis").click();
            cy.get(".modal:visible .modal-footer .btn-primary").click();
            cy.get(`${ACTIONS} button[name=action_confirm_basis]`).should("not.exist");
            cy.get(".o_form_view").should("not.contain.text", waiting);
            cy.readRecord(report, ["basis_confirmed_by_id", "basis_confirmed_at"]).should((read) => {
              expect(read.basis_confirmed_by_id, "who confirmed the basis").to.be.an("array");
              expect(read.basis_confirmed_at, "when the basis was confirmed").to.be.a("string");
            });
            signFromReportsToSign(report);
            readAs(report, ["status"]).its("status").should("eq", "issued");
          });
        }),
      ),
    );
  });

  it("MTC-WF06-026 lists only issued, undelivered reports whose delivery is started until their delivery is recorded", () => {
    issuedUndelivered("post").then((byPost) =>
      issuedUndelivered("in_person").then((inPerson) => {
        step("Sample delivery staff open the reports to deliver");
        cy.signInAs("sample_delivery_staff");
        openMenu(MENU.laboratory, MENU.results, MENUS.reportsToDeliver);
        cy.get(".o_list_view thead").should(($head) => {
          for (const column of ["Report Number", "Test Request", "Customer", "Delivery Method", "Delivery Note", "Recipient", "Pickup Appointment", "Claimed By", "Issued At"]) {
            expect($head.text()).to.contain(column);
          }
        });
        for (const report of [byPost, inPerson]) {
          search(report.code);
          cy.contains(".o_data_row", report.code).find("button[name=action_open_delivery]").should("be.visible");
          cy.get(".o_searchview_facet .o_facet_remove").click();
        }

        step("The delivered, unstarted, pending, draft and replaced reports are not listed");
        listedCodes("reports-to-deliver").then((codes) => {
          refAs(ADMIN, BY_EMAIL).then((delivered) => readAs(delivered, ["code", "delivered_at"]).should(({ code, delivered_at }) => {
            expect(delivered_at, "the English report is delivered").to.be.a("string");
            expect(codes).not.to.include(code);
          }));
          for (const xmlId of [DEMO.pending, DEMO.draft, DEMO.replaced]) {
            refAs(ADMIN, xmlId).then((other) => readAs(other, ["code"]).then(({ code }) => expect(codes, xmlId).not.to.include(code)));
          }
          callAs(ADMIN, REPORT, "search_read", [[["code", "in", codes]]], { fields: ["code", "status", "delivered_at", "delivery_started_at"] }).should((rows) => {
            expect(rows, "every listed report").to.have.length(codes.length);
            for (const row of rows) {
              expect(row.status, row.code).to.equal("issued");
              expect(row.delivered_at, row.code).to.equal(false);
              expect(row.delivery_started_at, row.code).to.be.a("string");
            }
          });
        });
      }),
    );
  });

  it("MTC-WF06-028 offers the lab head no delivery of a report", () => {
    issuedUndelivered("post").then((report) => {
      step("The lab head's Results menu has no reports to deliver");
      cy.signInAs("lab_head");
      openMenu(MENU.laboratory, MENU.results);
      cy.get(`.o-dropdown--menu [data-menu-xmlid="${MENUS.reportsToSign}"]`).should("be.visible");
      cy.get(`[data-menu-xmlid="${MENUS.reportsToDeliver}"]`).should("not.exist");
      step("The issued By Post report offers neither Record Delivery nor Request a Change");
      cy.openRecord(report);
      cy.get(`${ACTIONS} button[name=action_open_delivery]`).should("not.exist");
      cy.contains(`${ACTIONS} button`, "Request a Change").should("not.exist");
      callRefused(REPORT, "action_open_delivery", [[report.id]]).should("be.a", "string");
      callRefused(REPORT, "action_record_delivery", [[report.id], "Trần Văn Bình"]).should("be.a", "string");
      readAs(report, ["delivered_at"]).its("delivered_at").should("eq", false);
    });
  });

  it("MTC-WF06-029 refuses an e-mail delivery to a recipient without an e-mail address", () => {
    const name = `Người nhận không có email ${Date.now()}`;
    signableDraft().then((report) =>
      readAs(report.request, ["customer_id"])
        .then(({ customer_id: [customerId] }) => callAs(ADMIN, "medilab.customer", "read", [[customerId], ["partner_id"]]))
        .then(([{ partner_id: [partnerId] }]) =>
          callAs(ADMIN, "res.partner", "create", [{ name, parent_id: partnerId, is_company: false, email: false }]).then((recipient) => {
            callAs(ADMIN, "medilab.test.request", "write", [[report.request.id], { delivery_method: "email", report_recipient_id: recipient }]);
            signedByLabHead(report);
            readAs(report, ["status", "recipient_id"]).should((read) => {
              expect(read.status, "issued").to.equal("issued");
              expect(read.recipient_id[0]).to.equal(recipient);
            });

            step("Sales start its e-mail delivery, which is refused");
            deliveryStarter(report).then((starter) => {
              cy.signInAs(starter.replace("demo.", ""));
              callAs(starter, DELIVERY_START, "create", [{ delivery_method: "email" }], { context: { default_report_id: report.id } }).then((wizard) =>
                callRefused(DELIVERY_START, "action_start", [[wizard]])
                  .should("include", name)
                  .and("match", /has no email address to send the report to\.$/),
              );
            });

            step("The report still waits for its delivery to start and no e-mail is queued");
            readAs(report, ["delivered_at", "delivery_started_at"]).should("deep.include", { delivered_at: false, delivery_started_at: false });
            reportMessages(report, "delivered").should("be.empty");
            callAs(ADMIN, "mail.mail", "search_count", [[["mail_message_id.notification_key", "=", `test_report:${report.id}:delivered`]]]).should("eq", 0);
          }),
        ),
    );
  });

  it("MTC-WF06-033 tells the customer once, on the channels chosen for Results released, when a report is issued", () => {
    refAs(ADMIN, "sol_demo.demo_res_partner_hoa").then((hoa) => {
      step("The customer chooses e-mail and the portal for Results released, sent to Phạm Thị Hoa");
      cy.signInAs("customer");
      cy.request("/my/notifications").then(({ body }) => {
        const original = preferencesForm(body);
        restore.push(() => portalPostAs("demo.customer", "/my/notifications", "/my/notifications", original));
      });
      cy.visit("/my");
      cy.get("a[href='/my/notifications']:visible").first().click();
      cy.get("#event-result\\.released").within(() => {
        cy.get("input[name='result.released:email']").check();
        cy.get("input[name='result.released:popup']").check();
        cy.get("select[name='contact:result.released']").select("Phạm Thị Hoa");
      });
      cy.get("#notification-preferences button[type=submit]").click();
      cy.get("#notifications-saved").should("have.text", "Your preferences are saved. They apply to future notifications.");

      orderReport().then(({ report, order }) => {
        step("The lab head reviews and signs the draft report");
        signFromReportsToSign(report);
        readAs(report, ["status"]).its("status").should("eq", "issued");

        step("The customer has one new notification, in English, which is no longer new once opened");
        cy.signInAs("customer");
        cy.visit("/my/notifications");
        cy.contains("#portal-notifications li", report.code).should("have.length", 1).and("contain", "New");
        cy.contains("#portal-notifications li", report.code).find("a").click();
        cy.get("#notification-subject").should("have.text", report.code);
        cy.get("#notification-body").should(
          "have.text",
          `The results of order ${order.name} are ready. Download report ${report.code} from your portal.`,
        );
        cy.visit("/my/notifications");
        cy.contains("#portal-notifications li", report.code).should("not.contain", "New");

        step("One e-mail of the notice is queued to Phạm Thị Hoa, and no second notice is sent");
        reportMessages(report, "issued").should((messages) => {
          expect(messages, "one notice").to.have.length(1);
        });
        // A notice on both channels is one notification, shown in the portal, that carries its e-mail.
        callAs(ADMIN, "mail.notification", "search_read", [[["mail_message_id.notification_key", "=", `test_report:${report.id}:issued`]]], {
          fields: ["res_partner_id", "mail_mail_id"],
        }).should((notifications) => {
          expect(notifications, "notifications of the notice").to.have.length(1);
          expect(notifications[0].res_partner_id[0], "its recipient").to.equal(hoa.id);
          expect(notifications[0].mail_mail_id, "its e-mail").to.be.an("array");
        });
        callAs(ADMIN, "mail.mail", "search_read", [[["mail_message_id.notification_key", "=", `test_report:${report.id}:issued`]]], {
          fields: ["email_to", "recipient_ids"],
        }).should((mails) => {
          expect(mails, "e-mails of the notice").to.have.length(1);
          expect(mails[0]).to.deep.include({ email_to: "pham.thi.hoa@nuocuongsach.example", recipient_ids: [hoa.id] });
        });
      });
    });
  });

  it("MTC-WF06-034 notifies a new customer by e-mail and in the portal without configuring anything", () => {
    step("A customer who never saved preferences opens the notification preferences");
    cy.signInAs("registered");
    cy.visit("/my");
    cy.get("a[href='/my/notifications']:visible").first().click();
    cy.get("#notification-preferences tbody tr").should("have.length.greaterThan", 0);
    cy.get("#event-result\\.released").within(() => {
      cy.get("input[name='result.released:email']").should("be.checked");
      cy.get("input[name='result.released:popup']").should("be.checked");
    });
    cy.get("#notification-preferences tbody tr").each(($row) => {
      cy.wrap($row).find("input[name$=':email']").should("be.checked");
      cy.wrap($row).find("input[name$=':popup']").should("be.checked");
    });
    step("Invoice sent, Payment receipt and Payment rejected are always sent");
    for (const event of ["invoice.sent", "payment.receipt", "payment.rejected"]) {
      cy.get(`#event-${event.replace(".", "\\.")}`).should("contain", "Always sent");
    }
  });

  it("MTC-WF06-039 writes the delivery e-mail and the release notice in each recipient's language", () => {
    refAs(ADMIN, BY_EMAIL).then((report) =>
      readAs(report, ["code", "language", "recipient_id", "request_id"]).then((read) => {
        step("The administrator opens the delivery e-mail to Phạm Thị Hoa");
        callAs(ADMIN, "res.partner", "read", [[read.recipient_id[0]], ["name", "lang"]]).its("0.lang").should("eq", "en_US");
        cy.signInAs("administrator");
        reportMessages(report, "delivered").then(([delivered]) => {
          expect(delivered, "delivery e-mail").to.exist;
          cy.visit(`/odoo/mail.message/${delivered.id}`);
          cy.get(".o_form_view").should("contain", `Test report ${read.code} is attached.`);
        });
        step("The release notice to Công ty TNHH Nước Uống Sạch is in Vietnamese");
        readAs({ model: "medilab.test.request", id: read.request_id[0] }, ["customer_id"])
          .then(({ customer_id: [customerId] }) => callAs(ADMIN, "medilab.customer", "read", [[customerId], ["partner_id"]]))
          .then(([{ partner_id: [partnerId] }]) => callAs(ADMIN, "res.partner", "read", [[partnerId], ["lang"]]))
          .its("0.lang")
          .should("eq", "vi_VN");
        reportMessages(report, "issued").then(([notice]) => {
          expect(notice, "release notice").to.exist;
          cy.visit(`/odoo/mail.message/${notice.id}`);
          cy.get(".o_form_view").should("contain", read.code).and("contain", "Đã có kết quả").and("not.contain", "are ready");
        });
      }),
    );
  });

  it("MTC-WF06-040 keeps other users' languages and the existing reports when a language is added", () => {
    const reports = [BY_EMAIL, BY_POST, REISSUED];
    const before = {};
    cy.signInAs("lab_head");
    for (const xmlId of reports) {
      refAs(ADMIN, xmlId).then((report) =>
        readAs(report, ["language"]).then(({ language }) => reportHtml(report).then((html) => (before[xmlId] = { language, html }))),
      );
    }
    callAs(ADMIN, "res.lang", "search_read", [[["code", "=", "fr_FR"]]], { fields: ["active"], context: { active_test: false } }).then(([french]) => {
      expect(french.active, "French is not active").to.equal(false);
      restore.push(() => callAs(ADMIN, "res.lang", "write", [[french.id], { active: false }]));
      step("The administrator adds French");
      callAs(ADMIN, "base.language.install", "create", [{ lang_ids: [[6, 0, [french.id]]] }]).then((wizard) =>
        cy.task("odooCall", { login: ADMIN, model: "base.language.install", method: "lang_install", args: [[wizard]], kwargs: {} }, { timeout: 600000 }),
      );
      callAs(ADMIN, "res.lang", "read", [[french.id], ["active"]]).its("0.active").should("eq", true);
    });
    step("demo.sales still reads Vietnamese screens");
    cy.signInAs("sales");
    cy.visit("/odoo/my-tasks");
    cy.get(".o_breadcrumb").should("contain", "Nhiệm vụ của tôi");
    step("demo.tester still reads English screens");
    cy.signInAs("tester");
    cy.visit("/odoo/my-tasks");
    cy.get(".o_breadcrumb").should("contain", "My Tasks");
    step("The existing reports keep their language and printed text");
    cy.signInAs("lab_head");
    for (const xmlId of reports) {
      refAs(ADMIN, xmlId).then((report) =>
        readAs(report, ["language"]).then(({ language }) => {
          expect(language, xmlId).to.equal(before[xmlId].language);
          reportHtml(report).should("eq", before[xmlId].html);
        }),
      );
    }
  });
});
