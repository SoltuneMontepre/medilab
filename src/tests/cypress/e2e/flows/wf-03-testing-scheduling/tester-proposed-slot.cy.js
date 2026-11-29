import { callAs } from "../../../support/odoo";
import { search } from "../../../support/form";
import { step } from "../../../support/steps";
import { TESTER, assign, receivedSample, recommendation } from "./setup";

const OTHER_DEPARTMENT = "demo.microbiology_tester";

// The proposed slot of a testing task as the login reads it on the task.
function taskSlot(task, login) {
  return callAs(login, "medilab.task", "read", [[task.id], ["proposed_start", "proposed_machine_id"]]).then(([read]) => read);
}

describe("Proposed slot for testers", () => {
  it("TC-F60-01 shows an authorized tester the proposed slot of a queued task, then the slot worked out for them", () => {
    receivedSample().then(({ tests: [lead] }) => {
      step("The tester sees the proposed slot of the task waiting in the department's queue");
      recommendation(lead, TESTER).then((slot) => {
        expect(slot.recommended_start, "a queued task's slot").to.be.a("string");
      });
      cy.signInAs("tester");
      cy.visit("/odoo/awaiting-tasks");
      search(lead.task.name);
      cy.contains(".o_data_row", lead.task.name).find("td[name=proposed_start]").invoke("text").should("not.be.empty");
      step("The tester claims the task and sees the slot worked out for them");
      cy.contains(".o_data_row", lead.task.name).find("button[name=action_claim]").click();
      cy.contains(".o_data_row", lead.task.name).should("not.exist");
      taskSlot(lead.task, TESTER).its("proposed_start").should("be.a", "string");
    });
  });

  it("TC-F60-01 shows the slot to the tester the head assigns, after the assignment", () => {
    receivedSample().then((sample) => {
      assign(sample);
      recommendation(sample.tests[0], TESTER).its("recommended_start").should("be.a", "string");
    });
  });

  it("TC-F60-03 shows no slot to a tester of another department", () => {
    receivedSample().then(({ tests: [lead] }) => {
      recommendation(lead, OTHER_DEPARTMENT).then((slot) => {
        expect(slot.recommended_start).to.equal(false);
        expect(slot.recommended_machine_id).to.equal(false);
      });
    });
  });
});
