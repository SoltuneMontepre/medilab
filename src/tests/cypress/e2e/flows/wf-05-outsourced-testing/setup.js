import { callAs, portalPostAs, refAs } from "../../../support/odoo";
import { receiveAs, receiveInDepartments } from "../../../support/reception";
import { helper } from "../../../support/steps";
import { orderAt, payAdvance, unlockOutsideAccreditation } from "../wf-01-order-to-test-request/setup";

const RECEPTION = "demo.sample_delivery_staff";
const SALES = "demo.sales";
const HEAD = "demo.head_of_chemistry";
export const TESTER = "demo.tester";
const SUBCONTRACTOR = "demo.subcontractor";
export const ADMINISTRATOR = "demo.administrator";

// Parameters that sol_demo seeds with a subcontracted way of testing: lead and cadmium by Công ty TNHH Môi trường Khoa
// học & Công nghệ Giang Sơn, whose person signs in as demo.subcontractor, and chlorpyrifos by Công ty TNHH Eurofins Sắc
// Ký Hải Đăng. All are tested in-house by Chemistry.
export const PARAMETERS = {
  // Lead is tested in-house on atomic absorption spectrometers, and by Giang Sơn with the same method.
  lead: {
    parameter: "sol_demo.demo_test_parameter_lead",
    way: "sol_demo.demo_parameter_method_lead_aas_subcontracted",
    inHouse: "sol_demo.demo_parameter_method_lead_aas",
    sameMethod: "sol_demo.demo_parameter_method_lead_aas",
    sampleType: "sol_demo.demo_sample_type_domestic_water",
    state: "liquid",
  },
  // Cadmium is tested in-house by ICP-OES and GF-AAS, and by Giang Sơn by ICP-OES.
  cadmium: {
    parameter: "sol_demo.demo_test_parameter_cadmium",
    way: "sol_demo.demo_parameter_method_cadmium_subcontracted",
    inHouse: "sol_demo.demo_parameter_method_cadmium_aas",
    // Chemistry's way with the method of Giang Sơn's way, ICP-OES.
    sameMethod: "sol_demo.demo_parameter_method_cadmium_icpoes",
    sampleType: "sol_demo.demo_sample_type_domestic_water",
    state: "liquid",
  },
  chlorpyrifos: {
    parameter: "sol_demo.demo_test_parameter_chlorpyrifos",
    way: "sol_demo.demo_parameter_method_chlorpyrifos_ug",
    sameMethod: "sol_demo.demo_parameter_method_chlorpyrifos_quechers",
    sampleType: "sol_demo.demo_sample_type_cabbage",
    state: "solid",
  },
};

export const ACTIONS = ".o_form_view .o_statusbar_buttons";
export const REASON = "Máy AAS đang sửa, khách hàng cần kết quả cadmi trước hạn.";

// Opens the outsource dialog of the sample test form shown.
export function openOutsource() {
  cy.contains(`${ACTIONS} button:visible`, "Outsource").click();
  return cy.get(".modal:visible");
}

// The subcontractor sol_demo seeds archived, which an external ID does not resolve to.
export const archivedSubcontractor = helper("archivedSubcontractor", function archivedSubcontractor() {
  return callAs(ADMINISTRATOR, "medilab.subcontractor", "search", [
    [
      ["active", "=", false],
      ["accreditation_number", "=", "VILAS 278"],
    ],
  ]).then((ids) => {
    expect(ids, "archived subcontractor").to.have.length(1);
    return { model: "medilab.subcontractor", id: ids[0] };
  });
});

// Today's date in the lab's timezone plus some days, as Odoo stores a date.
export function inDays(days) {
  const today = Object.fromEntries(
    new Intl.DateTimeFormat("en-CA", {
      timeZone: "Asia/Ho_Chi_Minh",
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
    })
      .formatToParts(new Date())
      .map(({ type, value }) => [type, value]),
  );
  return new Date(Date.UTC(Number(today.year), Number(today.month) - 1, Number(today.day) + days)).toISOString().slice(0, 10);
}

