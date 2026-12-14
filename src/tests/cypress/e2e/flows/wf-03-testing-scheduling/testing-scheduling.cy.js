import { call, callAs, callRefused, refAs, taskLabel } from "../../../support/odoo";
import { newRecord, openMenu, pick, search, save } from "../../../support/form";
import { MENU } from "../../../support/menus";
import { step } from "../../../support/steps";
import { utcTime } from "../../features/laboratory/scheduling/calendar";
import { ADMIN, odooTime, release, schedulingFixture, typeTime } from "../../features/laboratory/scheduling/setup";
import { eventsGone, scheduleState } from "./state";
import {
  ADMINISTRATOR,
  HEAD,
  OTHER_TESTER,
  PARAMETERS,
  PEOPLE,
  TESTER,
  WATERS,
  assign,
  assignedNitrite,
  awayFromQuarterHour,
  book,
  bookedLead,
  bookedOnOneMachine,
  cancelledThroughScreen,
  checkpointSettings,
  enableReminders,
  notices,
  openBooking,
  partnerOf,
  plannedTask,
  receivedSample,
  releaseFixtures,
  resetFixtures,
  restoreSettings,
  runReminders,
  runRoomEvents,
  saveSettings,
  testingTasks,
} from "./setup";

const ASSIGNED = "sol_laboratory.event_task_assigned";

// Nitrite tests of two domestic water samples received one after the other, assigned to the tester in one dialog.
function nitritesAssignedTogether(first, second) {
  return receivedSample([PARAMETERS.nitrite], { water: WATERS.domestic, ...first }).then((earlier) =>
    receivedSample([PARAMETERS.nitrite], { water: WATERS.domestic, ...second }).then((later) =>
      assign({ tests: [...earlier.tests, ...later.tests] }).then(() => [earlier.tests[0], later.tests[0]]),
    ),
  );
}
const APPROVED = "sol_laboratory.event_machine_booking_approved";
const REMINDER = "task.reminder";
const REASON = "Lý Văn Hùng is available for this analysis.";
const ROOM = "Colorimetry room";
const TASK_FIELDS = ["status", "assignee_id", "assigned_by_id", "department_id", "reassign_reason", "planned_start", "planned_end", "write_date"];

const readTask = (task) => () => callAs(ADMINISTRATOR, "medilab.task", "read", [[task.id], TASK_FIELDS]).then(([read]) => read);

const time = (value) => new Date(`${value}Z`).getTime();

beforeEach(resetFixtures);
afterEach(releaseFixtures);

// A heavy metal tested by Chemistry on bottled water in a way of 7 minutes whose method needs no machine, which the
// tester may test. Yields the parameter's id and its way's id.
function noMachineParameter() {
  const stamp = Date.now();
  const ids = {};
  const refs = {
    department: "sol_demo.demo_hr_department_chemistry",
    field: "sol_demo.demo_testing_field_chemistry",
    group: "sol_demo.demo_parameter_group_heavy_metals",
    water: "sol_demo.demo_sample_type_bottled_water",
    unit: "sol_demo.demo_measurement_unit_mg_l",
    millilitre: "sol_demo.demo_measurement_unit_ml",
    tax: "sol_demo.demo_tax_vat10",
    tester: PEOPLE.tester,
  };
  Object.entries(refs).forEach(([key, xmlId]) => refAs(ADMINISTRATOR, xmlId).then(({ id }) => (ids[key] = id)));
  cy.then(() =>
    callAs(ADMINISTRATOR, "medilab.testing.method", "create", [{
      code: `NM-${stamp}`,
      name: `Bench titration ${stamp}`,
      field_id: ids.field,
      // An order expects the samples its methods state a sampling requirement for.
      sampling_requirement_ids: [[0, 0, {
        sample_type_id: ids.water, amount: 100, unit_id: ids.millilitre, container_type: "Plastic bottle", preservation: "Chilled at 2–8 °C",
      }]],
    }]),
  ).then((method) => (ids.method = method));
  cy.then(() =>
    callAs(ADMINISTRATOR, "medilab.test.parameter", "create", [{ name: `Titrated metal ${stamp}`, group_ids: [[6, 0, [ids.group]]], main_group_id: ids.group }]),
  ).then((parameter) => {
    ids.parameter = parameter;
    callAs(ADMINISTRATOR, "medilab.parameter.price", "create", [{ parameter_id: parameter, list_price: 100000, tax_id: ids.tax }]);
    callAs(ADMINISTRATOR, "medilab.parameter.authorization", "create", [{ person_id: ids.tester, parameter_id: parameter }]);
    return callAs(ADMINISTRATOR, "medilab.parameter.method", "create", [{
      parameter_id: parameter,
      method_id: ids.method,
      department_id: ids.department,
      turnaround_days: 3,
      duration_minutes: 7,
      applicability_ids: [[0, 0, { sample_type_id: ids.water, unit_id: ids.unit, is_default: true }]],
    }]);
  }).then((way) => (ids.way = way));
  return cy.then(() => ({ parameter: ids.parameter, way: ids.way, method: `NM-${stamp}` }));
}

