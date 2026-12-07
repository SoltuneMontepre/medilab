# An e-mail to a customer bounced
Keywords: email bounced, bounce, undelivered notice, wrong email address, invalid email address, correct the address, confirmation link, contact the customer, email gửi đi, email gui di, liên hệ, lien he, người liên hệ, nguoi lien he

## When this applies
A mandatory e-mail to a customer bounces for good, or its address is invalid. An e-mail that fails temporarily is sent again, 3 times 1 hour apart by default, and when the last attempt fails it is handled as a permanent bounce.

## What MediLab does by itself
The notice stays in the portal of the contact it was sent to. The address is flagged, and no automatic e-mail goes to it. The salesperson of the order the notice is about, or otherwise the Sales queue, gets a task to contact the customer. Every delivery attempt and bounce is recorded in the audit trail, and staff see each e-mail's delivery status. For a contact without a portal account, the failure to reach it is recorded in the audit trail.

## Ways out
1. **Reach the customer.** Who: the order's salesperson. Consequence: recording how the customer was reached marks the task done; so does the customer seeing the notice. Needs first: nothing.
2. **Correct the address.** Who: Sales. Consequence: the new address receives a confirmation link; e-mails resume once the customer opens it, and until then the customer gets notices in the portal only. Needs first: nothing.

## Not allowed
- An automatic e-mail to a bounced or corrected address before the customer opens the confirmation link.

## Who decides
The order's salesperson, or the salesperson who claims the task from the Sales queue.

Source: docs/functional/shared.md §SH-11 Schedules and reminders (Mandatory notices to customers, Undelivered email), §1. Brevo (email); docs/functional/ecommerce_module/features/sales.md §1. Orders and customers (Undelivered notices); docs/functional/ecommerce_module/features/customer.md §5. Notifications (US-C07, US-C18, US-C24); docs/functional/business-flows.md §SF-09-E1
