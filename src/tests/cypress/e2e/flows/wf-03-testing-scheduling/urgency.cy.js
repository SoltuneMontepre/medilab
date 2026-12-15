import { step } from "../../../support/steps";
import { callAs, callRefused } from "../../../support/odoo";
import { ADMINISTRATOR, HEAD, PARAMETERS, WATERS, assign, receivedOrderSample, releaseFixtures, resetFixtures } from "./setup";

let testId;

function assignedSample() {
  return receivedOrderSample([PARAMETERS.nitrite], WATERS.domestic).then((sample) => {
    testId = sample.tests[0].id;
    return assign(sample).then(() => sample.tests[0]);
  });
}

describe("SF-10 urgent work", () => {
  beforeEach(() => {
    testId = undefined;
    resetFixtures();
  });
  afterEach(() => {
    if (testId) callAs(HEAD, "medilab.sample.test", "action_cancel", [[testId], "The test fixture is over."]);
    releaseFixtures();
  });

  it("TC-SF10-A1 partial lets the assigned tester mark a test urgent with a reason and remove the mark", () => {
    assignedSample().then((test) => {
      step("The tester marks the test urgent with a reason");
      cy.signInAs("tester");
      cy.openRecord(test);
      cy.get(".o_statusbar_buttons button").contains("Mark Urgent").click();
      cy.get(".modal button[name=action_mark]").click();
      cy.get(".modal .o_field_widget[name=reason]").should("have.class", "o_field_invalid");
      callAs(ADMINISTRATOR, "medilab.sample.test", "read", [[test.id], ["marked_urgent"]])
        .should(([read]) => expect(read.marked_urgent).to.equal(false));
      cy.get(".modal .o_field_widget[name=reason] textarea").type("The customer needs the result urgently.");
      cy.intercept("POST", "**/medilab.sample.test.urgent.mark/action_mark").as("marked");
      cy.get(".modal button[name=action_mark]").click();
      cy.wait("@marked").its("response.body.error").should("not.exist");
      cy.get(".o_field_widget[name=urgent_reason]").should("contain.text", "The customer needs the result urgently.");
      callAs(ADMINISTRATOR, "medilab.sample.test", "read", [[test.id], ["priority", "marked_urgent"]])
        .should(([read]) => expect([read.priority, read.marked_urgent]).to.deep.equal(["urgent", true]));

      step("The tester removes the urgent mark");
      cy.intercept("POST", "**/medilab.sample.test/action_unmark_urgent").as("unmarked");
      cy.get(".o_statusbar_buttons button[name=action_unmark_urgent]").click();
      cy.wait("@unmarked").its("response.body.error").should("not.exist");
      cy.get(".o_statusbar_buttons button[name=action_unmark_urgent]").should("not.exist");
      callAs(ADMINISTRATOR, "medilab.sample.test", "read", [[test.id], ["marked_urgent", "urgent_reason"]])
        .should(([read]) => expect([read.marked_urgent, read.urgent_reason]).to.deep.equal([false, false]));
    });
  });

  it("TC-F27-03 partial refuses an urgency mark from another tester", () => {
    assignedSample().then((test) => {
      cy.signInAs("chemistry_tester");
      cy.openRecord(test);
      cy.contains(".o_statusbar_buttons button", "Mark Urgent").should("not.exist");
      callAs("demo.chemistry_tester", "medilab.sample.test.urgent.mark", "create", [{
        sample_test_id: test.id,
        reason: "The customer needs the result urgently.",
      }]).then((wizard) =>
        callRefused("medilab.sample.test.urgent.mark", "action_mark", [[wizard]])
          .should("contain", "Only the Lab Head, the tester of"),
      );
      callAs(ADMINISTRATOR, "medilab.sample.test", "read", [[test.id], ["marked_urgent", "urgent_reason"]])
        .should(([read]) => expect([read.marked_urgent, read.urgent_reason]).to.deep.equal([false, false]));
    });
  });
});
