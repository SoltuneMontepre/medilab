import { choose, save } from "../../../support/form";
import { call, callAs, callRefused, portalPostAs, refAs } from "../../../support/odoo";
import {
  ACCOUNTANT,
  ADMINISTRATOR,
  CUSTOMER,
  SALES,
  balanceOrder,
  finalInvoice,
  notifyPayos,
  onlinePayments,
  openRequestPayosLink,
  readInvoice,
  requestInvoices,
  startRequestPayos,
  transfer,
  unreconciledDay,
  unrecordedTransfer,
} from "./setup";

const PAID = ["paid", "in_payment"];

// The order's payment status, as sales reads it.
const orderPaymentStatus = (orderId) => callAs(SALES, "sale.order", "read", [[orderId], ["payment_status"]]).then(([read]) => read.payment_status);

// Sales records `amount` in cash against the order's payment request and the accountant verifies it.
function recordedPayment(order, amount) {
  callAs(SALES, "medilab.payment.collection", "create", [{ order_id: order.id, amount, method: "cash" }]).then((wizard) =>
    callAs(SALES, "medilab.payment.collection", "action_record", [[wizard]]),
  );
  return callAs(ACCOUNTANT, "account.payment", "search", [
    [
      ["payment_request_id", "=", order.request.id],
      ["state", "=", "draft"],
    ],
  ]).then((payments) => {
    expect(payments, "recorded payment").to.have.length(1);
    return callAs(ACCOUNTANT, "account.payment", "action_post", [payments]);
  });
}

// Clicks a button of the open form's header that asks for confirmation, and confirms.
function confirmButton(name) {
  cy.get(`.o_form_view .o_statusbar_buttons button[name=${name}]:visible`).click();
  cy.get(".modal:visible .modal-footer .btn-primary").click();
  cy.get(".modal").should("not.exist");
}

// Clicks a button of the open form's header and waits for its dialog.
function openDialog(button) {
  cy.get(`.o_form_view .o_statusbar_buttons ${button}:visible`).should("have.length", 1).click();
  return cy.get(".modal:visible").last();
}

// The accountant adjusts the invoice by `difference` with its Adjust dialog. Yields the adjustment invoice.
function adjust(invoice, difference) {
  cy.openRecord(invoice);
  return refAs(ADMINISTRATOR, "sol_commerce.action_medilab_invoice_adjustment").then(({ id }) => {
    openDialog(`button[name="${id}"]`).within(() => {
      cy.get(".o_field_widget[name=difference] input").clear().type(String(difference));
      cy.get("button[name=action_adjust]").click();
    });
    cy.location("pathname").should("not.match", new RegExp(`/${invoice.id}$`));
    return cy
      .location("pathname")
      .then((path) => readInvoice({ id: Number(path.split("/").pop()) }, ["move_type", "invoice_kind", "state", "amount_total"]))
      .then((read) => {
        expect(read.invoice_kind).to.equal("adjustment");
        expect(read.state).to.equal("posted");
        return read;
      });
  });
}

// Reads until `done` holds, every two seconds for at most `tries` reads.
function waitFor(read, done, tries = 45) {
  return read().then((value) => {
    if (done(value)) {
      return value;
    }
    expect(tries, "reads left").to.be.greaterThan(1);
    cy.wait(2000);
    return waitFor(read, done, tries - 1);
  });
}

// The administrator runs the overdue reminders from their scheduled job, which starts within a minute, and waits
// until that run has done every item.
function runOverdueReminders() {
  refAs(ADMINISTRATOR, "sol_commerce.scheduled_job_overdue_reminders").then((job) => {
    cy.openRecord(job);
    cy.get(".o_statusbar_buttons button[name=action_run]:visible").click();
    cy.get(".o_notification").should("be.visible");
    waitFor(
      () => callAs(ADMINISTRATOR, job.model, "read", [[job.id], ["run_requested_by_id", "last_run_status", "pending_count"]]),
      ([read]) => !read.run_requested_by_id && read.last_run_status !== "running" && read.pending_count === 0,
    );
  });
}

// Today's overdue reminders of the invoice.
function reminders(invoice) {
  const today = new Date().toLocaleDateString("sv-SE", { timeZone: "Asia/Ho_Chi_Minh" });
  return callAs(ADMINISTRATOR, "mail.message", "search_read", [[["notification_key", "=", `invoice:${invoice.id}:overdue:${today}`]]], {
    fields: ["id"],
  });
}

