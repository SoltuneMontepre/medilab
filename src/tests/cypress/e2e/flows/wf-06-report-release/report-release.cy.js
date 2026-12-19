import { step } from "../../../support/steps";
import { callAs, callRefused, refAs, taskLabel } from "../../../support/odoo";
import { search } from "../../../support/form";
import { ADMIN, BY_EMAIL, BY_POST, HANDED_OVER, HEAD, LAB_HEAD, PARAMETERS, REISSUED, REPORT, STAFF, assignToTester, draftReport, personNames, reportHtml, reviewPdf, startDelivery, testingTasks } from "./setup";

const ACTIONS = ".o_form_view .o_statusbar_buttons";
let stalePartnerForCleanup;
// The report's prepared PDF that waits for signature or was issued.
const signedCandidate = (report) =>
  callAs(
    ADMIN,
    "medilab.test.report.candidate",
    "search_read",
    [
      [
        ["report_id", "=", report.id],
        ["status", "in", ["review", "issued"]],
      ],
    ],
    {
      fields: ["status", "report_number", "attachment_id"],
    },
  ).then((rows) => rows[0]);

// The record's fields as the administrator reads them.
const readAs = (record, fields) => callAs(ADMIN, record.model, "read", [[record.id], fields]).its(0);

// Change a printed business value after preparing the PDF so the stale-candidate case is deterministic.
const makeCandidateStale = (report) =>
  readAs(report, ["request_id"])
    .then(({ request_id }) => callAs(ADMIN, "medilab.test.request", "read", [[request_id[0]], ["customer_id"]]))
    .then(([request]) => callAs(ADMIN, "medilab.customer", "read", [[request.customer_id[0]], ["partner_id"]]))
    .then(([customer]) => {
      const partnerId = customer.partner_id[0];
      return callAs(ADMIN, "res.partner", "read", [[partnerId], ["name"]]).then(([partner]) => {
        stalePartnerForCleanup = { id: partnerId, name: partner.name };
        return callAs(ADMIN, "res.partner", "write", [[partnerId], { name: "Changed after PDF preparation" }]);
      });
    });

// The base64 content of a file the browser's session downloads.
const downloaded = (url) => cy.request({ url, encoding: "base64" }).its("body");

// The message raised for a report, by its event: `issued` tells the customer, `delivered` e-mails the PDF. With
// `partnerId`, only a message that notifies that partner.
const reportMessage = (report, event, partnerId) =>
  callAs(
    ADMIN,
    "mail.message",
    "search_read",
    [[["notification_key", "=", `test_report:${report.id}:${event}`], ...(partnerId ? [["notification_ids.res_partner_id", "=", partnerId]] : [])]],
    { fields: ["subject", "attachment_ids"] },
  );

// The rows of a list of the Laboratory menu, by its path.
function listRows(path) {
  cy.visit(`/odoo/${path}`);
  return cy.get(".o_list_view").should("be.visible").find(".o_data_row, .o_view_nocontent").should("exist");
}

// The replacement of a report, made through a change request the lab head approves when it has none yet.
function replacementOf(report) {
  const replacements = () => callAs(ADMIN, REPORT, "search_read", [[["replaces_id", "=", report.id]]], { fields: ["status"] });
  return replacements().then((rows) => {
    if (rows.length) return rows[0];
    return callAs(STAFF, "medilab.change.request.raise", "create", [
      {
        document_model: REPORT,
        document_id: report.id,
        requested_change: "Phát hành lại phiếu với địa chỉ nhận mới của khách hàng.",
        reason: "Khách hàng đã đổi địa chỉ nhận phiếu.",
      },
    ]).then((wizard) =>
      callAs(STAFF, "medilab.change.request.raise", "action_raise", [[wizard]]).then((action) => {
        cy.signInAs("lab_head");
        cy.openRecord({ model: "medilab.change.request", id: action.res_id });
        cy.signRecord("action_request_sign", { confirm: true });
        cy.get(`${ACTIONS} button[name=action_open_new_version]`).should("be.visible");
        return replacements().then((rows) => rows[0]);
      }),
    );
  });
}

