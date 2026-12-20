# Sequence diagrams

The sequence diagrams of the detailed design in the capstone report, organized by design area (`3.1` to `3.12`) following Section III functional requirements and exception flows.

## Reading a diagram

- A stick figure is a person and a box is a system. MediLab is one box: its models and controllers are not shown.
- Each lifeline is one instance of that person or system, named `:Type` as UML writes an instance with no name of its own.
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

## Figure 4.3.1.2a Quotation and order confirmation

```mermaid
sequenceDiagram
    actor C as :Customer
    actor S as :Sales
    participant M as :MediLab
    participant P as :PayOS
    participant D as :Database

    C->>+M: Submit cart, reorder or template
    M->>+D: Save submitted order
    D-->>-M: Return order
    M-->>-C: Confirm order received
    S->>+M: Claim order and prepare quotation
    M->>+D: Save claimed salesperson and catalog prices
    D-->>-M: Return priced quotation
    M-->>-S: Show draft quotation
    S->>+M: Send quotation with BG-VTT code and advance policy
    M->>+D: Save sent quotation and payment request
    D-->>-M: Confirm saved
    M-->>-C: Send quotation
    alt Customer orders on credit
        C->>+M: Accept quotation on portal
        M->>+D: Save quotation as accepted
        D-->>-M: Confirm accepted
        M-->>-S: Show order ready to confirm
    else Advance payment required
        C->>+P: Pay advance online
        P->>+M: Report verified payment
        deactivate P
        M->>+D: Save payment and post advance invoice
        D-->>-M: Confirm posted
        M-->>-S: Show advance as paid
    end
    S->>+M: Confirm order
    M->>+D: Save confirmed order, YC test request and split PTN samples
    D-->>-M: Confirm created
    M-->>-C: Notify order is confirmed
```

## Figure 4.3.1.2b Priority order, feasibility check and return date negotiation

```mermaid
sequenceDiagram
    actor C as :Customer
    actor S as :Sales
    participant M as :MediLab
    participant D as :Database

    C->>+M: Request early priority return date
    M->>+D: Check catalog turnaround and surcharge
    D-->>-M: Return priority surcharge
    M-->>-C: Show priority request with surcharge
    S->>+M: Check laboratory feasibility without reserving slots
    M->>+D: Read workloads, holidays and leave schedules
    D-->>-M: Return earliest feasible return date
    M-->>-S: Show feasibility answers
    alt Requested priority date is feasible
        S->>+M: Accept priority and confirm surcharge
        M->>+D: Save surcharge line, expected date and urgent flag
        D-->>-M: Confirm saved
        M-->>-C: Send priority quotation
    else Requested priority date is infeasible
        S->>+M: Decline priority and offer earliest feasible date
        M->>+D: Save earliest feasible proposal
        D-->>-M: Confirm saved
        M-->>-C: Propose earliest feasible return date
    else Committed return date becomes infeasible
        S->>+M: Propose replacement return date
        M-->>-C: Ask customer to confirm new date
        alt Customer confirms new date
            C->>+M: Confirm replacement return date
            M->>+D: Save old date, new date and customer confirmation
            D-->>-M: Confirm saved
            M-->>-S: Update expected return date
        else Customer refuses later date
            C->>+M: Refuse date and request cancelling unfulfillable part
            M-->>-S: Open cancellation request for unfulfillable part
        end
    end
```

## Figure 4.3.1.2c Quotation approval, revision and expiry exceptions

```mermaid
sequenceDiagram
    actor C as :Customer
    actor S as :Sales
    actor H as :Head of Sales
    participant M as :MediLab
    participant D as :Database

    alt Non-Head salesperson chooses no-advance
        S->>+M: Request quotation without advance
        M-->>-S: Block action with MSG-09
    else Quotation exceeds approval threshold
        S->>+M: Submit quotation for Head of Sales approval
        M-->>-H: Request threshold approval
        alt Head of Sales rejects
            H->>+M: Reject with reason
            M-->>-S: Return reason so Sales adjusts quotation
        else Head of Sales approves
            H->>+M: Approve quotation
            M->>+D: Save approval
            D-->>-M: Confirm saved
            M-->>-S: Allow sending quotation
        end
    end
    alt Customer declines sent quotation
        C->>+M: Decline quotation with reason
        M-->>-S: Show decline reason
        S->>+M: Revise quotation to -Rn
        M->>+D: Save -Rn revision and mark previous version Replaced
        D-->>-M: Confirm saved
        M-->>-C: Send new quotation revision
    else Payment deadline passes
        M->>+D: Flag overdue sent quotation as Expired
        D-->>-M: Confirm expired
        S->>+M: Extend payment deadline
        M->>+D: Save extended deadline
        D-->>-M: Confirm saved
        M-->>-C: Notify extended deadline
    end
    opt Order template references archived catalog items
        H->>+M: Recover mismatched TMP template
        M->>+D: Remap active parameter or method and save
        D-->>-M: Confirm saved
        M-->>-S: Make template usable again
    end
```

## Figure 4.3.1.2d Order cancellation and post-collection approval