export function workingDaysAfter(date, days) {
  const day = new Date(`${date}T00:00:00Z`);
  let left = days;
  while (left > 0) {
    day.setUTCDate(day.getUTCDate() + 1);
    if (![0, 6].includes(day.getUTCDay())) left -= 1;
  }
  return day.toISOString().slice(0, 10);
}

// The subcontractor of a parameter's subcontracted way of testing, as the head of department reads it.
function subcontractorOf(kind) {
  return refAs(HEAD, PARAMETERS[kind].way)
    .then(({ id }) => callAs(HEAD, "medilab.parameter.method", "read", [[id], ["subcontractor_id"]]))
    .then(([way]) => way.subcontractor_id[0]);
}

// The head of department cancels the subcontractor's draft dispatches, which a test outsourced next would otherwise
// join.
export const clearDrafts = helper("clearDrafts", function clearDrafts(kind = "cadmium") {
  return subcontractorOf(kind)
    .then((id) =>
      callAs(HEAD, "medilab.subcontract.dispatch", "search", [
        [
          ["subcontractor_id", "=", id],
          ["status", "=", "draft"],
        ],
      ]),
    )
    .then((ids) => ids.length && callAs(HEAD, "medilab.subcontract.dispatch", "action_cancel", [ids]));
});

// A time some hours from now, as Odoo stores a date and time.
function hoursFromNow(hours) {
  return new Date(Date.now() + hours * 3600000).toISOString().slice(0, 19).replace("T", " ");
}

// Sales confirms a paid order for one sample with the parameter: the sample's type, physical state and regulation, and
// the way of testing the customer accepted, as `assignedTest` takes them, and the Lab Head unlocks its test when it is
// outside the accreditation scope. Yields the order's test request.
function confirmedOrderRequest(parameter, { sampleType, state, regulation, accepted }) {
  const ids = {};
  refAs(SALES, sampleType).then(({ id }) => (ids.sampleType = id));
  if (accepted) refAs(SALES, accepted).then(({ id }) => (ids.way = id));
  return orderAt("claimed", { lines: [[parameter, 1]], sample: false })
    .then((order) => {
      ids.order = order.id;
      return callAs(SALES, "medilab.order.sample", "create", [
        {
          order_id: order.id,
          customer_sample_name: `Mẫu gửi thầu phụ ${Date.now()}`,
          sample_type_id: ids.sampleType,
          physical_state: state,
          regulation_id: regulation || false,
        },
      ]);
    })
    .then((sampleId) => {
      ids.sample = sampleId;
      return callAs(SALES, "sale.order", "read", [[ids.order], ["order_line"]]);
    })
    .then(([order]) =>
      callAs(SALES, "sale.order.line", "write", [
        order.order_line,
        { sample_id: ids.sample, sample_type_id: ids.sampleType, ...(ids.way ? { parameter_method_id: ids.way } : {}) },
      ]),
    )
    .then(() => {
      callAs(SALES, "sale.order", "write", [[ids.order], { payment_method: "bank_transfer", advance_mode: "full" }]);
      callAs(SALES, "sale.order", "action_send_quotation", [[ids.order]]);
      payAdvance({ id: ids.order });
      callAs(SALES, "sale.order", "action_confirm_order", [[ids.order]]);
      return callAs(SALES, "sale.order", "read", [[ids.order], ["test_request_id"]]);
    })
    .then(([order]) => unlockOutsideAccreditation(order.test_request_id[0]).then(() => order.test_request_id[0]));
}

