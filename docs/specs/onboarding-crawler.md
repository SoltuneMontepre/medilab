# Onboarding crawler

Stories: US-AD32, US-AD33, US-AD34, US-AD35, US-AD37, US-AD38, US-AD41

## Goal

The Onboarding module reads public pages of trusted sources and turns them into staged records an administrator reviews, without ever reaching a site the developers did not ship, overloading a source, running anything a page contains or writing master data on its own.

## Design

### Models

| Model                              | Holds                                                                                              |
| ---------------------------------- | -------------------------------------------------------------------------------------------------- |
| `medilab.onboarding.source`        | A trusted source the developers ship: its adapter, host, start address, delay, page limit and whether it is turned on |
| `medilab.onboarding.organisation`  | An organisation a source lists, with its key at the source, name, tax ID and accreditation number  |
| `medilab.onboarding.run`           | One collection: its organisation, sectors, scope file, state, counts and log                        |
| `medilab.onboarding.snapshot`      | One fetched document: its address, time, content type, checksum and the attachment with its bytes  |
| `medilab.onboarding.staged.record` | One proposed master data record: its kind, key at the source, values, edited values, action, match and state |
| `medilab.onboarding.staged.limit`  | The unit, LOD and LOQ a scope line's limit gives one of its parameters, and whether the administrator edited them |

