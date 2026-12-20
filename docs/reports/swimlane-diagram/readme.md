# Swimlane diagrams

The swimlane diagrams of the detailed design in the capstone report, two to four per design area. Each diagram follows one flow and its exceptions, with a lane for each person and system that takes part in it.

## Reading a diagram

- A lane is a person or a system, named at its top. A step sits in the lane of whoever takes it.
- A box with a solid line is a step a person takes, and a box with a dashed line is a step a system takes by itself.
- An envelope before a step says the system sends a notification.
- A black dot starts the flow, with what starts it written above it. A ringed dot ends it, with the outcome written below it.
- A circle with a cross hands the flow over to another flow, named below it.
- A diamond is a decision; each line that leaves it is labelled with the answer it follows.
- An arrow that turns back up returns to an earlier step.
- A small arc on a line shows that it crosses another line without joining it.

## Files

- [drawio](drawio): each diagram as a draw.io file, laid out by hand. These are what the pictures are made from.
- [final](final): the picture of each diagram, named with its figure number in the report.
- [build.mjs](build.mjs): the script that writes the pictures.

## Changing a diagram

Open its file in `drawio` with draw.io desktop and change it there, then write the pictures from this folder:

```bash
node build.mjs
```

The build needs Node.js and draw.io desktop, whose path `DRAWIO` can give. It draws each picture as large as a Google Docs image allows, so it stays sharp when zoomed, and gives a picture taller than a page white space at its sides, so the page holds it whole with its caption.

## How the diagrams are laid out

- Black lines on white, at right angles, with no colour and no legend.
- Lines run down and to the side. A line runs up only when it returns to an earlier step.
- A line reaches a box in the middle of a side; a line coming from the right reaches its right side.
- Each answer of a decision leaves it from a side of its own.
- Lines do not cross where the layout allows it, and a crossing that remains carries an arc.
- A label sits on a straight part of its line and covers no other line or box.
- A start dot sits where no line crosses it, and the text of a decision stays inside its diamond.

## Figures

