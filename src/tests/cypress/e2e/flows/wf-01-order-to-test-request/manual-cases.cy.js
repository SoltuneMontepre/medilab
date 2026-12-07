import { choose } from "../../../support/form";
import { call, callAs, callRefused, portalPostAs, refAs } from "../../../support/odoo";
import { step } from "../../../support/steps";
import { CUSTOMERS, clearCarts, continueToDetails, currentRequest, latestQuotation, orderAt, parameterProduct, pickupDay, requestPaymentPath } from "./setup";

const SALES = "demo.sales";
const HEAD_OF_SALES = "demo.head_of_sales";
const ACCOUNTANT = "demo.accountant";
const ADMIN = "demo.administrator";
const LEAD = "sol_demo.demo_test_parameter_lead";
const BOTTLED_WATER = "sol_demo.demo_sample_type_bottled_water";
// Lead (Pb) costs 280,000 VND, with 10% VAT.
const LEAD_TOTAL = 308000;
const ACTIONS = ".o_statusbar_buttons";
const DIALOG = ".modal:visible";

// An order Sales creates in Sales > Orders for a customer who calls or comes to the counter: Lead (Pb) on bottled water,
// already claimed by its salesperson.
function salesOrder(customer) {
  const order = { model: "sale.order" };
  const refs = {};
  refAs(SALES, customer.company).then(({ id }) => (refs.customer = id));
  refAs(SALES, customer.contact).then(({ id }) => (refs.contact = id));
  refAs(SALES, BOTTLED_WATER).then(({ id }) => (refs.sampleType = id));
  parameterProduct(LEAD).then((id) => (refs.product = id));
  cy.then(() =>
    callAs(
      SALES,
      "sale.order",
      "create",
      [
        {
          customer_id: refs.customer,
          partner_id: refs.contact,
          expected_collection_date: pickupDay(),
          order_line: [[0, 0, { product_id: refs.product, product_uom_qty: 1 }]],
        },
      ],
      { context: { medilab_sales_order: true } },
    ),
  ).then((id) => (order.id = id));
  cy.then(() =>
    callAs(SALES, "medilab.order.sample", "create", [
      { order_id: order.id, customer_sample_name: `Bottled water ${order.id}`, sample_type_id: refs.sampleType, physical_state: "liquid" },
    ]),
  ).then((sampleId) =>
    callAs(SALES, "sale.order", "read", [[order.id], ["order_line"]]).then(([read]) =>
      callAs(SALES, "sale.order.line", "write", [read.order_line, { sample_id: sampleId, sample_type_id: refs.sampleType }]),
    ),
  );
  cy.then(() => callAs(SALES, "sale.order", "read", [[order.id], ["source", "order_status"]])).then(([read]) => {
    expect(read.source, "created by Sales").to.equal("sales");
    expect(read.order_status, "claimed by its salesperson").to.equal("claimed");
  });
  return cy.then(() => order);
}

// The Send quotation dialog of the open order.
function openSendDialog() {
  cy.get(`${ACTIONS} button[name=action_send_quotation]:visible`).click();
  cy.get(`${DIALOG} button[name=action_send]`).should("be.visible");
}

function setAdvanceValue(value) {
  cy.get(`${DIALOG} .o_field_widget[name=advance_value] input`).clear().type(String(value)).blur();
}

// The day `offsetDays` from today in the laboratory's time zone, as [day, month, year].
function labDay(offsetDays) {
  const moment = new Date(Date.now() + offsetDays * 86400000);
  const part = (unit) => Number(moment.toLocaleString("en-GB", { timeZone: "Asia/Ho_Chi_Minh", [unit]: "numeric" }));
  return [part("day"), part("month"), part("year")];
}

// Picks the payment deadline's day in its calendar, keeping its time, and applies it.
function setDeadline(offsetDays) {
  const [day, month, year] = labDay(offsetDays);
  const field = `${DIALOG} .o_field_widget[name=payment_deadline] button.o_input`;
  cy.get(field)
    .invoke("attr", "value")
    .then((shown) => {
      // Shown as dd/mm/yyyy hh:mm:ss to a Vietnamese user.
      const [, shownMonth, shownYear] = shown.split(" ")[0].split("/").map(Number);
      const months = (year - shownYear) * 12 + (month - shownMonth);
      cy.get(field).click();
      cy.get(".o_datetime_picker").should("be.visible");
      for (let index = 0; index < Math.abs(months); index += 1) {
        cy.get(`.o_datetime_picker ${months > 0 ? ".o_next" : ".o_previous"}`).click();
      }
      cy.contains(".o_datetime_picker .o_date_item_cell:not(.o_out_of_range)", new RegExp(`^${day}$`)).click();
      cy.contains(".o_datetime_picker button", "Áp dụng").click();
      cy.get(".o_datetime_picker").should("not.exist");
      const pad = (value) => String(value).padStart(2, "0");
      cy.get(field).invoke("attr", "value").should("match", new RegExp(`^${pad(day)}/${pad(month)}/${year} `));
    });
}

