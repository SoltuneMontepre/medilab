import { search } from "../../../support/form";
import { callAs, callRefused, taskLabel } from "../../../support/odoo";
import { step } from "../../../support/steps";
import { ADMINISTRATOR, HEAD, PARAMETERS, TESTER, receivedOrderSample, releaseFixtures, resetFixtures } from "./setup";
import { scheduleState } from "./state";

describe("WF-03 claiming queued work", () => {
  let testId;

  beforeEach(() => {
    testId = undefined;
    resetFixtures();
  });

  afterEach(() => {
    if (testId) callAs(HEAD, "medilab.sample.test", "action_cancel", [[testId], "The test fixture is over."]);
    releaseFixtures();
  });

  it("TC-WF03-A1 partial lets an authorized tester claim their department's queued task", () => {
    receivedOrderSample([PARAMETERS.lead]).then(({ tests: [test] }) => {
      testId = test.id;
      step("The tester claims the queued task");
      cy.signInAs("tester");
      cy.visit("/odoo/awaiting-tasks");
      search(test.task.name);
      cy.contains(".o_data_row", taskLabel(test.task)).find("button[name=action_claim]").click();
      cy.contains(".o_data_row", taskLabel(test.task)).should("not.exist");
      step("The task appears in the tester's to-do list");
      cy.visit("/odoo/my-tasks");
      search(test.task.name);
      cy.contains(".o_data_row", taskLabel(test.task)).should("be.visible");
      callAs(ADMINISTRATOR, "medilab.task", "read", [[test.task.id], ["status", "assignee_id"]])
        .should(([task]) => {
          expect(task.status).to.equal("assigned");
          expect(task.assignee_id[1]).to.equal("Đặng Thị Lan");
        });
    });
  });

  it("TC-F23-03 partial refuses a second claim from a stale queue", () => {
    receivedOrderSample([PARAMETERS.lead]).then(({ tests: [test] }) => {
      testId = test.id;
      cy.signInAs("chemistry_tester");
      cy.visit("/odoo/awaiting-tasks");
      search(test.task.name);
      cy.contains(".o_data_row", taskLabel(test.task)).should("be.visible");
      callAs(TESTER, "medilab.task", "action_claim", [[test.task.id]]);
      cy.expectRefusal({
        read: () => scheduleState(test),
        action: () => cy.contains(".o_data_row", taskLabel(test.task)).find("button[name=action_claim]").click(),
        message: `${test.task.name} is already claimed.`,
      });
      callAs(ADMINISTRATOR, "medilab.task", "read", [[test.task.id], ["status", "assignee_id"]])
        .should(([task]) => {
          expect(task.status).to.equal("assigned");
          expect(task.assignee_id[1]).to.equal("Đặng Thị Lan");
        });
    });
  });

  it("TC-F23-03 partial hides another department's queued task and refuses its claim", () => {
    receivedOrderSample([PARAMETERS.lead]).then(({ tests: [test] }) => {
      testId = test.id;
      cy.signInAs("microbiology_tester");
      cy.visit("/odoo/awaiting-tasks");
      search(test.task.name);
      cy.get(".o_list_renderer").should("not.contain", test.task.name);
      scheduleState(test).then((before) => {
        callRefused("medilab.task", "action_claim", [[test.task.id]])
          .should("eq", `${test.task.name} waits in a queue you do not belong to.`);
        scheduleState(test).should("deep.equal", before);
      });
      callAs(ADMINISTRATOR, "medilab.task", "read", [[test.task.id], ["status", "assignee_id"]])
        .should(([task]) => {
          expect(task.status).to.equal("open");
          expect(task.assignee_id).to.equal(false);
        });
    });
  });
});
