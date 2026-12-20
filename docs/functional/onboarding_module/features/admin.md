# Features of: Administrator

The administrator fills the Laboratory master data from trusted public sources: picks the laboratory's organisation and sectors, runs collections and reviews what they stage. The sources themselves are chosen and configured by the developers and shipped with the module; administrators do not see or change them, as [Onboarding crawler](../../../specs/onboarding-crawler.md#sources) says. The tables are drawn in [onboarding.prisma](../../../infrastructure/database/onboarding/onboarding.prisma).

## I. User stories

- **US-AD32** As an administrator, I want to pick my laboratory from the organisations a source lists, with the system suggesting it from the company's details, so that the laboratory's own accreditation scope is collected without typing it.
- **US-AD33** As an administrator, I want to choose the sectors the laboratory tests in, such as food, and have the system collect the testing methods, parameters and sample types the sources list for them, so that the catalog starts from what such laboratories test.
- **US-AD34** As an administrator, I want to review the collected records, edit them, and accept or reject them, so that only checked data becomes master data.
- **US-AD37** As an administrator, I want to upload the laboratory's list of accredited tests and have it staged and checked against what the source publishes, so that the accreditation scope can also come from the laboratory's own document.
- **US-AD38** As an administrator, I want a subcontractor's accreditation number checked against the organisations the sources list, so that a mistyped or unknown number is noticed when it is entered.
- **US-AD41** As an administrator, I want the rows of a list of accredited tests staged as scope lines with suggested parameters, so that I complete them and accept them into the laboratory's certificate instead of typing each scope line.
- **US-AD35** As an administrator, I want to see each collection run with what it fetched and staged, and where each accepted record came from, so that collected master data can be traced to its source.

## II. Feature details

### 1. Collecting (US-AD32, US-AD33, US-AD35, US-AD37)

