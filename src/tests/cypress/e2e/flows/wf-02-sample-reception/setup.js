import { callAs, refAs } from "../../../support/odoo";
import { receiveAs, signShown } from "../../../support/reception";
import { orderAt } from "../wf-01-order-to-test-request/setup";
import { helper } from "../../../support/steps";

export const STAFF = "demo.sample_delivery_staff";
const SALES = "demo.sales";

export const PARAMETERS = {
  // Tested by Chemistry.
  lead: "sol_demo.demo_test_parameter_lead",
  // Tested by Microbiology.
  coliforms: "sol_demo.demo_test_parameter_coliforms",
};

// An image as the mobile app sends a signature or a photo: PNG bytes in base64.
export const PNG = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==";

// A test request with its code and its samples, each as `{ model, id, code }`.
function readRequest(id) {
  return callAs(STAFF, "medilab.test.request", "read", [[id], ["code", "sample_ids"]]).then(([request]) =>
    callAs(STAFF, "medilab.sample", "read", [request.sample_ids, ["code"]]).then((samples) => ({
      model: "medilab.test.request",
      id,
      code: request.code,
      samples: samples.map((sample) => ({ model: "medilab.sample", id: sample.id, code: sample.code })),
    })),
  );
}

// The id of an order's test request.
function orderRequestId(order) {
  return callAs(SALES, "sale.order", "read", [[order.id], ["test_request_id"]]).then(([read]) => read.test_request_id[0]);
}

// A portal order whose advance is verified and whose balance is still open at reception; `options` go to `orderAt`.
export function orderRequest(options) {
  return orderAt("confirmed", options).then(orderRequestId).then(readRequest);
}

// The sample collection task sales start on a confirmed order, waiting in the queue of sample delivery staff, with the
// order's confirmed test request, as `{ request, task }`; the task also carries the order's name.
export function orderCollectionTask() {
  return orderAt("paid").then((order) => {
    callAs(SALES, "sale.order", "action_start_sample_collection", [[order.id]]);
    callAs(SALES, "sale.order", "read", [[order.id], ["name"]]).then(([read]) => (order.name = read.name));
    return orderRequestId(order).then((id) =>
      callAs(
        STAFF,
        "medilab.task",
        "search_read",
        [
          [
            ["document_model", "=", "medilab.test.request"],
            ["document_id", "=", id],
            ["type_id.code", "=", "sample_collection"],
            ["status", "=", "open"],
          ],
        ],
        {
          fields: ["name"],
        },
      ).then((tasks) => {
        expect(tasks, "collection tasks").to.have.length(1);
        const task = { model: "medilab.task", id: tasks[0].id, name: tasks[0].name, order: order.name };
        return readRequest(id).then((request) => ({ request, task }));
      }),
    );
  });
}

// A test request sample delivery staff create for Nước Uống Sạch: one sample of bottled water per entry of
// `samples`, each with the given parameters. Confirmed unless `confirm` is false.
export const staffRequest = helper("staffRequest", function staffRequest({ samples = [[PARAMETERS.lead]], confirm = true, expectedDate = false } = {}) {
  const refs = {};
  refAs(STAFF, "sol_demo.demo_customer_nuoc_sach").then(({ id }) => (refs.customer = id));
  refAs(STAFF, "sol_demo.demo_sample_type_bottled_water").then(({ id }) => (refs.sampleType = id));
  for (const xmlId of new Set(samples.flat())) {
    refAs(STAFF, xmlId).then(({ id }) => (refs[xmlId] = id));
  }
  return cy
    .then(() =>
      callAs(STAFF, "medilab.test.request", "create", [
        {
          customer_id: refs.customer,
          committed_date: expectedDate,
          sample_ids: samples.map((parameters, index) => [
            0,
            0,
            {
              customer_sample_name: `Nước đóng chai ${index + 1}`,
              sample_type_id: refs.sampleType,
              physical_state: "liquid",
              test_ids: parameters.map((xmlId) => [0, 0, { parameter_id: refs[xmlId] }]),
            },
          ]),
        },
      ]),
    )
    .then((id) => {
      if (confirm) {
        callAs(STAFF, "medilab.test.request", "action_confirm", [[id]]);
      }
      return readRequest(id);
    });
});

// Sample delivery staff record a sample's receipt: one bottle, stored in the fridge.
export const receive = helper("receive", function receive(sample, condition = "good", note = false) {
  return receiveAs(STAFF, [sample.id], condition, { note, storage: "Tủ lạnh 2" });
});

// A draft handover record of a sample in good condition, handed over in the packaging named, a bottle unless told
// otherwise, which sample delivery staff have the customer sign. Yields its id.
export const draftRecord = helper("draftRecord", function draftRecord(request, sample, packaging = "bottle") {
  return refAs(STAFF, "sol_demo.demo_person_sample_delivery_staff").then(({ id }) =>
    refAs(STAFF, `sol_laboratory.packaging_type_${packaging}`).then(({ id: packagingId }) =>
      callAs(STAFF, "medilab.handover.record", "create", [
        {
          request_id: request.id,
          handed_over_by_name: "Phạm Thị Hoa",
          received_by_id: id,
          sample_ids: [[0, 0, { sample_id: sample.id, packaging_type_id: packagingId, condition: "good" }]],
        },
      ]),
    ),
  );
});

// A handover record of a sample, signed by the customer.
export const signedRecord = helper("signedRecord", function signedRecord(request, sample, packaging = "bottle") {
  return draftRecord(request, sample, packaging).then((id) =>
    signShown(id, PNG).then(() => ({ model: "medilab.handover.record", id })),
  );
});

// A sample collection task of a test request, assigned to sample delivery staff by an administrator, as `{ model, id, name }`.
// A task created by hand names what to collect and opens no document.
export const collectionTask = helper("collectionTask", function collectionTask(request, values) {
  const name = `Collect ${request.code}`;
  return refAs("demo.administrator", "sol_laboratory.task_type_sample_collection")
    .then((type) =>
      refAs("demo.administrator", "sol_demo.demo_person_sample_delivery_staff").then((staff) =>
        callAs("demo.administrator", "medilab.task", "create", [{ type_id: type.id, name, assignee_id: staff.id, ...values }]),
      ),
    )
    .then((id) => ({ model: "medilab.task", id, name }));
});

// A person of a department scans the sample's label to record that the department received it; `open` opens the scan.
export function scanLabel(code, open = () => cy.visit("/odoo/action-sol_laboratory.action_medilab_sample_scan")) {
  open();
  cy.get(".modal .o_field_widget[name=code] input").type(code);
  cy.get(".modal button[name=action_confirm]").click();
}

// A time from now as Odoo stores it, in UTC.
export function inMinutes(minutes) {
  return new Date(Date.now() + minutes * 60000).toISOString().replace("T", " ").slice(0, 19);
}

// The testing tasks of a sample's tests, whoever may see them.
export const testingTasks = helper("testingTasks", function testingTasks(sample) {
  return callAs(STAFF, "medilab.sample", "read", [[sample.id], ["test_ids"]]).then(([read]) =>
    callAs(
      "demo.administrator",
      "medilab.task",
      "search_read",
      [
        [
          ["document_model", "=", "medilab.sample.test"],
          ["document_id", "in", read.test_ids],
        ],
      ],
      { fields: ["department_id", "status", "assignee_id"] },
    ),
  );
});
