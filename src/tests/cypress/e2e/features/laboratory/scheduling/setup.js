import { callAs, refAs } from "../../../../support/odoo";
import { handOver } from "../../../../support/reception";
import { confirmedRequest } from "../../../flows/wf-01-order-to-test-request/setup";
import { calendarSlots } from "./calendar";

export const ADMIN = "demo.administrator";
export const HEAD = "demo.head_of_department";
export const TESTER = "demo.tester";
const RECEPTION = "demo.sample_delivery_staff";
const OPEN = ["proposed", "scheduled", "in_progress"];

export const odooTime = (milliseconds) => new Date(milliseconds).toISOString().slice(0, 19).replace("T", " ");
export const milliseconds = (value) => new Date(`${value}Z`).getTime();

function workingSlots(fixture) {
  const from = odooTime(Date.now() + 7 * 86400000).slice(0, 10);
  const until = odooTime(Date.now() + 21 * 86400000).slice(0, 10);
  return callAs(ADMIN, "medilab.person", "read", [[fixture.tester], ["resource_id", "user_id"]]).then(([person]) =>
    callAs(ADMIN, "res.users", "read", [[person.user_id[0]], ["tz"]]).then(([user]) => {
      fixture.displayZone = user.tz;
      expect(fixture.displayZone, "the tester's display timezone").to.be.a("string").and.not.be.empty;
      return callAs(ADMIN, "resource.resource", "read", [[person.resource_id[0]], ["tz", "calendar_id"]]);
    }),
  ).then(([resource]) => {
    fixture.resourceZone = resource.tz;
    return callAs(ADMIN, "resource.calendar", "get_attendances", [
      [resource.calendar_id[0]], from, until,
      ["hour_from", "hour_to", "duration_based", "duration_hours", "sequence"],
    ]).then((attendances) =>
      callAs(ADMIN, "resource.calendar.leaves", "search_read", [[
        ["calendar_id", "in", [false, resource.calendar_id[0]]],
        ["resource_id", "in", [false, resource.id]],
        ["count_as", "=", "absence"],
        ["date_from", "<=", odooTime(Date.parse(`${until}T00:00:00Z`) + 2 * 86400000)],
        ["date_to", ">=", odooTime(Date.parse(`${from}T00:00:00Z`) - 86400000)],
      ]], { fields: ["date_from", "date_to"] })
        // The plan reserves the tester's other assigned tests, so a slot also avoids their open bookings, with an hour
        // before each for the fixture's room step and machine run.
        .then((leaves) => callAs(ADMIN, "medilab.machine.booking", "search_read", [[
          ["person_id", "=", fixture.tester],
          ["status", "in", OPEN],
          ["starts_at", "<=", `${until} 23:59:59`],
          ["ends_at", ">=", `${from} 00:00:00`],
        ]], { fields: ["starts_at", "ends_at"] }).then((bookings) => {
          const busy = bookings.map((booking) => ({
            date_from: odooTime(milliseconds(booking.starts_at) - 3600000),
            date_to: booking.ends_at,
          }));
          fixture.slots = calendarSlots(attendances, [...leaves, ...busy], resource.tz);
        })),
    );
  });
}

function create(login, model, values) {
  return callAs(login, model, "create", [values]);
}

function openBookings(test) {
  return callAs(ADMIN, "medilab.machine.booking", "search_read", [
    [["sample_test_id", "=", test], ["status", "in", OPEN]],
  ], { fields: ["status", "calendar_event_id", "room_event_ids"] });
}

