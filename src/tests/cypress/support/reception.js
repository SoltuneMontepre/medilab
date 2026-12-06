import { callAs, refAs } from "./odoo";

const ADMINISTRATOR = "demo.administrator";
const STAFF = "demo.sample_delivery_staff";
// The packaging type physical samples come in unless a test says otherwise.
export const BOTTLE = "sol_laboratory.packaging_type_bottle";
// The customer's signature as the phone sends it: a PNG in base64.
const SIGNATURE = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==";

// Who in each demo department scans a sample handed over to it.
const DEPARTMENT_RECEIVERS = {
  "sol_demo.demo_hr_department_chemistry": "demo.head_of_department",
  "sol_demo.demo_hr_department_microbiology": "demo.microbiology_tester",
};

// The person receives the samples at the counter with their condition: one physical sample in a bottle unless told
// otherwise, with a condition note and a storage place when given.
export function receiveAs(login, sampleIds, condition = "good", { count = 1, packaging = "bottle", note = false, storage = false } = {}) {
  return refAs(login, `sol_laboratory.packaging_type_${packaging}`).then(({ id }) =>
    callAs(login, "medilab.sample", "action_receive", [sampleIds, count, id, condition, note, storage]),
  );
}

// The customer signs a handover record once it was shown to them as its PDF: the signature names the record shown by
// its preview token.
export function signShown(recordId, signature) {
  return callAs(STAFF, "medilab.handover.record", "read", [[recordId], ["preview_token"]]).then(([{ preview_token: token }]) =>
    callAs(STAFF, "medilab.handover.record", "action_sign", [[recordId], signature, token]),
  );
}

// Sample delivery staff print the label of a received sample, after the customer signs for it when no record lists it
// signed yet, and hand it over to each department that tests it and does not have it yet.
export function handOver(sample) {
  return callAs(STAFF, "medilab.sample", "read", [
    [sample.id],
    ["request_id", "label_printed_at", "test_department_ids", "handover_ids"],
  ]).then(([read]) => {
    if (!read.label_printed_at) {
      refAs(STAFF, "sol_demo.demo_person_sample_delivery_staff").then(({ id: staff }) =>
        refAs(STAFF, BOTTLE).then(({ id: bottle }) =>
          callAs(STAFF, "medilab.handover.record", "create", [
            {
              request_id: read.request_id[0],
              handed_over_by_name: "Phạm Thị Hoa",
              received_by_id: staff,
              sample_ids: [[0, 0, { sample_id: sample.id, packaging_type_id: bottle, condition: "good" }]],
            },
          ]).then((record) => signShown(record, SIGNATURE)),
        ),
      );
      callAs(STAFF, "medilab.test.request", "action_print_labels", [[read.request_id[0]]]);
    }
    return callAs(ADMINISTRATOR, "medilab.sample.handover", "search_read", [[["sample_id", "=", sample.id]]], {
      fields: ["department_id"],
    }).then((handovers) => {
      const handedTo = handovers.map((handover) => handover.department_id[0]);
      for (const department of read.test_department_ids.filter((id) => !handedTo.includes(id))) {
        callAs(STAFF, "medilab.sample.handover", "hand_over", [[sample.id], department]);
      }
    });
  });
}

// Sample delivery staff hand the sample over, and each department it is handed over to scans its label, which puts its
// testing tasks in the department's queue.
export function receiveInDepartments(sample) {
  return handOver(sample).then(() =>
    callAs(ADMINISTRATOR, "medilab.sample.handover", "search_read", [[["sample_id", "=", sample.id]]], {
      fields: ["department_id"],
    }).then((handovers) =>
      Object.entries(DEPARTMENT_RECEIVERS).forEach(([department, login]) =>
        refAs(ADMINISTRATOR, department).then(({ id }) => {
          if (handovers.some((handover) => handover.department_id[0] === id)) {
            callAs(login, "medilab.sample.handover", "receive_by_label", [sample.code]);
          }
        }),
      ),
    ),
  );
}
