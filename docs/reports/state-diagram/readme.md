# State diagrams

The state diagrams of the detailed design in the capstone report, one per design area. Each state is a status the system stores for the record the diagram names.

## Reading a diagram

- A black dot starts a lifecycle and a ringed dot ends it.
- A box is a state and an arrow is the event that moves the record to its next state.
- A frame holds the lifecycle of one record when a figure shows more than one.

## Files

- [drawio](drawio): each diagram as a draw.io file, laid out by hand. These are what the pictures are made from.
- [final](final): the picture of each diagram, named with its figure number in the report.
- [build.mjs](build.mjs): the script that writes the pictures, and a first layout of a diagram.

## Changing a diagram

Open its file in `drawio` with draw.io desktop and change it there, then write the pictures from this folder:

```bash
node build.mjs
```

The build needs Node.js and draw.io desktop, whose path `DRAWIO` can give.

## How the diagrams are laid out

- Black lines on white, at right angles, with as few corners as the layout allows.
- One start dot and one end dot for each lifecycle, of the same size.
- The main path runs straight down the middle; branches leave it to the left and right.
- A line reaches a state in the middle of a side, and lines to the end dot join before they reach it.
- A label sits on its line and never crosses a frame or another line.
- Each frame carries the name of its record and its content sits in the middle of it.

## Starting a diagram from its states

The Mermaid blocks below list the states and events of each diagram. With `--drawio`, the build lays each block out with the ELK layout library and writes it as a draw.io file to finish by hand. This replaces every file in `drawio`, so use it only for a new diagram, on a copy of this folder or with the hand-made files committed first:

```bash
node build.mjs --drawio
```

It needs npm as well, which fetches the ELK layout library on the first run.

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
        Testing -->|Head outsources the test before any result| Outsourced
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
        Proposed -->|Plan reserves it for the tester, or the head approves a slot the tester picked| Scheduled(Scheduled)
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
    Pending -->|Lab head issues it with their signing code| Issued
    Issued -->|Delivery is recorded| Sent(Sent to customer)
    Issued -->|Replacement report is issued| Replaced(Replaced)
    Sent -->|Replacement report is issued| Replaced
    Issued --> e((( ))):::stop
    Sent --> e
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

## Figure 4.3.9.3 Subcontract dispatch and outsourced test

```mermaid
flowchart TD
    classDef start fill:#000,stroke:#000
    classDef stop stroke:#000
    subgraph dispatch ["Subcontract dispatch"]
        ds(( )):::start -->|Head creates the dispatch| Draft(Draft)
        Draft -->|Sample delivery staff sends| Sent(Sent)
        Sent -->|Subcontractor confirms receipt| Received(Received)
        Draft -->|Head cancels before sending| DCancelled(Cancelled)
        Sent -->|Cancelled or delivery fails| DCancelled
        Received --> de((( ))):::stop
        DCancelled --> de
    end
    subgraph outsourced ["Outsourced sample test"]
        os(( )):::start -->|Department receives the sample| Waiting(Waiting)
        Waiting -->|Head outsources the test| Outsourced(Outsourced)
        Outsourced -->|Subcontractor enters the result| Entered(Result entered)
        Entered -->|Head rejects with a reason| Outsourced
        Entered -->|Head approves the result| Approved(Approved)
        Outsourced -->|Request is cancelled| TCancelled(Cancelled)
        Approved --> oe((( ))):::stop
        TCancelled --> oe
    end
```

## Figure 4.3.10.3 Collection run, staged record and report template

```mermaid
flowchart TD
    classDef start fill:#000,stroke:#000
    classDef stop stroke:#000
    subgraph run ["Collection run"]
        rs(( )):::start -->|Administrator creates the run| RDraft(Draft)
        RDraft -->|Administrator starts the run| Running(Running)
        Running -->|Every page finishes| Done(Done)
        Running -->|Crawl fails| Failed(Failed)
        Running -->|Administrator cancels| RCancelled(Cancelled)
        Done --> re((( ))):::stop
        Failed --> re
        RCancelled --> re
    end
    subgraph staged ["Staged record"]
        ss(( )):::start -->|Run stages a candidate| Review(To review)
        Review -->|Reviewer accepts| Accepted(Accepted)
        Review -->|Reviewer rejects with a reason| Rejected(Rejected)
        Rejected -->|Administrator reopens| Review
        Review -->|Newer run replaces it| Superseded(Superseded)
        Accepted --> se((( ))):::stop
        Rejected --> se
        Superseded --> se
    end
    subgraph template ["Report template version"]
        ts(( )):::start -->|Administrator creates a version| TDraft(Draft)
        TDraft -->|Validated in ONLYOFFICE| Available(Available)
        Available -->|Administrator archives| Archived(Archived)
        Archived --> te((( ))):::stop
    end
```

## Figure 4.3.11.3 Support request and customer email delivery

```mermaid
flowchart TD
    classDef start fill:#000,stroke:#000
    classDef stop stroke:#000
    subgraph support ["Support request"]
        ss(( )):::start -->|Customer opens the request| Open(Open)
        Open -->|Sales replies| Answered(Answered)
        Answered -->|Customer writes again| Open
        Open -->|Sales closes| Closed(Closed)
        Answered -->|Sales closes| Closed
        Closed --> se((( ))):::stop
    end
    subgraph email ["Customer email address"]
        es(( )):::start -->|Customer registers or confirms| Active(Active)
        Active -->|Mandatory email bounces| Bounced(Bounced)
        Bounced -->|Sales updates address| Corrected(Corrected)
        Corrected -->|Customer opens confirmation link| Active
        Active --> ee((( ))):::stop
    end
```

## Figure 4.3.12.3 Push delivery and mobile device token

```mermaid
flowchart TD
    classDef start fill:#000,stroke:#000
    classDef stop stroke:#000
    subgraph push ["Push delivery"]
        ps(( )):::start -->|Event queues a notification| Pending(Pending)
        Pending -->|FCM accepts the message| Sent(Sent)
        Pending -->|Device signed out or revoked| Skipped(Skipped)
        Pending -->|FCM returns an error| PFailed(Failed)
        PFailed -->|Retry succeeds| Sent
        Sent --> pe((( ))):::stop
        Skipped --> pe
        PFailed --> pe
    end
    subgraph token ["Mobile device token"]
        ts(( )):::start -->|App registers FCM token| Active(Active)
        Active -->|Sign-out, revoke or invalid token| TurnedOff(Turned off)
        TurnedOff -->|App registers new token| Active
        TurnedOff --> te((( ))):::stop
    end
```

## Related documents

- [Swimlane diagrams](../swimlane-diagram/readme.md)
- [Reports](../readme.md)
