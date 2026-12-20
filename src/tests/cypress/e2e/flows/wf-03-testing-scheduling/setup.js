import { callAs, refAs, task } from "../../../support/odoo";
import { receiveAs, receiveInDepartments } from "../../../support/reception";
import { helper } from "../../../support/steps";
import { confirmedRequest, orderAt } from "../wf-01-order-to-test-request/setup";

const RECEPTION = "demo.sample_delivery_staff";
export const HEAD = "demo.head_of_chemistry";
export const TESTER = "demo.tester";
export const OTHER_TESTER = "demo.chemistry_tester";
export const ADMINISTRATOR = "demo.administrator";
const LAB_HEAD = "demo.lab_head";

// Parameters that sol_demo seeds: lead runs on the atomic absorption spectrometers, cadmium also on the ICP-OES, pH in Chemistry without one, coliforms in
// Microbiology, and nitrite on the UV-Vis spectrophotometer alone, on domestic or ground water.
export const PARAMETERS = {
  lead: "sol_demo.demo_test_parameter_lead",
  cadmium: "sol_demo.demo_test_parameter_cadmium",
  ph: "sol_demo.demo_test_parameter_ph",
  coliforms: "sol_demo.demo_test_parameter_coliforms",
  nitrite: "sol_demo.demo_test_parameter_nitrite",
};

// Sample types that sol_demo seeds, with the name a customer gives such a sample.
export const WATERS = {
  domestic: { sampleType: "sol_demo.demo_sample_type_domestic_water", name: "Nước sinh hoạt" },
  domestic: { sampleType: "sol_demo.demo_sample_type_domestic_water", name: "Nước sinh hoạt" },
};

// A fresh confirmed order's received sample and its queued testing tasks.
export const receivedOrderSample = helper("receivedOrderSample", function receivedOrderSample(parameters, water = WATERS.domestic) {
  return orderAt("confirmed", { sampleType: water.sampleType, lines: parameters.map((parameter) => [parameter, 1]) })
    .then((order) => callAs("demo.sales", "sale.order", "read", [[order.id], ["test_request_id"]]))
    .then(([order]) => callAs(ADMINISTRATOR, "medilab.sample", "search_read", [[["request_id", "=", order.test_request_id[0]]]], {
      fields: ["code", "test_ids"],
    }))
    .then(([sample]) => callAs(ADMINISTRATOR, "medilab.sample.test", "read", [sample.test_ids, ["parameter_id"]])
      .then((tests) => {
        sample.tests = tests.map((test) => ({ model: "medilab.sample.test", id: test.id, parameterId: test.parameter_id[0] }));
        ownTests(sample.test_ids);
        return receiveAs(RECEPTION, [sample.id]);
      })
      .then(() => receiveInDepartments(sample))
      .then(() => testingTasks(sample))
      .then((tasks) => {
        sample.tests.forEach((test) => {
          const task = tasks.find((read) => read.document_id === test.id);
          test.task = { model: "medilab.task", id: task.id, name: task.name };
        });
        return sample;
      }));
});

export const PEOPLE = {
  tester: "sol_demo.demo_person_tester",
  chemistryTester: "sol_demo.demo_person_chemistry_tester",
};

export const URGENCY = "sol_laboratory.urgency_hours";
const SETTING_KEYS = [URGENCY, "sol_laboratory.safety_margin_days"];
const QUARTER_HOUR = 15 * 60000;
const MINUTE = 60000;
let ownedTests = [];
let ownedTasks = [];
// The capacities a fixture changed, with the values to put back.
let changedCapacities = [];
const BOOKING_FIELDS = [
  "display_name",
  "sample_test_id",
  "machine_id",
  "method_id",
  "person_id",
  "starts_at",
  "ends_at",
  "status",
  "calendar_event_id",
  "room_event_ids",
  "task_id",
];

