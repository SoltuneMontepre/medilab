import { callAs, refAs } from "../../../support/odoo";
import { receiveAs, receiveInDepartments } from "../../../support/reception";
import { confirmedRequest } from "../wf-01-order-to-test-request/setup";

const RECEPTION = "demo.sample_delivery_staff";
const HEAD = "demo.head_of_chemistry";
export const LAB_HEAD = "demo.lab_head";
export const ADMINISTRATOR = "demo.administrator";
export const TESTER = "demo.tester";

// What the tester measured for lead, in mg/L.
export const LEAD_VALUE = 0.008;

// The chain that signs results: the tester, then the head of department.
export const RESULT_CHAIN = "sol_demo.demo_approval_chain_test_result_signing";
// The chain that signs the change requests of results: the lab head alone.
export const CHANGE_CHAIN = "sol_demo.demo_approval_chain_test_result_change_request";
// The level a test adds after the last level of a chain, so a document that level signed is still in its process.
export const FINAL_LEVEL = "Final approval";

// A confirmed request of Nước Uống Sạch with one domestic water sample tested for the parameter, ordered and confirmed
// as WF-01 does, received in good condition and whose testing task the head of department assigned to the tester. The
// sample is named `name` and, when `regulation` gives one by its XML ID, compared with that regulation. Yields the ids of
// its sample test and request.
export function assignedTest(parameterId, { name, regulation } = {}) {
  const ids = {};
  refAs(HEAD, "sol_demo.demo_person_tester").then(({ id }) => (ids.tester = id));
  return confirmedRequest({
    customer: "sol_demo.demo_customer_nuoc_sach",
    samples: [{ name, sampleType: "sol_demo.demo_sample_type_domestic_water", regulation, tests: [{ parameter: parameterId }] }],
  })
    .then((request) => {
      ids.request = request.id;
      return callAs(RECEPTION, "medilab.sample", "search_read", [[["request_id", "=", request.id]]], { fields: ["code", "test_ids"] });
    })
    .then(([sample]) => {
      ids.test = sample.test_ids[0];
      receiveAs(RECEPTION, [sample.id], "good", { count: 2 });
      receiveInDepartments(sample);
      return callAs(HEAD, "medilab.task", "search", [
        [
          ["document_model", "=", "medilab.sample.test"],
          ["document_id", "=", ids.test],
        ],
      ]);
    })
    .then((tasks) => {
      ids.tasks = tasks;
      // The Lab Head authorizes the tester for a parameter the demo data does not authorize them for.
      const authorization = [
        ["person_id", "=", ids.tester],
        ["parameter_id", "=", parameterId],
      ];
      return callAs(LAB_HEAD, "medilab.parameter.authorization", "search_count", [authorization]);
    })
    .then((count) => count || callAs(LAB_HEAD, "medilab.parameter.authorization", "create", [{ person_id: ids.tester, parameter_id: parameterId }]))
    .then(() => {
      const context = { active_ids: ids.tasks };
      return callAs(HEAD, "medilab.task.reassign", "create", [{ assignee_id: ids.tester }], { context }).then((wizard) =>
        callAs(HEAD, "medilab.task.reassign", "action_confirm", [[wizard]], { context }),
      );
    })
    .then(() => ({ test: ids.test, request: ids.request }));
}

// A result the tester entered for lead and sent, which signs the chain's first level. Testing belongs to WF-03.
// Yields `{ model, id, request }`.
export function sentResult() {
  let request;
  return refAs(RECEPTION, "sol_demo.demo_test_parameter_lead")
    .then(({ id }) => assignedTest(id, { name: "Nước sinh hoạt lô 1109" }))
    .then((assigned) => {
      request = assigned.request;
      return callAs(TESTER, "medilab.test.result", "create", [{ sample_test_id: assigned.test, value: LEAD_VALUE, value_decimals: 3 }]);
    })
    .then((id) => {
      callAs(TESTER, "medilab.test.result", "action_sign", [[id]]);
      return cy.wrap({ model: "medilab.test.result", id, request });
    });
}

// The sent result once the head of department signed it, in the status `status`. Yields `{ model, id, request }`.
function headSigned(status) {
  return sentResult().then((result) => {
    callAs(HEAD, "medilab.test.result", "action_sign", [[result.id]]);
    callAs(HEAD, "medilab.test.result", "read", [[result.id], ["status"]])
      .its("0.status")
      .should("eq", status);
    return cy.wrap(result);
  });
}