// Each test owns its catalog and resources; no seeded booking or shared machine is moved to force availability.
export function schedulingFixture(count = 2, register = () => {}, capacity = 1) {
  const fixture = { tag: `Cu-UI-${Date.now()}`, tasks: [], tests: [], bookings: [], eventIds: [] };
  register(fixture);
  const refs = {
    department: "sol_demo.demo_hr_department_chemistry",
    sampleType: "sol_demo.demo_sample_type_bottled_water",
    customer: "sol_demo.demo_customer_green_farm",
    group: "sol_demo.demo_parameter_group_heavy_metals",
    field: "sol_demo.demo_testing_field_chemistry",
    unit: "sol_demo.demo_measurement_unit_mg_l",
    millilitre: "sol_demo.demo_measurement_unit_ml",
    tester: "sol_demo.demo_person_tester",
    head: "sol_demo.demo_person_head_of_department",
  };
  Object.entries(refs).forEach(([key, xmlId]) => refAs(ADMIN, xmlId).then(({ id }) => (fixture[key] = id)));
  cy.then(() => workingSlots(fixture));
  cy.then(() => create(ADMIN, "medilab.location", {
    code: fixture.tag,
    name: `Copper preparation ${fixture.tag}`,
    department_id: fixture.department,
    is_bookable: true,
  })).then((id) => (fixture.room = id));
  cy.then(() => create(ADMIN, "medilab.testing.method", {
    code: fixture.tag,
    name: `Copper measurement ${fixture.tag}`,
    field_id: fixture.field,
    step_ids: [[0, 0, { sequence: 1, duration_minutes: 15, instruction: "Prepare the copper standard.", location_id: fixture.room }]],
    // An order expects the samples its methods state a sampling requirement for.
    sampling_requirement_ids: [[0, 0, {
      sample_type_id: fixture.sampleType,
      amount: 500,
      unit_id: fixture.millilitre,
      container_type: "Plastic bottle",
      preservation: "Chilled at 2–8 °C",
    }]],
  })).then((id) => (fixture.method = id));
  cy.then(() => create(ADMIN, "medilab.test.parameter", {
    name: `Copper (Cu) ${fixture.tag}`,
    main_group_id: fixture.group,
    group_ids: [[6, 0, [fixture.group]]],
  })).then((id) => (fixture.parameter = id));
  cy.then(() => refAs(ADMIN, "sol_demo.demo_tax_vat10")).then(({ id }) =>
    create(ADMIN, "medilab.parameter.price", { parameter_id: fixture.parameter, list_price: 100000, tax_id: id }),
  );
  cy.then(() => create(ADMIN, "medilab.parameter.authorization", { person_id: fixture.tester, parameter_id: fixture.parameter }));
  cy.then(() => create(ADMIN, "medilab.parameter.method", {
    parameter_id: fixture.parameter,
    method_id: fixture.method,
    department_id: fixture.department,
    turnaround_days: 5,
    applicability_ids: [[0, 0, { sample_type_id: fixture.sampleType, unit_id: fixture.unit, is_default: true }]],
  })).then((id) => (fixture.way = id));
  cy.then(() => create(ADMIN, "medilab.machine", {
    code: fixture.tag,
    name: `Copper spectrometer ${fixture.tag}`,
    location_id: fixture.room,
    method_ids: [[0, 0, { method_id: fixture.method, duration_minutes: 30, capacity }]],
    service_ids: [[0, 0, {
      kind: "calibration",
      service_date: odooTime(Date.now()).slice(0, 10),
      next_due_date: odooTime(Date.now() + 365 * 86400000).slice(0, 10),
    }]],
  })).then((id) => (fixture.machine = id));
  for (let index = 0; index < count; index += 1) {
    cy.then(() => confirmedRequest({
      customer: fixture.customer,
      samples: [{ name: `Nước uống ${fixture.tag}-${index}`, sampleType: fixture.sampleType, tests: [{ parameter: fixture.parameter }] }],
      returnDate: odooTime(Date.now() + 30 * 86400000).slice(0, 10),
    })).then((request) =>
      callAs(RECEPTION, "medilab.sample", "search_read", [[["request_id", "=", request.id]]], { fields: ["code", "test_ids"] }),
    ).then(([sample]) => {
      fixture.tests.push(sample.test_ids[0]);
      callAs(RECEPTION, "medilab.sample", "action_receive", [[sample.id], "1 chai", "good"]);
      handOver(sample);
      callAs(TESTER, "medilab.sample.handover", "receive_by_label", [sample.code]);
      return callAs(ADMIN, "medilab.task", "search_read", [
        [["document_model", "=", "medilab.sample.test"], ["document_id", "=", sample.test_ids[0]]],
      ], { fields: ["name"] });
    }).then(([task]) => {
      fixture.tasks.push(task.id);
      const context = { active_ids: [task.id] };
      return create(HEAD, "medilab.task.reassign", { task_ids: [[6, 0, [task.id]]], assignee_id: fixture.tester, department_id: fixture.department })
        .then((wizard) => callAs(HEAD, "medilab.task.reassign", "action_confirm", [[wizard]], { context }));
    }).then(() => openBookings(fixture.tests[index]))
      // The plan reserves a feasible slot of a test with its tester without the head's approval.
      .then((bookings) => bookings.some((booking) => booking.status === "proposed")
        && callAs(HEAD, "medilab.sample.test", "action_approve_booking", [[fixture.tests[index]]]))
      .then(() => openBookings(fixture.tests[index]))
      .then((bookings) => {
        expect(bookings, "one active booking per test").to.have.length(1);
        const [booking] = bookings;
        fixture.bookings.push(booking.id);
        fixture.eventIds.push(booking.calendar_event_id[0], ...booking.room_event_ids);
        return callAs(TESTER, "medilab.machine.booking", "write", [[booking.id], { starts_at: fixture.slots[index] }]);
      });
  }
  return cy.then(() => fixture);
}