describe("SF-01 Invoicing and payment collection", () => {
  it("TC-SF01-M posts a final invoice and receipt when PayOS verifies the balance", () => {
    balanceOrder().then((order) => {
      requestInvoices(order.request).should("be.empty");
      cy.signInAs("customer");
      cy.visit(`/orders/${order.id}`);
      cy.contains("h2", "Balance payment request");
      cy.get("button[name=method][value=payos]").click();
      cy.get("#payos-pending").should("be.visible");
      openRequestPayosLink(order.request).then((link) => {
        // PayOS sends the browser back with its own query; only the signed notification records the money.
        cy.visit(`/payment/payos/return?code=00&cancel=false&status=PAID&orderCode=${link.reference}`);
        cy.get("#payos-confirming").should("be.visible");
        requestInvoices(order.request).should("be.empty");
        notifyPayos(transfer(link));
        cy.get("#payos-check-again").click();
        cy.get("#payos-paid").should("be.visible");
        cy.get("#payos-document").click();
        cy.location("pathname").should("eq", `/orders/${order.id}`);
      });
      requestInvoices(order.request).then(([invoice]) => {
        expect(invoice.invoice_kind).to.equal("final");
        expect(invoice.state).to.equal("posted");
        expect(invoice.amount_total).to.equal(order.request.amount);
        expect(invoice.amount_residual).to.equal(0);
        expect(invoice.payment_state).to.be.oneOf(PAID);
        orderPaymentStatus(order.id).should("eq", "paid");
        onlinePayments(invoice).then(([payment]) => {
          expect(payment.state).to.be.oneOf(["paid", "reconciled"]);
          cy.visit(`/my/invoices/${invoice.id}/receipt/${payment.id}`);
          cy.contains("body", new RegExp(order.request.amount.toLocaleString("en-US").replaceAll(",", "[.,]")));
        });
      });
    });
  });

  it("TC-SF01-A1 invoices each verified installment and funds the balance once the rest arrives", () => {
    balanceOrder().then((order) => {
      const part = Math.floor(order.request.amount / 2);
      const rest = order.request.amount - part;
      // The customer agreed the installments with Sales, who records the first one for the accountant to verify.
      recordedPayment(order, part);
      requestInvoices(order.request).then((invoices) => {
        expect(invoices).to.have.length(1);
        expect(invoices[0].amount_total).to.equal(part);
      });
      orderPaymentStatus(order.id).should("eq", "partial");
      // The portal asks the customer for the rest, which they pay online.
      cy.signInAs("customer");
      cy.visit(`/orders/${order.id}`);
      cy.get("button[name=method][value=payos]").click();
      cy.get("#payos-pending").should("be.visible");
      openRequestPayosLink(order.request).then((link) => {
        expect(link.amount).to.equal(rest);
        notifyPayos(transfer(link));
      });
      requestInvoices(order.request).should((invoices) => {
        expect(invoices.map((invoice) => invoice.amount_total)).to.have.members([part, rest]);
        expect(invoices.every((invoice) => invoice.amount_residual === 0)).to.equal(true);
      });
      orderPaymentStatus(order.id).should("eq", "paid");
    });
  });

  it("TC-SF01-A2 lets Sales record cash for the accountant to verify", () => {
    balanceOrder().then((order) => {
      cy.signInAs("sales");
      cy.openRecord(order);
      refAs(ADMINISTRATOR, "sol_commerce.action_payment_collection").then(({ id }) => {
        openDialog(`button[name="${id}"]`)
          .find(".o_field_widget[name=amount] input")
          .type(String(order.request.amount));
        call("medilab.payment.collection", "fields_get", [["method"]], { attributes: ["selection"] }).then(({ method }) => {
          const cash = new Map(method.selection).get("cash");
          expect(cash, "cash payment option").to.be.a("string").and.not.be.empty;
          choose("method", cash);
        });
        cy.get(".modal:visible button[name=action_record]").click();
      });
      cy.get(".modal:visible").should("not.exist");
      callAs(ACCOUNTANT, "account.payment", "search_read", [[["payment_request_id", "=", order.request.id]]], {
        fields: ["state", "method"],
      }).then(([payment]) => {
        expect(payment.state).to.equal("draft");
        expect(payment.method).to.equal("cash");
        requestInvoices(order.request).should("be.empty");
        cy.signInAs("accountant");
        cy.openRecord({ model: "account.payment", id: payment.id });
        cy.intercept("POST", "**/web/dataset/call_button/account.payment/action_post*").as("verifyPayment");
        cy.get(".o_statusbar_buttons button[name=action_post]:visible").click();
        cy.get(".modal-footer .btn-primary").click();
        cy.wait("@verifyPayment").its("response.body").should("not.have.property", "error");
      });
      requestInvoices(order.request).its("0.state").should("eq", "posted");
    });
  });

  it("TC-SF01-A3 rejects a pending payment with a reason, tells the salesperson and leaves the invoice as it was", () => {
    const reason = "The transfer did not reach the bank account.";
    finalInvoice().then((invoice) => {
      const page = `/my/invoices/${invoice.id}`;
      portalPostAs(CUSTOMER.login, page, `${page}/pay`, { method: "bank_transfer", amount: 50000 });
      callAs(ACCOUNTANT, "account.payment", "search", [
        [
          ["invoice_ids", "in", [invoice.id]],
          ["state", "=", "draft"],
        ],
      ]).then(([paymentId]) => {
        const payment = { model: "account.payment", id: paymentId };
        cy.signInAs("accountant");
        cy.openRecord(payment);
        cy.contains(".o_statusbar_buttons button", "Reject").click();
        cy.get(".modal:visible").within(() => {
          cy.contains("The payment will be rejected and will leave the amount owed unchanged.").should("be.visible");
          cy.get("[name=reason] textarea").type(reason);
          cy.get("button[name=action_reject]").click();
        });
        cy.get(".modal:visible").should("not.exist");
        cy.readRecord(payment, ["state", "reviewed_by_id"]).should((read) => {
          expect(read.state).to.equal("canceled");
          expect(read.reviewed_by_id[1]).to.be.a("string").and.not.be.empty;
        });
        readInvoice(invoice, ["payment_state", "order_id"]).then((read) => {
          expect(read.payment_state).to.equal("not_paid");
          refAs(SALES, "sol_demo.demo_person_sales").then(({ id: salespersonId }) =>
            callAs(
              SALES,
              "medilab.task",
              "search_read",
              [
                [
                  ["document_model", "=", "sale.order"],
                  ["document_id", "=", read.order_id[0]],
                  ["action", "=", "record_payment"],
                ],
              ],
              { fields: ["assignee_id", "status", "note"] },
            ).then(([task]) => {
              expect(task.assignee_id[0], "the salesperson").to.equal(salespersonId);
              expect(task.status).to.equal("assigned");
              expect(task.note).to.contain(reason);
            }),
          );
        });
      });
    });
  });

  it("TC-SF01-A4 lowers and raises what is owed with adjustment invoices and leaves the original invoice unchanged", () => {
    finalInvoice().then((invoice) => {
      readInvoice(invoice, ["amount_total", "amount_owed"]).then((before) => {
        cy.signInAs("accountant");
        adjust(invoice, -50000).then((lowering) => {
          expect(lowering.move_type).to.equal("out_refund");
          readInvoice(invoice, ["amount_total", "amount_owed"]).should((read) => {
            expect(read.amount_total, "original invoice").to.equal(before.amount_total);
            expect(read.amount_owed).to.equal(before.amount_owed - lowering.amount_total);
          });
          adjust(invoice, 20000).then((raising) => {
            expect(raising.move_type).to.equal("out_invoice");
            readInvoice(invoice, ["amount_total", "amount_owed"]).should((read) => {
              expect(read.amount_total, "original invoice").to.equal(before.amount_total);
              expect(read.amount_owed).to.equal(before.amount_owed - lowering.amount_total + raising.amount_total);
            });
          });
        });
      });
    });
  });

  it("TC-SF01-A5 reminds the customer of an invoice unpaid after its due date, once each day", () => {
    const due = new Date(Date.now() - 3 * 86400000).toISOString().slice(0, 10);
    finalInvoice({ values: { invoice_date: due, invoice_date_due: due, invoice_payment_term_id: false } }).then((invoice) => {
      readInvoice(invoice, ["is_overdue"]).its("is_overdue").should("eq", true);
      callAs(ACCOUNTANT, "account.move", "search", [[["is_overdue", "=", true]]]).should("include", invoice.id);
      cy.signInAs("administrator");
      runOverdueReminders();
      reminders(invoice).should("have.length", 1);
      // A second run on the same day does not remind the customer again.
      runOverdueReminders();
      reminders(invoice).should("have.length", 1);
    });
  });

  it("TC-SF01-A6 flags a PayOS transfer with no payment, whose payment the accountant posts before locking the day", () => {
    finalInvoice().then((invoice) => {
      unreconciledDay().then((day) => {
        unrecordedTransfer(invoice, day).then((transactionId) => {
          cy.signInAs("accountant");
          cy.visit("/odoo/reconciliation-days/new");
          // The accountant's language writes dates month first.
          const [year, month, date] = day.split("-");
          cy.get(".o_field_widget[name=day] input").clear().type(`${month}/${date}/${year}{enter}`);
          save();
          cy.get(".o_field_widget[name=missing_payment_count] .o_stat_value").should("have.text", "1");
          cy.get(".o_field_widget[name=transaction_ids] .o_data_row").should("have.length", 1);
          confirmButton("action_post_missing_payments");
          // The day counts no missing payment any more, so it no longer shows the count.
          cy.get(".o_field_widget[name=missing_payment_count]").should("not.exist");
          confirmButton("action_lock");
          cy.get(".o_statusbar_buttons button[name=action_lock]").should("not.exist");
          callAs(ACCOUNTANT, "payment.transaction", "read", [[transactionId], ["payment_id"]])
            .its("0.payment_id")
            .should("be.ok");
          readInvoice(invoice, ["payment_state"]).its("payment_state").should("be.oneOf", PAID);
          callAs(ACCOUNTANT, "medilab.reconciliation.day", "search_read", [[["day", "=", day]]], { fields: ["status"] })
            .its("0.status")
            .should("eq", "locked");
        });
      });
    });
  });

  it("TC-SF01-A7 shows Sales the laboratory's bank transfer QR without saying PayOS is not configured", () => {
    refAs(ADMINISTRATOR, "sol_commerce.payment_provider_payos").then(({ model, id }) =>
      callAs(ADMINISTRATOR, model, "read", [[id], ["is_published"]])
        .its("0.is_published")
        .should("eq", true),
    );
    balanceOrder().then((order) => {
      cy.signInAs("sales");
      cy.openRecord(order);
      refAs(ADMINISTRATOR, "sol_commerce.action_payment_collection").then(({ id }) => {
        openDialog(`button[name="${id}"]`);
        call("medilab.payment.collection", "fields_get", [["method"]], { attributes: ["selection"] }).then(({ method }) =>
          choose("method", new Map(method.selection).get("bank_transfer")),
        );
        // The laboratory has a bank account, so Sales shows its transfer QR instead of generating one with PayOS.
        cy.get(".modal:visible .o_field_widget[name=qr_html] img[alt='Bank QR']").should("be.visible");
        cy.get(".modal:visible button[name=action_generate_payos_qr]").should("not.exist");
        cy.get(".modal:visible .alert").should("not.exist");
      });
    });
  });

  it("TC-SF01-E1 refuses a payment above the amount still owed", () => {
    finalInvoice().then((invoice) => {
      readInvoice(invoice, ["amount_residual"]).then(({ amount_residual: owed }) => {
        expect(owed, "amount still owed").to.be.greaterThan(0);
        cy.signInAs("accountant");
        cy.openRecord(invoice);
        cy.expectRefusal({
          action: () => {
            openDialog("button[name=action_register_payment]").within(() => {
              cy.get(".o_field_widget[name=amount] input")
                .clear()
                .type(String(owed + 1000));
              cy.get("button[name=action_create_payments]").click();
            });
          },
          message: "A payment cannot be more than the amount still owed.",
          read: () => readInvoice(invoice, ["amount_residual", "payment_state"]),
        });
      });
    });
  });

  it("TC-SF01-E2 refuses editing a posted invoice", () => {
    finalInvoice().then((invoice) => {
      readInvoice(invoice, ["state"]).its("state").should("eq", "posted");
      cy.signInAs("accountant");
      cy.openRecord(invoice);
      // The posted invoice offers no Reset to Draft, and the server refuses it.
      cy.get(".o_statusbar_buttons button[name=button_draft]").should("not.exist");
      readInvoice(invoice, ["state", "amount_total", "write_date"]).then((before) => {
        callRefused(invoice.model, "button_draft", [[invoice.id]]).should(
          "eq",
          "A posted invoice cannot be edited. Correct it with an adjustment invoice.",
        );
        readInvoice(invoice, ["state", "amount_total", "write_date"]).should("deep.equal", before);
      });
    });
  });

  it("TC-SF01-E3 refuses changing an online payment of a locked day", () => {
    refAs(ACCOUNTANT, "sol_demo.demo_account_move_payos_locked").then((invoice) =>
      onlinePayments(invoice).then(([payment]) => {
        expect(payment, "online payment of the locked day").to.exist;
        const record = { model: "account.payment", id: payment.id };
        cy.signInAs("accountant");
        cy.openRecord(record);
        cy.expectRefusal({
          action: () => cy.get(".o_statusbar_buttons button[name=action_draft]:visible").click(),
          message: "An online payment of a locked day cannot be changed.",
          read: () => cy.readRecord(record, ["state", "amount", "write_date"]),
        });
      }),
    );
  });

  it("TC-SF01-E4 records one payment for a repeated PayOS notification", () => {
    balanceOrder().then((order) => {
      startRequestPayos(order).then((link) => {
        const data = transfer(link);
        notifyPayos(data);
        notifyPayos(data);
      });
      requestInvoices(order.request).then((invoices) => {
        expect(invoices).to.have.length(1);
        expect(invoices[0].amount_residual).to.equal(0);
        onlinePayments(invoices[0]).its("length").should("eq", 1);
      });
    });
  });
});