// A UTC time as Odoo stores it.
function odooTime(milliseconds) {
  return new Date(milliseconds).toISOString().slice(0, 19).replace("T", " ");
}

// Today's date plus some days, as Odoo stores a date.
function inDays(days) {
  return odooTime(Date.now() + days * 86400000).slice(0, 10);
}

// The scheduler starts free slots on the quarter hour after now, so a recommendation read in the last seconds before
// one moves on before it is booked. Waits those seconds out.
export const awayFromQuarterHour = helper("awayFromQuarterHour", function awayFromQuarterHour() {
  return cy.then(() => {
    const left = QUARTER_HOUR - (Date.now() % QUARTER_HOUR);
    if (left < 45000) {
      cy.wait(left + 1000);
    }
  });
});

// The testing tasks of the sample's tests, in whichever department they wait.
export const testingTasks = helper("testingTasks", function testingTasks(sample) {
  return callAs(
    ADMINISTRATOR,
    "medilab.task",
    "search_read",
    [
      [
        ["document_model", "=", "medilab.sample.test"],
        ["document_id", "in", sample.tests.map((test) => test.id)],
      ],
    ],
    { fields: ["name", "status", "assignee_id", "department_id", "document_id", "note"] },
  );
});

// A sample of the water, domestic by default, received in good condition, whose tests, in the order of the parameters,
// wait as testing tasks in the queues of their departments. Each parameter is given by its external ID or its id. Its
// results are promised `days` from today, so its tests are due that many days less the safety margin.
export const receivedSample = helper("receivedSample", function receivedSample(
  parameters = [PARAMETERS.lead],
  { days = 30, water = WATERS.domestic } = {},
) {
  const sample = { model: "medilab.sample" };
  const parameterIds = [];
  parameters.forEach((parameter) =>
    typeof parameter === "number" ? parameterIds.push(parameter) : refAs(RECEPTION, parameter).then(({ id }) => parameterIds.push(id)),
  );
  confirmedRequest({
    customer: "sol_demo.demo_customer_green_farm",
    samples: [{ name: `${water.name} ${Date.now()}`, sampleType: water.sampleType, tests: parameters.map((parameter) => ({ parameter })) }],
    returnDate: inDays(days),
  })
    .then((request) => callAs(RECEPTION, "medilab.sample", "search_read", [[["request_id", "=", request.id]]], { fields: ["code", "test_ids"] }))
    .then(([read]) => {
      Object.assign(sample, { id: read.id, code: read.code });
      receiveAs(RECEPTION, [read.id]);
      receiveInDepartments(sample);
      return callAs(ADMINISTRATOR, "medilab.sample.test", "read", [read.test_ids, ["parameter_id"]]);
    })
    .then((tests) => {
      sample.tests = parameterIds.map((parameterId) => ({ model: "medilab.sample.test", id: tests.find((test) => test.parameter_id[0] === parameterId).id, parameterId }));
      ownedTests.push(...sample.tests.map(({ id }) => id));
      return testingTasks(sample);
    })
    .then((tasks) =>
      sample.tests.forEach((test) => {
        const task = tasks.find((read) => read.document_id === test.id);
        test.task = { model: "medilab.task", id: task.id, name: task.name };
      }),
    );
  return cy.then(() => sample);
});

// The test of the sample for a parameter given by its external ID.
export const testOf = helper("testOf", function testOf(sample, parameter) {
  return refAs(HEAD, parameter).then(({ id }) => sample.tests.find((test) => test.parameterId === id));
});

// The head of department assigns the sample's testing tasks to a person through the assign dialog.
export const assign = helper("assign", function assign(sample, person = PEOPLE.tester) {
  const context = { active_ids: sample.tests.map((test) => test.task.id) };
  return refAs(HEAD, person)
    .then(({ id }) => callAs(HEAD, "medilab.task.reassign", "create", [{ assignee_id: id }], { context }))
    .then((wizard) => callAs(HEAD, "medilab.task.reassign", "action_confirm", [[wizard]], { context }));
});

