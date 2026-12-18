# The order is no longer feasible when I confirm it
Keywords: confirm order refused, order not feasible, Can be performed no, In time no, reason group, cannot confirm order, đánh giá khả thi đơn hàng, danh gia kha thi don hang, đơn hàng, don hang

## When this applies
Confirming an accepted order checks **Can be performed** and **In time** again, and an answer is not yes: no suitable equipment, a test that cannot be performed yet, a subcontractor that cannot take a test, a promised date the laboratory cannot meet or that has passed.

## What MediLab does by itself
Under **Warn**, the default, the order is confirmed and shows the reason group it was confirmed despite. Under **Refuse**, it is not confirmed, and the refusal names the reason group and says to revise the quotation. A subcontractor that became unavailable after the quotation was sent only warns. Of orders confirmed together, one refused refuses them all.

## Ways out
1. **Revise the quotation.** Who: Sales, while the order is claimed. Consequence: the expected return date is worked out again, a way or the date can change, and only the advance still needed after the verified money is asked; Sales confirms once the customer agrees. Needs first: no payment awaiting the accountant.
2. **Ask the head of department.** For no suitable equipment or a test that cannot be performed yet. Who: Sales, outside the system. Consequence: the answers change when the laboratory's data does. Needs first: nothing.

## Not allowed
- Under **Refuse**, confirming an order whose answer is not yes.
- Confirming before the advance is verified in full.
- A refund: when a customer who paid refuses a new date, Sales handles it outside the system.

## Who decides
The administrator chooses **Warn** or **Refuse** in the E-commerce block of Settings, and turns **Refuse** on only once the rollout conditions hold. Sales revises and confirms; the customer agrees.

Source: docs/functional/ecommerce_module/features/sales.md §4. Confirmation, §Order answers (US-S26); docs/specs/scheduling.md §Answers for Sales; docs/decisions/order-feasibility-and-combined-runs.md §Decided points, §Rollout; docs/functional/ecommerce_module/features/admin.md §5. Order feasibility (US-AD40)
