import { step } from "../../../support/steps";
import { search } from "../../../support/form";
import { callAs } from "../../../support/odoo";
import { reassign } from "./screens";
import { scheduleState } from "./state";
import { HEAD, PEOPLE, assignedNitrite, awayFromQuarterHour, book, releaseFixtures, resetFixtures } from "./setup";

const REASON = "Lý Văn Hùng is available for this analysis.";

// The sample test form names its tester and gives the reason its testing task was last moved.
function assignmentShows(tester, reason) {
  cy.get('.o_form_view .o_field_widget[name="tester_id"]').should("contain", tester);
  cy.get('.o_form_view .o_field_widget[name="testing_reassign_reason"]').should("contain", reason);
}

beforeEach(resetFixtures);
afterEach(releaseFixtures);

describe("WF-03 the receiving side of a reassignment", () => {
  it("TC-WF03-E1 partial shows the moved task and its booking to the new assignee and no longer to the previous one", () => {
    assignedNitrite().then(({ sample, test }) => {
      awayFromQuarterHour();
      step("The test is booked, and the head moves its task to another tester");
      book(test).then((booking) => {
        reassign(test.task, PEOPLE.chemistryTester, REASON);
        // The booking returns to the plan for the new assignee, and the head approves its new slot.
        scheduleState([test]).should((state) => {
          expect(state.tasks[0].assignee_id[1]).to.equal("Lý Văn Hùng");
          expect(state.tasks[0].reassign_reason).to.equal(REASON);
          expect(state.bookings).to.have.length(1);
          expect(state.bookings[0].status).to.equal("proposed");
          expect(state.bookings[0].person_id[1]).to.equal("Lý Văn Hùng");
        });
        callAs(HEAD, "medilab.machine.booking", "action_approve", [[booking.id]]);
        scheduleState([test]).should((state) => {
          expect(state.bookings.map((row) => [row.status, row.person_id[1]])).to.deep.equal([["scheduled", "Lý Văn Hùng"]]);
        });

        step("The new assignee finds the task and its booking");
        cy.signInAs("chemistry_tester");
        cy.visit("/odoo/my-tasks");
        search(sample.code);
        cy.contains(".o_data_row", test.task.name).should("be.visible");
        step("Its row opens the sample test, which shows the new tester, who assigned it and why it moved");
        cy.contains(".o_data_row", test.task.name).find(".o_data_cell").first().click();
        assignmentShows("Lý Văn Hùng", REASON);
        // The log lists the move of the testing task; the reason stays on the form.
        cy.contains(".o_audit_aside .o_kanban_record", "Assignee: Đặng Thị Lan → Lý Văn Hùng")
          .should("contain", "Task")
          .and("not.contain", REASON);
        cy.visit("/odoo/machine-schedule?view_type=list");
        search(booking.machine_id[1], { field: "Machine" });
        cy.contains(".o_data_row", sample.code).should("be.visible").and("contain", "Lý Văn Hùng");

        step("The previous assignee no longer finds them");
        cy.signInAs("tester");
        cy.visit("/odoo/my-tasks");
        search(sample.code);
        cy.get(".o_list_renderer").should("not.contain", test.task.name);
        cy.visit("/odoo/machine-schedule?view_type=list");
        search(booking.machine_id[1], { field: "Machine" });
        cy.get(".o_list_renderer").should("not.contain", sample.code);
        step("The previous assignee reads who took the test over and why on the sample test");
        cy.visit(`/odoo/sample-tests/${test.id}`);
        assignmentShows("Lý Văn Hùng", REASON);
      });
    });
  });
});