// The scheduler's recommendation for a test, as its assignee reads it.
export const recommendation = helper("recommendation", function recommendation(test, login = TESTER) {
  return callAs(login, "medilab.sample.test", "read", [
    [test.id],
    ["recommended_method_id", "recommended_machine_id", "recommended_start", "recommended_end"],
  ]).then(([read]) => read);
});

// The open booking of a test, or null.
export const openBooking = helper("openBooking", function openBooking(test, login = TESTER) {
  return callAs(
    login,
    "medilab.machine.booking",
    "search_read",
    [
      [
        ["sample_test_id", "=", test.id],
        ["status", "in", ["proposed", "scheduled", "in_progress"]],
      ],
    ],
    { fields: BOOKING_FIELDS },
  ).then((bookings) => {
    expect(bookings, "at most one open booking for a sample test").to.have.length.at.most(1);
    const [booking] = bookings;
    return booking ? { ...booking, model: "medilab.machine.booking" } : null;
  });
});

// The head of department approves the recommended machine and slot, and yields the booking.
export const book = helper("book", function book(test) {
  // The plan reserves a feasible slot of a test with its tester without the head's approval.
  return openBooking(test).then((booking) => {
    if (booking?.status === "scheduled") return cy.wrap(booking, { log: false });
    callAs(HEAD, "medilab.sample.test", "action_approve_booking", [[test.id]]);
    return openBooking(test);
  });
});

// The head of department clicks Approve Booking on the open sample test.
export function approveThroughScreen() {
  cy.intercept("POST", "**/medilab.sample.test/action_approve_booking").as("approvedThroughScreen");
  cy.get(".o_statusbar_buttons button[name=action_approve_booking]").should("be.visible").and("be.enabled").click();
  cy.wait("@approvedThroughScreen").its("response.body.error").should("not.exist");
  return cy.get(".o_statusbar_buttons button[name=action_approve_booking]").should("not.exist");
}

// A nitrite test assigned to the tester and booked, whose booking the role cancels on its form. Yields the test, the
// booking and the ids of its events.
export function cancelledThroughScreen(role) {
  return assignedNitrite().then(({ test }) => {
    // The freed slot must still lie ahead when the test is recommended again.
    awayFromQuarterHour();
    return book(test).then((booking) => {
      const eventIds = [booking.calendar_event_id[0], ...booking.room_event_ids];
      cy.signInAs(role);
      cy.visit(`/odoo/machine-schedule/${booking.id}`);
      cy.intercept("POST", "**/medilab.machine.booking/action_cancel").as("cancelledThroughScreen");
      cy.get(".o_statusbar_buttons button[name=action_cancel]").click();
      cy.contains(".modal:visible", "Cancel this booking?").find(".modal-footer .btn-primary").click();
      cy.wait("@cancelledThroughScreen").its("response.body.error").should("not.exist");
      cy.get(".o_statusbar_buttons button[name=action_cancel]").should("not.exist");
      return cy.then(() => ({ test, booking, eventIds }));
    });
  });
}

// The room bookings of a booking's run: its own, or those of the booking of the same run it joined, as
// the room is booked once, by the booking that holds the run.
export function runRoomEvents(booking) {
  if (booking.room_event_ids.length) return cy.wrap(booking.room_event_ids);
  return callAs(ADMINISTRATOR, "medilab.machine.booking", "search_read", [
    [["machine_id", "=", booking.machine_id[0]], ["starts_at", "=", booking.starts_at], ["status", "=", "scheduled"], ["room_event_ids", "!=", false]],
  ], { fields: ["room_event_ids"] }).then((runs) => [...new Set(runs.flatMap((run) => run.room_event_ids))]);
}