export function snapshot(fixture) {
  const graph = {};
  const reads = {
    tasks: ["medilab.task", fixture.tasks, ["status", "assignee_id", "assigned_by_id", "department_id", "reassign_reason", "note", "planned_start", "planned_end", "write_date"]],
    tests: ["medilab.sample.test", fixture.tests, ["status", "parameter_method_id", "due_date", "write_date"]],
    bookings: ["medilab.machine.booking", fixture.bookings, ["sample_test_id", "task_id", "machine_id", "person_id", "starts_at", "ends_at", "status", "calendar_event_id", "room_event_ids", "write_date"]],
  };
  Object.entries(reads).forEach(([key, [model, ids, fields]]) => {
    callAs(ADMIN, model, "read", [ids, fields]).then((rows) => (graph[key] = rows.sort((left, right) => left.id - right.id)));
  });
  callAs(ADMIN, "calendar.event", "search_read", [
    ["|", "|", ["id", "in", fixture.eventIds], ["machine_booking_id", "in", fixture.bookings], ["name", "ilike", fixture.tag]],
  ], {
    fields: ["name", "start", "stop", "active", "user_id", "partner_ids", "location_id", "machine_booking_id", "step_id", "write_date"],
    order: "id",
    context: { active_test: false },
  }).then((events) => (graph.events = events));
  callAs(ADMIN, "medilab.machine.booking", "search_read", [
    [["sample_test_id", "in", fixture.tests], ["status", "in", OPEN]],
  ], { fields: ["sample_test_id"], order: "id" }).then((bookings) => (graph.activeBookings = bookings));
  return cy.then(() => graph);
}

export function release(fixture) {
  if (!fixture?.machine) return null;
  return callAs(ADMIN, "medilab.machine.booking", "search", [
    [["machine_id", "=", fixture.machine], ["status", "=", "scheduled"]],
  ]).then((ids) => ids.length ? callAs(ADMIN, "medilab.machine.booking", "action_cancel", [ids]) : null);
}

export function typeTime(value, zone, field = "starts_at") {
  const parts = new Intl.DateTimeFormat("en-US", {
    timeZone: zone, year: "numeric", month: "2-digit", day: "2-digit",
    hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: true,
  }).formatToParts(new Date(`${value}Z`));
  const values = Object.fromEntries(parts.map(({ type, value }) => [type, value]));
  const text = `${values.month}/${values.day}/${values.year} ${values.hour}:${values.minute}:${values.second} ${values.dayPeriod}`;
  cy.get(`.o_field_widget[name="${field}"] .o_input`).first().focus();
  cy.get(`.o_field_widget[name="${field}"] input`).clear().type(text).blur();
}

// A moment as a read-only datetime field shows it: short month, day and time, with the year only outside the current one.
export function shownTime(value, zone) {
  const moment = new Date(`${value}Z`);
  const yearOf = (date) => new Intl.DateTimeFormat("en-US", { timeZone: zone, year: "numeric" }).format(date);
  return new Intl.DateTimeFormat("en-US", {
    timeZone: zone, month: "short", day: "numeric", hour: "numeric", minute: "numeric",
    ...(yearOf(moment) === yearOf(new Date()) ? {} : { year: "numeric" }),
  }).format(moment);
}