```mermaid
sequenceDiagram
    actor C as :Customer
    actor S as :Sales
    actor H as :Head of Sales
    participant M as :MediLab
    participant D as :Database

    alt Order not yet confirmed
        C->>+M: Cancel draft, submitted or claimed order
        M->>+D: Save order as Cancelled
        D-->>-M: Confirm saved
        M-->>-C: Show order cancelled
    else Order already confirmed
        C->>+M: Request cancellation with reason
        M->>+D: Check for open cancellation request
        D-->>-M: Return existing requests
        alt Open cancellation request already exists
            M-->>C: Refuse duplicate request with MSG-38
        else No open request
            M->>+D: Save open cancellation request
            D-->>-M: Confirm saved
            M-->>S: Notify cancellation request
            deactivate M
            alt Before sample collection begins
                S->>+M: Accept or decline cancellation
                M->>+D: Update order, YC request or decline reply
                D-->>-M: Confirm saved
                M-->>-C: Notify decision
            else After sample collection started
                S->>+M: Escalate post-collection cancellation
                M-->>-H: Request Head of Sales approval
                alt Head of Sales approves full or partial cancellation
                    H->>+M: Approve cancellation keeping completed results
                    M->>+D: Cancel unfulfilled scope and keep active work
                    D-->>-M: Confirm saved
                    M-->>-C: Notify accepted cancellation scope
                else Head of Sales declines
                    H->>+M: Decline cancellation with reply
                    M->>+D: Save declined decision
                    D-->>-M: Confirm saved
                    M-->>-C: Show decline reply
                end
            end
        end
    end
```

## Figure 4.3.2.2a Online invoice payment and daily reconciliation

```mermaid
sequenceDiagram
    actor C as :Customer
    actor A as :Accountant
    participant M as :MediLab
    participant P as :PayOS
    participant D as :Database

    C->>+M: Choose to pay invoice online
    M->>+P: Create or reuse PayOS payment link
    P-->>-M: Return payment link and QR code
    M-->>-C: Show payment code
    C->>+P: Pay by bank transfer
    P->>+M: Send payment webhook
    deactivate P
    M->>M: Verify HMAC-SHA256 signature
    M->>+D: Look for existing payment with same reference
    D-->>-M: Return match
    alt Payment already recorded
        M-->>P: Acknowledge duplicate webhook
    else New verified payment
        M->>+D: Save payment and post invoice
        D-->>-M: Confirm posted
        M-->>P: Acknowledge
        M-->>C: Send payment receipt
    end
    deactivate M
    A->>+M: Open reconciliation of the day
    M->>+P: Fetch transfers of the day
    P-->>-M: Return transfers
    M->>+D: Match transfers with recorded payments
    D-->>-M: Return matches and variances
    M-->>-A: Show reconciliation day
    opt Transfer does not match
        A->>+M: Resolve flagged difference
        M->>+D: Save missing payment or resolution
        D-->>-M: Confirm saved
        M-->>-A: Clear variance flag
    end
    A->>+M: Lock reconciliation day
    M->>+D: Save day as Locked
    D-->>-M: Confirm locked
    M-->>-A: Show day as locked
```

## Figure 4.3.2.2b Offline payment verification, adjustment invoices and payment exceptions

```mermaid
sequenceDiagram
    actor S as :Sales
    actor A as :Accountant
    actor C as :Customer
    participant M as :MediLab
    participant P as :PayOS
    participant D as :Database

    S->>+M: Record cash or manual transfer payment
    M->>+D: Save payment as Pending
    D-->>-M: Confirm pending
    M-->>-A: Queue pending payment for review
    alt Accountant rejects without reason
        A->>+M: Reject pending payment without reason
        M-->>-A: Refuse rejection with MSG-33
    else Accountant rejects with reason
        A->>+M: Reject pending payment with reason
        M->>+D: Save payment as Rejected and revert invoice status
        D-->>-M: Confirm reverted
        M-->>-S: Notify salesperson with reason
    else Accountant confirms payment
        A->>+M: Confirm pending payment
        M->>+D: Post payment and update owed balance
        D-->>-M: Confirm posted
        M-->>-C: Send payment receipt
    end
    opt Posted invoice needs correction
        A->>+M: Edit posted invoice directly
        M-->>-A: Refuse direct edit with MSG-30
        A->>+M: Create lowering or raising RINV adjustment invoice
        M->>+D: Post immutable adjustment invoice
        D-->>-M: Confirm posted
        M-->>-A: Update remaining owed balance
    end
    opt Invalid PayOS webhook or over-balance payment
        P->>+M: Send invalid signature or over-balance payment
        M-->>-P: Reject payment with MSG-31 or signature error
    end
    opt Posted invoice unpaid past due date
        M->>+D: Find overdue posted invoices
        D-->>-M: Return overdue invoices
        M-->>C: Send overdue invoice reminder
    end
```

## Figure 4.3.3.2a Field pickup, handover record and department receipt

```mermaid
sequenceDiagram
    actor C as :Customer
    actor S as :Sample delivery staff
    actor H as :Head of department
    participant M as :MediLab
    participant D as :Database

    S->>+M: Schedule field sample collection
    M->>+D: Check 60-minute travel buffer
    D-->>-M: Return free collection window
    M-->>-S: Confirm collection task
    C->>S: Hand over samples at customer site or lab
    S->>+M: Record quantities, condition and field photos
    C->>M: Sign BBGN handover record
    M->>+D: Save immutable signed BBGN record
    D-->>-M: Confirm saved
    M-->>-S: Generate BBGN handover PDF
    S->>+M: Receive good sample and print QR label
    M->>+D: Save sample as Received with PTN code
    D-->>-M: Confirm saved
    M-->>-S: Print PTN QR label
    S->>H: Hand labelled sample to department
    H->>+M: Scan PTN sample QR label
    M->>+D: Verify department matches test way
    D-->>-M: Confirm department match
    alt Scanner is outside assigned department
        M-->>H: Refuse cross-department scan
    else Department matches
        M->>+D: Save department receipt
        D-->>-M: Confirm saved
        M-->>H: Open department testing tasks
    end
    deactivate M
```

