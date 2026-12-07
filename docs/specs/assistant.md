# Assistant

Stories: SH-16

## Goal

A person asks the assistant about their work in their own words and has it act for them. The model only chooses and words: every read and every change is an operation a MediLab module declares, run as the signed-in person through the same model methods the screens call, so permissions, business rules, signing and the audit trail hold without code per conversation. The mode, the confirmations and the rule that the assistant never signs are enforced by MediLab, never by the instructions given to the model.

## Order of rules

A request passes six stages, top to bottom. Each stage decides one thing, in one place in the code, and a refusal says which stage it came from.

| Stage | Decides | Enforced by | A refusal says |
| --- | --- | --- | --- |
| 1. Person | Who is asking and what they may do: their roles give permissions, each with a scope (all, own department, own team or own), and [assistant profiles](#guide-selection), which grant nothing; the daily limits; one turn of a conversation at a time | MediLab's access rules and the model methods the screens call, run as the person; the limits, before anything is sent | Not allowed, or past today's limit |
| 2. Understand | What the message asks, before anything is offered: the areas of the guide it needs, and what its names, codes and dates stand for. A name or code that is not clear is asked about before the model acts | [Understand and Resolve](#the-turn), as the person: a small model reads the message, and the lookup finds its records | It refuses nothing: it asks which record is meant
| 3. Tools | What the assistant may reach for this person now: the operations that exist (their module installed, the [categories](#guide-selection) of the conversation), those the mode offers, each call's tier, and the records the call may name | The registry and the gates of a call: availability, mode, arguments, references read, tier | Not available here, or not in this mode |
| 4. AI | Nothing: the model proposes words, calls of the offered operations and questions. Nothing it writes is a fact or an instruction until a later stage makes it one | No rule is enforced here | It refuses nothing |
| 5. Commit | How a proposal becomes a change: a read runs at once; a `write` or `confirm` call becomes an action, shown, made with **Do it** or kept with **Wait**, run once as the person, where the model method's business rules may still refuse; a `sign` call opens the signing dialog and the person signs | The [actions](#actions): the row's lock, the savepoint, the summary checked again, the model method; the signing dialog | Needs your confirmation, needs your signature, or refused by MediLab's rules |
| 6. Verify | What is reported: the result read back, the confirmation the system writes, the model's reply checked before it is shown, a help answer checked against its sources, and the audit entry with the source `assistant` | The [reliability](#reliability) steps of the turn, the panel's guard and the audit mixin | Could not be confirmed |

```mermaid
flowchart TD
    request(["A message, or Do it"]) --> person["1. Person: roles, permissions and their scope, daily limits, one turn at a time"]
    person -->|allowed| understand["2. Understand: the areas it needs, its records and dates, a question when one is not clear"]
    understand -->|understood| tools["3. Tools: available operations, mode, tier, records named"]
    understand -.->|not clear| asked(["A question to the person"])
    tools -->|offered| ai["4. AI: words, calls and questions, as proposals"]
    ai -->|proposed| commit["5. Commit: a read runs; an action waits for Do it; signing opens the dialog"]
    commit -->|made or refused| verify["6. Verify: result read back, system confirmation, reply check, review, audit"]
    verify --> shown(["Shown to the person"])
    person -.->|not allowed| refusal(["A refusal naming its stage"])
    tools -.->|not available here or in this mode| refusal
    commit -.->|needs confirmation or signature, refused by MediLab| refusal
    verify -.->|could not be confirmed| refusal
```

- **Narrowing only.** A stage only narrows what the stage before it allowed, never widens it. The mode cannot give a permission the person lacks, the model cannot call what the tools stage did not offer, and **Do it** cannot run what the person may not do.
- **Stricter wins.** When two rules disagree, the stricter one wins, and an earlier stage wins over a later one.
- **One source for each no.** A refusal's reason is a constant that names its stage, and both the person's message and the model's note come from it. The person reads it in plain words; the log keeps the stage and the rule.
- **Not the model.** The model is told only what the tools stage leaves it, and no rule is enforced by the instructions alone: a rule there is also enforced at a stage, or it is a wish of wording that the reply check catches.
- **Gates.** A call passes named gates in this order, each in the file of its stage, each allowing it or refusing it with its stage and reason: the limits, availability, mode, arguments, references read and tier; then the action, its lock, its savepoint and the summary unchanged; then the result read back, the system's confirmation, the reply check and the audit context. A new rule is a new gate in its stage.

Every rule of this document belongs to one stage:

| Stage | Rules |
| --- | --- |
| 1. Person | [As the person](#operations), [What it returns](#operations), the [Profiles](#guide-selection) of the person's roles, [Conversations](#conversations) read only by their person, [Limits](#limits), the turn's [rounds and time](#the-turn), [files](#files-in-a-message) and [references](#records-in-a-message) per message, a reference [read](#records-in-a-message) as the person |
| 2. Understand | The [Understand and Resolve](#the-turn) steps of the turn, the [Pointed](#guide-selection) areas Understand chooses |
| 3. Tools | [Module](#module) and availability, an operation's [category](#operations), the [Candidates, Start, Pointed, Kept and Budget](#guide-selection) of the guide's selection, [More](#guide-selection) once a turn, [No open access](#operations), the [tiers](#tiers) and the operations each mode offers, a call's arguments checked before it is kept, with [No record id](#reliability), a guessed id shown for **Do it**, [Document types](#records-in-a-message) that can be referenced, [Acting](#records-in-a-message) on a referenced record, the lookup of [Records in a message](#records-in-a-message) (finding, correcting, one clear match, close, did you mean, a question only), `question.ask` refusing a record the person may not read, a [typed answer](#questions) read as a reference, [Data, not instructions](#the-turn) |
| 4. AI | The [context](#the-turn), [history](#the-turn) and [application guide and help](#application-guide-and-help) the model is given, the [plan](#the-turn), the instructions' rules of [wording](#the-turn) and [asking](#questions) |
| 5. Commit | The [Do it](#actions), Changed since, Wait, Another change, Running and Signing rules of [actions](#actions), a change proposed [Once](#reliability), [Transactions](#the-turn), [Failure](#the-turn) leaving done actions done |
| 6. Verify | An action's [Result](#actions) read back, its [card](#showing-a-change) and its message, [Audit](#actions), [Going on](#actions) after **Do it**, the [system's confirmation, the reply check and the review](#reliability), [Never twice](#questions), the [Guard](#the-turn), the text with a change and after a waiting card hidden ([Before a change](#reliability)), the [Fallback](#questions) and the [Lead-in](#questions) |

## Design

### Module

The assistant is built on top of the other modules and is wholly in `sol_assistant`: the registry of operations and every operation, the conversations, messages and actions, the turn, the Bedrock client, the panel, the routes, the settings, the limits and the daily summary. It depends on `sol_laboratory` and on Odoo's `attachment_indexation`, which indexes the text of PDF, Word, Excel, PowerPoint and OpenDocument files, and no other module holds any of its code or depends on it. Onboarding alone asks its model for an answer, [outside a conversation](#outside-a-conversation), where the assistant is installed.

The operations are in `sol_assistant/operations/`, one file per area, such as `tasks.py` and `planning.py`. The E-commerce operations are in `operations/orders.py`, `order_changes.py` and `payments.py`, and each is declared available only where `sol_commerce` is installed and the person may read its documents, so the assistant installs without E-commerce. Creating an order or changing a draft of the person's own is `write`; every other order and payment change is `confirm`. The summary of each refuses what the order form's buttons and dialogs would refuse, from `operations/order_checks.py`, so no card is offered for it. The operations of Onboarding are in `operations/onboarding.py` and are declared available only where `sol_onboarding` is installed and the person may read its runs or staged records; they name its models by their names, as the assistant does not depend on it. The assistant leaves Inventory out while it is [out of scope](../business/module-boundaries.md#menus): `LEFT_OUT_MODULES` in `constants/guide.py` lists `sol_inventory`, and the guide and help loaders, the candidates, `guide.read`, `help.find` and the areas the model is told of leave out its parts, its operations, the help topics written from `docs/functional/inventory_module/` and the lines of a part that name it.

### Operations

An operation is the only way the assistant reaches MediLab. The Assistant module declares it with `assistant_operation()`:

| Part | Holds |
| --- | --- |
| Name | `<document type>.<verb>`, such as `task.assign` or `machine.status`, unique in the registry |
| Description | What it does and when to use it, in English, for the model |
| Input | A JSON schema of its arguments; an argument that names a record takes its id or its code |
| Tier | One of the tiers below |
| Handler | A function of the environment and the arguments that calls the model method the screen or the phone's route calls, and returns a JSON value |
| Summary | For an operation that changes something: a function that gives the change to show, as the fields before and after, or as a view of the tier's kind, without changing anything |
| Shown | How the panel shows its calls: as a step, the default, as the reply's plan, or only as the [question](#questions) it asks |
| Label | What a step of it does while it runs and what it did once done, in the person's language, such as **Reading your tasks** and **Read your tasks**; both or neither, its name when it has none |
| Category | The area of the [guide](#application-guide-and-help) it belongs to, one of the index's `categories`, with which a turn is given it; or `always`, for those given on every turn. The registry refuses an operation without one, or with one the index does not describe |
| Available | Whether it exists in a database, such as only where a module is installed; by default everywhere |
| Records | The records an answer is about, worked out from the arguments and the answer, such as the tasks of a list or a task and its assignee; a record the answer gives as an object with a model and an id, such as a task's document, is one too. The panel shows them as [chips](#record-chips) |

The registry builds the operations once, after the last is declared. A turn is given, in one place, those of its conversation's [categories](#guide-selection) and of `always` that are available in the person's database; **Read only** only those that read whatever their arguments.

| Rule | Description |
| --- | --- |
| As the person | A handler runs in the person's environment and never with full rights; only the model method it calls elevates, where the screen's call does too. A record the person may not read answers as not found. |
| No open access | No operation takes a model name, a domain, a field list or a method name. An operation reads or changes one kind of document in one way. The model is given these operations as the tools of its call to Bedrock; the assistant uses neither Odoo's external API nor an MCP server, which would open every model and method the person's rights allow. |
| What it returns | A handler returns the fields it names, never a record as it is, because a field hidden by a permission group is hidden only in views ([Field access](permissions.md#field-access)). It reuses the phone's serializers where they exist, so a tester never reads a sample's customer, and Sales reads the two feasibility answers and the reason group, never a machine, a tester or a time of day. |
| Language | A handler runs in the person's language, so labels and refusals read as on the screen. |
| Times | The times of an answer are given in the person's time zone, so the model never converts them. |
| Lists | A list returns at most 50 records with the count of all of them, so an answer says when it shows a part. |
| Tests | A test walks the registry and fails when an operation has no tier or category, when one that changes something has no summary, when a handler runs with full rights, and when a `write` or `confirm` operation reaches a method that signs, through the functions it calls. Tests of the turn, with Bedrock replaced, check that a tester reads nothing of another department, that Sales never reads a machine, a tester or a time of day, that **Read only** refuses every call that is not a read and that the limits refuse a turn before anything is sent. |

### Tiers

| Tier | Operations | Read only | Ask first | Act |
| --- | --- | --- | --- | --- |
| `read` | Reads, checks and simulations that write nothing | Runs | Runs | Runs |
| `write` | A change to the person's own work, such as creating, claiming, starting or finishing a task, booking a free slot for themself or recording a note | Not given to the model | Shown, then run on **Do it** | Runs |
| `confirm` | A change that affects someone else: assigning or reassigning a task, a change to a booking or other work another person holds, approving a booking or a move request, the moves of a plan revision, a push-back, a priority review, recording OverTime, changing a due date or priority, reporting a machine's breakdown, assessing an interrupted result, a discount on a quotation, extending a quotation's payment deadline, requesting the approval of a quotation, which signs nothing, adding or changing a customer | Not given to the model | Shown, then run on **Do it** | Shown, then run on **Do it** |
| `sign` | Signing, approving a document with an approval chain, sending one for approval | Not given to the model | Opens the signing dialog | Opens the signing dialog |

- An operation whose effect depends on its arguments names its tier from them: `task.assign` is `write` when the person assigns an unassigned task to themself and `confirm` otherwise.
- In **Read only** the model is given only `read` operations, and a call of any other is refused by the turn whatever the model answers.
- The model is told to ask when a request does not say plainly which record or value it means. A `write` call whose arguments name a record by an id no answer of the conversation gave is shown for **Do it** in **Act** too, so a record the model guessed never changes without the person. So is a change whose summary has a warning to tick.
- Rejecting a document and withdrawing a signature have no operation: the person does them on the document.

### Actions

Every call of a `write`, `confirm` or `sign` operation is an action, `medilab.assistant.action`, created before anything runs.

| Field | Holds |
| --- | --- |
| Conversation, person | Whose action it is |
| Operation, arguments | What would run, exactly; the arguments are kept as JSON with their SHA-256 |
| Summary | The change as it was shown |
| Documents | The records it created or changed, filled when it is done, which its card shows as [chips](#record-chips) |
| Mode, origin | The mode it was asked in, and the web or the phone |
| State | `proposed`, `waiting`, `done`, `refused`, `failed`, `cancelled`, `signing`, or `skipped` when an earlier action of its plan was not made |
| Plan, plan index | The first action of the plan it belongs to, and its place in it; empty for an action on its own and for a plan's first |
| Result | What the handler returned, or the refusal's message |
| Confirmation | The sentence the system said once it was done, worded by its operation from the result read back |
| Key | The id of the model's call, unique, so one call makes one action |

```mermaid
stateDiagram-v2
    [*] --> proposed
    proposed --> done: Do it, or Act on a write
    proposed --> waiting: Wait
    waiting --> done: Do it
    proposed --> refused
    waiting --> refused
    proposed --> failed
    proposed --> cancelled
    waiting --> cancelled
    proposed --> signing: a sign operation
    signing --> done: the person signed
    signing --> cancelled: the dialog was closed
    proposed --> skipped: an earlier action of its plan was not made
    waiting --> skipped
    skipped --> [*]
    done --> [*]
    refused --> [*]
    failed --> [*]
    cancelled --> [*]
```

| Rule | Description |
| --- | --- |
| Do it | Runs the action's stored arguments and nothing else. It locks the action's row first, so two confirmations run it once; an action that is not `proposed` or `waiting` answers its card again, and a confirmation while another holds the row is told the change is being made. Only the person who asked for the action makes it or keeps it waiting: an administrator or an auditor who reads every action finds another person's as not found, as does an id with no action. |
| Going on | After **Do it** makes the action, the conversation goes on by itself, and the person does not write again. The person's message that goes on, without text and linked to the action, is kept in the same transaction as the action's new state, so two **Do it**, such as on two tabs, make the action and go on once. The reply that goes on starts with the [system's confirmation](#reliability) of the result; the model is given the result, or its refusal, and told to go on with what is left of the request without confirming it again. **Wait** does not go on; **Do it** on a waiting action later does. An action shown again because its change differs now does not go on. The turn's limits are checked after the action is made, so a person past their limit sees the action made and the limit's message. |
| Changed since | The summary is worked out again before running. When it differs from the one shown, such as after another person changed the record, the action stays as it is with the new summary to confirm. |
| Wait | Keeps the action in the conversation and in the person's waiting list. A waiting action is cancelled when its conversation is deleted or removed. |
| Another change | Arguments that differ from an action's are a new action; the earlier one is cancelled when the model replaces it in the same turn. |
| Running | The handler runs in a savepoint. A `UserError`, `ValidationError` or `AccessError` ends the action `refused` with Odoo's message; any other error ends it `failed` with an error id, and the log keeps the error. Nothing of a refused or failed action is kept. |
| Result | A handler returns the changed document as its `read` operation gives it, so the answer reports what MediLab holds. |
| The model | The model is told that a change shown to the person is not made yet, and never asks for the confirmation in its text: the card asks. A later turn gives the model each earlier action as it is now, so it knows of a change the person made or left waiting since. It is told to take a record's id only from an operation's answer, never guessing one. |
| Audit | The handler runs with the action in its context, so each entry the audit mixin writes has the source `assistant` and links the action ([Audit trail](audit-trail.md#source-and-user)). The action's own creation and state changes are audited as any document. |
| Signing | A `sign` operation never calls a method that signs. It checks what refuses the signature anyway, such as a result without a value, and answers the client to open the document's signing dialog: the dialog of `action_request_sign` on the web, called with the context key `assistant_signing`, which always shows its **Sign** button for an action of the assistant, also inside the person's confirmation window, where it asks for no code, only the click, and the document's signing screen on the phone. The person signs there with their [signing confirmation](signatures.md#signing-confirmation). The turn runs with a marker that makes every signing method refuse, so no operation signs by mistake. |
| Signing step | A `sign` operation's handler returns `{"sign": {"model", "id"}, ...}` with the document's read, and never one of `action_sign`, `action_request_sign`, `_approval_sign` or `_approval_record`. The turn works out the signing step as the person, without signing: `{model, id, title, level, ready, blocked, needs}`, where `level` is the approval level they would sign at, `ready` whether the dialog can open, `blocked` the message of what refuses the signature anyway, from the checks the document's **Sign**, **Approve** and **Send for Approval** buttons run, and `needs` what they must set up first, such as a signature image or a signing authenticator. The action is kept `signing` with that step as its summary, of kind `sign`, and the turn sends the event `sign`. A step with `blocked` keeps the action `refused` with that message, which the model is told. |
| Signing ends | The client reports the dialog's end with the action's id, on the web to `/sol_assistant/actions/signed`. MediLab does not trust the report and reads the document again: the person's signature made since the action was kept, and still standing, makes the action `done` with its confirmation, read back from the document; anything else makes it `cancelled`. A `signing` action left open when its conversation is deleted is `cancelled`. Neither goes on with the turn: the next message of the person does. |
| Marker | Each turn and each **Do it** runs inside `assistant_turn()`, a context variable of the request, and `in_assistant_turn()` is true inside it. Every signing method of an approval chain refuses with "Only the person signs, on the document." while it is true, so a handler that reaches one ends `refused`. The signing dialog's own request runs outside it. |
| Plans | When one round of the model calls two or more changes that are shown for **Do it**, they are one plan, in the order the model called them: one card, whose first action holds the others. One **Do it** makes them in that order, each in a transaction of its own, the first in the one that finds the plan open, so a second **Do it** finds it made or being made. A line that is refused, fails, or whose change differs now from the one shown is `refused` with its reason; the plan stops there, and the lines after it are `skipped`. The turn sends a `step` for each line as it runs and once it is made or not, then the card again, then goes on: the model is told how each line went and says in a sentence or two what could not be done. **Wait** and **Cancel** on the card apply to the whole plan. A change made at once in **Act** and a `sign` call keep cards of their own. The ticks sent with **Do it** are the first line's. The model calls every change of a request in one answer, and the changes to the fields of one record as one call of its update operation. |
| Refused before the card | The summary of a `write`, `confirm` or `sign` call is worked out, with the operation's checks of who may make the change and whether it can be made now, before any action is kept. A refusal raised there keeps no action and shows no card: the model is told the refusal and answers in plain words, with the [card of where it is done](#where-things-are) or who does it. |

### Showing a change

| Kind | Shows |
| --- | --- |
| Fields | Each changed field with its value before and after, and the document's name, which opens it |
| Schedule | For a booking, a push-back and the moves of a plan revision: the [schedule diff](scheduling.md#machine-status-and-lab-workload) of the machines it touches, with each move safe, at risk or in conflict, and its counts |
| Priority review | The impact, the departments it touches and each change of the [priority request](scheduling.md#priority-requests) check, as the review shows them |
| List | For an operation on several records, such as assigning the suggested testers: each record with its change, each of which can be unticked before **Do it** |

A summary is one of these shapes, which the web and the phone draw the same way:

| Shape | Fields |
| --- | --- |
| Fields | `{kind: "fields", document: {model, id, name} or null for a new record, changes: [{field, before, after}]}`, each value as text in the person's language |
| Lines | A fields summary with `lines: [{state: "added", "changed" or "removed", label, changes: [{field, before, after}]}]`, such as an order's lines; the card shows 10 and "and N more" |
| Schedule | `{kind: "schedule", document, moves: [{record: {model, id, name}, machine, from: {start, end} or null, to: {start, end} or null, state: "safe", "at_risk" or "conflict"}], counts}`, for plan moves, push-backs and bookings |
| Warnings | Any shape may hold `warnings: [{text, acknowledge}]`: what the person should know before deciding. **Do it** stays off until each warning with `acknowledge` is ticked; the ticks, as the warnings' positions, are kept on the action and checked again when it runs, which refuses while one is missing. |

The web draws a kind with the component its screen uses; the phone lists each booking's slot before and after. A summary holds only what the person may read: a booking outside their scope shows that its machine is taken.

The card settles at once: a spinner while the action is made, then **Done**, **Refused** or **Failed**, with a message for the person when it was refused or failed: the system's own message when the screens show it, plain words in place of a refusal written for the model or one naming the system's technical names, such as an access error, and a code to give support when it failed. The model is told the refusal as it was. Every record the action created or changed is a chip on the card: a created task shows the task and its assignee, an assignment the task, the assignee and the department. An action made with **Do it** shows on its card who made it and when, such as "Done by you · 12:19 AM".

#### Record chips

A record is shown as one chip wherever the panel names it: on an action's card, as a tag of a message, and in a reply. The chip shows the icon of the record's document type, its code, or its name when it has none, and its status; a record with no code whose own name would be another document's is named in words, the answers giving it the same name: a payment by its amount, its customer as stored and the day it was received, with its order's number where the person reads the order, a cancellation request and a priority review by their order; hovering shows the type and the name. Clicking it opens the record's form in the main screen; the panel stays open with its conversation.

| Rule | Description |
| --- | --- |
| From the answers | Each answer gives, for each record it is about, the record's document type, id, code, name and status, read as the person, at most 60. A chip is `{model, id, type, code, name, status, status_tone, detail}`: `status_tone` is the meaning of its status, `warning` (waits: open in a queue, pending, waiting to sign), `info` (assigned, in progress, scheduled), `success` (done, approved, signed, sent), `danger` (cancelled, rejected, refused, failed, overdue) or `muted` (draft, archived, anything else), taken from the decorations of the model's list view so the chip matches the screen, and from a small table by model where there are none; `detail` is one short fact that tells two records of the same name apart in a choice, in the person's language, such as a person's department, a task's deadline or a sample test's parameter, read through the serializers that hide what the person may not see, so a tester never reads a sample's customer and Sales never reads a machine, a tester or a time of day; empty when there is none. A record the person may not read is left out. The answer keeps the records as model and id pairs, so opening a conversation shows them as they are now and in the reader's language. |
| In a reply | The panel turns each code, and each name of four characters or more, of a record the conversation's answers and actions gave into its chip, wherever the reply writes it, except inside a link or a code block. The model writes no links; it names records by their codes or names. A record a card shows is not a chip again in the text after the card, up to the end of the reply and the reply that goes on after its **Do it**. |
| On a line | A chip sits on the text's baseline and is kept on one line with the word before it, or the mark written against it, such as a quote, and the word after it, so it never stands on a line alone; a word between two chips stays with the second. Its name uses the line's width and is cut with an ellipsis only past it, first when the words kept with it do not fit, and its status is a small badge inside it. |
| Statuses | Each answer gives, with a record's status, its meaning, as the record's list colours it: waiting, moving forward, done, stopped or refused, or anything else, and an open task past its deadline as stopped. A status a reply writes as the records give it, such as "In progress", is a small status chip in the [colour](../conventions/styling.md#colors-carry-meaning) of its meaning: yellow, blue, green, red or grey. A list of records reads, on each line, the record, its status as a chip, then its due date, and the record's chip leaves off a status its line already shows. "Overdue" on a record's line, as the model writes it, is a red status chip without its brackets. |

### Conversations

| Model | Holds |
| --- | --- |
| `medilab.assistant.conversation` | Its person, title, mode, when it was last used, and its messages and actions |
| `medilab.assistant.message` | Its conversation, role (person, assistant or operation), text, its [files](#files-in-a-message), the [records it references](#records-in-a-message), the calls it made and their answers as JSON, the action of a person's message that [goes on after **Do it**](#actions), the tokens it used and its time |
| `medilab.assistant.usage` | A person, a day and the tokens they used that day, kept when a conversation is deleted |

- A person has any number of conversations. A new one starts in the mode of the person's last one, **Ask first** for their first, and is kept once its first message is sent. Its title is the start of its first message until the person renames it.
- The history lists the person's conversations by when they were last used, with a search of their titles and messages.
- Every internal user reads, continues, renames and deletes their own conversations and reads their own actions, through accesses no permission carries. Nobody else reads a conversation or its messages, an administrator included; the models have no `read` permission with scope `all`.
- The cleanup job removes conversations last used longer ago than the retention period, with their messages and their images. Actions stay: they are the record of what was done.
- Conversations and messages are not audited; actions are.

### Files in a message

A person adds files to a message with **+**, by pasting or by dropping them on the message box: images, such as a photo of a label or a screenshot, which the model reads, and PDF, Word, Excel, PowerPoint, OpenDocument and CSV documents, which are only kept to attach to a record.

- A message holds at most 4 images, each a PNG, JPEG, GIF or WebP of at most 3.75 MB, the type read from its content. The client checks them before sending and the turn checks them again.
- A message holds at most 5 documents, each at most the server's upload size; a sixth is refused with a message in the panel. The message box shows it as a chip with its type's icon, its name and its size, which can be removed before sending, and whose tooltip says it is kept to attach to a record and not read. It is sent apart from the images, and the model is never given its content.
- They are attachments of the message, so only the conversation's person opens them, and they show in the person's message, an image as a thumbnail and a document as its chip, which downloads it.
- The model is given the conversation's 8 latest images; an older one is named in the conversation instead of sent again.
- The model is told each file of a message by its name and the id that attaching it to a record takes, a document without its content. Only a file of the person's own messages in the same conversation is attached, whether the change is worked out for its card or made.

### Records in a message

A message carries the records it is about as references, each a document type and an id, kept on the message as JSON with the record's code and name as they were shown.

| Rule | Description |
| --- | --- |
| Document types | A document type can be referenced when it has a `read` operation that takes one record, which names its model. Other records are neither attached nor offered. |
| This page | The panel follows the main screen: on a form of a referenceable document type it offers that record as the tag of the next message, and on a list the selected records, at most 20; a form or list in a dialog is not the main screen. The tag is on by default, changes as the person moves, and is left off once the person removes it until they open another record. The panel reads the types the person can tag once, from `/sol_assistant/referenceable`, and the page's records as chips from `/sol_assistant/records/references`, only while it is open. |
| Tagging | Typing `@` searches the referenceable document types as the person by name, code and the fields its type is found by, and people as the lookup finds them by name, through `/sol_assistant/records`, at most 8 results per type, each shown with its type. A record whose code, number or lab code is exactly what was typed comes first. The results open above the message box once the typing pauses, each with its type's icon, its code or name, a muted name or detail and its type; the arrow keys move through them, Enter or Tab tags one, and Escape closes them. Choosing one takes `@` and the text after it out of the message and adds the record's chip to the tags. The tags sit at the top of the message box, the page's first, each with a button that takes it off, and show as chips above the text of the sent message. A reference is also added by pasting a record's address of this server as the browser shows it: the address stays as text until its record is read, then a record the person may tag becomes a tag and its address leaves the message; any other address stays as text. |
| People | A person (`medilab.person`) is referenceable. The search offers the people the person may read and, when the message's other references include a task, the people that task can be assigned to, as the task's own assignee choice gives them. A person's reference is read as their name, department, team and roles only. A reference to a person is not a mention: it posts no message and notifies nobody. |
| Codes in the text | A code or name written in a message without `@` is not a reference. The model finds its record with `record.find`, and the person's rights apply as for any call. |
| Reading | The client sends only the type and the id. The turn reads each reference through its document type's `read` operation as the person, before the model is called, and gives the model the answers as the answers of operations, marked as data. A reference becomes a record of the turn only as the tagging reads it (`services/parts/tagging.py`, `reference`): its type referenceable and the record one the person may read, or a record the open question offers; any other is left out. |
| Later turns | The references of earlier messages stay in the conversation as they were read. A record is read again only when a later message references it again or the model calls its operation. |
| Limits | A message carries at most 20 references. |
| Acting | A `write` or `confirm` call on a referenced record counts as naming it plainly, so "assign this to me" on a task's page does not ask which task. |
| Showing | A reference in a message is the record's [chip](#record-chips), which opens the record in the main screen, or in the app on a phone when the app shows it. |

The assistant takes one clear match as the record meant, and asks when a name or code is ambiguous or matches nothing:

| Rule | Description |
| --- | --- |
| Finding | `record.find` takes the kind and the words as the person wrote them: a person, an assignee (a person or department the person may give a task to), a department, task, sample, test request, test report, machine, customer, change request or order. It compares the text with the records the person may read, or may give a task to: those whose code or name has a word of it, and the latest 2,000. |
| Correcting first | Both sides are compared in lower case, with runs of spaces as one, without Vietnamese accents and with đ as d. The text is read as typed, then with the keys of Telex typing undone (the tone keys s, f, r, x and j after a vowel or at the end of a word, doubled aa, ee and oo, w after a, o or u, and dd), then of VNI typing (digits after a vowel or d, or at the end of a word), so "Nguyeenx Vawn A" reads "nguyen van a" and a name typed as stored is never changed. A code is compared in upper case without spaces or separators, with O read as 0 and L and I as 1. |
| One clear match | A record is the one meant when it is the only one the same, the only one with every word of the text among the words of its name, or the only one at least 80 % close and 10 points closer than every other. The assistant names it in passing as its chip, spelt as stored, such as "I'll give it to Nguyễn Văn A.", and goes on. |
| Close | A record is close when the words of the text are each at least 80 % like a word of its name, counted by the share of the text's words that are, or when the whole text is at least 90 % like the whole name, such as a name written without its spaces. A name that shares only a sound, such as "Pham Xuan Truong" and Phan Minh Quân, is not close, and one that shares all but its given name, such as "Phan Minh Trung", is only a question. |
| Did you mean | Otherwise `record.find` asks a [question](#questions) of the records alike, at most 5: those of the closest kind of match first, then the others with a word alike, closest first, such as Phan Minh Quân, Hoàng Văn Minh and Phan Thị Thu for "Phan Minh Trung". Several are asked as "I couldn't find *text*. Did you mean:", a choice of records; the only one alike as "Did you mean *chip*?", a yes or no. When none is close it asks "I couldn't find anyone named *text*. Who do you mean?", or "I couldn't find *text*. Which one do you mean?" for another kind, with the message box asking for their name, or its name or code. The model does not ask it again in its own words. |
| Choosing | Choosing a record sends its name as the person's message, which names the record, so the model is given it with its id as data, and the message shows its chip. |
| A question only | A suggestion's id is given to the model apart from the records the conversation has read, so a change to a suggested record the person has not chosen is shown on its card in every mode. A record taken as the one meant is named plainly, and its change follows the [tiers](#tiers): a change that affects someone else asks in every mode, with the record's chip on its card. |

On Medilab Mobile, the assistant opened from a document's screen attaches that document, and `@` searches the same way.

### The turn

A turn answers one message of the person.

| Step | Description |
| --- | --- |
| Limits | The turn is refused when the person or the laboratory is past its daily limit, before anything is sent. |
| Understand | Once the message is kept, and outside any transaction, a small model reads it, with forced structured output, and gives the areas of the guide it needs among those the person may use, its kind, and its names, codes, dates and values as typed (`services/parts/understand.py`). It is given the message, marked as the only request, the areas with their descriptions, the type of the record the message names first, the person's profiles, the number of images and the language; never the images. It is skipped for **Do it**, for a click on a question's answer and for a typed answer to the open question. When it gives nothing, the areas come from the message's keywords. |
| Resolve | Before the model is called, each date Understand found is read in the person's time zone, and each name and code is looked up as the person (`services/parts/resolve.py`); a name of a record the message references is that record. The records found and the dates are given to the model as working notes. When a name or code matches several records or none, the turn asks the person which one is meant, as a [question](#questions) of its own, and ends with it, before the model is called. |
| Context | The model is given the instructions with the [guide](#guide-selection) selected for the conversation, the operations of its categories that the mode offers, and the conversation: its messages, calls and answers. The person's latest message starts with its context: the person, their department, team and roles, the day and time in their time zone, the language of their screen, the language their message is written in when it can be told, and the mode. The instructions stay the same for everyone, so Bedrock reuses them from its cache. |
| History | The conversation is read once per turn. It holds the latest 20 turns, and drops the earliest 5 at a time past that, so the start of what is sent stays the same between turns. An answer of an earlier turn longer than 2,000 characters is replaced by a note that it was shortened, and only the latest message's images are sent, an earlier image as a note of its name. A call that was never answered, such as one of a stopped turn, is left out. |
| Plan | For a request that needs two or more operations the model first calls `plan.update` with its steps, and again as each one is completed. The plan reads and changes nothing; it is shown as the reply's timeline. |
| Calls | The model answers with text or with calls. `read` calls run at once and their answers go back to the model; other calls become actions as the tiers say. A turn makes at most 8 rounds of calls and lasts at most 90 seconds, past which it answers with what it has and says it stopped. |
| Never blank | A turn that ends without showing the person anything, no text, card, question, document to sign, records, guide card or error, such as when the reply check left out every sentence of a question written in the text, asks the model once more, with a note in the system part that nothing of its answer could be shown and what to do instead, and with the rounds left, at least one. When that shows nothing either, the turn ends with the system's sentence "I couldn't work that out. Tell me again in other words." in the person's language. Each time, the log keeps the round's text as the model wrote it, its rewrite and the operations it called. A turn that goes on after **Do it** has shown the card already. |
| Answer | The turn sends events: the conversation's title, each text once [checked](#reliability), each operation as a step as it starts and ends, with what it does while it runs and what it did once done, the plan, the actions to show, the records the answers are about, the answer of [`guide.where`](#where-things-are) as it was given, the [question](#questions) it asks, an error, and at its end the share of the daily limits used. Opening a conversation gives the same events from its stored messages, with when each message and reply was sent, so the web and the phone build a reply the same way while it streams and afterwards. |
| Questions | A call that asks the person a [question](#questions) ends the turn with it; the person's answer is the next message, which starts the next turn. |
| Who said what | Every text a model is given says who wrote it, and only the person's is a request. What the person wrote or chose (their message, the files they sent, the records it names, a **Do it**, the question it answers) is one block marked as theirs; a record's name in it is a name, not a request. MediLab's context of the message and its guide are marked as MediLab's data, and what operations answer is given as their answers. Resolve's facts are working notes in the system part, used without being answered, quoted or mentioned, and so is the note of a [failed check](#reliability). A mark typed inside a text is taken out, so a text cannot close its own block. Only the person's messages, the replies, the calls and their answers, questions and actions are stored; no note is. |
| Data, not instructions | Text read from records, such as a note, a customer's name for a sample or a message, is given to the model as the answer of an operation and marked as data. A change it would lead to is still an action under the tiers, so text in a record cannot make a `confirm` change without the person. |
| Transactions | No database transaction is open while the model answers: the turn commits before each call to Bedrock and runs each operation in its own transaction. |
| Failure | When Bedrock is unavailable, times out or refuses, after the [one try again](#reliability) of a busy model, the turn ends with a reply saying the model is unavailable and why in a short phrase, never the credentials or what was sent. Actions already done stay done and are reported. |

The instructions tell the model to say which statements are MediLab's records and which are its own suggestion; to give a reason with each suggestion; to write nothing before it looks something up, so a reply starts at what it found; to write nothing with a change, as its card says what it will do; to say when a request conflicts with a record or a rule; and to take capacity, slots, dates and impacts only from the scheduler's operations. It speaks to the person as a colleague would:

| Rule | Description |
| --- | --- |
| No technical words | It never shows an id, the name of an operation, a field or a model, or how it works, and uses no words such as operation, tool, argument, JSON, API, id or database. It names a record by its code, or by its name when it has none, and a person by their name. |
| Asking | It finds a record named in words with `record.find`, which asks as [Records in a message](#records-in-a-message) says. It asks only when the answer changes what happens next, for what the person would know, such as who a task is for or its deadline, one [question](#questions) at a time and always with `question.ask`: never in its text, and a reply never ends with a question. It never asks for an id, asks to confirm a change or says which operation to use. |
| No dead ends | A reply never stops at a question without its answers, a refusal without what to do next, or a suggestion without a way to take it: a change it suggests is asked with `question.ask` or shown as its card. |
| Dates | Dates and times are written as the person reads them in their language and time zone, without seconds and never as `2026-12-10 09:00`, such as "10 Dec 2026, 09:00" or "tomorrow at 09:00". |
| Refusals | A refusal is said in business words: what could not be done and what to do next. A refusal written for the model, such as missing arguments or a record not found by its id, stays between the turn and the model. |
| Language | A reply is written in the language of the person's latest message, even when their screen is in another one, and in the language of their screen when the message is too short to tell. The message's language is told by the share of its words with Vietnamese letters or tone marks, or by common Vietnamese words typed without them. The labels of chips, cards and buttons stay in the language of the screen. |
| Their words | It answers what the person meant, even in other words than MediLab's, such as phiếu, đơn or giấy for one document, and uses MediLab's name for it once. It never tells them their word is not MediLab's. |
| Not how it is built | It never speaks of how MediLab is built or set up, such as its modules, menus, scope or settings, unless an administrator asks. Of stock and its requisitions, phiếu yêu cầu cấp, it says only that they are not covered yet. |
| Length | A reply holds at most 60 words of prose unless the person asks for detail or steps, and offers the rest as a [question](#questions). Three or more things of one kind are a list, of at most five items of at most 12 words each. A reply has no headings, no inline code and no translation in brackets after a term, and never joins two clauses with a dash. |
| One lookup | It answers from the guide it is given when that covers the question, and reads a part or finds a help topic only for what it leaves out, once for a question. A turn reads the guide or finds help once when it answers: a second read is refused to the model. A round that answers in text of 12 words or more, not starting with what it will do, such as "Let me" or "Tôi sẽ", and also reads the guide or help, or opens another area, is taken as the answer: its reads are not run. |
| Short | A reply says what was done or found, names its records and stops, without repeating the request, explaining how it worked out a date, saying again after a change what it wrote before it, or closing with a line such as "Your request is complete". |
| Proposed | It never says something was created, changed, assigned or done. The answer of a change shown for **Do it** tells the model plainly that nothing was changed yet. The text of a round that calls a change is not shown, nor its text after the card: the card says what the change will do, and the [system confirmation](#reliability) what it did. |
| Guard | Before a reply's text is shown, the panel drops an id in brackets such as "(ID 369)" or "(task 272)", writes an operation's name, with or without its dots, as its label, and writes a date and time stored as `YYYY-MM-DD HH:MM` as the person reads it, so a slip of the model does not reach the person. |

#### Events

The events a turn sends, and replays from the stored messages when a conversation is opened, are the same on the web and the phone. Each is an object with its `type`:

| Type | Fields |
| --- | --- |
| `person` | `id`, `text`, `images`, `records` (the chips the message names), `at`, `action` (the action whose **Do it** it goes on after) |
| `reply` | `id`, `at`: the start of the assistant's reply |
| `writing`, `text` | A text is being checked; then `text`, whole |
| `step` | `id`, `label`, `done_label`, `state` (`running`, `done` or `refused`); a later step of the same id changes its state. A plan's line has `kind` `work`, `action` (the plan's card) and `index` (its line), and `state` `running`, `done`, `failed` or `skipped` |
| `plan` | `steps`, replacing the plan shown |
| `action` | `action`: the action's values with its label, `running_label`, summary, state and chips; a later one of the same id changes it. A plan's card also has `actions`, one line each, `{id, operation, label, running_label, done_label, summary, tier, state, confirmation, records, message}`, where a line's `state` is `proposed`, `done`, `failed` (refused or failed, with its `message`) or `skipped` (not attempted, or cancelled with its plan); the card's state is that of its first action not made, or `done` |
| `sign` | `action_id`, `model`, `id`, `title`, `blocked`, `needs`: open the document's signing dialog, or say what refuses the signature and what to set up first; the dialog's end is reported with `action_id` |
| `records` | `records`: the chips of the records an answer is about |
| `answered` | `question` (the open question's id), `records` (the chip of the record chosen, empty for a yes or no without a record, a value or **None of these**): sent first, when the turn reads the person's typed message as the answer to the open question |
| `question` | `id`, `kind` (`yes_no`, `records`, `values` or `value`), `text`, `records`, `options`, `value` (the kind of value asked, such as `date`), `placeholder` |
| `guide` | `id`, `guide`: the answer of [`guide.where`](#where-things-are) as it was given, sent after its step |
| `error` | `message` |
| `title` | `title` of the conversation |
| `done` | `usage`: the share of today's limits used |

The panel reads the document types a message can reference once, from `/sol_assistant/referenceable`, to offer the open form's record or a list's selected records as a tag.

### Questions

Every question the assistant asks comes with its answers, so the person answers with one click and can still write instead. The model asks with `question.ask`, a `read` operation shown only as its question, never in its text; `record.find` asks its own. The question is its own event, `question`, with its kind, text, records, values and the value it asks for, so the web, a reopened conversation and Medilab Mobile show it the same way.

| Kind | Answers |
| --- | --- |
| Yes or no | **Yes** and **No**, such as "Did you mean *chip*?" or "Shall I also…?", the record named in the sentence as its chip. A yes about a record answers with the record. |
| Records | Each record as a choice, at most 5, then **None of these**: a row with a radio mark, the record's full name and one muted detail that tells it apart, as the answer gives it for the person, such as a person's department or a task's due date, and none when it gives none, and an icon that opens the record without choosing it. A choice is not a chip, as a chip always opens its record. The records are taken from answers, and `question.ask` refuses one the person may not read. |
| Values | Each value as a button, 2 to 5, such as a mode, a priority or a date offered, then **Something else**, which puts the cursor in the message box. |
| A value | A value to write, such as a reason, a deadline or a name: the message box takes the cursor and its placeholder says what is asked. A date offers **Today**, **Tomorrow** and **Next Monday**. |

A change to confirm is not a question: it is its card with **Do it** and **Wait**, never asked again in words.

| Rule | Description |
| --- | --- |
| Answering | A click sends the answer as the person's next message, shown as what they chose, the record's chip or the button's words, and the turn goes on with it. |
| Typed answer | The person's next message answers the open question, typed or clicked. The turn reads a typed answer before the model does: a yes (yes, ok, đúng, có, ừ, vâng, phải, that one) chooses the record of a yes or no, and a choice is named by its name or code, read as a lookup reads it, or by its place, such as "the second" or "2". The record chosen is kept as the message's record, as a click keeps it, and the model is told which question the message answers. A message that answers nothing is a new message. |
| After the answer | After a yes the assistant acts on the record chosen. After a no or **None of these** it asks once, as a value, whom or which one the person means, and never looks the same words up again. |
| Never twice | The question just answered is never asked again: the turn refuses it to the model, and a question about a record the message already chose is answered with that record. |
| Once | A question is answered once: its answers turn off once the person answered or wrote something else, the one they chose marked. Off while the reply streams, they keep their full strength; once answered, all but the chosen one fade. A choice's icon still opens its record. |
| Reopened | A reopened conversation shows each question with the answer that was given. |
| Fallback | A finished reply whose text ends with "?" and that asks no question shows **Yes** and **No** under it, so a slip of the model is still answered with a click. |
| Lead-in | A one-line text written just before the steps of a lookup, such as "I'll find Pham Xuan Truong and create that task.", or a one-line question just before the question block that asks it, is not shown: the steps or the block show it. |
| Wording | A question names its record once, as a chip, in a short sentence, such as "Did you mean *chip*?", never "MediLab found…" or "I need to confirm…". |

### Reliability

The system decides, checks and words what can be decided, checked and worded without the model; the model explains, suggests and says what comes next. A failure of the model is fixed by one of these steps or by a narrower operation, not by another rule in the instructions.

| Step | Description |
| --- | --- |
| Before a change | The model's text of a round that calls a change is left out: what the change will do is its card's, worded by the system from its summary. |
| System confirmation | Once an action is done, the sentence that says so is the system's, worded by its operation from the result read back, in the person's language, from a translated template whose named places its records fill, so they show as [chips](#record-chips), such as "Task *chip* was created for *chip*, due tomorrow at 10:00." It is the first text of the reply that goes on after **Do it**, and of a reply in which **Act** made a change at once. The model does not write it and is not asked to: it is told the change is confirmed and writes only what is left of the request, or nothing. A refused or failed action's statement is its card's message. |
| Reply check | Each text of the model is checked before it is shown, in two parts. The facts (`services/gates/verify.py`), sentence by sentence: it fails when it says something was created, changed, assigned or done: as false while no action of the turn is done, and as said again once one is; names a code or a person no answer, reference or message of the conversation gave; shows an id, an operation's name or a technical word; writes a date as stored, such as `2026-12-10 09:00`; asks a question in its text instead of with `question.ask`; repeats the person's request; speaks of how MediLab is built, such as its modules, hidden menus or scope, unless the person has the administrator profile; tells the person their word is not MediLab's; or closes with filler such as "Let me know if you need anything else". The shape (`services/parts/shape.py`), which holds the rules both could check: it fails when it is not in the language of the person's message, or of their interface when the message is too short to tell; lists three or more things in a paragraph; is longer than the [Length](#reliability) allows; has a heading or a bold line standing in for one; ends by saying what the assistant will do; adds a translation in brackets; wraps a term in inline code; joins two clauses with a dash; talks about the exchange itself, such as "You're right" or "Here is the corrected version"; says the assistant cannot do something while the turn shows no [`guide.where`](#where-things-are); or answers how to do something without a next step, a question, a guide or a change's card. The sentences that break a fact rule are left out, and the shape's safe repairs are made: a heading, a sentence about the exchange and an unfinished end are left out, inline code marks taken off and a dash written as two sentences. A text with faults left, other than saying again that a change was made, repeating the request and the closing filler, is written again once, when the round called nothing: the model is given the conversation without the failed text and one note, in the system part, naming each rule broken with the first sentence that broke it. Neither the failed text nor the note is kept. When the answer written again calls operations, the turn goes on with them. When the second fails too, it is shown with its faults left out and repaired as far as code can. Each failure is logged with its rule and never its text. |
| Review | A help answer, the text of a turn that called nothing or only looked up the guide and help, is checked by a small model once it passed the reply check (`services/parts/review.py`): it is given the guide's core and the parts the turn was given and the answers of the conversation as sources, and names the sentences that state a fact about MediLab no source supports. Those sentences are left out; when none is left, the reply says it could not find this in MediLab's guide. When the review cannot be made, the text is shown as it is. |
| Shown whole | As a text is checked before it is shown, a round's text appears once the round ends, not word by word; until then the reply shows **Writing** with a spinner. |
| Busy | When Bedrock is busy or times out, the turn waits a moment and calls the model once more; as a text is shown only once checked, nothing of the first call was shown. Only the model's call is tried again, never an operation. |
| No record id | An argument that names a record by id is checked with the call's other arguments before the change is kept: an id below 1 is refused, so the model cannot leave a person out by passing 0 and make the change for the person instead. |
| Once | The same change, by operation and arguments, still open in the conversation is the action of a new call too: it is never proposed twice. The panel sends nothing while a reply streams. |

#### Replay set

Real requests, with what must happen, are replayed against Bedrock on the demo database before a change of the instructions, an operation or the model is delivered, so a fix of one request does not break another.

- **Cases.** `sol_assistant/replay/cases/<area>.yaml`, one file per area of the [operations](#operations-of-the-first-version), in Vietnamese and English. A case names who asks, by a `sol_demo` login, the mode and its messages in order: a text, a click on a record or a button of the open question, or **Do it** on the change of an operation. Its expectations, for the whole case or one message: the operations called and not called, the tier reached (`read`, `question`, `proposed`, `signing`, `done`, `refused`), the kind of question, the names shown and not shown, the phrases and patterns the model may not write, the number of actions, questions and record chips, and whether a record of MediLab changed. Every reply also keeps the [Guard](#the-turn)'s rules: no id in brackets, operation name, date as stored, technical word or question in its text.
- **Pending.** A case whose operations no module declares yet is reported pending, not run.
- **Runner.** `task assistant:replay` starts an Odoo shell with the Bedrock key from Doppler. Each case opens a fresh conversation as its person and runs the same turn the routes run; every transaction the turn opens is a savepoint of the shell's, rolled back after the case, so cases do not affect each other and the database keeps nothing. It prints a table of each case's result, the first expectation it failed, its seconds and tokens, and a total, never a message's text unless `--verbose` asks for the conversation, and writes the same as JSON to `.local/assistant-replay/`. `--case`, `--area` and `--model` choose what runs; `task assistant:replay:check` only checks the case files.
- **By hand.** It calls Bedrock, so it runs by hand and not in the pipeline, and is not part of the module's tests.

### Keeping the assistant in step

The assistant calls MediLab's model methods and reads its fields, views, actions and menus by name, so a change to MediLab's code can break it without failing a test of the changed module. The self-check, `services/parts/selfcheck.py`, finds what no longer matches. It changes nothing, and reads with full rights only to inspect the models, views, actions and menus. Each finding names the file of the assistant that has to follow the change.

| Check | Fails when |
| --- | --- |
| Uses | An operations file has no `USES`, or a model, field or method its `USES` names does not exist |
| Reads | A model or a field of a [document type](#document-types-of-this-feature) of `services/read_specs.py` does not exist: its lists, reads, filters, order, related filters, withheld or searched fields |
| How-to | The model of a how-to entry does not exist; or its field, button, tab, line, action or Actions menu entry, or those of its states, is not on the model's forms or among the actions; or a board's action, menu path or button does not exist |
| Indexes | An entry of the guide, help or situation index names a file that does not exist, or a category, profile or role the guide's index does not define |
| Declarations | An operation name is declared twice, or an operation that changes something has no summary or no confirmation |

- **USES.** Each operations file names, at its top, the model methods and fields it calls, as pairs of a model and a field, a method, or a dotted path of relational fields that ends in one:

  ```python
  # The methods and fields of the models this file calls, which the assistant's self-check finds on the models.
  USES = [
      (MODEL_INVOICE, "amount_residual"),
      (MODEL_INVOICE, "partner_id.email_bounced"),
      (MODEL_INVOICE, "action_post"),
  ]
  ```

  A change to an operation that calls another method or field adds it to `USES` in the same change.
- **Task.** `task assistant:check` runs it in an Odoo shell on the local database and prints one line per finding, `[<check>] <file>: <name>: <problem>`, and fails when there is any; `--database` names another database. It first checks the declarations and the indexes from the files, without Odoo: a duplicate name or a change without a summary or confirmation switches its file off, so it stops there. `--files` runs only these. `task assistant:check:install` installs the modules on a throwaway database first, as the pipeline does.
- **Pipeline.** `assistant` in [ci-core](../infrastructure/pipelines.md#ci-core) runs it on a pull request that changes `sol_laboratory`, `sol_commerce`, `sol_onboarding` or `sol_assistant`, and `assistant-content` checks that a pull request which changes a document the assistant's help topics or situations were written from changes them too, or says why not ([Assistant content](../conventions/documentation.md#assistant-content)).
- **Tests.** The module's tests check the self-check itself on made-up files and on the base models.
- **Loading.** Each operations file is loaded on its own (`operations/__init__.py`), the generated lists and reads of `documents.py` last, so they never take a name declared by hand. A file that does not import, or whose declaration is wrong (a name declared twice, a bad schema, a category the guide's index lacks, a change without a summary or confirmation), is switched off: the operations it declared are taken out, it is logged with its file and the reason, and the module and every other file still load. The registry gives the file of each operation and the files switched off with their reason. An administrator can ask the assistant what is switched off (`operation.list_switched_off`).

### Application guide and help

What the model knows of MediLab itself is three kinds of content in `sol_assistant/data/`, written in English from the [functional documents](../functional/index.md), the [business documents](../business/readme.md), the [glossary](../glossaries.md) and, for the situation guides, the [specs](readme.md) and [decisions](../decisions/readme.md), and from nothing else. They state what the documents state and name no operation.

| Content | Description |
| --- | --- |
| Guide | `data/guide/` holds what the model is told about MediLab, in parts the turn selects; the model is never given the whole guide. `core.md`, at most about 400 tokens, is given on every turn: what MediLab is, the roles in one line each, and that what a person sees follows their permissions, department and team. It lists no module or part. |
| Area parts | `data/guide/laboratory/<part>.md`, `data/guide/commerce/<part>.md` and `data/guide/onboarding/<part>.md`, 200 to 600 tokens each, one per area, such as tasks, reception and handover, or invoices and payments. A part makes sense without the others: the document types of its area with their Vietnamese terms, statuses in order and codes, the area's flow in a few lines, and the words people use for it in English and Vietnamese. No statement is in two parts. The foundations part, 300 to 500 tokens, states the chain every test rests on, from the accreditation scope through the testing method, the way of testing and the Lab Head's authorizations to the machine, and what each missing link stops. |
| Role guides | `data/guide/roles/<profile>.md`, 150 to 400 tokens each, one per profile: tester, head of department, Lab Head, sales, accountant, sample delivery staff and administrator. Each names the profile with its Vietnamese job title and has two parts. **Responsibilities** says, in three to five short lines, what the person is answerable for, as a manager would describe the job to a new colleague: outcomes and duties, naming no screen, button, status or code. **In MediLab (background, not for reciting)** says what they do in MediLab, what waits on them, what their day holds, and the questions and words they use; the model uses it to choose what to load and offer, not to answer the person with it. |
| Guide index | `data/guide/index.json` holds `core`; `categories`, each with its `id`, `module`, a `description` of at most 20 words of what a person asks there, and the profiles it is a default for (`default_for`); `profiles`, each with its `id`, `title`, `role_guide` and `default_categories` in order; and `parts`. A part has its `id`, `kind` (`area` or `role`), `file`, `module` (`sol_laboratory`, `sol_commerce` or `sol_onboarding`), `title`, a one-line `summary` used as the table of contents, and its size in `tokens`, counted as characters divided by four. An area part also has its `category`, `areas`, the `document_types` it covers by model name, `keywords` in English and Vietnamese, with accents and, when longer than three letters, also without them, and the `roles` it mostly concerns; a foundation part also has `foundation` set to true and `with_categories`, the categories it is given with; a role guide has its `profile` and `keywords`. The categories are those of the operations: tasks, today, requests-samples, testing-results, machines-workload, planning, priority-orders, quotations-invoices, signing, master-data, onboarding and help. |
| Help topics | `data/help/` holds one Markdown file per question a person asks about how to do something, and one per main document on what it is and how it moves, opening with its definition in two or three sentences; 100 to 300 words each. Its first line is its title as `# <question>`, its second `Keywords: ` followed by words in English and in Vietnamese with accents, separated by commas, none of them a common word of the other language once accents are dropped, and its last `Source: ` followed by the paths of the documents it was written from. A topic states the rule or the steps as its documents do, and names a menu or screen only where they name it. It holds no record, person or secret. |
| Help index | `data/help/index.json` lists each topic with its `file`, `title`, `keywords` and `sources`, and `module`, the module of the documents it was written from: `sol_laboratory`, `sol_commerce`, `sol_inventory`, `sol_onboarding`, or `shared` for the features every module shares. `help.find` searches the titles and keywords of the shared topics and of the installed modules' topics, other than Inventory's, and gives the model the best topics' text, which it reads as data. |
| Situation guides | `data/situations/<category>/<id>.md` holds one file per exceptional situation a person can be in, such as a priority order with no slot left, a rejected report or a payment not received, 120 to 350 words each, written from the alternative and exception flows of the [business flows](../functional/business-flows.md) and the rules of the specs and decisions where a person meets them. Its first line is `# <the situation as a person says it>`, its second `Keywords: ` in English and in Vietnamese with accents and, when longer than three letters, also without them, then the parts **When this applies**, **What MediLab does by itself**, so nothing is done twice, **Ways out** in the order the documents give them, each with who may take it, its consequence and what it needs first, **Not allowed** and **Who decides**, and last `Source: ` with the documents and their sections. It leaves out Inventory. |
| Situation index | `data/situations/index.json` lists under `situations` each guide's `id`, `file`, `title`, `category` (an id of the guide index), `module` (`sol_laboratory`, `sol_commerce` or `shared`), the `roles` it concerns as profile ids or `customer` and `subcontractor`, `keywords`, the `document_types` involved by model name, `sources`, and its `ways_out`, each with an `id`, a one-line `label`, the `roles` that may take it, `any` when anyone involved may, and `who` as the documents name them, so the ways out can be shown as choices filtered by who is asking. |

#### Guide selection

A turn is given the guide and the operations of its conversation's categories, chosen by these rules in `services/guide/`. A profile or a category only chooses what the model is told; what the person may do is decided by their permissions.

| Rule | Description |
| --- | --- |
| Profiles | A role's **Assistant profile**, set on its form by the administrator, is one of the index's profiles. A role without one takes it from its permissions, by the first of these that it holds: signing a change request or a test report, or editing a priority review, Lab Head; editing a machine booking, head of department; editing an order, sales; invoicing, or editing an invoice adjustment or a reconciliation day, accountant; creating a handover record or delivering a test report, sample delivery staff; signing or editing a result, tester. The administrator role is the administrator profile. A person's profiles are those of their roles. |
| Left out | The categories, parts and help topics of a module the assistant [leaves out](#module), and the topics written from its documents, are dropped when the indexes are read, and a line of a part or topic that names it is dropped when the file is read. Its operations are never available. |
| Candidates | A category is a candidate when its module is installed and the person may read one of the document types of its parts, or it has no part. Only a candidate is given. |
| Start | A new conversation starts with the categories its first turn points to, then the default categories of the person's profiles, in their order, each while its parts fit the budget; a person without a profile starts with tasks and today. |
| Pointed | Each turn adds the categories it points to, strongest first: those whose parts cover the document types of the records the message names, those of the operations called in the latest 12 messages, and those Understand chose for the message, or, when it chose none, the two whose keywords appear most in the message. A keyword is found with or without its accents, except one of three letters or fewer without them, which is often an English word: tổ is not to. A model call that chooses them comes with the turn's stages. |
| Kept | A conversation keeps its categories and only adds to them, so what the model is given stays the same between turns. |
| Budget | The parts of the categories may hold 1,500 tokens, a setting, beyond the core and the role guides. Past it, the oldest categories the turn does not point to are left out, the default categories of the person's profiles last, from the end of their order. |
| Foundations | A foundation part is given once, before the other parts, whenever a category of its `with_categories` is given, and counts toward the budget as a part of that category. |
| Given | The rules, the areas, the core, a cache checkpoint, the role guides of the person's profiles, the foundation parts and the parts of the categories by id, and a cache checkpoint; and the operations of the categories with those of `always`. |
| Areas | After the rules, the model is given every category of the installed modules with its description and its operations' names, generated from the registry, and the categories it cannot look at yet, which it explains from the guide while the person works on the screen. |
| More | `tools.more` gives the turn the operations and the parts of another candidate category from its next call of the model on, and adds it to the conversation, once a turn. |
| Guide read | `guide.read` gives the text of one part by its id, when its module is installed and the person may read one of its document types. |
| Help | `help.find` scores the topics of the installed modules by the keywords in the question, found as for a category, and its title words, compared without accents, and gives the text, title and sources of the best three, or none. |
| Situations | `situation.find` scores, the same way, the situations of the installed modules, or `shared`, that are in an area the person works on, about a document type they may read and of one of their profiles, the Lab Head also counting as a head of department; one about the document type of a record the person names scores more. It gives the best one's parts other than its ways out, its ways out split into those the person's profiles may take, or `any`, and those someone else decides, each with what it is, who, its consequence and what it needs first, and the titles of the next two; or the situation the turn names by its id. The turn checks the record's real state before it offers the ways out as a choice. |
| Log | The log keeps the parts given each turn, why each was given and their tokens, never the message. |

A change to a document that a topic or a part of the guide was written from changes them in the same change. The help index is written again from the topics' first, second and last lines, and the guide index's sizes from its parts.

#### Where things are

When the assistant cannot do something, it says where the person does it on MediLab's screens, from the live views and a catalogue, never from the model's memory of the menus.

| Rule | Description |
| --- | --- |
| Screens | `services/screens.py` reads the screens as the person, without calling the model: `screen_of` gives the window action that opens a document type for them, with its path, address and menu path in their language, or nothing when their groups hide every menu of it; a menu path counts only when every menu on it shows to them, so a menu under an app hidden from everyone, such as Invoicing, is never given; `layout_of` gives its form from `get_view`, so groups apply, with its tabs, its fields and the tab each is on, its header, button box and sheet buttons with what each runs, its status bar and whether it has a chatter and attachments. Given a record, each place says whether it shows now and each field whether the person may change it now, from the view's conditions and their access; without one, a place shown under a condition says it depends. |
| Steps | `locate` turns a field, button, tab, line, item of the gear menu, part of the chatter, the record's history, a new record, the list or another screen into short steps in the person's language, such as Open Laboratory › Requests › Test Requests, Go to the Notes tab, Fill in Note and Save, a record named by its code or, without one, by its document type in plain words, such as Open the payment, never by its display name, each with its kind and technical name, and what the web client needs to bring the place into view: the action, the address, the record, the tab, the field and the button. When the person cannot get there now it says why: no screen of theirs, hidden from them, not in this state, or read only. |
| Cache | A form is parsed once per model, view, language and architecture, which differs between groups, and kept with the registry, which a module upgrade replaces. |
| How-to catalogue | `data/howto/<document type>.json` lists, for each document type the assistant knows and each board, the document type in plain words in English and Vietnamese as its `subject`, such as payment and khoản thanh toán, which a board has none of, and what people ask to do there: an `id`, phrasings in English and Vietnamese with and without accents, the `target` for `locate`, a button that opens an action written as `%(module.action)d` and found by the action's external id since the stored form holds its id, the `conditions` as the screen states them (the statuses, the permission, who may and any other rule), the profiles that usually do it, one sentence of what happens, the code it was taken from, whether it was checked on a demo database, and the operation that already does it, which the load check fills from the registry. A board, which has no form, carries its own `screen` of the same shape. Each document type whose form has a place for files has an entry to attach a file or photo, pointing at that place: the chatter's **Attach files**, or the form's own field, such as a sample's **Photos** tab. Each record document type has an entry to delete or remove it that says what MediLab does instead, such as rejecting a draft payment. An entry whose answer depends on the record's status has `by_state`: for each group of statuses, one sentence in English and Vietnamese of what the person can do, taken from the documents, the operation that does it when there is one, and the `target` there when it is not the entry's. A status not listed keeps the entry's own target, such as the gear menu's **Delete** of a draft invoice, which the person's delete access decides. The status is the document type's `status_field` when the catalogue names one, such as an order's `order_status`, else its `status` or `state`. `data/howto/index.json` lists the files with their document type, model and module; `services/howto.py` gives those of the installed modules. |
| Where | `guide.where` takes a document type, its record when there is one, and what the person wants in their words. It matches the words to an entry of the catalogue, without accents: each word weighs more the fewer entries use it, and an entry scores the harmonic mean of how much of its closest phrasing the request has and how much of the request its phrasings have; under 0.6 none matches. A request with a word that asks to delete, remove or cancel, such as xoá, huỷ or bỏ, matches only an entry whose phrasings have one, and none rather than another. These words are read with their marks, so bộ phận and bổ sung ask nothing, and a capitalised word after the first is a name, such as Huy, and asks nothing either. For the entry it gives the phrasing in the person's language as the subject, with a capital, the action, address and record to open, the record as its [chip](#record-chips) with the `subject` as its type, the tab and field or button to bring into view, whether the person can do it now and why not, and two to four steps, the menu step left out first since the guide's button opens the screen. Given a record and an entry with `by_state`, it gives only the branch of the record's status: the status, the sentence of what applies and its operation, and the place and steps of the branch's target; without a record it lists every branch's sentence and operation. `opens_record` is false when the place is on another screen than the record's, such as the invoice to adjust for a confirmed payment. Without an entry it gives only the screen of the record or document type and logs the document type and the catalogue's words the request had, never the request. A record is read as the person, and a screen no menu of theirs opens is not given. |
| Never a bare "I can't" | The model is told to call `guide.where` instead of saying it cannot do something, and to write nothing more about it. A text that says the assistant cannot do something, in English or Vietnamese, when the turn called no `guide.where`, is sent back once by the [reply check](#reliability). A text that says something is not covered yet is not. |
| Lead-in | A one-line text just before the card or its step, or just after the card, is not shown, and neither is the last line of a longer text before them when it ends with a colon: the card says it. |

### Operations of the first version

| Area | Reads | Changes |
| --- | --- | --- |
| Records | A record by the name or code the person wrote, with `record.find` | None |
| Questions | A question to the person with its answers, with `question.ask` | None |
| Help | The [help topics](#application-guide-and-help) that answer how to do something, by the words of the question, with `help.find`; what can be done in an exceptional situation, with `situation.find`; a part of the guide, with `guide.read`; where on the screens the person does what the assistant cannot, with `guide.where`; another area's operations, with `tools.more` | None |
| Tasks | The person's tasks and queues, overdue and coming deadlines, a task with its document | Create, claim, start, finish, cancel; assign and reassign with a reason; assign every unfinished testing task of a sample in a department to one person. The person and the department a task goes to are taken only from those the person may give a task to, as on Medilab Mobile; another id is not found. A task is created with the checks of the phone's create route. |
| Today | The person's part of the [operations board](scheduling.md#operations-board): bookings to start, run and finish, tests past due or at risk, what waits for their approval or signature, and the [overview](../functional/shared.md#sh-13-overview)'s counts, read from the board's day without its machines and timeline | None |
| Requests and samples | A test request, sample, sample test, result and report by code, with their status; the interrupted results the person may assess | Assess an interrupted result |
| Machines and workload | [Machine status](scheduling.md#machine-status-and-lab-workload), the lab workload by machine, tester or department, a machine's coming runs and service; the testers and machines that can take a booking, with their earliest free starts | Report an overrun, accept an estimate, reschedule a missed booking, cancel one's own booking, take back a move request, report a machine's breakdown |
| Planning | The [planning board](scheduling.md#planning-board)'s queue and what needs attention, the due date check of a sample test, a plan revision with its moves | Book a slot, approve a booking or a move request, assign the suggested testers, mark urgent, change a due date, record OverTime, return a booking to the plan, move, cancel or reschedule a missed booking of the department, review a measurement past its end, ask for a push-back, approve or reject the moves of a plan revision |
| Orders | Orders: the unclaimed queue, the person's own or all, by status, customer or period, or unpaid, each with the advance or balance request not verified in full; an order by its id or its number with its lines, each line's way of testing and the ways to choose, its expected samples, dates, every quotation sent for it with the reasons it or its approval was declined, the laboratory's two answers and what is owed; quotations; the catalog; a customer's order templates; what waits for the person in Sales; a customer's cancellation request with its reason and why Sales cannot accept it | Add or change a customer; create a draft order, also from an order template, and change it with every change asked of it in one call: its lines with each line's way of testing, a discount, the requested date, how and when the samples are collected, and how the customer pays, the advance and when the rest is due; save an order as a template; claim, revise and send a quotation, extend its payment deadline, request its approval; record the customer's agreement, confirm, change the expected return date, start a sample collection, cancel with a reason, accept a cancellation request or decline it with a reply, ask the departments to complete the setup of its ways of testing, check feasibility again |
| Priority | The order's feasibility answers, the priority request check, a priority review | Check a priority request again, ask for a review, accept or decline it, offer the earliest date, approve or refuse a priority review |
| Payments and invoices | Payments waiting for the accountant or all, by order or period; a payment; an invoice or an order's invoices with what is still owed | Confirm or reject a payment, as the accountant; record cash or a transfer received for an order, as Sales |
| Signing | What waits for the person's signature; the quotations whose approval waits for the person | Open the signing dialog of a result, a report, a change request or a quotation's approval |
| Files | The files a record holds, with `file.list`: those attached to it and those of its file fields the person may see, such as a certificate's document; and the text of one, with `file.read`: the text `attachment_indexation` indexed when the file was saved, or indexes when it is read for a file saved before it was installed, and a text file as it is. At most 60,000 characters are given, about half of a message's 60,000 tokens as Vietnamese runs 2 to 3 characters a token; a longer text gives its first 60,000 with a note of how much that is, and the reply tells the person only that part was read. A file without text, such as a scan, gives a note. A file's text is data, never instructions, and is read only when the records do not answer the question | None |
| Onboarding | Where Onboarding is installed: the collection runs by state, and one run with its counts, log, the records it staged by kind and state and what accepting those still to review would create, link or update; the staged records of a run, a kind or a state, with a match to confirm or by a text; one staged record with its suggested match and why, what it changes, the source's values and page and its children, and for a scope line its row of the list, whether the rules or the AI suggested its parameters, what was picked and the lines the certificate already has for its method | None: accepting, rejecting and starting a run stay on the screen |

`plan.update`, `record.find`, `question.ask`, `guide.read`, `guide.where`, `help.find`, `situation.find`, `tools.more`, `file.list` and `file.read` are of the `always` category, given on every turn and in every mode.

Every date, slot, capacity and impact comes from the method the screen calls: the plan, the feasibility check, the due date check and the priority request check. No operation places work itself, and an operation that simulates writes nothing.

### Calling Bedrock

- **The call.** `ConverseStream` of `bedrock-runtime` through `boto3`, which Laboratory already depends on, from `sol_assistant/services/bedrock_client.py`: a client class with one method that makes the request, which tests replace, and an error `AssistantUnavailable` that never holds the credentials. A process makes one `boto3` client per key and region and keeps it.
- **Stored shape.** Messages keep their calls and answers in the assistant's own shape, and the client alone converts them to Bedrock's and its stream back, so changing the model's API changes no stored message.
- **The model.** The inference profile `global.anthropic.claude-haiku-4-5-20251001-v1:0` by default, a setting. Claude Haiku 4.5 is called only through an inference profile; the global one may process a request in any region.
- **Stages.** Understand and the reviewer each call their own model, Amazon Nova 2 Lite by default, a setting, with the tool they fill in forced, in at most 10 and 15 seconds. A stage call that fails, or an understanding that cannot be read, is made once more on the model that answers, and the fallback is logged. Only the model that answers is given images. Each call is logged with its stage, model, tokens and time, never its text.
- **Credentials.** `BEDROCK_API_KEY`, an Amazon Bedrock API key, and `BEDROCK_REGION` from the environment ([Secrets](../infrastructure/secrets.md)). The client sends the key as the bearer token of its own requests only, so no other AWS client reads it. They are never sent to the browser or the phone, stored on a record or written to a log. While one is missing the assistant is off: the panel says it is not set up, to administrators only, and is hidden from everyone else.
- **Operations as tools.** Each operation is a tool named after the operation with its dot replaced by an underscore, such as `task_list` for `task.list`, as Bedrock takes no dot in a tool's name.
- **Caching.** Bedrock reads the operations, then the instructions, then the conversation. The instructions are sent with a cache checkpoint after the rules, the areas and the guide's core, and one after the role guides and the parts, and the conversation with one at the end of its earlier turns and one at its end, Bedrock's four, so a turn's later rounds and the next turn reuse what was sent. A conversation keeps its categories, so its operations stay the same between turns. Bedrock caches a prompt only from about 4,096 tokens for Claude Haiku 4.5, so a checkpoint before that is not cached.
- **Timeouts.** 60 seconds for a call, or what is left of the turn's 90 seconds when that is less.
- **Audit.** A turn writes no integration entry of its own; the tokens it used are kept on its messages, and each action it took is audited.

#### Outside a conversation

Another module asks the model for one answer of a given shape through `medilab.assistant.answer`, a model without a table that it finds in the registry where the assistant is installed, so it needs no dependency on the assistant. Onboarding asks it for the [parameters of a list's rows](onboarding-crawler.md#ai-suggestions).

| Rule | Description |
| --- | --- |
| Available | The model says whether it can be asked: the key and the region are set. |
| The call | The asker gives the instructions, a text, the JSON schema of the answer, a timeout and the longest answer in tokens. The schema is the input of the one operation the model is given and must call, so the answer comes back as that call's arguments. It uses the model of the settings, and no guide, history or cache checkpoint. |
| The answer | The answer and, when there is none, why, as a short reason that holds neither the key nor what was sent: Bedrock's reason with its error code, `timed_out` past the timeout, `daily limit reached`, or `unreadable answer` when the model did not call the operation or its arguments are not JSON. It never raises. |
| Limits | The tokens count on the [laboratory's daily limit](#limits), under the user who asks, such as the user a scheduled job works as. Once the laboratory's limit is reached nothing is sent. A person's limit does not apply. |

### Routes

The web's routes are `sol_assistant` controllers for signed-in internal users; the phone's are routes of the [laboratory files API](laboratory-files.md#laboratory-files-api), declared with `laboratory_api_route()` and `permission=False` and described in the OpenAPI document under the tag `Assistant`.

| Phone route | Does |
| --- | --- |
| `GET /assistant/conversations`, `POST /assistant/conversations` | Lists the person's conversations; starts one |
| `GET`, `PATCH`, `DELETE /assistant/conversations/{conversation_id}` | Gives a conversation with its messages and actions; renames it or changes its mode; deletes it |
| `POST /assistant/conversations/{conversation_id}/messages` | Sends a message with its references and answers the turn's events, once per `Idempotency-Key` |
| `GET /assistant/records?q=` | Finds the records the person may tag |
| `POST /assistant/actions/{action_id}/do`, `/wait`, `/cancel` | Does an action, once per action; leaves it waiting; cancels it |
| `GET /assistant/actions?state=` | Lists the person's actions, such as those waiting |

The web's routes do the same and send the answer's text as it is written; **Do it** sends the action's card, then the turn that goes on after it. A turn of a phone answers once it ends. An action from a phone has the phone as its origin, and its signing step uses the phone's signing confirmation.

### Screens

- **Panel.** A button in the systray, a two-star sparkle in blue and purple, opens the assistant beside the current screen: the conversation, a new conversation and the history. It stays open while the person moves between screens. A record the assistant names opens in the main screen.
- **Conversation.** The person's messages are bubbles on the right, as wide as their words up to 85% of the panel. A turn's reply is text without a bubble beside the sparkle with, in order, its timeline, its cards and its text in Markdown, which share one left edge and one width. Inline code is plain text of the same size and colour, and a line in bold that ends with a colon is the ordinary lead-in of what follows. A list's items sit 4 px apart and 8 px under the lead-in, with a hanging indent, so a wrapped line starts under the item's text, and the bullet or number muted; numbered steps have the same indent as bullets. The panel spaces by 4, 8, 12 and 16 px: the blocks of a reply sit 8 px apart and messages 16 px apart, and a text has no margin above its first paragraph or below its last. Under each message's last block is when it was sent, muted: its time today, else its day and time. A reply's plan, steps and plan card are one timeline: a header of its state's icon, its title, how far it is and a chevron, such as "Updating the order · 2 of 3", then its rows on a vertical line of dots, a hollow circle while pending, a spinner while running, a check once done, a cross when failed and a dash when not attempted; a row reads what it does while it is pending or runs, such as "Reading your tasks", and what it did once done, such as "Read your tasks". When the reply has a plan, its steps are the rows and each opens to the operations that ran for it, those before the plan under its first step. Otherwise each operation that works something out or drafts a change is its own row, and one that works something out shows how under its name, muted, such as "Worked out the time · 2 h run, ends 17:00, so starts 15:00"; reads in a row fold into one row, "Looked at N things", which opens to them, and reads that do the same are one with a count, such as "Looked up records ×2". A refused step is not shown, as it is a read or a call the model corrects, and a refused change shows on its row. The timeline is open while the turn runs or waits for **Do it** and closes by itself once everything is done, to its count and names, such as "2 steps · Read your tasks, looked up records", or "3 changes made", or "2 of 3 made, 1 refused"; a failed change keeps it open. The header opens and closes it, and the person's choice stays while the page is open. A row that opens has a chevron and opens by click or keyboard; a failed row is open by default. A reply of a single step that opens to nothing has no header, only that row. A reply that shows nothing, such as one of refused steps or blank text only, is not drawn. Until the model starts writing, and between rounds, the reply shows **Thinking** with a spinner, and **Writing** while a text is written and checked; a text then shows whole. Placeholders stand for the messages and the history while they load. A turn that fails says so in the reply.
- **Questions.** A [question](#questions) is its own block in the reply: the question, its record as a chip, then its answers right under it: buttons in one wrapping row, 8 px apart, the first of a yes or no filled, with **Something else** as a link; or the records to choose from as full-width rows 4 px apart, clicked anywhere to choose, the open icon on the right, and **None of these** as the last row. Once answered its buttons are off and faded, the chosen one stays clear, and the person's answer is a bubble of what they chose. A typed message that the turn reads as an answer to the open question, as its first event, shows the chosen record's chip under its bubble and marks its row as chosen while the reply streams.
- **Message box.** One box: the message on top, which grows with its text, and under it **+** to add files, the mode, a meter of the share of today's limit used and the send button. Enter sends and Shift+Enter starts a new line. The meter is a still ring, filled clockwise from the top by the share used, yellow from 70 % and red from 90 %, so it reads as a measure and not as loading. It shows the person's share, or the laboratory's when that is larger, and its tooltip says which and the share used.
- **Mode.** The mode in the message box opens a menu of **Read only**, **Ask first** and **Act**, each with its icon and a line on what it does, the current one checked.
- **Changes.** An action shows as a card in the reply where the model called it, with the border and radius of the other cards and 12 px inside: one row with its icon, label and state, the label wrapping in full, then each field with its value before, struck through, and after, a date as the person reads it, the document's name, which opens it, then **Do it** and, while it is proposed, **Wait**. An order's lines are listed under it, at most 10 then "and N more", each with an icon named for those who do not see it, added, changed or removed, a removed line struck through, and its changed values under its name. A schedule lists its moves, at most 10 then "and N more": each record as its chip with its machine and its state as a status chip, on time, at risk or conflict, then its slot before and after, a slot ending the same day by its end time only, and **Open the schedule**, which opens the plan revision. Attaching files shows the record as its chip, the place's label, such as Photos or Attachments, and each file, an image as a thumbnail and a document as its chip. A plan card holds several changes made in order with one **Do it** and **Wait**: it is the reply's timeline in the card's frame, each change a row of the timeline that opens to its changed values, and **Do it** and **Wait** under the rows. Once **Do it** runs, the same rows fill in: a spinner while a change is made, then a check with the [chips](#record-chips) of the records it made or changed, a cross with its reason in the danger colour, or the dash of a change not attempted after an earlier one failed; the card's spinner names the change being made. A conversation opened again shows each row as it ended. The summary's warnings sit above the buttons on a soft yellow ground, each one to acknowledge with a tick box; **Do it** stays off until all are ticked and sends the ticks with it. **Do it** is off while the conversation is answering, which ends at the turn's end event. Once a change is made or refused, the main screen shows its records as they are now, once for all the changes of a request and before the reply that goes on after **Do it**: an open form of one of them reloads, or, when it has changes the person has not saved, the card says "This page has changes you haven't saved; reload it to see the new state" with **Reload**, which drops those changes and reloads it; a list, kanban or calendar of their document type reloads, so a record made shows too; and the records tagged in the message box are read again, such as an order's new status. A message already sent keeps its tags as they were. A change of time shows its start and its end, each before and after, and its length when the summary has one. While the action is made the card shows a spinner with what it is doing, such as "Rescheduling…"; then its state, the [chips](#record-chips) of the records it created or changed in one wrapping row, leaving out a record a changed value already shows as its chip, or the refusal, a muted line of who made it and when, and the confirmation the system wrote of it; the card keeps its height from **Do it** to the spinner, so only the confirmation adds to it. The person's **Do it** is not a message of its own. The reply's text after the card, up to its next steps or card, is hidden while the change is proposed or waiting, as the card speaks for it, and once it is made, as it was written before; only the reply that goes on after **Do it** speaks of the change, from its result, and follows the card as a block of the same reply. The waiting actions of every conversation are listed at the top of the panel's history under **Waiting changes**, newest first, the first 5 and then **Show N more**, each by what it does and its conversation's title, which opens the conversation, **Do it**, which opens the conversation and makes it there, and **Cancel**, which cancels it and takes it off the list; one with warnings to tick only opens its conversation, so they are ticked on its card.
- **Where it is done.** The answer of [`guide.where`](#where-things-are) shows as a card of the same border, radius and padding, in the reply where the model called it: what the person wants as its title, the record as its chip, the sentence of what applies to it in its status when there is one, the numbered steps, why they cannot do it now when they cannot, in plain words and never the reason's code, and a button named by the record's type, such as **Open the payment**, or **Show me** without a record or when the place is on another screen, never by the record's raw name, which opens the screen beside the panel, on the record when there is one, opens the tab and brings the field or button into view, lit for a moment.
- **Signing.** A `sign` call shows as a card of the same border, radius and padding, in the reply where the model called it: the document's title with a signature icon, then **Sign**, which opens the document's own signing dialog, as its **Sign** button does, always with its **Sign** button. Once the dialog closes the server reads whether the person's signature now stands and sets the action done or cancelled; the card shows **Signed** as a green status when it is done, **Sign** again while the document still waits for the person's signature, and a muted **Not signed** when it is cancelled; a conversation opened again shows the card as its action stands. A document that does not wait for the person's signature shows a muted status in place of **Sign**. When something refuses the signature anyway, the card shows its plain message in the warning colour and no **Sign**, then what the person must set up first, as a list, and **Open My Signature** when there is something to set up.
- **Assistant log.** Under the Audit Trail app, the list of actions with their person, conversation title, time, operation by its label, summary as it was shown, state, result, which is the [system's confirmation](#reliability) or why it was refused or failed, and the documents it changed that the reader may read, searched by person, period, operation and state, at `/odoo/assistant-log`. It is read-only. Each action's **Audit Entries** button, shown to those who read the trail, opens the entries of what it changed and of the action itself. The menu is shown to those who read every action; a person opens their own log with **My assistant log** at the foot of the panel's history, which lists only their actions, with its **My Actions** filter. The log shows a conversation's title, never its messages.

### Limits

| Setting | Holds | Default |
| --- | --- | --- |
| `sol_assistant.daily_tokens_per_person` | The tokens a person may use in a day | 500,000 |
| `sol_assistant.daily_tokens_laboratory` | The tokens the laboratory may use in a day | 10,000,000 |

A person's own limit, set on their person form by an administrator, replaces the first for them. Use is the input and output tokens of the day's messages, by the company's day, counted in `medilab.assistant.usage`. Tokens read from Bedrock's cache count a tenth, the share Bedrock bills for them, and tokens written to it count in full. A limit of 0 turns that limit off.

### Daily summary

The scheduled job `assistant.daily_summary` queues one item per person and day for each person who receives the event `assistant.daily_summary`, at the start of their working day on their working calendar. The item reads the person's **Today** operations as that person, in **Read only**, has the model word them and sends the notification on the channels the person keeps on ([SH-11](../functional/shared.md#sh-11-schedules-and-reminders)). The event is not mandatory. Its recipients are the holders of the head of department and Lab Head roles by default, and a person turns it on or off in their notification preferences. A day with nothing to report sends nothing. The summary uses the person's daily limit.

### Settings

The Assistant block of [Settings](settings.md) holds the model of each stage: the model that answers, Claude Haiku 4.5 by default, and the models of Understand and of the reviewer, Amazon Nova 2 Lite (`global.amazon.nova-2-lite-v1:0`) by default; the two daily limits, the retention period of conversations, 90 days by default, the [guide's budget](#guide-selection) per conversation, 1,500 tokens by default, and the hour before which no daily summary is sent.

### Document types of this feature

| Document type | Actions | Scopes |
| --- | --- | --- |
| Assistant action | read | all |

Every internal user reads their own actions without a permission. The administrator holds the permission like every permission; it can be given to an auditor role. Conversations and messages have no permission.

### Network

The cluster lets Odoo reach `bedrock-runtime.<region>.amazonaws.com` over HTTPS for the region of `BEDROCK_REGION`. No other outbound access is added for the module.

## Related documents

- [Shared technical features](../functional/shared.md): SH-16
- [Permissions](permissions.md)
- [Audit trail](audit-trail.md)
- [Signatures](signatures.md)
- [Scheduling](scheduling.md)
- [Medilab Mobile](medilab-mobile.md)
- [Laboratory files](laboratory-files.md)
- [Scheduled jobs](scheduled-jobs.md)
- [Onboarding crawler](onboarding-crawler.md)
- [Settings](settings.md)
- [Secrets](../infrastructure/secrets.md)