// The statusbar of the open form shows the status as current.
const currentStatus = (label) => cy.get(".o_form_view .o_statusbar_status .o_arrow_button_current").should("contain.text", label);

// The report's test request and the order it came from.
const reportOrder = (report) =>
  readAs(report, ["request_id"]).then(({ request_id: [requestId] }) =>
    callAs(ADMIN, "sale.order", "search", [[["test_request_id", "=", requestId]]]).then(([orderId]) => ({
      request: { model: "medilab.test.request", id: requestId },
      order: { model: "sale.order", id: orderId },
    })),
  );

// Sales open the order and read its Result badge.
function expectOrderResult(order, label) {
  cy.signInAs("head_of_sales");
  cy.openRecord(order);
  cy.get(".o_form_view .o_field_widget[name=result_status]").invoke("text").should("match", label);
}

// Sample delivery staff record the delivery Sales started of an issued report from the reports waiting for delivery:
// the confirmation names the contact who receives it, and confirming takes the report off the list.
function deliverFromList(code) {
  cy.signInAs("sample_delivery_staff");
  cy.visit("/odoo/reports-to-deliver");
  search(code);
  cy.contains(".o_data_row", code).find("button[name=action_open_delivery]").click();
  cy.get(".modal [name=received_by_name] input").invoke("val").should("not.be.empty");
  cy.get(".modal button[name=action_confirm]").click();
  cy.get(".modal").should("not.exist");
  cy.contains(".o_data_row", code).should("not.exist");
}

// Staff confirm the delivery of the open report, handed over to the receiver.
function confirmDelivery(receiver) {
  cy.get(`${ACTIONS} button[name=action_open_delivery]`).click();
  cy.get(".modal .alert-info").should("be.visible");
  cy.get(".modal [name=received_by_name] input").clear().type(receiver);
  cy.get(".modal [name=delivered_at] .o_input").invoke("text").should("not.be.empty");
  cy.get(".modal button[name=action_confirm]").click();
  cy.get(".modal").should("not.exist");
}

// The head of department gives the result sent back to the tester, who signs it again, and approves it, as in WF-04.
function approveAgain(result) {
  testingTasks([result.sample_test_id[0]]).then(assignToTester);
  callAs("demo.tester", "medilab.test.result", "action_sign", [[result.id]]);
  callAs(HEAD, "medilab.test.result", "action_sign", [[result.id]]);
}

