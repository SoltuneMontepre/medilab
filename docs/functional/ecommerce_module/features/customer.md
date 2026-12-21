# Features of: Customer

The customer is an external user of the laboratory. A customer has an account linked to a customer profile. Everything the customer sees is limited to the documents of their own organisation or person. The customer works through the customer portal only.

## I. User Stories

### Account

- **US-C01** As a customer, I want to create an account and log in to the customer portal so that I can access my account information and place orders.
- **US-C02** As a customer, I want to view my account information, including my contact details and order history, so that I can keep track of my interactions with the laboratory.
- **US-C03** As a customer, I want to update my profile and contact information, so that the laboratory always has my current details.
- **US-C04** As a customer, I want to reset my password myself when I forget it, so that I can regain access without contacting the laboratory.
- **US-C05** As a business customer, I want to add the people of my company as contacts and choose who the laboratory should contact, so that sales reaches the right person for each order.
- **US-C06** As a customer, I want to upload and remove my logo, so that my documents and portal show my identity.
- **US-C07** As a customer, I want to configure my notification preferences, choosing which updates I receive and where I receive them, so that I am informed the way I prefer.

### Ordering

- **US-C08** As a customer, I want to place orders for laboratory tests through the customer portal, so that I can easily request the tests I need.
- **US-C09** As a customer, I want to save an order as a draft and submit it when it is complete, so that I can prepare it over time without the laboratory seeing an unfinished request.
- **US-C10** As a customer, I want to reorder a past order with one click, so that I can repeat a test I have ordered before without selecting the parameters again.
- **US-C11** As a customer, I want to cancel an order until the laboratory has confirmed it, so that I can correct a mistake.
- **US-C12** As a customer, I want to request the cancellation of an order that the laboratory has already confirmed, so that I can withdraw it when my needs change, and be told whether the laboratory accepted.

- **US-C22** As a customer, I want to ask for my results earlier than the standard turnaround when ordering, and see what priority costs, so that Sales can confirm whether the laboratory can meet my earlier date.

### Quotation and payment

- **US-C13** As a customer, I want to view the quotation the laboratory sends me, including parameters and prices, so that I know exactly what I will pay for.
- **US-C14** As a customer, I want to accept a quotation by paying its advance payment request online or by bank transfer or cash, so that the order moves forward without a separate signing step.
- **US-C15** As a customer, I want to decline a quotation and give a reason, so that the laboratory knows why I did not proceed.
- **US-C16** As a customer, I want to view and download invoices for my orders, so that I can keep track of my payments and expenses.
- **US-C17** As a customer, I want to pay a payment request or an invoice online, in full or in part, so that I can settle my account conveniently.

### Tracking and results

- **US-C18** As a customer, I want to track the status of my orders and receive notifications when they are ready for collection, so that I can stay informed about the progress of my tests.
- **US-C19** As a customer, I want to download my test results from the customer portal, so that I can access my results conveniently and securely.
- **US-C24** As a customer, I want a bell in the portal header that shows my unread notifications and opens the document each one is about, so that I notice updates without searching for them.

### Support

- **US-C20** As a customer, I want to contact the laboratory's customer support team through the customer portal, so that I can get help with any issues or questions I may have.
- **US-C21** As a customer, I want to provide feedback on my experience with the laboratory, so that I can help improve the quality of service provided.
- **US-C23** As a customer, I want to choose the sample type of what I order and see the samples I must hand over, so that I prepare the right number of samples in the right containers.

## II. Feature Details

### 1. Account and profile (US-C01 to US-C07)

