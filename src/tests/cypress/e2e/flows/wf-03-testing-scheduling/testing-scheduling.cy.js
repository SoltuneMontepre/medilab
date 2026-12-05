import { call, callAs, callRefused, refAs } from "../../../support/odoo";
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
  approveThroughScreen,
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
  recommendation,
  releaseFixtures,
  resetFixtures,
  restoreSettings,
  runReminders,
  saveSettings,
  testingTasks,
} from "./setup";

const ASSIGNED = "sol_laboratory.event_task_assigned";
const APPROVED = "sol_laboratory.event_machine_booking_approved";
const REMINDER = "task.reminder";
const REASON = "Lý Văn Hùng is available for this analysis.";
const ROOM = "Colorimetry room";
const TASK_FIELDS = ["status", "assignee_id", "assigned_by_id", "department_id", "reassign_reason", "planned_start", "planned_end", "write_date"];

const readTask = (task) => () => callAs(ADMINISTRATOR, "medilab.task", "read", [[task.id], TASK_FIELDS]).then(([read]) => read);

const time = (value) => new Date(`${value}Z`).getTime();
let originalNoMachineWay;

beforeEach(() => {
  originalNoMachineWay = undefined;
  resetFixtures();
});
afterEach(() => {
  const restore = originalNoMachineWay
    ? callAs(ADMINISTRATOR, "medilab.parameter.method", "write", [[originalNoMachineWay.id], originalNoMachineWay.values])
    : cy.wrap(null);
  return restore.then(releaseFixtures);
});

function openTask(task) {
  cy.openRecord({ model: "medilab.task", id: task.id });
}

// Opens the assign dialog from a task's form.
function openAssign() {
  cy.contains(".o_statusbar_buttons button", /^Assign$/).click();
  cy.get(".modal .o_field_widget[name=assignee_id]").should("be.visible");
}