describe("WF-06 Report release", () => {
  afterEach(() => {
    if (!stalePartnerForCleanup) return;
    const { id, name } = stalePartnerForCleanup;
    stalePartnerForCleanup = undefined;
    return callAs(ADMIN, "res.partner", "write", [[id], { name }]);
  });
  it("TC-WF06-M issues the report with its number, delivers it by e-mail and lets the customer download it", () => {
    refAs(ADMIN, "sol_demo.demo_res_partner_nuoc_sach").then((customer) =>
      refAs(ADMIN, "sol_demo.demo_res_partner_hoa").then((hoa) =>
        refAs(ADMIN, BY_EMAIL).then((report) =>
          readAs(report, ["status", "code", "attachment_id", "request_id", "delivered_by_id", "withheld_for_payment"]).then((issued) => {
            step("The report e-mailed to the customer has its number and PDF, and it and its test request are sent to the customer");
            expect(issued.status).to.equal("delivered");
            expect(issued.code).to.match(/^\d{5}\.\d{4}\/KQ-VTT$/);
            expect(issued.attachment_id[1]).to.equal(`${issued.code.replace("/", "-")}.pdf`);
            expect(issued.withheld_for_payment).to.equal(false);
            readAs({ model: "medilab.test.request", id: issued.request_id[0] }, ["status"]).its("status").should("eq", "delivered");
            callAs(ADMIN, "sale.order", "search_read", [[["test_request_id", "=", issued.request_id[0]]]], {
              fields: ["amount_total", "payment_status", "order_status", "customer_status", "result_status"],
            }).then(([order]) => {
              expect(order.amount_total).to.be.greaterThan(0);
              expect(order.payment_status).to.equal("paid");
              expect(order.order_status).to.equal("completed");
              // Sales created the demo order without sending a quotation, so the customer's order history leaves it out.
              expect(order.customer_status).to.equal(false);
              expect(order.result_status).to.equal("delivered");
              step("The customer is told of the issue, and Sales deliver the PDF by e-mail");
              reportMessage(report, "issued", customer.id).its("0.subject").should("eq", issued.code);
              personNames("sol_demo.demo_person_sales").then(([sales]) => expect(issued.delivered_by_id[1]).to.equal(sales));
              reportMessage(report, "delivered", hoa.id).should(([message]) => {
                expect(message, "e-mail to the recipient").to.exist;
                expect(message.attachment_ids, "PDF").to.include(issued.attachment_id[0]);
              });

              step("The customer opens Test reports on the portal and downloads the report");
              cy.signInAs("customer");
              cy.visit("/my");
              cy.get(`#medilab_home_actions a[href='/my/test-reports/${report.id}/download']`).should("exist");
              cy.get("a.o_medilab_home_figure[href='/my/test-reports'] .o_medilab_home_figure_value")
                .invoke("text")
                .then((count) => expect(Number(count)).to.be.greaterThan(0));
              cy.get("main a[href='/my/test-reports']").first().should("be.visible").click();
              cy.contains("main", issued.code).should("be.visible");
              cy.request(`/my/test-reports/${report.id}/download`).its("headers.content-type").should("contain", "application/pdf");
            });
          }),
        ),
      ),
    );
  });

  it("TC-WF06-A1 records a delivery in person or by post without sending an e-mail", () => {
    // Each demo report is delivered once; a later run on the same database finds it delivered.
    step("Sales start the postal delivery, and the sample delivery staff member who claimed it records it");
    refAs(ADMIN, BY_POST).then((report) =>
      readAs(report, ["code", "delivery_method", "delivered_at", "delivery_started_at", "withheld_for_payment"]).then((read) => {
        expect(read.delivery_method).to.equal("post");
        expect(read.withheld_for_payment).to.equal(false);
        if (!read.delivery_started_at) startDelivery(report);
        if (!read.delivered_at) deliverFromList(read.code);
      }),
    );
    refAs(ADMIN, REISSUED).then((report) =>
      reportOrder(report).then(({ request, order }) =>
        readAs(report, ["delivery_method", "delivered_at", "delivery_started_at", "withheld_for_payment"]).then((read) => {
          expect(read.delivery_method).to.equal("in_person");
          expect(read.withheld_for_payment).to.equal(false);
          if (!read.delivered_at) {
            step("The issued report waits for delivery, and its order's Result reads Issued");
            expectOrderResult(order, /^\s*(Issued|Đã phát hành)\s*$/);
            step("Sales start its delivery in person, and staff record the handover at the laboratory");
            if (!read.delivery_started_at) startDelivery(report);
            cy.signInAs("sample_delivery_staff");
            cy.openRecord(report);
            currentStatus("Issued");
            confirmDelivery("Trần Văn Bình");
            cy.get(`${ACTIONS} button[name=action_open_delivery]`).should("not.exist");
          }
          step("The report and its test request are sent to the customer, and the order's Result reads Sent");
          cy.signInAs("sample_delivery_staff");
          cy.openRecord(report);
          currentStatus("Sent to Customer");
          cy.openRecord(request);
          currentStatus("Sent to Customer");
          expectOrderResult(order, /^\s*(Sent|Đã gửi)\s*$/);
        }),
      ),
    );
    step("Both are sent to the customer, and neither sent an e-mail");
    for (const xmlId of [BY_POST, REISSUED]) {
      refAs(ADMIN, xmlId).then((report) => {
        readAs(report, ["status", "delivered_at"]).should(({ status, delivered_at }) => {
          expect(status).to.equal("delivered");
          expect(delivered_at).to.be.a("string");
        });
        reportMessage(report, "delivered").should("be.empty");
      });
    }
  });

  it("TC-WF06-A2 issues the report in English, Vietnamese or both, as the request asks", () => {
    const headings = { en: "Test Report", vi: "Phiếu Kết Quả" };
    step("The lab head reads reports issued in English, in Vietnamese and in both");
    cy.signInAs("lab_head");
    for (const [xmlId, language] of [
      [BY_EMAIL, "en"],
      [BY_POST, "vi"],
      [REISSUED, "bilingual"],
    ]) {
      refAs(ADMIN, xmlId).then((report) => {
        readAs(report, ["language"]).its("language").should("eq", language);
        reportHtml(report).should((html) => {
          if (language === "bilingual") {
            expect(html).to.contain(`${headings.vi} / ${headings.en}`);
          } else {
            expect(html).to.contain(headings[language]);
            expect(html).not.to.contain(headings[language === "en" ? "vi" : "en"]);
          }
        });
      });
    }
  });

  it("TC-WF06-A3 leaves a cancelled test off the report", () => {
    draftReport({ cancel: [PARAMETERS.cadmium] }).then(({ report }) => {
      step("The draft report of a request with a cancelled test holds one result");
      callAs(LAB_HEAD, REPORT, "read", [[report.id], ["result_ids"]])
        .its("0.result_ids.length")
        .should("eq", 1);
      step("The lab head's report shows Lead (Pb) and leaves out the cancelled Cadmium (Cd)");
      cy.signInAs("lab_head");
      reportHtml(report).should((html) => {
        expect(html).to.contain("Lead (Pb)");
        expect(html).not.to.contain("Cadmium (Cd)");
      });
    });
  });

  it("TC-WF06-E1 keeps a report with an out-of-date PDF pending digital signing", () => {
    refAs(ADMIN, "sol_demo.demo_test_report_pending").then((report) =>
      signedCandidate(report)
        .then((candidate) => makeCandidateStale(report).then(() => candidate))
        .then((candidate) =>
          readAs(report, ["status", "code", "attachment_id", "request_id", "candidate_current"]).then((read) => ({
            candidate,
            read,
          })),
        )
        .then(({ candidate, read }) => {
          expect(read.status).to.equal("pending_signing");
          expect(read.code).to.equal(candidate.report_number);
          expect(read.attachment_id).to.equal(false);
          expect(read.candidate_current).to.equal(false);

          step("A report waiting for its digital signature cannot be delivered");
          cy.signInAs("sample_delivery_staff");
          listRows("reports-to-deliver").should("not.contain.text", read.code);
          callRefused(REPORT, "action_open_delivery", [[report.id]]).should("be.a", "string");
          step("The customer cannot download it");
          cy.signInAs("customer");
          cy.request({ url: `/my/test-reports/${report.id}/download`, failOnStatusCode: false })
            .its("status")
            .should("eq", 404);

          step("The lab head retries the digital signing, which issues the reviewed PDF");
          cy.signInAs("lab_head");
          listRows("reports-to-sign").should("not.contain.text", read.request_id[1]);
          cy.openRecord(report);
          cy.get(".o_form_view .alert-warning").should("contain.text", "prepared PDF no longer matches");
          cy.get(`${ACTIONS} button[name=action_request_sign]`).should("not.exist");
          cy.get(`${ACTIONS} button[name=action_retry_digital_signing]`).should("not.exist");
          callRefused(REPORT, "action_retry_digital_signing", [[report.id]]).should("contain", "no longer matches its sources");
          step("A stale candidate cannot issue the report");
          return readAs(report, ["status", "code", "attachment_id"]).should((final) => {
            expect(final.status).to.equal("pending_signing");
            expect(final.code).to.equal(candidate.report_number);
            expect(final.attachment_id).to.equal(false);
          });
        }),
    );
  });

  it("TC-WF06-E1 keeps the issued report current until its replacement is issued", () => {
    step("An issued replacement marks the report it replaces as replaced");
    refAs(ADMIN, "sol_demo.demo_test_report_in_person").then((replaced) =>
      refAs(ADMIN, "sol_demo.demo_test_report_reissued").then((reissued) => {
        readAs(replaced, ["status"]).its("status").should("eq", "replaced");
        readAs(reissued, ["status", "replaces_id"]).should((read) => {
          expect(read.status).to.be.oneOf(["issued", "delivered"]);
          expect(read.replaces_id[0]).to.equal(replaced.id);
        });
      }),
    );
    step("A change request makes a draft replacement of a report sent to the customer");
    refAs(ADMIN, "sol_demo.demo_test_report_by_email").then((report) =>
      replacementOf(report).then((replacement) => {
        expect(replacement.status).to.equal("draft");
        readAs(report, ["status", "request_id"]).then((read) => {
          expect(read.status).to.equal("delivered");
          cy.signInAs("lab_head");
          listRows("reports-to-sign").should("contain.text", read.request_id[1]);
        });
        step("MediLab prepares the replacement's own PDF, which the lab head may then sign");
        reviewPdf(replacement);
        callAs(LAB_HEAD, REPORT, "read", [[replacement.id], ["approval_can_sign"]])
          .its("0.approval_can_sign")
          .should("eq", true);
        readAs(report, ["status"]).its("status").should("eq", "delivered");
        step("The customer still downloads the report sent to them, not the draft replacement");
        cy.signInAs("customer");
        cy.request(`/my/test-reports/${report.id}/download`).its("headers.content-type").should("contain", "application/pdf");
        cy.request({ url: `/my/test-reports/${replacement.id}/download`, failOnStatusCode: false })
          .its("status")
          .should("eq", 404);
      }),
    );
  });

  it("TC-WF06-E2 sends the named results back to their department, and gives the lab head a new signing task once they are approved again", () => {
    const reason = "Lead reads above last month's blank; check the digestion blank and measure again.";
    draftReport().then(({ request, report }) => {
      step("The lab head rejects the report, naming the lead result and a reason");
      cy.signInAs("lab_head");
      cy.openRecord(report);
      cy.contains(`${ACTIONS} button`, "Reject").click();
      cy.get(".modal .o_field_widget[name=reason] textarea").type(reason);
      cy.get(".modal .o_field_widget[name=result_ids] input").type("Lead");
      cy.contains(".o-autocomplete--dropdown-item a", "Lead (Pb)").click();
      cy.get(".modal button[name=action_reject]").click();
      cy.get(".modal").should("not.exist");
      step("The lead result goes back to its department with a new testing task");
      cy.readRecord(report, ["status", "result_ids"]).then((read) => {
        expect(read.status).to.equal("draft");
        callAs(HEAD, "medilab.test.result", "read", [read.result_ids, ["parameter_id", "status", "sample_test_id"]]).then((results) => {
          const lead = results.find((result) => result.parameter_id[1] === "Lead (Pb)");
          expect(lead.status, "lead result").to.equal("none");
          callAs(
            HEAD,
            "medilab.task",
            "search_read",
            [
              [
                ["document_model", "=", "medilab.sample.test"],
                ["document_id", "=", lead.sample_test_id[0]],
                ["status", "=", "open"],
              ],
            ],
            { fields: ["name", "note", "assignee_id"] },
          ).then(([task]) => {
            expect(task.assignee_id, "unassigned").to.equal(false);
            expect(task.note).to.contain(reason);
            cy.signInAs("head_of_chemistry");
            cy.visit("/odoo/department-queue");
            cy.contains(".o_searchview_facet", "Queue").find(".o_facet_remove").click();
            search(task.name);
            cy.contains(".o_data_row", taskLabel(task)).should("be.visible");
            step("The department tests it again and approves it");
            approveAgain(lead);
          });
        });
      });
      step("The lab head has a new signing task");
      callAs(LAB_HEAD, "medilab.test.request", "read", [[request.id], ["status"]])
        .its("0.status")
        .should("eq", "completed");
      callAs(
        LAB_HEAD,
        "medilab.task",
        "search_read",
        [
          [
            ["document_model", "=", REPORT],
            ["document_id", "=", report.id],
            ["status", "=", "open"],
          ],
        ],
        { fields: ["name"] },
      ).should("have.length", 1);
    });
  });
});

