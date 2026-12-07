# MediLab

MediLab is a laboratory management system on Odoo 20 Community. One installation serves one testing laboratory, in food, cosmetics, pharmaceuticals and environment. It tests samples by the method the customer agreed, such as a TCVN method, and returns the measured results in a signed test report. Comparison with a regulation such as QCVN is optional, only for the parameters the customer asked to compare.

## Modules

- **Laboratory** (core): master data, test requests, samples, results, test reports, signing, tasks, scheduling, subcontracting and laboratory files, in the Laboratory, Master Data, Tasks, Reports and Audit Trail apps.
- **Medilab Mobile** is the phone app of the laboratory's people; **Medilab Sync** keeps laboratory files in step with the laboratory's computers.
- **Inventory** (chemicals and stock) is out of scope for now: its menus are hidden.

<!-- commerce -->
- **E-commerce**: the customer portal with its public catalog and cart, customers, orders, quotations, payment requests, invoices, payments, support and cancellation requests, and sales and finance analytics. It works in Odoo's Sales and Accounting apps. With E-commerce, every test request comes from an order Sales confirmed.
<!-- /commerce -->

Without E-commerce, staff create and confirm test requests directly.

## Master data

- **Test parameter** (chỉ tiêu, code such as `CT.0001`): one property tested on a sample; customers order by parameter, each with its own price. Parameters belong to parameter groups (nhóm chỉ tiêu, `NCT.0001`), which only filter the catalog.
- **Sample type** (loại mẫu, also nền mẫu, `LM.0001`): the material of a sample, in a tree.
- **Testing method** (phương pháp thử): the procedure followed, with its steps.
- **Way of testing** (cách thử): one parameter tested by one method and a performing party, in-house or a subcontractor. It gives the result unit, LOD and LOQ per sample type and its standard turnaround in working days.
- **Regulation** (quy chuẩn, such as QCVN): comparison limits per parameter and sample type. A **service package** (gói dịch vụ) is the parameters one regulation limits, ordered together at the sum of their prices.
- **Parameter authorization** (quyền thử chỉ tiêu): a parameter the Lab Head allows a person to test, without validity dates. Only authorized people are assigned, claim or are booked for it.
- **Machine** (máy): in use, under repair or retired; it needs valid calibration to be booked.
- **Location** (vị trí): a floor, room, bench or sampling point; a bookable one is reserved for the steps that name it.
- **Subcontractor** (thầu phụ, `TP.0001`): an outside laboratory that tests what the laboratory outsources.
- **Customer** (khách hàng, `KH.0001`): a company or an individual.
- **Department** (phòng ban) and **team** (tổ): units people belong to; a team is led by a team lead.

## Documents

Each document keeps its own status. Statuses are listed in the order the document moves through them.