describe("WF-03 baseline assignment and scheduling", () => {
  it("TC-WF03-M partial lets the head of department assign a sample, then approve the recommended machine and slot the tester sees", () => {
    receivedSample([PARAMETERS.nitrite, PARAMETERS.ph], { water: WATERS.domestic }).then((sample) => {
      const [nitrite] = sample.tests;
      step("The head of department finds the sample's tasks in the department queue");
      cy.signInAs("head_of_department");
      openMenu(MENU.tasks, MENU.departmentQueue);
      search(sample.code, { grouped: true });
      // The queue opens each department's group under its name.
      cy.contains(".o_group_header", "Chemistry").should("be.visible");
      step("The head assigns the sample to a tester");
      cy.contains(".o_data_row", nitrite.task.name).find("button[name=action_assign_sample]").click();
      cy.get(".modal .o_field_widget[name=task_ids] .o_tag").should("have.length", 2);
      pick("assignee_id", "Đặng Thị Lan");
      cy.get(".modal button[name=action_confirm]").click();
      cy.get(".modal").should("not.exist");
      cy.contains(".o_data_row", nitrite.task.name).should("not.exist");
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

      step("The tester opens the task from My Tasks");
      cy.signInAs("tester");
      awayFromQuarterHour();
      openMenu(MENU.tasks, MENU.myTasks);
      search(nitrite.task.name);
      cy.contains(".o_data_row", nitrite.task.name).click();
      cy.get(".o_form_view").should("be.visible");
      step("The tester sees the recommended machine and slot without reserving it");
      cy.get(".o_field_widget[name=recommended_machine_id]").should("be.visible");
      // The tester reads the proposed slot but cannot reserve it, and it reserves nothing.
      cy.get(".o_statusbar_buttons button[name=action_approve_booking]").should("not.exist");
      openBooking(nitrite).should((proposed) => {
        expect(proposed.status).to.equal("proposed");
        expect(proposed.calendar_event_id).to.equal(false);
      });
      recommendation(nitrite).then((recommended) => {
        cy.get(".o_field_widget[name=recommended_machine_id]").should("contain", recommended.recommended_machine_id[1]);
        step("The head of department approves the recommended machine and slot");
        cy.signInAs("head_of_department");
        cy.openRecord(nitrite);
        approveThroughScreen();
        cy.signInAs("tester");
        openBooking(nitrite).then((booking) => {
          expect(booking.status).to.equal("scheduled");
          expect(booking.machine_id[0]).to.equal(recommended.recommended_machine_id[0]);
          expect(booking.starts_at).to.equal(recommended.recommended_start);
          expect(booking.ends_at).to.equal(recommended.recommended_end);
          partnerOf(TESTER).then((tester) =>
            notices(APPROVED, booking).should(({ partners }) => expect(partners).to.deep.equal([tester])),
          );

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
  });

  it("TC-WF03-A1 partial lets a tester claim an unassigned task of their department", () => {
    receivedSample().then(({ tests: [lead] }) => {
      step("The tester claims an unassigned task of their department");
      cy.signInAs("tester");
      cy.visit("/odoo/awaiting-tasks");
      search(lead.task.name);
      cy.contains(".o_data_row", lead.task.name).find("button[name=action_claim]").click();
      cy.contains(".o_data_row", lead.task.name).should("not.exist");
      step("The task shows in the tester's My Tasks, assigned to them");
      cy.visit("/odoo/my-tasks");
      search(lead.task.name);
      cy.contains(".o_data_row", lead.task.name).should("be.visible");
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
      cy.signInAs("head_of_department");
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
      // The booking returns to the plan, which proposes a slot in the new assignee's working time; the head approves
      // it, and the new assignee is told of the task and of the booking.
      step("The booking goes back to the plan, and the head approves the proposed slot");
      openBooking(test, HEAD).should((moved) => {
        expect(moved.person_id[1]).to.equal("Lý Văn Hùng");
        expect(moved.status).to.equal("proposed");
        expect(moved.calendar_event_id).to.equal(false);
      });
      callAs(HEAD, "medilab.machine.booking", "action_approve", [[booking.id]]);
      openBooking(test, HEAD).should("have.property", "status", "scheduled");
      partnerOf(OTHER_TESTER).then((newTester) => {
        notices(ASSIGNED, task).should(({ partners }) => expect(partners).to.include(newTester));
        notices(APPROVED, booking).should(({ partners }) => expect(partners).to.include(newTester));
      });
      scheduleState(test).then((state) => {
        const moved = state.bookings.find(({ id }) => id === booking.id);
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
          expect(before.bookings.find(({ id: bookingId }) => bookingId === booking.id).status).to.equal("scheduled");
        }),
      );
    });
  });

  it("TC-SF10-A2 partial lets the tester cancel a booking, and its slot goes back to the queue", () => {
    cancelledThroughScreen("tester").then(({ test, booking, eventIds }) => {
      cy.readRecord(booking, ["status", "calendar_event_id"]).should((read) => {
        expect(read.status).to.equal("cancelled");
        expect(read.calendar_event_id).to.equal(false);
      });
      cy.readRecord({ model: "medilab.task", id: booking.task_id[0] }, ["planned_start", "planned_end"]).should((task) => {
        expect(task.planned_start).to.equal(false);
        expect(task.planned_end).to.equal(false);
      });
      eventsGone(eventIds);
      cy.readRecord(test, ["status"]).its("status").should("eq", "assigned");
      scheduleState(test).then((before) => {
        callRefused("medilab.machine.booking", "action_cancel", [[booking.id]]).should("eq", "Only a scheduled booking can be cancelled.");
        scheduleState(test).should("deep.equal", before);
      });
      // The freed slot is offered again, so the test is recommended a slot that ends no later, which the head approves.
      cy.signInAs("head_of_department");
      cy.openRecord(test);
      cy.get(".o_statusbar_buttons button[name=action_approve_booking]").should("be.visible");
      recommendation(test).its("recommended_end").should("be.a", "string").then(time).should("be.at.most", time(booking.ends_at));
      approveThroughScreen();
      openBooking(test).should((replacement) => {
        expect(replacement.id).not.to.equal(booking.id);
        expect(replacement.status).to.equal("scheduled");
        expect(replacement.room_event_ids).to.have.length(1);
      });
    });
  });

  it("TC-WF03-A2 partial creates a machine and step-room booking when the head approves it and keeps them together", () => {
    assignedNitrite().then(({ sample, test }) => {
      step("The head of department approves a test with a step in a bookable room");
      cy.signInAs("head_of_department");
      cy.openRecord(test);
      approveThroughScreen();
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
    refAs(ADMINISTRATOR, "sol_demo.demo_parameter_method_ph_water").then(({ id }) =>
      callAs(ADMINISTRATOR, "medilab.parameter.method", "read", [[id], ["duration_minutes", "capacity"]]).then(([way]) => {
        originalNoMachineWay = { id, values: { duration_minutes: way.duration_minutes } };
        callAs(ADMINISTRATOR, "medilab.parameter.method", "write", [[id], { duration_minutes: 7 }]);
      }),
    );
    receivedSample([PARAMETERS.ph]).then(({ tests: [ph] }) => {
      assign({ tests: [ph] });
      awayFromQuarterHour();
      cy.signInAs("head_of_department");
      cy.openRecord(ph);
      approveThroughScreen();
      openBooking(ph).should((booking) => {
        expect(booking.status).to.equal("scheduled");
        expect(booking.machine_id).to.equal(false);
        expect(booking.method_id[1]).to.equal("TCVN 6492:2011 (ISO 10523:2008)");
        expect(booking.calendar_event_id).to.be.an("array");
        expect(booking.room_event_ids).to.be.empty;
        expect(time(booking.ends_at) - time(booking.starts_at)).to.equal(15 * 60000);
      });
      callAs(ADMINISTRATOR, "medilab.parameter.method", "read", [[originalNoMachineWay.id], ["capacity"]]).should(([way]) => {
        expect(way.capacity).to.equal(1);
      });
    });
  });

  it("TC-F23-01 assigns all of a sample's testing tasks in the department to one person, who is told of each", () => {
    receivedSample([PARAMETERS.lead, PARAMETERS.ph, PARAMETERS.coliforms]).then((sample) => {
      const [lead, ph, coliforms] = sample.tests;
      step("The head of department assigns the sample from one of its tasks in the department queue");
      cy.signInAs("head_of_department");
      openMenu(MENU.tasks, MENU.departmentQueue);
      search(sample.code, { grouped: true });
      cy.contains(".o_data_row", lead.task.name).find("button[name=action_assign_sample]").click();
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
      cy.contains(".o_data_row", lead.task.name).should("be.visible");
      callAs(TESTER, "medilab.task", "action_claim", [[lead.task.id]]);
      cy.expectRefusal({
        read: () => scheduleState(lead),
        action: () => cy.contains(".o_data_row", lead.task.name).find("button[name=action_claim]").click(),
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
      cy.contains(".o_data_row", lead.task.name).should("be.visible");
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
      cy.signInAs("head_of_department");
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
        expect(after.bookings[0].person_id[1]).to.equal("Lý Văn Hùng");
        expect(after.bookings[0].status).to.equal("proposed");
        expect(after.events).to.be.empty;
      });
      scheduleState(lead).then((proposed) =>
        callAs(HEAD, "medilab.machine.booking", "action_approve", [[proposed.bookings[0].id]]),
      );
      scheduleState(lead).should((accepted) => expect(accepted.events).to.have.length(2));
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
  it("TC-WF03-A3 lets the head record OverTime and the tester move a booking into it", () => {
    const [booking] = fixture.bookings;
    const working = fixture.slots[0];
    const day = new Intl.DateTimeFormat("en-CA", { timeZone: fixture.resourceZone }).format(new Date(`${working}Z`));
    const evening = odooTime(utcTime(day, 20, fixture.resourceZone));
    const night = odooTime(utcTime(day, 24, fixture.resourceZone));
    const reason = "Urgent lead results are due before the internal due date.";
    const fields = ["person_id", "starts_at", "ends_at", "reason", "create_uid", "write_date"];

    step("The head records planned OverTime for the tester without an HR overtime shift");
    cy.signInAs("head_of_department");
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
        step("The tester moves the scheduled booking into the recorded OverTime");
        cy.signInAs("tester");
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
    assignedNitrite({ days: 60 }).then(({ test: ordinary }) =>
      assignedNitrite({ days: 12 }).then(({ test: dueSoon }) => {
        openBooking(dueSoon).then((first) =>
          openBooking(ordinary).then((second) => {
            expect([first.status, second.status]).to.deep.equal(["proposed", "proposed"]);
            expect(first.machine_id).to.deep.equal(second.machine_id);
            expect(time(first.ends_at)).to.be.at.most(time(second.starts_at));
            expect(time(first.ends_at) - time(first.starts_at)).to.equal(60 * 60000);
          }),
        );
      }),
    );
    assignedNitrite({ days: 60 }).then(({ test: older }) =>
      assignedNitrite({ days: 60 }).then(({ test: newer }) => {
        openBooking(older).then((first) =>
          openBooking(newer).then((second) => {
            expect(first.machine_id).to.deep.equal(second.machine_id);
            expect(time(first.ends_at)).to.be.at.most(time(second.starts_at));
            expect(time(second.ends_at) - time(second.starts_at)).to.equal(60 * 60000);
          }),
        );
      }),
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
      scheduleState(test).then((before) => {
        callRefused("medilab.machine.booking", "write", [[booking.id], { starts_at: taken.starts_at }]).should(
          "eq",
          `${booking.machine_id[1]} is not free for ${booking.display_name} at that time.`,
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
        search(booking.machine_id[1], { field: "Machine" });
        cy.contains(".o_data_row", booking.display_name).should("contain", booking.machine_id[1]).and("be.visible");

        step("The tester's to-do list shows the testing task, planned at the booking's time");
        openMenu(MENU.tasks, MENU.myTasks);
        search(test.task.name);
        cy.contains(".o_data_row", test.task.name).should("be.visible");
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