// The notices of an event about a record, and the partners they went to, as the administrator reads them.
export function notices(event, record) {
  return refAs(ADMINISTRATOR, event)
    .then(({ id }) =>
      callAs(ADMINISTRATOR, "mail.message", "search_read", [
        [
          ["model", "=", record.model],
          ["res_id", "=", record.id],
          ["subtype_id", "=", id],
        ],
      ], { fields: ["body"] }),
    )
    .then((messages) =>
      callAs(
        ADMINISTRATOR,
        "mail.notification",
        "search_read",
        [[["mail_message_id", "in", messages.map(({ id }) => id)]]],
        { fields: ["res_partner_id"] },
      ).then((notifications) => ({ messages, partners: notifications.map(({ res_partner_id: [id] }) => id) })),
    );
}

// The partner of the user who signs in with the login.
export function partnerOf(login) {
  return callAs(ADMINISTRATOR, "res.users", "search_read", [[["login", "=", login]]], { fields: ["partner_id"] }).then(
    ([user]) => user.partner_id[0],
  );
}

// A lead test of a received sample, assigned to the tester.
export function assignedLead() {
  return receivedSample().then((sample) => {
    assign(sample);
    return testOf(sample, PARAMETERS.lead).then((test) => ({ sample, test }));
  });
}

// A lead test assigned to the tester and booked on the recommended machine.
export function bookedLead() {
  return assignedLead().then(({ sample, test }) => book(test).then((booking) => ({ sample, test, booking })));
}

// A nitrite test of a received domestic water sample, assigned to the tester.
export function assignedNitrite(options) {
  return receivedSample([PARAMETERS.nitrite], { water: WATERS.domestic, ...options }).then((sample) =>
    assign(sample).then(() => ({ sample, test: sample.tests[0] })),
  );
}

// The dedicated colour-development method has one machine, so this does not fill unrelated machines' queues. The
// machine takes one sample at a time, so the two tests are booked one after the other.
export function bookedOnOneMachine() {
  let taken;
  return oneSampleAtATime()
    .then(() => assignedNitrite())
    .then(({ test }) => book(test))
    .then((booking) => {
      taken = booking;
      return assignedNitrite();
    })
    .then(({ test }) => book(test))
    .then((booking) => {
      expect(booking.machine_id).to.deep.equal(taken.machine_id);
      return [taken, booking];
    });
}

// The machines take one sample at a time for the parameter's methods until releaseFixtures puts their capacity back, so
// each test gets its own interval rather than joining another's.
export function oneSampleAtATime(parameter = PARAMETERS.nitrite) {
  return refAs(ADMINISTRATOR, parameter)
    .then(({ id }) => callAs(ADMINISTRATOR, "medilab.parameter.method", "search_read", [[["parameter_id", "=", id]]], { fields: ["method_id"] }))
    .then((ways) =>
      callAs(ADMINISTRATOR, "medilab.machine.method", "search_read", [[["method_id", "in", ways.map((way) => way.method_id[0])]]], {
        fields: ["machine_id", "method_id", "capacity"],
      }),
    )
    .then((links) => splitSharedRuns(links).then(() => links))
    .then((links) => {
      changedCapacities.push(...links.map(({ id, capacity }) => ({ id, capacity })));
      return callAs(ADMINISTRATOR, "medilab.machine.method", "write", [links.map(({ id }) => id), { capacity: 1 }]);
    });
}

