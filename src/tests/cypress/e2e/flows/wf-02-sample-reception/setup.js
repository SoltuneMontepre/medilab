import { callAs, refAs } from "../../../support/odoo";
import { receiveAs, signShown } from "../../../support/reception";
import { confirmedRequest, orderAt } from "../wf-01-order-to-test-request/setup";
import { helper } from "../../../support/steps";

export const STAFF = "demo.sample_delivery_staff";
const SALES = "demo.sales";
const ADMINISTRATOR = "demo.administrator";
const REMINDER_LEAD_PARAMETER = "sol_laboratory.reminder_lead_minutes";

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
// order's confirmed test request, as `{ request, task }`; the task also carries the order's name. `appointment` is the
// collection time Sales agreed with the customer, as Odoo stores it.
export function orderCollectionTask({ appointment = false } = {}) {
  return orderAt("paid").then((order) => {
    callAs(SALES, "sale.order", "action_start_sample_collection", [[order.id], appointment]);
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

// A confirmed test request of an order of Nước Uống Sạch, which sample delivery staff receive: one sample of domestic
// water per entry of `samples`, each with the given parameters. `expectedDate` is the expected return date Sales agreed
// with the customer.
export const staffRequest = helper("staffRequest", function staffRequest({ samples = [[PARAMETERS.lead]], expectedDate = false } = {}) {
  return confirmedRequest({
    customer: "sol_demo.demo_customer_nuoc_sach",
    samples: samples.map((parameters, index) => ({
      name: `Nước sinh hoạt ${index + 1}`,
      sampleType: "sol_demo.demo_sample_type_domestic_water",
      tests: parameters.map((parameter) => ({ parameter })),
    })),
    returnDate: expectedDate,
  }).then(({ id }) => readRequest(id));
});

// The draft test request of the demo data, with its expected sample. With E-commerce every new request is confirmed
// with its order, so only the demo data holds a draft one.
export function draftRequest() {
  return refAs(STAFF, "sol_demo.demo_test_request_draft").then(({ id }) => readRequest(id));
}

// Sample delivery staff record a sample's receipt.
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


// A person of a department scans the sample's label to record that the department received it; `open` opens the scan.
export function scanLabel(code, open = () => cy.visit("/odoo/action-sol_laboratory.action_medilab_sample_scan")) {
  open();
  cy.get(".modal .o_field_widget[name=code] input").type(code);
  cy.get(".modal button[name=action_confirm]").click();
}

// A time as Odoo stores it, in UTC.
function odooTime(milliseconds) {
  return new Date(milliseconds).toISOString().replace("T", " ").slice(0, 19);
}

function fromOdooTime(stored) {
  return Date.parse(`${stored.replace(" ", "T")}Z`);
}

// The earliest appointment `minutes` from now or later where a collection of `duration` minutes keeps the travel
// buffer from the staff's other upcoming collections, as Odoo stores it; a demo collection runs from 08:00 to 10:00 in
// Vietnam.
export const freeAppointment = helper("freeAppointment", function freeAppointment(minutes, duration = 60) {
  return callAs(ADMINISTRATOR, "res.config.settings", "default_get", [["collection_travel_minutes"]]).then(({ collection_travel_minutes: travel }) =>
    callAs(
      ADMINISTRATOR,
      "medilab.task",
      "search_read",
      [
        [
          ["type_id.code", "=", "sample_collection"],
          ["assignee_id.user_id.login", "=", STAFF],
          ["status", "in", ["assigned", "in_progress"]],
          ["planned_start", "!=", false],
        ],
      ],
      { fields: ["planned_start", "planned_end"] },
    ).then((collections) => {
      const buffer = travel * 60000;
      let start = Date.now() + minutes * 60000;
      let clash = true;
      while (clash) {
        clash = collections.find((collection) => {
          const begin = fromOdooTime(collection.planned_start);
          const end = collection.planned_end ? fromOdooTime(collection.planned_end) : begin;
          return begin < start + duration * 60000 + buffer && end > start - buffer;
        });
        if (clash) {
          const end = clash.planned_end || clash.planned_start;
          start = fromOdooTime(end) + buffer + 60000;
        }
      }
      return odooTime(start);
    }),
  );
});

let storedReminderLead;

// The stored reminder lead's parameter, as `{ ids, value }`; `value` is null when none is stored.
function reminderLeadParameter() {
  return callAs(ADMINISTRATOR, "ir.config_parameter", "search_read", [[["key", "=", REMINDER_LEAD_PARAMETER]]], { fields: ["value"] }).then((stored) => ({
    ids: stored.map(({ id }) => id),
    value: stored.length ? stored[0].value : null,
  }));
}

// Stores the reminder lead as the system parameters do, or removes it for a null `value`, touching no other setting.
function storeReminderLead(value) {
  return reminderLeadParameter().then(({ ids }) => {
    if (value === null) return ids.length && callAs(ADMINISTRATOR, "ir.config_parameter", "unlink", [ids]);
    if (ids.length) return callAs(ADMINISTRATOR, "ir.config_parameter", "write", [ids, { value }]);
    return callAs(ADMINISTRATOR, "ir.config_parameter", "create", [{ key: REMINDER_LEAD_PARAMETER, value }]);
  });
}

// Makes the reminder lead reach `appointment`, so the reminder job reminds of it, until `restoreReminderLead`.
export const reminderLeadTo = helper("reminderLeadTo", function reminderLeadTo(appointment) {
  const minutes = Math.ceil((fromOdooTime(appointment) - Date.now()) / 60000) + 15;
  return callAs(ADMINISTRATOR, "res.config.settings", "default_get", [["reminder_lead_minutes"]]).then(({ reminder_lead_minutes: lead }) => {
    if (lead >= minutes) return null;
    return reminderLeadParameter().then(({ value }) => {
      storedReminderLead = { value };
      return storeReminderLead(String(minutes));
    });
  });
});

// Puts back the reminder lead `reminderLeadTo` changed, or removes it when none was stored.
export const restoreReminderLead = helper("restoreReminderLead", function restoreReminderLead() {
  if (!storedReminderLead) return cy.wrap(null, { log: false });
  const { value } = storedReminderLead;
  storedReminderLead = null;
  return storeReminderLead(value);
});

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
      { fields: ["document_id", "department_id", "status", "assignee_id"] },
    ),
  );
});
