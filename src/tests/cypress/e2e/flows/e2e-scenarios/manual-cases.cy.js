import { openMenu, search } from "../../../support/form";
import { MENU, PORTAL_MENU } from "../../../support/menus";
import { callAs, callRefused, portalPostAs, refAs, signIn } from "../../../support/odoo";
import { receiveInDepartments } from "../../../support/reception";
import { step } from "../../../support/steps";
import { CUSTOMERS, clearCarts, continueToDetails, currentRequest, latestQuotation, pickupDay } from "../wf-01-order-to-test-request/setup";
import { orderRequest as expectingRequest, receive, testingTasks } from "../wf-02-sample-reception/setup";
import { REASON, clearDrafts, outsourceDialog, subcontractorResult } from "../wf-05-outsourced-testing/setup";
import { reportHtml, startDelivery } from "../wf-06-report-release/setup";
import { notifyPayos, openRequestPayosLink, transfer } from "../sf-01-payment-collection/setup";
import {
  ACTIONS,
  ADMIN,
  HEAD,
  LAB_HEAD,
  LEAD_WAYS,
  REPORT,
  SALES,
  STAFF,
  SUBCONTRACTOR,
  TESTER,
  approveResult,
  assignTests,
  bookAndStart,
  collectAgain,
  confirmPayments,
  confirmedOrder,
  counterOrder,
  draftReportOf,
  handOver,
  labHeadIssues,
  newDispatch,
  orderRequest,
  preparedPdf,
  readAs,
  receiveAndHandOver,
  recordCash,
  reportMessages,
  sendResult,
  sentQuotation,
  signingTasks,
  statuses,
  testAndApprove,
} from "./setup";

const FAILURE = "Xe giao mẫu hỏng giữa đường, thùng bảo quản mất lạnh.";
const LAB_HEAD_REASON = "Lead reads above last month's blank; check the digestion blank and measure again.";
const HEAD_REASON = "Mẫu chuẩn kiểm tra đọc cao 15%, hiệu chuẩn lại máy AAS và đo lại.";

// The issued report's PDF, as the administrator reads its attachment, in base64.
const issuedPdf = (report) =>
  readAs(report, ["attachment_id"]).then(({ attachment_id: [id] }) => callAs(ADMIN, "ir.attachment", "read", [[id], ["raw"]]).its("0.raw.content"));

// The report is issued with its official number, and its test request and order are completed.
function expectIssued(report, request, order) {
  readAs(report, ["status", "code", "attachment_id"]).should((read) => {
    expect(read.status).to.equal("issued");
    expect(read.code).to.match(/^\d{5}\.\d{4}\/KQ-VTT$/);
    expect(read.attachment_id, "issued PDF").to.be.an("array");
  });
  readAs(request, ["status"]).its("status").should("eq", "reported");
  return readAs(order, ["order_status"]).its("order_status").should("eq", "completed");
}

// The report is still a draft and neither its test request nor its order is completed by its signing.
function expectNotIssued(report, request, order) {
  readAs(report, ["status"]).its("status").should("eq", "draft");
  readAs(request, ["status"]).its("status").should("eq", "completed");
  return readAs(order, ["order_status"]).its("order_status").should("eq", "confirmed");
}

