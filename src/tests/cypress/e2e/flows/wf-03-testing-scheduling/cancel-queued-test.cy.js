import { step } from "../../../support/steps";
import { callAs } from "../../../support/odoo";
import { ADMINISTRATOR, HEAD, PARAMETERS, WATERS, assign, receivedOrderSample, releaseFixtures, resetFixtures } from "./setup";

describe("SF-10 cancelling a queued sample test", () => {
  let testIds;

  beforeEach(() => {
    testIds = [];
    resetFixtures();
  });

  afterEach(() => {
    if (testIds.length) {
      callAs(ADMINISTRATOR, "medilab.sample.test", "read", [testIds, ["status"]]).then((tests) => {
        tests.filter((test) => test.status !== "cancelled")
          .forEach((test) => callAs(HEAD, "medilab.sample.test", "action_cancel", [[test.id], "The test fixture is over."]));
      });
    }
    releaseFixtures();
  });

  it("TC-SF10-A3 partial cancels one sample test with a reason and keeps the other test", () => {
    receivedOrderSample([PARAMETERS.nitrite, PARAMETERS.ph], WATERS.domestic).then((sample) => {
      testIds = sample.tests.map(({ id }) => id);
      assign(sample);
      const [cancelled, other] = sample.tests;
      step("The head cancels one test with a reason");
      cy.signInAs("head_of_department");
      cy.openRecord(cancelled);
      cy.get(".o_statusbar_buttons button").contains("Cancel Test").click();
      cy.get(".modal .o_field_widget[name=reason] textarea").type("The customer withdrew this parameter.");
      cy.intercept("POST", "**/medilab.sample.test.cancel/action_cancel").as("cancelledTest");
      cy.get(".modal button[name=action_cancel]").click();
      cy.wait("@cancelledTest").its("response.body.error").should("not.exist");
      cy.get(".modal").should("not.exist");
      step("The other test remains assigned");
      callAs(ADMINISTRATOR, "medilab.sample.test", "read", [[cancelled.id, other.id], ["status", "cancel_reason"]])
        .should((tests) => {
          expect(tests.find((test) => test.id === cancelled.id)).to.include({ status: "cancelled", cancel_reason: "The customer withdrew this parameter." });
          expect(tests.find((test) => test.id === other.id).status).to.equal("assigned");
        });
    });
  });
});
