# Sequence diagrams

The sequence diagrams of the detailed design in the capstone report, one per design area. Each follows the flow of [Business flows](../../functional/business-flows.md) it names.

## Reading a diagram

- A stick figure is a person and a box is a system. MediLab is one box: its models and controllers are not shown.
- A solid arrow is an action, named by what is done. A dashed arrow is what comes back or is sent on.
- The database arrows say what is saved or looked for, never how.

## Files

- [final](final): the picture of each diagram, named with its figure number in the report.
- [mermaid.json](mermaid.json): the black-and-white theme of the pictures.

## Changing a diagram

Edit its Mermaid block here, then write the pictures from this folder:

```bash
npx -y @mermaid-js/mermaid-cli -i readme.md -o final/sequence.png -c mermaid.json -b white -s 2
```

`mermaid.json` draws them in black and white.

The command numbers the pictures in the order of the diagrams below; rename each to its figure.

## Figure 4.3.1.2 Quotation and order management

WF-01 Order to confirmed test request.

```mermaid
sequenceDiagram
    actor C as Customer
    actor S as Sales
    actor H as Head of Sales
    participant M as MediLab
    participant P as PayOS
    participant D as Database

    C->>M: Submit the cart
    M->>D: Save the order
    M-->>C: Confirm the order was received
    S->>M: Claim the order
    S->>M: Prepare the quotation
    M->>D: Save the quotation
    opt Discount or total above the approval threshold
        S->>M: Request approval
        M-->>H: Ask for approval
        H->>M: Approve the quotation
    end
    S->>M: Send the quotation
    M-->>C: Send the quotation with the advance payment request
    alt Customer declines
        C->>M: Decline with a reason
        M-->>S: Show the reason
        S->>M: Revise the quotation and send the new version
    else Customer accepts
        C->>M: Accept the quotation
        C->>P: Pay the advance
        P->>M: Report the payment
        M->>D: Save the payment and post its invoice
        S->>M: Confirm the order
        M->>D: Save the confirmed order and its test request
        M-->>C: Tell the customer to hand over the samples
    end
```

## Figure 4.3.2.2 Invoicing and payment collection

SF-01 Invoicing and payment collection.

```mermaid
sequenceDiagram
    actor C as Customer
    actor A as Accountant
    participant M as MediLab
    participant P as PayOS
    participant D as Database

    M-->>C: Send the balance payment request
    C->>M: Choose to pay online
    M->>P: Ask for a payment code
    P-->>M: Return the payment code
    M-->>C: Show the payment code
    C->>P: Pay by bank transfer
    P->>M: Report the payment
    M->>D: Look for a payment with the same reference
    alt Payment already recorded
        M-->>P: Acknowledge without recording it again
    else New payment
        M->>D: Save the payment and post its invoice
        M-->>P: Acknowledge
        M-->>C: Send the receipt
    end

    Note over C,D: End of the day
    A->>M: Reconcile the online payments of the day
    M->>P: Ask for the transactions of the day
    P-->>M: Return the transactions
    M->>D: Look for the payment of each transaction
    M-->>A: Show the transactions without a payment
    opt A transaction has no payment
        A->>M: Create the missing payment
        M->>D: Save the payment
    end
    A->>M: Lock the day
    M->>D: Save the day as locked
```

## Figure 4.3.3.2 Sample reception, custody and retention

WF-02 Sample reception and handover.

```mermaid
sequenceDiagram
    actor C as Customer
    actor S as Sample delivery staff
    actor H as Head of department
    participant M as MediLab
    participant D as Database

    C->>S: Hand over the samples
    S->>M: Record the actual samples and their condition
    alt Unusable sample
        S->>M: Reject the sample with a condition note
        M->>D: Save the sample as rejected
    else Insufficient sample
        S->>M: Put the sample on hold
        M->>D: Save the sample as on hold
        H->>M: Ask for more sample
        M-->>S: Request another collection
    else Good sample
        S->>M: Record the receipt
        C->>M: Sign the handover record
        M->>D: Save the signed handover record
        S->>M: Print the sample labels
        S->>H: Hand the labelled samples to the department
        H->>M: Scan the sample label
        M->>D: Look for the department of the person who scanned
        M->>D: Save the department receipt and its testing tasks
        M-->>H: Show the testing tasks in the department queue
    end
```

## Figure 4.3.4.2 Testing assignment and scheduling

WF-03 Testing assignment and scheduling, with the machine downtime of SF-05 Machine calibration and unavailability.

```mermaid
sequenceDiagram
    actor A as Administrator
    actor H as Head of department
    actor T as Tester
    participant M as MediLab
    participant D as Database

    alt Head assigns the task
        H->>M: Assign the task to a tester
        M-->>T: Notify the tester
    else Tester claims the task
        T->>M: Claim the task
    end
    M->>D: Look for the tester's authorization for the parameter
    M->>D: Save the test as assigned
    M->>D: Look for a free tester, rooms and fit machine before the due date
    alt A slot is found
        M-->>H: Propose the booking
        H->>M: Approve the booking
        M->>D: Save the booking and reserve the tester, rooms and machine
        M-->>T: Notify the tester of the booking
    else No slot before the due date
        M-->>H: Warn that the due date is at risk
        H->>M: Record overtime, change the date or outsource the test
    end

    Note over A,D: A machine breaks down or loses its calibration
    A->>M: Record the machine downtime
    M->>D: Look for another machine with the same method
    M->>D: Move the bookings not yet started
    M-->>T: Send the revised schedule
    M-->>H: Send the revised schedule and the work left unplaced
```

