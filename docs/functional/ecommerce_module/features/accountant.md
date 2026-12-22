# Features of: Accountant

The accountant is the laboratory's financial user. The accountant issues and tracks invoices, confirms every payment, and reports on revenue and cash flow. The accountant does not set prices, quotations or approvals.

## I. User Stories

### Invoices

- **US-A01** As an accountant, I want to see every invoice, filtered by customer, status and date, so that I know what has been billed.
- **US-A02** As an accountant, I want to create the final invoice for an order, so that the customer is billed for the work done beyond the advance.
- **US-A03** As an accountant, I want the invoice of each verified payment to be posted automatically, so that invoices are posted when the money is collected and I do not create them by hand.
- **US-A04** As an accountant, I want to send an invoice by email and download it as PDF, so that I can give the customer a document in the format they need.
- **US-A05** As an accountant, I want tax to be calculated according to the applicable rules, so that invoices comply with local regulations.

### Payments

- **US-A06** As an accountant, I want online payments to be recorded and matched to the invoice automatically, so that I do not enter them again.
- **US-A07** As an accountant, I want to record cash and bank-transfer payments against an invoice, so that the invoice shows the correct status.
- **US-A08** As an accountant, I want to confirm or reject the payments that sales recorded from customers, so that only verified money counts as paid. The payments list has a **To Confirm** filter for payments still waiting for that check.
- **US-A09** As an accountant, I want partial payments to be supported, so that a customer can pay an invoice in instalments.
- **US-A10** As an accountant, I want a payment receipt to be issued for every payment, so that the customer has proof of payment.
- **US-A11** As an accountant, I want to see the payment status of every order (not paid, partially paid, paid), so that I can follow up on what is owed.
- **US-A12** As an accountant, I want the system to remind customers of overdue payments, so that I do not chase them one by one.
- **US-A13** As an accountant, I want to reconcile each day's PayOS transactions with the payments in the system and lock the day once it matches, so that no online payment is missing or changed afterwards.

### Reports and KPIs

- **US-A14** As an accountant, I want revenue, outstanding amounts and cash-flow reports for a period, so that I can manage the laboratory's finances.
- **US-A15** As an accountant, I want to export reports to a spreadsheet, so that I can use them in the laboratory's accounting records.
- **US-A16** As an accountant, I want to see how long payments take after an invoice is sent, so that I can measure collection performance.
- **US-A17** As an accountant, I want one screen with the work waiting for me, the month's money and what customers owe, so that I see where to act without opening each list.

## II. Feature Details

### 1. Invoices (US-A01 to US-A05)

| Invoice                                 | Created by                                                   | Purpose                                                                                  |
| --------------------------------------- | ------------------------------------------------------------ | ---------------------------------------------------------------------------------------- |
| Advance invoice                         | System, when a payment against the advance payment request is verified | Record the money collected towards the advance; the request itself is not an invoice |
| Final invoice | System, when a payment against the balance request is verified. For a customer on credit, the accountant or Sales with the Create invoices permission drafts it and the accountant posts it. | Bill each verified balance payment while the samples are collected and tested, which the issued report waits for, or bill the customer on credit once testing is completed. |
| Adjustment invoice (hóa đơn điều chỉnh) | Accountant, from a posted invoice                            | Correct a posted invoice with only the difference, raising or lowering the amount        |