// A sample test of a received sample, from a confirmed order, whose testing task the head of department assigned to the
// tester. The head promises its results `days` from today: with none, its due date has passed, so no machine can
// finish it and the scheduler suggests outsourcing it. `sample` can give another sample type and physical state, and a
// regulation to compare the sample with, as external IDs; the regulation can also be a `{ model, id }`. `accepted` is
// the external ID of the way of testing the customer accepted on the quotation, which the test keeps to; without it,
// the in-house way with the method of the parameter's subcontracted way, so the test can be outsourced.
export const assignedTest = helper("assignedTest", function assignedTest(kind = "cadmium", { days = 0, sample = {}, accepted } = {}) {
  const { parameter, sampleType, state } = { ...PARAMETERS[kind], ...sample };
  const test = { model: "medilab.sample.test", kind };
  const ids = { regulation: false };
  if (typeof sample.regulation === "string") refAs(SALES, sample.regulation).then(({ id }) => (ids.regulation = id));
  else if (sample.regulation) ids.regulation = sample.regulation.id;
  refAs(HEAD, "sol_demo.demo_person_tester").then(({ id }) => (ids.tester = id));
  const way = accepted || PARAMETERS[kind].sameMethod;
  cy.then(() => confirmedOrderRequest(parameter, { sampleType, state, regulation: ids.regulation, accepted: way }))
    .then((requestId) => {
      ids.request = requestId;
      return callAs(ADMINISTRATOR, "medilab.test.request", "read", [[requestId], ["customer_id"]]);
    })
    .then(([request]) => {
      test.customerName = request.customer_id[1];
      return callAs(RECEPTION, "medilab.sample", "search_read", [[["request_id", "=", ids.request]]], {
        fields: ["code", "customer_sample_name", "test_ids"],
      });
    })
    .then(([sample]) => {
      Object.assign(test, { id: sample.test_ids[0], code: sample.code, sampleName: sample.customer_sample_name });
      ids.sample = sample;
      // The head sets the due date before the sample arrives, so the plan weighs it once the tester is assigned. A due
      // date already passed cannot be met, so the head keeps it at risk.
      const dueDate = days ? `${inDays(days)} 16:59:59` : hoursFromNow(-1);
      return callAs(HEAD, "medilab.sample.test.due.date.change", "create", [
        { sample_test_id: test.id, due_date: dueDate, reason: "Khách hàng cần kết quả theo hạn đã hẹn." },
      ]);
    })
    .then((wizard) => callAs(HEAD, "medilab.sample.test.due.date.change", days ? "action_change" : "action_keep_at_risk", [[wizard]]))
    .then(() => {
      receiveAs(RECEPTION, [ids.sample.id]);
      receiveInDepartments(ids.sample);
      return callAs(ADMINISTRATOR, "medilab.task", "search", [
        [
          ["document_model", "=", test.model],
          ["document_id", "=", test.id],
        ],
      ]);
    })
    .then((tasks) => {
      ids.context = { active_ids: tasks };
      return callAs(HEAD, "medilab.task.reassign", "create", [{ assignee_id: ids.tester }], { context: ids.context });
    })
    .then((wizard) => callAs(HEAD, "medilab.task.reassign", "action_confirm", [[wizard]], { context: ids.context }));
  return cy.then(() => test);
});

// A sample test the scheduler suggests outsourcing, whose customer accepted the in-house way with the method of the
// subcontractor's way; `sample` changes its sample as `assignedTest` takes it.
export const suggestedTest = helper("suggestedTest", function suggestedTest(kind = "cadmium", sample = {}) {
  return assignedTest(kind, { sample, accepted: PARAMETERS[kind].sameMethod }).then((test) =>
    callAs(HEAD, "medilab.sample.test", "read", [[test.id], ["outsourcing_suggested"]]).then(([read]) => {
      expect(read.outsourcing_suggested, "outsourcing suggested").to.be.true;
      return test;
    }),
  );
});

// The machines the scenarios put in use, which retireSpares takes out of use again.
const spares = [];

// The administrator retires the machines the scenario put in use, which returns their bookings to the plan.
export function retireSpares() {
  const ids = spares.splice(0);
  return cy.then(() => ids.length && callAs(ADMINISTRATOR, "medilab.machine", "write", [ids, { status: "retired" }]));
}