function openTask(task) {
  cy.openRecord({ model: "medilab.task", id: task.id });
}

// Opens the assign dialog from a task's form.
function openAssign() {
  cy.contains(".o_statusbar_buttons button", /^Assign$/).click();
  cy.get(".modal .o_field_widget[name=assignee_id]").should("be.visible");
}

describe("WF-03 baseline assignment and scheduling", () => {
  it("TC-WF03-M partial lets the head of department assign a sample, which reserves the machine and slot the tester sees", () => {
    receivedSample([PARAMETERS.nitrite, PARAMETERS.ph], { water: WATERS.domestic }).then((sample) => {
      const [nitrite] = sample.tests;
      step("The head of department finds the sample's tasks in the department queue");
      cy.signInAs("head_of_chemistry");
      openMenu(MENU.tasks, MENU.departmentQueue);
      search(sample.code);
      // The queue opens each department's group under its name.
      cy.contains(".o_group_header", "Chemistry").should("be.visible");
      step("The head assigns the sample to a tester");
      cy.contains(".o_data_row", taskLabel(nitrite.task)).find("button[name=action_assign_sample]").click();
      cy.get(".modal .o_field_widget[name=task_ids] .o_tag").should("have.length", 2);
      pick("assignee_id", "Đặng Thị Lan");
      cy.get(".modal button[name=action_confirm]").click();
      cy.get(".modal").should("not.exist");
      cy.contains(".o_data_row", taskLabel(nitrite.task)).should("not.exist");
      testingTasks(sample).should((tasks) => {
        expect(tasks).to.have.length(2);
        tasks.forEach((task) => {
          expect(task.status).to.equal("assigned");
          expect(task.assignee_id[1]).to.equal("Đặng Thị Lan");
        });
      });

      // Assigning tells the tester of each task.
      partnerOf(TESTER).then((tester) =>
        sample.tests.forEach((test) =>
          notices(ASSIGNED, test.task).should(({ partners }) => expect(partners).to.deep.equal([tester])),
        ),
      );

      step("The plan reserves the slot it found for the tester, who is told of it");
      openBooking(nitrite).then((booking) => {
        expect(booking.status).to.equal("scheduled");
        expect(booking.person_id[1]).to.equal("Đặng Thị Lan");
        expect(booking.machine_id).to.be.an("array");
        partnerOf(TESTER).then((tester) =>
          notices(APPROVED, booking).should(({ partners }) => expect(partners).to.deep.equal([tester])),
        );

        step("The tester opens the task from My Tasks, which needs no approval");
        cy.signInAs("tester");
        openMenu(MENU.tasks, MENU.myTasks);
        search(nitrite.task.name);
        cy.contains(".o_data_row", taskLabel(nitrite.task)).click();
        cy.get(".o_ml_tw_drawer").should("be.visible").and("not.contain", "Approve Booking");

        step("The booking shows in the machine schedule and in the tester's calendar");
        openMenu(MENU.laboratory, MENU.schedule, MENU.machineSchedule);
        cy.get(".o_switch_view.o_list").click();
        search(booking.machine_id[1], { field: "Machine" });
        cy.contains(".o_data_row", booking.display_name).should("contain", booking.machine_id[1]).and("be.visible");
        call("calendar.event", "read", [[booking.calendar_event_id[0]], ["start", "stop", "partner_ids", "alarm_ids"]]).then(([event]) => {
          expect(event.start).to.equal(booking.starts_at);
          expect(event.stop).to.equal(booking.ends_at);
          call("res.users", "search_read", [[["login", "=", TESTER]]], { fields: ["partner_id"] }).then(([user]) => {
            expect(event.partner_ids).to.include(user.partner_id[0]);
          });
          // The reminder job reminds of the booking; Odoo's own alarm would remind twice.
          expect(event.alarm_ids).to.be.empty;
        });
        cy.readRecord(nitrite.task, ["planned_start", "planned_end"]).should((task) => {
          expect(task.planned_start).to.equal(booking.starts_at);
          expect(task.planned_end).to.equal(booking.ends_at);
        });
        openMenu(MENU.calendar);
        cy.get(".o_switch_view.o_list").click();
        search(sample.code, { facet: false });
        cy.contains(".o_data_row", `${booking.machine_id[1]}: ${booking.display_name}`).should("be.visible");
      });
    });
  });

  it("TC-WF03-A1 partial lets a tester claim an unassigned task of their department", () => {
    receivedSample().then(({ tests: [lead] }) => {
      step("The tester claims an unassigned task of their department");
      cy.signInAs("tester");
      cy.visit("/odoo/awaiting-tasks");
      search(lead.task.name);
      cy.contains(".o_data_row", taskLabel(lead.task)).find("button[name=action_claim]").click();
      cy.contains(".o_data_row", taskLabel(lead.task)).should("not.exist");
      step("The task shows in the tester's My Tasks, assigned to them");
      cy.visit("/odoo/my-tasks");
      search(lead.task.name);
      cy.contains(".o_data_row", taskLabel(lead.task)).should("be.visible");
      readTask(lead.task)().should((task) => {
        expect(task.status).to.equal("assigned");
        expect(task.assignee_id[1]).to.equal("Đặng Thị Lan");
      });
      cy.readRecord(lead.task, ["assigned_by_id"]).its("assigned_by_id.1").should("eq", "Đặng Thị Lan");
      notices(ASSIGNED, lead.task).should(({ messages }) => expect(messages, "claiming notifies nobody").to.be.empty);
    });
  });

  it("TC-WF03-E1 partial lets the head of department move a testing task to another person with a reason, and keeps it in its department", () => {
    bookedLead().then(({ test, booking }) => {
      const task = { model: "medilab.task", id: booking.task_id[0] };
      step("The head of department moves the task to another person, with a reason");
      cy.signInAs("head_of_chemistry");
      openTask(task);
      openAssign();
      pick("assignee_id", "Lý Văn Hùng");
      cy.get(".modal .o_field_widget[name=reason] textarea").type(REASON);
      cy.get(".modal button[name=action_confirm]").click();
      cy.get(".modal").should("not.exist");
      readTask(task)().should((read) => {
        expect(read.assignee_id[1]).to.equal("Lý Văn Hùng");
        expect(read.reassign_reason).to.equal(REASON);
      });
      // The booking returns to the plan, which reserves a slot in the new assignee's working time, and the new assignee
      // is told of the task and of the booking.
      step("The booking goes back to the plan, which reserves a slot for the new assignee");
      openBooking(test, HEAD).should((moved) => {
        expect(moved.person_id[1]).to.equal("Lý Văn Hùng");
        expect(moved.status).to.equal("scheduled");
      });
      openBooking(test, HEAD).then((reserved) =>
        partnerOf(OTHER_TESTER).then((newTester) => {
          notices(ASSIGNED, task).should(({ partners }) => expect(partners).to.include(newTester));
          notices(APPROVED, reserved).should(({ partners }) => expect(partners).to.include(newTester));
        }),
      );
      scheduleState(test).then((state) => {
        const moved = state.bookings.find(({ status }) => status === "scheduled");
        expect(state.tasks[0].planned_start).to.equal(moved.starts_at);
        expect(state.tasks[0].planned_end).to.equal(moved.ends_at);
        const event = state.events.find(({ id }) => id === moved.calendar_event_id[0]);
        callAs(ADMINISTRATOR, "res.users", "search_read", [[["login", "=", "demo.chemistry_tester"]]], { fields: ["partner_id"] }).then(([user]) =>
          expect(event.partner_ids).to.deep.equal([user.partner_id[0]]),
        );
        expect(event.start).to.equal(moved.starts_at);
        expect(event.stop).to.equal(moved.ends_at);
      });

      // A testing task stays in the department of its way of testing: the dialog locks it, and the server refuses a move.
      step("The head cannot move the testing task to another department");
      openTask(task);
      openAssign();
      cy.get(".modal .o_field_widget[name=department_id]")
        .should("have.class", "o_readonly_modifier")
        .and("contain", "Chemistry")
        .find("input")
        .should("not.exist");
      cy.contains(".modal .modal-footer button", "Discard").click();
      cy.get(".modal").should("not.exist");
      scheduleState(test).then((before) =>
        refAs(HEAD, "sol_demo.demo_hr_department_microbiology").then(({ id }) => {
          const context = { active_ids: [task.id] };
          callAs(HEAD, "medilab.task.reassign", "create", [{ department_id: id, assignee_id: false, reason: "Only Microbiology can test this sample now." }], {
            context,
          }).then((wizard) =>
            callRefused("medilab.task.reassign", "action_confirm", [[wizard]], { context }).should(
              "eq",
              "These testing tasks stay in Chemistry, which tests them.",
            ),
          );
          scheduleState(test).should("deep.equal", before);
          expect(before.tasks[0].department_id[1]).to.equal("Chemistry");
          expect(before.tasks[0].assignee_id[1]).to.equal("Lý Văn Hùng");
          expect(before.bookings.filter(({ status }) => status === "scheduled")).to.have.length(1);
        }),
      );
    });
  });

  it("TC-SF10-A2 partial lets the tester cancel a booking, and its test goes back to the plan", () => {
    cancelledThroughScreen("tester").then(({ test, booking, eventIds }) => {
      cy.readRecord(booking, ["status", "calendar_event_id"]).should((read) => {
        expect(read.status).to.equal("cancelled");
        expect(read.calendar_event_id).to.equal(false);
      });
      eventsGone(eventIds);
      cy.readRecord(test, ["status"]).its("status").should("eq", "assigned");
      scheduleState(test).then((before) => {
        callRefused("medilab.machine.booking", "action_cancel", [[booking.id]]).should("eq", "Only a scheduled booking can be cancelled.");
        scheduleState(test).should("deep.equal", before);
      });
      // The freed slot is free again, so the plan reserves the assigned test a slot that ends no later.
      openBooking(test).should((replacement) => {
        expect(replacement.id).not.to.equal(booking.id);
        expect(replacement.status).to.equal("scheduled");
        expect(time(replacement.ends_at)).to.be.at.most(time(booking.ends_at));
      });
      openBooking(test).then((replacement) => {
        runRoomEvents(replacement).should("have.length", 1);
        cy.readRecord({ model: "medilab.task", id: booking.task_id[0] }, ["planned_start", "planned_end"]).should((task) => {
          expect(task.planned_start).to.equal(replacement.starts_at);
          expect(task.planned_end).to.equal(replacement.ends_at);
        });
      });
    });
  });

  it("TC-WF03-A2 partial creates a machine and step-room booking when the plan reserves it and keeps them together", () => {
    step("The head of department assigns a test with a step in a bookable room, whose slot the plan reserves");
    assignedNitrite().then(({ sample, test }) => {
      cy.signInAs("tester");
      openBooking(test).then((booking) => {
        step("The machine booking holds its room booking, on the tester's calendar");
        cy.visit(`/odoo/machine-schedule/${booking.id}`);
        cy.get("button.nav-link[name=room_bookings]").click();
        cy.contains(".o_field_widget[name=room_event_ids] .o_data_row", ROOM).should("be.visible");
        cy.readRecord(booking, ["starts_at", "room_event_ids"]).then((read) => {
          call(
            "calendar.event",
            "search_read",
            [
              [
                ["id", "in", read.room_event_ids],
                ["partner_ids.user_ids.login", "=", TESTER],
              ],
            ],
            {
              fields: ["start", "stop", "location_id"],
            },
          ).should((events) => {
            expect(events).to.have.length(1);
            expect(events[0].location_id[1]).to.contain(ROOM);
            // Colour development follows 15 minutes of preparation and lasts 30 minutes.
            expect(time(events[0].start) - time(read.starts_at)).to.equal(15 * 60000);
            expect(time(events[0].stop) - time(read.starts_at)).to.equal(45 * 60000);
          });
          step("The room booking cannot be removed apart from the machine booking");
          scheduleState(test).then((before) => {
            callRefused("calendar.event", "unlink", [read.room_event_ids]).should("contain", "Move or cancel the machine booking");
            scheduleState(test).should("deep.equal", before);
            callRefused("calendar.event", "write", [read.room_event_ids, { active: false }]).should("contain", "Move or cancel the machine booking");
            scheduleState(test).should("deep.equal", before);
          });
        });
        step("The room booking shows in the room's schedule and the tester's calendar");
        cy.visit("/odoo/location-bookings?view_type=list");
        search(sample.code);
        cy.contains(".o_data_row", sample.code).should("contain", ROOM).and("be.visible");
        cy.visit("/odoo/calendar?view_type=list");
        search(sample.code);
        cy.contains(".o_data_row", ROOM).should("be.visible");
      });
    });
  });

  // Generated by Cypress Author on 2026-11-20.
  it("TC-WF03-A2 partial books a no-machine way for its rounded duration with default capacity", () => {
    noMachineParameter().then(({ parameter, way, method }) =>
      receivedSample([parameter]).then(({ tests: [test] }) => {
        assign({ tests: [test] });
        openBooking(test).should((booking) => {
          expect(booking.status).to.equal("scheduled");
          expect(booking.machine_id).to.equal(false);
          expect(booking.method_id[1]).to.equal(method);
          expect(booking.calendar_event_id).to.be.an("array");
          expect(booking.room_event_ids).to.be.empty;
          expect(time(booking.ends_at) - time(booking.starts_at)).to.equal(15 * 60000);
        });
        callAs(ADMINISTRATOR, "medilab.parameter.method", "read", [[way], ["capacity"]]).should(([read]) => {
          expect(read.capacity).to.equal(1);
        });
      }),
    );
  });

  it("TC-F23-01 assigns all of a sample's testing tasks in the department to one person, who is told of each", () => {
    receivedSample([PARAMETERS.lead, PARAMETERS.ph, PARAMETERS.coliforms]).then((sample) => {
      const [lead, ph, coliforms] = sample.tests;
      step("The head of department assigns the sample from one of its tasks in the department queue");
      cy.signInAs("head_of_chemistry");
      openMenu(MENU.tasks, MENU.departmentQueue);
      search(sample.code);
      cy.contains(".o_data_row", taskLabel(lead.task)).find("button[name=action_assign_sample]").click();
      // The dialog takes the sample's tasks of Chemistry, not the one Microbiology tests.
      cy.get(".modal .o_field_widget[name=task_ids] .o_tag").should("have.length", 2);
      pick("assignee_id", "Đặng Thị Lan");
      cy.get(".modal button[name=action_confirm]").click();
      cy.get(".modal").should("not.exist");

      step("Both Chemistry tasks are the tester's, and the Microbiology task still waits in its queue");
      refAs(HEAD, PEOPLE.tester).then((person) =>
        testingTasks(sample).should((tasks) => {
          expect(tasks).to.have.length(3);
          for (const test of [lead, ph]) {
            const task = tasks.find(({ id }) => id === test.task.id);
            expect(task.status, task.name).to.equal("assigned");
            expect(task.assignee_id[0], task.name).to.equal(person.id);
          }
          expect(tasks.find(({ id }) => id === coliforms.task.id)).to.include({ status: "open", assignee_id: false });
        }),
      );

      step("The tester is told of each task assigned, and nobody of the task left waiting");
      partnerOf(TESTER).then((tester) =>
        [lead, ph].forEach((test) => notices(ASSIGNED, test.task).should(({ partners }) => expect(partners).to.deep.equal([tester]))),
      );
      notices(ASSIGNED, coliforms.task).should(({ messages }) => expect(messages).to.be.empty);
    });
  });

  it("TC-F23-03 rejects a claim from a stale list without changing the winner", () => {
    receivedSample().then(({ tests: [lead] }) => {
      cy.signInAs("chemistry_tester");
      cy.visit("/odoo/awaiting-tasks");
      search(lead.task.name);
      cy.contains(".o_data_row", taskLabel(lead.task)).should("be.visible");
      callAs(TESTER, "medilab.task", "action_claim", [[lead.task.id]]);
      cy.expectRefusal({
        read: () => scheduleState(lead),
        action: () => cy.contains(".o_data_row", taskLabel(lead.task)).find("button[name=action_claim]").click(),
        message: `${lead.task.name} is already claimed.`,
      });
      cy.visit("/odoo/awaiting-tasks");
      search(lead.task.name);
      cy.get(".o_list_renderer").should("not.contain", lead.task.name);
      readTask(lead.task)().its("assignee_id.1").should("eq", "Đặng Thị Lan");
      cy.visit("/odoo/my-tasks");
      search(lead.task.name);
      cy.get(".o_list_renderer").should("not.contain", lead.task.name);
      cy.signInAs("tester");
      cy.visit("/odoo/my-tasks");
      search(lead.task.name);
      cy.contains(".o_data_row", taskLabel(lead.task)).should("be.visible");
    });
  });

  it("TC-F23-03 hides another department's task and refuses its claim over RPC", () => {
    receivedSample([PARAMETERS.coliforms]).then(({ tests: [coliforms] }) => {
      cy.signInAs("tester");
      cy.visit("/odoo/awaiting-tasks");
      search(coliforms.task.name);
      cy.get(".o_list_renderer").should("not.contain", coliforms.task.name);
      scheduleState(coliforms).then((before) => {
        callRefused("medilab.task", "action_claim", [[coliforms.task.id]]).should(
          "eq",
          `${coliforms.task.name} waits in a queue you do not belong to.`,
        );
        scheduleState(coliforms).should("deep.equal", before);
      });
      callAs(ADMINISTRATOR, "medilab.task", "read", [[coliforms.task.id], ["status", "assignee_id"]]).should(([task]) => {
        expect(task.status).to.equal("open");
        expect(task.assignee_id).to.equal(false);
      });
    });
  });

  it("TC-F23-03 preserves reservations after a missing reason and lets the head retry", () => {
    assignedNitrite().then(({ test: lead }) => {
      book(lead);
      cy.signInAs("head_of_chemistry");
      openTask(lead.task);
      openAssign();
      pick("assignee_id", "Lý Văn Hùng");
      // The screen marks the empty reason as a required field and keeps the dialog open.
      scheduleState(lead).then((before) => {
        cy.get(".modal .o_field_widget[name=reason]").should("not.have.class", "o_field_invalid");
        cy.get(".modal button[name=action_confirm]").click();
        cy.get(".modal .o_field_widget[name=reason]").should("have.class", "o_field_invalid");
        scheduleState(lead).should("deep.equal", before);
      });
      scheduleState(lead).then((before) =>
        refAs(HEAD, PEOPLE.chemistryTester).then((person) => {
          callRefused("medilab.task", "write", [[lead.task.id], { assignee_id: person.id }]).should(
            "eq",
            `Give a reason for moving ${lead.task.name} to another person or department.`,
          );
          scheduleState(lead).should("deep.equal", before);
        }),
      );
      cy.get(".modal .o_field_widget[name=reason] textarea").type(REASON);
      cy.get(".modal button[name=action_confirm]").click();
      cy.get(".modal").should("not.exist");
      scheduleState(lead).should((after) => {
        expect(after.tasks[0].assignee_id[1]).to.equal("Lý Văn Hùng");
        expect(after.tasks[0].reassign_reason).to.equal(REASON);
        // The plan reserves the new assignee's slot with its machine and room events.
        const open = after.bookings.filter(({ status }) => status !== "cancelled");
        expect(open).to.have.length(1);
        expect(open[0].person_id[1]).to.equal("Lý Văn Hùng");
        expect(open[0].status).to.equal("scheduled");
        expect(after.events.filter(({ active }) => active)).to.have.length(2);
      });
    });
  });
});

