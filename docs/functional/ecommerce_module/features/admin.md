# Features of: Administrator

To read this document properly, it is considered an add-on or changes compared to the core features of the Laboratory module's admin feature. This actor, of course, inherits all the features of the core admin and all other roles, but in addition, it has some extra features that are specific to the E-commerce module.

please also check: [Admin Core](../../laboratory_module/features/admin.md)

E-commerce keeps prices, taxes and packages in its own tables and does not add columns to Laboratory tables. The tables are drawn in [ecommerce.prisma](../../../infrastructure/database/ecommerce/ecommerce.prisma).

## I. User stories

### Prices and taxes

- **US-AD17** As an administrator, I want to set the price of each test parameter for the period it applies, and its tax, so that the catalog, cart, quotation and invoice show the price in force on their date and the same tax.
- **US-AD18** As an administrator, I want to maintain taxes and their rates over time, so that each quotation uses the rate in force on its date.
- **US-AD19** As an administrator, I want to record what each subcontractor charges per test, so that margin can be reported for subcontracted work.

### Service packages

- **US-AD20** As an administrator, I want to maintain service packages with their parameters, quantities and tax, so that customers can order sets of related tests together.

### Priority orders

- **US-AD39** As an administrator, I want to switch priority orders on or off, set the shortest turnaround a priority order may ask for and the surcharge it adds, so that customers can only ask for dates the laboratory offers, at its price.

### Order feasibility

- **US-AD40** As an administrator, I want to choose whether confirming an order the laboratory can no longer perform in time warns or refuses, so that refusing starts only once the laboratory's data is complete.

## II. Feature details

### 1. Prices and taxes (US-AD17 to US-AD19)

| Rule               | Description                                                                                                                                              |
| ------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Parameter price    | A parameter's price, excluding VAT, is the same whichever method tests it, whichever sample type it is tested on and whether a subcontractor tests it. Groups do not set a price. |
| Price over time    | A parameter's price is recorded with the period it applies, from a first day to a last day or until further notice, so a price change, such as next year's prices, is a new period that can be entered ahead. The periods of one price do not overlap. The catalog and cart show the price in force today, and the catalog shows the next price and the day it starts; a quotation takes the price in force on its date, and its invoices use the quotation's prices. Changing the price in a list sets it from today: the period in force ends the day before. A parameter with no period covering today is not sold. |
| Tax                | Every parameter price and package has one tax, such as VAT 10% or not subject to VAT. Tax is added on quotations and invoices, never in the cart.         |
| Tax rate over time | A tax's rate is recorded with the period it applies, so a rate change, such as a temporary VAT reduction, is a new period. The periods of one tax do not overlap. A quotation uses the rate in force on its date, and its invoices use the quotation's rates. |
| Accounting tax     | Each rate period gives quotation and invoice lines a sales tax of the chart of accounts with the same percent: the one the administrator chooses on the period, otherwise the first sales tax of that percent. A tax coded KCT, not subject to VAT, takes the chart's VAT exemption tax, which invoices print as KCT. |
| Currency           | All prices are in VND.                                                                                                                                   |
| Special prices     | There are no customer price lists. Special prices, such as for partners or promotions, are discounts sales gives on the quotation.                     |
| Tax on a quotation | A quotation line takes the tax of its parameter or package. Sales can change it on the quotation, such as 0% for a foreign customer.                    |
| Subcontractor cost | Each subcontracted pair of parameter and method records what the subcontractor charges per test, excluding VAT, for margin reporting.                   |
| Archiving and deleting | Follows [Archiving and deleting](../../../business/archiving-and-deleting.md). Parameter prices, taxes and subcontract costs can be archived or deleted; a tax's rates are deleted with it. |

Acceptance criteria:

- A parameter without a price in force and a tax cannot be added to a cart or quotation.
- A quotation dated on or after the first day of a new price period shows the new price; one dated before it shows the earlier price.
- A sent quotation keeps its prices when a new price period starts.
- Adding a price period that overlaps another period of the same parameter is refused with a message.
- A parameter whose last period has ended leaves the catalog, and so do the packages that hold it.
- A quotation dated during a reduced VAT period shows the reduced rate; one dated after it shows the normal rate.
- An invoice posted after a reduced VAT period ends keeps the reduced rate of its quotation.
- A rate period whose chosen accounting tax has another percent is refused with a message.
- A quotation line whose rate has no sales tax of its percent in the chart of accounts is refused with a message.
- A cart line whose tax has no rate on the day is added without tax; sending its quotation gives it the tax, or tells sales which rate is missing.
- Adding a second rate period that overlaps an existing one for the same tax is refused with a message.
- A tax that an active parameter price or package uses cannot be archived; the message lists them.
- A tax that nothing refers to can be deleted, together with its rates.
- A tax that only finished quotations and invoices use can be archived but not deleted.

### 2. Service packages (US-AD20)

Ordering packages follows [Sales order and customer order](../../../business/sales-order-and-customer-order.md).

