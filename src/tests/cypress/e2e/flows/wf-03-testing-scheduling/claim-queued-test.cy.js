import { search } from "../../../support/form";
import { callAs } from "../../../support/odoo";
import { step } from "../../../support/steps";
import { ADMINISTRATOR, HEAD, PARAMETERS, receivedOrderSample, releaseFixtures, resetFixtures } from "./setup";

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
      cy.contains(".o_data_row", test.task.name).find("button[name=action_claim]").click();
      cy.contains(".o_data_row", test.task.name).should("not.exist");
      step("The task appears in the tester's to-do list");
      cy.visit("/odoo/my-tasks");
      search(test.task.name);
      cy.contains(".o_data_row", test.task.name).should("be.visible");
      callAs(ADMINISTRATOR, "medilab.task", "read", [[test.task.id], ["status", "assignee_id"]])
        .should(([task]) => {
          expect(task.status).to.equal("assigned");
          expect(task.assignee_id[1]).to.equal("Đặng Thị Lan");
        });
    });
  });
});