describe("WF-03 planned OverTime", () => {
  let fixture;
  let overtime;

  beforeEach(() => {
    fixture = undefined;
    overtime = undefined;
    return schedulingFixture(1, (created) => (fixture = created));
  });

  afterEach(() => {
    const removeOvertime = overtime ? callAs(ADMIN, "medilab.overtime", "unlink", [[overtime]]) : null;
    return cy.then(() => removeOvertime).then(() => release(fixture));
  });

  // Added by Cypress Author on 2026-11-18.
  it("TC-WF03-A3 lets the head record OverTime and move the tester's booking into it", () => {
    const [booking] = fixture.bookings;
    const working = fixture.slots[0];
    const day = new Intl.DateTimeFormat("en-CA", { timeZone: fixture.resourceZone }).format(new Date(`${working}Z`));
    const evening = odooTime(utcTime(day, 20, fixture.resourceZone));
    const night = odooTime(utcTime(day, 24, fixture.resourceZone));
    const reason = "Urgent lead results are due before the internal due date.";
    const fields = ["person_id", "starts_at", "ends_at", "reason", "create_uid", "write_date"];

    step("The head records planned OverTime for the tester without an HR overtime shift");
    cy.signInAs("head_of_chemistry");
    newRecord(() => openMenu(MENU.laboratory, MENU.schedule, MENU.overtime));
    pick("person_id", "Đặng Thị Lan");
    typeTime(evening, fixture.displayZone);
    typeTime(night, fixture.displayZone, "ends_at");
    cy.get('.o_field_widget[name="reason"] textarea').type(reason);
    save();
    return cy.location("pathname").should("match", /\/odoo\/overtimes\/\d+$/).then((path) => {
      overtime = Number(path.split("/").pop());
      return callAs(ADMIN, "medilab.overtime", "read", [[overtime], fields]).then(([recorded]) => {
        expect(recorded.person_id[0]).to.equal(fixture.tester);
        expect([recorded.starts_at, recorded.ends_at, recorded.reason]).to.deep.equal([evening, night, reason]);
        step("The head moves the tester's scheduled booking into the recorded OverTime");
        cy.openRecord({ model: "medilab.machine.booking", id: booking });
        typeTime(evening, fixture.displayZone);
        cy.intercept("POST", "/web/dataset/call_kw/medilab.machine.booking/web_save").as("savedBooking");
        save();
        cy.wait("@savedBooking");
        cy.readRecord({ model: "medilab.machine.booking", id: booking }, ["starts_at", "status"]).should((moved) => {
          expect(moved.starts_at).to.equal(evening);
          expect(moved.status).to.equal("scheduled");
        });
        callAs(ADMIN, "medilab.overtime", "read", [[overtime], fields]).should("deep.equal", [recorded]);
      });
    });
  });
});

