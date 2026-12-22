# Features of: Sales

Sales is the laboratory's salesperson. Sales turns customer orders into quotations, collects the advance payment and confirms the order so the laboratory can collect samples, and starts the delivery of each issued report. Sales owns the relationship with the customer: profiles, contacts and follow-up.

## I. User Stories

### Orders and customers

- **US-S01** As a salesperson, I want to see the orders customers have submitted and claim one, so that every order has a single owner and nothing waits unnoticed.
- **US-S02** As a salesperson, I want to create an order on behalf of a customer who contacted me by phone or in person, so that every sale goes through the same flow.
- **US-S03** As a salesperson, I want to view and manage customer profiles and their contact people, so that I know who to reach for each order.
- **US-S04** As a salesperson, I want to invite a customer to the portal and review accounts flagged as possible duplicates, so that each customer has exactly one profile.
- **US-S24** As a salesperson, I want a task when a customer's mandatory email bounces, and to correct the address, so that the customer still gets the notice.

### Quotation

- **US-S05** As a salesperson, I want to prepare a quotation from an order, checking the selected parameters, adding or removing them and grouping them into the samples the customer will send, so that the quotation matches what the customer needs and the laboratory knows which samples to expect.
- **US-S06** As a salesperson, I want to adjust prices with a discount before sending, so that I can offer the customer an agreed price.
- **US-S07** As a salesperson, I want to send the quotation together with the advance payment request, so that the customer can accept by paying.
- **US-S08** As a salesperson, I want to revise a quotation that has been sent, so that I can correct it without losing the earlier version.
- **US-S09** As a salesperson, I want to save a returning customer's order as a template and create their next orders from it, so that repeat orders are faster.
- **US-S10** As a salesperson, I want to see whether the customer has paid, declined or let the quotation expire, so that I know when to follow up.
- **US-S21** As a salesperson, I want to see the estimated date results can be returned while preparing a quotation, so that I can tell the customer when to expect them.
- **US-S22** As a salesperson, I want to check whether the laboratory can meet an earlier date the customer asks for, so that I only promise a priority order the laboratory can deliver.
- **US-S27** As a salesperson, I want to check and complete what the report and the invoice will print and what the customer asks of the testing before I send a quotation, so that the laboratory and the accountant work from details the customer agreed to.
- **US-S26** As a salesperson, I want to see whether the laboratory can perform an order and finish it by the date, and what to do when it cannot, so that I only close orders the laboratory can deliver.

### Payment collection

- **US-S11** As a salesperson, I want to record a cash or bank-transfer payment received from a customer, so that the accountant can confirm it without asking the customer again.
- **US-S25** As a salesperson, I want to create an invoice from a confirmed order, so that the customer is billed without waiting for the accountant to prepare it.

### Confirmation

- **US-S12** As a salesperson, I want to confirm an order once the customer has accepted, so that it becomes a sale order the laboratory can work on.
- **US-S15** As a salesperson, I want to start sample collection once the order is confirmed and free of any collection payment hold, so that the laboratory collects the samples the customer agreed to and paid for.

### Cancellation

- **US-S16** As a salesperson, I want to review the cancellation requests of my customers and accept or decline them with a reply, so that cancellations are handled consistently.
- **US-S17** As a salesperson, I want to cancel an order myself before its samples are collected, and through a change request afterwards, so that I can handle cancellations the customer asks for by other channels.

### Follow-up and analytics

- **US-S18** As a salesperson, I want to track the progress of my orders through testing and result release, so that I can answer customers' questions.
- **US-S19** As a salesperson, I want to see my pipeline and my performance, so that I can plan my work and see my results.

### Report delivery

- **US-S28** As a salesperson, I want to be told when a report of my order is issued and start its delivery by e-mail, in person or by post to the recipient the customer wants, and to see how long each issued report has waited, so that every customer gets their report and none waits unnoticed.

### Support

- **US-S20** As a salesperson, I want to take and answer customers' support requests, so that every customer question gets a reply.
- **US-S23** As a salesperson, I want to take and answer customers' support requests on my phone, so that a customer gets a reply when I am away from my desk.

## II. Feature Details

### 1. Orders and customers (US-S01 to US-S04, US-S24)

