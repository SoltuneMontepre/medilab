import { callAs, refAs } from "../../../support/odoo";
import { receiveInDepartments } from "../../../support/reception";
import { helper } from "../../../support/steps";
import { confirmedRequest } from "../wf-01-order-to-test-request/setup";
import { ADMINISTRATOR, HEAD, PARAMETERS, PEOPLE, WATERS, ownTests, testingTasks } from "./setup";

const RECEPTION = "demo.sample_delivery_staff";

// Today's date in Vietnam plus some days, as Odoo stores a date.
export function vietnamDate(days = 0) {
  const today = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Ho_Chi_Minh" }).format(new Date());
  return new Date(Date.parse(`${today}T00:00:00Z`) + days * 86400000).toISOString().slice(0, 10);
}

// A date as the en_US date fields of the demo users take it.
export function typedDate(date) {
  const [year, month, day] = date.split("-");
  return `${month}/${day}/${year}`;
}

// A UTC time as Odoo stores it.
export function odooTime(milliseconds) {
  return new Date(milliseconds).toISOString().slice(0, 19).replace("T", " ");
}

// A sample of a confirmed order, of the water, bottled by default, with one test of the parameter, received and scanned
// by its department, whose testing task the head of department assigned to a person. `accepted` is the external ID of
// the way of testing the customer accepted, which the test keeps to; `regulation` is the external ID of the regulation
// the sample is compared with. Yields the sample with its code and its test, which carries its testing task.
export const assignedSample = helper("assignedSample", function assignedSample({
  parameter = PARAMETERS.lead,
  accepted,
  regulation,
  person = PEOPLE.tester,
  days = 30,
  water = WATERS.bottled,
} = {}) {
  const sample = { model: "medilab.sample" };
  confirmedRequest({
    customer: "sol_demo.demo_customer_green_farm",
    samples: [{ name: `${water.name} ${Date.now()}`, sampleType: water.sampleType, regulation, tests: [{ parameter, way: accepted }] }],
    returnDate: vietnamDate(days),
  })
    .then(({ id: requestId }) => {
      callAs(RECEPTION, "medilab.test.request", "read", [[requestId], ["customer_id"]]).then(([request]) => (sample.customer = request.customer_id[1]));
      return callAs(RECEPTION, "medilab.sample", "search_read", [[["request_id", "=", requestId]]], {
        fields: ["code", "customer_sample_name", "test_ids"],
      });
    })
    .then(([read]) => {
      Object.assign(sample, {
        id: read.id,
        code: read.code,
        name: read.customer_sample_name,
      });
      callAs(RECEPTION, "medilab.sample", "action_receive", [[read.id], "1 chai", "good"]);
      receiveInDepartments(sample);
      sample.tests = read.test_ids.map((id) => ({ model: "medilab.sample.test", id, code: read.code }));
      ownTests(read.test_ids);
      return testingTasks(sample);
    })
    .then(([task]) => {
      const [test] = sample.tests;
      test.task = { model: "medilab.task", id: task.id, name: task.name };
      sample.test = test;
      const context = { active_ids: [task.id] };
      return refAs(HEAD, person)
        .then(({ id }) => callAs(HEAD, "medilab.task.reassign", "create", [{ assignee_id: id }], { context }))
        .then((wizard) => callAs(HEAD, "medilab.task.reassign", "action_confirm", [[wizard]], { context }));
    });
  return cy.then(() => sample);
});

// The machine with this code, as the administrator reads it.
export const machineByCode = helper("machineByCode", function machineByCode(code) {
  return callAs(ADMINISTRATOR, "medilab.machine", "search_read", [[["code", "=", code]]], {
    fields: ["name", "code", "next_calibration_date"],
  }).then(([machine]) => {
    expect(machine, `machine ${code}`).to.exist;
    return { ...machine, model: "medilab.machine" };
  });
});