Runs and staged records are documents: they inherit `medilab.permission.mixin` and `medilab.audit.mixin` and ship their permissions in `data/permission_data.xml`, as [Module structure](../conventions/module_structure.md#permissions) says. A run names its staged records in `_audit_children`. Limit rows are rebuilt by every crawl and are not audited; the applicability that accepting writes is.

### Sources

Sources are chosen by the developers, not by the laboratory. Each source is a record in the module's `data/onboarding_source_data.xml`, with its adapter, host, start address, delay between requests (2 seconds by default), page limit per run (500 by default) and whether it is turned on. Adding, changing or turning off a source is a code change reviewed in a pull request, and reaches an installation when the module is upgraded.

The module ships two sources, turned on: the BoA organisation search, read by the `boa` adapter with a delay of 2 seconds, and the FDA Bacteriological Analytical Manual (BAM), read by the `fda_bam` adapter with a delay of 30 seconds. A source's delay is set to at least the `Crawl-delay` its `robots.txt` asks. The demo data keeps them on, so a demo collects from them as an installation does. Its made-up organisations belong to a source of its own that stays off, since no site lists them.

The owner allows collecting from BoA. The BAM is in the public domain and serves food and cosmetics. Not shipped for now are the EPA's methods, whose reuse carries a non-commercial caveat; the TCVN standards at `tieuchuan.vsqi.gov.vn`, whose certificate chain does not verify, since the fetcher keeps verifying certificates; and the scopes of other laboratories.

- The source model is not a document: it has no permissions, no menu and no views, and no group, the administrator's included, gets an access rule on it. Code reads it with `sudo()`.
- Administrators see neither the sources nor their settings. A staged record shows only the address and time of the page it came from.
- A run reads every turned-on source: the organisation's own source for its scope, and every source whose adapter lists the run's sectors for them.

### Adapters

An adapter is a Python class registered under a key, such as `boa`, that knows the pages of one kind of source. A source names its adapter; a source of a new kind ships with its adapter. An adapter:

- lists the organisations of the source, as pages to fetch and a parser that yields organisations;
- gives the first pages of a run for an organisation and for sectors;
- parses a fetched document into staged values and further pages to fetch on the same host.

An adapter never makes a request itself. It only returns addresses, and the fetcher below fetches them, so every adapter follows the same safety rules.

The module ships these adapters:

| Adapter   | Reads                                                                                               | Stages                                                                                                                                                           |
| --------- | --------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `boa`     | The organisation search, page by page; an organisation's page; the PDFs of its accreditation scope. | Organisations; the certificate, from the organisation's page; the testing fields, methods, sample types, suggested test parameters and scope lines of the list of accredited tests, each method and scope line under its certificate. |
| `fda_bam` | The chapter index of the Bacteriological Analytical Manual, for food and cosmetics.                 | The `Microbiology` field and one method per current chapter.                                                                                                     |

The `boa` adapter reads BoA's pages as follows:

- An organisation's key is the slug of its page, such as `phong-hoa-nghiem-xang-dau`, and its name is followed by its governing unit in parentheses when that is given and differs. BoA gives no tax ID. Every listed organisation is kept, whatever its status, and the next list page is the pager's `rel="next"` link.
- The certificate is staged from the organisation's page only, in English, since accepting it writes the names of its scope's methods in its language: its code is the accreditation number, its issuing body `BoA` and its end of validity the page's "Ngày hiệu lực". Its start of validity stays empty for the administrator to fill: the published decision and scope leave its day blank, and staging the certificate from a second document as well would give it two checksums, so every run would supersede it.
- The PDFs of the scope are those its block links to (`a[href]`) and those it shows in embedded viewers (`iframe[data-src]`). Both are fetched, since their addresses do not tell them apart. One whose text holds `LIST OF ACCREDITED TESTS` stages its testing fields and methods, in English; any other, such as the decision, stages nothing.
- A list is read as a table from its characters' positions and its drawn cell borders, cell by cell: the row's number, material, test name, limit and method codes, under the field of testing of the heading above it. A material applies to the rows below it until the next material or field heading, across pages. The Vietnamese and English halves of the material and test name are told apart. Any failure to read the table gives no rows. At most 150 pages are read, and a page with more than 20,000 layout objects is skipped, so a hostile PDF cannot keep the job busy.
- A list without drawn borders gives no rows and is read as a text stream instead, which stages its testing fields and methods only. A scanned list stages neither.
- A testing field's key is its Vietnamese name, such as `Hóa`, and its name the English one, such as `Chemical`; it has no code. A method belongs to the field of the last field header before its row.
- A method's code is the standard body, the number without inner spaces, the version after `-` or `:`, and the reapproval year in parentheses when printed, such as `ASTM D525-12a (2019)`. The number keeps a final capital letter and the parts of a Standard Methods code, as in `SMEWW 3113B:2017` and `SMEWW 4500-NO3-.E:2017`. A compound body such as `BS EN` or `EN ISO` keeps its space. `Official Method` or `Method` after the body is left out, so `AOAC Official Method 2015.01` reads `AOAC 2015.01`. A body right after `/`, as in `ISO/IEC 17025`, starts no code.
- A method's key is its code within the certificate, `<certificate code>: <code>` such as `VILAS 001: GOST 8226-22`, or its code alone when the scope gives no certificate code. Its name is the English test name of its row, else its code; the name ends before the header of the next page and before the label of a limit of quantitation, such as `Benzen/ benzene:`. A code listed in several rows is staged once, with its first row's name, under the certificate whose code the scope gives. A method without a standard body, such as an in-house method, is not staged; the administrator adds it by hand.
- A material of a list read as a table is staged once as a sample type, keyed by its English name in lower case, with its English name and its Vietnamese name.
- Each row of a list read as a table stages one scope line per method code, under its certificate, keyed `<certificate code>: <method code>: <material>: <test name>` in English, without the row number, so a list that renumbers its rows stages nothing again. A line holds the key of its staged method, the key of its material's sample type, the test name in both languages and the limit as the list gives it. A row before the first material has no sample type key. Rows with the same certificate, method, material and test name but a different limit stage one line, the first.
- A scope line's limit is read into one row per parameter of the line, the staged ones that are to review or accepted and the picked ones: the parameter's English name, the unit as the list writes it, the Laboratory unit it matches, the LOD and the LOQ. A single number is a LOQ, `≥ x` too; a number after `eLOD`, `POD` or `LOD` is a LOD; a range such as `(0 ~ 25) % vol` and a bound such as `Tới/to: 400 oC` give only their unit; a number with a comma has the comma as its decimal separator. A number joined to a letter, a slash or a hyphen, such as the `1,1,1-` of `1,1,1-Trichloroethane`, is part of a label, and a number that cannot be read, such as `1.000.5`, gives no row values. A segment labelled with a parameter's English or Vietnamese name, ignoring case, goes to that parameter; a segment for each compound or element, a segment labelled with the line's material, and the only segment of a limit, whatever its label, go to every parameter; other labels are ignored. A unit matches a Laboratory unit by name with spaces removed and case and `µ` folded, `oC` and `0C` read as `°C` and `%wt` and `% khối lượng` as `%`; a unit with no match is left for the administrator, and no unit is created. The rows are read again whenever the line's parameters change; a row the administrator edited is kept, even for a parameter the line no longer has. Upgrading the module reads the limits of the lines to review staged before.
- Each row also stages the parameters the rules suggest for it, once each as a test parameter keyed by its English name in lower case, with its English and Vietnamese names and the origin `Rules`; its scope lines name them, carry the origin `Rules` too and keep a note of what the rules did, such as `Dropped "Determination of"; split at "and"` or `Labels of the limit`. The note is not a value of the source, so it does not change the line's checksum. A limit that gives at least two labels, each before a colon and a value, with or without `;` between them, such as `Aromatics: (5 ~ 99) % vol; Olefins: (0,3 ~ 55) % vol` or `Zn: 15 mg/kg Cu: 12 mg/kg`, gives one parameter per label; a label `<Vietnamese>/<English>`, such as `Benzen/benzene`, split at the first slash after a word of two letters or more, gives both names, otherwise the label is both names. A limit that states a detection limit (`eLOD`, `LOD`, `POD`) labels sample types, not analytes, so its labels name no parameter. Otherwise the test name gives them: its leading verb phrase (`Determination of`, `Test methods of`, `Xác định`, `Thử nghiệm` and the like) and the words `content` and `hàm lượng` are dropped, and so are a condition it ends with outside brackets, from `at` or `ở`/`tại` to the end, such as `at Atmospheric Pressure`, and the technique it ends with, from its first word outside brackets to the end, such as `Petrifilm count plate method`, `Colony count technique at 30 °C`, `using Symphony agar`, `Gravimetric method`, `Phương pháp lọc màng` or `Kỹ thuật đếm khuẩn lạc`, so rows that measure one analyte by several techniques share its parameter; a name that lists several with `and` or `và` outside brackets is split when both languages list as many, the names are paired by position and each that starts with an all lower case word of letters gets a capital letter, so `pH` and `p/m-xylene` keep their case. A name missing in one language is the other's.

The `fda_bam` adapter reads one page, the chapter index, for food and for cosmetics alike, and lists no organisations. A chapter's key is `FDA BAM Ch. <number>`, such as `FDA BAM Ch. 4A`, and its name the chapter link's text. Every chapter is a method of the one field `Microbiology`, staged in English with the run's sector. Appendices and the archived chapters are skipped. A page without the chapter table, or without a chapter in it, stages nothing and is skipped with its reason in the run's log.

### Fetching

The fetcher is the only code that makes requests to sources, and the module makes no other outbound request: the [AI suggestions](#ai-suggestions) are asked of the Assistant module, which makes the call. The fetcher uses `requests`, which Odoo already depends on.

- It fetches only `https` addresses on the source's host, verifies the certificate, follows no redirect by itself, and checks a redirect's target against the host before fetching it.
- It reads `robots.txt` of the host once per run and skips a disallowed path. A `robots.txt` that redirects off the host or more than five times disallows every path for the run; one that answers `4xx` or cannot be used, such as one that is not plain text, allows every path.
- It waits at least the source's delay between two requests of a source, across workers, by keeping the time of the last request on the source row, locked while it is read and written. The lock leaves the records that name the source writable, so staging, reviewing and accepting go on while a source is read.
- It sends only `GET` requests with a `User-Agent` naming MediLab, no cookies kept between requests and no credentials.
- It stops reading a response after 10 MB and after a 30 second timeout, and accepts only HTML, PDF and JSON content types.
- It counts the pages of each source in a run against the source's page limit, and queues no more of that source's pages once the limit is reached.

The fetcher's tests show that a page on another host, a redirect off the host and a path `robots.txt` disallows are not fetched and are named in the run log; that two requests to a source are never closer than its delay; that another worker writes a record of a source while a request holds its row; and that a run stops at the page limit, the size limit, the timeout and a refused content type.

### Parsing

A fetched document is data. HTML is parsed with `lxml` into a tree that is only read; no script, style or link in it is run or fetched. Text from PDF documents is extracted without running their actions; a PDF without text is skipped with a log line. Every staged value is plain text, trimmed, with control characters removed. Values keep the source's language in the language field of the staged record.

### Runs and the scheduled job

A run uses the job `onboarding.crawl` ([Scheduled jobs](scheduled-jobs.md)). Starting a run queues one item per first page of each source it reads, with the item key `<run id>:<address>` and the source in the payload, so an address is fetched once per run. The handler `_handle_onboarding_crawl` fetches the page, keeps the snapshot, has the adapter parse it, stages its records and queues the pages it links to. A network error or a `5xx` answer is retried, and while a source cannot be read its other pages wait for that page's first retry without spending an attempt; a `4xx` answer raises `PermanentJobError`. A run ends when it has no pending or running items left: `done` when none failed, `failed` otherwise, and its counts and log are written then. The job's finder ends it as a pass starts, so handling a run's last item triggers the job's cron at once rather than at its next minute. Cancelling a run cancels its pending items.

The job `onboarding.organisations` refreshes the organisations of each turned-on source, weekly by default, through the same fetcher. A refresh starts when the source has no refresh item pending or running and its last refresh began more than half the cron interval ago. When it starts, the organisations not seen since the previous refresh are archived, but only if that refresh had no failed page and saw at least one organisation.

Uninstalling the module turns the crons of both jobs off, deletes their items and the runs nothing refers to, and then the jobs left without runs, so Odoo removes their crons. A finished run carries the audit entry of its end, which only the cleanup job removes, so a job that has run stays, its cron off.

### Scope file

A run can carry the laboratory's list of accredited tests as a file. The `boa` adapter reads it with the parser of the scope PDFs it fetches, so a file and a fetched scope give the same keys and values.

- Starting the run reads the file once to check it: it is at most 10 MB, starts as a PDF, has text and lists at least one method. Otherwise the start is refused with a message and the run stays a draft.
- The certificate code of the file is compared with the accreditation number of the run's organisation, ignoring case; another number refuses the start. With no organisation, the organisation of the adapter's source with that number becomes the run's.
- The file is one more item of the job `onboarding.crawl`, queued before the first pages of the organisation, with the item key `<run id>:<file name>`, so its records are staged without waiting on the source. Its handler makes no request: it keeps the file as a snapshot whose address downloads the file from the run, and stages what the adapter reads. It runs while the adapter's source is turned off, since it reaches no site, so a demo can show it.
- The certificate is staged from the file only when the file gives its code and its end of validity, with the same values as the organisation's page: code, issuing body `BoA`, no start of validity and the end of validity after `đến ngày`. The methods name it as their certificate.
- A file counts as a fetched page in the run's counts, and the run's log names it as read. When no listed organisation has its number, the log says the file was not checked against a source.
- A page of the run's organisation, or a page it links to, that cannot be read now (`PageUnavailable`) is not retried in a run with a file: its item ends done with `unreachable` in its payload, the run ends `done`, and the log line of the page is `<address>: the source could not be reached; the scope file was not checked against it.` A `4xx` answer, a page of a sector and a failed file fail the run as in any run. The file's item waits on no unavailable source, since it makes no request.

### AI suggestions

When the Assistant module is installed and [set up](assistant.md#calling-bedrock) and a page stages scope lines the AI may refine, the handler queues an item of their own for the AI, keyed `<run id>:ai:<snapshot id>`, after the page's: the page's records are committed and shown before the model is asked, and the run ends only once that item has settled, as any other. The item refines the parameters of the lines of that page still to review. Without the Assistant, or while it is not set up, no item is queued, nothing is sent and nothing is logged. A line a list gives again with unchanged values is not staged, so it is neither refined nor sent again.

- **The link.** Onboarding does not depend on the Assistant and imports nothing of it. It looks for the model `medilab.assistant.answer` in the registry and asks it whether it is available; where the model is missing or says no, the rules' suggestions stay. Onboarding has no key, model or setting of its own: the call uses the [assistant's model, key and region](assistant.md#outside-a-conversation), and its tokens count on the laboratory's daily limit of the assistant, under the user the run's job works as.
- **What is sent.** One request carries at most 20 rows and the catalog, the English names of at most 500 test parameters. A row is the Vietnamese and English test name and the limit of the list, the parameters the rules suggested for it, and a key, that of one of its lines; the lines of a row with several methods are one row. A line that supersedes an earlier one still to review is not sent: it takes over that one's suggestions and the picks made on it, and the review wins. Nothing else leaves the system: no organisation, certificate, document or person.
- **The call.** One structured answer of `medilab.assistant.answer` per request, with a timeout of 60 seconds, or of what is left of the item's 90 seconds when that is less, at most 8,000 tokens of answer, and a JSON schema for the answer: for each row its key, its parameters, each with an English and a Vietnamese name, and a reason in one sentence. The system prompt asks for one parameter per analyte or property, splitting a row that names several, a name of the catalog when one means the same, the rules' suggestion when it is right, and only the rows it was given. No answer, or an answer of another shape, raises `AiUnavailable`, which no caller lets end a run.
- **What it changes.** For each row the answer names with at least one parameter, its lines take those parameters, the origin `AI` and the note `AI: <reason>`, the reason cut to 200 characters. Each is a staged test parameter keyed by its English name in lower case: one the rules staged from the same page under that key takes the names and the origin of the answer, and is matched again, when only the lines the AI refines name it; when other lines name it too it stays as the rules staged it, and the answer's parameter is staged beside it. One staged by an earlier page or run is linked as it is. The parameters the rules staged for the refined lines that no line names any more are rejected, with the reason that the AI's suggestion replaced them, so accepting every staged record does not put them into Laboratory, and a rerun does not stage them again. A row the answer omits or gives no parameter, and a key the request did not carry, change nothing.
- **When it fails.** The lines keep the rules' suggestions, those of rows already refined stay refined, and no later batch of the page is sent or applied. A batch is applied in a savepoint, so an answer that cannot be applied leaves none of its lines half changed. The AI gets 90 seconds for a page's item: past that no further batch is sent. No lock is held while the model answers; the item locks the run's row only to apply the answers, so a run cancelled meanwhile makes the item retry, and the retry sees the run cancelled and applies nothing. The run does not fail: its log has the line `AI suggestions unavailable: <reason>` for the page, the reason a short phrase such as `timed_out`, `busy (ThrottlingException)`, `daily limit reached`, `unreadable answer`, `time limit` or `answer not applied`, never what the request carried, and `AI suggestions: <n> scope lines` when any line was refined.

### Staging

The key of a staged record is its adapter's key for it at the source, such as a method's standard code within a certificate. A checksum of its values tells whether the source changed it:

- the same key and checksum as a staged record that is to review, accepted or rejected stages nothing;
- the same key with another checksum stages a new record, and an older one to review becomes `superseded` and passes its children, such as the methods of a certificate's scope, to the new one. A superseded scope line also passes the parameters and sample types picked on it, and its edited limit rows. The scope lines that name a superseded test parameter, the unchanged ones included, name the new one instead.

Matching an existing Laboratory record runs when a record is staged and again when its values are edited. Accepting matches again each record, and each method of its scope, that proposes to create a certificate or method whose code Laboratory has since been given: one with the same values is linked, and one with other values proposes an update and stays to review with a message. Codes are compared after removing spaces and folding case and compatibility forms, such as full-width digits; the name of a sample type or test parameter that is the same apart from case and runs of spaces matches and is compared as the same, a testing field's name that is the very same matches, other names match by trigram similarity, as a suggestion whose similarity is kept as its score and shown as a note, such as `82% similar to "Petrol"`; a code or same-name match scores 1. The lists confirm or clear the suggested matches of the selected records at once, and for a scope line those of its method, sample type and parameters still to review; records not to review are left as they are. Upgrading the module scores the suggested matches still to review; installing the module creates the `pg_trgm` extension when the database lacks it.

### Review groups

A staged record keeps what it waits for in `attention`, stored so that the list groups and filters by it: empty unless the record is to review, then `match`, `input` or `ready`, the order of the groups being `input`, `match`, `ready`.

- `match`: its match is suggested, or it is a scope line with a need that is to review with a suggested match.
- `input`: otherwise, it has the message of a refused accept, or it is a scope line that is not complete.
- `ready`: any other.

The value follows the record's status, message and match and, for a scope line, its completeness and its staged parameters. A scope line names its method and its sample type by key, which no dependency follows, so a write of a staged sample type's suggested match computes the scope lines to review again; a method matches by code and is never a suggestion. Upgrading the module fills the value of the records staged before.

What accepting does (`Create new`, `Link to "<record>"`, `Update "<record>"`) and why a record is not ready (its message, else its match note) are computed on read, in the reader's language.

### Accepting

A scope line opens from its certificate's list in a form of its own, with the row as the list gives it on one side, read from its source values and its certificate's, and on the other the staged records accepting it needs, each with its action and match note and buttons that confirm or clear that record's match, then the values to complete and the limit rows. The other kinds open in the general form.

Accepting runs as the administrator, through the same `create` and `write` of the Laboratory models that their forms use, so their constraints, permissions and audit entries apply. It runs in the administrator's language, so Laboratory's messages come in that language; a name is written in the language of the staged record, and a sample type or test parameter also gets its Vietnamese name. Accepting a certificate accepts the methods of its scope into the catalog: a method it matches, or one with the same code, is kept unchanged, and a new one is created in its testing field. Methods whose codes differ only in case, spaces and compatibility forms become one method, under the code of the method they match, if any. Then it accepts its complete [scope lines](../functional/laboratory_module/features/admin.md#1-catalog-us-ad01-to-us-ad08-us-ad26-to-us-ad28-us-ad41-us-ad44-us-ad45): each line is accepted in its own savepoint, so a refused line stays to review with its message and the certificate and its other lines are still accepted. A line whose method, sample type or parameters have a suggested match not yet confirmed is refused until the administrator confirms or clears it. Otherwise its method, sample type and parameters still to review are accepted, a confirmed update excepted, whose matched record is used unchanged, and the line is created on the certificate with its parameters, the picked ones included, and its sample types; a line the certificate already has with the same method, parameters and sample types is linked. Each of its parameters then gets the active in-house way of testing by the line's method, created in the line's department when it has none, since a subcontracted way is not the laboratory's own; and that way gets its applicability to each of the line's sample types, created when it has none with the unit of the parameter's limit row, else the line's unit, and the row's LOD and LOQ. An applicability Laboratory already has is kept as it is, since its unit locks once results use it. A new applicability is the default when the parameter has no default for the sample type. A line that must create a way without a department, or an applicability without a unit, is refused with its message, such as `Pick the unit of Benzene on <line>.`, and Laboratory's own checks apply, such as a LOD greater than the LOQ. A rejected parameter on a line does not count. The lines that stay to review are counted in the result by why: incomplete, matches to confirm, a unit or a department missing, or refused. Accepting scope lines without their certificate accepts the certificate first, once for all the selected lines, with the methods of its scope and without its other lines: when it is refused, the selected lines are refused with its message without accepting it again. An incomplete line is refused. Before accepting, one window asks each value the selected records, or the records they need, miss once, and writes it to every record that misses it, such as the main group of all the parameters to create. A code or a department is asked only when one record misses it; several records that miss one are refused with their message and accepted one at a time. Scope lines are the exception: the department of the ways of testing they create is asked once, only for the lines that create one, and written to every selected line that misses it. Each staged record is accepted in a savepoint with the records it needs, so a refusal leaves it and them to review and does not undo the others of a batch. The accepted record is kept on the staged record as its model and id.

Laboratory does not know about Onboarding. The module adds the origin to the forms of the master data it stages by extending their views with a button that opens the staged records of the record. It extends the subcontractor form the same way, with a line computed on read that names the listed organisation whose accreditation number is the subcontractor's, or says that none has it; nothing is stored on the subcontractor.

### Document types

| Document type | Actions            | Scopes |
| ------------- | ------------------ | ------ |
| Run           | read, create, edit | all    |
| Staged record | read, edit         | all    |

`create` makes a draft run; `edit` starts and cancels a run, refreshes the organisations, and edits, accepts, rejects and reopens staged records. Neither document has `delete`.

### Network

The cluster lets Odoo reach the hosts of the turned-on sources over HTTPS. No other outbound access is added for the module; the AI suggestions go out through the [Assistant](assistant.md#network).

## Related documents

- [Onboarding overview](../functional/onboarding_module/overview.md)
- [Onboarding administrator](../functional/onboarding_module/features/admin.md)
- [Assistant](assistant.md)
- [Scheduled jobs](scheduled-jobs.md)
- [Permissions](permissions.md)
- [Audit trail](audit-trail.md)
- [Database diagram](../infrastructure/database/onboarding/onboarding.prisma)
