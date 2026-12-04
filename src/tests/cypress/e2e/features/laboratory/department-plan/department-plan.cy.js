import { callAs } from "../../../../support/odoo";
import {
  ADMINISTRATOR,
  TESTER,
  assignedNitrite,
  notices,
  openBooking,
  partnerOf,
  releaseFixtures,
  resetFixtures,
} from "../../../flows/wf-03-testing-scheduling/setup";

const APPROVED = "sol_laboratory.event_machine_booking_approved";
const REASON = "Khách hàng cần kết quả gấp để thông quan.";

describe("Department plan", () => {
  beforeEach(resetFixtures);
  afterEach(releaseFixtures);

  it("TC-F422-1 lets the head approve the booking the plan proposes, which then reserves the machine and the calendar and tells the tester", () => {
    assignedNitrite().then(({ test }) => {
      openBooking(test).then((proposed) => {
        expect(proposed.status).to.equal("proposed");
        expect(proposed.starts_at, "the plan placed it").to.be.a("string");
        expect(proposed.calendar_event_id, "a proposed slot reserves nothing").to.equal(false);
        cy.signInAs("tester");
        cy.visit(`/odoo/machine-schedule/${proposed.id}`);
        cy.get(".o_statusbar_buttons button[name=action_approve]").should("not.exist");
        cy.signInAs("head_of_department");
        cy.visit(`/odoo/machine-schedule/${proposed.id}`);
        callAs(ADMINISTRATOR, "medilab.testing.method.step", "search_count", [
          [["method_id", "=", proposed.method_id[0]]],
        ]).then((steps) => {
          expect(steps, "the booked method has steps").to.be.greaterThan(0);
          cy.get(".o_field_widget[name=method_step_ids] .o_data_row").should("have.length", steps);
        });
        cy.get(".o_field_widget[name=method_hours]").should("be.visible");
        cy.intercept("POST", "**/medilab.machine.booking/action_approve").as("approved");
        cy.get(".o_statusbar_buttons button[name=action_approve]").should("be.visible").click();
        cy.wait("@approved").its("response.body.error").should("not.exist");
        cy.get(".o_statusbar_buttons button[name=action_approve]").should("not.exist");
        openBooking(test).should((scheduled) => {
          expect(scheduled.id).to.equal(proposed.id);
          expect(scheduled.status).to.equal("scheduled");
          expect([scheduled.starts_at, scheduled.ends_at]).to.deep.equal([proposed.starts_at, proposed.ends_at]);
          expect(scheduled.calendar_event_id).to.be.an("array");
        });
        partnerOf(TESTER).then((tester) =>
          notices(APPROVED, proposed).should(({ partners }) => expect(partners).to.deep.equal([tester])),
        );
      });
    });
  });

  it("TC-F422-2 lets the tester mark their test urgent with a reason, which shows on the test", () => {
    assignedNitrite().then(({ test }) => {
      cy.signInAs("tester");
      cy.openRecord(test);
      cy.get(".o_statusbar_buttons button").contains("Mark Urgent").click();
      cy.get(".modal .o_field_widget[name=reason] textarea").type(REASON);
      cy.intercept("POST", "**/medilab.sample.test.urgent.mark/action_mark").as("marked");
      cy.get(".modal button[name=action_mark]").click();
      cy.wait("@marked").its("response.body.error").should("not.exist");
      cy.get(".o_field_widget[name=urgent_reason]").should("contain.text", REASON);
      callAs(ADMINISTRATOR, "medilab.sample.test", "read", [[test.id], ["priority", "marked_urgent"]]).then(([read]) => {
        expect([read.priority, read.marked_urgent]).to.deep.equal(["urgent", true]);
      });
    });
  });
});
