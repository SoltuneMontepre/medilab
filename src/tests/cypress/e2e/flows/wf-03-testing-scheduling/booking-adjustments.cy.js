import { callAs, callRefused, refAs } from "../../../support/odoo";
import { pick, save } from "../../../support/form";
import { ADMIN, milliseconds, release, schedulingFixture, snapshot, typeTime } from "../../features/laboratory/scheduling/setup";

function findFixtureBookings(fixture) {
  const { tag } = fixture;
  cy.get(".o_list_renderer").should("be.visible");
  cy.get(".o_searchview_input").type(tag);
  cy.get(".o_searchview_autocomplete").should("contain", tag);
  cy.intercept("POST", "/web/dataset/call_kw/medilab.machine.booking/web_search_read").as("fixtureBookings");
  cy.contains(".o_searchview_autocomplete .o-dropdown-item", "Sample Test").click();
  cy.contains(".o_searchview_facet", tag).should("be.visible");
  cy.wait("@fixtureBookings").then(({ request, response }) => {
    expect(JSON.stringify(request.body.params.kwargs.domain)).to.contain("sample_test_id").and.contain(tag);
    expect(response.body.error).to.be.undefined;
    return callAs(ADMIN, "medilab.machine.booking", "search_count", [request.body.params.kwargs.domain])
      .should("eq", fixture.bookings.length);
  });
}

describe("WF-03 booking adjustments", () => {
  let fixture;
  beforeEach(() => {
    fixture = undefined;
    return schedulingFixture(2, (created) => (fixture = created));
  });
  afterEach(() => release(fixture));

  it("TC-F24-03 keeps every reservation after a conflicting UI move and saves a valid retry on the same form", () => {
    snapshot(fixture).then((before) => {
      const [taken, booking] = before.bookings;
      const valid = fixture.slots[2];
      const movedBy = milliseconds(valid) - milliseconds(booking.starts_at);
      cy.signInAs("head_of_department");
      cy.visit(`/odoo/machine-schedule/${booking.id}`);
      cy.get('.o_field_widget[name="starts_at"]').should("not.have.class", "o_readonly_modifier");
      typeTime(taken.starts_at, fixture.displayZone);
      cy.expectRefusal({
        read: () => snapshot(fixture),
        action: () => cy.get(".o_form_button_save").click(),
        message: `${booking.machine_id[1]} is not free`,
      });
      cy.contains(".o_error_dialog .modal-footer button", "Close").click();
      typeTime(valid, fixture.displayZone);
      cy.intercept("POST", "/web/dataset/call_kw/medilab.machine.booking/web_save").as("savedBooking");
      save();
      cy.wait("@savedBooking").its("response.body.error").should("not.exist");
      snapshot(fixture).then((after) => {
        const moved = after.bookings.find((row) => row.id === booking.id);
        const task = after.tasks.find((row) => row.id === booking.task_id[0]);
        const previousEvents = before.events.filter((event) => event.id === booking.calendar_event_id[0] || booking.room_event_ids.includes(event.id));
        expect(after.activeBookings).to.deep.equal(before.activeBookings);
        expect(after.tests).to.deep.equal(before.tests);
        expect(after.bookings.find((row) => row.id === taken.id)).to.deep.equal(taken);
        expect(moved.status).to.equal("scheduled");
        ["sample_test_id", "task_id", "machine_id", "person_id"].forEach((field) => expect(moved[field]).to.deep.equal(booking[field]));
        expect(moved.starts_at).to.equal(valid);
        expect(milliseconds(moved.ends_at) - milliseconds(moved.starts_at)).to.equal(milliseconds(booking.ends_at) - milliseconds(booking.starts_at));
        expect(moved.room_event_ids).to.deep.equal(booking.room_event_ids);
        expect(moved.calendar_event_id).to.deep.equal(booking.calendar_event_id);
        expect(task.planned_start).to.equal(moved.starts_at);
        expect(task.planned_end).to.equal(moved.ends_at);
        expect(after.events).to.have.length(before.events.length);
        previousEvents.forEach((event) => {
          const changed = after.events.find((row) => row.id === event.id);
          expect(milliseconds(changed.start) - milliseconds(event.start)).to.equal(movedBy);
          expect(milliseconds(changed.stop) - milliseconds(event.stop)).to.equal(movedBy);
          expect(changed.partner_ids).to.deep.equal(event.partner_ids);
          expect(changed.machine_booking_id).to.deep.equal(event.machine_booking_id);
          expect(changed.location_id).to.deep.equal(event.location_id);
        });
      });
    });
  });

  it("TC-F24-03 hides another tester's booking and refuses a forged move without changing related records", () => {
    snapshot(fixture).then((before) => {
      const [booking] = before.bookings;
      cy.signInAs("chemistry_tester");
      cy.visit("/odoo/machine-schedule?view_type=list");
      findFixtureBookings(fixture);
      cy.get(".o_list_renderer").should("not.contain", fixture.tag);
      callRefused("medilab.machine.booking", "write", [[booking.id], { starts_at: booking.starts_at }])
        .should("contain", "doesn't have 'read' access")
        .and("contain", "Machine Booking");
      snapshot(fixture).should("deep.equal", before);
    });
  });
});