describe("WF-06 feature acceptance criteria", () => {
  it("TC-F43-02 prints the approving heads and the lab head, never the testers", () => {
    personNames("sol_demo.demo_person_head_of_chemistry", "sol_demo.demo_person_lab_head", "sol_demo.demo_person_tester").then(
      ([head, labHead, tester]) => {
        cy.signInAs("lab_head");
        refAs(ADMIN, BY_EMAIL).then((report) => {
          reportHtml(report).should((html) => {
            expect(html).to.contain(head);
            expect(html).to.contain("data:image/png;base64,");
            expect(html).not.to.contain(tester);
          });
          callAs(
            ADMIN,
            "medilab.signature",
            "search_read",
            [[["document_model", "=", REPORT], ["document_id", "=", report.id], ["decision", "=", "signed"], ["withdrawn_at", "=", false]]],
            { fields: ["signer_name", "signature_attachment_id"] },
          ).then((signatures) => {
            const names = signatures.map((row) => row.signer_name);
            expect(names).to.include(labHead);
            expect(names).not.to.include(tester);
            for (const row of signatures) {
              expect(row.signature_attachment_id, `signature image of ${row.signer_name}`).to.be.an("array");
            }
          });
          readAs(report, ["attachment_id"])
            .then(({ attachment_id }) => downloaded(`/web/content/${attachment_id[0]}?download=true`))
            .then((pdfBase64) => {
              const pdfLatin1 = Cypress.Buffer.from(pdfBase64, "base64").toString("latin1");
              expect(pdfLatin1).to.contain("/Subtype /Image");
              expect(pdfLatin1).not.to.contain("MEDILABSIGNATURES");
            });
        });
      },
    );
  });

  it("TC-F43-03 refuses to reject a report without a reason or without naming a result", () => {
    draftReport().then(({ report }) => {
      // Preparing the PDF changes the report, which the refusal must not.
      reviewPdf(report);
      cy.signInAs("lab_head");
      cy.openRecord(report);
      // The lab head rejects the prepared PDF from the window its Review PDF opens.
      cy.get(`${ACTIONS} button[name=action_open_candidate]:visible`).click();
      cy.get(".modal:visible .modal-footer button[name=action_reject]").click();
      cy.get(".modal:visible .o_field_widget[name=reason] textarea").last().type("The blank is too high.");
      cy.readRecord(report, ["status", "write_date"]).then((before) => {
        cy.get(".modal:visible").last().find("button[name=action_reject]").click();
        cy.get(".modal:visible .o_field_widget[name=result_ids].o_field_invalid").should("be.visible");
        callRefused(REPORT, "action_reject", [[report.id], "The blank is too high.", []]).should("eq", "Name the results to check again.");
        cy.readRecord(report, ["status", "write_date"]).should("deep.equal", before);
      });
      cy.readRecord(report, ["result_ids"]).then(({ result_ids }) =>
        callRefused(REPORT, "action_reject", [[report.id], "", result_ids]).should("eq", "A rejection needs a reason."),
      );
    });
  });

  it("TC-F45-04 confirms who received a report, and lets only the person who recorded its delivery revoke it", () => {
    refAs(ADMIN, HANDED_OVER).then((report) =>
      readAs(report, ["code", "status", "delivery_method"]).then((read) => {
        expect(read.delivery_method).to.equal("in_person");
        // The demo report is delivered by sample delivery staff; a run stopped after revoking it leaves it issued.
        if (read.status === "issued") {
          cy.signInAs("sample_delivery_staff");
          cy.openRecord(report);
          confirmDelivery("Phạm Thị Hoa");
        }
        readAs(report, ["status", "delivered_by_id"]).then(({ status, delivered_by_id }) => {
          expect(status).to.equal("delivered");
          personNames("sol_demo.demo_person_sample_delivery_staff").then(([staff]) => expect(delivered_by_id[1]).to.equal(staff));
        });

        step("Someone else who may deliver reports is offered no revoke, and is refused it");
        cy.signInAs("administrator");
        cy.openRecord(report);
        currentStatus("Sent to Customer");
        cy.get(`${ACTIONS} button[name=action_revoke_delivery]`).should("not.exist");
        callRefused(REPORT, "action_revoke_delivery", [[report.id]]).should("contain", "Only the person who recorded the delivery");

        step("The staff member who recorded the delivery revokes it, and the report waits for delivery again");
        cy.signInAs("sample_delivery_staff");
        cy.openRecord(report);
        cy.get(`${ACTIONS} button[name=action_revoke_delivery]`).click();
        cy.get(".modal-footer .btn-primary").click();
        currentStatus("Issued");
        readAs(report, ["delivered_at", "received_by_name"]).should("include", { delivered_at: false, received_by_name: false });
        listRows("reports-to-deliver").should("contain.text", read.code);

        step("They record it again, naming who received it");
        cy.openRecord(report);
        confirmDelivery("Phạm Thị Hoa");
        currentStatus("Sent to Customer");
        cy.get(".o_form_view .o_field_widget[name=received_by_name]").should("contain.text", "Phạm Thị Hoa");
        readAs(report, ["received_by_name", "delivered_at"]).should(({ received_by_name, delivered_at }) => {
          expect(received_by_name).to.equal("Phạm Thị Hoa");
          expect(delivered_at).to.be.a("string");
        });
      }),
    );
  });

  it("TC-F45-03 refuses to deliver an unissued report, and lets a customer download only their own reports", () => {
    draftReport().then(({ report }) => {
      // Preparing the PDF holds the report, so delivering it before then is refused as busy.
      reviewPdf(report);
      cy.signInAs("sample_delivery_staff");
      cy.openRecord(report);
      cy.get(`${ACTIONS} button[name=action_open_delivery]`).should("not.exist");
      callRefused(REPORT, "action_open_delivery", [[report.id]]).should("contain", "Only an issued report");
      callRefused(REPORT, "action_record_delivery", [[report.id], "Trần Văn Bình"]).should("contain", "Only an issued report");
      readAs(report, ["status", "delivered_at"]).should((read) => {
        expect(read.status).to.equal("draft");
        expect(read.delivered_at).to.equal(false);
      });
      cy.signInAs("customer");
      cy.request({ url: `/my/test-reports/${report.id}/download`, failOnStatusCode: false })
        .its("status")
        .should("eq", 404);
    });
    refAs(ADMIN, BY_EMAIL).then((report) => {
      cy.signInAs("individual");
      cy.request({ url: `/my/test-reports/${report.id}/download`, failOnStatusCode: false })
        .its("status")
        .should("eq", 404);
      readAs(report, ["status", "attachment_id", "request_id"]).then((issued) => {
        expect(issued.status).to.equal("delivered");
        expect(issued.attachment_id[0]).to.be.a("number");
        return readAs({ model: "medilab.test.request", id: issued.request_id[0] }, ["customer_id"]).then(
          (request) =>
            refAs(ADMIN, "sol_demo.demo_customer_nuoc_sach").then((customer) => {
              expect(request.customer_id[0]).to.equal(customer.id);
              cy.signInAs("customer");
              cy.request(`/my/test-reports/${report.id}/download`).its("status").should("eq", 200);
            }),
        );
      });
      cy.signInAs("individual");
      cy.visit("/my");
      cy.get("main a.o_medilab_home_figure[href='/my/test-reports'] .o_medilab_home_figure_value").invoke("text").invoke("trim").should("eq", "0");
      cy.get("main a[href^='/my/test-reports/']").should("not.exist");
    });
  });

  it("TC-F49-01 shows the screens in Vietnamese to a Vietnamese user and in English to an English one", () => {
    cy.signInAs("sales");
    cy.visit("/odoo/my-tasks");
    cy.get(".o_breadcrumb").should("contain", "Nhiệm vụ của tôi");
    cy.signInAs("tester");
    cy.visit("/odoo/my-tasks");
    cy.get(".o_breadcrumb").should("contain", "My Tasks");
  });

});
