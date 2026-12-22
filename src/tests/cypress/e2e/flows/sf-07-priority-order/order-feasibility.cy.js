import { callAs, callRefused, refAs } from "../../../support/odoo";
import { step } from "../../../support/steps";
import { orderAt } from "../wf-01-order-to-test-request/setup";

const SALES = "demo.sales";
const ADMINISTRATOR = "demo.administrator";
const ANSWERS = ["can_perform", "can_perform_reason", "in_time", "in_time_reason"];
// A time of day, which Sales never reads in an answer.
const TIME_OF_DAY = /\b\d{1,2}:\d{2}\b/;

// The day the given number of days from now in the laboratory, as Odoo stores a date.
function inDays(days) {
  return new Date(Date.now() + days * 86400000).toLocaleDateString("en-CA", { timeZone: "Asia/Ho_Chi_Minh" });
}

// The names of the demo machines and testers, which no answer names.
function hiddenNames() {
  return callAs("demo.administrator", "medilab.machine", "search_read", [[]], { fields: ["name", "code"] }).then((machines) =>
    callAs("demo.administrator", "medilab.person", "search_read", [[["department_id", "!=", false]]], {
      fields: ["name"],
    }).then((people) => [...machines.flatMap((machine) => [machine.name, machine.code]), ...people.map((p) => p.name)]),
  );
}

// Sets whether confirming an order that is no longer feasible warns or refuses, as the administrator does in Settings.
function confirmationSetting(value) {
  return callAs(ADMINISTRATOR, "res.config.settings", "create", [{ confirmation_feasibility: value }]).then((id) =>
    callAs(ADMINISTRATOR, "res.config.settings", "execute", [[id]]),
  );
}

// The machines that run the methods of the demo lead's in-house ways, with their status.
function leadMachines() {
  return refAs(ADMINISTRATOR, "sol_demo.demo_test_parameter_lead")
    .then(({ id }) =>
      callAs(
        ADMINISTRATOR,
        "medilab.parameter.method",
        "search_read",
        [
          [
            ["parameter_id", "=", id],
            ["subcontractor_id", "=", false],
          ],
        ],
        {
          fields: ["method_id"],
        },
      ),
    )
    .then((ways) =>
      callAs(ADMINISTRATOR, "medilab.machine.method", "search_read", [[["method_id", "in", ways.map((way) => way.method_id[0])]]], {
        fields: ["machine_id"],
      }),
    )
    .then((links) => callAs(ADMINISTRATOR, "medilab.machine", "read", [[...new Set(links.map((link) => link.machine_id[0]))], ["name", "status"]]));
}

function orderStatus(order) {
  return callAs(SALES, "sale.order", "read", [[order.id], ["order_status", "confirmation_warning"]]).then(([read]) => read);
}

describe("Order answers", () => {
  it("TC-F59-01 shows Sales that the laboratory can perform the order by its date", () => {
    orderAt("claimed").then((order) => {
      callAs(SALES, "sale.order", "write", [[order.id], { requested_date: inDays(60) }]);
      step("Sales opens the claimed order");
      cy.signInAs("sales");
      cy.openRecord(order);
      // The standard schedule shows the In Time answer once it is known, which a yes to Can Be Performed precedes.
      step("Sales reads yes under the standard schedule");
      cy.get(".o_field_widget[name=in_time] .badge").should("be.visible");
      cy.get(".o_field_widget[name=can_perform]").should("not.exist");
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
      // A date earlier than the standard return date makes the order a priority request, whose card answers.
      step("Sales reads that the order is not in time, with the earliest date");
      cy.get(".o_medilab_priority_card .o_field_widget[name=priority_outcome]").should("not.be.empty");
      cy.get(".o_field_widget[name=priority_earliest_date]").should("be.visible");
      cy.get(".o_field_widget[name=in_time] .badge").should("be.visible");
      cy.readRecord(order, [...ANSWERS, "priority_impact", "priority_outcome"]).then((answers) => {
        expect(answers.priority_impact).to.equal("infeasible");
        expect(answers.in_time).to.equal("no");
        for (const text of [answers.in_time_reason, answers.priority_outcome]) {
          expect(text).to.be.a("string").and.not.be.empty;
          expect(text).not.to.match(TIME_OF_DAY);
          hiddenNames().then((names) => names.filter(Boolean).forEach((name) => expect(text).not.to.contain(name)));
        }
      });
    });
  });

  it("TC-F59-02 refuses Sales the plan revisions and their moves through the API", () => {
    cy.signInAs("sales");
    callRefused("medilab.plan.revision.move", "search_read", [[]], { fields: ["starts_at"] }).should("be.a", "string");
    callRefused("medilab.plan.revision", "search_read", [[]], { fields: ["reason"] }).should("be.a", "string");
  });

  describe("Confirming an order that is no longer feasible", () => {
    let machines = [];

    beforeEach(() => {
      leadMachines().then((found) => {
        expect(found, "machines of the lead method").to.not.be.empty;
        machines = found;
      });
    });

    afterEach(() => {
      confirmationSetting("warn");
      cy.then(() => machines.forEach((machine) => callAs(ADMINISTRATOR, "medilab.machine", "write", [[machine.id], { status: machine.status }])));
    });

    function noMachineInUse() {
      return callAs(ADMINISTRATOR, "medilab.machine", "write", [machines.map((machine) => machine.id), { status: "under_repair" }]);
    }

    it("TC-F59-03 refuses under Refuse an accepted order no machine can test now, naming no machine", () => {
      orderAt("accepted").then((order) => {
        confirmationSetting("refuse");
        cy.then(noMachineInUse);
        step("Sales confirms the paid order after its machines went out of use");
        cy.signInAs("sales");
        cy.openRecord(order);
        cy.expectRefusal({
          action: () => {
            cy.get("button[name=action_confirm_order]").click();
            cy.get(".modal-footer .btn-primary").click();
          },
          message: "Hiện chưa có thiết bị phù hợp",
          read: () => orderStatus(order),
        });
        cy.contains(".o_error_dialog", "Hãy sửa báo giá với khách hàng").then(($dialog) =>
          machines.forEach((machine) => expect($dialog.text()).not.to.contain(machine.name)),
        );
        orderStatus(order).its("order_status").should("eq", "claimed");
      });
    });

    it("TC-F59-03 confirms under Warn and shows the reason it was confirmed despite", () => {
      orderAt("accepted").then((order) => {
        cy.then(noMachineInUse);
        step("Sales confirms the paid order under the default setting");
        cy.signInAs("sales");
        cy.openRecord(order);
        cy.get("button[name=action_confirm_order]").click();
        cy.get(".modal-footer .btn-primary").click();
        cy.contains(".o_medilab_priority_card_body", "Đã xác nhận dù phòng thí nghiệm trả lời").should("contain", "Chưa có thiết bị phù hợp");
        orderStatus(order).should("deep.include", { order_status: "confirmed", confirmation_warning: "no_equipment" });
      });
    });
  });
});