- Advance and balance invoices are posted automatically when each payment is verified; a payment request is never an invoice ([Payment requests](../../../specs/payment-requests.md)).
- **Posting task.** A draft advance or final invoice drafted by someone who cannot post it, such as a salesperson, puts a posting task in the queue of the Accountant role ([SH-10](../../shared.md#sh-10-tasks-and-to-do-list)); the administrator chooses the role on the task type. The task opens the invoice. It is done when the invoice is posted, and cancelled when the invoice is cancelled or deleted. It is due 24 elapsed hours after the invoice is drafted; the administrator changes this default on the task type.
- **Final invoice task.** Completing the testing of an order on credit puts a Final invoice task in the queue of the Accountant role; the administrator chooses the role on the task type. The task opens the order. It is done when the order's final invoice is drafted, whose posting task follows, and cancelled when testing resumes or the order is cancelled. It is due 48 elapsed hours after testing is completed.
- The closing invoice deducts all advance invoices and earlier balance installments to avoid billing those amounts twice.
- Invoices are sent by email with the PDF attached, and can be downloaded at any time. Customers see their posted invoices on the portal.
- Tax follows the tax of each quotation line: the parameter's or package's tax, or the one sales set on the quotation. Prices in the catalog exclude VAT; the invoice shows net, tax and total separately.
- A posted invoice cannot be edited. The accountant corrects it with an adjustment invoice that holds only the difference, as positive or negative lines, in the currency of the invoice it corrects. It is posted, emailed and shown on the portal like any other invoice, and the amount owed on the corrected invoice includes its adjustments.

Acceptance criteria:

- Sending a quotation with an advance request posts no invoice; verifying each payment against it posts one advance invoice for that amount.
- A draft invoice a salesperson creates is a task in the accountants' queue; posting the invoice marks the task done.
- An order on credit whose testing is completed is a task in the accountants' queue until its final invoice is drafted.
- The balance invoices together total the order total minus the advance invoices. When the balance is paid in installments, the closing invoice covers only the last installment.
- An adjustment invoice of −500,000 VND on a 5,000,000 VND invoice leaves 4,500,000 VND owed, and the original invoice is unchanged.
- A posted invoice cannot be edited; only an adjustment invoice changes what is owed.
- An invoice shows net, tax and total, and can be downloaded as PDF.

### 2. Payments (US-A06 to US-A13)

```mermaid
stateDiagram-v2
    [*] --> pending: sales records a cash or transfer payment
    pending --> confirmed: accountant confirms
    pending --> rejected: accountant rejects with a reason
    [*] --> confirmed: online payment confirmed by the gateway
    [*] --> confirmed: accountant records a payment directly
```

| Source                                            | How it is recorded                                                                                                                                                                                                                                        |
| ------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Online payment                                    | The gateway confirms the payment with a signed notification; the system records it against its payment request and posts its invoice. Returning to the website without that confirmation does not count as payment. A repeated notification does not create a second payment. A transfer that came after the payment deadline or for an earlier request waits instead for the accountant's confirmation, as a Payment confirmation task. |
| Cash or bank transfer, recorded by the accountant | The accountant selects the payment request, or the final invoice of a customer on credit, the amount, date and method.                                                                                                                                                                                              |
| Cash or bank transfer, recorded by sales          | Sales creates a pending record; it counts only after the accountant confirms it. A Payment confirmation task waits in the accountants' queue until they confirm or reject it, which marks it done; a bank transfer the customer reports on the portal gets the same task. |
| Bank transfer by QR code                          | Each invoice, on its PDF and in the portal, shows a VietQR code for the laboratory's bank account with the amount and invoice number, from Odoo's Vietnamese localisation. The customer pays by bank transfer; the accountant confirms the payment once it reaches the account. |

Rules:

- **Incoming only.** A payment is money received from a customer, against one payment request or the final invoice of a customer on credit. A payment for neither cannot be confirmed. Choosing the request or invoice fills in the customer and the amount still owed; the method picks the cash or bank journal.
- **Rejection.** The accountant rejects a pending payment from a dialog that identifies the payment, explains that the amount owed stays the same and asks for the reason. A reported payment can be rejected before its receipt time is verified. The payment shows the reason once rejected. Rejecting it, while the order still has money to collect that no other pending payment covers, gives the order's salesperson a Payment follow-up task with the reason, due 24 elapsed hours later, to follow up with the customer, or leaves the task in the queue of the Sales role when the order has no salesperson; a payment rejected because another one already paid the order gives none. The task is done once a new payment of the order is recorded, and cancelled when the order is cancelled.
- **Reference.** A pending payment shows its reference as Reference, beside the payment method, and in the Payments list. For a bank transfer it is the reference sales entered; for cash it is the quotation code.
- **Partial payments.** A payment can be less than the amount due; the invoice is then partially paid and the remaining amount stays open. A payment cannot exceed the remaining amount.
- **Payment status.** Every order shows not paid, partially paid or paid, calculated from its confirmed payments against the order total.
- **Receipts.** A receipt is issued for each confirmed payment and is available to the customer.
- **Pending amounts.** The accountant sees the pending amount per order so that a payment recorded by sales is not entered a second time.
- **Overdue reminders.** When a posted invoice, such as the final invoice of a customer on credit, passes its due date unpaid, the customer is reminded by their chosen notification channel at a fixed interval until it is paid; the accountant sees the list of overdue invoices.
- **Credit customers.** For a customer allowed to order on credit, an order proceeds without a payment request and its test request is On credit; the final invoice, posted after testing, follows the normal due-date and reminder rules.

Acceptance criteria:

- A payment recorded by sales does not change the payment status until the accountant confirms it.
- A rejected payment leaves the payment request or invoice as it was and gives the salesperson a Payment follow-up task with the reason, unless nothing is left to collect.
- A repeated gateway notification for the same payment is ignored.
- A payment larger than the remaining amount is refused.

#### Reconciliation (US-A13)

The accountant reconciles each day's PayOS transactions with the payments in the system.

| Rule        | Description                                                                                                                                                                                                                                        |
| ----------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Overview    | The list of days shows, for each day, its completed transfers, transfer and payment totals, difference, the number of transfers needing attention and whether it needs attention, is ready to lock or is locked. For a chosen day, the accountant sees the same totals. |
| Day view    | Every PayOS transaction of the day is listed with its time, customer, bank reference, transfer amount, payment and payment amount, and one state: matched, missing payment, awaiting confirmation, difference, difference accepted or not completed. |
| Attention   | The day says what stops it from being locked: transfers with no payment, payments awaiting confirmation and differences not accepted. Each state opens the list of its transfers.                                                                  |
| Missing     | The accountant creates the missing payments in one step. A transfer to the order's current payment request is posted at once; a late transfer or one for an earlier request waits for the accountant's confirmation, as a Payment confirmation task.                               |
| Differences | A rejected payment, an overpayment or a payment whose amount differs from its transfer is a difference. The accountant accepts the open differences of a day with a reason; each transfer keeps who accepted it, when and why.                      |
| Lock        | Once nothing stops it, the accountant locks the day, and its online payments can no longer be changed. A locked day is not reopened. The day's PayOS total can be printed.                                                                         |

Acceptance criteria:

- A PayOS transaction paid with no payment in the system is flagged as a mismatch.
- Creating the payment from a flagged transaction confirms it against the right invoice and clears the flag.
- An online payment of a locked day cannot be changed.
- A day with a missing payment, a payment awaiting confirmation or a difference not accepted cannot be locked.
- An accepted difference shows who accepted it, when and why.
- A locked day prints its PayOS total.

### 3. Reports and KPIs (US-A14 to US-A16)

| Report                 | Content                                                                 |
| ---------------------- | ----------------------------------------------------------------------- |
| Revenue                | Invoiced and collected amounts per period, customer and main parameter group. A group's revenue is the revenue of its parameters; a package line's amount is spread over its parameters in proportion to their own prices times quantities. |
| Outstanding            | Unpaid and overdue invoices, with age of the debt                       |
| Cash flow              | Money received per period, per payment method                           |
| Collection performance | Time from invoice sent to payment, share of invoices paid on time       |

- Reports can be filtered by period and customer and exported to a spreadsheet.
- Reports use confirmed payments only; pending records are shown separately, in the Pending payments report.
- Revenue excludes VAT and counts on the invoice date. A credit note and the advance deducted on a final invoice count as negative revenue. The collected amount is the share of the invoiced amount that confirmed payments have settled.
- A package line is spread by rounding the running total of its parameters' shares, so its parts add up to the line to the dong.
- The age of a debt counts the days since the due date: not due, 1 to 30, 31 to 60, 61 to 90 or over 90 days.
- An invoice is sent when it is emailed; an advance invoice is posted and sent when its payment is verified. It is paid on the date of its last confirmed payment: on time when that date is on or before its due date, late when it is after, or when the invoice is still open after its due date.
- The reports are under the Reporting menu of the Accounting app for those holding the read permission of the report, and in the Finance group of the Reports app for those who also hold a laboratory or sales permission. Each has a list, a pivot table that downloads as a spreadsheet with the rows and totals it shows, and a graph: outstanding amounts by age of the debt, days to pay by month the invoice was sent, and pending payments by who recorded them and payment method.
- Revenue, cash flow and collection performance open on their [trends](../../shared.md#sh-15-report-trends): revenue shows invoiced and collected amounts by invoice month, cash flow the payments and the money received by payment month, and collection performance the days to pay and the share paid on time by the month the invoice was sent. More invoiced, collected and received money, more payments on time and fewer days to pay are better. Outstanding and pending payments open on their lists of what is open now.
- Odoo's invoice analysis is in the Finance group of the Reports app for users with billing access who also hold a laboratory or sales permission; Odoo's Invoicing app is hidden.

### 4. Accounting overview (US-A17)

The Accounting app opens on the accounting overview. Every figure counts what the person may open and opens the list or report holding exactly what it counts.

| Part                    | Content                                                                                                                                                                                                  |
| ----------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| To do                   | Payments to confirm with their amount, draft invoices to post with their total, open reconciliation days to reconcile, and overdue invoices, posted and past their due date, with the amount left to pay |
| This month              | The invoiced and collected amounts of the invoices dated this month, as the revenue report counts them, and the money received this month, as the cash flow report counts it                             |
| Owed by age of the debt | What customers owe in total and by age of the debt, as the outstanding report ages it, as a bar of one segment per age                                                                                   |
| Latest payments         | The eight payments recorded last, pending ones included, with date, customer, payment method, amount and status; a row opens its payment                                                                 |

- Amounts are in the company's currency, and the month and the due dates follow the day in Vietnam.
- The app shows the overview, invoices, payments and reconciliation to accountants, and its Reporting menu to whoever reads a finance report. A part of the overview is left out for a person who may not open what it counts.

Acceptance criteria:

- A payment sales recorded adds one to Payments to confirm with its amount, and counts in no amount of This month until the accountant confirms it.
- A posted invoice past its due date with an amount left to pay counts in Overdue invoices and under its age of the debt.
- A figure opens the list or report of the records it counts.
- A person without accounting access who opens the overview by its address sees none of its figures.

## IV. Related documents

- [E-commerce module overview](../overview.md)
- [Sales features](sales.md)
- [Customer features](customer.md)