// A second ICP-OES the administrator puts in use, calibrated and standing where sol_demo's only one stands. The name
// carries the time, so a rerun on the same database starts from a machine of its own.
const spareIcpOes = helper("spareIcpOes", function spareIcpOes() {
  const stamp = Date.now();
  let link;
  return refAs(ADMINISTRATOR, "sol_demo.demo_testing_method_smeww_3120")
    .then(({ id }) =>
      callAs(ADMINISTRATOR, "medilab.machine.method", "search_read", [[["method_id", "=", id]]], {
        fields: ["machine_id", "duration_minutes"],
        limit: 1,
      }).then(([read]) => (link = { ...read, method: id })),
    )
    .then(() => callAs(ADMINISTRATOR, "medilab.machine", "read", [[link.machine_id[0]], ["location_id"]]))
    .then(([machine]) =>
      callAs(ADMINISTRATOR, "medilab.machine", "create", [
        {
          code: `ICP-OES-${stamp}`,
          name: `ICP-OES ${stamp}`,
          location_id: machine.location_id[0],
          service_ids: [[0, 0, { kind: "calibration", service_date: inDays(-30), next_due_date: inDays(300) }]],
        },
      ]),
    )
    .then((id) => {
      spares.push(id);
      return callAs(ADMINISTRATOR, "medilab.machine.method", "create", [
        { machine_id: id, method_id: link.method, duration_minutes: link.duration_minutes },
      ]);
    });
});

// A cadmium test the scheduler does not suggest outsourcing, whose customer accepted the in-house way with the method of
// Giang Sơn's way, ICP-OES. A measurement past its end holds sol_demo's only ICP-OES, so the administrator first puts
// a second one in use; `retireSpares` takes it out of use after the test.
export const unsuggestedTest = helper("unsuggestedTest", function unsuggestedTest() {
  return spareIcpOes()
    .then(() => assignedTest("cadmium", { days: 30, accepted: PARAMETERS.cadmium.sameMethod }))
    .then((test) =>
      callAs(HEAD, "medilab.sample.test", "read", [[test.id], ["outsourcing_suggested"]]).then(([read]) => {
        expect(read.outsourcing_suggested, "outsourcing suggested").to.be.false;
        return test;
      }),
    );
});

// The outsource dialog of a sample test as the head of department fills it, through the parameter's subcontracted
// way of testing, which the dialog offers first.
export const outsourceDialog = helper("outsourceDialog", function outsourceDialog(test, values = {}) {
  return refAs(HEAD, PARAMETERS[test.kind].way).then((way) =>
    callAs(HEAD, "medilab.sample.test.outsource", "create", [{ sample_test_id: test.id, parameter_method_id: way.id, ...values }]),
  );
});

// The head of department accepts the suggestion through the outsource dialog; the test waits in a draft dispatch of
// its own.
export const outsourcedTest = helper("outsourcedTest", function outsourcedTest(kind = "cadmium", sample = {}) {
  clearDrafts(kind);
  let test;
  return suggestedTest(kind, sample)
    .then((suggested) => {
      test = suggested;
      return outsourceDialog(test);
    })
    .then((wizard) => callAs(HEAD, "medilab.sample.test.outsource", "action_outsource", [[wizard]]))
    .then((action) =>
      callAs(HEAD, "medilab.subcontract.dispatch", "read", [[action.res_id], ["code"]]).then(([read]) => ({
        test,
        dispatch: { model: "medilab.subcontract.dispatch", id: action.res_id, code: read.code },
      })),
    );
});

// The head of department sends the dispatch of an outsourced test with sample delivery staff, its results expected in
// a week.
export const sentDispatch = helper("sentDispatch", function sentDispatch(kind = "cadmium", sample = {}) {
  let outsourced;
  return outsourcedTest(kind, sample)
    .then((made) => {
      outsourced = made;
      return refAs(HEAD, "sol_demo.demo_person_sample_delivery_staff");
    })
    .then((courier) => {
      callAs(HEAD, "medilab.subcontract.dispatch", "write", [[outsourced.dispatch.id], { courier_id: courier.id, expected_date: inDays(7) }]);
      return callAs(HEAD, "medilab.subcontract.dispatch", "action_send", [[outsourced.dispatch.id]]);
    })
    .then(() => outsourced);
});

