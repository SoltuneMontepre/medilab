import { newRecord, openTab, pick, save } from "../../../support/form";
import { callAs, refAs } from "../../../support/odoo";
import { BOTTLE, receiveAs, receiveInDepartments } from "../../../support/reception";
import { helper } from "../../../support/steps";
import { CUSTOMERS, orderAt, payAdvance, pickupDay } from "../wf-01-order-to-test-request/setup";
import { signedRecord } from "../wf-02-sample-reception/setup";
import { book } from "../wf-03-testing-scheduling/setup";
import { PARAMETERS as SUBCONTRACTED, inDays } from "../wf-05-outsourced-testing/setup";
import { assignToTester, reviewPdf, reviewPdfDownload, testingTasks as openTestingTasks } from "../wf-06-report-release/setup";

export const SALES = "demo.sales";
export const HEAD_OF_SALES = "demo.head_of_sales";
export const ACCOUNTANT = "demo.accountant";
export const STAFF = "demo.sample_delivery_staff";
export const HEAD = "demo.head_of_chemistry";
export const TESTER = "demo.tester";
export const LAB_HEAD = "demo.lab_head";
export const SUBCONTRACTOR = "demo.subcontractor";
export const ADMIN = "demo.administrator";
export const REPORT = "medilab.test.report";
export const ACTIONS = ".o_form_view .o_statusbar_buttons";
export const LEAD = "sol_demo.demo_test_parameter_lead";
export const LEAD_WAYS = SUBCONTRACTED.lead;

// A record's fields as the administrator reads them.
export const readAs = (record, fields) => callAs(ADMIN, record.model, "read", [[record.id], fields]).its(0, { log: false });

// The order lines Sales priced, without the advance lines.
function pricedLines(order) {
  return callAs(SALES, "sale.order.line", "search", [
    [
      ["order_id", "=", order.id],
      ["linked_line_id", "=", false],
      ["display_type", "=", false],
    ],
  ]);
}

// Sales records the order's one sample of bottled water and puts every priced line on it.
export const addBottledWater = helper("addBottledWater", function addBottledWater(order) {
  return refAs(SALES, "sol_demo.demo_sample_type_bottled_water").then(({ id: sampleTypeId }) =>
    callAs(SALES, "medilab.order.sample", "create", [
      { order_id: order.id, customer_sample_name: `Bottled water ${order.id}`, sample_type_id: sampleTypeId, physical_state: "liquid" },
    ]).then((sampleId) => pricedLines(order).then((ids) => callAs(SALES, "sale.order.line", "write", [ids, { sample_id: sampleId, sample_type_id: sampleTypeId }]))),
  );
});

// A claimed portal order for one bottled water sample, whose quotation Sales sent: with a full advance paid by `method`,
// or without an advance by the Head of Sales. `way` is the external ID of the way of testing Sales selects for lead.
export const sentQuotation = helper("sentQuotation", function sentQuotation({ customer = CUSTOMERS.nuocSach, advance = true, method = "bank_transfer", way, regulation } = {}) {
  return orderAt("claimed", { customer, advance }).then((order) => {
    if (way) {
      refAs(SALES, way).then(({ id }) => pricedLines(order).then((ids) => callAs(SALES, "sale.order.line", "write", [ids, { parameter_method_id: id }])));
    }
    if (regulation) {
      refAs(SALES, regulation).then(({ id }) =>
        callAs(SALES, "medilab.order.sample", "search", [[["order_id", "=", order.id]]]).then((ids) =>
          callAs(SALES, "medilab.order.sample", "write", [ids, { regulation_id: id }]),
        ),
      );
    }
    if (advance) {
      callAs(SALES, "sale.order", "write", [[order.id], { payment_method: method, advance_mode: "full" }]);
      callAs(SALES, "sale.order", "action_send_quotation", [[order.id]]);
    } else {
      callAs(HEAD_OF_SALES, "sale.order", "action_send_quotation", [[order.id]]);
    }
    return cy.then(() => order);
  });
});

// The test request of an order with its samples, each with its code, status and sample tests.
export const orderRequest = helper("orderRequest", function orderRequest(order) {
  const request = { model: "medilab.test.request" };
  return readAs(order, ["test_request_id"])
    .then(({ test_request_id: requestRef }) => {
      expect(requestRef, "test request of the order").to.be.an("array");
      Object.assign(request, { id: requestRef[0], code: requestRef[1] });
      return readAs(request, ["code", "status", "sample_ids"]);
    })
    .then((read) => {
      Object.assign(request, { code: read.code, status: read.status });
      return callAs(ADMIN, "medilab.sample", "read", [read.sample_ids, ["code", "status", "test_ids"]]);
    })
    .then((samples) => {
      request.samples = samples.map(requestSample);
      return request;
    });
});