## Figure 4.3.5.2 Result entry, approval and change request

WF-04 Result entry and approval, with the correction of SF-03 Change request on a signed document.

```mermaid
sequenceDiagram
    actor T as Tester
    actor H as Head of department
    participant M as MediLab
    participant D as Database

    T->>M: Enter the result
    opt Regulation comparison requested
        M->>D: Look for the regulation limit
        M-->>T: Show the limit
        T->>M: Assess the result against the limit
    end
    M->>D: Look for earlier results of the parameter
    opt Result is unusual
        M-->>T: Warn about the unusual result
    end
    T->>M: Send and sign the result
    M->>D: Save the signed result
    M-->>H: Ask for approval
    alt Head rejects
        H->>M: Reject the result with a reason
        M->>D: Save the result as rejected
        M-->>T: Open a new testing task for the retest
    else Head approves
        H->>M: Approve and sign the result
        M->>D: Save the result as approved
    end

    Note over T,D: Correction of an approved result
    T->>M: Raise a change request with a reason
    M-->>H: Ask for approval
    H->>M: Approve the change request
    M->>D: Save the new result version and keep the old one
```

## Figure 4.3.6.2 Report preparation and digital signing

WF-06 Report signing, release and delivery.

```mermaid
sequenceDiagram
    actor L as Lab head
    actor H as Head of department
    actor C as Customer
    participant M as MediLab
    participant O as ONLYOFFICE
    participant V as Viettel Sign
    participant D as Database

    Note over M: Every test of the request is approved or cancelled
    M->>D: Look for the approved results and the report template
    M->>O: Convert the filled report to PDF
    O-->>M: Return the PDF
    M->>D: Save the PDF with its reserved number
    M-->>L: Ask to review the report
    L->>M: Review the PDF and its results
    alt Lab head rejects
        L->>M: Reject naming the results and a reason
        M-->>H: Return the named results for approval
    else Lab head approves
        L->>M: Approve the report
        M->>D: Save the approval
        opt Digital signing enabled
            M->>V: Sign the PDF
            V-->>M: Return the signed PDF
        end
        break Viettel Sign unavailable
            M->>D: Keep the approval and leave the report unissued
            M->>V: Sign the same PDF again later
        end
        M->>D: Save the report as issued
        M-->>C: Notify that the report is ready
        C->>M: Download the report
    end
```

## Figure 4.3.7.2 Permissions, document locking and audit

SH-05 Audit trail and SH-06 Locking of documents in use of [Shared technical features](../../functional/shared.md).

```mermaid
sequenceDiagram
    actor A as User A
    actor B as User B
    participant M as MediLab
    participant D as Database

    A->>M: Open a document to edit
    M->>D: Look for the user's permissions
    alt Not allowed
        M-->>A: Refuse access
    else Allowed
        M->>D: Save the lock on the document
        M-->>A: Open the document for editing
        opt User B opens the same document
            B->>M: Open the document to edit
            M->>D: Look for a lock on the document
            M-->>B: Show it read-only, locked by User A
            B->>M: Ask to be notified when it is free
        end
        A->>M: Save the changes
        M->>D: Save the document and its audit entry
        M->>D: Release the lock
        M-->>B: Notify that the document is free
    end
```

## Figure 4.3.8.2 Inventory receipt, preparation and costing

[Inventory module](../../functional/inventory_module/overview.md).

```mermaid
sequenceDiagram
    actor S as Storekeeper
    actor T as Tester
    participant M as MediLab
    participant D as Database

    S->>M: Receive the shipment with its lot and expiry date
    M->>D: Save the lot in the central store
    S->>M: Issue stock to the department store
    M->>D: Move the stock to the department store
    alt Prepare a solution
        T->>M: Prepare a solution from a recipe
        M->>D: Look for the amounts of the recipe
        M->>D: Deduct the chemicals and save the prepared solution
    else Use a chemical in a test
        T->>M: Enter a result and scan the containers used
        M->>D: Deduct the amount used
    end
    M->>D: Look for the unit cost of the stock used
    M->>D: Save the charge to the cost centre and its budget
```

## Figure 4.3.9.2 Laboratory file upload, conflict and sync

The file paths of WF-04 Result entry and approval.

```mermaid
sequenceDiagram
    actor T as Tester
    participant S as Medilab Sync
    participant M as MediLab
    participant F as File storage
    participant D as Database
    participant O as Colleague's Medilab Sync

    T->>S: Save a result file in the sample folder
    S->>S: Check the sync rules of the folder
    S->>M: Announce the upload
    M-->>S: Say where to upload
    opt File content not stored yet
        S->>F: Upload the file
    end
    S->>M: Finish the upload
    M->>D: Look for the current version of the file
    alt Based on the current version
        M->>D: Save the new current version
        M-->>S: Confirm the new version
    else A colleague changed the file first
        M->>D: Save the upload as a conflict version
        M-->>S: Report the conflict
        S-->>T: Keep a backup and take the server's version
    end
    O->>M: Ask for the changes of the folder
    M-->>O: Return the new version
    O->>F: Download the new version
```

## Related documents

- [Business flows](../../functional/business-flows.md)
- [Reports](../readme.md)
