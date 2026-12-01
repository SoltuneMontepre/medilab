# Sequence diagrams

The sequence diagrams of the detailed design in the capstone report, one per design area. Each shows only the functions the report lists in its functional requirements.

## Reading a diagram

- A stick figure is a person and a box is a system. MediLab is one box: its models and controllers are not shown.
- A solid arrow is an action, named by what is done. A dashed arrow is what comes back or is sent on.
- The database arrows say what is saved or looked for, never how.
- A bar on a lifeline shows when that system is working.

## Files

- [final](final): the picture of each diagram, named with its figure number in the report.
- [mermaid.json](mermaid.json): the black-and-white theme of the pictures.
- [build.mjs](build.mjs): the script that writes the pictures.
- [picture.mjs](picture.mjs): the step that turns a drawing into a picture, shared with the state diagrams.

## Changing a diagram

Edit its Mermaid block here, then write the pictures from this folder:

```bash
node build.mjs
```

The build draws each diagram with Mermaid, lengthens the arrows so they touch the bars, keeps the labels clear of the lines and names each picture after its heading. It needs Node.js and a Chromium browser, whose path `BROWSER` can give.

## Figure 4.3.1.2 Quotation and order management

```mermaid
sequenceDiagram
    actor C as Customer
    actor S as Sales
    participant M as MediLab
    participant P as PayOS
    participant D as Database

    C->>+M: Submit the cart
    M->>+D: Save the order
    deactivate D
    M-->>-C: Confirm the order was received
    S->>+M: Claim the order
    M->>+D: Save the salesperson of the order
    deactivate D
    M-->>-S: Show the order as claimed
    S->>+M: Prepare the quotation
    M->>+D: Look for the catalog prices
    D-->>-M: Return the prices
    M-->>-S: Show the priced quotation
    S->>+M: Send the quotation with its discount and advance
    M->>+D: Save the quotation
    deactivate D
    M-->>-C: Send the quotation
    alt Customer declines
        C->>+M: Decline with a reason
        M-->>-S: Show the reason
        S->>+M: Revise the quotation and send the new version
        M->>+D: Save the new version and mark the old one replaced
        deactivate D
        M-->>-C: Send the new version
    else Customer accepts
        C->>+P: Pay the advance
        P->>+M: Report the payment
        deactivate P
        M->>+D: Save the payment and post its invoice
        deactivate D
        M-->>-S: Show the advance as paid
        S->>+M: Confirm the order
        M->>+D: Save the confirmed order and its test request
        deactivate D
        M-->>-C: Tell the customer the order is confirmed
    end
```

## Figure 4.3.2.2 Invoicing and payment collection

```mermaid
sequenceDiagram
    actor C as Customer
    actor A as Accountant
    participant M as MediLab
    participant P as PayOS
    participant D as Database

    C->>+M: Choose to pay an invoice online
    M->>+P: Ask for a payment code
    P-->>-M: Return the payment code
    M-->>-C: Show the payment code
    C->>+P: Pay by bank transfer
    P->>+M: Report the payment
    M->>M: Check that the report comes from PayOS
    M->>+D: Look for a payment with the same reference
    D-->>-M: Return the payment found
    alt Payment already recorded
        M-->>P: Acknowledge without recording it again
    else New payment
        M->>+D: Save the payment against the invoice
        deactivate D
        M-->>P: Acknowledge
        M-->>C: Send the receipt
    end
    deactivate M
    deactivate P
    A->>+M: Open the reconciliation of the day
    M->>+P: Ask for the transfers of the day
    P-->>-M: Return the transfers
    M->>+D: Look for the payment of each transfer
    D-->>-M: Return the payments
    M-->>-A: Show the matched and unmatched transfers
    opt A transfer does not match
        A->>+M: Resolve the difference
        M->>+D: Save the resolution
        deactivate D
        deactivate M
    end
    A->>+M: Lock the day
    M->>+D: Save the day as locked
    deactivate D
    M-->>-A: Show the day as locked
```