// A sample of a test request as `orderRequest` yields it, with its lead tests.
function requestSample(sample) {
  return {
    model: "medilab.sample",
    id: sample.id,
    code: sample.code,
    status: sample.status,
    tests: sample.test_ids.map((id) => ({ model: "medilab.sample.test", id, kind: "lead" })),
  };
}

// A portal order for lead whose full advance the customer paid by bank transfer and the accountant verified, and which
// Sales confirmed. Yields `{ order, request }`.
export const confirmedOrder = helper("confirmedOrder", function confirmedOrder(options = {}) {
  return sentQuotation(options).then((order) => {
    payAdvance(order, options.customer || CUSTOMERS.nuocSach);
    callAs(SALES, "sale.order", "action_confirm_order", [[order.id]]);
    return orderRequest(order).then((request) => ({ order, request }));
  });
});

// Sample delivery staff receive the sample in good condition, the customer signs its handover record, staff print its
// label and each department that tests it scans the label.
export const receiveAndHandOver = helper("receiveAndHandOver", function receiveAndHandOver(request, sample) {
  receiveAs(STAFF, [sample.id], "good", { storage: "Tủ lạnh 2" });
  signedRecord(request, sample);
  callAs(STAFF, "medilab.test.request", "action_print_labels", [[request.id]]);
  return receiveInDepartments(sample);
});

// The status of each record, as the administrator reads them.
export const statuses = (model, ids) => callAs(ADMIN, model, "read", [ids, ["status"]]).then((rows) => rows.map((row) => row.status));

// The head of department assigns the open testing tasks of the tests to the tester.
export const assignTests = helper("assignTests", function assignTests(tests) {
  return openTestingTasks(tests.map((test) => test.id)).then((tasks) => {
    expect(tasks, "open testing tasks").to.have.length(tests.length);
    return assignToTester(tasks);
  });
});

// The head of department approves the proposed booking of a test and the tester starts it. Yields the booking.
export const bookAndStart = helper("bookAndStart", function bookAndStart(test) {
  return book(test).then((booking) => {
    expect(booking, "booking given a slot").to.include({ status: "scheduled" });
    callAs(TESTER, "medilab.machine.booking", "action_start", [[booking.id]]);
    return cy.wrap(booking, { log: false });
  });
});

// The tester enters a result of the test and sends it for approval. Yields the result.
export const sendResult = helper("sendResult", function sendResult(test, value = 0.004) {
  return callAs(TESTER, "medilab.test.result", "create", [{ sample_test_id: test.id, value }]).then((id) => {
    callAs(TESTER, "medilab.test.result", "action_sign", [[id]]);
    return cy.wrap({ model: "medilab.test.result", id }, { log: false });
  });
});

// The head of department approves a result sent for approval.
export const approveResult = helper("approveResult", function approveResult(result) {
  return callAs(HEAD, "medilab.test.result", "action_sign", [[result.id]]);
});

// Every test of the sample is assigned to the tester, booked, started, given a result and approved by the head.
export const testAndApprove = helper("testAndApprove", function testAndApprove(sample) {
  assignTests(sample.tests);
  const results = [];
  sample.tests.forEach((test) => {
    bookAndStart(test);
    sendResult(test).then((result) => {
      results.push(result);
      approveResult(result);
    });
  });
  return cy.then(() => results);
});

// The draft report of a test request, as the lab head finds it.
export const draftReportOf = helper("draftReportOf", function draftReportOf(request) {
  return callAs(LAB_HEAD, REPORT, "search", [[["request_id", "=", request.id]]]).then((ids) => {
    expect(ids, "report of the request").to.have.length(1);
    return { model: REPORT, id: ids[0] };
  });
});

// The open signing task of the lab head for a report.
export const signingTasks = helper("signingTasks", function signingTasks(report) {
  return callAs(ADMIN, "medilab.task", "search_read", [
    [
      ["document_model", "=", REPORT],
      ["document_id", "=", report.id],
      ["status", "not in", ["done", "cancelled"]],
    ],
  ], { fields: ["id", "assignee_id"] });
});

// The PDF MediLab prepared for the lab head's review of a draft report, once its job has run.
export function preparedPdf(report) {
  return reviewPdf(report).then((candidate) => {
    expect(candidate, "the PDF MediLab prepared for the lab head's review").to.have.property("id");
    return candidate;
  });
}

// The lab head opens the draft report, reviews the PDF MediLab prepared and signs it, which issues it.
export function labHeadIssues(report) {
  let prepared;
  preparedPdf(report).then((candidate) => {
    prepared = candidate;
  });
  cy.signInAs("lab_head");
  cy.openRecord(report);
  reviewPdfDownload(report);
  cy.signRecord("action_request_sign", { confirm: true });
  cy.get(`${ACTIONS} button[name=action_request_sign]`).should("not.exist");
  return cy.then(() => cy.wrap(prepared, { log: false }));
}