- A customer can **self-register** or be **invited** by sales. Self-registration creates an account and a new customer profile; a business is identified by tax code and an individual by citizen ID plus tax code.
- Self-registration asks for the name, address, phone and email, and the tax code of a business or the citizen ID and tax code of an individual. Registration with any of them missing is refused.
- A business also gives its company name. The company becomes the customer, and the person who registers becomes its contact, who logs in and is its default contact. An individual is their own contact.
- If the identity matches an existing profile, the account is flagged for sales to review instead of being merged automatically.
- Every page of a signed-in customer carries the same header: **Catalog** (building an order, with the cart), **My orders**, **Support** and **Account**, then the language menu, the notification bell ([Notifications](#5-notifications-us-c07-us-c18-us-c24)) and the user menu. The section of the current page is marked. A visitor who is not signed in sees only Catalog, on the catalog and cart pages. A subcontractor's people see **Dispatches** and **Account** instead, with the same bell ([Subcontractor](../../laboratory_module/features/subcontractor.md)); other portal users and other public pages, such as report verification, show none of these links.
- The portal home (**My account**, `/my`) is drawn with its counts, in the layout of the other portal pages: the title with **New order**, which opens the catalog, then the customer's overview beside a panel of their details. The overview has three parts, from their own documents only:
  - **Needs your action** lists what waits for the customer, each row with its facts and its button: overdue invoices first, marked Overdue, then quotations to accept before their deadline (**View quotation**, with the advance still needed), open balance payment requests (**Pay**, which opens the order's payment request), other invoices that still owe money (**Pay**, with the amount and the due date) and test reports issued in the last 7 days (**Download**). Two rows of each kind show; **Show more** unfolds the others. With nothing to do it reads "Nothing needs your action."
  - Four figures, each opening its page: **Orders in progress** (submitted, quoted, waiting or testing), **Test reports**, **Still owed** (open balance payment requests and the invoices' amount owed, in the company's currency) and **Open support requests**. An overdue invoice is a row of Needs your action, with no warning above the overview.
  - **Recent orders**: the 5 latest orders as in My orders, with the parameters, the status and the expected return date unless cancelled, and **View all**, which opens My orders.
- The panel shows the name, company, address, phone and e-mail, the customer code and the salesperson of the customer's latest order with one, with their phone and e-mail, and links to edit the information, the addresses, Connection & Security and the notification preferences. A portal user who is not a customer sees cards of their documents instead of the overview.
- Account has **Profile**, **Addresses**, **Contacts** and **Settings** sections. Contacts is available to businesses only. Profile groups contact, tax and identity information and shows the customer's logo beside their name, with **Change logo**, a preview before upload and **Remove the logo**. It links to **My orders**. Settings holds the language, the link to Connection & Security and notification preferences. Neither the profile nor the address form asks for additional identifiers or an electronic invoice format.
- The customer switches language from the language menu in the portal header or the Language field in **Account → Settings** ([SH-08](../../shared.md#sh-08-multiple-languages)). The page reloads in that language, and a signed-in customer's choice is saved as their contact's language, so e-mails and documents follow it. A visitor who is not signed in keeps the choice in the browser. Signing in shows the portal in the customer's saved language, whatever language the sign-in page was read in.
- Order history lists the customer's quotations and orders. A Sales-created order first appears when Sales sends its quotation. The customer sees Draft for the cart, Submitted once it reaches Sales, and Quoted from the first sent quotation until Sales confirms the order, including after the customer accepts or declines the quotation. Confirmed orders use the labels in [Tracking and results](#4-tracking-and-results-us-c18-us-c19).
- Each row of the order history names the order's first parameters and packages and its date, submitted or created. The list is paged, newest first, on its own **My orders** page (`/orders`), which links to the catalog and offers no other catalog action.
- Filters above the order history narrow it before it is counted and paged, so the pager counts only the matching orders. **Status** picks one customer-facing status and reads "All statuses" in grey when none is picked, as the catalog filters do. **Search** finds the text in the order number or in the name of a parameter or package the customer ordered; the parameters inside a package are not searched. The filters apply together when the customer chooses **Filter**, which returns to the first page.
- The chosen filters stay in the page address. Paging, opening an order, Reorder and the order page's **My orders** link keep them.
- A customer with no orders sees "No orders yet" and no filters. When no order matches the filters, the page says "No orders match these filters" with a link that clears them.
- The portal home's **Orders in progress** figure and **View all** open the order history. Odoo's own sales order and quotation cards are not offered, and their addresses lead to the order history and the order page.
- Prices, amounts and totals are shown as money in the customer's currency and language, and quantities as whole numbers.
- The order page shows the order number and status on the left of its header with its action buttons grouped on the right, then the balance payment request, ordered items, expected samples, cancellation requests and feedback in cards beside a panel of the order's dates, sample collection, contact, salesperson, links to its quotation, posted invoices and issued test reports, and its support card. The panel's facts also give how the report is delivered (**Report delivery**: in person, by post, by e-mail or another way), the address it is sent to when it goes by post or e-mail (**Delivered to**), and the language it is issued in (**Report language**: Vietnamese, English or bilingual), as the order holds them.
- Tax and identity information already submitted is shown, not asked again; a missing citizen ID is asked once.

#### Password reset (US-C04)

- A customer who forgot their password requests a reset link on the login page. The link is emailed to the address on the account, is single-use and expires after a short time.
- A logged-in customer can also change their password from the account settings by entering the current one.
- The reset page gives the same response whether or not the email exists, so it cannot be used to find out who has an account.

#### Company contacts (US-C05)

A business customer can register the people of their company as **contacts** on their profile. A person has a name, position, email and phone, and can be marked as the default.

- When sales or the system needs to reach the customer for an order (quotation, payment, results), the contact is chosen from a dropdown of the company's contacts. The customer can preselect the contact when ordering; sales can change it.
- Each order stores the contact chosen, so later changes to the contact list do not rewrite history.
- A contact is a person to be reached, not a portal user. Whether a contact can also log in is not part of this feature.
- Individual customers do not have contacts; they are the contact.

#### Logo (US-C06)

- The customer uploads a logo image from the account page and can remove it again. Accepted formats are PNG and JPEG images up to 2 MB, shown before upload.
- The logo appears on the portal and on documents addressed to the customer, such as the quotation and the result report. After removal, documents show the customer name only.
- Replacing the logo does not alter documents already issued.

#### Notification preferences (US-C07)

The customer decides **what** they are told about and **where** in **Account → Settings**. The notification list and the bell link to these settings.

| Choice        | Options                                                                                                               |
| ------------- | --------------------------------------------------------------------------------------------------------------------- |
| What          | Per event type: order updates (submitted, claimed, cancelled), quotation sent, invoice and payment, results released. |
| Where         | Per event type: email and in-portal notification. Each event can use one or several channels.                         |
| Which contact | For a business, the contact who receives the notification (see Company contacts).                                     |

Rules:

- A new customer is notified by email and in the portal without configuring anything.
- The preferences page lists the invoice and payment events one by one. An event the customer must receive is shown, switched on and locked.
- A business sends each event to one of its contacts, or to the contact the document names when it chooses none. That contact is notified on the chosen channels. An event the customer must receive also reaches the contact the document names.
- Notifications the customer must receive, such as password reset and payment receipts, cannot be turned off.
- Preferences apply to future notifications only.

Acceptance criteria:

- A newly registered user can log in and sees only their own documents.
- Registering without a required field is refused.
- A customer cannot open another customer's quotation, invoice or result; access is denied.
- A customer can update their contact information, and the changes are saved.
- A customer can reset their password without help from the laboratory, and an old reset link stops working after use.
- A business customer can add, edit and remove contacts, and pick one as the contact of an order from a dropdown.
- A customer can upload a logo, see it on their documents, and remove it.
- A customer can choose which events they are notified about and through which channel, and a changed preference applies to the next notification.
- A notification the customer must receive cannot be turned off.
- A new customer is notified by email and in the portal without configuring anything.
- A business can choose which of its contacts receives an event.
- Identity fields already submitted are not asked again.

### 2. Placing an order (US-C08 to US-C12, US-C22)

The customer builds an order from the test catalog, like a cart. The unit of selection is the **parameter** (test) or a **service package**: the customer searches the catalog and adds the parameters or packages they need to the cart. Sample types and other catalog categories are **filters** that narrow the catalog, not things the customer has to pick first. The total price is shown while composing.

The catalog puts search above the sample type, parameter group and price filters. Sample type and parameter group open searchable lists; sample types show their parent–child hierarchy. Keyboard navigation supports choosing an option and closing the list. A filter with nothing picked reads "All sample types" or "All parameter groups" in grey; in its open list that option means any value. **Search** or Enter in the search field applies all conditions together. **Clear the filters** returns to the full catalog. A sample type lists the items the customer can order on it or on one of its sub-types, as their cards offer them.

- Sample type
- Parameter group
- Free-text search on the parameter or package name
- Price range
- AI suggested based on the customer's description of the sample and the parameters they have already selected

Parameters are grouped by kind of analysis. The catalog shows the group and its parameters, for example:

| Parameter group                                       | Example parameters                                   |
| ----------------------------------------------------- | ---------------------------------------------------- |
| Microbiology                                          | TPC, Coliforms, E. coli, Salmonella, yeast and mould |
| Physico-chemical and nutrition                        | Protein, fat, sugar, moisture, energy                |
| Heavy metals                                          | Lead (Pb), Cadmium (Cd), Arsenic (As), Mercury (Hg)  |
| Additives, preservatives, colorants                   | Benzoate, sorbate, synthetic colorants               |
| Mycotoxins                                            | Aflatoxin, Ochratoxin A                              |
| Residues of pesticides, veterinary drugs, antibiotics | Active-substance groups, by method                   |

#### Pricing

- **Price per parameter.** Every parameter has its own specific price in the catalog; the group only organises the catalog and does not set a price.
- **Total = sum of the selected parameters' and packages' prices.** A package line costs the sum of the prices of the parameters it holds. For a parameter ordered in a quantity, the price is multiplied by the quantity. The cart shows each parameter's price and a running total as parameters are added or removed.
- **Catalog items.** Each item shows its name, today's price and, when a new price period is entered ahead, the next price and the day it starts, with a quantity raised or lowered by one beside **Add**. A package is a card that names the regulation it follows and its sample type, shows how many parameters it holds and the first ones, with the rest behind **Show all parameters**, and asks for a sample type only when its regulation limits its parameters on several. Parameters are listed under their group, one row each: a parameter that can be ordered on one sample type names it, and one that can be ordered on several asks which. The **Cart** button shows how many items the cart holds and their total.
- **Package page.** A package's page lists each of its parameters with its own price, all ticked. The page names the regulation the package follows and its sample type, which the customer chooses when there are several. The customer unticks the parameters they do not need, and the count of chosen parameters, the total and the next price follow the ticks and the quantity; a parameter outside the package is ordered from the catalog as a line of its own. **Add to cart** keeps them on the page; **Buy now** opens the cart. The same package with the same parameters on the same sample type raises the quantity of its cart line; another choice makes a new line. Saving a package that a cart from before this rule holds with a parameter outside it keeps that parameter as a line of its own on the same sample type. When that parameter can no longer be ordered on that sample type, or was tested more than once per package, saving is refused, naming it, and the customer removes the package and adds it again.
- **Cart lines.** Each cart line is removed, or its quantity raised or lowered by one, in one click. **Save as draft** keeps the cart and leads to the order history, which confirms the draft was saved and lists it as Draft. A draft's page offers **Continue ordering**, which opens it as the cart. After the customer submits a cart, the next item they add starts a new cart; a saved draft opens only when they choose to continue it, or when they come back in a new session. A package in the cart has **Choose parameters**, which opens its page with the parameters and quantity it holds; saving changes that line.
- **Prices exclude VAT.** Tax is added on the quotation and the invoice, not in the cart.
- **The cart total matches the quotation.** The prices come from the catalog, so the quotation uses the same prices unless sales adjusts them (for example a discount) before sending, or a new price period starts before the quotation date.

```mermaid
stateDiagram-v2
    [*] --> draft: create from catalog or duplicate
    draft --> submitted: submit
    submitted --> claimed: sales claims the order
    draft --> cancelled: cancel
    submitted --> cancelled: cancel
    claimed --> cancelled: cancel until the order is confirmed
    claimed --> [*]: order confirmed by sales
```

| Rule                  | Description                                                                                                                            |
| --------------------- | -------------------------------------------------------------------------------------------------------------------------------------- |
| Public catalog        | Anyone can browse the catalog and fill a cart without signing in.                                                                      |
| Details on submit     | A visitor who is not signed in gives their details and e-mail address when submitting; they become the customer's contact.            |
| Complete order        | Submitting requires at least one parameter or service package in the cart.                                                             |
| Items and sample type | The customer chooses parameters, packages, quantities and, for an item that can be ordered on several sample types, its sample type. An item that can be ordered on one sample type takes it. A parameter can be ordered on the sample types it has a way of testing for; a package on the sample types on which its regulation limits every one of its parameters and the laboratory has a way of testing each of them. The catalog card lists only the sample types the item can be ordered on and starts on the one the catalog is filtered by; adding the item without one is refused. The same item on another sample type is another line. Sales can change a line's sample type before the quotation is sent and chooses each way of testing; the customer never sees whether a department or a subcontractor performs a test. |
| Expected samples | The quantity of an item is the number of samples it is tested on. The cart, the order, and the quotation list the samples to hand over under **Samples to hand over**: each sample with its sample type and, for each sampling group of its tests, the container, the preservation and the amount. A sample type has as many samples as the largest quantity ordered on it, and an item ordered in a quantity of k is tested on the first k of them. Collection staff confirm the actual samples at handover. Extra samples add no test; the customer gets them back on request, when collecting the report in person or at a separate pickup. |
| Requested date | The customer may give the date they want the results, kept as the order's requested date, or choose **No particular date**. The customer chooses **No particular date** or **Or choose a date**, which shows the calendar one month at a time, from the month of the earliest date that can be picked to three months ahead, or to the standard return date when that is later; days of the neighbouring months only fill the weeks. A date sooner than the standard return date is a priority request: the cart says the laboratory needs to confirm it, and adds the priority surcharge, when one is set, as its own line and to the total. Days before the earliest the [priority settings](admin.md#4-priority-orders-us-ad39) allow, days after that range and the laboratory's days off in the company's working calendar cannot be picked, and the server refuses them. |
| Standard turnaround | The cart says results come within the turnaround of the default ways of testing of its parameters, in working days after the samples are picked up, as the pickup day is agreed later with Sales. It shows no standard return date. |
| Priority request | The customer does not tick priority. A requested date earlier than the standard return date is a priority request: the calendar marks those days, and the cart says so with the surcharge it adds when one is picked; a date on or after it is not. While priority orders are switched off, the calendar starts at the standard return date. Sales accepts or declines priority on the quotation after the feasibility check; the request itself does not promise the date or the surcharge. |
| Turnaround | The cart and the quotation show the working days results take from sample receipt, and the expected return date once it is agreed. |
| Order steps | Ordering has three steps: **Cart**, **Details** and **Quotation**. The cart lists the parameters and packages with the samples each needs and the total excluding VAT, beside the date wanted; **Continue** leads to the details, **Save as draft** keeps the cart. |
| Details | The details page asks for the order's contact and how the samples reach the laboratory, beside the order, its total and the date wanted, and ends with **Submit order**. A business customer picks the contact among its people, whose phone and e-mail address show at once; a visitor gives their name, e-mail address and phone. |
| Sample collection | The customer chooses where the samples are collected, **At the laboratory** or **At the customer's address** with the pickup address, a preferred working day from tomorrow to a month ahead or none, a preferred time (morning, afternoon or any time) and a note for collection staff. The checkout shows only eligible days before the results date when the customer chose one. The preferred day becomes the order's expected pickup day; Sales can change any of them until sample collection starts, and the order's history keeps each change. Submitting needs a choice and, for a pickup, an address. |
| Remembered details | The details keep what the customer enters as they type, so leaving and coming back keeps it; each change is saved after the one before, so a newer change never cuts an earlier save off. A new order starts with the collection the customer chose on their last order, or else a pickup at the customer's address. |
| Submit is not confirm | Submitting only puts the order in the sales queue. Sales then prepares the quotation. The confirmation page names the order and, for a signed-in customer, offers **View order**, which opens it. |
| Cancel                | The customer can cancel until the order is confirmed; after that the customer can only [request cancellation](#request-cancel-us-c12). Cancel asks for confirmation first, saying the order is cancelled for good. |
| Reorder               | See [Reorder](#reorder-us-c10).                                                                                                        |

#### Reorder (US-C10)

The customer opens a past order in the order history and chooses **Reorder**. The system creates a new draft order with the same parameters, packages and quantities, each package with the parameters the customer kept, and each item on the sample type it was ordered on while that type can still be chosen. A parameter an earlier order held in a package that is not one of the package's own becomes a line of its own on the sample type the earlier order tested it on, or without a sample type when it can no longer be ordered there, as the samples it was tested on are the ones the customer hands over again. The customer can edit the draft (add or remove parameters and packages, change quantities) and then submit it like any new order.

| Rule                         | Description                                                                                                                                                                                        |
| ---------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Source                       | Any order of the customer's own partner; it does not have to be completed. A draft is not reordered: it is still the cart and is changed there.                                                     |
| New draft                    | The result is always a new draft, never submitted automatically. The original order does not change.                                                                                               |
| Current prices               | Prices come from the current catalog, not from the original quotation, so the total can differ. Parameters and packages that are no longer in the catalog are not copied and the customer is told which ones. |
| No payment or results copied | Invoices, payments, approvals, sample data and results stay with the original order.                                                                                                               |
| Ownership                    | The new draft belongs to the customer and is not assigned to a salesperson until sales claims it after submission.                                                                                 |

Acceptance criteria:

- A visitor who is not signed in can browse the catalog and fill a cart.
- Unticking a parameter of a package lowers the package line by that parameter's price.
- A package line with a parameter that is not one of the package's own is refused.
- A cart holding a package whose regulation is no longer in force cannot be submitted; the message names the package.
- A package that follows QCVN 6-1:2010/BYT shows that regulation and bottled drinking water on its card, and asks for no sample type.
- A package cannot be added with no parameter ticked.
- **Buy now** adds the package with the chosen parameters and opens the cart.
- Adding a parameter that can be ordered on several sample types without choosing one is refused; the cart asks for no way of testing, which Sales chooses before sending the quotation.
- A cart with Cadmium twice and Coliforms once on bottled water lists two samples to hand over: the first with the containers of both tests, the second with the container of Cadmium only.
- The customer never sees whether a test is outsourced or which subcontractor performs it.
- An unavailable default is never silently substituted.
- A portal priority request reaches Sales for acceptance or refusal on the quotation.
- A requested date earlier than the standard return date makes the order a priority request, and the cart shows the surcharge; a later date does not.
- A requested date before the earliest the priority settings allow, or in the past, is refused.
- While priority orders are switched off, the cart offers no date before the standard return date.
- Submitting without being signed in asks for the visitor's details and e-mail address, and is refused without an e-mail address.
- Reordering a completed order creates a draft with the same parameters and packages at current prices.
- The original order, its invoices and its results are unchanged.

#### Request cancel (US-C12)

After the order is confirmed the customer can no longer cancel it directly, because the laboratory may already have collected samples or started testing. Instead the customer sends a **cancellation request** with a reason, and sales decides.

```mermaid
stateDiagram-v2
    [*] --> requested: customer sends request with reason
    requested --> accepted: sales accepts the requested scope
    requested --> declined: sales declines, order continues
    requested --> withdrawn: customer withdraws the request
```

| Rule                          | Description                                                                                                                                                                                                                              |
| ----------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| When                          | Only on a confirmed order that is not yet completed. Before confirmation the customer cancels directly.                                                                                                                                  |
| Reason required               | The request needs a reason. The salesperson receives a to-do and the reason is kept in the order's history.                                                                                                                              |
| One open request              | An order can have only one open request. The customer can withdraw it while it is undecided.                                                                                                                                             |
| Sales decides | Sales accepts or declines with a reply. A whole-order cancellation cancels the order and its laboratory work. When a new expected return date is refused, Sales handles a request for the unfulfillable part and retains the rest, including completed results. |
| Blocked cases | Whole-order cancellation is blocked if any testing is completed or results released. Cancelling an unfulfillable part preserves completed work and follows the affected sample-test cancellation rules. Once the order's samples are collected, accepting goes through a change request the Head of Sales approves. Sales tells the customer the decision. |
| Order keeps running meanwhile | A pending request does not pause the laboratory; testing continues until sales accepts.                                                                                                                                                  |
| Money                         | There is no refund flow. If an advance was paid, the money stays on the order and sales settles it with the customer outside the system. A cancellation is refused while a payment awaits the accountant, and a request on a paid order is accepted only by the Head of Sales. The customer is told this when sending the request.                                           |
| Notification                  | The customer gets an email when the request is accepted or declined.                                                                                                                                                                     |

Acceptance criteria:

- A confirmed order shows **Request cancellation** instead of **Cancel**; an unconfirmed one shows **Cancel**.
- Sending a request without a reason is refused.
- Accepting a whole-order request cancels the order and its laboratory work. Accepting cancellation of an unfulfillable part preserves the remaining work and completed results.
- Declining leaves the order unchanged and shows the reply on the order page.

### 3. Quotation, acceptance and payment (US-C13 to US-C17)

- The quotation page follows the order page's layout: the quotation number and status on the left of its header with its actions (**Accept quotation**, **Pay the advance**, **PDF**) grouped on the right, then the advance payment request, quoted items, expected samples, decline form and revisions in cards beside a panel of the quotation's dates, sample collection, salesperson and links to the order and PDF. Internal due dates are never shown to the customer.
- **Acceptance is payment.** Verified payments reaching the advance mean the customer accepted; a partial advance does not, and declining is refused while a payment awaits the accountant. A quotation sent without an advance is accepted on the portal with **Accept quotation**.
- The customer can decline a sent quotation with a reason after confirming it in their language. The dialog names the quotation and explains that Sales is notified, the order stays open and any advance payment request is superseded. Its advance payment request becomes Superseded immediately, and Sales is notified and gets a task to revise the quotation. The order stays Quoted.
- When sales creates a new revision of a quotation, the customer sees a banner and the list of revisions.
- The invoice list shows posted invoices only, with payment status and the amount still owed. The customer can print or download the invoice and, after payment, the payment receipt.
- On the portal the customer pays the whole amount the payment request or invoice still needs, with PayOS or by reporting a bank transfer to the laboratory's account; the page shows that amount and asks for none. Any other arrangement, such as paying in instalments, is agreed with Sales, who records those payments.
- After reporting a bank transfer for a payment request, the customer sees that the payment is being verified and cannot report it again while it is pending. The amount still needed decreases once the accountant verifies the payment.
- Coming back from PayOS, the customer sees whether the payment is received, cancelled or still being confirmed, and goes back to the order or invoice they were paying. Only PayOS's signed notification confirms the payment.

### 4. Tracking and results (US-C18, US-C19)

The portal maps the internal states to four customer-facing labels:

| Label     | Meaning                                 |
| --------- | --------------------------------------- |
| Waiting   | Order confirmed, testing not started    |
| Testing   | Testing started, the report not issued  |
| Completed | The report is issued                    |
| Cancelled | Order cancelled                         |

Each order shows its requested date and expected return date. Results are available for download only after the laboratory has released them (testing is completed and the results are approved). The customer gets the latest version of the result document.

### 5. Notifications (US-C07, US-C18, US-C24)

The customer receives one notification per event, through the channels chosen in the [notification preferences](#notification-preferences-us-c07) (email and in the portal by default):

| Event                                    | Notification                                |
| ---------------------------------------- | ------------------------------------------- |
| Account created or portal access granted | Account and password setup                  |
| Order submitted                          | Submission confirmation                     |
| Order claimed by sales                   | Claimed notice                              |
| Order cancelled                          | Cancellation notice                         |
| Quotation sent                           | Quotation with payment instructions or link |
| Invoice posted                           | Invoice                                     |
| Payment received                         | Payment receipt                             |
| Results released                         | Results ready                               |
| In-person report delivery started        | Report ready to collect, with the pickup appointment; a reminder 24 hours before the appointment |

The results of an order are released on the order, to the order's contact, once for each issued report.

A notice of a mandatory event always stays visible in the portal of the contact it was sent to, whatever happens to its email ([SH-11](../../shared.md#sh-11-schedules-and-reminders)). The portal lists the contact's notices, newest first, with **All** and **Unread** filters. Each row shows the event, the document's code or subject and the date, without repeating the subject when it is the event name. Unread notices are marked consistently with the bell. Opening one shows its subject, date and text. A notice without a subject of its own, such as a payment receipt, is titled with its event in the customer's language. When an email to the customer bounces and Sales corrects the address, the new address receives a confirmation link; emails resume once the customer opens it, and until then the customer gets notices in the portal only.

The bell in the portal header follows the portal bell of [SH-11](../../shared.md#sh-11-schedules-and-reminders): its badge counts the contact's notices not yet read, its list shows the 8 newest with **Mark all as read** and **See all**, and choosing a notice opens the order, quotation, invoice, support request or test reports it is about. **See all** opens the list of every notice, which the account page also links to.

Acceptance criteria:

- A signed-in customer sees the bell on every portal page, with a badge counting their unread notices and no badge when there is none.
- Choosing an unread notice about an order opens that order's page and lowers the count by one.
- A notice about a test report opens the test reports page; one whose document has no portal page opens the notice.
- **Mark all as read** empties the badge and the Unread filter, removes the unread marks in the list, and records no first-open time. The notices remain in All.
- A customer never sees, counts or opens another contact's or another customer's notice.

### 6. Support and feedback (US-C20, US-C21)

- **Support.** The customer opens a support request from the portal's Support page, reached from the header and from its figure on the portal home, optionally linked to an order, and follows the conversation with sales until it is closed. The order page offers a request about that order.
- **Feedback.** After an order is completed the customer can rate the service and leave a comment. Feedback is visible to sales and management and is not shown to other customers.

```mermaid
stateDiagram-v2
    [*] --> open: customer opens request
    open --> answered: sales replies
    answered --> open: customer writes again
    open --> closed: sales closes
    answered --> closed: sales closes
```

| Rule         | Description                                                                                                                  |
| ------------ | ---------------------------------------------------------------------------------------------------------------------------- |
| Request      | A support request has a subject and can be linked to one of the customer's orders. Files can be attached to its messages.     |
| Status       | A request is open, answered once support has replied and the customer has not written since, or closed. Writing on an answered request opens it again. |
| Closed       | A closed request cannot be written on from the portal; the customer opens a new request for a new question.                   |
| One feedback | An order has at most one feedback: a rating from 1 to 5 and an optional comment, given once the order is completed.          |
| Feedback kept | Feedback cannot be changed once given. Only those who can read the order see it, and only an administrator can delete it.  |

Acceptance criteria:

- A support request linked to an order shows on that order for the customer and for sales.
- A reply from support sets the request to answered and notifies the customer.
- Feedback can be given only on a completed order, once.
- Another customer never sees a customer's support requests or feedback.

## IV. Related documents

- [E-commerce module overview](../overview.md)