// A sent dispatch whose receipt the subcontractor's person confirmed on the portal.
export const receivedDispatch = helper("receivedDispatch", function receivedDispatch(kind = "cadmium", sample = {}) {
  return sentDispatch(kind, sample).then((sent) => {
    const page = `/my/dispatches/${sent.dispatch.id}`;
    portalPostAs(SUBCONTRACTOR, page, `${page}/receive`, {});
    return cy.then(() => sent);
  });
});

// The reported result of a sample test, as the head of department reads it.
export const reportedResult = helper("reportedResult", function reportedResult(test) {
  return callAs(
    HEAD,
    "medilab.test.result",
    "search_read",
    [
      [
        ["sample_test_id", "=", test.id],
        ["is_reported", "=", true],
      ],
    ],
    { fields: ["status", "entered_by_id", "value"] },
  ).then(([result]) => ({ ...result, model: "medilab.test.result" }));
});

// The subcontractor's person enters a test's result on the portal page of its dispatch.
export const subcontractorResult = helper("subcontractorResult", function subcontractorResult({ test, dispatch }, value = "4.2") {
  const page = `/my/dispatches/${dispatch.id}`;
  portalPostAs(SUBCONTRACTOR, page, `${page}/results`, { sample_test_id: test.id, value });
  return reportedResult(test);
});

// A received dispatch whose test has the subcontractor's result waiting for the head of department's approval.
export const resultAwaitingApproval = helper("resultAwaitingApproval", function resultAwaitingApproval(kind = "cadmium", { sample = {}, value } = {}) {
  return receivedDispatch(kind, sample).then((sent) =>
    subcontractorResult(sent, value).then((result) => ({ ...sent, result })),
  );
});

// A testing method that sol_demo seeds, to make ways of testing with.
export const wayParts = helper("wayParts", function wayParts() {
  const parts = {};
  refAs(ADMINISTRATOR, "sol_demo.demo_testing_method_smeww_3120").then(({ id }) => (parts.methodId = id));
  return cy.then(() => parts);
});

// A heavy-metal parameter the administrator creates without ways of testing.
export const newParameter = helper("newParameter", function newParameter() {
  const name = `Kim loại thầu phụ ${Date.now()}`;
  return refAs(ADMINISTRATOR, "sol_demo.demo_parameter_group_heavy_metals")
    .then((group) => callAs(ADMINISTRATOR, "medilab.test.parameter", "create", [{ name, main_group_id: group.id, group_ids: [[6, 0, [group.id]]] }]))
    .then((id) => ({ model: "medilab.test.parameter", id, name }));
});

// A subcontractor the administrator records, its accreditation valid for a year.
export const newSubcontractor = helper("newSubcontractor", function newSubcontractor() {
  const name = `Phòng thử nghiệm ${Date.now()}`;
  return callAs(ADMINISTRATOR, "medilab.subcontractor", "create", [
    { name, is_company: true, accreditation_number: "VILAS 909", accreditation_expiry: inDays(365) },
  ]).then((id) => ({ model: "medilab.subcontractor", id, name }));
});

// A subcontractor the administrator records whose accreditation expired yesterday.
export const expiredSubcontractor = helper("expiredSubcontractor", function expiredSubcontractor() {
  return newSubcontractor().then((subcontractor) =>
    callAs(ADMINISTRATOR, "medilab.subcontractor", "write", [[subcontractor.id], { accreditation_expiry: inDays(-1) }]).then(() => subcontractor),
  );
});

// A date as the English back office shows it.
export function shownDate(date) {
  const [year, month, day] = date.split("-");
  return `${month}/${day}/${year}`;
}
