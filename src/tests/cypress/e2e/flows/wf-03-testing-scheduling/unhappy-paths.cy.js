import { step } from "../../../support/steps";
import { callAs, callRefused, refAs } from "../../../support/odoo";
import { pick, search } from "../../../support/form";
import { scheduleState, eventsGone } from "./state";
import {
  HEAD,
  TESTER,
  PARAMETERS,
  PEOPLE,
  WATERS,
  assign,
  assignedNitrite,
  book,
  openBooking,
  receivedSample,
  resetFixtures,
  releaseFixtures,
  approveThroughScreen,
} from "./setup";

beforeEach(resetFixtures);
afterEach(releaseFixtures);

describe("WF-03 current permission and validation boundaries", () => {
  it("TC-F23-03 RPC refuses reassignment by a tester and leaves all reservations with their owner", () => {
    assignedNitrite().then(({ sample, test }) => {
      book(test);
      cy.signInAs("tester");
      scheduleState(test).then((before) =>
        refAs(HEAD, PEOPLE.chemistryTester).then(({ id }) => {
          callRefused("medilab.task", "write", [
            [test.task.id],
            {
              assignee_id: id,
              reassign_reason: "A colleague is available.",
            },
          ]).should("contain", "You are not allowed to");
          scheduleState(test).should("deep.equal", before);
        }),
      );
      cy.visit("/odoo/my-tasks");
      search(sample.code);
      cy.contains(".o_data_row", test.task.name).should("be.visible");
    });
  });

  it("TC-F24-03 RPC refuses approval by another tester and by the assignee, and lets the head use Approve Booking", () => {
    assignedNitrite().then(({ test }) => {
      cy.signInAs("chemistry_tester");
      scheduleState(test).then((before) => {
        callRefused("medilab.sample.test", "action_approve_booking", [[test.id]]).should("match", /not allowed|access/i);
        scheduleState(test).should("deep.equal", before);
      });
      cy.signInAs("tester");
      cy.openRecord(test);
      cy.get(".o_statusbar_buttons button[name=action_approve_booking]").should("not.exist");
      scheduleState(test).then((before) => {
        callRefused("medilab.sample.test", "action_approve_booking", [[test.id]]).should("match", /not allowed|access/i);
        scheduleState(test).should("deep.equal", before);
        expect(before.events, "a proposed slot reserves nothing").to.be.empty;
      });
      cy.signInAs("head_of_department");
      cy.openRecord(test);
      approveThroughScreen();
      openBooking(test).then((booking) => {
        expect(booking.status).to.equal("scheduled");
        cy.signInAs("chemistry_tester");
        scheduleState(test).then((before) => {
          const later = new Date(Date.parse(`${booking.starts_at}Z`) + 3600000).toISOString().slice(0, 19).replace("T", " ");
          callRefused("medilab.machine.booking", "write", [[booking.id], { starts_at: later }]).should("contain", "doesn't have 'read' access");
          scheduleState(test).should("deep.equal", before);
          callRefused("medilab.machine.booking", "action_cancel", [[booking.id]]).should("contain", "doesn't have 'read' access");
          scheduleState(test).should("deep.equal", before);
        });
      });
    });
  });

  it("TC-F24-03 RPC refuses an unassigned test and a duplicate approval without creating extra events", () => {
    receivedSample([PARAMETERS.nitrite], { water: WATERS.domestic }).then((sample) => {
      const [test] = sample.tests;
      cy.signInAs("head_of_department");
      scheduleState(test).then((before) => {
        callRefused("medilab.sample.test", "action_approve_booking", [[test.id]]).should("match", /^Assign .+ to a person before approving its booking\.$/);
        scheduleState(test).should("deep.equal", before);
      });
      assign(sample);
      cy.openRecord(test);
      approveThroughScreen();
      openBooking(test).should("have.property", "status", "scheduled");
      scheduleState(test).then((before) => {
        callRefused("medilab.sample.test", "action_approve_booking", [[test.id]]).should("match", /is already holding a machine\.$/);
        scheduleState(test).should("deep.equal", before);
        expect(before.bookings).to.have.length(1);
        expect(before.events).to.have.length(2);
      });
    });
  });

  it("TC-WF03-E2 partial flags a test no machine can finish before its due date for the head's review, hides Approve Booking and refuses RPC", () => {
    assignedNitrite({ days: 0 }).then(({ sample, test }) => {
      step("The head of department opens a test no machine can finish before its due date");
      cy.signInAs("head_of_department");
      cy.openRecord(test);
      cy.get(".o_form_view .o_field_widget[name=status]").should("be.visible");
      cy.get(".o_form_view .alert.alert-warning").should("be.visible");
      cy.get(".o_statusbar_buttons button[name=action_approve_booking]").should("not.exist");
      // The booking without a slot is in the head's review list, not among those to approve.
      cy.visit("/odoo/machine-schedule?view_type=list");
      cy.get(".o_searchview_dropdown_toggler").click();
      cy.contains(".o-dropdown-item", "To Review").click();
      cy.contains(".o_data_row", sample.code).should("be.visible");
      step("Approval is refused, and nothing is reserved");
      scheduleState(test).then((before) => {
        callRefused("medilab.sample.test", "action_approve_booking", [[test.id]]).should("match", /^No machine can finish .+ before its due date\.$/);
        scheduleState(test).should("deep.equal", before);
        expect(before.tests[0].status).to.equal("assigned");
        expect(before.tests[0].outsourcing_suggested).to.equal(true);
        // The test keeps the way of testing the customer accepted on the quotation.
        cy.readRecord(test, ["accepted_method_id"]).its("accepted_method_id").should("deep.equal", before.tests[0].parameter_method_id);
        // The department's plan holds the test without a slot, and nothing is reserved.
        expect(before.bookings.filter((booking) => booking.status !== "proposed" || booking.starts_at)).to.be.empty;
        expect(before.events).to.be.empty;
      });
    });
  });

  it("TC-F23-03 keeps a booked task unchanged when it moves to another tester without a reason, and permits a retry with one", () => {
    const reason = "Lý Văn Hùng will take over this sample.";
    assignedNitrite().then(({ sample, test }) =>
      book(test).then((booking) => {
        cy.signInAs("head_of_department");
        cy.visit("/odoo/all-tasks");
        search(sample.code);
        cy.contains(".o_data_row", test.task.name).find("button[name=action_assign_sample]").click();
        pick("assignee_id", "Lý Văn Hùng");
        scheduleState(test).then((before) => {
          cy.get(".modal button[name=action_confirm]").click();
          cy.get(".modal .o_field_widget[name=reason]").should("have.class", "o_field_invalid");
          scheduleState(test).should("deep.equal", before);
          refAs(HEAD, PEOPLE.chemistryTester).then(({ id }) => {
            callRefused("medilab.task", "write", [[test.task.id], { assignee_id: id }]).should(
              "eq",
              `Give a reason for moving ${test.task.name} to another person or department.`,
            );
            scheduleState(test).should("deep.equal", before);
          });
        });
        cy.get(".modal .o_field_widget[name=reason] textarea").type(reason);
        cy.get(".modal button[name=action_confirm]").click();
        cy.get(".modal").should("not.exist");
        // The task stays in its department with the new tester, and its booking goes back to the plan for them.
        scheduleState(test).should((after) => {
          expect(after.tasks[0].department_id[1]).to.equal("Chemistry");
          expect(after.tasks[0].status).to.equal("assigned");
          expect(after.tasks[0].assignee_id[1]).to.equal("Lý Văn Hùng");
          expect(after.tasks[0].reassign_reason).to.equal(reason);
          expect(after.bookings.map(({ id, status, person_id }) => [id, status, person_id[1]])).to.deep.equal([[booking.id, "proposed", "Lý Văn Hùng"]]);
          expect(after.bookings[0].calendar_event_id).to.equal(false);
          expect(after.events).to.be.empty;
        });
        eventsGone([booking.calendar_event_id[0], ...booking.room_event_ids]);
      }),
    );
  });

  it("TC-F24-03 rejects Start from a stale cancelled booking form and lets the head approve a new booking", () => {
    assignedNitrite().then(({ test }) =>
      book(test).then((booking) => {
        cy.signInAs("tester");
        cy.visit(`/odoo/machine-schedule/${booking.id}`);
        cy.get(".o_statusbar_buttons button[name=action_start]").should("be.visible");
        callAs(TESTER, "medilab.machine.booking", "action_cancel", [[booking.id]]);
        cy.expectRefusal({
          read: () => scheduleState(test),
          action: () => cy.get(".o_statusbar_buttons button[name=action_start]").click(),
          message: "Only a scheduled booking can be started.",
        });
        cy.reload();
        cy.get(".o_statusbar_buttons button[name=action_start]").should("not.exist");
        eventsGone([booking.calendar_event_id[0], ...booking.room_event_ids]);
        cy.signInAs("head_of_department");
        cy.openRecord(test);
        approveThroughScreen();
        openBooking(test).should((replacement) => {
          expect(replacement.id).not.to.equal(booking.id);
          expect(replacement.status).to.equal("scheduled");
        });
      }),
    );
  });
});