- **Test request** (yêu cầu thử nghiệm), code such as `YC.26.11.0001`, numbered again each month: the request to test the samples of one customer. Statuses: draft, confirmed, sample received, testing, awaiting approval, completed, reported, sent to customer (delivered); or cancelled.
- **Sample** (mẫu), lab code (mã PTN) such as `PTN.26.11.0001`, numbered again each month: the material a customer submits. Statuses: expected, collecting (đang đi lấy mẫu tại khách hàng, only when collected at the customer's site), received (đã về đến đơn vị, waiting in the central store), in department (phòng ban đã nhận), testing, awaiting approval, completed, reported, then retained, disposed or returned; or on hold (insufficient, or its delivery to a subcontractor failed), rejected (unusable) or cancelled. Testers and subcontractors know a sample only by its lab code, never its customer.
- **Sample test** (chỉ tiêu của mẫu): one way of testing applied to one sample, with its internal due date. Statuses: waiting, assigned, testing, result entered, approved; or outsourced (sent to a subcontractor), or cancelled.
- **Result** (kết quả thử nghiệm): one measurement of a sample test, with its unit and LOD/LOQ copied when created. Entered, sent and signed for approval by the tester, approved or rejected by the head of department. A retest adds a new result; rejected and interrupted results stay on record. Results are never deleted.
- **Test report** (phiếu kết quả), number such as `00001.2612/KQ-VTT` (five digits, year and month, `/KQ-` and the laboratory's code), reserved when its PDF is prepared: one per test request, covering all its samples. Statuses: draft, signing, pending signing (digital signing failed), issued, sent to customer (delivered), replaced. Nobody edits it; the Lab Head signs it, and a QR code opens its public verification page.
- **Handover record** (biên bản giao nhận mẫu): one collection or handover of a customer's samples, with staff, appointment, time, actual samples, packaging, conditions, differences and the customer's signature. Draft, then signed; a signed record is never edited, and a correction is a new record.
- **Sample handover** (bàn giao tới phòng ban): a received sample handed to one department that tests it. Delivering, then received when the department scans the label.
- **Change request** (yêu cầu thay đổi): a request to change a document whose process is completed, such as an approved result or an issued report<!-- commerce -->, a quotation or an order<!-- /commerce -->. Requested, then approved and applied, or rejected. Approval creates a new version; the signed version stays readable.
- **Task** (nhiệm vụ): work waiting for a department, a role or a person, with a deadline. Statuses: open, assigned, in progress, then done or cancelled. Its **task type** (loại nhiệm vụ) says what creates it and where it goes. Task types include sample collection, sample collection start, department handover, sample receipt, testing, report signing, report delivery, report posting<!-- commerce -->, quotation, quotation follow-up, quotation revision, order confirmation, invoice posting, payment confirmation<!-- /commerce --> and contacting a customer whose e-mail bounced.
- **Machine booking** (lịch đặt máy): one sample test booked for one authorized tester and one interval, on a machine only when its way needs one, with the locations its steps name. Statuses: proposed, scheduled, in progress, done; or cancelled. Bookings of the same method may share one machine interval, called a run (lần chạy máy).
- **Scheduling plan** (kế hoạch lịch thử nghiệm): a department's proposed bookings for its received, not-started sample tests. A proposed booking reserves nothing until the head of department approves it.
- **Plan revision** (phương án xếp lại lịch): a recalculation that moves scheduled bookings, such as when urgent work needs their slots. Proposed, approved by the head of each affected department, then applied. A move that would miss an expected return date is held back until the customer agrees; a push-back of a machine's day is a plan revision too.
- **Reschedule request** (yêu cầu dời lịch): a tester's request, with a reason, to move their scheduled booking; the Lab Head approves or refuses it.
- **Subcontract dispatch** (phiếu gửi thầu phụ): sample tests sent to one subcontractor, with the date sent and the date results are due. Statuses: draft, sent, received; or cancelled before any result.
- **Sample return** (trả mẫu): untested material or a retained sample returned to the customer who asks, recording what, when, by whom and to whom.

<!-- commerce -->
- **Order** (đơn hàng): a customer's order for tests; a draft on the portal is the cart. Statuses: draft, submitted, claimed, confirmed, completed (when its report is issued); or cancelled. Its payment status is not paid, partially paid or paid; an order of a customer allowed credit is On credit.
- **Quotation** (báo giá), number such as `0001 26/BG-VTT`, numbered again each year: the priced offer Sales sends. Statuses: draft, sent, accepted; or declined, expired (payment deadline passed) or revised (replaced by a new version). Paying the advance in full accepts it; there is no customer signature.
- **Payment request** (yêu cầu thanh toán): asks for the advance (tạm ứng) when a quotation is sent, or for the balance (số dư) when the order is confirmed. Open, funded, expired or superseded. It is not an invoice.
- **Invoice** (hóa đơn): advance, final or adjustment invoice, posted when its payment is verified, or for a customer on credit when testing is completed. Draft, not paid, partially paid, in payment, paid; reversed, blocked or cancelled. A posted invoice is never edited; an adjustment invoice (hóa đơn điều chỉnh) corrects it with the difference.
- **Payment** (thanh toán): online through PayOS, by bank transfer or in cash. Pending, then confirmed or rejected; only confirmed payments count, and each gets a receipt (phiếu thu). A pending payment is one Sales recorded that the accountant has not confirmed.
- **Priority request** (yêu cầu ưu tiên): an order whose requested date is earlier than its standard return date. Accepted, it adds the priority surcharge (phụ phí ưu tiên) and makes its tests urgent. Its impact on the schedule is fits the schedule, moves other work, affects other customers or cannot be met.
- **Priority review** (xét duyệt đơn ưu tiên): the Head of Laboratory's approval or refusal of a priority request that moves other work or affects other customers; it waits until decided.
- **Cancellation request** (yêu cầu hủy): a customer's request, with a reason, to cancel a confirmed order or its unfulfillable part. Requested, then accepted, declined or withdrawn. An order has at most one open request.
- **Support request** (yêu cầu hỗ trợ): a conversation between a customer and Sales, optionally about one order. Open, answered, closed.
<!-- /commerce -->

## Main flow

1. **Order.** <!-- commerce -->A customer submits a cart on the portal, or Sales creates the order. A salesperson claims it from the unclaimed queue, gets the Head of Sales's approval when the discount or total is above the thresholds, and sends the quotation with the advance payment request and the agreed pickup day. The customer pays the advance or declines with a reason. Sales confirms the order, which creates and confirms its test request with its samples and sample tests. The balance holds back neither collection nor testing.<!-- /commerce --> Without E-commerce, staff create and confirm the test request directly.
2. **Samples.** Sample delivery staff collect the samples at the customer's site (a collection trip, done on Medilab Mobile) or receive them at the counter. They record the actual samples, conditions and differences, the customer signs the handover record, and the samples are received into the central store. An unusable sample is rejected; an insufficient one goes on hold until more is collected. Staff print the labels and hand each sample to every department that tests it.
3. **Testing tasks.** When a department scans a sample's label, each of its tests there becomes a testing task in the department's queue. The head of department assigns it to an authorized tester, or an authorized tester claims it.
4. **Scheduling.** The department's plan places each received, not-started test in a proposed booking, by priority class (urgent, due soon, normal), then expected return date, then arrival. Once approved, a booking reserves its tester, machine and locations, and the tester is reminded before it starts. When no slot meets the due date, the planning board shows the bottleneck and the ways out: another machine or tester, overtime, marking it urgent, changing the internal due date, or outsourcing.
5. **Results.** The tester runs the booking, saves any files in the sample's folder, enters the result, assesses requested regulation comparisons, then sends and signs it for approval, which finishes the testing task. The head of department approves the result or rejects it with a reason, which opens a new testing task for a retest. A test that cannot be done is cancelled by the head with a reason.
6. **Outsourcing.** When no in-house slot meets the due date, or urgently with a reason, the head of department sends tests to a subcontractor with the same parameter and method in a dispatch. Sample delivery staff carry it, the subcontractor confirms receipt and enters the results, and the head approves them like any result. The customer is neither told nor asked.
7. **Report.** When every sample test of a request is approved or cancelled, the system creates the draft report and a signing task for the Lab Head. The Lab Head reviews the prepared PDF and signs it, or rejects it naming the results to check again. With digital signing on, the PDF is signed through Viettel Sign before the report is issued. Issuing notifies the customer<!-- commerce --> and gives Sales a task to start the delivery<!-- /commerce -->.
8. **Delivery.** The report is delivered by e-mail, in person (sample delivery staff record who collected it and when) or by post (a posting task for sample delivery staff)<!-- commerce -->; Sales starts the delivery<!-- /commerce -->. A recorded delivery marks the report and its request sent to the customer. <!-- commerce -->The issued report reaches the customer only once the order is paid in full, or at once for a customer on credit.<!-- /commerce -->
9. **After the report.** A kept sample is retained for its sample type's retention period, then disposed of by a tester; a sample that is not kept is disposed of after its report.

Signing and changes run through every step. Approving is signing: each document type has an approval chain of levels, each signed by a person holding its role. From the first signature a document is read-only. Until its process is completed a signer may withdraw their signature, once every later signature is withdrawn. After that, a change is a change request signed through the change-request chain of the document type, such as the head of department for a result and the Lab Head for a report.

## Dates and deadlines

- **Requested date** (ngày khách yêu cầu): the date the customer wants results; it promises nothing.
- **Expected return date** (ngày trả kết quả dự kiến): the date the laboratory promises the customer.<!-- commerce --> Only Sales changes it, with the customer's agreement.<!-- /commerce -->
- **Internal due date** (hạn nội bộ): the expected return date minus the safety margin (2 days by default), by which a sample test's result must be submitted. The customer never sees it. The head of department may override it with a reason.
- **Standard turnaround** (thời gian trả kết quả chuẩn): the working days a way of testing's results take from sample receipt.

## Roles

What a person sees and may do follows their permissions. A permission is one action on one document type (read, create, edit, archive, delete, sign, invoice or deliver) on every record, only those of the person's department, only those of their team, or only their own. A role is a set of permissions the administrator gives; a role can also be given until a date, such as to a backup signer. Everyone sees their own tasks and the queues they can claim from.

- **Sample delivery staff** (nhân viên giao nhận mẫu): collect, receive and label samples, hand them to departments, carry dispatches to subcontractors, hand over and post reports, return samples.
- **Tester** (thử nghiệm viên, also lab QA): claims or is assigned testing tasks, books and runs tests, enters and signs results, disposes of samples. Sees samples only by lab code.
- **Head of department** (trưởng phòng): assigns the department's tasks, plans and approves its bookings and plan revisions, approves its results, decides on outsourcing, handles insufficient samples. Has every feature of a tester.
- **Lab Head** (trưởng phòng thí nghiệm, also Head of Laboratory): maintains parameter authorizations, signs test reports, approves reschedule requests and priority reviews, may preempt a booking, reads laboratory-wide statistics, and works as head of department in every department.
- **Administrator** (quản trị viên): holds every permission; maintains master data, people, roles, approval chains, task routing, report templates and settings.
- **Subcontractor**: an outside laboratory's people, who see only their own dispatches and enter results on the portal.

<!-- commerce -->
- **Sales** (nhân viên kinh doanh): claims orders, prepares and sends quotations, confirms orders, follows up customers, starts report deliveries, answers support and cancellation requests, and records cash payments for the accountant to confirm.
- **Head of Sales** (trưởng phòng kinh doanh): sets the quotation approval thresholds and approves quotations above them, allows customers to order on credit, and approves cancelling an order whose samples are collected.
- **Accountant** (kế toán): confirms payments, posts and sends invoices, reconciles each day's PayOS payments, and reads revenue, outstanding and cash-flow reports.
- **Customer** (khách hàng): orders, pays, follows progress and downloads reports on the portal; never uses the assistant.
<!-- /commerce -->

## Words people use

- **Queue** (hàng đợi): the unassigned tasks of a department or role that its people can claim. **Unclaimed** means still in a queue. **Claim** (nhận) takes a task from it; a task already claimed cannot be claimed again.
- **To-do list** (việc cần làm): a person's open tasks, soonest deadline first.
- **Overdue** (quá hạn): a deadline before today, shown red; one due today is yellow. The overview counts what is overdue, due today and due in the next three days.
- **Due soon**: the priority class of a test whose internal due date is within 24 hours by default.
- **Urgent** (khẩn): a test <!-- commerce -->of an accepted priority order, or one <!-- /commerce -->its tester or head marked urgent with a reason. Urgent work is planned first.
- **At risk**: a sample test whose planned finish is after its internal due date, that no free slot lets finish by then, or whose booking overran.
- **Proposed** (đề xuất): a booking or slot the plan suggests; it reserves nothing until approved.
- **Pinned**: a booking the head placed or moved by hand, or one moved by an approved reschedule request; plan revisions do not move it.
- **Missed**: a scheduled booking whose start passed without the tester starting it.
- **Overrun**, past its end: a measurement still running after its booking's end.
- **Preempt** (nhường lịch): the Lab Head cancelling a not-started booking so higher-priority work takes its slot.
- **Push back**: moving the rest of a machine's day later to fit urgent work in, allowed by each affected head.
- **Bottleneck** (điểm nghẽn lịch): why a test has no slot by its due date: no usable machine, the machine's schedule full, a room unavailable or the testers' hours full.
- **Overtime** (làm thêm giờ): planned work outside normal hours the head records for a tester, with a reason.
- **Yêu cầu thử nghiệm** is a test request; **phiếu yêu cầu cấp** is a stock requisition (Inventory). **Phiếu kết quả** is a test report and **kết quả** a result; the Reports app holds analyses, not test reports.
- **Signing** words: duyệt (approve) and ký (sign) are the same act in MediLab; từ chối is to reject, with a reason.

<!-- commerce -->
- **Đơn hàng**: an order. **Giỏ hàng**: the cart. **Báo giá**: a quotation. **Hóa đơn**: an invoice. **Thanh toán**: a payment.
- **Unclaimed** orders wait in the Sales queue, oldest first; the sales pipeline (phễu bán hàng) counts orders by stage: unclaimed, draft, sent and unpaid, accepted, confirmed.
- **On credit** (mua chịu, trả sau): a customer allowed to order without an advance.
- **Outstanding** (công nợ): what customers still owe on posted invoices.
<!-- /commerce -->