## Figure 4.3.3.2 Sample reception, custody and retention

```mermaid
sequenceDiagram
    actor C as Customer
    actor S as Sample delivery staff
    actor H as Head of department
    participant M as MediLab
    participant D as Database

    C->>S: Hand over the samples
    S->>+M: Record the quantities, condition and photos
    C->>M: Sign the handover record
    M->>+D: Save the signed handover record
    deactivate D
    M-->>-S: Show the handover record as signed
    alt Unusable sample
        S->>+M: Reject the sample
        M->>+D: Save the sample as rejected
        deactivate D
        deactivate M
    else Insufficient sample
        S->>+M: Put the sample on hold
        M->>+D: Save the sample as on hold
        deactivate D
        M-->>-H: Notify that more sample is needed
        H->>+M: Ask to collect the sample again
        M-->>-S: Request another collection
    else Good sample
        S->>+M: Receive the sample
        M->>+D: Save the sample as received
        deactivate D
        M-->>-S: Print the sample label
        S->>H: Hand the labelled sample to the department
        H->>+M: Scan the sample label
        M->>+D: Look for the department of the sample
        D-->>-M: Return the department
        M->>+D: Save the department receipt
        deactivate D
        M-->>-H: Show the tests of the department as ready
    end
```

## Figure 4.3.4.2 Testing assignment and scheduling

```mermaid
sequenceDiagram
    actor H as Head of department
    actor T as Tester
    participant M as MediLab
    participant D as Database

    alt Head assigns the task
        H->>+M: Assign the task to a tester
        M-->>-T: Notify the tester
    else Tester claims the task
        T->>+M: Claim the task
        deactivate M
    end
    activate M
    M->>+D: Look for the tester's authorization for the parameter
    D-->>-M: Return the authorization
    M->>+D: Save the test as assigned
    deactivate D
    M->>+D: Look for a free machine slot outside holidays and maintenance
    D-->>-M: Return the slots
    deactivate M
    alt A slot is found
        activate M
        M-->>-H: Propose the booking
        H->>+M: Approve the booking
        M->>+D: Save the booking as approved
        deactivate D
        M-->>-T: Notify the tester of the booking
    else No slot before the deadline
        activate M
        M-->>-H: Suggest overtime or outsourcing
        H->>+M: Record overtime or outsource the test
        M->>+D: Save the decision
        deactivate D
        deactivate M
    end
    opt An urgent test displaces bookings
        activate M
        M-->>-H: Propose a plan revision
        H->>+M: Approve the plan revision
        M->>+D: Move the affected bookings
        deactivate D
        M-->>-T: Notify the tester of the new schedule
    end
```

## Figure 4.3.5.2 Result entry, approval and change request

```mermaid
sequenceDiagram
    actor T as Tester
    actor H as Head of department
    actor L as Lab head
    participant M as MediLab
    participant D as Database

    T->>+M: Enter the result
    M->>+D: Look for the regulation limit
    D-->>-M: Return the limit
    M->>+D: Look for earlier approved results
    D-->>-M: Return the results
    M-->>-T: Show the limit and any unusual-result warning
    T->>+M: Choose the conclusion and send for approval
    M->>+D: Save the signed result
    deactivate D
    M-->>-H: Ask for approval
    alt Head rejects
        H->>+M: Reject the result with a reason
        M->>+D: Save the result as rejected
        deactivate D
        M-->>-T: Open a retest task
    else Head approves
        H->>+M: Approve the result
        M->>+D: Save the result as approved
        deactivate D
        deactivate M
    end
    opt An approved result needs a correction
        T->>+M: Request a change with a reason
        M->>+D: Look for an open change request on the result
        D-->>-M: Return none
        M-->>-L: Ask for approval
        L->>+M: Approve the change request
        M->>+D: Save a new result version and keep the old one
        deactivate D
        M-->>-T: Open the new version for editing
    end
```

## Figure 4.3.6.2 Report preparation and digital signing

