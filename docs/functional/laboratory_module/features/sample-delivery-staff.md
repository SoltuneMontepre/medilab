# Features of: Sample delivery staff

Sample delivery staff (nhân viên giao nhận mẫu) collect samples at the customer's site, receive the samples that arrive at the laboratory, hand them over to the departments that test them, carry outsourced samples to subcontractors, hand over and post the reports whose delivery Sales starts, and return the untested sample material customers ask for.

## I. User stories

### Collecting samples

- **US-SD01** As sample delivery staff, I want to see my sample collection tasks on my schedule and to-do list with their time and place, so that I know where to go and when.
- **US-SD02** As sample delivery staff, I want to be reminded before a collection starts, so that I am not late.
- **US-SD03** As sample delivery staff, I want to mark a collection task done when the samples are collected, so that the laboratory expects them.
- **US-SD04** As sample delivery staff, I want to take photos of a sample when I collect or receive it, so that its state is on record.
- **US-SD05** As sample delivery staff, I want the customer to sign a handover record when they hand samples over, so that both sides have proof of what was handed over.
- **US-SD16** As sample delivery staff, I want to start a collection when I leave for the customer's site and confirm when the samples are back at the laboratory, so that everyone sees where the samples are.
- **US-SD17** As sample delivery staff, I want to record each sample's state, number of physical samples, packaging, condition and photos at the customer's site on my phone, so that I enter them once, where I see the sample.
- **US-SD18** As sample delivery staff, I want to show the customer the handover record as it will be issued before they sign, so that they sign what they have read.

### Receiving samples

- **US-SD07** As sample delivery staff, I want to see the samples expected for each test request, so that I know what should arrive.
- **US-SD08** As sample delivery staff, I want to print a label for each sample with its lab code, test request, results due date and a QR code, so that the sample can be identified and scanned without showing the customer.
- **US-SD09** As sample delivery staff, I want to record a sample's receipt with the number of physical samples and their packaging, its condition and where it is stored, so that its state on arrival is on record.
- **US-SD10** As sample delivery staff, I want to record a sample that cannot be tested as unusable, with the reason, so that the system rejects it and nobody works on it.
- **US-SD11** As sample delivery staff, I want to put an insufficient sample on hold and report it to the head of department, so that it can be collected again.
- **US-SD12** As sample delivery staff, I want to hand a received sample over to each department that tests it, so that every department knows it has the sample.
- **US-SD19** As sample delivery staff, I want to hand labelled samples over to a department by scanning their labels on my phone, so that the handover is recorded where the samples change hands.
- **US-SD21** As sample delivery staff, I want a sample that several departments or testing methods test to be split into labelled portions, each with the amount its testing methods need and the tests it is for, so that one container collected at the customer's site reaches every department that tests it.

### Carrying outsourced samples

- **US-SD13** As sample delivery staff, I want to see the dispatches I carry to subcontractors, so that the outsourced samples arrive when expected.

### Delivering reports

- **US-SD14** As sample delivery staff, I want to claim the postal deliveries Sales starts from my task list and record when I posted each report, to record who collected a report in person and when, and to revoke a delivery I recorded by mistake, so that every customer gets their report the way Sales agreed with them and the record says what happened.
- **US-SD20** As sample delivery staff, I want a report I deliver to show as sent to the customer, so that everyone sees which reports reached their customer and which still wait.

### Returning samples

- **US-SD15** As sample delivery staff, I want to return untested sample material to a customer who asks for it and record the return, so that the customer gets back what the laboratory did not use.

## II. Feature details

### 1. Collecting samples (US-SD01 to US-SD05, US-SD16 to US-SD18)

