import { openTab } from "../../../support/form";
import { callAs, callRefused } from "../../../support/odoo";
import { CUSTOMERS, SAMPLING_LINES, orderAt } from "./setup";

describe("WF-01 order confirmation and test request (F-10)", () => {
  it("TC-F10-01 carries the accepted quotation's expected samples to the test request", () => {
    orderAt("confirmed", { lines: SAMPLING_LINES }).then((order) => {
      callAs("demo.sales", "sale.order", "read", [[order.id], ["test_request_id"]]).then(([read]) => {
        cy.signInAs("sample_delivery_staff");
        cy.readRecord({ model: "medilab.test.request", id: read.test_request_id[0] }, ["sample_ids"]).then(({ sample_ids }) => {
          expect(sample_ids, "one sample for each ordered object").to.have.length(3);
          const counts = [];
          cy.wrap(sample_ids)
            .each((id) => cy.readRecord({ model: "medilab.sample", id }, ["expected_sample_count"]).then(({ expected_sample_count }) => counts.push(expected_sample_count)))
            .then(() => expect(counts.sort(), "expected samples of each sample").to.deep.equal([1, 2, 2]));
          // The first sample is tested for both parameters, so it is handed over in two sampling groups.
          const sample = { model: "medilab.sample", id: Math.min(...sample_ids) };
          cy.openRecord(sample);
          openTab("expected_sampling");
          cy.get(".o_field_widget[name=expected_sample_count]").should("contain", "2");
          cy.get(".o_field_widget[name=expected_sampling_ids] .o_data_row").should("have.length", 2);
        });
      });
    });
  });

  it("TC-F10-02 starts collecting samples as soon as the order is confirmed", () => {
    orderAt("accepted", { advance: false, customer: CUSTOMERS.anPhu }).then((order) => {
      cy.signInAs("sales");
      cy.openRecord(order);
      cy.get(".o_statusbar_buttons button[name=action_start_sample_collection]").should("not.exist");
      callRefused("sale.order", "action_start_sample_collection", [[order.id]]).should("eq", "Đơn hàng phải được xác nhận trước khi thu mẫu.");
      cy.get(".o_statusbar_buttons button[name=action_confirm_order]:visible").click();
      cy.get(".modal-footer .btn-primary").click();
      cy.get(".o_statusbar_buttons button[name=action_start_sample_collection]:visible").click();
      // The dialog starts with the agreed pickup day and the customer's address.
      cy.get(".modal .o_field_widget[name=address] textarea").invoke("val").should("not.be.empty");
      cy.get(".modal .o_field_widget[name=appointment]").should("contain.text", "8:00");
      cy.get(".modal button[name=action_start]").click();
      cy.get(".modal").should("not.exist");
      cy.get(".o_statusbar_buttons button[name=action_start_sample_collection]").should("not.exist");
      cy.readRecord(order, ["order_status"]).its("order_status").should("eq", "confirmed");
    });
  });
});
