# How are parameter prices, price periods and taxes set?
Keywords: price, price period, parameter price, package price, tax, tax rate, thuế VAT, KCT, subcontractor cost, giá chỉ tiêu, giá theo kỳ, đơn giá, bảng giá, gói dịch vụ, thuế, thuế suất, chi phí thầu phụ, quản trị viên
The administrator maintains prices and taxes. All prices are in VND and exclude VAT.

**Parameter prices.** A parameter has one price, the same whichever method tests it, whichever sample type it is tested on and whether a subcontractor tests it. Parameter groups set no price. There are no customer price lists; special prices are discounts Sales gives on the quotation.

**Price periods.** Each price is recorded with the period it applies: from a first day to a last day, or until further notice. A price change, such as next year's prices, is a new period that can be entered ahead. Periods of one price cannot overlap. Changing the price in a list sets it from today, ending the current period the day before. A parameter with no period covering today is not sold, and neither are packages that hold it.

**Which price applies.** The catalog and cart show today's price, and the catalog shows the next price and the day it starts. A quotation takes the price in force on its date, and its invoices use the quotation's prices; a sent quotation keeps its prices when a new period starts.

**Service packages** have no price of their own: they cost the sum of their parameters' prices in force on the day times their quantities. Each has one tax.

**Taxes.** Every parameter price and package has one tax, such as VAT 10% or not subject to VAT (KCT). A tax's rate is also recorded by period, so a temporary VAT reduction is a new period. A quotation uses the rate in force on its date. Tax is added on quotations and invoices, never in the cart. Sales can change the order's tax before sending, such as 0% for a foreign customer.

**Subcontractor cost** per test is recorded for margin reporting.

Source: docs/functional/ecommerce_module/features/admin.md