describe("WF-03 feature acceptance criteria", () => {
  let stored;
  beforeEach(() => {
    stored = undefined;
    return checkpointSettings().then((snapshot) => {
      stored = snapshot;
      return enableReminders();
    });
  });
  afterEach(() => restoreSettings(stored));

  it("TC-F24-02 the department plan places due-soon work before other work, then earlier arrivals first", () => {
    saveSettings({ urgency_hours: 12 * 24 });
    // Both tests are assigned together, so one plan places them in its order.
    nitritesAssignedTogether({ days: 60 }, { days: 12 }).then(([ordinary, dueSoon]) =>
      openBooking(dueSoon).then((first) =>
        openBooking(ordinary).then((second) => {
          expect([first.status, second.status]).to.deep.equal(["scheduled", "scheduled"]);
          expect(first.machine_id).to.deep.equal(second.machine_id);
          expect(time(first.ends_at)).to.be.at.most(time(second.starts_at));
          expect(time(first.ends_at) - time(first.starts_at)).to.equal(60 * 60000);
        }),
      ),
    );
    nitritesAssignedTogether({ days: 60 }, { days: 60 }).then(([older, newer]) =>
      openBooking(older).then((first) =>
        openBooking(newer).then((second) => {
          expect(first.machine_id).to.deep.equal(second.machine_id);
          expect(time(first.ends_at)).to.be.at.most(time(second.starts_at));
          expect(time(second.ends_at) - time(second.starts_at)).to.equal(60 * 60000);
        }),
      ),
    );
    bookedLead().then(({ booking }) =>
      callAs(ADMINISTRATOR, "medilab.machine.method", "search_read", [[
        ["machine_id", "=", booking.machine_id[0]],
        ["method_id", "=", booking.method_id[0]],
      ]], {
        fields: ["duration_minutes"],
      }).then(([link]) => {
        expect((time(booking.ends_at) - time(booking.starts_at)) / 60000).to.equal(Math.ceil(link.duration_minutes / 15) * 15);
      }),
    );
  });

  it("TC-F24-03 refuses moving a booking onto another booking of the same machine", () => {
    bookedOnOneMachine().then(([taken, booking]) => {
      cy.signInAs("tester");
      const test = { id: booking.sample_test_id[0] };
      // A start a quarter of an hour into the other booking overlaps it; the very same slot would join its run.
      const overlapping = new Date(time(taken.starts_at) + 15 * 60000).toISOString().slice(0, 19).replace("T", " ");
      scheduleState(test).then((before) => {
        const refusal = `${booking.machine_id[1]} is not free for ${booking.display_name} at that time.`;
        callRefused("medilab.machine.booking", "write", [[booking.id], { starts_at: overlapping }]).should(
          "match",
          new RegExp(`^${Cypress._.escapeRegExp(refusal)} The earliest free time is .+\\.$`),
        );
        scheduleState(test).should("deep.equal", before);
      });
      cy.readRecord(booking, ["starts_at", "ends_at", "status"]).should("deep.include", {
        starts_at: booking.starts_at,
        ends_at: booking.ends_at,
        status: "scheduled",
      });
    });
  });

  it("TC-F25-01 shows a booking on the person's calendar, the machine's schedule and the to-do list", () => {
    assignedNitrite().then(({ sample, test }) => {
      awayFromQuarterHour();
      book(test).then((booking) => {
        const event = `${booking.machine_id[1]}: ${booking.display_name}`;
        step("The tester finds the booking on their calendar, at its time");
        cy.signInAs("tester");
        openMenu(MENU.calendar);
        cy.get(".o_switch_view.o_list").click();
        cy.location("search").should("contain", "view_type=list");
        search(sample.code, { facet: false });
        cy.contains(".o_data_row", event).should("be.visible");
        partnerOf(TESTER).then((tester) =>
          call("calendar.event", "read", [[booking.calendar_event_id[0]], ["name", "start", "stop", "partner_ids"]])
            .its("0")
            .should("deep.include", { name: event, start: booking.starts_at, stop: booking.ends_at, partner_ids: [tester] }),
        );

        step("The booking is on the machine's schedule");
        openMenu(MENU.laboratory, MENU.schedule, MENU.machineSchedule);
        cy.get(".o_switch_view.o_list").click();
        cy.location("search").should("contain", "view_type=list");
        search(booking.machine_id[1], { field: "Machine" });
        cy.contains(".o_data_row", booking.display_name).should("contain", booking.machine_id[1]).and("be.visible");

        step("The tester's to-do list shows the testing task, planned at the booking's time");
        openMenu(MENU.tasks, MENU.myTasks);
        search(test.task.name);
        cy.contains(".o_data_row", taskLabel(test.task)).should("be.visible");
        cy.readRecord(test.task, ["planned_start", "planned_end"]).should("include", { planned_start: booking.starts_at, planned_end: booking.ends_at });
      });
    });
  });

  it("TC-F25-02 reminds the person of a planned task once, 15 minutes before it starts", () => {
    plannedTask().then((task) => {
      runReminders();
      runReminders();
      cy.signInAs("tester");
      call(
        "mail.message",
        "search_read",
        [
          [
            ["model", "=", "medilab.task"],
            ["res_id", "=", task.id],
            ["subtype_id.code", "=", REMINDER],
            ["needaction", "=", true],
          ],
        ],
        {
          fields: ["subject", "notification_ids"],
        },
      ).should((messages) => {
        expect(messages).to.have.length(1);
        expect(messages[0].subject).to.equal(task.name);
      });
      callAs(ADMINISTRATOR, "mail.notification", "search_count", [
        [
          ["mail_message_id.model", "=", "medilab.task"],
          ["mail_message_id.res_id", "=", task.id],
          ["mail_message_id.subtype_id.code", "=", REMINDER],
          ["res_partner_id.user_ids.login", "=", TESTER],
        ],
      ]).should("eq", 1);
    });
  });

  it("TC-F25-03 notifies nobody of an event the administrator turned off, and keeps a mandatory event on", () => {
    cy.signInAs("administrator");
    cy.visit("/odoo/notification-events");
    cy.contains(".o_data_row", "task.reminder").click();
    cy.get(".o_field_widget[name=enabled] input").uncheck();
    cy.get(".o_form_button_save").click();
    cy.get(".o_form_button_save").should("not.be.visible");
    plannedTask().then((task) => {
      runReminders();
      callAs(ADMINISTRATOR, "mail.message", "search_count", [
        [
          ["model", "=", "medilab.task"],
          ["res_id", "=", task.id],
          ["subtype_id.code", "=", REMINDER],
        ],
      ]).should("eq", 0);
    });
    cy.visit("/odoo/notification-events");
    cy.contains(".o_data_row", "test_result.rejected").click();
    cy.get(".o_field_widget[name=enabled] input").should("be.disabled");
    refAs(ADMINISTRATOR, "sol_laboratory.event_test_result_rejected").then((event) =>
      cy.readRecord(event, ["enabled", "mandatory", "write_date"]).then((before) => {
        callRefused("mail.message.subtype", "write", [[event.id], { enabled: false }]).should("eq", "A mandatory event cannot be turned off.");
        cy.readRecord(event, ["enabled", "mandatory", "write_date"]).should("deep.equal", before);
      }),
    );
  });
});
