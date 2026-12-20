import { callAs, refAs } from "../../../support/odoo";
import { receiveAs, receiveInDepartments } from "../../../support/reception";
import { helper } from "../../../support/steps";
import { confirmedRequest } from "../wf-01-order-to-test-request/setup";

export const STAFF = "demo.sample_delivery_staff";
export const LAB_HEAD = "demo.lab_head";
export const HEAD = "demo.head_of_chemistry";
const TESTER = "demo.tester";

export const PARAMETERS = {
  lead: "sol_demo.demo_test_parameter_lead",
  cadmium: "sol_demo.demo_test_parameter_cadmium",
  ph: "sol_demo.demo_test_parameter_ph",
  coliforms: "sol_demo.demo_test_parameter_coliforms",
};

// A passing value of each parameter, within QCVN 01-1:2024/BYT.
const PASSING = { [PARAMETERS.lead]: 0.004, [PARAMETERS.cadmium]: 0.001, [PARAMETERS.ph]: 7.2, [PARAMETERS.coliforms]: 0 };

// Resolves external IDs as the administrator into `{ xmlId: id }`.
function refs(xmlIds) {
  const ids = {};
  for (const xmlId of xmlIds) {
    refAs("demo.administrator", xmlId).then(({ id }) => (ids[xmlId] = id));
  }
  return cy.wrap(ids);
}

// The open testing tasks of the sample tests.
export const testingTasks = (tests) =>
  callAs(HEAD, "medilab.task", "search", [
    [
      ["document_model", "=", "medilab.sample.test"],
      ["document_id", "in", tests],
      ["status", "not in", ["done", "cancelled"]],
    ],
  ]);

// The head of department gives the tasks to the tester through the Reassign dialog.
export const assignToTester = helper("assignToTester", function assignToTester(tasks) {
  const context = { active_ids: tasks };
  return refAs(HEAD, "sol_demo.demo_person_tester")
    .then((tester) => callAs(HEAD, "medilab.task.reassign", "create", [{ assignee_id: tester.id }], { context }))
    .then((wizard) => callAs(HEAD, "medilab.task.reassign", "action_confirm", [[wizard]], { context }));
});

// Receives the samples of a test request and has the head of department give their testing tasks to the tester.
export const receiveRequest = helper("receiveRequest", function receiveRequest(requestId) {
  let tests;
  return callAs(STAFF, "medilab.test.request", "read", [[requestId], ["sample_ids"]])
    .then(([request]) => {
      receiveAs(STAFF, request.sample_ids, "good", { count: 2 });
      return callAs(STAFF, "medilab.sample", "read", [request.sample_ids, ["code", "test_ids"]]);
    })
    .then((samples) => {
      samples.forEach((sample) => receiveInDepartments(sample));
      tests = samples.flatMap((sample) => sample.test_ids);
      return testingTasks(tests);
    })
    .then((tasks) => assignToTester(tasks))
    .then(() => tests);
});

// The tester enters and signs a passing result of the test, assessed as passing only when it is in the requested
// comparison; the head of department approves it.
function approvePassing(testId, value) {
  callAs(TESTER, "medilab.test.result", "create", [{ sample_test_id: testId, value }]).then((result) =>
    callAs(TESTER, "medilab.test.result", "read", [[result], ["comparison_requested"]]).then(([read]) => {
      if (read.comparison_requested) {
        callAs(TESTER, "medilab.test.result", "write", [[result], { conclusion: "pass" }]);
      }
      callAs(TESTER, "medilab.test.result", "action_sign", [[result]]);
      callAs(HEAD, "medilab.test.result", "action_sign", [[result]]);
    }),
  );
}

// The tester enters and signs a passing result of each test; the head of department approves it.
export const approveTests = helper("approveTests", function approveTests(testIds, cancelled = []) {
  return refs(Object.values(PARAMETERS)).then((ids) =>
    callAs(TESTER, "medilab.sample.test", "read", [testIds, ["parameter_id"]]).then((tests) => {
      for (const test of tests) {
        const parameter = Object.keys(PASSING).find((xmlId) => ids[xmlId] === test.parameter_id[0]);
        if (cancelled.includes(test.id)) {
          callAs(HEAD, "medilab.sample.test", "action_cancel", [[test.id], "Too little sample was left after the lead digestion."]);
          continue;
        }
        approvePassing(test.id, PASSING[parameter]);
      }
    }),
  );
});

// A test request of Nước Uống Sạch whose results are all approved, with its draft report, as `{ request, report }`.
// `samples` lists the parameters of each domestic water sample; `cancel` names parameters whose test the head of
// department cancels instead. MediLab then prepares the report's PDF in the background; `reviewPdf` waits for it.
export const draftReport = helper("draftReport", function draftReport({ samples = [[PARAMETERS.lead, PARAMETERS.cadmium]], cancel = [] } = {}) {
  let ids;
  let requestId;
  let tests;
  return refs(Object.values(PARAMETERS))
    .then((found) => {
      ids = found;
      return confirmedRequest({
        customer: "sol_demo.demo_customer_nuoc_sach",
        samples: samples.map((parameters, index) => ({
          name: `Nước sinh hoạt ${index + 1}`,
          sampleType: "sol_demo.demo_sample_type_domestic_water",
          regulation: "sol_demo.demo_regulation_qcvn_01_1_2024",
          tests: parameters.map((parameter) => ({ parameter })),
        })),
      });
    })
    .then((request) => {
      requestId = request.id;
      return receiveRequest(requestId);
    })
    .then((received) => {
      tests = received;
      return callAs(HEAD, "medilab.sample.test", "read", [tests, ["parameter_id"]]);
    })
    .then((read) => {
      const cancelled = read.filter((test) => cancel.some((xmlId) => ids[xmlId] === test.parameter_id[0])).map((test) => test.id);
      return approveTests(tests, cancelled);
    })
    .then(() => callAs(LAB_HEAD, "medilab.test.report", "search", [[["request_id", "=", requestId]]]))
    .then(([reportId]) => ({
      request: { model: "medilab.test.request", id: requestId },
      report: { model: "medilab.test.report", id: reportId },
    }));
});