## Figure 4.3.3.2b Sample reception exceptions and recollection

```mermaid
sequenceDiagram
    actor C as :Customer
    actor S as :Sample delivery staff
    actor H as :Head of department
    participant M as :MediLab
    participant D as :Database

    alt Sample is unusable
        S->>+M: Reject sample with condition note
        M->>+D: Save sample as Rejected with no tasks
        D-->>-M: Confirm saved
        M-->>-S: Show sample rejected
    else Sample is insufficient
        S->>+M: Put sample on hold
        M->>+D: Save sample as On hold
        D-->>-M: Confirm saved
        M-->>-H: Notify Head of Department and Sales
        H->>+M: Trigger Collect again
        M-->>-S: Open recollection task
        S->>C: Collect additional sample volume
        S->>+M: Record Receive More and receive sample
        M->>+D: Save sample as Received
        D-->>-M: Confirm saved
        M-->>-H: Notify sample ready for department handover
    else Mistake on signed BBGN handover record
        S->>+M: Correct signed BBGN handover record
        M->>+D: Keep old signed BBGN and create new BBGN
        D-->>-M: Confirm created
        M-->>-C: Present replacement BBGN for re-signing
    else Extra samples handed over
        S->>+M: Record actual sample counts and packaging
        M->>+D: Keep extra samples without adding tests
        D-->>-M: Confirm saved
        M-->>-S: Confirm scope unchanged
    end
```

## Figure 4.3.3.2c Sample retention, customer return and controlled disposal

```mermaid
sequenceDiagram
    actor C as :Customer
    actor S as :Sample delivery staff
    actor T as :Tester
    participant M as :MediLab
    participant D as :Database

    M->>+D: Compute retained_until on report issue
    D-->>-M: Save sample as Retained
    M->>+D: Run daily retention reminder cron
    D-->>-M: Return samples expiring within 7 days
    M-->>T: Send retention reminder to department
    alt Disposal attempted before retention date on active request
        T->>+M: Request sample disposal early
        M-->>-T: Refuse disposal with MSG-22
    else Customer requests sample return after retention
        C->>+S: Request return of retained sample
        S->>+M: Record SampleReturn recipient and timestamp
        deactivate S
        M->>+D: Save sample as Returned
        D-->>-M: Confirm saved
        M-->>-C: Confirm sample returned
    else Retention expired or request cancelled
        T->>+M: Record controlled disposal with disposal method
        M->>+D: Save sample as Disposed permanently
        D-->>-M: Confirm disposed
        M-->>-T: Close retention task
    end
```

## Figure 4.3.4.2a Task assignment, authorization and combined machine booking

```mermaid
sequenceDiagram
    actor H as :Head of department
    actor T as :Tester
    participant M as :MediLab
    participant D as :Database

    alt Head assigns testing task
        H->>+M: Assign task to authorized tester
        M-->>-T: Notify assigned tester
    else Tester claims open task
        T->>+M: Claim department testing task
        M-->>-T: Lock task to claiming tester
    end
    M->>+D: Verify Lab Head parameter authorization
    D-->>-M: Return authorization
    M->>+D: Search calibrated machines, rooms, holidays and maintenance
    D-->>-M: Return candidate intervals
    alt Existing compatible run has batch capacity
        M->>+D: Propose joining combined machine run
        D-->>-M: Confirm proposed slot
    else Needs separate interval or planned OverTime
        opt Insufficient regular hours before due date
            H->>+M: Record planned OverTime interval with reason
            M->>+D: Save OverTime window
            D-->>-M: Confirm saved
            M-->>-H: Update available capacity
        end
        M->>+D: Propose earliest conflict-free booking
        D-->>-M: Confirm proposed slot
    end
    M-->>H: Propose MachineBooking
    H->>+M: Approve proposed booking
    M->>+D: Save booking as Scheduled and schedule reminder
    D-->>-M: Confirm saved
    M-->>-T: Notify tester of approved schedule
```

## Figure 4.3.4.2b Urgent plan revision, hold-back and overrun exceptions

```mermaid
sequenceDiagram
    actor S as :Sales
    actor H as :Head of department
    actor T as :Tester
    participant M as :MediLab
    participant D as :Database

    M->>+D: Place urgent or priority work ahead of normal bookings
    D-->>-M: Identify displaced not-started bookings
    M->>+D: Create PlanRevision leaving running and pinned bookings fixed
    D-->>-M: Return proposed moves
    alt A move would miss committed customer return date
        M-->>S: Hold back move and request customer date agreement
        M-->>H: Propose remaining moves without held booking
    else All moves fit within committed dates
        M-->>H: Request affected department Head approval
    end
    alt Head rejects PlanRevision
        H->>+M: Reject proposed moves
        M->>+D: Keep bookings in original slots and flag deadline risk
        D-->>-M: Confirm saved
        M-->>-H: Suggest OverTime or outsourcing
    else Head approves PlanRevision
        H->>+M: Approve department moves
        M->>+D: Apply moved slots and reschedule reminders
        D-->>-M: Confirm applied
        M-->>-T: Notify tester of revised booking schedule
    end
    opt Scheduled booking overruns or is missed
        M->>+D: Detect overrun or missed booking in cron
        D-->>-M: Flag affected bookings
        M-->>H: Send risk alert and daily summary
        M-->>T: Notify tester of overrun risk
    end
```