| Rule          | Description                                                                                                                       |
| ------------- | --------------------------------------------------------------------------------------------------------------------------------- |
| Regulation    | A package follows exactly one regulation. Saving is refused while a parameter of the package has no limit in that regulation, or while no sample type has both a limit and a way of testing for every parameter; the message names the parameters. The package form offers only parameters the regulation limits. |
| Sample types  | A package is ordered on the sample types on which its regulation limits every one of its parameters, such as bottled drinking water for QCVN 6-1:2010/BYT. The types come from the limit rows, not from the broader types the regulation names. The catalog's sample type filter finds a package by these types. |
| In force      | A package whose regulation is archived, not yet in force or no longer in force leaves the catalog and cannot be added to a new order until it follows a regulation in force. The package list marks it and its form says why. Sent quotations and accepted orders keep the package. |
| Content       | A package holds parameters from any groups, each with a quantity of at least one.                                                 |
| Price         | A package has no price of its own: it costs the sum of its parameters' prices in force on the day times their quantities, excluding VAT. It has one tax. A package with a parameter that has no price today is not sold. |
| Archiving and deleting | Follows [Archiving and deleting](../../../business/archiving-and-deleting.md). A package's lines are deleted with it. |

Acceptance criteria:

- A package cannot be saved without a regulation.
- Adding Aldrin to a package that follows QCVN 6-1:2010/BYT, which sets no limit for it, is refused with a message naming Aldrin.
- A package of Lead, Cadmium and Arsenic that follows QCVN 8-2:2011/BYT is ordered on bottled drinking water only, as the regulation sets no arsenic limit on cabbage.
- A package whose regulation's last valid day has passed is not in the catalog, and its form says the regulation is no longer in force.
- A package cannot hold the same parameter on two lines; the quantity is raised instead.
- Changing a parameter's price changes the price of every package containing it on the same day.
- A package that nothing refers to can be deleted, together with its lines.
- A package on an unfinished quotation cannot be archived; the message lists the quotations.

### 3. Order templates

Order templates are archived when no longer offered for reuse. Deleting a template removes its selections and leaves its source and generated orders intact. Its product references restrict product deletion, and its source order cannot be deleted while it is referenced. Existing catalog retirement rules still apply; unavailable selections are reported when a template is reused.

When a source order changes customer, Head of Sales and administrators with access to that source and the relevant template permissions can inspect the template with the **Customer mismatch** filter. They may archive it or delete it and save a replacement from the correct order. The customer and source references remain immutable. Deleting the template releases its source-order reference; existing source-order deletion rules still apply. Audit history remains available after deletion. Inconsistent templates cannot create orders, even with administrative privileges.

### 4. Priority orders (US-AD39)

The settings sit in the E-commerce block of [Settings](../../../specs/settings.md). An order is a priority request when its requested date is earlier than its standard return date; [Sales](sales.md#2-quotation-us-s05-to-us-s10-us-s21-us-s22-us-s27) decides it.

| Setting | Description |
| ------- | ----------- |
| Priority orders | On or off, on by default. While off, customers and Sales cannot pick a requested date earlier than the standard return date, and no order becomes a priority request. |
| Shortest priority turnaround | Working days from the expected pickup day, 1 by default, at least 1. The earliest requested date the portal and the quotation offer. |
| Priority surcharge | Percentage of the order's lines after their discounts, excluding VAT, 0% by default, from 0% to 100%. 0% adds no surcharge line. |

A changed setting applies to orders whose quotation is not sent yet; a sent quotation keeps its surcharge line.

Acceptance criteria:

- With priority orders off, the cart and the quotation offer no requested date before the standard return date.
- With a shortest priority turnaround of 2 working days, a requested date 1 working day after the pickup day is refused.
- Setting the surcharge to 30% changes the surcharge line of an unsent quotation whose priority is accepted, and not that of a sent one.
- A surcharge outside 0% to 100% or a shortest priority turnaround below 1 is refused with a message.

### 5. Order feasibility (US-AD40)

The setting sits in the E-commerce block of [Settings](../../../specs/settings.md).

| Setting | Description |
| ------- | ----------- |
| Confirming an order that is no longer feasible | **Warn**, the default, or **Refuse**. Under Warn, Sales confirms an order whose [order answers](sales.md#order-answers-us-s26) are not yes, with a warning; under Refuse, the order is not confirmed. Turn Refuse on only once the conditions of the [rollout](../../../decisions/order-feasibility-and-combined-runs.md#rollout) hold. |

Acceptance criteria:

- Under Warn, an order whose In time answer is no is confirmed with a warning; under Refuse, it is not.

## III. Related documents

- [Admin Core](../../laboratory_module/features/admin.md)
- [Accountant](accountant.md)
- [Sales order and customer order](../../../business/sales-order-and-customer-order.md)
- [Payment and quotation](../../../business/payment-and-quotation.md)
- [Database diagram](../../../infrastructure/database/ecommerce/ecommerce.prisma)