describe("Cross-workflow end-to-end scenarios", () => {
  it("MTC-E2E-001 runs a portal order paid online through reception, testing and approval to an issued report the customer downloads", () => {
    const customer = CUSTOMERS.nuocSach;
    clearCarts(customer);
    step("The customer fills a cart with Lead (Pb) and submits the order");
    cy.signInAs("customer");
    cy.get(`${PORTAL_MENU} a[href='/catalog']`).click();
    cy.contains(".card h3", "Lead (Pb)").closest(".card").find("button[type=submit]").click();
    cy.location("pathname").should("eq", "/cart");
    continueToDetails();
    cy.get("form[action='/cart/submit'] button[type=submit]").click();
    cy.contains("h1", "Order submitted");
    cy.contains("p", "is in the sales queue.")
      .invoke("text")
      .then((text) => callAs(SALES, "sale.order", "search_read", [[["name", "=", text.match(/S\d+/)[0]]]], { fields: ["name", "order_status"] }))
      .then(([submitted]) => {
        expect(submitted.order_status).to.equal("submitted");
        const order = { model: "sale.order", id: submitted.id, name: submitted.name };

        step("Sales claims the order from the unclaimed queue");
        cy.signInAs("sales");
        openMenu(MENU.sales, MENU.unclaimedOrders);
        search(order.name);
        cy.contains(".o_data_row", order.name).find("button[name=action_claim]").click();
        cy.contains(".o_data_row", order.name).should("not.exist");
        readAs(order, ["order_status"]).its("order_status").should("eq", "claimed");

        step("Sales sends the quotation with an online advance of the full amount");
        callAs(SALES, "sale.order", "write", [[order.id], { expected_collection_date: pickupDay() }]);
        refAs(SALES, "sol_demo.demo_sample_type_bottled_water").then((bottled) =>
          callAs(SALES, "sale.order.line", "search", [
            [
              ["order_id", "=", order.id],
              ["linked_line_id", "=", false],
              ["display_type", "=", false],
            ],
          ]).then((ids) => callAs(SALES, "sale.order.line", "write", [ids, { sample_type_id: bottled.id }])),
        );
        callAs(SALES, "sale.order", "write", [[order.id], { payment_method: "online", advance_mode: "full" }]);
        callAs(SALES, "sale.order", "action_send_quotation", [[order.id]]);
        latestQuotation(order.id).its("status").should("eq", "sent");

        step("The customer pays the advance online from the portal, which PayOS verifies");
        cy.signInAs("customer");
        cy.visit(`/orders/${order.id}/quotation`);
        cy.contains("h2", "Advance payment request");
        cy.get("button[name=method][value=payos]").click();
        cy.get("#payos-pending").should("be.visible");
        currentRequest(order).then((request) => openRequestPayosLink(request).then((link) => notifyPayos(transfer(link))));
        currentRequest(order).its("state").should("eq", "funded");
        latestQuotation(order.id).its("status").should("eq", "accepted");

        step("Sales confirms the order, and the system confirms its test request");
        readAs(order, ["test_request_id"]).its("test_request_id").should("eq", false);
        callAs(SALES, "sale.order", "action_confirm_order", [[order.id]]);
        readAs(order, ["order_status"]).its("order_status").should("eq", "confirmed");
        return orderRequest(order).then((request) => ({ order, request }));
      })
      .then(({ order, request }) => {
        expect(request.status, "test request confirmed by the system").to.equal("confirmed");
        expect(request.samples).to.have.length(1);
        const [sample] = request.samples;
        expect(sample.status).to.equal("expected");
        // Sales sets how the report reaches the customer on the test request.
        callAs(SALES, "medilab.test.request", "write", [[request.id], { delivery_method: "email" }]);

        step("Sample delivery staff receive the sample, the customer signs its handover record, staff print its label and the department scans it");
        // The customer ordered without saying the sample's physical state; staff record it on arrival.
        callAs(STAFF, "medilab.sample", "write", [[sample.id], { physical_state: "liquid" }]);
        receiveAndHandOver(request, sample);
        statuses("medilab.sample", [sample.id]).should("deep.equal", ["received"]);
        testingTasks(sample).should((tasks) => {
          expect(tasks, "one testing task per sample test").to.have.length(sample.tests.length);
          tasks.forEach((task) => {
            expect(task.status).to.equal("open");
            expect(task.department_id[1]).to.equal("Chemistry");
          });
        });
        statuses("medilab.sample.test", [sample.tests[0].id]).should("deep.equal", ["waiting"]);

        step("The head of department assigns the sample to the tester and approves the proposed booking");
        assignTests(sample.tests);
        statuses("medilab.sample.test", [sample.tests[0].id]).should("deep.equal", ["assigned"]);
        bookAndStart(sample.tests[0]);
        statuses("medilab.sample.test", [sample.tests[0].id]).should("deep.equal", ["testing"]);

        step("The tester enters and sends the result, and the head of department approves it");
        sendResult(sample.tests[0]).then((result) => {
          statuses("medilab.sample.test", [sample.tests[0].id]).should("deep.equal", ["result_entered"]);
          approveResult(result);
        });
        statuses("medilab.sample.test", [sample.tests[0].id]).should("deep.equal", ["approved"]);
        statuses("medilab.sample", [sample.id]).should("deep.equal", ["completed"]);

        draftReportOf(request).then((report) => {
          expectNotIssued(report, request, order);
          step("The lab head reviews the prepared PDF and gives final approval, which issues the report");
          labHeadIssues(report);
          expectIssued(report, request, order);

          step("Sales start the e-mail delivery from the order, which sends the PDF and marks the report sent");
          cy.signInAs("sales");
          cy.openRecord(order);
          cy.get(`${ACTIONS} button[name=action_start_report_delivery]`).click();
          cy.get(".modal .o_field_widget[name=delivery_method] input[data-value=email]").should("be.checked");
          cy.get(".modal button[name=action_start]").click();
          cy.get(".modal").should("not.exist");
          readAs(report, ["status"]).its("status").should("eq", "delivered");

          step("The customer is told of the issued report and is e-mailed its PDF");
          readAs(order, ["partner_id"]).then(({ partner_id: [contactId] }) => {
            reportMessages(report, "issued").its("partners").should("include", contactId);
            reportMessages(report, "delivered").then(({ messages, partners }) => {
              expect(partners, "report e-mail recipient").to.include(contactId);
              readAs(report, ["attachment_id"]).then(({ attachment_id: [pdfId] }) => expect(messages[0].attachment_ids, "attached PDF").to.include(pdfId));
            });
          });

          step("The customer opens My Account on the portal and downloads the same issued PDF");
          readAs(report, ["code"]).then(({ code }) => {
            cy.signInAs("customer");
            cy.visit("/my");
            cy.get("main a[href='/my/test-reports']").first().should("be.visible").click();
            cy.contains("main", code).should("be.visible");
            cy.request({ url: `/my/test-reports/${report.id}/download`, encoding: "base64" }).then((response) => {
              expect(response.headers["content-type"]).to.contain("application/pdf");
              issuedPdf(report).should("eq", response.body);
            });
          });
        });
      });
  });

  it("MTC-E2E-002 runs a counter order with a cash advance from reception to an issued report delivered in person", () => {
    step("Sales creates the order for the customer at the counter and sends the quotation with a cash advance");
    counterOrder().then((order) => {
      readAs(order, ["source", "order_status", "balance_due"]).should("include", { source: "sales", order_status: "claimed", balance_due: "before_report" });
      callAs(SALES, "sale.order", "write", [[order.id], { payment_method: "cash", advance_mode: "percentage", advance_value: 30 }]);
      callAs(SALES, "sale.order", "action_send_quotation", [[order.id]]);

      step("Sales records the advance the customer paid in cash");
      recordCash(order);
      step("The samples cannot be received while the cash advance waits for the accountant");
      readAs(order, ["test_request_id"]).its("test_request_id").should("eq", false);
      cy.signInAs("sales");
      callRefused("sale.order", "action_confirm_order", [[order.id]]).should("be.a", "string");
      readAs(order, ["order_status", "test_request_id"]).should("include", { order_status: "claimed", test_request_id: false });

      step("The accountant confirms the cash payment and Sales confirms the order without the customer accepting it on the portal");
      confirmPayments(order);
      callAs(SALES, "sale.order", "action_confirm_order", [[order.id]]);
      readAs(order, ["order_status"]).its("order_status").should("eq", "confirmed");
      currentRequest(order).should("include", { kind: "balance", state: "open" });

      orderRequest(order).then((request) => {
        expect(request.status).to.equal("confirmed");
        const [sample] = request.samples;
        step("Sample delivery staff receive the sample that waited at reception, have the record signed and hand it to the department");
        receiveAndHandOver(request, sample);
        statuses("medilab.sample", [sample.id]).should("deep.equal", ["received"]);

        step("The head of department assigns and books the test; the tester and the head enter, send and approve the result");
        testAndApprove(sample);
        statuses("medilab.sample", [sample.id]).should("deep.equal", ["completed"]);
        currentRequest(order).should("include", { kind: "balance", state: "open" });

        draftReportOf(request).then((report) => {
          step("The lab head gives final approval of the report");
          labHeadIssues(report);
          expectIssued(report, request, order);
          readAs(report, ["delivery_method", "withheld_for_payment"]).should("include", { delivery_method: "in_person", withheld_for_payment: true });

          step("The customer pays the balance due before the report in cash, which the accountant confirms");
          recordCash(order);
          confirmPayments(order);
          readAs(report, ["withheld_for_payment"]).its("withheld_for_payment").should("eq", false);

          step("Sales start the delivery in person, and sample delivery staff record the handover");
          startDelivery(report);
          cy.signInAs("sample_delivery_staff");
          cy.openRecord(report);
          cy.get(`${ACTIONS} button[name=action_open_delivery]`).click();
          cy.get(".modal [name=received_by_name] input").clear().type("Trần Văn Bình");
          cy.get(".modal button[name=action_confirm]").click();
          cy.get(`${ACTIONS} button[name=action_open_delivery]`).should("not.exist");
          readAs(report, ["delivered_at"]).its("delivered_at").should("be.a", "string");
          reportMessages(report, "delivered").its("messages").should("be.empty");
        });
      });
    });
  });

  it("MTC-E2E-003 runs an outsourced lead test to the issued report while the customer never sees the outsourcing", () => {
    clearDrafts("lead");
    step("The customer orders Lead (Pb), which Sales quotes by ICP-OES, pays the advance, and Sales confirms the order");
    confirmedOrder({ way: LEAD_WAYS.sameMethod }).then(({ order, request }) => {
      const [sample] = request.samples;
      const test = sample.tests[0];
      step("Sample delivery staff receive the sample and hand it to the department");
      receiveAndHandOver(request, sample);
      assignTests(sample.tests);

      step("The head of department outsources the lead test straight away with a reason");
      outsourceDialog(test, { reason: REASON })
        .then((wizard) => callAs(HEAD, "medilab.sample.test.outsource", "action_outsource", [[wizard]]))
        .then((action) => {
          const dispatch = { model: "medilab.subcontract.dispatch", id: action.res_id };
          statuses("medilab.sample.test", [test.id]).should("deep.equal", ["outsourced"]);
          statuses(dispatch.model, [dispatch.id]).should("deep.equal", ["draft"]);
          refAs(HEAD, "sol_demo.demo_person_sample_delivery_staff").then((courier) =>
            callAs(HEAD, dispatch.model, "write", [[dispatch.id], { courier_id: courier.id }]),
          );

          step("Sample delivery staff hand the dispatch over");
          handOver(dispatch);
          statuses(dispatch.model, [dispatch.id]).should("deep.equal", ["sent"]);

          step("The subcontractor confirms receipt and enters the result; the head of department approves it");
          const page = `/my/dispatches/${dispatch.id}`;
          portalPostAs(SUBCONTRACTOR, page, `${page}/receive`, {});
          statuses(dispatch.model, [dispatch.id]).should("deep.equal", ["received"]);
          subcontractorResult({ test, dispatch }, "0.004").then((result) => {
            expect(result.status).to.equal("requested");
            approveResult(result);
            statuses("medilab.test.result", [result.id]).should("deep.equal", ["approved"]);
          });
          statuses("medilab.sample.test", [test.id]).should("deep.equal", ["approved"]);

          step("The subcontractor never sees the customer");
          readAs(order, ["name", "customer_id"]).then((read) => {
            cy.signInAs("subcontractor");
            cy.visit(page);
            cy.get("main").should("contain", sample.code).and("not.contain", read.customer_id[1]).and("not.contain", read.name);
          });

          draftReportOf(request).then((report) => {
            step("The lab head gives final approval of the report, issued once every remaining test is approved");
            labHeadIssues(report);
            expectIssued(report, request, order);

            step("On the portal the customer never sees that the test was outsourced or who tested it");
            refAs(ADMIN, LEAD_WAYS.way)
              .then(({ id }) => callAs(ADMIN, "medilab.parameter.method", "read", [[id], ["subcontractor_id"]]))
              .then(([way]) => {
                const subcontractor = way.subcontractor_id[1];
                const hidden = (text) => {
                  expect(text).not.to.contain(subcontractor);
                  expect(text).not.to.match(/outsourc|subcontract|thầu phụ/i);
                };
                cy.signInAs("customer");
                for (const path of [`/orders/${order.id}`, `/orders/${order.id}/quotation`, "/my/test-reports"]) {
                  cy.visit(path);
                  cy.get("main").invoke("text").then(hidden);
                }
                cy.request(`/my/test-reports/${report.id}/download`).its("headers.content-type").should("contain", "application/pdf");
                cy.signInAs("lab_head");
                reportHtml(report).then(hidden);
              });
          });
        });
    });
  });

  it("MTC-E2E-004 sends a sample whose delivery to the subcontractor failed back through reception and a new dispatch", () => {
    clearDrafts("lead");
    confirmedOrder({ way: LEAD_WAYS.sameMethod }).then(({ request }) => {
      const [sample] = request.samples;
      const test = sample.tests[0];
      receiveAndHandOver(request, sample);
      outsourceDialog(test, { reason: REASON })
        .then((wizard) => callAs(HEAD, "medilab.sample.test.outsource", "action_outsource", [[wizard]]))
        .then((action) => {
          const failed = { model: "medilab.subcontract.dispatch", id: action.res_id };
          refAs(HEAD, "sol_demo.demo_person_sample_delivery_staff").then((courier) => callAs(HEAD, failed.model, "write", [[failed.id], { courier_id: courier.id }]));
          handOver(failed);
          statuses(failed.model, [failed.id]).should("deep.equal", ["sent"]);
          testingTasks(sample).then((before) => {
            step("Sample delivery staff record the failed delivery of the sent dispatch with its reason");
            callAs(STAFF, "medilab.subcontract.dispatch.failure", "create", [{ dispatch_id: failed.id, reason: FAILURE }]).then((wizard) =>
              callAs(STAFF, "medilab.subcontract.dispatch.failure", "action_confirm", [[wizard]]),
            );
            readAs(failed, ["status", "failure_reason"]).should("include", { status: "cancelled", failure_reason: FAILURE });
            statuses("medilab.sample.test", [test.id]).should("deep.equal", ["outsourced"]);

            step("The head of department requests the same sample again, which waits on hold with its lab code and tests");
            callAs(HEAD, "medilab.sample", "action_request_recollection", [[sample.id]]);
            readAs(sample, ["status", "code", "test_ids"]).should((read) => {
              expect(read.status).to.equal("on_hold");
              expect(read.code).to.equal(sample.code);
              expect(read.test_ids).to.deep.equal([test.id]);
            });

            step("Sample delivery staff collect the sample again and record its receipt, which opens no new testing task");
            collectAgain(sample);
            testingTasks(sample).should((after) => expect(after.map((task) => task.id)).to.deep.equal(before.map((task) => task.id)));
            // Checked once the new dispatch has run, so the rest of the scenario still runs.
            readAs(sample, ["status", "code"]).then((read) => (sample.collectedAgain = read));
          });

          step("The head of department puts the outsourced test in a new dispatch, which is carried, received, and its result entered and approved");
          newDispatch([test]).then((dispatch) => {
            handOver(dispatch);
            const page = `/my/dispatches/${dispatch.id}`;
            portalPostAs(SUBCONTRACTOR, page, `${page}/receive`, {});
            statuses(dispatch.model, [dispatch.id]).should("deep.equal", ["received"]);
            subcontractorResult({ test, dispatch }, "0.004").then((result) => {
              expect(result.status).to.equal("requested");
              approveResult(result);
              statuses("medilab.test.result", [result.id]).should("deep.equal", ["approved"]);
            });
            statuses("medilab.sample.test", [test.id]).should("deep.equal", ["approved"]);
          });

          step("The sample collected again had returned to received with its lab code");
          cy.then(() => expect(sample.collectedAgain).to.deep.equal({ id: sample.id, status: "received", code: sample.code }));
        });
    });
  });

  it("MTC-E2E-005 puts an insufficient sample on hold, collects it again and still reaches the issued report", () => {
    expectingRequest().then((request) => {
      const [sample] = request.samples;
      readAs(sample, ["test_ids"]).then(({ test_ids }) => (sample.tests = test_ids.map((id) => ({ model: "medilab.sample.test", id }))));
      step("Sample delivery staff record the arriving sample as insufficient, which puts it on hold before receipt");
      receive(sample, "insufficient", "Chỉ có 50 ml.");
      readAs(sample, ["status", "received_at"]).should("include", { status: "on_hold", received_at: false });
      testingTasks(sample).then((tasks) => expect(tasks.filter((task) => task.status === "open"), "testing tasks of a held sample").to.be.empty);

      step("The head of department asks for more sample; staff collect it through the collection task and record its receipt");
      callAs(HEAD, "medilab.sample", "action_request_recollection", [[sample.id]]);
      collectAgain(sample);
      receiveInDepartments(sample);
      statuses("medilab.sample", [sample.id]).should("deep.equal", ["received"]);
      testingTasks(sample).should((tasks) => {
        expect(tasks).to.have.length(1);
        expect(tasks[0].status).to.equal("open");
      });

      step("The head assigns and books the test; the tester and the head enter, send and approve the result");
      cy.then(() => testAndApprove(sample));
      statuses("medilab.sample", [sample.id]).should("deep.equal", ["completed"]);

      step("The lab head gives final approval of the report, which is issued for the request");
      draftReportOf(request).then((report) => {
        labHeadIssues(report);
        readAs(report, ["status"]).its("status").should("eq", "issued");
        readAs(request, ["status"]).its("status").should("eq", "reported");
      });
    });
  });

  it("MTC-E2E-006 sends a result the lab head rejects back through result approval and returns to the same signing task", () => {
    confirmedOrder().then(({ order, request }) => {
      const [sample] = request.samples;
      const test = sample.tests[0];
      receiveAndHandOver(request, sample);
      testAndApprove(sample).then(([first]) => {
        draftReportOf(request).then((report) => {
          cy.then(() => {
            signingTasks(report).then((tasksBefore) => {
              expect(tasksBefore, "signing task of the lab head").to.have.length(1);

              step("The lab head rejects the report, naming the lead result and giving a reason");
              callAs(LAB_HEAD, REPORT, "action_reject", [[report.id], LAB_HEAD_REASON, [first.id]]);
              readAs(report, ["status"]).its("status").should("eq", "draft");

              // The result goes back unsigned to its department's queue; the head rejects it once the tester sent it again.
              step("The head of department rejects the named result to the tester with a reason");
              assignTests([test]);
              callAs(TESTER, "medilab.test.result", "action_sign", [[first.id]]);
              callAs(HEAD, "medilab.test.result", "action_reject", [[first.id], HEAD_REASON]);
              statuses("medilab.test.result", [first.id]).should("deep.equal", ["rejected"]);
              refAs(ADMIN, "sol_demo.demo_person_tester").then((tester) =>
                testingTasks(sample).then((tasks) => {
                  const open = tasks.filter((task) => task.status !== "done" && task.status !== "cancelled");
                  expect(open, "new testing task").to.have.length(1);
                  expect(open[0].assignee_id[0], "the same tester").to.equal(tester.id);
                }),
              );

              step("The tester retests with a new booking, enters and sends the corrected result, and the head approves it");
              bookAndStart(test);
              sendResult(test, 0.005).then((corrected) => {
                approveResult(corrected);
                statuses("medilab.test.result", [first.id, corrected.id]).should("deep.equal", ["rejected", "approved"]);

                step("A new PDF is prepared, which the lab head reviews in the same signing task and approves");
                preparedPdf(report);
                signingTasks(report).should((tasksAfter) => expect(tasksAfter.map((task) => task.id)).to.deep.equal(tasksBefore.map((task) => task.id)));
                labHeadIssues(report);
                expectIssued(report, request, order);
                callAs(ADMIN, REPORT, "read", [[report.id], ["result_ids"]]).its("0.result_ids").should("deep.equal", [corrected.id]);
              });
            });
          });
        });
      });
    });
  });

  it("MTC-E2E-007 gives a customer allowed to order on credit an issued report without any advance payment", () => {
    const customer = CUSTOMERS.anPhu;
    step("The Head of Sales sends the quotation without an advance, and the customer accepts it on the portal");
    sentQuotation({ customer, advance: false }).then((order) => {
      signIn(customer.login);
      cy.visit(`/orders/${order.id}/quotation`);
      cy.get("form[action$='/quotation/accept'] button").click();
      cy.contains("Status: Accepted");
      callAs(SALES, "sale.order", "action_confirm_order", [[order.id]]);

      step("The order goes ahead on credit without a payment request, and the system confirms its test request");
      readAs(order, ["order_status", "on_credit", "payment_badge_status", "payment_request_ids"]).should((read) => {
        expect(read.order_status).to.equal("confirmed");
        expect(read.on_credit).to.equal(true);
        expect(read.payment_badge_status).to.equal("on_credit");
        expect(read.payment_request_ids, "payment requests").to.be.empty;
      });
      orderRequest(order).then((request) => {
        expect(request.status).to.equal("confirmed");
        const [sample] = request.samples;
        step("Reception is not held back by payment");
        receiveAndHandOver(request, sample);
        statuses("medilab.sample", [sample.id]).should("deep.equal", ["received"]);

        step("The sample is assigned, tested and its result approved");
        testAndApprove(sample);

        draftReportOf(request).then((report) => {
          step("The lab head gives final approval; the report is issued and the customer is notified");
          labHeadIssues(report);
          expectIssued(report, request, order);
          readAs(report, ["withheld_for_payment"]).its("withheld_for_payment").should("eq", false);
          readAs(order, ["partner_id"]).then(({ partner_id: [contactId] }) => reportMessages(report, "issued").its("partners").should("include", contactId));
        });
      });
    });
  });
});