| Rule            | Description                                                                                                                                                                                       |
| --------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Organisations   | A [scheduled job](../../shared.md#sh-09-scheduled-tasks) refreshes the organisations the sources list, weekly by default, and the administrator can refresh them by hand. Picking an organisation searches this list by name or accreditation number, never a source's site, and each organisation is shown with its accreditation number. |
| Suggestion      | Picking an organisation suggests first the one whose tax ID is the company's, then those whose names are closest to the company's name. The administrator can pick any listed organisation or none. |
| First steps     | The list of runs, while empty, says how to collect: create a run, pick the laboratory and start it. A draft run says how many organisations are listed so far while the list is still being refreshed, since the first refresh after the module is installed takes several minutes. A running run says that it works in the background, and its Result tab shows the pages fetched and the records staged per kind rising, without the administrator reloading the page. |
| Sectors         | The administrator picks one or more of the sectors the system serves: food, cosmetics, pharmaceuticals and environment.                                                                          |
| What a run reads | A run has an organisation, sectors, a scope file or any of them together. For the organisation, it stages its accreditation certificates with their scope. For the sectors, it stages what the sources list for them. |
| Scope file      | The administrator can upload the laboratory's list of accredited tests as issued by BoA: a PDF with text, of at most 10 MB. The run reads the file before any page of the source, so its records are staged at once, and stages its certificate, testing fields and testing methods as it does for a source; each staged record shows the file as the page it came from. Any other file is refused when the run is started, with a message. |
| Checked against the source | A scope file names its certificate. Starting a run whose organisation has another accreditation number is refused. With no organisation chosen, the listed organisation with that number becomes the run's, so the run also reads what the source publishes for it: a record the file and the source give with the same values is staged once, and one they give with other values is staged from both, the later superseding the earlier still to review. When no listed organisation has the number, the run's log says the file was not checked. When a page of the organisation cannot be reached, it is not tried again: the run ends Done with what the file staged, and its log says, for each such page, that the source could not be reached and the file was not checked against it. A page the source refuses still fails the run. |
| Background      | A run works through a scheduled job, one item per page, so the administrator can leave the screen. The administrator who started it is notified when it ends.                                      |
| One at a time   | At most one run is running. Starting another is refused until the first ends.                                                                                                                       |
| Snapshot        | Every document a run fetches is kept unchanged with its address, the time and its checksum. Every staged record names the snapshot it came from.                                                  |
| Seen before     | A record a source gives with the same values as a staged record still to review, accepted or rejected is not staged again. With other values, it is staged again as an update, and an older one still to review is superseded. |
| Run report      | A run shows how many pages it fetched and skipped, the records it staged per kind and the pages that failed.                                                                                       |
| Cancelling      | The administrator can cancel a running run. It fetches nothing more, and what it already staged stays to review.                                                                                   |

```mermaid
stateDiagram-v2
    [*] --> draft
    draft --> running: started
    running --> done: every page handled
    running --> failed: a page failed every attempt
    running --> cancelled: cancelled by the administrator
    done --> [*]
    failed --> [*]
    cancelled --> [*]
```

Acceptance criteria:

- With the company's tax ID equal to a listed organisation's, that organisation is the first suggestion.
- Typing `VILAS 001` when picking an organisation finds the organisation with that accreditation number.
- A draft run opened while the organisations are being refreshed says how many are listed so far; once the refresh has ended it says nothing.
- A run for the food sector stages only what the sources list for food.
- A run with the list of accredited tests of VILAS 001 and no organisation takes the listed organisation VILAS 001, and stages one certificate and each method once, whether the file or the source gave it.
- Starting a run with the scope file of VILAS 001 and the organisation VILAS 002 is refused with a message naming both.
- A scope file that is not a PDF, has no text or is not a list of accredited tests is refused when the run is started.
- The same scope file uploaded in a second run stages nothing.
- Running the same collection twice on unchanged sources stages nothing the second time.
- When the source changes a method's title, the next run stages an update, and the earlier record of that method still to review becomes superseded.
- A page that fails every attempt ends the run as failed, names the page in the log, and keeps what the run staged. In a run with a scope file, a page of its organisation that cannot be reached is not tried again and does not fail the run.
- A cancelled run fetches no more pages and keeps what it staged.
- Starting a second run while one is running is refused with a message.
- Each staged record shows the address and time of the page it came from.

### 2. Reviewing staged records (US-AD34, US-AD35)

| Rule              | Description                                                                                                                                                                                                            |
| ----------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Proposed action   | A staged record proposes to create a record when it matches none, to link an existing record that it matches with the same values, or to update a record it matches with other values.                                  |
| Matching          | A certificate matches by its number and a testing method by its standard code, both ignoring case and spaces. A testing field, a sample type and a test parameter match by name in the source's language; a name match is a suggestion the administrator confirms or clears, and it says how similar the names are, such as `82% similar to "Petrol"`; selected records, or the needs of selected scope lines, are confirmed or cleared at once. The exception is that a sample type or test parameter with the same name apart from case and spaces is matched, and so is a testing field with the very same name. A certificate or method entered in Laboratory after it was staged is matched when the staged record is accepted: with the same values it is linked, and with other values the staged record proposes an update and stays to review. |
| What it needs     | The list of staged records opens with the records to review in three groups, each open, in this order. **Needs your input**: the last accept was refused, or the record is a scope line that is not complete. **Matches to confirm**: its match is a suggestion still to confirm or clear, or it is a scope line whose method, sample type or parameter has one; such a record is in this group even when its last accept was refused. **Ready to accept**: any other, so the group can be selected and accepted at once. Each group is also a filter, and the list can still be grouped by kind, action or run. |
| What accepting does | The list and the form say what accepting a record does, naming the Laboratory record it matches: `Create new`, `Link to "Petrol"` or `Update "Petrol"`. Beside it the list says why a record is not ready: the message of its refused accept, else how its suggested match was found. |
| The record's form | A staged record opens with its value and what accepting does, then two sides. **From the source**: its kind, the values as the source gave them, its sector and the address and time of the page. **In Laboratory**: the action, the match with how it was found and buttons that confirm or clear a suggested one, the values to edit, the differences of an update and the message of a refused accept. A scope line opens in its own form, as [Completing and accepting scope lines](#4-completing-and-accepting-scope-lines-us-ad41) says. |
| Editing           | Before accepting, the administrator can edit the values and the match. The values the source gave are kept unchanged next to the edited ones.                                                                           |
| Accepting         | Accepting creates, links or updates the Laboratory record by the rules of the [Catalog](../../laboratory_module/features/admin.md#1-catalog-us-ad01-to-us-ad08-us-ad26-to-us-ad28-us-ad41-us-ad44-us-ad45). When Laboratory refuses it, such as for a duplicate code, the record stays to review with the message. |
| Needed first      | Accepting a record also accepts the staged records it needs: a way of testing its parameter and method, a certificate the methods of its scope and its complete scope lines, a method its testing field. What Laboratory requires and the source does not give, such as the department of an in-house way of testing, is asked when accepting, once for all the records accepted together that miss it, such as the main group of every new parameter of a certificate's lines. A code or a department, which each record needs its own of, is asked only when one record misses it; when several do, they are refused and accepted one at a time. |
| Updates           | Accepting an update shows the current and the new values side by side and changes only the fields that differ. It does not restore an archived record.                                                                  |
| Many at once      | The administrator can accept or reject many staged records at once. The result lists each one that was refused with its message; those stay to review.                                                               |
| Rejecting         | A rejected record has an optional reason. Later runs do not stage it again while the source keeps the same values. The administrator can reopen it.                                                                    |
| Nothing automatic | No staged record becomes master data without an administrator accepting it.                                                                                                                                          |
| Origin            | A Laboratory record created, linked or updated by accepting shows its origin: the staged records with the address and time of the page each came from.                                                                    |
| Permissions       | Reading runs and staged records, starting runs, and accepting and rejecting are permissions the administrator holds and can give to other roles and people. Accepting also needs the permission to create or edit the master data it changes. No permission shows the sources. |

```mermaid
stateDiagram-v2
    [*] --> to_review: staged by a run
    to_review --> accepted: accepted
    to_review --> rejected: rejected
    to_review --> superseded: a later run staged other values
    rejected --> to_review: reopened
    accepted --> [*]
    superseded --> [*]
```

Acceptance criteria:

- The list of staged records opens with Needs your input, Matches to confirm and Ready to accept, in that order, each showing its records.
- A record whose accept was refused is under Needs your input with its message, and an incomplete scope line is there too.
- A record whose match is `82% similar to "Petrol"` is under Matches to confirm and says `Update "Petrol"`; confirming the match moves it to Ready to accept.
- A scope line whose sample type has a suggested match is under Matches to confirm until that match is confirmed or cleared.
- An accepted, rejected or superseded record is in none of the three groups.
- A staged method whose standard code exists, written with other case or spaces, proposes to link that method.
- A method entered in Laboratory after a run, written with other case or spaces, is linked when its staged record is accepted and is not created a second time.
- A certificate entered in Laboratory after a run with another issuing body is not changed by the first accept: its staged record proposes an update with the differences and stays to review.
- A staged certificate accepted with 30 methods, 5 of them already existing, creates 25 methods and leaves the 5 unchanged.
- A staged certificate with 3 complete scope lines and 1 incomplete, accepted with the main group given once, has 3 scope lines in Laboratory, none under Lines to Confirm, and the incomplete line stays to review.
- Selecting all the staged records of a run and accepting asks each missing value once and accepts them all.
- Accepting a way of testing whose parameter and method are staged accepts them first.
- Accepting an in-house way of testing without a department asks for one, and nothing is saved until it is given.
- Accepting a record that Laboratory refuses leaves it to review with the message, and accepts nothing else for it.
- Accepting 20 records at once of which 2 are refused accepts 18 and lists the 2 with their messages.
- Accepting an update changes only the fields that differ.
- Editing a staged value keeps the source's value, and the accepted record has the edited one.
- A rejected record is not staged again while its source is unchanged, and can be reopened.
- A testing method created by accepting shows its origin with the address of the page it came from.
- No menu, form or list shows the sources to an administrator, and the API refuses to read them.
- Someone without the permission to accept staged records does not see the Accept button, and the API refuses it.

### 3. Checking a subcontractor's accreditation (US-AD38)

| Rule      | Description |
| --------- | ----------- |
| Listed    | The form of a [subcontractor](../../laboratory_module/features/admin.md) whose accreditation number is that of a listed organisation, ignoring case and extra spaces, names that organisation under the number. |
| Unlisted  | When no listed organisation has the number, the form says so. The subcontractor can still be saved and used: the check informs, it refuses nothing. |
| No check  | Nothing is said for a subcontractor without an accreditation number, or while no organisation is listed. |
| Validity  | The list gives no end of validity, so the expiry date the administrator enters is not checked. |

Acceptance criteria:

- A subcontractor with the number `vilas 9950` shows the name of the listed organisation `VILAS 9950`.
- A subcontractor with a number no listed organisation has shows that it is not listed, and saves.
- A subcontractor without a number shows nothing about the list.

### 4. Completing and accepting scope lines (US-AD41)

| Rule                 | Description |
| -------------------- | ----------- |
| Scope lines          | A run stages each row of a list of accredited tests as one scope line per method of the row, under the staged certificate, with its material, its test name in both languages and its limit as the list gives them. The material is staged as a sample type with both names. A line a later list gives with the same values is not staged again. |
| Suggested parameters | Each line comes with suggested parameters, one per analyte or property its row measures, each with an English and a Vietnamese name, and shows where they come from, **Rules** or **AI**, and why: what the rules did, such as `Dropped "Determination of"; split at "and"`, or the model's reason in one sentence. The rules always run, from the test name and the limit. A suggested parameter the catalog lacks is staged as a test parameter with both names. |
| AI                   | Where the Assistant module is installed and set up, a run also has the [assistant](../../shared.md#sh-16-assistant)'s model refine the suggestions of the lines it stages: bilingual names, a row that names several analytes split, a name from the catalog used when it means the same. A page's lines are shown with the rules' suggestions first; the model refines them right after, while the run still works. What the model names for a line replaces the rules' suggestion and marks the line **AI**; a line the model gives nothing for keeps the rules' suggestion. A line that replaces an earlier version of it still to review is not sent, since it keeps that version's suggestions and what the administrator picked on it, and the suggestions the rules made that the model replaced are rejected, so accepting everything staged does not add them. |
| Set up               | The suggestions use the model, the key and the region of the Assistant module, and Onboarding has no setting or key of its own. Their tokens count on the laboratory's daily limit of the assistant. Without the Assistant module, or while it is not set up, nothing is sent and the run is as it is with the rules alone. |
| What is sent         | Only the public rows of the list, as the test name in both languages, the limit and the rules' suggestion, with the English names of the catalog's test parameters. Nothing about the laboratory's customers, documents or people. |
| AI unavailable       | An error, a timeout, a refusal, the laboratory's daily limit reached or an answer that cannot be read leaves the rules' suggestions, and the run's log says `AI suggestions unavailable` with a short reason. The model gets 90 seconds for a page; past that the remaining rows keep the rules' suggestions. Cancelling the run while the model answers is not held up, and nothing it answers afterwards is applied. The run ends as it would have. |
| Unchanged lists      | A list collected again with unchanged rows stages nothing and sends nothing to the model. A row that changed is staged again; it is sent again only when its earlier line is no longer to review, since a line that replaces one still to review keeps that one's suggestions and picks. |
| Limits               | Each line shows, per parameter, the unit, LOD and LOQ its limit gives, read from labels such as `Zn: 15 mg/kg`, from a value for each compound, or from a single value for all, and the Laboratory unit that unit matches. A range or a bound gives only its unit. The administrator corrects a row, and a corrected row is kept when the line's parameters change or a later list gives the line again. A unit Laboratory lacks is picked by the administrator, on the row or once for the line; no unit is created. |
| Completing           | The administrator confirms, changes or removes the suggested parameters and picks the sample types, the unit and the department of a line, for one line or for many selected lines at once. A line is complete with at least one parameter and at least one sample type, the one of its material counted. |
| Reviewing            | A line opens beside the row of the list it was read from: the certificate, testing field, material and test name in both languages, limit and method, with a link to the PDF. Next to it are what accepting the line creates or links, its method, sample type and parameters, each suggested match with how similar it is and confirmed or cleared on its own, then the parameters, sample types, department, unit and limit rows to complete. The administrator moves to the previous or next line from the form. |
| Accepting            | Accepting a complete line accepts what it needs first, its certificate, its method, its material's sample type and its parameters, then adds the scope line to the certificate by the rules of the [Catalog](../../laboratory_module/features/admin.md#1-catalog-us-ad01-to-us-ad08-us-ad26-to-us-ad28-us-ad41-us-ad44-us-ad45). A line the certificate already has with the same method, parameters and sample types is linked and not added again. Accepting an incomplete line is refused with a message naming what is missing, and it stays to review. Accepting a certificate accepts its complete lines with it. Accepting lines without their certificate accepts the certificate and the methods of its scope, but none of its other lines. A line whose parameter, method or sample type has a suggested match not yet confirmed, or that Laboratory refuses, stays to review with its message while the certificate and its other lines are accepted; the administrator is told how many lines stay to review and why. A sample type or parameter is created with its English and Vietnamese names, and a parameter whose name the catalog has, apart from case and spaces, is linked instead. Each parameter of an accepted line gets its in-house way of testing by the line's method in the line's department, and that way gets the line's sample types with the parameter's unit, LOD and LOQ, the default when the parameter has none for the sample type. A way of testing or a sample type of a way that Laboratory already has is kept as it is. The department is asked once for the selected lines that create a way of testing; a line without a unit for a parameter stays to review with a message naming it. |
| Nothing automatic    | Suggestions from the model included, no scope line, parameter or sample type becomes master data without an administrator accepting it. |

Acceptance criteria:

- A row of the list with two method codes stages two scope lines that name the same suggested parameters.
- Without the Assistant module set up, a run stages lines whose suggestions are marked Rules, and sends nothing to the model.
- With the Assistant module set up, the lines the model named are marked AI and show its parameters, and the lines it left out stay marked Rules.
- A suggested parameter shows Rules or AI in the list of staged records.
- A line whose limit labels its analytes, such as `Zn: 15 mg/kg Cu: 12 mg/kg`, suggests one parameter per label and says so.
- A line the administrator completed and a later list gave again with other values is not sent to the model, and keeps what was picked.
- When the model times out or refuses, the lines keep the rules' suggestions, the run ends done, and its log has one line naming the reason.
- The same list collected again stages nothing and sends nothing to the model.
- Selecting 10 lines and picking a parameter on them sets it on all 10.
- A line without a parameter or without a sample type is refused when accepted, with a message naming what is missing.
- A line whose suggested parameter matches a catalog parameter only as a suggestion stays to review when its certificate is accepted, and is accepted once the match is confirmed.
- Opening a scope line shows its row of the list beside its method, sample type and parameters; confirming a suggested match there leaves the line's other suggestions as they are.
- Selecting scope lines and choosing Confirm matches confirms the suggested matches of their methods, sample types and parameters; Clear matches makes them propose new records.
- A certificate with one line Laboratory refuses is accepted with its other lines; that line stays to review with its message.
- A scope line is accepted with its parameters only when the administrator accepts it, whoever suggested them.
- A line with the limit `Mg: 0,20 mg/L Ca: 0,30 mg/L` shows Mg with LOQ 0.2 and Ca with LOQ 0.3, both in mg/L.
- Accepting a line with a department and a unit adds the way of testing of each parameter, with the line's sample type, unit and LOQ, in Laboratory.
- A sample type Laboratory already has for the way of testing keeps its unit when the line is accepted.
- A line without a unit for a parameter stays to review with a message naming the parameter.

## III. Related documents

- [Onboarding overview](../overview.md)
- [Onboarding crawler](../../../specs/onboarding-crawler.md)
- [Assistant](../../../specs/assistant.md)
- [Laboratory administrator](../../laboratory_module/features/admin.md)
- [Shared technical features](../../shared.md)