| Figure    | Flow                                                                                   | File                                                                                                                              | Picture                                                                                                                       |
| --------- | -------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------- |
| 4.3.1.2a  | Quotation and order confirmation                                                       | [draw.io](<drawio/Figure 4.3.1.2a Quotation and order confirmation.drawio>)                                                       | [picture](<final/Figure 4.3.1.2a Quotation and order confirmation.png>)                                                       |
| 4.3.1.2b  | Priority order, feasibility check and return date negotiation                          | [draw.io](<drawio/Figure 4.3.1.2b Priority order, feasibility check and return date negotiation.drawio>)                          | [picture](<final/Figure 4.3.1.2b Priority order, feasibility check and return date negotiation.png>)                          |
| 4.3.1.2c  | Quotation approval, revision and expiry exceptions                                     | [draw.io](<drawio/Figure 4.3.1.2c Quotation approval, revision and expiry exceptions.drawio>)                                     | [picture](<final/Figure 4.3.1.2c Quotation approval, revision and expiry exceptions.png>)                                     |
| 4.3.1.2d  | Order cancellation and post-collection approval                                        | [draw.io](<drawio/Figure 4.3.1.2d Order cancellation and post-collection approval.drawio>)                                        | [picture](<final/Figure 4.3.1.2d Order cancellation and post-collection approval.png>)                                        |
| 4.3.2.2a  | Online invoice payment and daily reconciliation                                        | [draw.io](<drawio/Figure 4.3.2.2a Online invoice payment and daily reconciliation.drawio>)                                        | [picture](<final/Figure 4.3.2.2a Online invoice payment and daily reconciliation.png>)                                        |
| 4.3.2.2b  | Offline payment verification, adjustment invoices and payment exceptions               | [draw.io](<drawio/Figure 4.3.2.2b Offline payment verification, adjustment invoices and payment exceptions.drawio>)               | [picture](<final/Figure 4.3.2.2b Offline payment verification, adjustment invoices and payment exceptions.png>)               |
| 4.3.3.2a  | Field pickup, handover record and department receipt                                   | [draw.io](<drawio/Figure 4.3.3.2a Field pickup, handover record and department receipt.drawio>)                                   | [picture](<final/Figure 4.3.3.2a Field pickup, handover record and department receipt.png>)                                   |
| 4.3.3.2b  | Sample reception exceptions and recollection                                           | [draw.io](<drawio/Figure 4.3.3.2b Sample reception exceptions and recollection.drawio>)                                           | [picture](<final/Figure 4.3.3.2b Sample reception exceptions and recollection.png>)                                           |
| 4.3.3.2c  | Sample retention, customer return and controlled disposal                              | [draw.io](<drawio/Figure 4.3.3.2c Sample retention, customer return and controlled disposal.drawio>)                              | [picture](<final/Figure 4.3.3.2c Sample retention, customer return and controlled disposal.png>)                              |
| 4.3.4.2a  | Task assignment, authorization and combined machine booking                            | [draw.io](<drawio/Figure 4.3.4.2a Task assignment, authorization and combined machine booking.drawio>)                            | [picture](<final/Figure 4.3.4.2a Task assignment, authorization and combined machine booking.png>)                            |
| 4.3.4.2b  | Urgent plan revision, hold-back and overrun exceptions                                 | [draw.io](<drawio/Figure 4.3.4.2b Urgent plan revision, hold-back and overrun exceptions.drawio>)                                 | [picture](<final/Figure 4.3.4.2b Urgent plan revision, hold-back and overrun exceptions.png>)                                 |
| 4.3.4.2c  | Machine calibration, downtime and interrupted measurement recovery                     | [draw.io](<drawio/Figure 4.3.4.2c Machine calibration, downtime and interrupted measurement recovery.drawio>)                     | [picture](<final/Figure 4.3.4.2c Machine calibration, downtime and interrupted measurement recovery.png>)                     |
| 4.3.4.2d  | Urgent marking, internal due dates, booking changes and task reassignment              | [draw.io](<drawio/Figure 4.3.4.2d Urgent marking, internal due dates, booking changes and task reassignment.drawio>)              | [picture](<final/Figure 4.3.4.2d Urgent marking, internal due dates, booking changes and task reassignment.png>)              |
| 4.3.5.2a  | Result entry, limits comparison, outlier check and approval                            | [draw.io](<drawio/Figure 4.3.5.2a Result entry, limits comparison, outlier check and approval.drawio>)                            | [picture](<final/Figure 4.3.5.2a Result entry, limits comparison, outlier check and approval.png>)                            |
| 4.3.5.2b  | Result rejection, self-approval escalation and change request exceptions               | [draw.io](<drawio/Figure 4.3.5.2b Result rejection, self-approval escalation and change request exceptions.drawio>)               | [picture](<final/Figure 4.3.5.2b Result rejection, self-approval escalation and change request exceptions.png>)               |
| 4.3.6.2a  | Bilingual report preparation, digital signing and delivery                             | [draw.io](<drawio/Figure 4.3.6.2a Bilingual report preparation, digital signing and delivery.drawio>)                             | [picture](<final/Figure 4.3.6.2a Bilingual report preparation, digital signing and delivery.png>)                             |
| 4.3.6.2b  | Report rejection, signing outage, payment-hold and replacement exceptions              | [draw.io](<drawio/Figure 4.3.6.2b Report rejection, signing outage, payment-hold and replacement exceptions.drawio>)              | [picture](<final/Figure 4.3.6.2b Report rejection, signing outage, payment-hold and replacement exceptions.png>)              |
| 4.3.7.2a  | Sign-in, two-factor authentication, portal sign-up and sample blinding                 | [draw.io](<drawio/Figure 4.3.7.2a Sign-in, two-factor authentication, portal sign-up and sample blinding.drawio>)                 | [picture](<final/Figure 4.3.7.2a Sign-in, two-factor authentication, portal sign-up and sample blinding.png>)                 |
| 4.3.7.2b  | RBAC check, document lock contention, lock expiry and audit archive                    | [draw.io](<drawio/Figure 4.3.7.2b RBAC check, document lock contention, lock expiry and audit archive.drawio>)                    | [picture](<final/Figure 4.3.7.2b RBAC check, document lock contention, lock expiry and audit archive.png>)                    |
| 4.3.8.2a  | Multipart upload, SHA-256 deduplication, conflict copy and folder sync                 | [draw.io](<drawio/Figure 4.3.8.2a Multipart upload, SHA-256 deduplication, conflict copy and folder sync.drawio>)                 | [picture](<final/Figure 4.3.8.2a Multipart upload, SHA-256 deduplication, conflict copy and folder sync.png>)                 |
| 4.3.8.2b  | Online co-editing, file locks, version signing and sync exceptions                     | [draw.io](<drawio/Figure 4.3.8.2b Online co-editing, file locks, version signing and sync exceptions.drawio>)                     | [picture](<final/Figure 4.3.8.2b Online co-editing, file locks, version signing and sync exceptions.png>)                     |
| 4.3.9.2a  | Subcontract dispatch, courier transit and subcontractor portal result                  | [draw.io](<drawio/Figure 4.3.9.2a Subcontract dispatch, courier transit and subcontractor portal result.drawio>)                  | [picture](<final/Figure 4.3.9.2a Subcontract dispatch, courier transit and subcontractor portal result.png>)                  |
| 4.3.9.2b  | Failed subcontract delivery, dispatch cancellation and lapsed accreditation exceptions | [draw.io](<drawio/Figure 4.3.9.2b Failed subcontract delivery, dispatch cancellation and lapsed accreditation exceptions.drawio>) | [picture](<final/Figure 4.3.9.2b Failed subcontract delivery, dispatch cancellation and lapsed accreditation exceptions.png>) |
| 4.3.10.2a | Regulatory catalog crawl, fuzzy matching and staged promotion                          | [draw.io](<drawio/Figure 4.3.10.2a Regulatory catalog crawl, fuzzy matching and staged promotion.drawio>)                         | [picture](<final/Figure 4.3.10.2a Regulatory catalog crawl, fuzzy matching and staged promotion.png>)                         |
| 4.3.10.2b | Onboarding validation, accreditation renewal and template validation exceptions        | [draw.io](<drawio/Figure 4.3.10.2b Onboarding validation, accreditation renewal and template validation exceptions.drawio>)       | [picture](<final/Figure 4.3.10.2b Onboarding validation, accreditation renewal and template validation exceptions.png>)       |
| 4.3.11.2a | Portal support request, sales reply and order feedback                                 | [draw.io](<drawio/Figure 4.3.11.2a Portal support request, sales reply and order feedback.drawio>)                                | [picture](<final/Figure 4.3.11.2a Portal support request, sales reply and order feedback.png>)                                |
| 4.3.11.2b | Multi-channel notification dispatch, SMTP retry and bounced-email recovery             | [draw.io](<drawio/Figure 4.3.11.2b Multi-channel notification dispatch, SMTP retry and bounced-email recovery.drawio>)            | [picture](<final/Figure 4.3.11.2b Multi-channel notification dispatch, SMTP retry and bounced-email recovery.png>)            |
| 4.3.12.2a | Mobile bearer authentication, QR sample scan, field photos and offline handover sync   | [draw.io](<drawio/Figure 4.3.12.2a Mobile bearer authentication, QR sample scan, field photos and offline handover sync.drawio>)  | [picture](<final/Figure 4.3.12.2a Mobile bearer authentication, QR sample scan, field photos and offline handover sync.png>)  |
| 4.3.12.2b | Mobile bench result signing and FCM push delivery with token failure recovery          | [draw.io](<drawio/Figure 4.3.12.2b Mobile bench result signing and FCM push delivery with token failure recovery.drawio>)         | [picture](<final/Figure 4.3.12.2b Mobile bench result signing and FCM push delivery with token failure recovery.png>)         |

## Related documents

- [Activity diagrams](../activity-diagram/readme.md)
- [Class diagrams](../class-diagram/readme.md)
- [State diagrams](../state-diagram/readme.md)
- [Reports](../readme.md)