describe("WF-03 moving a booked task within its department", () => {
  let fixture;
  beforeEach(() => {
    fixture = undefined;
    return schedulingFixture(1, (created) => (fixture = created));
  });
  afterEach(() => release(fixture));

  it("TC-F23-03 retries a missing reason from the task form, and the previous tester can no longer change the moved task", () => {
    const reason = "Lý Văn Hùng will continue the sample's work.";
    // The new tester may test the fixture's own parameter.
    refAs(ADMIN, "sol_demo.demo_person_chemistry_tester").then(({ id }) =>
      callAs(ADMIN, "medilab.parameter.authorization", "create", [{ person_id: id, parameter_id: fixture.parameter }]),
    );
    snapshot(fixture).then((before) => {
      cy.signInAs("head_of_department");
      cy.openRecord({ model: "medilab.task", id: fixture.tasks[0] });
      cy.contains(".o_statusbar_buttons button", /^Assign$/).click();
      // The testing task stays in the department of its way of testing.
      cy.get('.modal .o_field_widget[name="department_id"]').should("have.class", "o_readonly_modifier").and("contain", "Chemistry");
      pick("assignee_id", "Lý Văn Hùng");
      cy.get('.modal button[name="action_confirm"]').click();
      cy.get('.modal .o_field_widget[name="reason"]').should("have.class", "o_field_invalid");
      snapshot(fixture).should("deep.equal", before);
      cy.get('.modal .o_field_widget[name="reason"] textarea').type(reason);
      cy.get('.modal button[name="action_confirm"]').click();
      cy.get(".modal").should("not.exist");
      cy.get(".o_error_dialog").should("not.exist");
      cy.get('.o_form_view .o_field_widget[name="assignee_id"]').should("contain", "Lý Văn Hùng");
      snapshot(fixture).then((after) => {
        // The task keeps its department, and its booking goes back to the plan for the new tester.
        expect(after.tasks[0].department_id[1]).to.equal("Chemistry");
        expect(after.tasks[0].status).to.equal("assigned");
        expect(after.tasks[0].assignee_id[1]).to.equal("Lý Văn Hùng");
        expect(after.tasks[0].reassign_reason).to.equal(reason);
        expect(after.bookings[0].status).to.equal("proposed");
        expect(after.bookings[0].person_id[1]).to.equal("Lý Văn Hùng");
        expect(after.bookings[0].calendar_event_id).to.equal(false);
        expect(after.bookings[0].room_event_ids).to.be.empty;
        expect(after.events).to.be.empty;
        expect(after.tests[0].status).not.to.equal("cancelled");
        cy.signInAs("tester");
        callRefused("medilab.task", "write", [[fixture.tasks[0]], { note: "A change by the previous tester." }]).should("match", /not allowed|access/i);
        snapshot(fixture).should("deep.equal", after);
      });
    });
  });
});
