# Enabling the confirmation check

The administrator moves the [confirmation setting](../functional/ecommerce_module/features/admin.md#5-order-feasibility-us-ad40) from **Warn** to **Refuse** once the conditions of the [rollout](../decisions/order-feasibility-and-combined-runs.md#rollout) hold. Until then it stays at **Warn**: Sales confirms an order the laboratory can no longer perform or finish by its expected return date, and the order records the reason group it was confirmed despite.

## Steps

1. **Check the agreement tests** on `main`: the `test` job of the commit to deploy passes, with `TestSimulationPlanAgreement` and `TestLastPlaceRaces` among its classes.
2. **Run the review** on the production database, from an Odoo shell, with the access you already have. It only reads:

   ```python
   print(env["sale.order"]._feasibility_review())
   env.cr.rollback()
   ```

   It lists:

   - the in-house ways customers may order that cannot be performed now, with why, such as nobody of the department authorized for the parameter;
   - every claimed order whose quotation is sent or accepted, with its two answers and reason groups;
   - the orders confirmed under **Warn** that **Refuse** would have stopped.

3. **Settle the ways.** Send the first list to the Lab Head, who adds the missing authorizations, machines or durations, or confirms in writing that a way is not offered. Run the review again until the list is empty or every way on it is accepted.
4. **Settle the open orders.** For each order of the second list that is not yes to both answers, agree with Sales what happens: a revised quotation, a new date with the customer, or confirming it before the setting changes.
5. **Check the path of a paid order.** `TestOrderConfirmationFeasibility.test_a_paid_order_no_longer_feasible_is_revised_keeps_its_money_and_is_confirmed` passes. On the demo database, under **Refuse**, Sales revises the quotation of a paid order that is no longer feasible, sends it, records the customer's agreement and confirms it, and the money received stays on the order.
6. **Turn it on.** In Settings, E-commerce, Quotations, set **Confirming an Order That Is No Longer Feasible** to **Refuse**.

Record the date and the results of steps 1 to 5 with the change.

## Rules

- Never change the setting from a shell; change it in Settings, so the change is recorded under your name.
- When a step fails, keep **Warn** and record which condition is missing.
- A subcontractor that becomes unavailable after the quotation was sent only warns under either setting; Sales chooses another way when revising.

## Related documents

- [Order feasibility and combined runs](../decisions/order-feasibility-and-combined-runs.md)
- [Scheduling: answers for Sales](../specs/scheduling.md#answers-for-sales)
- [Sales: confirmation](../functional/ecommerce_module/features/sales.md)