## Figure 4.3.4.2c Machine calibration, downtime and interrupted measurement recovery

```mermaid
sequenceDiagram
    actor A as :Administrator
    actor H as :Head of department
    actor T as :Tester
    participant M as :MediLab
    participant D as :Database

    alt New booking hits expired calibration or service block
        M->>+D: Check calibration expiry and MachineService windows
        D-->>-M: Return expired calibration
        M-->>H: Block booking with MSG-20
    else Admin logs maintenance, calibration loss or room unavailability
        A->>+M: Record MachineService or LocationUnavailability
        M->>+D: Find overlapping bookings
        D-->>-M: Return not-started and running bookings
        alt Not-started bookings affected
            M->>+D: Replan onto another machine linked to same method
            D-->>-M: Return placement result
            M-->>T: Notify moved slot or unplaced deadline risk
        else Running booking interrupted by fault
            M->>+D: End booking and keep recorded data as interrupted result
            D-->>-M: Save interrupted record
            M-->>H: Ask Head to assess interrupted result
            H->>+M: Assess usable, retest or need more sample
            M->>+D: Save assessment and open retest or recollection
            D-->>-M: Confirm saved
            M-->>-T: Notify retest when required
        end
        M-->>-A: Confirm machine downtime logged
    end
    A->>+M: Record completed service and valid calibration
    M->>+D: Verify all booking conditions satisfied
    D-->>-M: Mark machine ready for bookings
    M-->>-A: Show machine available
```

## Figure 4.3.5.2a Result entry, limits comparison, outlier check and approval

```mermaid
sequenceDiagram
    actor T as :Tester
    actor H as :Head of department
    participant M as :MediLab
    participant D as :Database

    T->>+M: Enter numeric value or below-LOD text
    alt Negative float entered
        M-->>T: Refuse negative float with MSG-24
    else Valid measurement format
        M->>+D: Look for RegulationLimit and prior approved results
        D-->>-M: Return limit, 10% margin and historical stats
        M-->>T: Show Pass or Fail preview and 3-sigma outlier warning
    end
    deactivate M
    opt Valid measurement continues to signing
        T->>+M: Choose conclusion and sign Level-1 with TOTP
        alt Claimed Pass outside RegulationLimit
            M-->>T: Refuse verdict with MSG-25
        else Valid conclusion
            M->>+D: Save signed result, close task and free machine
            D-->>-M: Confirm saved
            M-->>-H: Notify Head for Level-2 approval
            H->>+M: Review result, warnings and signed files
            M->>+D: Save Level-2 approval and lock result
            D-->>-M: Confirm approved
            M-->>-H: Show result approved
        end
    end
```

## Figure 4.3.5.2b Result rejection, self-approval escalation and change request exceptions

```mermaid
sequenceDiagram
    actor T as :Tester
    actor H as :Head of department
    actor L as :Lab head
    participant M as :MediLab
    participant D as :Database

    alt Tester withdraws before Head review
        T->>+M: Withdraw Level-1 signature
        M->>+D: Mark signature withdrawn and reopen Draft
        D-->>-M: Confirm reopened
        M-->>-T: Allow editing draft result
    else Regular tester attempts own Level-2 approval
        T->>+M: Click Approve on own entered result
        M-->>-T: Refuse self-approval with MSG-23
    else Head of Department approves own entered result
        H->>+M: Enter and self-approve assigned test
        M->>+D: Flag mandatory Lab Head escalation before report issue
        D-->>-M: Confirm flagged
        M-->>-L: Route self-approved result for Lab Head review
    else Head rejects result
        H->>+M: Reject result with mandatory reason
        M->>+D: Save rejected result and open retest task
        D-->>-M: Confirm saved
        M-->>-T: Notify tester to retest with new booking
    end
    opt Approved result needs post-completion correction
        T->>+M: Request YCTD change request with reason
        M->>+D: Check for open YCTD on result
        D-->>-M: Return existing requests
        alt Open YCTD already exists
            M-->>T: Refuse duplicate YCTD with MSG-06
        else No open YCTD
            M->>+D: Save YCTD change request
            D-->>-M: Confirm saved
            M-->>-L: Ask Lab Head for approval
            alt Lab Head rejects YCTD
                L->>+M: Reject change request with reason
                M-->>-T: Keep signed result unchanged
            else Lab Head approves YCTD
                L->>+M: Approve change request
                M->>+D: Create v2 draft result keeping v1 immutable
                D-->>-M: Confirm created
                M-->>-T: Open new version for editing
            end
        end
    end
```

## Figure 4.3.6.2a Bilingual report preparation, digital signing and delivery

