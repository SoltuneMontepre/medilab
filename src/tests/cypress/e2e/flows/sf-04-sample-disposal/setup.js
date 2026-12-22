import { callAs, refAs } from "../../../support/odoo";
import { receiveAs, signShown } from "../../../support/reception";
import { confirmedRequest } from "../wf-01-order-to-test-request/setup";
import { PNG, draftRecord, orderRequest } from "../wf-02-sample-reception/setup";

export const STAFF = "demo.sample_delivery_staff";
const HEAD_OF_SALES = "demo.head_of_sales";
const ADMINISTRATOR = "demo.administrator";
export const TESTER = "demo.tester";

const LEAD = "sol_demo.demo_test_parameter_lead";

// Each demo sample type with the physical state of its samples and a parameter the laboratory tests on it.
export const SAMPLE_TYPES = {
  // Kept for 30 days, then poured into the drain.
  bottledWater: { xmlId: "sol_demo.demo_sample_type_bottled_water", physicalState: "liquid", parameter: "sol_demo.demo_test_parameter_cadmium" },
  // Not kept; disposed of as organic waste.
  cabbage: { xmlId: "sol_demo.demo_sample_type_cabbage", physicalState: "solid", parameter: LEAD },
  // Not kept, with no disposal method.
  surfaceWater: { xmlId: "sol_demo.demo_sample_type_surface_water", physicalState: "liquid", parameter: LEAD },
};

// A day `days` from today as Odoo stores a date. The UTC day is never after the laboratory's day.
function day(days) {
  const date = new Date();
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0, 10);
}

// The sample of a test request of Nước Uống Sạch, ordered and confirmed as WF-01 does, with one sample of the sample
// type tested for its parameter by Chemistry, yielded as `{ model, id, code, order }`.
function newSample(sampleType) {
  let order;
  return confirmedRequest({
    customer: "sol_demo.demo_customer_nuoc_sach",
    samples: [
      {
        name: "Mẫu lưu sau báo cáo",
        sampleType: sampleType.xmlId,
        state: sampleType.physicalState,
        tests: [{ parameter: sampleType.parameter }],
      },
    ],
  })
    .then((request) => {
      order = request.order;
      return callAs(STAFF, "medilab.sample", "search_read", [[["request_id", "=", request.id]]], { fields: ["code"] });
    })
    .then(([sample]) => ({ model: "medilab.sample", id: sample.id, code: sample.code, order }));
}

// A sample whose report was issued: kept until `retainedFor` days from today when given, otherwise not kept.
// Issuing the report belongs to WF-06; the administrator sets the state it leaves the sample in.
export function reportedSample(sampleType, { retainedFor } = {}) {
  const kept = retainedFor !== undefined;
  return newSample(sampleType).then((sample) =>
    callAs(ADMINISTRATOR, "medilab.sample", "write", [
      [sample.id],
      kept ? { status: "retained", retained_until: day(retainedFor) } : { status: "reported" },
    ]).then(() => sample),
  );
}

// A sample of a test request whose paid order the Head of Sales cancelled before the sample arrived, which cancels the
// request.
export function cancelledSample() {
  return newSample(SAMPLE_TYPES.bottledWater).then((sample) =>
    callAs(HEAD_OF_SALES, "sale.order", "action_sales_cancel", [[sample.order.id]]).then(() => sample),
  );
}

// A not-kept sample the tester has already disposed of by its sample type's method.
export function disposedSample() {
  return reportedSample(SAMPLE_TYPES.cabbage).then((sample) => callAs(TESTER, "medilab.sample", "action_dispose", [[sample.id]]).then(() => sample));
}

// The received sample of a new order, handed over with one bottle more than the one expected on a record the customer
// signed: the sample keeps the extra bottle until the customer asks for it back. Yields the sample as
// `{ model, id, code }`.
export function extraHandedOver() {
  let sample;
  let recordId;
  return orderRequest()
    .then((request) => {
      sample = request.samples[0];
      return draftRecord(request, sample);
    })
    .then((id) => {
      recordId = id;
      return callAs(STAFF, "medilab.handover.record", "read", [[id], ["sample_ids"]]);
    })
    .then(([{ sample_ids: lines }]) => callAs(STAFF, "medilab.handover.record.sample", "write", [lines, { actual_count: 2 }]))
    .then(() => signShown(recordId, PNG))
    .then(() => receiveAs(STAFF, [sample.id], "good", { count: 2 }))
    .then(() => sample);
}
// The daily job that puts the samples waiting for disposal on their department's to-do: kept samples whose retention
// ends soon or has ended, reported samples that are not kept and cancelled samples that reached the laboratory.
export function remindRetention() {
  return refAs(ADMINISTRATOR, "sol_laboratory.ir_cron_sample_retention_reminders").then(({ id }) =>
    callAs(ADMINISTRATOR, "ir.cron", "method_direct_trigger", [[id]]),
  );
}

// The retention tasks of a sample.
export function retentionTasks(sample) {
  return callAs(
    ADMINISTRATOR,
    "medilab.task",
    "search_read",
    [
      [
        ["type_id.code", "=", "sample_retention"],
        ["document_model", "=", "medilab.sample"],
        ["document_id", "=", sample.id],
      ],
    ],
    { fields: ["name", "status", "department_id", "assignee_id"] },
  );
}
