import { callAs, refAs } from "../../../support/odoo";
import { receiveInDepartments } from "../../../support/reception";
import { confirmedRequest } from "../wf-01-order-to-test-request/setup";
import { ADMINISTRATOR, HEAD, awayFromQuarterHour, ownTests, testingTasks } from "./setup";

const RECEPTION = "demo.sample_delivery_staff";
export const RUN = 4 * 3600000;

// A UTC time as Odoo stores it.
export function odooTime(milliseconds) {
  return new Date(milliseconds).toISOString().slice(0, 19).replace("T", " ");
}

// Milliseconds of an Odoo UTC time.
export function milliseconds(value) {
  return Date.parse(`${value.replace(" ", "T")}Z`);
}

function inDays(days) {
  return odooTime(Date.now() + days * 86400000).slice(0, 10);
}

// The sample tests the scenarios made, which cancelTests cancels.
const fixture = { testIds: [] };

// The head cancels the tests the scenario made, which ends their testing tasks and takes their proposals out of the plan.
export function cancelTests() {
  const ids = fixture.testIds.splice(0);
  return cy.then(() =>
    ids.forEach((id) => callAs(HEAD, "medilab.sample.test", "action_cancel", [[id], "The test fixture is over."])),
  );
}

// A gas chromatograph that runs one method in 4 hours, with a tester of Chemistry who alone is authorized for its
// parameter. The names carry the time, so a rerun on the same database starts from records of its own.
function gasChromatograph(stamp) {
  const made = {};
  refAs(ADMINISTRATOR, "sol_demo.demo_hr_department_chemistry").then(({ id }) => (made.departmentId = id));
  refAs(ADMINISTRATOR, "sol_demo.demo_testing_field_chemistry").then(({ id }) => (made.fieldId = id));
  refAs(ADMINISTRATOR, "sol_demo.demo_parameter_group_organophosphates").then(({ id }) => (made.groupId = id));
  refAs(ADMINISTRATOR, "sol_demo.demo_sample_type_cabbage").then(({ id }) => (made.typeId = id));
  refAs(ADMINISTRATOR, "sol_demo.demo_measurement_unit_mg_kg").then(({ id }) => (made.unitId = id));
  refAs(ADMINISTRATOR, "sol_demo.demo_measurement_unit_g").then(({ id }) => (made.gramId = id));
  refAs(ADMINISTRATOR, "sol_demo.demo_customer_green_farm").then(({ id }) => (made.customerId = id));
  refAs(ADMINISTRATOR, "sol_demo.demo_location_chemistry_bench_3").then(({ id }) => (made.locationId = id));
  cy.then(() =>
    callAs(ADMINISTRATOR, "medilab.machine", "create", [
      {
        code: `GC-${stamp}`,
        name: `Gas chromatograph ${stamp}`,
        location_id: made.locationId,
        service_ids: [[0, 0, { kind: "calibration", service_date: inDays(-30), next_due_date: inDays(300) }]],
      },
    ]),
  )
    .then((id) => {
      made.machineId = id;
      return callAs(ADMINISTRATOR, "medilab.testing.method", "create", [
        {
          code: `LAB-GC-${stamp}`,
          name: `Diazinon residues by gas chromatography ${stamp}`,
          field_id: made.fieldId,
          // An order expects the samples its methods state a sampling requirement for.
          sampling_requirement_ids: [
            [0, 0, { sample_type_id: made.typeId, amount: 500, unit_id: made.gramId, container_type: "PE bag", preservation: "Chilled at 2–8 °C" }],
          ],
        },
      ]);
    })
    .then((id) => {
      made.methodId = id;
      return callAs(ADMINISTRATOR, "medilab.test.parameter", "create", [
        { name: `Diazinon ${stamp}`, group_ids: [[6, 0, [made.groupId]]], main_group_id: made.groupId },
      ]);
    })
    .then((id) => {
      made.parameterId = id;
      made.parameterName = `Diazinon ${stamp}`;
      refAs(ADMINISTRATOR, "sol_demo.demo_tax_vat10").then((tax) =>
        callAs(ADMINISTRATOR, "medilab.parameter.price", "create", [{ parameter_id: id, list_price: 450000, tax_id: tax.id }]),
      );
      return callAs(ADMINISTRATOR, "medilab.parameter.method", "create", [
        { parameter_id: id, method_id: made.methodId, department_id: made.departmentId, turnaround_days: 3 },
      ]);
    })
    .then((id) => {
      made.wayId = id;
      callAs(ADMINISTRATOR, "medilab.parameter.method.sample.type", "create", [
        { parameter_id: made.parameterId, parameter_method_id: id, sample_type_id: made.typeId, unit_id: made.unitId, is_default: true },
      ]);
      callAs(ADMINISTRATOR, "medilab.machine.method", "create", [{ machine_id: made.machineId, method_id: made.methodId, duration_minutes: 240 }]);
      return callAs(ADMINISTRATOR, "medilab.person", "create", [{ name: `Tester GC ${stamp}`, department_id: made.departmentId }]);
    })
    .then((id) => {
      made.testerId = id;
      return callAs(ADMINISTRATOR, "medilab.parameter.authorization", "create", [{ person_id: id, parameter_id: made.parameterId }]);
    });
  return cy.then(() => made);
}