```mermaid
sequenceDiagram
    actor L as :Lab head
    actor S as :Sample delivery staff
    actor C as :Customer
    participant M as :MediLab
    participant O as :ONLYOFFICE
    participant V as :VNPT SmartCA
    participant D as :Database

    M->>+D: Load approved results, template version and language
    D-->>-M: Return data snapshot and DOCX template
    M->>+O: Convert filled DOCX report to candidate PDF
    O-->>-M: Return candidate PDF
    M->>+D: Save PDF candidate with SHA-256 hash and reserved PKQ
    D-->>-M: Confirm saved
    M-->>L: Add PKQ report to Reports to Sign
    L->>+M: Review candidate PDF and approved results
    M-->>-L: Display PDF preview and source snapshot
    L->>+M: Sign TestReport for final internal approval
    M->>+V: Seal candidate PDF via digital_signing.sign
    V-->>-M: Return digitally signed PDF
    M->>+D: Store signed PDF and mark report Issued
    D-->>-M: Confirm issued
    M-->>-C: Notify report issued
    S->>+M: Record physical or email delivery
    M->>+D: Save delivery timestamp and mark report Sent to Customer
    D-->>-M: Confirm saved
    M-->>-S: Show report sent to customer
    C->>+M: Download signed PKQ report
    M->>+D: Verify order paid in full or allow_credit
    D-->>-M: Return payment clearance
    M-->>-C: Return sealed PDF
```

## Figure 4.3.6.2b Report rejection, signing outage, payment-hold and replacement exceptions

```mermaid
sequenceDiagram
    actor L as :Lab head
    actor H as :Head of department
    actor S as :Sample delivery staff
    actor C as :Customer
    participant M as :MediLab
    participant V as :VNPT SmartCA
    participant D as :Database

    alt Source results changed after PDF preparation
        L->>+M: Attempt to sign stale candidate PDF
        M-->>-L: Refuse signing with MSG-27
    else Lab head rejects report
        L->>+M: Reject report naming affected results and reason
        M->>+D: Return named results for re-check
        D-->>-M: Confirm returned
        M-->>-H: Notify Head to re-approve or reject to tester
    else VNPT SmartCA unavailable or certificate expired
        L->>+M: Sign report
        M->>+V: Request PDF digital sealing
        V-->>-M: Return timeout or certificate error
        M->>+D: Keep approval and set Pending digital signing
        D-->>-M: Confirm saved
        M-->>-L: Offer Retry Digital Signing
        S->>+M: Attempt to record delivery while unsealed
        M-->>-S: Block delivery with MSG-28
        L->>+M: Click Retry Digital Signing once restored
        M->>+V: Seal same reviewed PDF
        V-->>-M: Return signed PDF
        M-->>-C: Issue report and notify customer
    else Order unpaid and customer not on credit
        C->>+M: Request PKQ download on portal
        M-->>-C: Withhold PDF with payment-hold MSG-29
    end
    opt Approved YCTD replacement report
        M->>+D: Prepare v2 replacement keeping v1 current until issued
        D-->>-M: Mark v1 Replaced once v2 is sealed and issued
    end
```

## Figure 4.3.7.2a Sign-in, two-factor authentication, portal sign-up and sample blinding

```mermaid
sequenceDiagram
    actor U as :User
    actor C as :Customer
    actor T as :Tester
    participant M as :MediLab
    participant D as :Database

    U->>+M: Submit login credentials and optional TOTP code
    M->>+D: Verify active account, password hash and TOTP
    D-->>-M: Return validation result
    alt Wrong credentials, invalid TOTP or inactive account
        M-->>U: Reject sign-in and stay on login page
    else Valid authentication
        M-->>U: Issue web session or device API key
    end
    deactivate M
    opt Web login of a person with a signing authenticator and no open signing window
        M-->>U: Show the Signing Code step
        alt Good signing code
            U->>+M: Submit signing code
            M->>+D: Accept code and record audit entry
            D-->>-M: Confirmed
            M-->>-U: Open session's signing window and continue to the app
        else Wrong signing code
            U->>+M: Submit signing code
            M->>+D: Count wrong code and record audit entry
            D-->>-M: Confirmed
            M-->>-U: Stay on the step with the reason
        else Skip
            U->>+M: Skip
            M-->>-U: Continue to the app; first signature asks for the code
        end
    end
    opt New customer self-registers on portal
        C->>+M: Submit /web/signup with MST or CCCD
        M->>+D: Check unique MST and CCCD
        D-->>-M: Return duplicate check
        alt Duplicate MST or CCCD
            M-->>C: Refuse registration
        else Unique identifiers
            M->>+D: Create Customer and portal user
            D-->>-M: Confirm created
            M-->>C: Sign customer in and email confirmation
        end
        deactivate M
    end
    opt Tester opens sample or mobile lookup
        T->>+M: Query PTN sample record
        M->>+D: Enforce TEST_REQUEST_READER_GROUP field rules
        D-->>-M: Strip customer info if user is Tester
        M-->>-T: Return blinded PTN sample dossier
    end
```

## Figure 4.3.7.2b RBAC check, document lock contention, lock expiry and audit archive