```mermaid
sequenceDiagram
    actor L as Lab head
    actor S as Sample delivery staff
    actor C as Customer
    participant M as MediLab
    participant O as ONLYOFFICE
    participant V as Viettel Sign
    participant D as Database

    M->>+M: Start once every result of the request is approved
    M->>+D: Look for the approved results and the report template
    D-->>-M: Return the results and the template
    M->>+O: Convert the filled report to PDF
    O-->>-M: Return the PDF
    M->>+D: Save the PDF with the report number
    deactivate D
    M-->>-L: Add the report to the reports to sign
    L->>+M: Review the PDF
    M-->>-L: Show the PDF and its results
    alt Lab head rejects
        L->>+M: Reject the report with a reason
        M->>+D: Return the affected results for re-check
        deactivate D
        deactivate M
    else Lab head signs
        L->>+M: Sign the report
        M->>+D: Look for results changed since the PDF was made
        D-->>-M: Return none
        opt Digital signing enabled
            M->>+V: Sign the PDF
            V-->>-M: Return the signed PDF
        end
        break Viettel Sign unavailable
            M->>+D: Save the report as waiting for digital signing
            deactivate D
            M-->>L: Offer to retry the digital signing
        end
        M->>+D: Save the report as issued
        deactivate D
        M-->>-C: Notify that the report is issued
        S->>+M: Record the delivery
        M->>+D: Save the delivery
        deactivate D
        deactivate M
        C->>+M: Download the report
        M->>+D: Look for unpaid invoices of the order
        D-->>-M: Return none
        M-->>-C: Return the PDF
    end
```

## Figure 4.3.7.2 Permissions, document locking and audit

```mermaid
sequenceDiagram
    actor A as User A
    actor B as User B
    participant M as MediLab
    participant D as Database

    A->>+M: Open a document to edit
    M->>+D: Look for the user's roles and permissions
    D-->>-M: Return the permissions
    alt Not allowed
        M-->>A: Refuse access
    else Allowed
        M->>+D: Save the lock on the document
        deactivate D
        M-->>A: Open the document for editing
        opt User B edits the same document
            B->>+M: Open the document to edit
            M->>+D: Look for a lock on the document
            D-->>-M: Return the lock of User A
            M-->>-B: Refuse editing while User A holds the lock
        end
        A->>M: Save the changes
        M->>+D: Save the document
        deactivate D
        M->>+D: Save the audit entry with the old and new values
        deactivate D
        M->>+D: Release the lock
        deactivate D
        M-->>A: Show the saved document
    end
    deactivate M
```

## Figure 4.3.8.2 Laboratory file upload, conflict and sync

```mermaid
sequenceDiagram
    actor T as Tester
    participant S as Medilab Sync
    participant M as MediLab
    participant F as File storage
    participant D as Database
    participant O as Colleague's Medilab Sync

    T->>+S: Save a file in a synced folder
    S->>S: Check the ignore rules of the folder
    S->>+M: Announce the upload
    M->>+D: Look for the same content already stored
    D-->>-M: Return the match
    M-->>-S: Say whether to upload the content
    opt Content not stored yet
        S->>+F: Upload the file
        deactivate F
    end
    S->>+M: Finish the upload
    M->>+D: Look for the current version of the file
    D-->>-M: Return the current version
    alt Based on the current version
        M->>+D: Save the new version
        deactivate D
        M-->>S: Confirm the new version
    else A colleague changed the file first
        M->>+D: Save the upload as a conflict copy
        deactivate D
        M-->>S: Report the conflict
        S-->>T: Ask which copy to keep
    end
    deactivate M
    deactivate S
    O->>+M: Ask for the changes of the folder
    M->>+D: Look for versions newer than the last one seen
    D-->>-M: Return the new versions
    M-->>-O: Return the new versions
    O->>+F: Download the new version
    F-->>-O: Return the file
```

## Related documents

- [State diagrams](../state-diagram/readme.md)
- [Reports](../readme.md)
