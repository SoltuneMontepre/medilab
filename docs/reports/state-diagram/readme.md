# State diagrams

The state diagrams of the detailed design in the capstone report, one per design area. Each state is a status the system stores for the record the diagram names.

## Reading a diagram

- A black dot starts a lifecycle and a ringed dot ends it.
- A box is a state and an arrow is the event that moves the record to its next state.
- A frame holds the lifecycle of one record when a figure shows more than one.

## Files

- [final](final): the picture of each diagram, named with its figure number in the report.
- [drawio](drawio): each diagram as a draw.io file, to finish by hand in draw.io.
- [build.mjs](build.mjs): the script that writes the pictures.

## Changing a diagram

Edit its Mermaid block here, then write the pictures from this folder:

```bash
node build.mjs
```

The build lays each diagram out itself instead of drawing it with Mermaid: lines at right angles, every label inside its frame and no two lines on top of each other. It lays each diagram out twice, the second time with every line fixed to the side of the state it met the first time, which lines states up under the lines that reach them, and keeps the layout whose lines cross and run through labels least. It reads frames, states, start and end dots and labelled arrows, written as in the blocks below. It needs Node.js with npm, which fetches the ELK layout library on the first run, and a Chromium browser, whose path `BROWSER` can give.

To write the draw.io files as well, add `--drawio`. This replaces the files in `drawio`, so a file changed by hand is lost unless it is committed or kept elsewhere first:

```bash
node build.mjs --drawio
```

## Figure 4.3.1.3 Quotation and order management

```mermaid
flowchart TD
    classDef start fill:#000,stroke:#000
    classDef stop stroke:#000
    subgraph order ["Order"]
        os(( )):::start -->|Sales creates the order| Draft(Draft)
        os -->|Customer submits the cart| Submitted(Submitted)
        Submitted -->|Sales claims the order| Claimed(Claimed)
        Claimed -->|Sales confirms the order| Confirmed(Confirmed)
        Draft -->|Sales confirms the order| Confirmed
        Confirmed -->|Report is issued| Completed(Completed)
        Submitted -->|Customer cancels| Cancelled(Cancelled)
        Claimed -->|Customer or Sales cancels| Cancelled
        Confirmed -->|Cancellation request is accepted| Cancelled
        Completed --> oe((( ))):::stop
        Cancelled --> oe
    end
    subgraph quotation ["Quotation"]
        qs(( )):::start -->|Sales sends the quotation| Sent(Sent)
        Sent -->|Customer accepts or pays| Accepted(Accepted)
        Sent -->|Customer declines with a reason| Declined(Declined)
        Sent -->|Sales sends a revision| Replaced(Replaced)
        Declined -->|Sales sends a revision| Replaced
        Sent -->|Payment deadline passes| Expired(Expired)
        Expired -->|Sales extends the deadline| Sent
        Accepted --> qe((( ))):::stop
        Replaced --> qe
    end
```

## Figure 4.3.2.3 Invoicing and payment collection

```mermaid
flowchart TD
    classDef start fill:#000,stroke:#000
    classDef stop stroke:#000
    subgraph invoice ["Invoice"]
        is(( )):::start -->|Invoice is posted| Posted(Posted)
        Posted -->|Part of the amount is paid| Partial(Partially paid)
        Posted -->|Full amount is paid| Paid(Paid)
        Partial -->|Remaining amount is paid| Paid
        Paid --> ie((( ))):::stop
    end
    subgraph payment ["Payment recorded by Sales"]
        ps(( )):::start -->|Sales records cash or a transfer| Pending(Pending)
        Pending -->|Accountant confirms| Confirmed(Confirmed)
        Pending -->|Accountant rejects with a reason| Rejected(Rejected)
        Confirmed --> pe((( ))):::stop
        Rejected --> pe
    end
    subgraph day ["Reconciliation day"]
        ds(( )):::start -->|Day starts| Open(Open)
        Open -->|Accountant locks the day| Locked(Locked)
        Locked --> de((( ))):::stop
    end
```

## Figure 4.3.3.3 Sample lifecycle and retention

```mermaid
flowchart TD
    classDef start fill:#000,stroke:#000
    classDef stop stroke:#000
    s(( )):::start -->|Test request is confirmed| Expected(Expected)
    Expected -->|Sample is unusable| Rejected(Rejected)
    Expected -->|Sample is insufficient| OnHold(On hold)
    Expected -->|Sample is good| Received(Received)
    OnHold -->|More sample is collected| Received
    Expected -->|Test request is cancelled| Cancelled(Cancelled)
    Received -->|Department receives the sample| Testing(Testing)
    Testing -->|Every result is sent for approval| Awaiting(Awaiting approval)
    Awaiting -->|Head rejects a result| Testing
    Awaiting -->|Every test is approved or cancelled| Completed(Completed)
    Completed -->|Report is issued| Reported(Reported)
    Reported -->|Sample is kept after testing| Retained(Retained)
    Reported -->|Sample is not kept| Disposed(Disposed)
    Retained -->|Retention period ends| Disposed
    Retained -->|Customer takes the sample back| Returned(Returned)
    Rejected --> e((( ))):::stop
    Cancelled --> e
    Disposed --> e
    Returned --> e
```