```mermaid
sequenceDiagram
    actor A as :User A
    actor B as :User B
    actor Ad as :Administrator
    participant M as :MediLab
    participant D as :Database

    A->>+M: Open document to edit
    M->>+D: Check role, direct permissions and record scope
    D-->>-M: Return permission result
    alt Access denied
        M-->>A: Refuse access
    else Access allowed
        M->>+D: Acquire 30-minute DocumentLock
        D-->>-M: Confirm active lock
        M-->>A: Open document for editing
        opt User B opens same locked document
            B->>+M: Attempt concurrent edit
            M->>+D: Look for active DocumentLock
            D-->>-M: Return lock held by User A
            M-->>-B: Refuse edit with MSG-04 and offer watch
        end
        alt User A saves changes
            A->>M: Save changes
            M->>+D: Save document and immutable AuditEntry with masked secrets
            D-->>-M: Confirm saved
            M->>+D: Release DocumentLock
            D-->>-M: Confirm released
            M-->>A: Show saved document
            M-->>B: Notify watcher lock is free
        else Lock expires after 30 minutes or Admin unlocks
            Ad->>+M: Release stale DocumentLock
            M->>+D: Mark lock released or expired
            D-->>-M: Confirm released
            M-->>-Ad: Notify lock cleared
        end
    end
    deactivate M
    opt Scheduled audit archival
        M->>+D: Compress aged AuditEntry rows into SHA-256 ZIP ArchiveFile
        D-->>-M: Store read-only archive
    end
```

## Figure 4.3.8.2a Multipart upload, SHA-256 deduplication, conflict copy and folder sync

```mermaid
sequenceDiagram
    actor T as :Tester
    participant S as :Medilab Sync
    participant M as :MediLab
    participant F as :File storage
    participant D as :Database
    participant O as :Colleague Medilab Sync

    T->>+S: Save file in bound local folder
    S->>S: Wait for file stability and check ignore rules
    S->>+M: Announce upload with claimed SHA-256
    M->>+D: Look for verified content matching SHA-256
    D-->>-M: Return match
    M-->>-S: Return presigned URLs or deduplicate
    opt Content not yet in storage
        S->>+F: Upload parts straight to S3 storage
        F-->>-S: Confirm parts uploaded
    end
    S->>+M: Finalize multipart upload
    M->>+D: Check current file version against base version
    D-->>-M: Return current version
    alt Based on current server version
        M->>+D: Commit new LaboratoryFileVersion and change feed
        D-->>-M: Confirm committed
        M-->>S: Confirm new current version
    else Colleague changed file first
        M->>+D: Save upload as conflict copy without overwriting
        D-->>-M: Confirm conflict saved
        M-->>S: Report version conflict
        S-->>T: Keep local backup and prompt Keep Local or Keep Server
    end
    deactivate M
    deactivate S
    O->>+M: Poll folder change feed
    M->>+D: Look for versions newer than cursor
    D-->>-M: Return new versions
    M-->>-O: Return change feed
    O->>+F: Download new version and verify SHA-256
    F-->>-O: Return verified file
```

## Figure 4.3.8.2b Online co-editing, file locks, version signing and sync exceptions

```mermaid
sequenceDiagram
    actor T as :Tester
    actor H as :Head of department
    actor A as :Administrator
    participant O as :ONLYOFFICE
    participant S as :Medilab Sync
    participant M as :MediLab
    participant D as :Database

    alt Office file co-editing in browser
        T->>+M: Open file in ONLYOFFICE editor
        alt RAW or signed REPORT folder
            M-->>T: Refuse online edit with MSG-54
        else WORKING or RESULT Office file
            M-->>O: Issue HS256 JWT editor session
            O->>M: Send save callback on edit finish
            M->>+D: Commit new LaboratoryFileVersion
            D-->>-M: Confirm saved
        end
        deactivate M
    else Exclusive file lock on binary file
        T->>+M: Acquire 30-minute LaboratoryFileLock
        M->>+D: Check existing active lock
        D-->>-M: Return lock status
        M-->>-T: Grant lock or refuse with MSG-58
        opt Abandoned lock blocks team
            A->>+M: Force-unlock stale file lock
            M->>+D: Release lock
            D-->>-M: Confirm released
            M-->>-A: Notify lock released
        end
    else Head signs or rejects RESULT file version
        H->>+M: Review RESULT file version
        M->>+D: Save approval with SHA-256 or rejection reason
        D-->>-M: Confirm saved
        M-->>-H: Update version approval status
    else Sync error, closed sample or revoked device
        alt Upload to completed or archived sample folder
            S->>+M: Announce upload
            M-->>-S: Refuse upload with MSG-55
        else Network offline during sync
            S->>S: Persist job in SQLite and retry with backoff
        else Device lost or retired
            A->>+M: Revoke device key
            M->>+D: Invalidate device bearer key
            D-->>-M: Confirm revoked
            M-->>-A: Block further sync from revoked device
        end
    end
```

## Figure 4.3.9.2a Subcontract dispatch, courier transit and subcontractor portal result

```mermaid
sequenceDiagram
    actor H as :Head of department
    actor S as :Sample delivery staff
    actor Sub as :Subcontractor
    participant M as :MediLab
    participant D as :Database

    H->>+M: Accept outsourcing suggestion or request urgent outsource
    M->>+D: Check accredited scope and prevent customer-to-self MSG-26
    D-->>-M: Return validation ok
    M->>+D: Save PGTP dispatch as Draft
    D-->>-M: Confirm saved
    M-->>-H: Show PGTP dispatch ready
    S->>+M: Send dispatch with courier or tracking number
    M->>+D: Mark Sent with sent_date and expected_date
    D-->>-M: Confirm sent
    M-->>-Sub: Notify dispatch sent and show it on /my/dispatches without customer name
    Sub->>+M: Confirm receipt of samples
    M->>+D: Save dispatch as Received
    D-->>-M: Confirm received
    M-->>-Sub: Unlock result entry
    Sub->>+M: Enter PTN test results on portal
    M->>+D: Save TestResult and route to Head approval
    D-->>-M: Confirm saved
    M-->>-H: Notify Head to approve outsourced result
    H->>+M: Approve or reject outsourced result
    M->>+D: Save Approved or return to Outsourced
    D-->>-M: Confirm saved
    M-->>-H: Update sample test status
```