- **Queue.** Submitted customer orders appear in an unclaimed queue, oldest first. A salesperson claims one; from then on only that salesperson and the Head of Sales edit it and act on it.
- **Reading other salespeople's orders.** The administrator chooses per role whether its salespeople read every order (**Read orders**) or only their own and the unclaimed queue (**Read own orders**). A salesperson who reads every order opens another salesperson's order read-only: its fields cannot be changed and its actions are hidden. Editing follows **Edit own orders** for a salesperson and **Edit orders** for whoever edits every order.
- **Quotation task.** Submitting an order puts a quotation task in the queue of the Sales role ([SH-10](../../shared.md#sh-10-tasks-and-to-do-list)); the administrator chooses the role on the task type. Claiming the order, or claiming its task, gives both to that salesperson: the task moves to their to-do list and opens the order. When the order's salesperson changes, its open task moves to the new salesperson. The task is done when the order's first quotation is sent, and cancelled when the order is cancelled. It is due 24 elapsed hours after the order is submitted; the administrator changes this default on the task type.
- **Quotation follow-up task.** Sending a quotation puts a follow-up task on the to-do list of the order's salesperson, due at the quotation's payment deadline and moved with the order when its salesperson changes. It is done when the customer accepts or declines the quotation and when Sales revises it; sending the revision starts a new one. When the quotation expires the task stays open and overdue until Sales extends the deadline, revises the quotation or cancels the order. A later payment deadline moves its due date. It is cancelled when the order is cancelled.
- **Answer tasks.** The customer's answer gives the order's salesperson the next step on their to-do list, due 24 elapsed hours later: accepting the quotation gives an Order confirmation task, done when Sales confirms the order, and declining it gives a Quotation revision task, done when Sales sends the revision. Sales revising a quotation on their own, also an accepted one that can no longer be confirmed as it stands, gives them the Quotation revision task too and cancels the order's Order confirmation task. Confirming an order Sales sent without an advance accepts its quotation and creates no confirmation task. When the accountant verifies the whole advance of an order that has no open task, the salesperson gets the task its state calls for: a Quotation revision task for a draft, otherwise an Order confirmation task. Both are cancelled when the order is cancelled.
- **Collection start task.** Confirming an order whose samples are still expected gives its salesperson a Sample collection start task, due 24 elapsed hours later, to agree the collection with the customer. It is done when Sales starts the sample collection or when the samples reach the laboratory, such as when the customer brings them, and cancelled when the order is cancelled. A failed collection gives the salesperson a new one.
- **Order on behalf of a customer.** Sales selects the customer, adds parameters and service packages in the same catalog the customer uses and saves it as an order owned by the salesperson. From here the flow is the same as a portal order, except that the customer never accepts the quotation: Sales shows it or prints it with **Print quotation**, and confirms the order once the advance is verified, or at once when it was sent without an advance. A customer who brings samples to the laboratory orders this way too and pays the advance at the counter, online by QR or in cash that Sales records; the samples wait at reception until the advance is verified, or On credit for a customer allowed to order on credit.
- **Order form.** The breadcrumb names the order; at the top of the form, each status has its label: **Customer sees** (the progress shown on the portal) and **Quotation** (unpaid, paid, accepted without an advance, declined or expired). A priority order is marked **Priority** among the statuses, and a priority request shows its card under them, with the answer, the earliest date the laboratory can meet and what Sales does next; a standard order has no mark. Under the requested and expected return dates, **Feasibility** shows the laboratory's **Standard schedule** answer and, for a priority request, its **Priority date** answer with the earliest date it can meet; while the priority request card answers, **Standard schedule** shows Can Be Performed instead of In Time's no when priority meets the date. A quotation waiting for the Head of Sales's threshold approval names that role. The **Order Lines** tab holds the ordered parameters and packages, added with **Add a parameter or package**, and the whole-quotation discount line. The lines show no discount column; whoever edits the order uses, until the quotation is sent, the **Discount** button, which puts a percentage on every parameter and package or on the whole quotation as one discount line. Under the totals, **Total Advantage** adds up these discounts excluding VAT, as the lines show them. The down payments Odoo adds to the order when an advance invoice is created are listed on the **Payment** tab, each with its invoice and untaxed amount, next to the quotation or order date, the advance method, payment status and pending amount.
- **Customer profile.** Name, tax code or citizen ID, addresses, the contact people of a business, and the customer's order history. The Head of Sales sets whether a customer is allowed to order on credit (see below). The customer itself is kept by the [Laboratory module](../../laboratory_module/overview.md#test-requests-and-samples); E-commerce keeps the customer's sales terms.
- **Customer bank accounts.** Maintain optional bank accounts on the customer's Odoo contact, allowing several accounts under the [customer rules](../../laboratory_module/overview.md#test-requests-and-samples). A customer can be saved without bank details. Each document selects and preserves any printed customer bank details under the same customer rules.
- **Portal invitation and duplicates.** Sales can invite a customer to the portal. A self-registered account that matches an existing profile on tax code or citizen ID is flagged and waits as a Duplicate customer review task in the queue of the Sales role, due 24 elapsed hours later; sales reviews it and either clears the flag or merges it into the profile it matched, which marks the task done. Merging moves every order, document and person of the flagged account to that profile and deletes the flagged one; its login stays, as a contact of the remaining profile.
- **Undelivered notices.** A permanent bounce of a mandatory email ([SH-11](../../shared.md#sh-11-schedules-and-reminders)) creates a task to contact the customer about the undelivered notice. It goes to the salesperson of the order the notice is about, or otherwise to the Sales queue, and is done when the customer sees the notice or the salesperson records how they reached the customer. Sales corrects the bounced address; the new address receives a confirmation link, and emails to it resume only once the customer opens the link.
- **Duplicate warnings.** When staff create or edit a customer profile, warn when its name, telephone or mobile number, tax code or citizen ID matches another customer. A warning lets staff save and never merges profiles automatically. The registration flag and sales review above still apply to matching identity information.

Acceptance criteria:

- A claimed order cannot be claimed by another salesperson.
- A submitted order is a task in the queue of every salesperson until one claims it.
- Claiming the task claims the order, and claiming the order assigns its task, to the same salesperson.
- Sending the quotation marks the task done; cancelling the order cancels it.
- An accepted quotation gives the salesperson an Order confirmation task, a declined one a Quotation revision task, and a confirmed order that expects samples a Sample collection start task; the order stays on the salesperson's open tasks until its sample collection starts.
- Revising a quotation gives the salesperson a Quotation revision task, and an expired quotation keeps its follow-up task open.
- A salesperson with Read own orders sees only the orders they own and the unclaimed queue; the Head of Sales sees all.
- A salesperson with Read orders opens another salesperson's order read-only, and cannot change it, send its quotation, cancel it or change its samples.
- After the quotation with an advance is sent, the Order Lines tab shows no down payment line, and the Payment tab lists the advance payment request with its amount and the verified payments; it lists no invoice until a payment is verified.
- A quotation waiting for threshold approval shows that the Head of Sales must approve it.
- An order Sales creates has no **Customer sees** status until its first quotation is sent.
- A permanent bounce of a mandatory email gives the order's salesperson, or the Sales queue when the notice is about no order, a task to contact the customer.
- Correcting a bounced address sends a confirmation link to it; no email goes to it before the customer opens the link.
- A flagged self-registered account is a task in the Sales queue until Sales clears the flag or merges it.
- Merging two profiles keeps every order and document on the remaining profile.
- Creating or editing a customer with another customer's name or telephone or mobile number shows a warning without blocking the save or merging the profiles.
- A customer's unchanged details do not match the customer itself in duplicate warnings.
- A customer can be saved with no bank account or several accounts; changing them never changes bank details printed on an issued document.
- A document that prints customer bank details omits them when there is no account and preselects the sole account when there is one. With several accounts, its preparer must select one before issue.
- A document issued with the selected account keeps those printed details when the customer's accounts change. A document that does not print bank details requires neither an account selection nor a snapshot.

### 2. Quotation (US-S05 to US-S10, US-S21, US-S22, US-S27)

```mermaid
stateDiagram-v2
    [*] --> draft: order claimed or created
    draft --> sent: send with advance payment request, after threshold approval when required
    sent --> accepted: verified payments reach the advance
    sent --> declined: customer declines
    sent --> expired: payment deadline passes
    sent --> revised: sales creates a revision
    revised --> sent: send the revision
    accepted --> [*]: sales confirms the order
```

| Rule             | Description                                                                                                                                                                                       |
| ---------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Parameters       | A quotation needs at least one parameter or service package. Sales may add or remove parameters and packages; the customer sees the change on the quotation. On the **Order Lines** tab, selecting a package lists its included parameters as indented child rows under it so Sales can check or change each parameter's way of testing; a package is added or removed whole. |
| Samples | Each line selects its sample type and order quantity (**Order Quantity**). Only the sample types the line can be ordered on are offered, and when only one applies it is filled in: for a parameter the types it has a way of testing for, for a package the types on which its regulation limits every one of its parameters. The sample type may be chosen first; the line then offers only the parameters and packages that can be ordered on it. A sample created for package lines takes their regulation when every package tested on it follows the same one and it can be chosen today; when they follow different regulations, or none can be chosen, the sample has none and Sales chooses the regulation it is compared with before sending. Sales can change it like any sample's. The order quantity is the number of samples the line is tested on. Expected sample quantity (**Sample Quantity**) and sample volume (**Sample Volume**) are calculated read-only on each line from the methods' sampling requirements, as soon as its parameter and sample type are chosen, and shown to Sales and the customer; Sales cannot edit samples, expected sample quantities or sample volumes. Opening the Send quotation dialog gives the order as many samples of each sample type as the largest quantity ordered on it, each created and named after the type, in each reader's language, until Sales names it; a line ordered in a quantity of k is tested on the first k samples of its sample type, and samples no line needs any more are removed. A line without a sample type cannot be sent. The physical state is left empty until handover and is entered when the sample is received. Collection staff record the actual handover and obtain customer confirmation, and Sales can inspect the collected samples read-only in the **Samples** tab once logged; testing stays within the agreed scope. |
| Prices | Use the catalog prices per parameter or package in force on the quotation date, in VND. The quotation date is the day the first revision is prepared in the send dialog and sent, so a cart submitted earlier takes that day's prices; a price Sales set by hand is kept. Discounts are percentages only: on a line, or a whole-quotation discount line calculated from a percentage. When the quotation date gives the lines other prices, the whole-quotation discount line is calculated again from its percentage on those prices. Fixed-amount discounts and separate customer price lists are not offered. |
| Quotation approval | If the quotation discount or total exceeds a threshold set by the Head of Sales, their approval is required before Send. The Head of Sales sets both under **Approval thresholds** in the Sales app; 0 sets no threshold. The discount is the larger of a line's discount and the share every discount takes off the catalog prices before VAT; the total includes VAT. Sales requests approval, which creates a Quotation approval task in the queue of the signing level's role (due 24 hours later, done when its level signs or declines, cancelled when the approval is withdrawn, the quotation is sent without it or the order cancelled) and notifies that role's holders; each next level of the chain gets its own task and notice, and the Head of Sales signs the quotation through the approval chain of orders ([SH-04](../../shared.md#sh-04-signatures-and-digital-signing)). The approval covers the discount and total it was given for; a larger one needs approval again. The Head of Sales may decline it with a reason; Sales adjusts it and requests approval again. Below the thresholds Sales may send it alone. A quotation the Head of Sales prepares, as its salesperson, needs no approval above the thresholds either: they are the highest sales role. This is the only approval of an order; a confirmed order needs none. |
| Selected ways | Sales chooses each line's sample type and may choose or change each parameter's way before acceptance; the customer does not choose either. Otherwise fill the unique default for the parameter and sample type. Offer only viable ways under the [catalog rules](../../laboratory_module/features/admin.md#1-catalog-us-ad01-to-us-ad08-us-ad26-to-us-ad28-us-ad41-us-ad44-us-ad45). If the default is unavailable, show its reason and alternatives for explicit selection; with none, that pair cannot be ordered. After acceptance, a method changes only through a revised quotation and customer agreement; outsourcing to a subcontracted way with the same method is internal. The quotation shows each way by its method, never its performing party. |
| Tax              | The order has one tax, which every line takes at the rate in force on the quotation date. It starts as the tax of the parameters and packages that make up most of the order's value before tax. Sales can change it until the quotation is sent, such as 0% for a foreign customer. The lines do not show a tax of their own. The system adds the tax. |
| Advance payment  | When sending, sales chooses the amount (full by default, percentage, fixed); the way the customer pays is asked only when money is recorded, never at sending. The system creates the advance payment request and sends it with the quotation; no invoice is posted until money is verified ([Payment requests](../../../specs/payment-requests.md)). The request and the notice to the customer are written in the customer's language. |
| Balance due      | When sending, sales also chooses when the rest is due: **at sample collection** or **before the report** (the default). The customer may pay it in several payments. Neither choice holds back sample collection or testing. At collection, the collection task tells sample delivery staff the amount still due; the customer pays online from the link sent with the balance request, or Sales records the cash. Whatever the choice, the issued report reaches the customer only once the order is paid in full. The portal quotation shows the choice. |
| Manager shortcut | Only the Head of Sales can send without an advance payment, and only to a customer allowed to order on credit; anyone else who chooses no advance is told to choose how it is paid. Sending without an advance to any other customer is refused; the Head of Sales first marks the customer as allowed to order on credit. |
| Send quotation | Send quotation opens a dialog with what the customer pays: the contact it goes to and their e-mail, the lines with their prices and discounts, the totals, the advance and the balance due, and the payment deadline. Sales can preview the quotation PDF before sending: it opens read-only in ONLYOFFICE's viewer in a new tab, or in the browser's own viewer on an installation without ONLYOFFICE, and is not downloaded. The PDF numbers the lines in a ruled table and, under the totals, prints the laboratory's bank accounts. On an installation with ONLYOFFICE the PDF prints from the laboratory's own [quotation template](../../../specs/document-templates.md#quotation), in the contact's language. The order's dates and sample collection stay on the order. |
| Request details | The order's **Request Details** tab holds what Sales completes and confirms before sending a quotation; the quotation cannot be sent while a required one is missing. **On the report**: the party the test report names, with its address, tax ID, contact, phone and e-mail. **On the invoice**: the party invoiced, with the same details. Both start from the order's customer and are changed apart, so a report can name one party and the invoice another. Changing the order's customer or contact gives the new customer's details to a party that still holds the former customer's, and keeps a party Sales changed. **Customer request**: the requested date, the testing speed (standard or priority, from the priority decision) with a note, the testing fields of the ordered parameters, the purpose of the testing, the regulation each sample is compared with, whether untested sample material is to be returned with a note, whether each sample type is retained and for how long, the report language, how and to which address the report is delivered, the number of printed copies and what else the customer asks the laboratory to mind. The testing fields, the regulation and the retention are shown from the catalog and the lines and are not edited here. **Samples**: each sample with the parameters and packages tested on it, and its name and amount as the customer states them, in Vietnamese and in English for a report printed in English. Confirming the order copies the details onto the test request and the invoice party onto its invoices. |
| Sample pickup | Sales sets on the order the day agreed with the customer for the samples to be picked up. Sending the quotation needs that day, where the samples are collected and, for a pickup at the customer's address, the address; the collection time starts as any time. **Send quotation** names what the order lacks, such as the pickup day or a line's sample type, before its dialog opens. The return date counts from the day until the quotation is sent. Sales can change the day, where the samples are collected, the time and the note until sample collection starts, and the order's history keeps each change; after that the collection's appointment changes instead. A day the expected return date can no longer be met from is warned, and the return date stays until it is changed with the customer. The order and the portal quotation show the day, and Start sample collection proposes an appointment at 08:00 on it. |
| Payment deadline | Default 3 days from sending, configurable by the administrator; a revision's default counts again from the day it is sent, not from the deadline of the quotation it replaces. Sales can set another date. For a priority order the advance is due before its turnaround must start: by the end of the committed date less the turnaround in working days, never later than the default. If that day has already passed, the quotation cannot be sent; Sales agrees a later date with the customer. An expired quotation is flagged, not cancelled, and its follow-up task stays open and overdue. Sales can extend its deadline to make it available again; the order chatter records the new deadline and the customer is notified. |
| Revisions        | A revision copies the quotation into a new draft linked to the one it replaces. The old version becomes read-only and the customer sees the revision list. A sent quotation offers **Revise quotation** and no **Send quotation**; once revised, the order's Quotation status reads **Being revised** until Sales sends the revision with **Send quotation**. |
| Package snapshot | Each quotation version keeps each package's price and its parameters and ways as of that version. Later catalog changes do not alter sent quotations or accepted orders. |
| Templates        | A returning customer's order can be saved as a template (named set of parameters and packages) to create their next orders faster. A template has no price of its own; a new order takes current catalog prices. Templates are never sent or confirmed. |
| Return estimate  | Each way of testing has a [standard turnaround](../../laboratory_module/overview.md#testing-work-and-scheduling) in working days from sample receipt. The order shows its turnaround, the longest of its ways', which is usually one to a few working days. A quotation with a way without a standard turnaround cannot be sent; the administrator sets it. |
| Dates | An order keeps three dates: the customer's requested date, the expected return date, and each sample test's internal due date. The expected return date is the earliest date the laboratory can return results for samples picked up on the expected pickup day, or today before Sales sets one: the turnaround, or later when the laboratory's load leaves the order's tests to finish later ([Feasibility check](../../../specs/scheduling.md#feasibility-check)). It is worked out again when the lines, ways or pickup day change, until the quotation is sent. Sales cannot edit it: only an accepted priority request or a changed return date agreed with the customer moves it. Sales is warned when the expected pickup day is a day off in the company's working calendar; the collection then starts at the next working time. The laboratory aims to return results before the requested date, and the order warns Sales when the expected return date falls after it. The customer sees the requested and expected return dates on the portal and the quotation, never an internal due date. |
| Changed return date | When a test of the order becomes at risk of missing its internal due date, the order's salesperson is told on the order. When an expected return date is at risk, Sales informs the customer and proposes the earliest feasible replacement. Only Sales changes an expected return date, and only with customer agreement, recording old date, new date and confirmation. If the customer refuses, Sales handles a cancellation request for the unfulfillable part; never cancel automatically or change the agreed way. Internal-only due-date changes do not trigger customer notice. |
| Priority order | An order whose requested date is earlier than its standard return date is a priority request: the turnaround in working days from the day the expected return date counts from, the expected pickup day or, before Sales sets one, the advance's payment deadline or today. This holds whether the customer gave the date on the portal or Sales recorded it. It is worked out again when the lines, ways or pickup day change, until the quotation is sent, and the order tells Sales when that makes it a priority request or no longer one. While priority orders are switched off in the [priority settings](admin.md#4-priority-orders-us-ad39), a requested date earlier than the standard return date is not a priority request. Sales decides it on the quotation before sending. **Check schedule** simulates the whole order on in-house resources and outsourced turnaround, from the end of the expected pickup day, or from now once that has passed, without reserving anything, and answers in one sentence what happens next ([Priority requests](../../../specs/scheduling.md#priority-requests)). When the request fits the schedule, Sales accepts or declines it alone. When it moves other work or affects other customers, **Ask Head of Laboratory** sends it for review, and Sales accepts it only once the Head of Laboratory approves; a refusal comes with a note to Sales. When the date cannot be met, the order shows the earliest date the laboratory can meet: **Use earliest date** makes it the customer's requested date, for the customer to agree, or Sales asks the Head of Laboratory to approve returning the results on that date with the work it moves. Once approved, Sales accepts or declines it, and the requested date stays as the customer gave it. The quotation cannot be sent while the request is undecided. Sales always takes the final decision: accepting checks the schedule again and is refused, with the new answer, when the laboratory's work or the order changed the answer. The accepted date, the requested date or the approved earliest date, becomes the expected return date, and the order records whether it was accepted directly or after review, by whom and when. Changing the lines, ways, quantities, requested date or pickup day clears the answer and cancels a waiting review. An answer from an earlier day asks Sales to check the schedule again, unless the Head of Laboratory reviews it or approved it. Accepted priority makes the request's tests urgent. |
| Priority surcharge | Accepting priority adds a Priority surcharge line: the surcharge percentage of the priority settings applied to the ordered parameters and packages after their own discounts, excluding VAT. It takes the order's tax. A discount on the whole quotation comes off the ordered lines only and does not lower the surcharge, and the surcharge line takes no discount of its own. It follows those lines until the quotation is sent. A surcharge of 0% adds no line. Declining priority, or a requested date no longer earlier than the standard return date, removes it. |
| Acceptance       | There is no customer signature. Verified payments reaching the advance mean acceptance, and a partial advance does not; a payment received before the deadline and verified after it still counts; a quotation sent without an advance is accepted by the customer on the portal. Sales accepts a quotation only by confirming an order Sales created and sent without an advance. A declined quotation carries the customer's reason and notifies sales. |

Acceptance criteria:

- A quotation without parameters or packages cannot be sent.
- The order form's Request Details tab holds the request details; with the report party's name or address missing, the quotation cannot be sent and the error names what is missing.
- Changing the party on the report leaves the party on the invoice unchanged, and the other way round.
- The test request of a confirmed order carries the purpose, return request, delivery address, number of copies and customer note Sales confirmed, and its report names the report party.
- A quotation carries each parameter's sample type and selected or resolved default way, including a separate selection for every parameter of a package, and shows expected sampling needs before sending. A sent quotation keeps those needs; editing a sampling requirement afterwards does not change them.
- Changing catalog defaults, package prices or package membership does not rewrite a sent quotation or an accepted order; sample tests use the retained selections.
- Send is blocked above the Head of Sales's thresholds until they approve; below them Sales can send alone. The Head of Sales sends a quotation they prepared without approval.
- A declined approval shows **Declined**. Sales can adjust the quotation and request approval again.
- Sending a quotation without an advance to a customer not allowed to order on credit is refused, also for the Head of Sales.
- Before sending, Sales gives a percentage discount on a line, on every line or on the whole quotation as one discount line; no fixed-amount discount is offered, and after sending a discount changes only through a revision.
- The customer's quotation shows each line's discount and the whole-quotation discount line.
- A quotation prepared at 590,000 VND with a 5% whole-quotation discount and first sent on a day the catalog price is 620,000 VND is sent with a discount line of 31,000 VND.
- An unavailable default is explained and is never silently replaced.
- An accepted way cannot be edited directly; a different method needs a revised quotation and customer agreement.
- A quotation never names a subcontractor or shows that a test is outsourced.
- A proposed later return date does not overwrite the expected return date before the customer agrees.
- The customer sees the requested and committed dates and no internal due date.
- Sending a quotation with an advance request creates exactly one advance payment request, no invoice, and one notification to the customer.
- While a payment of the order awaits the accountant, sending a revision, declining the quotation and cancelling the order are refused.
- A revision asks only for the advance still needed after the verified money already on the order.
- A revised quotation cannot be sent or confirmed in its old version.
- Sales sees at a glance whether a sent quotation is unpaid, paid, accepted without an advance, declined, expired or being revised.
- Send quotation on an order without a pickup day names it and opens no dialog.
- Sales claims and saves an order whose pickup day is not agreed yet; only sending the quotation needs the day.
- Without a requested date, Sales can choose any pickup day from today; with one, none after it.
- Sending a revision proposes the default payment deadline from that day, not the deadline of the quotation it replaces.
- Adding a parameter with a longer standard turnaround to a quotation updates its turnaround and estimated return date.
- A quotation whose ways of testing lack a standard turnaround cannot be sent, and names the ways.
- A priority request that fits the schedule is accepted or declined by Sales without the Head of Laboratory, and the order records that it was accepted directly.
- A priority request that moves other work, or affects other customers, cannot be accepted before the Head of Laboratory approves it; once approved, Sales accepts or declines it, and the order records the review and who approved it.
- A priority request that cannot be met shows the earliest feasible date and cannot be accepted until the Head of Laboratory approves that date; once approved, accepting makes it the expected return date and leaves the requested date unchanged.
- A priority request checked on an earlier day asks Sales to check the schedule again, unless its review waits or was approved.
- Accepting a request whose answer changed since it was checked or approved is refused and shows the new answer.
- A quotation with an undecided priority request shows no Send quotation button, and sending it is refused until Sales accepts or declines the request. While the Head of Laboratory reviews the request, the priority card explains that the quotation waits for Sales's decision.
- Declining priority after the Head of Laboratory approved it removes the surcharge and moves no booking.
- Sales never sees the machines, testers, parameters or times a priority request moves, on the order or through the API.
- The tests of a priority order's test request are urgent when they are created.
- A requested date earlier than the standard return date makes the order a priority request; changing a way of testing or the pickup day so that it no longer is, tells Sales.
- Accepting priority with a 20% surcharge on lines worth 1,000,000 VND after discounts adds a Priority surcharge line of 200,000 VND; declining it adds none.

#### Order answers (US-S26)

While the order is a draft or its quotation is sent, the laboratory's [feasibility check](../../../specs/scheduling.md#answers-for-sales) answers two questions: **Can be performed** and **In time**. Each is yes, no or not yet assessable. The order shows them as one **Standard schedule** answer: In time once it is known, Can be performed until then.

| Rule | Description |
| --- | --- |
| Reason group | An answer that is not yes gives one reason group and what to do: no suitable equipment at present, a test cannot be performed yet, the subcontractor cannot take a test at present, the laboratory cannot finish before the promised date with the earliest date it can, the promised date has passed, the order is incomplete, or the laboratory's data is incomplete. |
| Date | A draft answers for the requested date, or for the expected return date when the customer gave none or its priority request was accepted; a sent quotation for its expected return date, which does not change when the answer does. |
| Not shown | No machine, no parameter that blocks the order, no tester and no time of day, on the order, in a refusal or through the API. The order lines keep naming an unavailable way and its alternatives. |
| Waiting for agreement | Once confirmed, the order shows how many of its tests a plan revision holds back until the customer agrees to a later date, and the day the last would finish. Sales reads no plan revision. |
| Displaced for priority work | Once confirmed, the order warns when the Head of Laboratory gave the booking of one of its tests to higher-priority work and the test can no longer finish by its expected return date: how many tests, and the earliest return date the laboratory can give, with **Change return date** beside it. The order's salesperson is told on the order. The warning clears once a later expected return date, or new capacity, brings the tests back in time. |
| Changed date | Once confirmed, the order shows In time again when its expected return date changes: no while one of its tests is at risk of missing it. It never refuses anything. |
| Accreditation | Tests outside the laboratory's accreditation scope, or covered only by a registration or designation that expired, do not change the answers; the order says how many print without the mark. |
| Timeline | The order's timeline shows days only: pickup or receipt, testing finished, the safety margin, the standard turnaround when it decides the date, the expected return date and whether it meets the requested date. |

Acceptance criteria:

- An order the laboratory can do by its date shows yes to both answers.
- An order with a way whose method has no machine in use with valid calibration shows no to Can be performed, with the reason that there is no suitable equipment at present.
- An order with a way no person of its department is authorized for shows no to Can be performed, with the reason that a test cannot be performed yet.
- An order whose tests cannot finish by the date shows no to In time, with the earliest date the laboratory can.
- An order without a pickup day, or with a line without a sample type or way, is not yet assessable and says what is missing.
- When the laboratory's load changes after the quotation is sent, In time changes and the expected return date does not.
- A confirmed order whose expected return date changed shows In time no while one of its tests is at risk, and yes otherwise.
- A confirmed order whose test lost its booking to priority work and cannot finish by the expected return date shows how many tests and the earliest return date, tells its salesperson, and stops warning once a later expected return date or new capacity brings the test back in time.
- Neither the answers nor a refusal names a machine, a parameter, a tester or a time of day, and Sales cannot read them through the API.

#### Order templates (US-S09)

Sales saves an accessible order as a named template from **Save as template**. Templates belong to that order's customer and retain its source order. **Sales → Order templates** lists the saved selections. The editor presents the template name, its read-only customer and source-order links, and the selection table on one sheet. The links sit side by side on a wide screen and stack on a narrow screen; they do not have separate field boxes.

| Rule | Description |
| --- | --- |
| Selections | Keep top-level parameters, whole packages and quantities. A quantity is a whole number of at least 1; an order with a fractional quantity cannot be saved as a template. The selections are listed as **Parameter or package** and added with **Add a parameter or package**, as on the order form. Generated package components, samples, prices, discounts and taxes are not saved. |
| Selection integrity | A template always retains at least one selection. Removing or moving its last selection is refused; replacing all selections in one saved edit is allowed. Newly entered selections must identify catalog parameters or packages. Later retirement does not prevent editing a saved template; availability is checked when it is reused. Invalid edits roll back without changing the template or its selections. |
| Authorization | Sales needs template permissions, read access to the source order and assignment of that order. Read access to the unclaimed queue does not grant template access. Head of Sales and administrators retain their existing source-order access. |
| Handover | Reassigning the source order transfers template access. Its customer and source references cannot be edited on the template. If the source changes customer, ordinary Sales cannot access the template. Nobody can reuse it while the customers differ. |
| Administrative recovery | Head of Sales and administrators with source-order read access and the relevant template permissions can find inconsistent templates with the Customer mismatch filter. They can inspect, archive or delete them, and save a replacement from the correct order. The form explains the mismatch. Deletion releases the source-order reference and preserves audit history. Archived records are found with the Archived filter. |
| Source lifecycle | A confirmed or completed order can be read to save, edit or reuse a template without changing the source. A source order cannot be deleted while any template refers to it. |
| Reuse | Create a fresh Sales draft: native state draft, order status claimed, owned by the acting salesperson. Current customer contact and fiscal-position rules apply. A selection that can be ordered on only one sample type gets it, as in the cart. Sales checks sample types, ways and expected sampling needs and follows the ordinary quotation workflow. |
| Current catalog | Use current catalog prices and current package composition. A template stores only package identity and quantity. No historical financial values, approvals, payments or laboratory documents are copied. |
| Unavailable selections | Skip archived or unavailable products, variants, parameters, prices or packages. An unavailable required component skips its whole package. The new order permanently lists skipped names and reasons. |
| Empty result | If every selection is unavailable, explain why and create no order. Unexpected errors roll back the complete creation. |
| Archive | Archived templates remain available to authorized readers with the Archived filter and cannot create orders. Archiving does not change source or generated orders. |

Acceptance criteria:

- Saving preserves parameter and package selections and their quantities; a fractional quantity is refused, never rounded.
- Reuse creates an unsent Sales draft at current prices and package contents, using the same pricing and taxes as ordinary Sales creation.
- Sales cannot access templates belonging to another salesperson or an unclaimed order through the queue.
- Skipped names and reasons remain visible after reopening the order; no valid selections means no new order.
- Template operations do not send quotations, issue invoices, confirm orders or start laboratory work.

### 3. Payment collection (US-S11, US-S25)

When a customer pays sales directly in cash or by bank transfer, sales records the amount, date and method on the order. The record is **pending**: it does not count as paid until the accountant confirms it (see [accountant](accountant.md)). A bank transfer takes the bank reference Sales types; a cash payment shows no reference field and takes the quotation code. The order shows the pending amount so the same payment is not recorded twice, and the amount cannot exceed what the payment request still needs. While the payment is pending, Sales can draft a revision. Sending the revision, declining the quotation and cancelling the order must wait until the accountant confirms or rejects the payment. A rejected payment gives the order's salesperson a Payment follow-up task with the accountant's reason, due 24 elapsed hours later, to follow up with the customer, unless nothing is left to collect; recording a new payment of the order marks it done.

A salesperson who holds the **Create invoices** permission creates the final invoice of a customer on credit from a confirmed order, as the accountant does. The invoice is a draft; the accountant posts it. Advance and balance invoices are posted by the system when their payment is verified.

Acceptance criteria:

- A salesperson without the Create invoices permission does not see Create Invoice on the order and cannot create an invoice from it.
- An invoice a salesperson creates stays a draft until the accountant posts it.

### 4. Confirmation (US-S12, US-S15)

```mermaid
stateDiagram-v2
    [*] --> confirmed: sales confirms the accepted order
    confirmed --> completed: the test request's report is issued
    confirmed --> cancelled: a cancellation is accepted
    completed --> [*]
    cancelled --> [*]
```

| Rule           | Description |
| -------------- | ----------- |
| Test request   | Confirming creates a test request, which the system confirms at once, with at least one expected sample, calculated from the accepted order's sampling requirements, and each sample's tests with their required selected ways. The request carries the committed return date and pure laboratory statuses without payment or order-number fields on screen; it carries the [request details](#2-quotation-us-s05-to-us-s10-us-s21-us-s22-us-s27) Sales confirmed when sending the quotation, among them the report party, language, delivery method, address and recipient. Collection staff record the actual handover, including extra samples. Fewer samples wait for another collection or Sales cancels the missing part. A sample's request, name, sample type, regulation and tests are those agreed on the order and cannot be changed on the sample. |
| Agreed scope   | Testing stays within the agreed scope. Extra samples add no test and change no order; they stay with the sample and are [returned](../../laboratory_module/features/sample-delivery-staff.md#5-returning-samples-us-sd15) only when the customer asks. |
| Confirm        | Sales confirms an order once its quotation is accepted: its advance is verified in full, or the customer is allowed to order on credit and accepted it without an advance. A confirmed order needs no approval. |
| Feasibility at confirmation | Confirming checks the [order answers](#order-answers-us-s26) again. Under the warning setting, the default, an order whose answer is not yes is confirmed, and the order shows the reason group it was confirmed despite. Under the refusing setting it is not confirmed: Sales revises the quotation, which works the expected return date out again and asks only for the advance still needed after the verified money already on the order, and confirms once the customer agrees. A subcontractor that became unavailable after the quotation was sent only warns, under either setting. Orders confirmed together are checked one after another, and two orders confirmed at the same time cannot both take the laboratory's last place. |
| Online payments | A payment the customer makes online is verified by PayOS, so it needs no confirmation; the order's salesperson is told on the order. |
| Verified payments | The order's salesperson is told on the order, in the inbox, when the accountant confirms a cash or transfer payment of the order, with who confirmed it and the amount; a salesperson who confirms a payment is not told of it. The invoice the system drafts for the verified money is not announced to the salesperson. |
| Credit gate    | Confirming the order has the system confirm its test request; nobody confirms it by hand, and payment status remains on the order. No sample is collected or received while an order payment hold applies. The balance payment request holds back neither sample collection nor testing: it is collected in [SF-01 Invoicing and payment collection](../../business-flows.md#sf-01-invoicing-and-payment-collection), in one or several payments, while the samples are collected and tested, and the issued report reaches the customer, in the portal or sent by staff, only once the order is paid in full. A customer marked as allowed to order on credit gets no payment request: the order records `On credit` and the final invoice follows testing. A payment sales records counts once the accountant confirms it. Only the Head of Sales sets that flag. |
| Frozen content | From confirmation, the order's customer, prices, validity date, parameters and methods change only through a revised quotation the customer accepts. Once the order is completed, a [change request](../../shared.md#sh-07-signed-documents-are-locked) is needed. |
| Collection     | **Start sample collection** is available once the order is confirmed and free of any collection payment hold, while it has no open collection task and while a sample of the order is still expected or was handed over short. Sales enters the appointment, which starts at the first working time of the company's working calendar from the expected collection date, or from the afternoon when the customer prefers it, its duration, 60 minutes by default, and the place, which starts as the pickup address the customer gave or else the customer's address. The order shows how the customer wants the samples collected, and the dialog warns when the customer said they bring the samples. The dialog shows the customer contact, the expected samples, any balance due before or at collection, and the sample delivery staff free for the whole appointment including the travel buffer, from whom Sales may pick who collects. It warns when the appointment falls outside working hours or on a company day off, when its turnaround misses the expected return date, and when no sample delivery staff member is free. An order with an accepted priority keeps the return date Sales confirmed, so its turnaround is not checked. Sales does not see the collection tasks or the staff's calendars. An appointment in the past is refused, and so is one from which the turnaround cannot meet the expected return date: Sales agrees an earlier appointment or changes the expected return date with the customer first. It queues one sample collection task of the order's test request for sample delivery staff, planned from the appointment to its end, with the place and a note of the contact, the expected samples, any balance due and the customer's preferred time and note; the claimer's calendar event shows the place and the note and links to the test request. When Sales picked a person, the task goes straight to that person's tasks; otherwise it waits in the queue and one of them claims it. A collection nobody has claimed a day before its appointment is raised with the order's salesperson. The task is done when the samples arrive at the laboratory. When the customer hands nothing over, the staff record a failed collection with a reason: the salesperson is notified, the samples are expected again and Sales starts another collection. The confirmed order's Sample Collection tab shows where the collection stands: not scheduled, waiting for staff, claimed by staff, collecting once they start the task, failed with its reason, or samples collected; the appointment, the staff member and the place; and, from the signed handover record, when the samples were handed over, by whom and to whom. |

Acceptance criteria:

- The content of a confirmed order cannot be edited directly; a change needs a revised quotation the customer accepts.
- An order whose advance is not verified in full cannot be confirmed.
- Under the refusing setting, an order the laboratory can no longer perform or finish by its expected return date cannot be confirmed, and the refusal names the reason group; under the warning setting it is confirmed with that warning.
- Of two orders that both need the laboratory's last place, only one can be confirmed, whether they are confirmed together or at the same time.
- An order with a verified advance that is no longer feasible is revised, keeps the money received, and is confirmed once the customer agrees.
- Confirming an order confirms its test request at once while payment/credit tracking stays on the order, and sample collection can start once any collection payment hold is clear; nobody confirms a test request by hand.
- The balance being unpaid holds back neither sample collection nor testing.
- Extra samples recorded at handover add no sample test to the order.

### 5. Cancellation (US-S16, US-S17)

- A customer's [cancellation request](customer.md#request-cancel-us-c12) reaches the owning salesperson as an Order cancellation task with the customer's reason, due 24 elapsed hours later. The task is done when Sales decides the request, also by cancelling the order directly, which accepts it. Completing the order declines the request, with a reply that says so, and cancels the task.
- Sales accepts or declines and writes a reply to the customer. Accepting a whole-order request cancels the order and its laboratory work. A request for the unfulfillable part cancels only that part, retaining other work and completed results.
- Whole-order cancellation is blocked once any testing is completed or results are released. Cancellation of an unfulfillable part preserves completed work; the affected work must meet the cancellation rules.
- Before the order's samples are collected, Sales decides a cancellation alone. Once samples are collected, cancelling goes through a change request the Head of Sales approves.
- If an advance was paid, cancelling does not return the money automatically. The money stays on the invoice and is settled outside the system.
- An order with a verified payment is cancelled only by the Head of Sales, whether from the order or by accepting the customer's cancellation request.

### 6. Follow-up and analytics (US-S18, US-S19)

- **Progress.** Each order shows the same four labels the customer sees (Waiting, Testing, Completed, Cancelled) plus the detail for internal use: the order status and the status of its test request. Issuing the test request's report completes the order. The order's **Result** says where its test result stands: Awaiting sample payment, Awaiting samples, Samples received once the test request has received its samples, Processing while testing and approval run, Waiting for full payment or Ready once the results are approved, Issued once the report is issued, and Sent once its delivery is recorded ([Sample delivery staff](../../laboratory_module/features/sample-delivery-staff.md#4-delivering-reports-us-sd14-us-sd20)). The customer's labels do not change when the report is sent: Completed already means the report is issued. The orders list shows each order's expected return date, and Sales filters and groups orders by it to see whose results are due.
- **Pipeline.** Counts by stage: unclaimed, draft, sent and unpaid, accepted, confirmed.
- **Performance.** Per salesperson and period: quotations sent, accepted, declined, revenue, and the time between each step (claim, send, payment, confirmation).
- **Visibility.** A salesperson sees their own statistics; the Head of Sales sees everyone's. Odoo's own sales analyses and sales dashboard follow the same rule.

Both analyses are under the Reporting menu of Sales and in the Sales group of the Reports app, as a graph, a pivot table and a list of the orders. The pipeline opens on its graph by stage. Performance opens on its [trends](../../shared.md#sh-15-report-trends): each performance measure below by month of the order's date, where more quotations sent and accepted and more revenue are better, and fewer declined quotations and fewer days to each step are better.

| Pipeline stage    | Orders                                                                         |
| ----------------- | ------------------------------------------------------------------------------ |
| Unclaimed         | Submitted, waiting in the queue                                                |
| Draft             | Claimed, with no quotation out: not sent yet, or being revised                 |
| Sent and unpaid   | Quotation sent and not paid, including an expired one sales can extend         |
| Accepted          | Advance verified, or accepted without an advance, not confirmed yet            |
| Confirmed         | Confirmed, until the order is completed                                        |

A cart, an order whose quotation was declined, and completed and cancelled orders are outside the pipeline.

| Performance measure                    | Counts                                                                                                                                  |
| -------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------- |
| Quotations sent                        | Every quotation sent, revisions included                                                                                                |
| Quotations accepted, declined          | Quotations the customer accepted or declined; a declined one still counts after a revision replaces it                                 |
| Revenue                                | Total excluding VAT of confirmed and completed orders, by order date, which Odoo sets when the order is confirmed                       |
| Days to quote, to payment, to confirmation | Average days from the claim to the first quotation, from it to the customer's acceptance, and from that to the confirmation; an order counts once it reached the step |

Every figure falls in the period of the order's date, which Odoo moves to the confirmation date; grouping by Quoted At shows quotations by when they were first sent.

Acceptance criteria:

- An order shows Waiting once confirmed, Testing once analysis starts and until its report is issued, Completed once its report is issued, Cancelled when cancelled.
- An order's Result reads Issued once its report is issued and Sent only once that report's delivery is recorded; a replacement report shows Issued again until it is sent.
- A salesperson sees only their own pipeline and performance, and the unclaimed queue; the Head of Sales sees everyone's.

### 7. Support (US-S20, US-S23)

| Rule     | Description                                                                                                         |
| -------- | ------------------------------------------------------------------------------------------------------------------- |
| Handling | Sales handles support requests. A request about an order goes to the order's salesperson; any other request waits in the queue of the Sales role as a Support request to take task until a salesperson takes it. |
| Taking   | A salesperson takes a waiting request with **Take**, by claiming its task, or by replying to it. From then on only that salesperson and the Head of Sales see it. Taking, answering or closing the request marks its waiting task done. |
| Reply    | A reply sets the request to answered and notifies the customer. Sales closes a request once the customer's question is settled. |
| Who answers | Only those who may edit the request answer it: its salesperson, any salesperson while nobody has taken it, and the Head of Sales. A message from another employee and an internal note change neither its status nor its salesperson. |
| Deadline | Each task is due 24 elapsed hours after the request reaches the salesperson or the Sales queue, nights and weekends included. The administrator changes this default on the task type. |
| Correction | When the customer says the report of the request's order is wrong, the salesperson who may answer the request presses **Request Correction** and says what to change. It raises a [change request](../../laboratory_module/overview.md) on the order's issued or sent report in the salesperson's name, with the request's code and subject as the reason, though Sales do not deliver reports. The request shows the change request's code and status and notes it in its chatter. The report's change-request chain decides it, starting from the Change request approval task raising it gives the Lab Head, and the customer is told when the replacement is issued. |
| Feedback | The Feedback menu of Orders lists the customers' [feedback](customer.md#6-support-and-feedback-us-c20-us-c21) on orders, newest first. A feedback opens read only: the order, the customer, the salesperson, the date, the rating from 1 to 5 with its satisfaction, and the comment. |
| Mobile   | Sales take and answer support requests on [Medilab Mobile](../../laboratory_module/applications/medilab-mobile.md#conversations-sh-12-us-s23) under the same rules. |

Acceptance criteria:

- A support request about an order appears in the to-do list of the order's salesperson.
- A support request about no order is visible to every salesperson, and a task in the Sales queue, until one takes it; claiming the task takes the request.
- An answer from the phone sets the request to answered and notifies the customer.
- Request Correction raises a change request only on the current report of the request's own order, and shows its status on the request.

### 8. Report delivery (US-S28)

Mirrors how Sales starts a sample collection ([Confirmation](#4-confirmation-us-s12-us-s15)): the laboratory issues the report and notifies Sales, Sales agrees the delivery with the customer and starts it, and sample delivery staff carry out what needs them ([Delivering reports](../../laboratory_module/features/sample-delivery-staff.md#4-delivering-reports-us-sd14-us-sd20)).

```mermaid
stateDiagram-v2
    [*] --> waiting: the report is issued
    waiting --> sent: Sales starts an e-mail delivery
    waiting --> pickup: Sales starts an in-person delivery
    waiting --> posting: Sales starts a postal delivery
    pickup --> sent: staff record who collected it and when
    posting --> sent: the staff member who claimed the task records when it was posted
    waiting --> replaced: a replacement is issued
    pickup --> replaced: a replacement is issued
    posting --> replaced: a replacement is issued
    sent --> [*]
    replaced --> [*]
```

| Rule | Description |
| ---- | ----------- |
| Delivery task | Issuing a report puts a Report delivery task of the report in the queue of the Sales role ([SH-10](../../shared.md#sh-10-tasks-and-to-do-list)) and gives it at once to the order's salesperson, who is notified. When the order has no salesperson, the task waits in the queue and every holder of the role is notified instead. The administrator chooses the role on the task type. The task opens the order; in [Medilab Mobile](../../laboratory_module/applications/medilab-mobile.md#carrying-dispatches-and-delivering-reports-us-sd13-us-sd14-us-sd20) it opens the report's delivery, where Sales start it with the same choices and checks. It is done when the delivery is started, and cancelled when a replacement report is issued first. It is due 24 elapsed hours after issue; the administrator changes this default on the task type. |
| Start | **Start report delivery** is offered on the order, and on its row of the waiting list, to whoever may act on the order, while its report is issued, its delivery is not started and the report is not held back for payment. Sales chooses the method, by e-mail, in person or by post, starting from the method of the test request, or in person when the request says another way, and the recipient, the customer or one of its contacts, starting from the request's recipient. Starting saves the method, the recipient and the postal address on the test request and records who started the delivery and when. |
| By e-mail | Starting e-mails the issued PDF to the recipient at once, records the salesperson as who delivered it and marks the report and its request sent to the customer. A recipient without a usable e-mail address is refused. |
| In person | The customer collects the report at the laboratory; there is no task. Sales may set a pickup appointment, which cannot be in the past. Starting tells the recipient that the report is ready to collect at the laboratory, with the appointment when there is one. An appointment also tells the laboratory, and reminds the recipient and the laboratory 24 hours before it; one closer than that is told only once, when the delivery is started. Without an appointment the laboratory is not notified and nobody is reminded. The laboratory's notices go to the holders of the role the administrator routes the Report posting task type to. Sample delivery staff record who collected the report and when. |
| By post | Sales gives the postal address, starting from the test request's delivery note, or else the recipient's address. Starting creates the posting task in the queue of sample delivery staff and notifies them; the staff member who claims it posts the report and records when it was sent. |
| Waiting list | **Sales › Reports to deliver** lists the orders whose report is issued and not yet sent to the customer, under the same visibility as the orders, with the report number, when it was issued, how many days it has waited and where its delivery stands: waiting for Sales, waiting for pickup, posting, or held for payment. A report that has waited more days than the setting, 3 by default, is flagged in red, and the **Late** filter shows only those. The administrator sets the days in the Laboratory settings. |
| Order | The order's **Report Delivery Status** tab shows the current report, where its delivery stands, the method, the recipient, the pickup appointment, who started the delivery and when, and, once it is sent, when and by whom. |

Acceptance criteria:

- Issuing a report notifies its order's salesperson once and gives them the Report delivery task; for an order without a salesperson, the task waits in the Sales queue.
- The laboratory cannot start a delivery: sample delivery staff are not offered Start report delivery, and starting one as them is refused.
- Start report delivery is not offered for a report not yet issued, already started or held back for payment, and starting one of them is refused.
- Starting an e-mail delivery e-mails the issued PDF to the recipient, marks the report sent with the salesperson as who delivered it, and creates no task.
- Starting an in-person delivery creates no task; starting a postal one creates one posting task for sample delivery staff.
- An in-person pickup with an appointment notifies the customer and the laboratory and reminds both 24 hours before it; one without an appointment sends no reminder.
- A report waiting longer than the configured days is flagged on the waiting list and shown by the Late filter.

## III. Related documents

- [E-commerce module overview](../overview.md)
- [Customer features](customer.md)
- [Accountant features](accountant.md)
