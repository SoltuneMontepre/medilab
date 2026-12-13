# An order template cannot be reused or skips items
Keywords: order template, template skipped items, unavailable selections, template creates no order, customer mismatch, Customer mismatch, archived template, reuse a template, đơn thường dùng, don thuong dung, gói dịch vụ, goi dich vu, chỉ tiêu, chi tieu

## When this applies
- Reusing a template finds archived or unavailable parameters, packages, prices or package components.
- Every selection of the template is unavailable.
- The template's source order changed customer, so the template and its order name different customers.
- The template is archived.

## What MediLab does by itself
Unavailable selections are skipped, and a package with an unavailable required component is skipped whole; the new order permanently lists the skipped names and reasons. When every selection is unavailable, the reason is explained and no order is created. A template whose customers differ cannot create orders, and ordinary Sales cannot open it. An archived template cannot create orders.

## Ways out
1. **Go on with the new order.** Who: Sales. Consequence: a draft at current prices and package contents; Sales checks sample types, ways and expected sampling needs and follows the ordinary quotation workflow. Needs first: at least one available selection.
2. **Replace a mismatched template.** The **Customer mismatch** filter finds it; it can be inspected, archived or deleted, and a replacement saved from the correct order. Who: Head of Sales or administrator. Consequence: deleting releases the source order and keeps the audit history. Needs first: read access to the source order and the template permissions.

## Not allowed
- Reusing a template while its customer and its source order's customer differ, also for administrators.
- Editing a template's customer or source order.

## Who decides
The Head of Sales or an administrator for a mismatched template; otherwise the salesperson who has the source order.

Source: docs/functional/ecommerce_module/features/sales.md §Order templates (US-S09); docs/functional/ecommerce_module/features/admin.md §3. Order templates