## Figure 4.3.9.2b Failed subcontract delivery, dispatch cancellation and lapsed accreditation exceptions

```mermaid
sequenceDiagram
    actor H as :Head of department
    actor S as :Sample delivery staff
    participant M as :MediLab
    participant D as :Database

    alt Courier delivery to subcontractor fails
        S->>+M: Report failed delivery with reason
        M->>+D: Cancel sent PGTP dispatch and keep tests Outsourced
        D-->>-M: Confirm updated
        M-->>-H: Put same PTN sample On hold for recollection
        H->>+M: Request same sample again via WF-02
        M-->>-S: Open recollection task
    else Head cancels dispatch before any result
        H->>+M: Click Cancel dispatch
        M->>+D: Check whether any test already has results
        D-->>-M: Return existing results
        alt Dispatch tests already have results
            M-->>H: Refuse cancellation
        else No results entered yet
            M->>+D: Mark PGTP Cancelled keeping tests Outsourced
            D-->>-M: Confirm cancelled
            M-->>H: Allow creating replacement dispatch
        end
        deactivate M
    else Daily cron detects lapsed partner accreditation
        M->>+D: Check AccreditationScopeLine validity on open dispatches
        D-->>-M: Return expired partner scope
        M-->>H: Send subcontract_dispatch.accreditation_lapsed alert
    end
```

## Figure 4.3.10.2a Regulatory catalog crawl, fuzzy matching and staged promotion

```mermaid
sequenceDiagram
    actor A as :Administrator
    actor L as :Lab head
    participant M as :MediLab
    participant E as :External source
    participant D as :Database

    A->>+M: Start THU OnboardingRun or upload scope file
    M->>+D: Save run as Running and queue crawl items
    D-->>-M: Confirm queued
    M-->>-A: Show run started
    M->>+E: Fetch HTTPS BoA or FDA BAM pages honoring crawl delay
    E-->>-M: Return HTML, PDF or JSON documents
    M->>+D: Store immutable OnboardingSnapshot and stage fuzzy-matched diffs
    D-->>-M: Confirm staged
    M-->>A: Emit onboarding_run.ended notification
    L->>+M: Inspect OnboardingStagedRecords and confirm suggested matches
    M->>+D: Save confirmed matches
    D-->>-M: Confirm saved
    M-->>-L: Enable promotion
    L->>+M: Accept verified staged records
    M->>+D: Promote into live Master Data with Origin link
    D-->>-M: Confirm promoted
    M-->>-L: Mark staged records Accepted
```

## Figure 4.3.10.2b Onboarding validation, accreditation renewal and template validation exceptions

```mermaid
sequenceDiagram
    actor A as :Administrator
    participant M as :MediLab
    participant O as :ONLYOFFICE
    participant D as :Database

    alt Invalid crawl URL, concurrent run or unconfirmed match
        A->>+M: Start non-HTTPS source or accept unconfirmed match
        M-->>-A: Refuse action with MSG-50 or MSG-51
    else Reviewer rejects and later reopens staged record
        A->>+M: Reject staged record with reason
        M->>+D: Save state as Rejected
        D-->>-M: Confirm saved
        M-->>-A: Exclude from master data
        opt Reviewer reopens rejected record
            A->>+M: Reopen staged record
            M->>+D: Reset state to To review
            D-->>-M: Confirm reopened
            M-->>-A: Return record to review queue
        end
    else Daily accreditation and registration expiry checks
        M->>+D: Run accreditation.refresh and certificate.expiry crons
        D-->>-M: Recompute accredited and locked tests and expired marks
        M-->>A: Notify expiring registrations and designations 30 days ahead
    else Report template validation before release
        A->>+M: Make ReportTemplateVersion available
        M->>+O: Verify required DOCX bindings and PDF preview
        O-->>-M: Return validation status
        M-->>-A: Publish as Available or reject missing bindings
    end
```

## Figure 4.3.11.2a Portal support request, sales reply and order feedback

```mermaid
sequenceDiagram
    actor C as :Customer
    actor S as :Sales
    participant M as :MediLab
    participant D as :Database

    C->>+M: Open HT support request on /support
    alt Missing subject or empty message body
        M-->>C: Refuse submission with MSG-43
    else Valid ticket submitted
        M->>+D: Save HT request and route to order salesperson or queue
        D-->>-M: Confirm saved
        M-->>S: Create Sales support task
        deactivate M
        opt Unassigned general ticket
            S->>+M: Claim ticket via action_take
            M->>+D: Assign handler
            D-->>-M: Confirm assigned
            M-->>-S: Lock ticket to handler
        end
        S->>+M: Reply to support ticket
        M->>+D: Mark ticket Answered and close task
        D-->>-M: Confirm saved
        M-->>-C: Notify customer of reply
        opt Customer posts follow-up message
            C->>+M: Post follow-up reply
            M->>+D: Reopen ticket to Open
            D-->>-M: Confirm reopened
            M-->>-S: Reopen handler task
        end
        S->>+M: Close resolved ticket
        M->>+D: Mark Closed blocking further customer posts
        D-->>-M: Confirm closed
        M-->>-C: Show ticket Closed
    end
    opt Completed order customer rating
        C->>+M: Submit 1-to-5 star Order Feedback
        M->>+D: Check order completed and not yet rated
        D-->>-M: Return check
        M-->>-C: Save immutable Rating or refuse duplicate MSG-41 or MSG-42
    end
```

