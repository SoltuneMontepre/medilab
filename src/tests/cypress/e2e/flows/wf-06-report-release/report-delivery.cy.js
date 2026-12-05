import { step } from "../../../support/steps";
import { callAs, callRefused, refAs } from "../../../support/odoo";
import { search } from "../../../support/form";
import { ADMIN, REPORT, STAFF } from "./setup";

const ACTIONS = ".o_form_view .o_statusbar_buttons";
// The demo's issued report that waits for Sales past the days after which it is flagged late, and the one whose
// in-person pickup has an appointment.
const LATE = "sol_demo.demo_test_report_late";
const PICKUP_APPOINTMENT = "sol_demo.demo_test_report_pickup_appointment";
const POSTAL_ADDRESS = "Phòng Hành chính, 12 Nguyễn Huệ, Quận 1, TP. Hồ Chí Minh";

// The record's fields as the administrator reads them.
const readAs = (record, fields) => callAs(ADMIN, record.model, "read", [[record.id], fields]).its(0);

// The order the report's test request came from.
const orderOf = (report) =>
  readAs(report, ["request_id"]).then(({ request_id: [requestId] }) =>
    callAs(ADMIN, "sale.order", "search_read", [[["test_request_id", "=", requestId]]], { fields: ["name"] }).its(0),
  );

// The Report Delivery Status tab of the open order.
const openDeliveryTab = () => cy.get(".o_notebook .nav-link[name=report_delivery]").click();

// The report's open posting task.
const postingTask = (report) =>
  callAs(ADMIN, "medilab.task", "search", [
    [
      ["document_model", "=", REPORT],
      ["document_id", "=", report.id],
      ["action", "=", "post"],
      ["status", "not in", ["done", "cancelled"]],
    ],
  ]);

describe("WF-06 Report delivery", () => {
  it("TC-WF06-A8 Sales start the postal delivery of a late report, which sample delivery staff post", () => {
    // The demo report is started once; a later run on the same database finds it started.
    refAs(ADMIN, LATE).then((report) =>
      orderOf(report).then((order) =>
        readAs(report, ["code", "delivery_started_at"]).then((read) => {
          if (!read.delivery_started_at) {
            step("The laboratory cannot start the delivery of the issued report");
            cy.signInAs("sample_delivery_staff");
            callRefused(REPORT, "action_open_delivery_start", [[report.id]]).should("be.a", "string");

            step("Sales find the order in Reports to deliver, flagged late");
            cy.signInAs("sales");
            cy.visit("/odoo/sales-reports-to-deliver");
            search(order.name);
            cy.contains(".o_data_row", order.name).as("row").find("td[name=report_waiting_days]").should("have.class", "text-danger");
            cy.get("@row").click();

            step("Sales start its delivery by post to the customer's address");
            cy.get(`${ACTIONS} button[name=action_start_report_delivery]`).click();
            cy.get(".modal .o_field_widget[name=delivery_method] input[data-value=post]").check();
            cy.get(".modal .o_field_widget[name=postal_address] textarea").clear().type(POSTAL_ADDRESS);
            cy.get(".modal button[name=action_start]").click();
            cy.get(".modal").should("not.exist");
            openDeliveryTab();
            cy.get(".o_form_view .o_field_widget[name=report_delivery_stage]").invoke("text").should("match", /Posting|Đang gửi bưu điện/);
            cy.get(`${ACTIONS} button[name=action_start_report_delivery]`).should("not.exist");
          }

          step("Sample delivery staff claim the posting task, post the report and record it");
          postingTask(report).then(([task]) => {
            if (task) {
              callAs(STAFF, "medilab.task", "action_claim", [[task]]);
              cy.signInAs("sample_delivery_staff");
              cy.visit("/odoo/reports-to-deliver");
              search(read.code);
              cy.contains(".o_data_row", read.code).find("button[name=action_open_delivery]").click();
              cy.get(".modal [name=received_by_name] input").invoke("val").should("not.be.empty");
              cy.get(".modal button[name=action_confirm]").click();
              cy.get(".modal").should("not.exist");
              cy.contains(".o_data_row", read.code).should("not.exist");
            }
          });

          step("The report is sent to the customer, and Sales no longer list it");
          readAs(report, ["status", "delivery_method"]).should(({ status, delivery_method }) => {
            expect(status).to.equal("delivered");
            expect(delivery_method).to.equal("post");
          });
          cy.signInAs("sales");
          cy.visit("/odoo/sales-reports-to-deliver");
          cy.get(".o_list_view").should("be.visible").and("not.contain.text", order.name);
        }),
      ),
    );
  });

  it("TC-WF06-A1 shows the pickup appointment Sales agreed with the customer", () => {
    refAs(ADMIN, PICKUP_APPOINTMENT).then((report) =>
      orderOf(report).then((order) => {
        step("Sales see the in-person delivery waiting for pickup on the order");
        cy.signInAs("sales");
        cy.openRecord({ model: "sale.order", id: order.id });
        openDeliveryTab();
        cy.get(".o_form_view .o_field_widget[name=report_delivery_stage]").invoke("text").should("match", /Waiting for pickup|Chờ khách nhận/);
        cy.get(".o_form_view .o_field_widget[name=report_pickup_at]").invoke("text").should("match", /\d/);
        step("Sample delivery staff list it with its appointment");
        cy.signInAs("sample_delivery_staff");
        readAs(report, ["code"]).then(({ code }) => {
          cy.visit("/odoo/reports-to-deliver");
          search(code);
          cy.contains(".o_data_row", code).find("[name=pickup_at]").invoke("text").should("match", /\d/);
        });
      }),
    );
  });
});