// A completed result: the tester sent it and the head of department approved it. Approving belongs to WF-04.
// Yields `{ model, id, request }`.
export function approvedResult() {
  return headSigned("approved");
}

// A result still in its process: the tester sent it and the head of department signed it, and it waits for the level
// `addFinalLevel` added. Yields `{ model, id, request }`.
export function signedResult() {
  return headSigned("requested");
}

// Adds a last level, held by the role with the XML ID `role`, to the chain with the XML ID `chain`, by default the chain
// of results.
export function addFinalLevel(role = "sol_demo.demo_role_lab_head", chain = RESULT_CHAIN) {
  const ids = {};
  refAs(ADMINISTRATOR, chain).then(({ id }) => (ids.chain = id));
  refAs(ADMINISTRATOR, role).then(({ id }) => (ids.role = id));
  return cy.then(() =>
    callAs(ADMINISTRATOR, "medilab.approval.level", "create", [
      { chain_id: ids.chain, sequence: 30, name: FINAL_LEVEL, role_id: ids.role, can_reject: false },
    ]),
  );
}

// Removes the level a test added to the chain with the XML ID `chain`, by default the chain of results, which every
// other document is signed without; a level that documents signed at is archived.
export function removeFinalLevel(chain = RESULT_CHAIN) {
  return refAs(ADMINISTRATOR, chain)
    .then(({ id }) =>
      callAs(ADMINISTRATOR, "medilab.approval.level", "search", [
        [
          ["chain_id", "=", id],
          ["name", "=", FINAL_LEVEL],
        ],
      ]),
    )
    .then((levels) => levels.length && callAs(ADMINISTRATOR, "medilab.approval.level", "unlink", [levels]));
}

// The demo report issued and sent to the customer by email. A new report is signed only after its PDF is prepared through ONLYOFFICE, which the
// browser tests run without; issuing belongs to WF-06. Yields `{ model, id, code }`.
export function issuedReport() {
  return refAs(LAB_HEAD, "sol_demo.demo_test_report_by_email").then(({ model, id }) =>
    callAs(LAB_HEAD, model, "read", [[id], ["status", "code"]]).then(([report]) => {
      expect(report.status, "report sent to the customer").to.equal("delivered");
      return { model, id, code: report.code };
    }),
  );
}

// A change request the tester raised on a result through its Request a Change dialog. Yields `{ model, id }`.
export function requestedChange(result, requestedChange, reason) {
  return callAs(TESTER, "medilab.change.request.raise", "create", [
    { document_model: result.model, document_id: result.id, requested_change: requestedChange, reason },
  ])
    .then((wizard) => callAs(TESTER, "medilab.change.request.raise", "action_raise", [[wizard]]))
    .then((action) => ({ model: "medilab.change.request", id: action.res_id }));
}

// The signatures of a document, oldest first, as the administrator reads them.
export function signatures(document) {
  return callAs(
    ADMINISTRATOR,
    "medilab.signature",
    "search_read",
    [
      [
        ["document_model", "=", document.model],
        ["document_id", "=", document.id],
      ],
    ],
    { fields: ["level_name", "decision", "withdrawn_at", "document_version"], order: "id" },
  );
}

// The code of a record, such as YCTD.2026.0001 for a change request, as the administrator reads it.
export function codeOf(record) {
  return callAs(ADMINISTRATOR, record.model, "read", [[record.id], ["code"]]).its("0.code");
}

// The tasks that ask for a change request's signatures, oldest first, as the administrator reads them.
export function approvalTasks(request) {
  return callAs(
    ADMINISTRATOR,
    "medilab.task",
    "search_read",
    [
      [
        ["document_model", "=", request.model],
        ["document_id", "=", request.id],
      ],
    ],
    { fields: ["name", "status", "role_id", "assignee_id", "test_request_id", "create_date", "deadline"], order: "id" },
  );
}

// The ids of the requested change requests the login may sign now, which their operations board links to.
export function changeRequestsToSign(login) {
  return callAs(login, "medilab.change.request", "search_read", [[["status", "=", "requested"]]], { fields: ["approval_can_sign"] }).then(
    (requests) => requests.filter((request) => request.approval_can_sign).map((request) => request.id),
  );
}

// The address of a report's verification page, which the QR code on its PDF opens.
export function verificationPath(report) {
  return callAs(ADMINISTRATOR, report.model, "read", [[report.id], ["verification_token"]]).then(([read]) => `/verify/${read.verification_token}`);
}