// A scheduled run of several samples, such as the one sol_demo seeds on the UV-Vis, refuses a capacity of 1. The head
// splits it: each sample after the first moves to the earliest free time from the end of the run, which the booking
// form offers.
function splitSharedRuns(links) {
  const linked = (booking) =>
    links.some((link) => link.machine_id[0] === booking.machine_id[0] && link.method_id[0] === booking.method_id[0]);
  return callAs(ADMINISTRATOR, "medilab.machine.booking", "search_read", [[
    ["machine_id", "in", links.map((link) => link.machine_id[0])],
    ["method_id", "in", links.map((link) => link.method_id[0])],
    ["status", "=", "scheduled"],
  ]], { fields: ["machine_id", "method_id", "person_id", "starts_at", "ends_at", "sample_test_id"], order: "id" })
    .then((bookings) => bookings.filter(linked))
    .then((bookings) => bookings.length
      ? callAs(ADMINISTRATOR, "medilab.sample.test", "read", [bookings.map((booking) => booking.sample_test_id[0]), ["sample_id"]])
        .then((tests) => {
          const sampleOf = Object.fromEntries(tests.map((test) => [test.id, test.sample_id[0]]));
          const runs = Cypress._.groupBy(bookings, (booking) =>
            [booking.machine_id[0], booking.method_id[0], booking.starts_at, booking.ends_at].join());
          return Object.values(runs).map((run) => {
            const [first] = run;
            return run.filter((booking) => sampleOf[booking.sample_test_id[0]] !== sampleOf[first.sample_test_id[0]]);
          });
        })
      : [])
    .then((runs) => runs.forEach((extra) => {
      // Each moved sample starts looking where the one before it ends, so the moved samples do not share a run again.
      let from = extra[0]?.ends_at;
      extra.forEach((booking) =>
        cy.then(() => callAs(HEAD, "medilab.machine.booking.book", "get_preview", [booking.id, booking.machine_id[0], booking.person_id[0], from]))
          .then((preview) => {
            const slot = preview.verdict === "conflict" ? preview.earliest : preview.start;
            expect(slot, `a free time for ${booking.sample_test_id[1]} after its shared run`).to.be.a("string");
            return callAs(HEAD, "medilab.machine.booking", "write", [[booking.id], { starts_at: slot }])
              .then(() => callAs(HEAD, "medilab.machine.booking", "read", [[booking.id], ["ends_at"]]))
              .then(([read]) => (from = read.ends_at));
          }));
    }));
}

// A task the head of department gives the tester by hand, planned to start in ten minutes.
export const plannedTask = helper("plannedTask", function plannedTask() {
  const now = Date.now();
  return refAs(HEAD, "sol_laboratory.task_type_general").then((type) =>
    refAs(HEAD, PEOPLE.tester).then((person) =>
      refAs(HEAD, "sol_demo.demo_hr_department_chemistry").then((department) => {
        const name = `Kiểm tra cân phân tích ${now}`;
        return callAs(HEAD, "medilab.task", "create", [
          {
            type_id: type.id,
            name,
            assignee_id: person.id,
            department_id: department.id,
            deadline: odooTime(now + 60 * MINUTE),
            planned_start: odooTime(now + 10 * MINUTE),
            planned_end: odooTime(now + 40 * MINUTE),
          },
        ]).then((id) => {
          ownedTasks.push(id);
          return { model: "medilab.task", id, name };
        });
      }),
    ),
  );
});

// Runs the job that reminds people of what starts within the reminder lead.
export const runReminders = helper("runReminders", function runReminders() {
  return refAs(ADMINISTRATOR, "sol_laboratory.ir_cron_notifications_remind", { context: { active_test: false } }).then(({ id }) =>
    callAs(ADMINISTRATOR, "ir.cron", "method_direct_trigger", [[id]]).should("eq", true),
  );
});

// The scheduling settings as the administrator reads them.
export const settings = helper("settings", function settings() {
  return callAs(ADMINISTRATOR, "res.config.settings", "default_get", [["urgency_hours", "safety_margin_days"]]);
});

// The administrator saves these settings, as the settings screen does.
export const saveSettings = helper("saveSettings", function saveSettings(values) {
  return callAs(ADMINISTRATOR, "res.config.settings", "create", [values]).then((id) =>
    callAs(ADMINISTRATOR, "res.config.settings", "execute", [[id]]),
  );
});

