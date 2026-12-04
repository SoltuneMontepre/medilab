import { callAs } from "../../../support/odoo";
import { search } from "../../../support/form";
import { step } from "../../../support/steps";
import { TESTER, assign, receivedSample, recommendation } from "./setup";

const OTHER_DEPARTMENT = "demo.microbiology_tester";
const SLOT_COLUMNS = ["proposed_start", "proposed_end", "proposed_machine_id", "proposed_run_size"];

// The proposed slot of a testing task as the login reads it on the task.
function taskSlot(task, login) {
  return callAs(login, "medilab.task", "read", [[task.id], SLOT_COLUMNS]).then(([read]) => read);
}

// The task's row shows the whole proposed slot, each cell marked as proposed.
function showsProposedSlot(task) {
  SLOT_COLUMNS.forEach((column) => {
    cy.contains(".o_data_row", task.name)
      .find(`td[name=${column}]`)
      .should("have.class", "text-info")
      .invoke("text")
      .should("not.be.empty");
  });
}

describe("Proposed slot for testers", () => {
  it("TC-F60-01 shows an authorized tester the proposed slot of a queued task, then the slot worked out for them", () => {
    receivedSample().then(({ tests: [lead] }) => {
      step("The tester sees the proposed slot of the task waiting in the department's queue");
      recommendation(lead, TESTER).then((slot) => {
        expect(slot.recommended_start, "a queued task's slot").to.be.a("string");
      });
      taskSlot(lead.task, TESTER).then((slot) => {
        expect(slot.proposed_end, "the slot's end").to.be.a("string");
        expect(slot.proposed_machine_id, "the slot's machine").to.be.an("array");
        expect(slot.proposed_run_size, "the samples in its interval").to.be.greaterThan(0);
      });
      cy.signInAs("tester");
      cy.visit("/odoo/department-queue");
      cy.contains(".o_searchview_facet", "Queue").find(".o_facet_remove").click();
      search(lead.task.name);
      showsProposedSlot(lead.task);
      cy.visit("/odoo/awaiting-tasks");
      search(lead.task.name);
      showsProposedSlot(lead.task);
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