## Figure 4.3.4.3 Sample test and machine booking

```mermaid
flowchart TD
    classDef start fill:#000,stroke:#000
    classDef stop stroke:#000
    subgraph test ["Sample test"]
        ts(( )):::start -->|Department receives the sample| Waiting(Waiting)
        Waiting -->|Head assigns or tester claims| Assigned(Assigned)
        Waiting -->|Head outsources the test| Outsourced(Outsourced)
        Assigned -->|Booking starts| Testing(Testing)
        Testing -->|Tester sends the result| Entered(Result entered)
        Outsourced -->|Subcontractor's result is entered| Entered
        Entered -->|Head rejects the result| Testing
        Entered -->|Head approves the result| Approved(Approved)
        Waiting -->|Head cancels with a reason| TestCancelled(Cancelled)
        Assigned -->|Head cancels with a reason| TestCancelled
        Approved --> te((( ))):::stop
        TestCancelled --> te
    end
    subgraph booking ["Machine booking"]
        bs(( )):::start -->|Plan proposes a slot| Proposed(Proposed)
        Proposed -->|Head approves the booking| Scheduled(Scheduled)
        Scheduled -->|Machine becomes unavailable| Proposed
        Scheduled -->|Booking starts| InProgress(In progress)
        InProgress -->|Tester sends the result| Done(Done)
        Proposed -->|Test is cancelled| BookingCancelled(Cancelled)
        Scheduled -->|Booking is cancelled| BookingCancelled
        Done --> be((( ))):::stop
        BookingCancelled --> be
    end
```

## Figure 4.3.5.3 Test result and change request

```mermaid
flowchart TD
    classDef start fill:#000,stroke:#000
    classDef stop stroke:#000
    subgraph result ["Test result"]
        rs(( )):::start -->|Tester enters the result| Draft(Draft)
        Draft -->|Tester sends and signs| Awaiting(Awaiting approval)
        Awaiting -->|Tester withdraws| Draft
        Awaiting -->|Head approves| Approved(Approved)
        Awaiting -->|Head rejects with a reason| Rejected(Rejected)
        Approved --> re((( ))):::stop
        Rejected --> re
    end
    subgraph change ["Change request"]
        cs(( )):::start -->|Requester gives the change and reason| Requested(Requested)
        Requested -->|Approvers sign| ChangeApproved(Approved)
        Requested -->|An approver rejects with a reason| ChangeRejected(Rejected)
        ChangeApproved -->|New version is created| Applied(Applied)
        Applied --> ce((( ))):::stop
        ChangeRejected --> ce
    end
```

## Figure 4.3.6.3 Test report lifecycle

```mermaid
flowchart TD
    classDef start fill:#000,stroke:#000
    classDef stop stroke:#000
    s(( )):::start -->|Every test is approved or cancelled| Draft(Draft)
    Draft -->|Lab head starts signing the prepared PDF| Signing(Signing)
    Signing -->|Lab head rejects with a reason| Draft
    Signing -->|Lab head gives the final approval| Pending(Pending digital signing)
    Pending -->|Signed PDF is stored| Issued(Issued)
    Issued -->|Replacement report is issued| Replaced(Replaced)
    Issued --> e((( ))):::stop
    Replaced --> e
```

## Figure 4.3.7.3 Document lock

```mermaid
flowchart TD
    classDef start fill:#000,stroke:#000
    classDef stop stroke:#000
    s(( )):::start -->|User opens a document to edit| Active(Active)
    Active -->|User saves, cancels or leaves| Released(Released)
    Active -->|Administrator releases the lock| Released
    Active -->|No activity for 30 minutes| Expired(Expired)
    Released --> e((( ))):::stop
    Expired --> e
```

## Figure 4.3.8.3 Upload and result-file version

```mermaid
flowchart TD
    classDef start fill:#000,stroke:#000
    classDef stop stroke:#000
    subgraph upload ["Upload"]
        us(( )):::start -->|Medilab Sync announces the upload| Prepared(Prepared)
        Prepared -->|Medilab Sync finishes the upload| Verifying(Verifying)
        Prepared -->|Upload times out| Expired(Expired)
        Verifying -->|Based on the current version| Completed(Completed)
        Verifying -->|A colleague changed the file first| Conflict(Conflict)
        Verifying -->|Content equals the current version| Unchanged(Unchanged)
        Verifying -->|Content does not match its hash| Failed(Failed)
        Verifying -->|File breaks the folder rules| Refused(Refused)
        Completed --> ue((( ))):::stop
        Conflict --> ue
        Unchanged --> ue
        Failed --> ue
        Refused --> ue
        Expired --> ue
    end
    subgraph version ["Result-file version"]
        vs(( )):::start -->|New version is saved| NotSigned(Not signed)
        NotSigned -->|Signing is requested| BeingSigned(Being signed)
        BeingSigned -->|Head signs the version| Signed(Signed)
        BeingSigned -->|Head rejects with a reason| VersionRejected(Rejected)
        Signed --> ve((( ))):::stop
        VersionRejected --> ve
    end
```

## Related documents

- [Sequence diagrams](../sequence-diagram/readme.md)
- [Reports](../readme.md)
