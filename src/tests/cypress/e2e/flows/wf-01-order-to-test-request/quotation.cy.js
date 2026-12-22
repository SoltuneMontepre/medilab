import { openTab, save } from "../../../support/form";
import { call, callAs, callRefused, refAs } from "../../../support/odoo";
import { CUSTOMERS, REASON, SAMPLING_LINES, declineQuotation, orderAt, reviseQuotation } from "./setup";

const ORDER_FIELDS = ["order_status", "quotation_follow_up", "write_date"];

const readOrder =
  (order, fields = ORDER_FIELDS) =>
  () =>
    cy.readRecord(order, fields);

// The samples a page shows inside `container`: each with its expected samples, one for each of its sampling groups.
function expectSampling(container, expected) {
  cy.get(container)
    .find(".o_medilab_expected_sampling > div")
    .should("have.length", expected.length)
    .each(($sample, index) => {
      cy.wrap($sample).within(() => {
        cy.get(".o_medilab_expected").should("have.text", String(expected[index]));
        cy.get("tbody tr").should("have.length", expected[index]);
      });
    });
}

describe("WF-01 quotation, revisions and templates (F-06, F-07)", () => {
  it("shows a reported bank transfer as awaiting verification on its advance request", () => {
    orderAt("sent").then((order) => {
      cy.signInAs("customer");
      cy.visit(`/orders/${order.id}/quotation`);
      cy.get("#payment_request_remaining").invoke("text").then((amount) => {
        cy.get("#medilab_payment_request").within(() => {
          cy.contains("button", "Bank transfer").click();
          cy.contains("button", "I have transferred it").click();
        });
        cy.contains("We are verifying your payment.").should("be.visible");
        cy.get("#medilab_payment_request").within(() => {
          cy.get("#payment_request_pending").should("have.text", amount);
          cy.get("#payment_request_remaining").should("have.text", amount);
          cy.get("#payment_request_verified").should("not.exist");
          cy.contains("Collection method").should("not.exist");
          cy.contains("Your payment has been submitted and is awaiting verification.").should("not.exist");
        });
      });
      cy.visit(`/vi/orders/${order.id}/quotation`);
      cy.contains("Chúng tôi đang xác minh khoản thanh toán của bạn.").should("be.visible");
    });
  });

  it("shows sales every button of a sent quotation clear of its status bar, with no empty divider", () => {
    orderAt("sent").then((order) => {
      cy.signInAs("sales");
      cy.openRecord(order);
      cy.get(".o_statusbar_buttons button[name=action_sales_cancel]:visible").then(([cancel]) => {
        const button = cancel.getBoundingClientRect();
        cy.get(".o_form_statusbar .o_statusbar_status button:visible").each(([item]) => {
          const box = item.getBoundingClientRect();
          const apart = box.right <= button.left || box.left >= button.right || box.bottom <= button.top || box.top >= button.bottom;
          expect(apart, `"${item.innerText}" clear of Cancel`).to.equal(true);
        });
      });
      cy.get(".o_form_statusbar .vr").should("not.exist");
    });
  });

  it("TC-F06-01 lets sales give a line and the whole quotation a discount before sending it", () => {
    orderAt("claimed").then((order) => {
      cy.signInAs("sales");
      cy.openRecord(order);
      openTab("order_lines");
      // The lines show no discount column; the Discount dialog puts a percentage on every line.
      cy.get(".o_field_widget[name=product_line_ids] .o_data_row td[name=discount]").should("not.exist");
      cy.get("button[name=action_open_discount_wizard]:visible").click();
      cy.get(".modal:visible .o_field_widget[name=discount_type] input[data-value=sol_discount]").check();
      cy.get(".modal:visible .o_field_widget[name=discount_percentage] input").clear().type("10");
      cy.get(".modal:visible button[name=action_apply_discount]").click();
      cy.get(".modal").should("not.exist");
      cy.get(".o_field_widget[name=product_line_ids] .o_data_row").first().should("contain", "252.000");

      // Discarding the Discount dialog leaves the order as it was.
      cy.get("button[name=action_open_discount_wizard]:visible").click();
      cy.get(".modal:visible .o_field_widget[name=discount_type] input[data-value=so_discount]").check();
      cy.get(".modal:visible .o_field_widget[name=discount_percentage] input").clear().type("5");
      cy.get(".modal:visible .modal-footer button.btn-secondary").click();
      cy.get(".o_field_widget[name=product_line_ids] .o_data_row").should("have.length", 1);

      cy.get("button[name=action_open_discount_wizard]:visible").click();
      cy.get(".modal:visible .o_field_widget[name=discount_type] input[data-value=so_discount]").check();
      cy.get(".modal:visible .o_field_widget[name=discount_percentage] input").clear().type("5");
      cy.get(".modal:visible button[name=action_apply_discount]").click();
      cy.get(".o_field_widget[name=product_line_ids] .o_data_row").should("have.length", 2);
      cy.sendQuotation(() => {
        cy.get(".modal:visible .o_field_widget[name=line_ids] .o_data_row").first().should("contain", "252.000");
      });
      cy.get(".modal", { timeout: 20000 }).should("not.exist");
      cy.get(".o_statusbar_buttons button[name=action_revise_quotation]:visible").should("exist");
      cy.signInAs("customer");
      cy.visit(`/orders/${order.id}/quotation`);
      cy.contains("td", /^10(\.0+)?%$/).should("be.visible");
      cy.contains("td", /(Discount|Chiết khấu) 5(\.0+)?%/).should("be.visible");
    });
  });

  it("TC-F06-01 shows sales and the customer the expected samples of each of the 3 samples", () => {
    orderAt("claimed", { lines: SAMPLING_LINES }).then((order) => {
      cy.signInAs("sales");
      cy.openRecord(order);
      callAs("demo.sales", "sale.order", "write", [[order.id], { advance_method: "bank_transfer", advance_mode: "percentage", advance_value: 30 }]);
      cy.reload();
      cy.sendQuotation();
      cy.get(".modal", { timeout: 20000 }).should("not.exist");
      cy.get(".o_statusbar_buttons button[name=action_revise_quotation]:visible").should("exist");

      cy.signInAs("customer");
      cy.visit(`/orders/${order.id}/quotation`);
      // Lead is tested on the first two samples and E. coli on all three.
      expectSampling("main", [2, 2, 1]);
    });
  });

  it("TC-F06-02 keeps a sent quotation's lines unchanged until it is revised", () => {
    orderAt("sent").then((order) => {
      cy.signInAs("sales");
      cy.openRecord(order);
      cy.expectRefusal({
        read: () => call("sale.order.line", "search_read", [[["order_id", "=", order.id]]], { fields: ["product_uom_qty", "discount", "tax_ids"] }),
        action: () => {
          openTab("order_lines");
          cy.get(".o_field_widget[name=product_line_ids] .o_data_row td[name=sol_qty]").first().click();
          cy.get(".o_selected_row .o_field_widget[name=product_uom_qty] input").clear().type("2");
          cy.get(".o_form_button_save").click();
        },
        message: "Báo giá đã được gửi; hãy sửa đổi báo giá trước khi sửa các dòng hoặc mẫu của đơn hàng.",
      });
    });
  });

  it("TC-F06-02 refuses to send or change the old version of a revised quotation", () => {
    orderAt("sent").then((order) => {
      declineQuotation(order, REASON);
      reviseQuotation(order);
      cy.signInAs("sales");
      cy.openRecord(order);
      openTab("revisions");
      cy.contains(".o_field_widget[name=quotation_ids] .o_data_row", "Đã thay thế").should("be.visible");
      call("medilab.quotation", "search", [
        [
          ["order_id", "=", order.id],
          ["revision", "=", 1],
        ],
      ]).then(([replaced]) => {
        callRefused("medilab.quotation", "action_send", [[replaced]]).should(
          "eq",
          "Báo giá đã được thay thế không thể gửi. Hãy gửi bản sửa đổi hiện tại.",
        );
        callRefused("medilab.quotation", "write", [[replaced], { decline_reason: REASON }]).should(
          "eq",
          "Báo giá đã được thay thế không thể thay đổi.",
        );
      });
    });
  });

  it("TC-F06-03 refuses to send a quotation without lines", () => {
    const tomorrow = new Date(Date.now() + 86400000).toISOString().slice(0, 10);
    cy.signInAs("sales");
    refAs("demo.sales", CUSTOMERS.nuocSach.company)
      .then(({ id }) =>
        callAs(
          "demo.sales",
          "sale.order",
          "create",
          [{ customer_id: id, partner_id: id, payment_method: "bank_transfer", advance_mode: "percentage", advance_value: 30, expected_collection_date: tomorrow }],
          { context: { medilab_sales_order: true } },
        ),
      )
      .then((id) => {
        const order = { model: "sale.order", id };
        cy.openRecord(order);
        cy.expectRefusal({
          read: readOrder(order, ["order_status", "quotation_follow_up"]),
          // The Send Quotation button checks the order before its dialog opens.
          action: () => cy.get(".o_statusbar_buttons button[name=action_send_quotation]:visible").click(),
          message: "Thêm ít nhất một chỉ tiêu hoặc gói dịch vụ trước khi gửi báo giá.",
        });
      });
  });

  it("TC-F06-03 refuses to send a quotation with a line of no sample type", () => {
    orderAt("claimed", { sample: false }).then((order) => {
      cy.signInAs("sales");
      cy.openRecord(order);
      cy.expectRefusal({
        read: readOrder(order, ["order_status", "quotation_follow_up"]),
        // The Send Quotation button checks the order before its dialog opens.
        action: () => cy.get(".o_statusbar_buttons button[name=action_send_quotation]:visible").click(),
        message: "Chọn loại mẫu trong thẻ Mẫu Dự Kiến cho các mục sau trước khi gửi báo giá:",
      });
    });
  });

  it("lets sales claim an order without a pickup day and then choose one when no results date is requested", () => {
    orderAt("submitted").then((order) => {
      callAs("demo.head_of_sales", "sale.order", "write", [[order.id], { expected_collection_date: false, requested_date: false }]);
      cy.signInAs("sales");
      cy.openRecord(order);
      cy.get(".o_statusbar_buttons button[name=action_claim]:visible").click();
      cy.get(".o_statusbar_buttons button[name=action_send_quotation]").should("be.visible");
      cy.readRecord(order, ["order_status"]).its("order_status").should("equal", "claimed");

      cy.get(".o_field_widget[name=expected_collection_date]").find("input, button").first().click();
      cy.get(".o_datetime_picker .o_next").click();
      // The Wednesday of the month's second week.
      cy.get(".o_datetime_picker .o_date_item_cell").eq(9).should("be.enabled").click();
      save();
      cy.readRecord(order, ["expected_collection_date"]).its("expected_collection_date").should("be.a", "string");
    });
  });

  it("TC-F07-01 saves an order as a template", () => {
    const name = `Kiểm tra nước định kỳ ${Date.now()}`;
    orderAt("claimed").then((order) => {
      cy.signInAs("sales");
      cy.openRecord(order);
      cy.get(".o_statusbar_buttons button[name=action_save_as_template]:visible").click();
      cy.get(".modal .o_field_widget[name=name] input").clear().type(name);
      cy.get(".modal button[name=action_save]").click();
      cy.get(".modal").should("not.exist");
      call("medilab.order.template", "search_read", [[["name", "=", name]]], { fields: ["source_order_id"] }).should(([template]) =>
        expect(template.source_order_id[0]).to.equal(order.id),
      );
    });
  });

  it("TC-F07-03 does not let a salesperson open another salesperson's templates", () => {
    refAs("demo.administrator", "sol_demo.demo_order_template_monthly_water").then((template) => {
      cy.signInAs("sales_2");
      callRefused("medilab.order.template", "read", [[template.id], ["name"]]).should("contain", "medilab.order.template");
      cy.visit("/odoo/order-templates");
      cy.get(".o_list_renderer").should("not.contain", "Monthly water check");
    });
  });
});
