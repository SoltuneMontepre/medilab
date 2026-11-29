import { callAs, callRefused } from "../../../support/odoo";
import { step } from "../../../support/steps";
import { orderAt } from "../wf-01-order-to-test-request/setup";

const SALES = "demo.sales";
const ANSWERS = ["can_perform", "can_perform_reason", "in_time", "in_time_reason"];
// A time of day, which Sales never reads in an answer.
const TIME_OF_DAY = /\b\d{1,2}:\d{2}\b/;

// The day the given number of days from now in the laboratory, as Odoo stores a date.
function inDays(days) {
  return new Date(Date.now() + days * 86400000).toLocaleDateString("en-CA", { timeZone: "Asia/Ho_Chi_Minh" });
}

// The names of the demo machines and testers, which no answer names.
function hiddenNames() {
  return callAs("demo.administrator", "medilab.machine", "search_read", [[]], { fields: ["name", "code"] }).then(
    (machines) =>
      callAs("demo.administrator", "medilab.person", "search_read", [[["department_id", "!=", false]]], {
        fields: ["name"],
      }).then((people) => [...machines.flatMap((machine) => [machine.name, machine.code]), ...people.map((p) => p.name)]),
  );
}

describe("Order answers", () => {
  it("TC-F59-01 shows Sales that the laboratory can perform the order by its date", () => {
    orderAt("claimed").then((order) => {
      callAs(SALES, "sale.order", "write", [[order.id], { requested_date: inDays(60) }]);
      step("Sales opens the claimed order");
      cy.signInAs("sales");
      cy.openRecord(order);
      step("Sales reads yes to both answers");
      cy.get(".o_field_widget[name=can_perform] .badge").should("be.visible");
      cy.get(".o_field_widget[name=in_time] .badge").should("be.visible");
      cy.readRecord(order, ANSWERS).should("deep.include", {
        can_perform: "yes",
        can_perform_reason: false,
        in_time: "yes",
        in_time_reason: false,
      });
    });
  });

  it("TC-F59-02 tells Sales the laboratory cannot finish by an early date, naming no machine, tester or time", () => {
    orderAt("claimed").then((order) => {
      callAs(SALES, "sale.order", "write", [[order.id], { requested_date: inDays(1) }]);
      cy.signInAs("sales");
      cy.openRecord(order);
      step("Sales reads that the order is not in time, with the earliest date");
      cy.get(".o_field_widget[name=in_time_reason]").should("be.visible");
      cy.readRecord(order, ANSWERS).then((answers) => {
        expect(answers.in_time).to.equal("no");
        expect(answers.in_time_reason).to.be.a("string").and.not.be.empty;
        expect(answers.in_time_reason).not.to.match(TIME_OF_DAY);
        hiddenNames().then((names) => names.filter(Boolean).forEach((name) => expect(answers.in_time_reason).not.to.contain(name)));
      });
    });
  });

  it("TC-F59-02 refuses Sales the plan revisions and their moves through the API", () => {
    cy.signInAs("sales");
    callRefused("medilab.plan.revision.move", "search_read", [[]], { fields: ["starts_at"] }).should("be.a", "string");
    callRefused("medilab.plan.revision", "search_read", [[]], { fields: ["reason"] }).should("be.a", "string");
  });
});