// The message MediLab raised for a report by its event, `issued` or `delivered`, with the partners it notified.
export function reportMessages(report, event) {
  return callAs(ADMIN, "mail.message", "search_read", [[["notification_key", "=", `test_report:${report.id}:${event}`]]], {
    fields: ["subject", "attachment_ids", "notification_ids"],
  }).then((messages) =>
    callAs(ADMIN, "mail.notification", "search_read", [[["mail_message_id", "in", messages.map(({ id }) => id)]]], {
      fields: ["res_partner_id"],
    }).then((notifications) => ({ messages, partners: notifications.map(({ res_partner_id: [id] }) => id) })),
  );
}

// Sales records a cash payment of the amount still owed on the order's current payment request.
export const recordCash = helper("recordCash", function recordCash(order) {
  return readAs(order, ["payment_request_id"])
    .then(({ payment_request_id: [requestId] }) => callAs(SALES, "medilab.payment.request", "read", [[requestId], ["remaining_amount"]]))
    .then(([request]) => callAs(SALES, "medilab.payment.collection", "create", [{ order_id: order.id, amount: request.remaining_amount, method: "cash" }]))
    .then((wizard) => callAs(SALES, "medilab.payment.collection", "action_record", [[wizard]]));
});

// The accountant confirms the pending payments of the order's current payment request.
export const confirmPayments = helper("confirmPayments", function confirmPayments(order) {
  return readAs(order, ["payment_request_id"])
    .then(({ payment_request_id: [requestId] }) =>
      callAs(ACCOUNTANT, "account.payment", "search", [
        [
          ["payment_request_id", "=", requestId],
          ["state", "=", "draft"],
        ],
      ]),
    )
    .then((ids) => {
      expect(ids, "pending payments").to.have.length(1);
      return callAs(ACCOUNTANT, "account.payment", "action_post", [ids]);
    });
});

// Sales creates an order for Nước Uống Sạch at the counter on the order form: lead, collected tomorrow, on one sample of
// bottled water. Yields the order.
export function counterOrder() {
  cy.signInAs("sales");
  newRecord("/odoo/lab-orders");
  pick("customer_id", "Công ty TNHH Nước Uống Sạch");
  pick("partner_id", "Phạm Thị Hoa");
  cy.get(".o_field_widget[name=expected_collection_date] input").type(`${pickupDay("en-GB")}{enter}`);
  openTab("order_lines");
  cy.get(".o_field_widget[name=product_line_ids] .o_field_x2many_list_row_add button").first().click();
  pick("product_template_id", "Chì (Pb)");
  save();
  return cy.location("pathname").then((path) => {
    const order = { model: "sale.order", id: Number(path.split("/").pop()) };
    return addBottledWater(order).then(() => order);
  });
}

// The head of department puts outsourced tests in a new dispatch to the subcontractor of lead's subcontracted way,
// carried by sample delivery staff. Yields the dispatch.
export const newDispatch = helper("newDispatch", function newDispatch(tests) {
  return refAs(HEAD, LEAD_WAYS.way)
    .then(({ id }) => callAs(HEAD, "medilab.parameter.method", "read", [[id], ["subcontractor_id"]]))
    .then(([way]) =>
      refAs(HEAD, "sol_demo.demo_person_sample_delivery_staff").then((courier) =>
        callAs(HEAD, "medilab.subcontract.dispatch", "create", [
          {
            subcontractor_id: way.subcontractor_id[0],
            sample_test_ids: [[6, 0, tests.map((test) => test.id)]],
            courier_id: courier.id,
            expected_date: inDays(7),
          },
        ]),
      ),
    )
    .then((id) => ({ model: "medilab.subcontract.dispatch", id }));
});

// Sample delivery staff take the dispatch and carry it themselves.
export const handOver = helper("handOver", function handOver(dispatch) {
  return callAs(STAFF, "medilab.subcontract.dispatch.handover", "create", [{ dispatch_id: dispatch.id }]).then((wizard) =>
    callAs(STAFF, "medilab.subcontract.dispatch.handover", "action_hand_over", [[wizard]]),
  );
});

// Sample delivery staff claim the collection task asking for the sample again, collect it and record the bottle received.
export const collectAgain = helper("collectAgain", function collectAgain(sample) {
  return callAs(STAFF, "medilab.task", "search", [
    [
      ["name", "=", `Collect ${sample.code} again`],
      ["status", "not in", ["done", "cancelled"]],
    ],
  ])
    .then((tasks) => {
      expect(tasks, "collection task of the sample").to.have.length(1);
      callAs(STAFF, "medilab.task", "action_claim", [tasks]);
      return refAs(STAFF, BOTTLE);
    })
    .then(({ id }) => callAs(STAFF, "medilab.sample", "action_receive_more", [[sample.id], 1, id]));
});