## Figure 4.3.11.2b Multi-channel notification dispatch, SMTP retry and bounced-email recovery

```mermaid
sequenceDiagram
    actor C as :Customer
    actor S as :Sales
    participant M as :MediLab
    participant SMTP as :SMTP
    participant FCM as :FCM
    participant D as :Database

    M->>+D: Resolve event recipients, NotificationContact and preferences
    D-->>-M: Return channels honoring mandatory flags
    M->>+D: Save In-App Inbox and portal /my/notifications
    D-->>-M: Confirm saved
    M->>+FCM: Enqueue mobile PushDelivery
    FCM-->>-M: Acknowledge queued
    M->>+SMTP: Send templated email
    alt Email delivered
        SMTP-->>M: Confirm delivery
    else Transient SMTP failure
        SMTP-->>M: Return temporary error
        M->>+D: Requeue retry per System Settings interval
        D-->>-M: Confirm queued
    else Mandatory customer email bounces permanently
        SMTP-->>M: Report permanent bounce
        M->>+D: Pause automatic emails and keep notice on portal
        D-->>-M: Confirm paused
        M-->>S: Open task to contact customer and fix address
        S->>+M: Update customer email address
        M->>+SMTP: Send confirmation link to new address
        SMTP-->>-M: Deliver confirmation email
        M-->>-S: Wait for customer confirmation
        C->>+M: Open confirmation link
        M->>+D: Mark address confirmed and resume emails
        D-->>-M: Confirm active
        M-->>-C: Confirm email delivery resumed
    end
    deactivate SMTP
```

## Figure 4.3.12.2a Mobile bearer authentication, QR sample scan, field photos and offline handover sync

```mermaid
sequenceDiagram
    actor U as :Staff
    actor C as :Customer
    participant App as :Medilab Mobile
    participant M as :MediLab
    participant D as :Database

    U->>+App: Sign in with Odoo credentials
    App->>+M: Authenticate via /medilab/api/v1 and check app version
    M->>+D: Register LaboratoryDevice and FCM MobileDevice
    D-->>-M: Return bearer API key
    M-->>-App: Return scoped bearer token
    App-->>-U: Open mobile workspace
    U->>+App: Scan PTN or YC QR label
    App->>+M: Request /medilab/api/v1/samples/lookup
    M->>+D: Apply TEST_REQUEST_READER_GROUP field rules
    D-->>-M: Strip customer info if user is Tester
    M-->>-App: Return permitted sample dossier
    App-->>-U: Display sample details
    U->>+App: Capture condition photos and customer BBGN signature
    C->>App: Sign SignaturePad
    alt Network available
        App->>+M: Upload photos and signed BBGN payload
        M->>+D: Seal immutable HandoverRecord
        D-->>-M: Confirm saved
        M-->>-App: Confirm BBGN synced
    else Network unavailable in field
        App->>App: Persist BBGN and photos in offline queue
        App->>+M: Auto-retry queued payload on reconnect
        M->>+D: Seal BBGN idempotently
        D-->>-M: Confirm saved
        M-->>-App: Clear offline queue
    end
    deactivate App
```

## Figure 4.3.12.2b Mobile bench result signing and FCM push delivery with token failure recovery

```mermaid
sequenceDiagram
    actor T as :Tester or Head
    participant App as :Medilab Mobile
    participant M as :MediLab
    participant FCM as :FCM
    participant D as :Database

    T->>+App: Claim task, enter result and confirm signing TOTP
    App->>+M: Submit signed result via /medilab/api/v1
    M->>+D: Save signature, result and update task
    D-->>-M: Confirm saved
    M-->>-App: Return updated result status
    App-->>-T: Show signed result
    M->>+D: Run notifications.push cron and check MobileDevice _signed_in status
    D-->>-M: Return pending deliveries and device state
    alt Device signed out or revoked
        M->>+D: Mark PushDelivery as Skipped
        D-->>-M: Confirm skipped
    else Device active
        M->>+FCM: Push blinded event title and document code
        alt FCM accepts push
            FCM-->>M: Return message receipt
            M->>+D: Mark PushDelivery as Sent
            D-->>-M: Confirm sent
        else Transient FCM error
            FCM-->>M: Return temporary failure
            M->>+D: Mark PushDelivery as Failed for retry
            D-->>-M: Confirm queued
        else Permanent invalid token
            FCM-->>M: Return unregistered token error
            M->>+D: Call turn_off to deactivate MobileDevice
            D-->>-M: Confirm deactivated
        end
        deactivate FCM
    end
```

## Related documents

- [Class diagrams](../class-diagram/readme.md)
- [State diagrams](../state-diagram/readme.md)
- [Reports](../readme.md)
