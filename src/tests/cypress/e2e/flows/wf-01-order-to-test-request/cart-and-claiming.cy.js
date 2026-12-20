import { becomeVisitor, frontendPath, call, callAs, callRefused, refAs } from "../../../support/odoo";
import { openMenu, openRow } from "../../../support/form";
import { MENU } from "../../../support/menus";
import { CUSTOMERS, addToCart, clearCarts, continueToDetails, orderAt } from "./setup";

describe("WF-01 portal cart and order claiming (F-04, F-05)", () => {
  it("TC-F04-02 orders a package with its parameters", () => {
    clearCarts(CUSTOMERS.nuocSach);
    cy.signInAs("customer");
    cy.visit("/catalog");
    addToCart("Bottled water basic", "Bottled water");
    cy.location("pathname").should("match", frontendPath("/cart"));
    cy.get("form[action$='/cart/line']").should("have.length", 1);
    cy.contains(".list-group-item", "Bottled water basic").find("form[action$='/cart/line']").should("exist");
    refAs("demo.head_of_sales", CUSTOMERS.nuocSach.company)
      .then(({ id }) =>
        callAs(
          "demo.head_of_sales",
          "sale.order.line",
          "search_read",
          [
            [
              ["order_id.customer_id", "=", id],
              ["order_id.order_status", "=", "draft"],
            ],
          ],
          {
            fields: ["product_id", "price_unit", "linked_line_id"],
          },
        ),
      )
      .should((lines) => {
        const parts = lines.filter((line) => line.linked_line_id);
        expect(parts, "parameters of the package").not.to.be.empty;
        expect(
          parts.every((part) => part.price_unit === 0),
          "parameters priced in the package",
        ).to.be.true;
      });
    clearCarts(CUSTOMERS.nuocSach);
  });

  it("TC-F04-03 refuses a cart submitted without an e-mail address", () => {
    becomeVisitor();
    addToCart("Lead (Pb)", "Domestic water");
    continueToDetails();
    cy.get("form[action$='/cart/submit'] input[name=email]").should("have.attr", "required");
    // The browser asks for the address first; the server refuses a form sent without it all the same.
    cy.get("form[action$='/cart/submit'] input[name=email]").invoke("removeAttr", "required");
    cy.get("form[action$='/cart/submit'] input[name=name]").type("Lê Văn Khách");
    cy.get("label[for=collection_method_drop_off]").click();
    cy.get("form[action$='/cart/submit'] button[type=submit]").click();
    cy.location("pathname").should("match", frontendPath("/cart/details"));
    cy.contains(".alert-danger", "Enter an e-mail address.");
    cy.get("form[action$='/cart/submit']").should("exist");
  });

  it("TC-F04-04 keeps the cart after refusing a date that is too early, and the details the visitor entered", () => {
    becomeVisitor().then(() => {
      addToCart("Lead (Pb)", "Domestic water");
      cy.location("pathname").should("match", frontendPath("/cart"));
      // The calendar offers no earlier day; the server refuses one sent all the same.
      cy.get("#requested_date_none").invoke("val", "2020-01-01");
      cy.get("label[for=requested_date_none]").click();
      cy.contains("button[form=o_medilab_cart_form]", "Continue").click();
      cy.location("pathname").should("match", frontendPath("/cart"));
      cy.contains(".alert-danger", "Choose a date on or after");
      cy.contains(".list-group-item", "Lead (Pb)").should("exist");

      cy.get("label[for=requested_date_none]").click();
      continueToDetails();
      cy.intercept("POST", "**/cart/details/save").as("saveDetails");
      cy.get("form[action$='/cart/submit'] input[name=name]").type("Lê Văn Khách");
      cy.get("form[action$='/cart/submit'] input[name=email]").type("priority@example.test");
      cy.get("form[action$='/cart/submit'] input[name=phone]").type("0901234567");
      cy.wait("@saveDetails").its("response.statusCode").should("eq", 204);

      cy.visit("/cart");
      continueToDetails();
      cy.get("form[action$='/cart/submit'] input[name=name]").should("have.value", "Lê Văn Khách");
      cy.get("form[action$='/cart/submit'] input[name=email]").should("have.value", "priority@example.test");
      cy.get("form[action$='/cart/submit'] input[name=phone]").should("have.value", "0901234567");
    });
  });

  it("TC-F08-04 tells the customer that a date before the standard return date is a priority request", () => {
    becomeVisitor().then(() => {
      // Lead (Pb) on domestic water is accredited, so customers order it, and takes three working days, longer than the
      // shortest priority turnaround.
      addToCart("Lead (Pb)", "Domestic water");
      cy.location("pathname").should("match", frontendPath("/cart"));
      cy.get(".o_medilab_priority_notice").should("not.be.visible");
      cy.get(".o_medilab_requested_date").then(($picker) => {
        const standard = $picker.attr("data-standard");
        expect(standard, "the standard return date").to.be.a("string").and.not.be.empty;
        // The calendar opens with Or choose a date.
        cy.get("label[for=requested_date_pick]").click();
        cy.get("label.o_medilab_date_priority:visible").first().click();
        cy.get(".o_medilab_priority_notice").should("be.visible").and("contain", "sooner than the standard turnaround");
        cy.get(`label[for=requested_date_${standard}]`).click();
        cy.get(".o_medilab_priority_notice").should("not.be.visible");
      });
    });
  });

  it("TC-F05-02 lets a salesperson who reads every order read another salesperson's order without changing it", () => {
    refAs("demo.administrator", "sol_demo.demo_sale_order_history_sales_2_1").then((other) => {
      cy.signInAs("sales");
      call("sale.order", "read", [[other.id], ["name", "order_can_edit"]]).then(([read]) => {
        expect(read.name).to.match(/^S\d+/);
        expect(read.order_can_edit).to.be.false;
      });
      callRefused("sale.order", "write", [[other.id], { note: "Changed by another salesperson" }]).should("match", /S\d+/);
      cy.visit("/odoo/unclaimed-orders");
      cy.get(".o_data_row").should("have.length.greaterThan", 0);
      cy.signInAs("head_of_sales");
      cy.readRecord(other, ["name"]).its("name").should("match", /^S\d+/);
    });
  });

  it("TC-F05-03 refuses to claim an order another salesperson already claimed", () => {
    orderAt("claimed").then((order) => {
      cy.signInAs("head_of_sales");
      cy.openRecord(order);
      cy.get(".o_statusbar_buttons button[name=action_claim]").should("not.exist");
      callRefused("sale.order", "action_claim", [[order.id]]).should("eq", "This order is already claimed.");
      cy.readRecord(order, ["user_id"]).its("user_id.1").should("eq", "Nguyễn Thị Thu");
    });
  });

  it("TC-F05-04 hides No advance from Sales but shows it to authorized users", () => {
    orderAt("claimed").then((order) => {
      callAs("demo.sales", "sale.order", "read", [[order.id], ["name"]]).then(([{ name }]) => {
        const openOrder = () => {
          openMenu(MENU.sales, MENU.orders);
          openRow(name);
        };

        // The advance is chosen in the Send quotation dialog.
        const advanceChoices = () => {
          openOrder();
          cy.get(".o_statusbar_buttons button[name=action_send_quotation]:visible").click();
          cy.get(".modal:visible .o_field_widget[name=advance_mode] input").click();
          return cy
            .get(".o_select_menu_item")
            .then(($items) => [...$items].map((item) => item.textContent.trim()));
        };

        cy.signInAs("sales");
        advanceChoices().should((items) => {
          expect(items.join(" ")).not.to.match(/No advance|Không tạm ứng/);
        });

        for (const role of ["head_of_sales", "administrator"]) {
          cy.signInAs(role);
          advanceChoices().should((items) => {
            expect(items.join(" ")).to.match(/No advance|Không tạm ứng/);
          });
        }
      });
    });
  });
});
