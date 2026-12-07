import { step } from "../../../support/steps";
import { callAs } from "../../../support/odoo";
import { HEAD, PARAMETERS, WATERS, assign, receivedOrderSample, releaseFixtures, resetFixtures } from "./setup";

describe("SF-10 deadline risk", () => {
  let testId;

  beforeEach(() => {
    testId = undefined;
    resetFixtures();
  });

  afterEach(() => {
    if (testId) callAs(HEAD, "medilab.sample.test", "action_cancel", [[testId], "The test fixture is over."]);
    releaseFixtures();
  });

  it("TC-SF10-M partial shows a deadline risk to the tester and head", () => {
    receivedOrderSample([PARAMETERS.nitrite], WATERS.domestic).then((sample) => {
      const [test] = sample.tests;
      testId = test.id;
      assign(sample);
      const past = new Date(Date.now() - 86400000).toISOString().slice(0, 19).replace("T", " ");
      callAs(HEAD, "medilab.sample.test.due.date.change", "create", [{
        sample_test_id: test.id,
        due_date: past,
        reason: "The historical internal deadline has passed.",
      }]).then((wizard) => callAs(HEAD, "medilab.sample.test.due.date.change", "action_keep_at_risk", [[wizard]]));
      step("The tester sees the deadline risk");
      cy.signInAs("tester");
      cy.openRecord(test);
      cy.contains(".o_form_view .alert", "at risk of missing its internal due date").should("be.visible");
      step("The head sees the same risk");
      cy.signInAs("head_of_department");
      cy.openRecord(test);
      cy.contains(".o_form_view .alert", "at risk of missing its internal due date").should("be.visible");
    });
  });
});