export const ADMIN = "demo.administrator";

export const REPORT = "medilab.test.report";
export const DELIVERY_START = "medilab.test.report.delivery.start";

// Who starts the delivery of an issued report as Sales do: the head of Sales, who edits every order, or sample
// delivery staff for a request without an order.
export const deliveryStarter = (report) =>
  callAs(ADMIN, REPORT, "read", [[report.id], ["request_id"]])
    .then(([{ request_id: [requestId] }]) => callAs(ADMIN, "sale.order", "search", [[["test_request_id", "=", requestId]]]))
    .then((orders) => (orders.length ? "demo.head_of_sales" : STAFF));

// Sample delivery staff claim the open posting task of a report.
export const claimPosting = (report) =>
  callAs(ADMIN, "medilab.task", "search", [
    [
      ["document_model", "=", REPORT],
      ["document_id", "=", report.id],
      ["action", "=", "post"],
      ["status", "=", "open"],
    ],
  ]).then((tasks) => tasks.length && callAs(STAFF, "medilab.task", "action_claim", [tasks]));

// The delivery of an issued report is started the way the request agreed, or by `method`, through the dialog of the
// Start report delivery button. Sample delivery staff claim the posting task of a postal delivery.
export const startDelivery = helper("startDelivery", function startDelivery(report, method) {
  return deliveryStarter(report)
    .then((starter) =>
      callAs(starter, DELIVERY_START, "create", [method ? { delivery_method: method } : {}], { context: { default_report_id: report.id } }).then((id) =>
        callAs(starter, DELIVERY_START, "action_start", [[id]]),
      ),
    )
    .then(() => claimPosting(report));
});

// The demo's issued reports: in English and delivered by e-mail, in Vietnamese and digitally signed for delivery by
// post, and bilingual as the replacement of a report delivered in person. A new report is never issued in the browser
// tests.
export const BY_EMAIL = "sol_demo.demo_test_report_by_email";
export const BY_POST = "sol_demo.demo_test_report_by_post";
export const HANDED_OVER = "sol_demo.demo_test_report_handed_over";
export const REISSUED = "sol_demo.demo_test_report_reissued";

// The PDF MediLab prepared for the review of a draft report, once its job has run. The job runs every minute and is
// woken when a report is drafted; it holds the report while it prepares the PDF.
export const reviewPdf = helper("reviewPdf", function reviewPdf(report) {
  const waitFor = (tries) =>
    callAs(
      ADMIN,
      "medilab.test.report.candidate",
      "search_read",
      [
        [
          ["report_id", "=", report.id],
          ["status", "=", "review"],
        ],
      ],
      { fields: ["origin", "report_number"] },
    ).then(([candidate]) => (candidate || tries <= 1 ? candidate : cy.wait(1500).then(() => waitFor(tries - 1))));
  return waitFor(60).then((candidate) => {
    expect(candidate, "the PDF prepared for review").to.exist;
    return candidate;
  });
});

// The lab head's Review PDF on the open report opens one window with the prepared PDF, from where they sign or reject
// the report. Yields the address the window shows the PDF from.
export function reviewPdfWindow() {
  cy.get(".o_form_view .o_statusbar_buttons button[name=action_open_candidate]:visible").should("have.length", 1).click();
  cy.get(".modal:visible .modal-footer button[name=action_reject]").should("exist");
  return cy
    .get(".modal:visible .o_field_widget[name=pdf] iframe")
    .invoke("attr", "src")
    .then((src) => {
      const file = new URL(src, "http://localhost").searchParams.get("file");
      expect(file, "the PDF of the review").to.contain("model=medilab.test.report.review").and.to.contain("field=pdf");
      cy.request(file).its("headers.content-type").should("contain", "application/pdf");
      return cy.wrap(file, { log: false });
    });
}

// The body of the rendered report, as the signed-in user prints it.
export const reportHtml = (report) => cy.request(`/report/html/sol_laboratory.report_test_report/${report.id}`).then(({ body }) => body.split("<main")[1]);

// Demo people's names, in the order of their external IDs.
export const personNames = (...xmlIds) =>
  callAs(
    ADMIN,
    "ir.model.data",
    "search_read",
    [
      [
        ["module", "=", "sol_demo"],
        ["name", "in", xmlIds.map((xmlId) => xmlId.split(".")[1])],
      ],
    ],
    {
      fields: ["name", "res_id"],
    },
  )
    .then((rows) =>
      callAs(ADMIN, "medilab.person", "read", [xmlIds.map((xmlId) => rows.find((row) => `sol_demo.${row.name}` === xmlId).res_id), ["name"]]),
    )
    .then((people) => people.map((person) => person.name));