// A cabbage sample tested for the parameter and received by Chemistry.
function receivedTest(made, name, { assigned = true } = {}) {
  let test;
  return confirmedRequest({
    customer: made.customerId,
    samples: [{ name, sampleType: made.typeId, state: "solid", tests: [{ parameter: made.parameterId }] }],
    returnDate: inDays(10),
  })
    .then((request) => callAs(RECEPTION, "medilab.sample", "search_read", [[["request_id", "=", request.id]]], { fields: ["code", "test_ids"] }))
    .then(([read]) => {
      callAs(RECEPTION, "medilab.sample", "action_receive", [[read.id], "1 kg", "good"]);
      receiveInDepartments({ id: read.id, code: read.code });
      test = { model: "medilab.sample.test", id: read.test_ids[0] };
      return testingTasks({ tests: [test] });
    })
    .then(([task]) => {
      test.task = task;
      ownTests([test.id]);
      fixture.testIds.push(test.id);
      if (!assigned) return null;
      const context = { active_ids: [task.id] };
      return callAs(HEAD, "medilab.task.reassign", "create", [{ assignee_id: made.testerId }], { context }).then((wizard) =>
        callAs(HEAD, "medilab.task.reassign", "action_confirm", [[wizard]], { context }),
      );
    })
    .then(() => test);
}

// The head of department sets the internal due date of the test, as the Change Due Date dialog does.
export function dueAt(test, dueDate, { keepAtRisk = false } = {}) {
  return callAs(HEAD, "medilab.sample.test.due.date.change", "create", [
    { sample_test_id: test.id, due_date: odooTime(dueDate), reason: "The customer confirmed the date it needs the results." },
  ]).then((wizard) =>
    callAs(HEAD, "medilab.sample.test.due.date.change", keepAtRisk ? "action_keep_at_risk" : "action_change", [[wizard]]),
  );
}

// The head approves the test's proposal; the plan reserves a feasible slot of a test with its tester without approval.
export function approveProposal(test) {
  return currentBooking(test).then((booking) =>
    booking?.status === "proposed" ? callAs(HEAD, "medilab.sample.test", "action_approve_booking", [[test.id]]) : null,
  );
}

// The booking the head approved for the test.
export function scheduledBooking(test) {
  return callAs(HEAD, "medilab.machine.booking", "search_read", [[["sample_test_id", "=", test.id], ["status", "=", "scheduled"]]], {
    fields: ["starts_at", "ends_at", "status"],
  }).then(([booking]) => booking);
}

// The current booking of the test: scheduled or still a proposal.
export function currentBooking(test) {
  return callAs(HEAD, "medilab.machine.booking", "search_read", [[["sample_test_id", "=", test.id], ["status", "in", ["proposed", "scheduled"]]]], {
    fields: ["starts_at", "ends_at", "status"],
  }).then(([booking]) => booking);
}

// The head records OverTime for the tester in the 4 hours that follow the given time.
export function recordOvertime(made, start) {
  return callAs(HEAD, "medilab.overtime", "create", [
    { person_id: made.testerId, starts_at: odooTime(start), ends_at: odooTime(start + RUN), reason: "Urgent work must not delay the samples received before it." },
  ]);
}