// What sending a quotation could change: the order's quotation follow-up and its sent revisions.
function quotationState(order) {
  return () =>
    callAs(SALES, "sale.order", "read", [[order.id], ["state", "quotation_follow_up", "quotation_ids", "payment_request_id"]]).then(([read]) => read);
}

// Sends the dialog and requires the refusal, closing its message so the dialog can be sent again.
function sendRefused(order, message) {
  cy.expectRefusal({
    read: quotationState(order),
    action: () => cy.get(`${DIALOG} button[name=action_send]`).click(),
    message,
  });
  cy.get(".o_error_dialog .btn-close").click();
  cy.get(".o_error_dialog").should("not.exist");
}

// The order's header offers neither confirming the order nor starting sample collection.
function expectNotConfirmable(order) {
  cy.openRecord(order);
  cy.get(`${ACTIONS} button[name=action_revise_quotation]:visible`).should("exist");
  cy.get(`${ACTIONS} button[name=action_confirm_order]:visible`).should("not.exist");
  cy.get(`${ACTIONS} button[name=action_start_sample_collection]:visible`).should("not.exist");
  cy.readRecord(order, ["quotation_follow_up", "order_status"]).should("deep.include", { quotation_follow_up: "unpaid", order_status: "claimed" });
}

// The online payment form of the order's quotation, filled with `amount` and sent with PayOS.
function payWithPayos(amount) {
  cy.get("#medilab_payment_amount").clear().type(String(amount));
  cy.get("button[name=method][value=payos]").click();
}

// A refused online payment: the browser rejects the amount before sending it, or the page says why.
function expectPaymentRefused(order, request, message) {
  cy.get("#medilab_payment_amount").then(($input) => {
    if ($input[0].validity.valid) {
      cy.contains(".alert", message).should("be.visible");
    } else {
      cy.location("pathname").should("eq", `/orders/${order.id}/quotation`);
    }
  });
  cy.get("#payos-pending").should("not.exist");
  callAs(ADMIN, "payment.transaction", "search_count", [[["payment_request_id", "=", request.id]]]).should("eq", 0);
}