// The stored system parameters of the scheduling settings; a setting never saved has none.
export const storedSettings = helper("storedSettings", function storedSettings() {
  let parameters;
  return callAs(ADMINISTRATOR, "ir.config_parameter", "search_read", [[["key", "in", SETTING_KEYS]]], { fields: ["key", "value"] })
    .then((read) => {
      parameters = read;
      return refAs(ADMINISTRATOR, "sol_laboratory.event_task_reminder");
    })
    .then(({ id }) => callAs(ADMINISTRATOR, "mail.message.subtype", "read", [[id], ["enabled"]]))
    .then(([reminder]) => ({ parameters, reminder }));
});

export const checkpointSettings = helper("checkpointSettings", function checkpointSettings() {
  return storedSettings().then((stored) =>
    task("odooCheckpointSettings", { login: ADMINISTRATOR }, { log: false }).then((checkpoint) => ({ ...stored, checkpoint })),
  );
});

// Removes a setting's stored value, as the administrator does in the system parameters.
export const forgetSetting = helper("forgetSetting", function forgetSetting(key) {
  return callAs(ADMINISTRATOR, "ir.config_parameter", "search", [[["key", "=", key]]]).then(
    (ids) => ids.length && callAs(ADMINISTRATOR, "ir.config_parameter", "unlink", [ids]),
  );
});

// Keep both absent parameters and a disabled reminder exactly as they were before the test.
export const restoreSettings = helper("restoreSettings", function restoreSettings(stored) {
  if (!stored) return cy.wrap(null, { log: false });
  task("odooRestoreSettings", { checkpoint: stored.checkpoint }, { log: false });
  callAs(ADMINISTRATOR, "mail.message.subtype", "write", [[stored.reminder.id], { enabled: stored.reminder.enabled }]);
  return storedSettings().should((restored) => {
    expect(restored.parameters.map(({ key, value }) => ({ key, value })).sort((a, b) => a.key.localeCompare(b.key))).to.deep.equal(
      stored.parameters.map(({ key, value }) => ({ key, value })).sort((a, b) => a.key.localeCompare(b.key)),
    );
    expect(restored.reminder.enabled).to.equal(stored.reminder.enabled);
  });
});

export const enableReminders = helper("enableReminders", function enableReminders() {
  return refAs(ADMINISTRATOR, "sol_laboratory.event_task_reminder").then(({ id }) =>
    callAs(ADMINISTRATOR, "mail.message.subtype", "write", [[id], { enabled: true }]),
  );
});

// Marks tests a fixture created as the test's own, so releaseFixtures cancels them and their bookings.
export function ownTests(ids) {
  ownedTests.push(...ids);
}

export function resetFixtures() {
  ownedTests = [];
  ownedTasks = [];
  changedCapacities = [];
}

// Only this test's work is released. Its open tests are cancelled, as a cancelled booking alone goes back to the plan,
// which books it again for a later test to join. Requests and cancelled history remain available for diagnosis.
export const releaseFixtures = helper("releaseFixtures", function releaseFixtures() {
  if (ownedTests.length) {
    callAs(ADMINISTRATOR, "medilab.sample.test", "search", [
      [
        ["id", "in", ownedTests],
        ["status", "in", ["waiting", "assigned", "testing"]],
      ],
    ]).then((ids) => ids.length && callAs(LAB_HEAD, "medilab.sample.test", "action_cancel", [ids, "The test fixture is over."]));
  }
  if (ownedTasks.length) {
    callAs(HEAD, "medilab.task", "search", [
      [
        ["id", "in", ownedTasks],
        ["status", "not in", ["done", "cancelled"]],
      ],
    ]).then((ids) => ids.length && callAs(HEAD, "medilab.task", "action_cancel", [ids]));
  }
  changedCapacities.forEach(({ id, capacity }) => callAs(ADMINISTRATOR, "medilab.machine.method", "write", [[id], { capacity }]));
  return cy.then(resetFixtures);
});