// The GC-01 example of the scheduling spec: Z and Y are normal tests booked one after the other on the one gas
// chromatograph, both due when Y's interval ends, and urgent X, due then too, needs Z's interval. With room for the
// moves, the three are due 4 hours later, when the OverTime the test records after Y's interval ends. Yields the made
// resources, the three tests, their bookings and the due date.
export function urgentNeedsScheduledSlots({ roomForTheMoves = false } = {}) {
  const stamp = Date.now();
  const scenario = {};
  awayFromQuarterHour();
  gasChromatograph(stamp).then((made) => (scenario.made = made));
  cy.then(() => receivedTest(scenario.made, `Cải bắp Z ${stamp}`)).then((test) => (scenario.z = test));
  cy.then(() => receivedTest(scenario.made, `Cải bắp Y ${stamp}`)).then((test) => (scenario.y = test));
  cy.then(() => {
    approveProposal(scenario.z);
    approveProposal(scenario.y);
    return scheduledBooking(scenario.z);
  }).then((booking) => (scenario.zBooking = booking));
  cy.then(() => scheduledBooking(scenario.y)).then((booking) => (scenario.yBooking = booking));
  cy.then(() => {
    scenario.due = milliseconds(scenario.yBooking.ends_at) + (roomForTheMoves ? RUN : 0);
    scenario.zDue = roomForTheMoves ? scenario.due : milliseconds(scenario.yBooking.starts_at);
    scenario.yDue = roomForTheMoves ? scenario.due : milliseconds(scenario.yBooking.ends_at);
    scenario.xDue = milliseconds(scenario.yBooking.ends_at);
    return receivedTest(scenario.made, "Cải bắp X " + stamp, { assigned: false });
  }).then((test) => (scenario.x = test));
  cy.then(() => {
    const keepAtRisk = !roomForTheMoves;
    dueAt(scenario.z, scenario.zDue, { keepAtRisk });
    dueAt(scenario.y, scenario.yDue, { keepAtRisk });
    dueAt(scenario.x, scenario.xDue, { keepAtRisk });
    return callAs(HEAD, "medilab.sample.test.urgent.mark", "create", [
      { sample_test_id: scenario.x.id, reason: "The customer needs it to clear a shipment." },
    ]);
  }).then((wizard) =>
    callAs(HEAD, "medilab.sample.test.urgent.mark", "action_mark", [[wizard]]).then(() => {
      const context = { active_ids: [scenario.x.task.id] };
      return callAs(HEAD, "medilab.task.reassign", "create", [{ assignee_id: scenario.made.testerId }], { context })
        .then((reassign) => callAs(HEAD, "medilab.task.reassign", "action_confirm", [[reassign]], { context }))
        .then(() => testingTasks({ tests: [scenario.x] }))
        .then(([task]) => {
          scenario.x.task = task;
          expect(task.assignee_id[0], "urgent test assigned to its authorized tester").to.equal(scenario.made.testerId);
          return callAs(HEAD, "medilab.sample.test", "read", [[scenario.x.id], ["priority", "marked_urgent", "due_date"]]);
        })
        .then(([test]) => {
          expect(test.marked_urgent, "new test marked urgent").to.equal(true);
          expect(test.priority, "new test plan priority").to.equal("urgent");
          return currentBooking(scenario.x);
        })
        .then((booking) => {
          expect(booking, "urgent test has an open machine booking").to.exist;
          expect(booking.status, "urgent test is waiting for a slot before plan revision").to.equal("proposed");
          scenario.x.booking = booking;
        });
    }),
  );
  return cy.then(() => scenario);
}

// The proposed plan revision that moves bookings from the scenario.
export function openRevision(scenario) {
  const testIds = [scenario.z.id, scenario.y.id];
  return callAs(HEAD, "medilab.plan.revision", "search_read", [[["status", "=", "proposed"]]], {
    fields: ["status", "reason", "move_ids"],
  }).then((revisions) => {
    const moveIds = revisions.flatMap(({ move_ids }) => move_ids);
    return callAs(HEAD, "medilab.plan.revision.move", "read", [moveIds, ["booking_id", "sample_test_id"]]).then((moves) => {
      const revision = revisions.find(({ move_ids }) =>
        moves.some(({ id, sample_test_id: [testId] }) => move_ids.includes(id) && testIds.includes(testId)),
      );
      expect(revision, "the proposed revision moves the scenario's scheduled tests").to.exist;
      return revision;
    });
  });
}

// The moves of a revision, with the booking and state of each.
export function movesOf(revision) {
  return callAs(HEAD, "medilab.plan.revision.move", "read", [revision.move_ids, ["booking_id", "status", "starts_at", "sample_test_id"]]);
}