describe("WF-01 manual test cases", () => {
  it("MTC-WF01-004 refuses a pickup without a pickup address and submits it with one", () => {
    const note = "Gọi bảo vệ ở cổng số 2";
    clearCarts(CUSTOMERS.nuocSach);
    step("The customer has Lead (Pb) in the cart and is on Your details");
    cy.signInAs("customer");
    cy.visit("/catalog");
    cy.contains(".card h3", "Lead (Pb)").closest(".card").find("button[type=submit]").click();
    cy.location("pathname").should("eq", "/cart");
    continueToDetails();
    step("The customer chooses Pickup by the laboratory and clears the pickup address");
    cy.get("label[for=collection_method_pickup]").click();
    cy.get("#collection_address").should("be.visible").clear();
    cy.get("#collection_note").clear().type(note);
    cy.get("label[for=collection_time_morning]").click();
    step("Submitting is refused, and the details page keeps what was entered");
    cy.get("form[action='/cart/submit'] button[type=submit]").click();
    cy.location("pathname").should("eq", "/cart/details");
    cy.contains(".alert-danger", "Give the address the samples are picked up from.").should("be.visible");
    cy.get("form[action='/cart/submit']").should("exist");
    cy.get("#collection_method_pickup").should("be.checked");
    cy.get("#collection_time_morning").should("be.checked");
    cy.get("#collection_note").should("have.value", note);
    cy.get("#collection_address").should("be.visible").and("have.value", "");
    step("With a pickup address the order is submitted");
    cy.get("#collection_address").type("12 Nguyễn Huệ, Quận 1");
    cy.get("form[action='/cart/submit'] button[type=submit]").click();
    cy.contains("h1", "Order submitted").should("be.visible");
  });

  it("MTC-WF01-023 refuses an advance of 0% or above 100%, a fixed advance of 0 and a past deadline, and accepts 100%", () => {
    orderAt("claimed").then((order) => {
      cy.signInAs("sales");
      cy.openRecord(order);
      step("Sales asks for a bank transfer advance of 0%");
      openSendDialog();
      choose("payment_method", "Chuyển khoản");
      choose("advance_mode", "Phần trăm");
      setAdvanceValue(0);
      sendRefused(order, "Tỷ lệ tạm ứng phải lớn hơn 0 và không quá 100.");
      step("An advance of 101% is refused");
      setAdvanceValue(101);
      sendRefused(order, "Tỷ lệ tạm ứng phải lớn hơn 0 và không quá 100.");
      step("A fixed advance amount of 0 is refused");
      choose("advance_mode", "Số tiền cố định");
      setAdvanceValue(0);
      sendRefused(order, "Số tiền tạm ứng phải lớn hơn 0.");
      step("A payment deadline of yesterday is refused");
      choose("advance_mode", "Phần trăm");
      setAdvanceValue(30);
      setDeadline(-1);
      sendRefused(order, "Chọn hạn thanh toán trong tương lai.");
      step("An advance of 100% due in three days is sent and asks the full total");
      setAdvanceValue(100);
      setDeadline(3);
      cy.get(`${DIALOG} button[name=action_send]`).click();
      cy.get(".modal", { timeout: 60000 }).should("not.exist");
      latestQuotation(order.id).its("status").should("eq", "sent");
      currentRequest(order).should("deep.include", { kind: "advance", amount: LEAD_TOTAL, remaining_amount: LEAD_TOTAL, state: "open" });
    });
  });

  it("MTC-WF01-034 refuses an online payment above the amount still needed or of zero, and opens PayOS for exactly what is needed", () => {
    orderAt("sent").then((order) => {
      currentRequest(order).then((request) => {
        expect(request.remaining_amount, "still needed").to.equal(92400);
        cy.signInAs("customer");
        cy.visit(`/orders/${order.id}/quotation`);
        cy.get(`form[action='${requestPaymentPath(order, request)}']`).should("exist");
        step("An amount of 92,401 VND is refused");
        payWithPayos(92401);
        expectPaymentRefused(order, request, "A payment cannot be more than the amount still owed.");
        step("An amount of 0 VND is refused");
        cy.visit(`/orders/${order.id}/quotation`);
        payWithPayos(0);
        expectPaymentRefused(order, request, "Enter an amount greater than zero.");
        step("Exactly the 92,400 VND still needed opens the PayOS page");
        cy.visit(`/orders/${order.id}/quotation`);
        payWithPayos(92400);
        cy.get("#payos-pending").should("be.visible");
        callAs(ADMIN, "payment.transaction", "search_read", [[["payment_request_id", "=", request.id]]], { fields: ["amount"] }).should(
          (transactions) => expect(transactions.map((transaction) => transaction.amount)).to.deep.equal([92400]),
        );
      });
    });
  });

  it("MTC-WF01-046 does not let sales confirm an order whose advance is unpaid, half verified or recorded and pending", () => {
    step("Order A: the advance is open and nothing is paid");
    orderAt("sent").then((orderA) => {
      step("Order B: half the advance is verified");
      orderAt("sent").then((orderB) => {
        currentRequest(orderB).then((request) => {
          portalPostAs(CUSTOMERS.nuocSach.login, `/orders/${orderB.id}/quotation`, requestPaymentPath(orderB, request), {
            method: "bank_transfer",
            amount: String(request.remaining_amount / 2),
          });
          callAs(ACCOUNTANT, "account.payment", "search", [
            [
              ["payment_request_id", "=", request.id],
              ["state", "=", "draft"],
            ],
          ]).then((ids) => {
            expect(ids, "reported transfer").to.have.length(1);
            callAs(ACCOUNTANT, "account.payment", "action_post", [ids]);
          });
          currentRequest(orderB).its("remaining_amount").should("eq", request.remaining_amount / 2);
        });
        step("Order C: Sales records the full advance, which waits for the accountant");
        orderAt("sent").then((orderC) => {
          currentRequest(orderC).then((request) =>
            callAs(SALES, "sale.order", "action_record_collection", [[orderC.id], request.remaining_amount, "cash"]),
          );
          step("None of the three orders offers Confirm order or Start sample collection");
          cy.signInAs("sales");
          for (const order of [orderA, orderB, orderC]) {
            expectNotConfirmable(order);
          }
        });
      });
    });
  });

  it("MTC-WF01-049 refuses a quotation without an advance for a customer not allowed to order on credit, whose sales terms only the Head of Sales changes", () => {
    orderAt("claimed").then((order) => {
      step("The Head of Sales sends the quotation of Nước Uống Sạch without an advance");
      cy.signInAs("head_of_sales");
      cy.openRecord(order);
      callAs(HEAD_OF_SALES, "sale.order", "read", [[order.id], ["on_credit"]]).its("0.on_credit").should("eq", false);
      openSendDialog();
      choose("advance_mode", "No advance");
      cy.on("uncaught:exception", (error) => error.message !== "RPC_ERROR" && !/UserError|ValidationError/.test(error.exceptionName ?? ""));
      cy.intercept("POST", "**/web/dataset/call_button/medilab.quotation.send/action_send*").as("send");
      cy.get(`${DIALOG} button[name=action_send]`).click();
      cy.wait("@send", { requestTimeout: 60000, responseTimeout: 60000 });
      step("Sending is refused and no quotation is sent");
      cy.readRecord(order, ["state", "quotation_ids", "payment_request_id"]).should("deep.include", { state: "draft", quotation_ids: [], payment_request_id: false });
      cy.get(".o_error_dialog").should("be.visible");
      step("Sales cannot allow Nước Uống Sạch to order on credit");
      cy.signInAs("sales");
      refAs(SALES, "sol_demo.demo_customer_nuoc_sach").then((customer) => {
        callRefused("medilab.customer.sales.terms", "create", [{ customer_id: customer.id, allow_credit: true }]).should(
          "eq",
          "Chỉ Trưởng phòng kinh doanh mới được thay đổi điều khoản bán hàng của khách hàng.",
        );
        callAs(HEAD_OF_SALES, "medilab.customer.sales.terms", "search_count", [
          [
            ["customer_id", "=", customer.id],
            ["allow_credit", "=", true],
          ],
        ]).should("eq", 0);
      });
    });
  });

  it("MTC-WF01-050 lets a counter customer pay the advance in cash, which the accountant confirms, before Sales confirms the order", () => {
    salesOrder(CUSTOMERS.nuocSach).then((order) => {
      step("Sales sends the quotation with a cash advance of the full amount");
      cy.signInAs("sales");
      cy.openRecord(order);
      openSendDialog();
      choose("payment_method", "Tiền mặt");
      choose("advance_mode", "Toàn bộ số tiền");
      cy.get(`${DIALOG} button[name=action_send]`).click();
      cy.get(".modal", { timeout: 60000 }).should("not.exist");
      currentRequest(order).should("deep.include", { kind: "advance", amount: LEAD_TOTAL, state: "open" });

      step("Print quotation opens the PDF of the revision as sent");
      cy.intercept("POST", "**/web/dataset/call_button/sale.order/action_print_quotation*").as("print");
      cy.get(`${ACTIONS} button[name=action_print_quotation]:visible`).click();
      latestQuotation(order.id).then((quotation) =>
        callAs(SALES, "medilab.quotation", "read", [[quotation.id], ["attachment_id"]]).then(([{ attachment_id }]) =>
          cy
            .wait("@print")
            .its("response.body.result.url")
            .should("eq", `/web/content/${attachment_id[0]}`)
            .then((url) => cy.request(url).its("headers.content-type").should("include", "application/pdf")),
        ),
      );

      step("Sales records the cash payment of 308,000 VND, which waits for the accountant");
      cy.contains(`${ACTIONS} button`, "Ghi nhận thanh toán").click();
      cy.get(`${DIALOG} .o_field_widget[name=amount] input`).should("have.value", "308.000");
      cy.get(`${DIALOG} .o_field_widget[name=method] .o_select_menu_toggler`).should("have.value", "Tiền mặt");
      cy.get(`${DIALOG} button[name=action_record]`).click();
      cy.get(".modal").should("not.exist");
      cy.reload();
      cy.get(`${ACTIONS} button[name=action_confirm_order]:visible`).should("not.exist");
      cy.readRecord(order, ["quotation_follow_up", "invoice_ids"]).should("deep.include", { quotation_follow_up: "unpaid", invoice_ids: [] });

      step("The accountant confirms the cash payment");
      currentRequest(order).then((request) =>
        callAs(ACCOUNTANT, "account.payment", "search", [
          [
            ["payment_request_id", "=", request.id],
            ["state", "=", "draft"],
          ],
        ]).then((ids) => {
          expect(ids, "pending cash payment").to.have.length(1);
          callAs(ACCOUNTANT, "account.payment", "action_post", [ids]);
        }),
      );
      callAs(SALES, "sale.order", "read", [[order.id], ["quotation_follow_up", "invoice_ids"]]).then(([read]) => {
        expect(read.quotation_follow_up, "Quotation").to.equal("paid");
        callAs(ACCOUNTANT, "account.move", "read", [read.invoice_ids, ["state"]]).should((invoices) =>
          expect(invoices.map((invoice) => invoice.state)).to.deep.equal(["posted"]),
        );
      });

      step("Sales confirms the order without the customer accepting on the portal");
      cy.reload();
      cy.get(`${ACTIONS} button[name=action_confirm_order]:visible`).click();
      cy.get(".modal-footer .btn-primary").click();
      cy.get(`${ACTIONS} button[name=action_confirm_order]`).should("not.exist");
      cy.readRecord(order, ["order_status", "test_request_id"]).then((read) => {
        expect(read.order_status).to.equal("confirmed");
        callAs("demo.sample_delivery_staff", "medilab.test.request", "read", [[read.test_request_id[0]], ["status"]]).its("0.status").should("eq", "confirmed");
      });
      call("medilab.payment.request", "search_count", [
        [
          ["order_id", "=", order.id],
          ["kind", "=", "balance"],
        ],
      ]).should("eq", 0);

      step("The quotation PDF names each way by its method and no subcontractor");
      callAs(SALES, "sale.order.line", "search_read", [
        [
          ["order_id", "=", order.id],
          ["parameter_method_id", "!=", false],
        ],
      ], { fields: ["parameter_method_id"] }).then((lines) => {
        expect(lines, "quoted ways").not.to.be.empty;
        const wayIds = lines.map((line) => line.parameter_method_id[0]);
        callAs("demo.administrator", "medilab.parameter.method", "read", [wayIds, ["method_id"]]).then((ways) =>
          callAs("demo.administrator", "medilab.subcontractor", "search_read", [[]], { fields: ["display_name"], context: { active_test: false } }).then(
            (subcontractors) =>
              cy
                .request(`/report/html/sale.report_saleorder/${order.id}`)
                .its("body")
                .should((html) => {
                  const text = new DOMParser().parseFromString(html, "text/html").body.textContent;
                  for (const way of ways) expect(text, "way named by its method").to.contain(way.method_id[1]);
                  for (const subcontractor of subcontractors) expect(text, "subcontractor").not.to.contain(subcontractor.display_name);
                }),
          ),
        );
      });
    });
  });

  it("MTC-WF01-051 lets the Head of Sales send a Sales-created order of a credit customer without an advance and confirm it at once", () => {
    salesOrder(CUSTOMERS.anPhu).then((order) => {
      step("The Head of Sales sends the quotation without an advance");
      cy.signInAs("head_of_sales");
      cy.openRecord(order);
      openSendDialog();
      choose("advance_mode", "No advance");
      cy.get(`${DIALOG} button[name=action_send]`).click();
      cy.get(".modal", { timeout: 60000 }).should("not.exist");
      step("Confirm order is offered right after sending");
      cy.get(`${ACTIONS} button[name=action_confirm_order]:visible`).click();
      cy.get(".modal-footer .btn-primary").click();
      cy.get(`${ACTIONS} button[name=action_confirm_order]`).should("not.exist");
      step("The order is confirmed, its quotation accepted, its payment on credit and its test request confirmed");
      cy.readRecord(order, ["order_status", "payment_badge_status", "payment_request_id", "test_request_id"]).then((read) => {
        expect(read.order_status).to.equal("confirmed");
        expect(read.payment_badge_status, "Payment").to.equal("on_credit");
        expect(read.payment_request_id, "payment request").to.equal(false);
        cy.get(".o_field_widget[name=payment_badge_status]").should("contain", "On Credit");
        latestQuotation(order.id).should((quotation) => {
          expect(quotation.status).to.equal("accepted");
          expect(quotation.payment_request_ids).to.be.empty;
        });
        callAs("demo.sample_delivery_staff", "medilab.test.request", "read", [[read.test_request_id[0]], ["status"]]).its("0.status").should("eq", "confirmed");
      });
    });
  });
});