Sample collection tasks follow [SH-10](../../shared.md#sh-10-tasks-and-to-do-list); reminders follow [SH-11](../../shared.md#sh-11-schedules-and-reminders).

| Rule           | Description                                                                                                       |
| -------------- | ----------------------------------------------------------------------------------------------------------------- |
| Scheduled task | Sales schedules a sample collection task on a confirmed order with **Start sample collection**: one task of the order's test request, in the shared queue of sample delivery staff, planned from the appointment Sales agreed with the customer to its end, 60 minutes later by default, at the place Sales entered, by default the customer's address. Before Sales schedules the collection, the web dialog shows the samples and their current statuses. The task note gives whom to contact, the expected samples and, when the balance falls due before or at collection, the amount still due. The claimer's calendar event shows the place and the note and links to the test request. Sample delivery staff are notified that it waits in their queue ([SH-10](../../shared.md#sh-10-tasks-and-to-do-list)) and claim it; one nobody has claimed a day before its appointment is raised with the order's salesperson. The trip ends the task, as [Ending a collection](#1-collecting-samples-us-sd01-to-us-sd05-us-sd16-to-us-sd18) says. An order has at most one open collection task. The administrator routes the Sample collection task type to the role of sample delivery staff. A head of department's request to collect a sample again schedules one too. |
| Travel time | Reserve a configurable travel buffer between collection appointments, 60 minutes by default, when checking whether the staff member can take them: claiming or being assigned a collection closer than the buffer to another of their open collections is refused. |
| Ending a collection | Nobody marks a collection task done by hand, on the web or in Medilab Mobile; neither offers it. **Samples arrived** marks it done: it receives what the signed record lists in good condition and puts the trip's samples that no signed record lists back to expected, to wait for another collection. A trip that only collects the rest of samples handed over short, which are already received, is done once its record is signed. |
| Collection failed | When the customer hands nothing over, such as when nobody is at the site or the samples are not ready, the staff member who claimed the task records **Collection failed** (Không lấy được mẫu) with a reason. It is offered only while the trip has no signed handover record. The trip's samples go back to expected, its draft handover record is deleted, the task is cancelled with the reason, and the order's salesperson is notified to arrange another collection. Cancelling the task in any other way is refused while a signed record lists a sample of the trip that has not arrived. |
| Collection trip | Everything a collection needs is done in [Medilab Mobile](../applications/medilab-mobile.md#collecting-and-receiving-samples-us-sd04-us-sd05-us-sd16-to-us-sd19); the web shows it and offers the same actions on the test request the task opens, to the staff member who claimed it. **Start collection** on the claimed task, pressed when leaving for the site, previews the affected sample codes and statuses on the web. Confirmation sets the request's expected samples to collecting (đang đi lấy mẫu tại khách hàng) and opens the trip's draft handover record, which lists every sample the trip collects for staff to record at the site. **Samples arrived** (mẫu đã về đến đơn vị), pressed back at the laboratory once the handover record is signed, receives every sample the record lists in good condition, with the state, number of physical samples, packaging and condition note the record holds and the storage place staff may enter, and asks for none of them again. The web confirmation shows those signed details and the uncollected samples that will go back to expected. The task opens the trip's handover record before and after the customer signs it, so staff reach the signed record from the task. A sample recorded as unusable at the site is rejected, and an insufficient one is put on hold, when the record is signed. The lists of test requests and samples filter by these statuses. |
| At the site | For each sample collected, staff record its physical state, the number of physical samples handed over, the packaging they come in, chosen from the list of packaging types such as bottle, jar or bag, its condition (good, unusable or insufficient) with a note, and its photos. They see the samples expected with the container and amount each needs, but enter no amount or unit: a sample with too little material is recorded as insufficient. These are the record's actual samples and conditions, the same fields on the web and in Medilab Mobile. Starting the collection lists the trip's samples on its draft record; a sample staff do not record was not handed over, leaves the record when the customer signs it and waits for another collection. |
| Photos | Attach sample photos when collecting or receiving a sample, through the web interface or with the phone's camera. Testers never see them. |
| Sampling location | When a sample is collected or received, the location it was taken from, such as sampling point RO-01, can be chosen from the locations. |
| Handover record | Record the staff member, appointment and collection time, actual samples and their packaging, conditions, differences from the order, the customer's signature and the signature of the staff member who took the samples, applied from their account ([SH-04](../../shared.md#sh-04-signatures-and-digital-signing)). Choosing the request lists its samples still to be handed over, including those a signed record handed over short, even once received; a later record expects only the samples still missing. A sample another draft of the request already lists is not listed again: a record started by hand whose samples another draft lists names that draft, where staff record them, and is not saved. A record that lists no sample is not saved. A record started by hand takes the person filling it in as the staff member who took the samples. Samples are not created from the record. Before the customer signs, staff show them the record as the PDF that will be issued, with what was just recorded; the customer can sign only after reaching its end. A record none of whose samples has a condition yet is not shown: staff are asked to record the samples' condition first. A request can have several collections. Email the signed PDF, which shows both signatures; correct a signed record by a new record, preserving the old one. A correction lists the samples of the record it corrects, filled with what that record holds, and replaces it for them once the customer signs it. While the trip's samples have not arrived, the staff member who took them corrects the trip's record in Medilab Mobile too, and the customer signs the correction there. The signed record shows both signatures and downloads its PDF; nobody changes, replaces or deletes its PDF or signatures. The PDF opens with the laboratory's letterhead and the record's number, lists the samples in a numbered ruled table, and ends with both parties side by side: who handed over and who received, each with their signature. On an installation with ONLYOFFICE it prints from the laboratory's own [handover record template](../../../specs/document-templates.md#handover-record), in the customer's language. |
| Actual samples | Adjust the expected samples calculated from method sampling requirements to what is actually handed over for customer confirmation, including extra samples. Fewer samples wait for another collection or Sales cancels the missing part. The sample warns how many expected samples are still missing, the test request's samples show it, and the lists of test requests and samples filter the samples short. Sales can start another collection for them, which opens a draft handover record without changing the sample's status, and Medilab Mobile records them at the site. A sample with nothing expected, such as one of a request entered without an order or whose methods state no sampling requirement, records no difference: its extra and missing samples stay empty. Testing stays within the agreed scope: extra samples add no test and stay with the sample until the customer asks for them back ([Returning samples](#5-returning-samples-us-sd15)). |

Acceptance criteria:

- A collection task assigned to sample delivery staff appears on their personal schedule and in their to-do list.
- Starting sample collection on a confirmed order queues one unassigned collection task for sample delivery staff and notifies them, and starting it again while that task is open is refused.
- A reminder arrives before the collection starts.
- A collection task created by a request to collect again shows the sample it is for.
- A photo attached at collection appears only to readers who may see the customer's sample name; testers cannot see it.
- Two collection appointments that leave less than the configured travel buffer are not offered as feasible.
- One request can record several collections and their differences from expected samples.
- A handover record that lists no sample is not saved; one started by hand whose samples another draft lists names that draft.
- A sample a signed record handed over short is listed on a new handover record of its request, even once received, expecting only the samples still missing; handing those over clears the shortfall.
- Extra samples recorded at handover add no sample test.
- Signing a handover record stores the customer's signature, the receiving staff member's signature, when it was signed and on which device: the phone on Medilab Mobile, or the browser and its platform on the web. It emails the PDF to the customer.
- Starting a collection sets the expected samples of its request to collecting; a sample the customer brings to the laboratory is never collecting.
- Starting a collection lists every sample of the trip on its draft handover record, also on a draft the staff member already had for the request.
- The test request a collection task opens offers the staff member who claimed it **Start collection**, the handover record and **Samples arrived**, and offers them to nobody else.
- A collection task offers no way to mark it done by hand, on the web or in Medilab Mobile, and marking it done through any call is refused; **Samples arrived** marks it done and puts the trip's samples that no signed record lists back to expected.
- **Collection failed** needs a reason and is offered only while the trip has no signed handover record; it puts the trip's samples back to expected, deletes its draft record, cancels the task with the reason and notifies the order's salesperson.
- The collection task opens its trip's handover record while it is a draft and once it is signed.
- At the site and at the counter, staff enter the number of physical samples and choose their packaging from the list; nobody types an amount or a unit.
- A correction of a signed record lists its samples with what it holds, and once signed replaces it for them; the corrected record is kept.
- Confirming the arrival before the handover record is signed is refused; after it, the samples the record lists in good condition are received with the record's state, number of physical samples, packaging and condition, and no receipt form asks for them again.
- A sample recorded as unusable at the site is rejected when the record is signed, and an insufficient one is on hold; neither is received on arrival.
- Starting a collection lists the trip's samples on its draft record; a sample left unrecorded is not on the signed record and is expected again once the samples arrive.
- The customer cannot sign before the record's PDF has been shown to its end, and the PDF signed is the one shown.
- Only the staff member who took the samples has the customer sign, after confirming with their authenticator code; a good code goes on to the customer's signature without pressing **Have the Customer Sign** again.
- **Have the Customer Sign** shows on every saved draft record; with no sample recorded it says to add the samples first.
- A record started by hand for a request whose samples another draft lists shows none of them and names that draft.
- The customer signs a handover record only once its test request is confirmed; until then the record says so and offers no signing, on the web or in Medilab Mobile.
- A signed handover record cannot be edited, and its PDF and signatures cannot be changed, replaced or deleted.

### 2. Receiving samples (US-SD07 to US-SD12, US-SD19, US-SD21)

Follows the reception rules and the sample lifecycle in the [Laboratory overview](../overview.md#reception).

| Rule          | Description                                                                                                                  |
| ------------- | ---------------------------------------------------------------------------------------------------------------------------- |
| Test request | With E-commerce, every test request comes from an order sales confirmed ([Sales, Confirmation](../../ecommerce_module/features/sales.md#4-confirmation-us-s12-us-s15)), and nobody creates one without an order. A customer who brings samples to the laboratory goes through sales first. The system confirms the request, while the order tracks its payment or `On credit` status; sample delivery staff do not confirm it. They receive its samples once the request is confirmed and the order has no payment hold; until then the samples wait at reception. Without E-commerce, sample delivery staff create the request, its samples and their ways directly and confirm it. Once a collection is scheduled, the test request shows its appointment, address, collector and the contact to reach, and opens its collection task. |
| Identification QR | Use only the sample's QR for identification and handover; test requests and handover documents have no separate identification QR. |
| Return estimate | The test request shows the estimated return date of its samples and parameters. |
| Label         | The label shows the lab code, the test request's code, the date results are due and a QR code of the lab code, and nothing about the customer. The lab code runs across the top in the largest type, over the QR code beside the request code and the due date; every text fits the 50 × 30 mm label. Labels are printed from the web interface, on the computer the label printer is connected to, and only for a received sample. A split sample's label is followed by one label for each portion, showing the portion's code in place of the lab code and its department under the due date, in smaller type on at most two lines, which break at spaces and after hyphens. A longer department name ends with "…" after the last word or hyphenated part that fits, and a single word too long for a line is cut with "…". |
| Portions | Collection takes the sample as the customer hands it over, such as one 1000 mL bottle for two parameters, and the laboratory splits it. Printing the label of a sample for the first time splits it into portions (phần mẫu) when its tests need more than one: one for each department that tests it and each container type and preservation condition its testing methods in that department need, grouped as for the [expected samples](../overview.md#reception). A test accepted on a subcontracted way goes to the department of the default way, which outsources it, and is sized by the testing method the customer accepted. A portion's amount is what those methods' sampling requirements for the sample type add up to when the label is first printed; a later change to a requirement leaves the portion's amount, container type and preservation condition as they were. A method without a requirement gives a portion without an amount. A portion's code is the lab code followed by its number, such as PTN.26.12.0001-1, and it lists the sample tests it is for; a test cancelled afterwards is no longer listed. Portions stay part of the sample, whose tests, results and report do not change. A sample is split only when its label is first printed: a reprint splits nothing, so a sample labelled before portions existed is never split, and a test routed to a department afterwards is left out of the portions. |
| Receipt       | Staff first decide the sample's condition: good, unusable or insufficient; left empty it is good. Receipt of a sample in good condition records when and by whom it was received, its physical state (solid, liquid, gas or semi-solid), the number of physical samples received, which is the number the request expects when left empty, and their packaging, chosen from the list of packaging types, its condition note and where it is stored; a sample without a physical state cannot be received. The system rejects an unusable sample; an insufficient one is put on hold. A sample the customer brings is received this way at the counter — confirming a drop-off order creates a Sample reception task in the queue of the sample delivery staff role named in the Laboratory settings (due 24 hours later, closed once no sample of the request is expected) and notifies them, changing the order to pickup before collection starts cancels that task and changing it back creates it again, and receiving an unsigned sample at the counter fills in the draft handover record that already lists it, or adds it pre-filled to a draft of the person who received it, for the customer to sign; one collected at the customer's site is received by **Samples arrived** ([Collecting samples](#1-collecting-samples-us-sd01-to-us-sd05-us-sd16-to-us-sd18)). A received sample waits in the central store, where staff may name its storage place. |
| Testing tasks | A testing task for each of a sample's tests enters the queue of the department that does the work when that department scans the sample's label. |
| Handover to departments | Receiving a sample hands it to nobody. Staff hand labelled, received samples over to a department that tests them (bàn giao tới phòng ban), and a sample tested by two departments needs one handover to each. In Medilab Mobile they scan the labels: each scanned sample or portion joins the group of every department it can still go to, a portion only its own department's, and each group has its own button to hand its samples over to that department, so a sample only one department tests needs no choice. The label of a split sample, or of an unsplit sample two departments test, is listed under each department it can still go to and stays listed for the others after one handover. Handing a portion over to another department is refused. On the web, the Samples tab of the collection task and the Hand Over tab of the department handover task are a table of the trip's samples with the departments each goes to, and the sample's status, each status in its own colour, with the button for the step it needs in the row (printing its label, attaching it, handing it over); a bulk button for each step, shown only while a sample waits for it, acts on all the samples waiting for it, and each row has the same buttons for its sample. Attaching a label records when staff confirmed it is on the sample, and a handover from that table needs it. Each row names every department of the sample. Staff who handed a sample over wrongly take the handovers back while no department has received them; the sample is then handed over again, the department's receipt task is cancelled, the take-back is kept in the audit trail, and the request gets a department handover task again. A handover a department received stays. The department handover task starts by itself when its assignee prints a label, marks one attached or hands a sample over, so nobody presses **Start** first. From the list of samples, staff select samples and press **Hand Over**: they review the labels, print them, confirm they are attached and confirm the handover, which hands each sample over to every department that still tests it, so a selection of samples for different departments needs no grouping. The sample's **Hand Over** is not offered once it has no department left to go to, and **Hand Over** on selected samples is refused before a department is chosen, naming the samples that have no department left, in the words Medilab Mobile uses for them, or the samples whose label cannot be printed yet. A handover is delivering until the department records when and by whom it received the sample, then received; the department scans the sample's label or the label of its own portion. The list of handovers shows both statuses, and a head of department sees only their department's handovers. Cancelling the sample or its test request leaves each handover's status unchanged. |
| Handover task | Receiving samples of a test request, at the counter or by **Samples arrived**, gives the person who received them one Department handover task (bàn giao tới phòng ban) on the request, due 4 hours later by default. It opens the request's received samples still to hand over, where staff hand them over; it is done once each is handed over to every department that tests it, and cancelled with the request. The administrator may route the task type to the role of sample delivery staff instead. |

Acceptance criteria:

- The samples of a test request are received only once the request is confirmed and any order payment hold is cleared; receiving, rejecting or holding a sample of a draft request is refused, as is receiving more of it or its arrival. Until then the sample says why and offers no Receive, Reject, Put On Hold or Receive More, and its collection offers no Samples Arrived, on the web or in Medilab Mobile.
- With E-commerce, the test request list offers no way to create a test request, and creating one without an order is refused for every role.
- With E-commerce, a test request has no Confirm action for anyone.
- A test request's code cannot be changed, and neither can its customer or request date once it is confirmed or comes from an order.
- The customer signs for each sample before its label is printed. **Print Labels** shows on the request, and **Print Label** on the sample, once a sample is received and signed for; until then the received sample asks for the signature. For a request delivered in several collections, it prints the samples already covered by a signed handover record. When none has been signed for, staff see a message to obtain the signature.
- A sample's label shows its lab code, test request code, results due date and QR code, but not the customer or the customer's name for the sample.
- Recording the receipt of a sample in good condition sets it to received and creates no handover and no testing task; an unusable or insufficient sample is never received first.
- Printing the label of a sample that is expected or collecting is refused.
- Handing over a sample that has no printed label, or to a department that tests none of its parameters, is refused.
- On the web, a sample already handed over to one of the two departments that test it offers only the other, already filled in.
- On the web, a sample handed over to every department that tests it offers no **Hand Over**; selecting it in the list and pressing **Hand Over** is refused, naming it, and so are selected samples whose label cannot be printed yet, named together.
- A portion's label shows a long department name on at most two lines inside the 50 × 30 mm label, ending with "…" after the last word that fits; a hyphenated name breaks after its hyphen, and a single word too long for a line is cut with "…".
- In Medilab Mobile, scanning the label of a sample one department tests lists it under that department's button; scanning a portion lists it only under its own department's.
- Handing a portion over to another department is refused and hands nothing over; scanning two portions of one department hands their sample over to it once.
- A handover is delivering until its department records the receipt; the first receipt sets the sample to in department.
- Receiving a sample gives the person who received it one Department handover task on its request, which opens the request's samples still to hand over and is done once the last of them is handed over.
- A rejected sample keeps its condition note and gets no testing tasks.
- On the web, **Receive More** on a held sample asks for the total count, packaging, storage place and confirmation that the sample is now sufficient for testing before it records receipt.
- A sample received again after a failed subcontract delivery keeps its sample tests and testing tasks and gets no new ones.
- An insufficient sample is on hold, and its head of department is told.
- A sample tested by two departments is handed over twice, shows both handovers and which department has received it.
- Printing the label of a sample tested by two departments, collected as one container, splits it into two portions, each with its department, the amount its testing methods need and the tests it is for, and prints a label for each. Printing it again adds no portion, and reprinting the label of a sample labelled before it was split, or whose tests were routed to another department after its first print, splits nothing.
- A sample whose tests all share one portion is not split, such as two tests of one department whose testing methods form one sampling group.
- A test accepted on a subcontracted way is in the portion of the department that outsources it, sized by the testing method the customer accepted.
- A test cancelled after the split no longer shows on its portion, its label or in Medilab Mobile.
- A department receives a split sample by scanning the label of its own portion; scanning the portion of another department is refused.
- Scanning identifies the individual sample; the test request and handover document do not add another identification QR.

### 3. Carrying outsourced samples (US-SD13)

| Rule     | Description                                                                                                     |
| -------- | --------------------------------------------------------------------------------------------------------------- |
| Carrier  | A dispatch is carried by sample delivery staff or by a delivery service, as recorded on it when it is carried. Creating a draft dispatch opens a carry task in the sample delivery staff role's queue and notifies its holders, except the person whose action created it; claiming the task sets the claimer as the dispatch's sample delivery staff, and the head choosing sample delivery staff on the draft dispatch assigns the task to them and notifies them. They hand it over from the task or their list of dispatches to carry, on the web or in [Medilab Mobile](../applications/medilab-mobile.md#carrying-dispatches-and-delivering-reports-us-sd13-us-sd14-us-sd20): the dispatch is sent once they take it (which marks the task done), and when they hand it to a delivery service they record the service and its tracking number. The head can also send it. Cancelling a draft dispatch cancels its carry task. A failed delivery is recorded by its sample delivery staff or by the head with its reason; the sent dispatch is cancelled, the heads of the departments testing it are notified, and the same sample is requested again through WF-02 Sample reception and handover. Only people holding the sample delivery staff role, which the administrator names in the Laboratory settings, can be chosen. Naming that role also routes the Carry subcontract dispatch and Sample reception task types to it, unless the administrator routed a task type elsewhere. |

Acceptance criteria:

- A dispatch assigned to sample delivery staff appears in their list of dispatches to carry, with the subcontractor and the date sent; they never read the subcontractor's report and see neither the Subcontract Dispatches nor the Outsourcing Schedule menu.
- A draft dispatch shows the day it was made as its date sent and the date the results are expected back, the date sent plus the longest turnaround of its ways of testing; both can be changed until it is sent, and the expected date follows a change of the date sent or of the sample tests unless it was entered.
- Only people holding the role named in the Laboratory settings are offered to take a dispatch, and choosing anyone else is refused; with no role named, nobody is.
- Only the sample delivery staff of a draft dispatch see the action to hand it over, once nothing but its carrier stops it being sent; handing it to a delivery service without a tracking number is refused.
- Recording a failed delivery without a reason is refused; the dispatch is cancelled and its sample tests stay outsourced.

### 4. Delivering reports (US-SD14, US-SD20)

Follows [Reports and change requests](../overview.md#reports-and-change-requests). With E-commerce, Sales starts every delivery ([Report delivery](../../ecommerce_module/features/sales.md#8-report-delivery-us-s28)); the laboratory only tests, issues the report and notifies Sales. Posting tasks follow [SH-10](../../shared.md#sh-10-tasks-and-to-do-list).

| Rule     | Description                                                                                                         |
| -------- | ------------------------------------------------------------------------------------------------------------------- |
| Waiting  | The reports whose in-person or postal delivery Sales started and that are not yet sent are listed under **Reports to Deliver** with their delivery method, note, recipient, the pickup appointment of an in-person delivery and who claimed a posting task. An issued report whose delivery Sales has not started is not listed, and the laboratory cannot start it. A report pending digital signing remains unissued and can be started only after its signed PDF is stored and the report is issued. |
| In person | The customer collects the report at the laboratory; there is no task. A pickup appointment Sales set notifies the staff who may deliver reports when the delivery is started and reminds them 24 hours before it. |
| Posting task | Starting a postal delivery creates one posting task of the report in the shared queue of sample delivery staff, due 24 elapsed hours later, and notifies the role holders; its note gives the recipient, their phone and the postal address. The administrator routes the Report posting task type to the role of sample delivery staff. The staff member who claims it posts the report and records it; nobody else records it. Recording the delivery marks the task done; a report replaced before it is sent cancels it. |
| Delivery | **Record Delivery** opens a confirmation that states what it does before anything is saved. Staff enter who received the report, the receiving contact's name by default, and when it was handed over or posted, now by default; neither can be left empty, and the time cannot be in the future or before the report was issued. They are recorded as who delivered it. Staff record it on the web or in [Medilab Mobile](../applications/medilab-mobile.md#carrying-dispatches-and-delivering-reports-us-sd13-us-sd14-us-sd20), where the posting task opens the report's delivery. An e-mail delivery is not recorded here: Sales starting it e-mails the PDF and records it. |
| Sent | Recording the delivery, by any method, sets the report and its test request to **Sent to Customer** (Đã gửi khách hàng) and takes the report off the waiting list. A request whose report is issued and not yet sent shows **Reported** (Đã phát hành phiếu). The customer downloading the report in the portal does not mark it sent. |
| Revoke | A person can revoke what they did until someone else acts on it. The person who recorded a delivery revokes it with **Revoke Delivery** on the report, which sets the report back to Issued, its test request back to Reported and the report back on the waiting list, and clears who received it and when; a revoked postal delivery goes back to the staff member who claimed its posting task. Nobody else can. A next step that builds on the delivery ends the revoke: a change request raised on the report, or its replacement issued. An email delivery cannot be revoked, because the email has reached its recipient. The audit trail keeps the recorded and the revoked delivery. |
| Without E-commerce | Without Sales, the staff who may deliver reports start each delivery themselves from the report, as Sales does, and the delivery task of an issued report goes to the role the administrator routes the Report delivery task type to. |
| Replacement | A replacement report is delivered through its own start and recording. Issuing it marks the earlier report replaced, sent or not, and returns the request to Reported until the replacement is sent. The replaced report keeps when and by whom it was delivered. |

Acceptance criteria:

- Starting an in-person or postal delivery lists the report under Reports to Deliver until its delivery is recorded; an issued report whose delivery Sales has not started is not listed, and a digital-signing failure leaves the report outside that list.
- With E-commerce, sample delivery staff cannot start a delivery.
- Only a postal delivery creates a task, in the queue of sample delivery staff; it is done when its delivery is recorded.
- Only the staff member who claimed the posting task records its delivery.
- **Record Delivery** opens a confirmation; closing it records nothing.
- Recording a delivery stores when, by whom and who received the report.
- Recording a delivery without who received it, or dated in the future or before the report was issued, is refused.
- A report not yet issued cannot be delivered.
- Recording an in-person or postal delivery sends no email.
- Recording a delivery needs the permission to deliver reports; a person without it cannot.
- Recording a delivery in person or by post sets the report and its test request to Sent to Customer, and the report leaves the list waiting for delivery.
- A report already sent cannot be delivered again.
- The person who recorded a delivery revokes it: the report is Issued and waits for delivery again, and its request is Reported. Anyone else revoking it, or revoking it after a change request was raised on the report, after its replacement was issued or after an email delivery, is refused, and the action is hidden from them.
- Downloading the report in the customer portal leaves it Issued.
- Issuing a replacement for a sent report sets the old report to Replaced, keeping its delivery time, and the request back to Reported until the replacement's delivery is recorded.
- A sent report stays downloadable in the customer portal and its verification page shows it as issued.

### 5. Returning samples (US-SD15)

| Rule     | Description |
| -------- | ----------- |
| Returned | Extra samples, which testing never uses, and a retained sample once its retention period is over. |
| When     | Only when the customer asks: at the counter when they collect the report in person, or at a separate pickup. |
| Record   | A return records what was returned, when, by whom and to whom. Returning extra samples does not change the sample's state; returning a retained sample after its retention period ends it as returned instead of disposed. |
| Not asked for | What nobody asks for is disposed of with the sample under its retention rules. |

Acceptance criteria:

- A retained sample cannot be returned before its retention period ends.
- A return stores what was returned, when, by whom and to whom.
- Returning extra samples leaves the sample's state unchanged; returning a retained sample ends it as returned.

## III. Related documents

- [Laboratory overview](../overview.md)
- [Head of department](head-of-department.md)
- [Shared technical features](../../shared.md)
