# Features of: Administrator

The administrator maintains the master data of the Laboratory module: test parameters, parameter groups, sample types, testing fields and methods, measurement units, regulations, registrations and designations, machines, chemicals and subcontractors. Quotations, the customer portal and testing all read the same master data. Prices, service packages and other commercial data are added by the E-commerce module; see the [E-commerce administrator](../../ecommerce_module/features/admin.md). The tables are drawn in [laboratory.prisma](../../../infrastructure/database/laboratory/laboratory.prisma).

## I. User stories

### Catalog

- **US-AD01** As an administrator, I want to maintain measurement units, packaging types, sample types, parameter groups, test parameters, testing fields and testing methods, so that quotations and testing use one shared catalog.
- **US-AD02** As an administrator, I want to organise parameter groups into sub-groups, such as Organophosphates under Pesticides, so that choosing parameters from hundreds is not a flat list.
- **US-AD03** As an administrator, I want to organise sample types under broader types, such as Cabbage under Vegetables, so that filtering by a broad type also finds the parameters of its narrower types.
- **US-AD04** As an administrator, I want to define how each parameter is tested, with its method, department or subcontractor and its unit and detection limits for each sample type, so that every test is done and reported the same way.
- **US-AD05** As an administrator, I want codes to be generated in a format I configure, so that codes are consistent and readable without typing them.
- **US-AD06** As an administrator, I want to delete master data that nothing refers to and archive master data that only finished documents still use, so that selection lists stay short while past quotations and results keep their references.
- **US-AD07** As an administrator, I want to maintain regulations with their limits per parameter and sample type, so that results can be compared with the limit that applies to the sample.
- **US-AD08** As an administrator, I want to maintain the laboratory's accreditations, registrations and designations in one list, each with its kind and the methods, parameters and sample types its scope covers, so that reports print the right mark, tests outside a scope the law requires are locked and the laboratory knows when a registration expires.
- **US-AD26** As an administrator, I want to define the steps of a testing method, each with its number, how long it takes, what to do and a note, so that everyone in the laboratory follows the same procedure.
- **US-AD27** As an administrator, I want to define the locations of the company's premises as a tree with a code and name, optionally belonging to a department and bookable, so that the laboratory can name every place where work is done.
- **US-AD28** As an administrator, I want to record the ISO 17025 accreditation certificates of the laboratory and create the testing methods they list in one go, so that the methods of an accreditation scope are entered once instead of one by one.
- **US-AD41** As an administrator, I want to keep the PDF of each regulation and each accreditation, registration or designation with its record and be warned when one is missing, so that the laboratory can show the document it works under.
- **US-AD44** As an administrator, I want the testing methods without steps marked and found with a filter, so that no method reaches the bench without its procedure unnoticed.
- **US-AD45** As an administrator, I want to record whether each testing method is a published standard or an in-house method, with the address of its official text, the standard an in-house method refers to and the PDF of its text, and see the methods that have none, so that the laboratory can show the text of every method it tests by.

### Machines and chemicals

- **US-AD09** As an administrator, I want to maintain machines with their location, status, calibration and maintenance, so that tests only run on machines that are fit to use.
- **US-AD10** As an administrator, I want to record which testing methods each machine can run, with how long a booking on it takes and how many samples it holds at once, so that a test is planned on a suitable machine.
- **US-AD11** As an administrator, I want to maintain chemicals with their identity, storage conditions and the methods that use them, so that the laboratory knows what each method needs.
- **US-AD42** As an administrator, I want adding a machine, linking it to a testing method, changing its capacity or recording its calibration or maintenance to recalculate the plans and order answers that use it, so that waiting and urgent tests take the new capacity at once.
- **US-AD43** As an administrator, I want to mark the machines whose results need their raw data, so that a tester sends a result with its evidence.

### Subcontractors

- **US-AD12** As an administrator, I want to maintain subcontractors with their contract, contact person and accreditation details, so that the laboratory sends work to the subcontractors it has a contract with.

### People and signing

- **US-AD13** As an administrator, I want to maintain departments, their teams and people with their contact details, login account, department and team, so that everyone who works for the laboratory is recorded in one place.
- **US-AD14** As an administrator, I want to maintain the approval chain of each document type, for signing it and for change requests on it, so that every document is signed by the right roles in the right order.
- **US-AD15** As an administrator, I want to group permissions into roles, assign roles to people and give a person extra permissions, so that everyone can do exactly their part of the work.
- **US-AD16** As an administrator, I want to choose where the tasks of each task type go and their default deadline, so that work reaches the right people automatically.

### Laboratory files

- **US-AD29** As an administrator, I want to see every device signed in to the laboratory folders and revoke one, so that a lost or shared computer stops syncing at once.
- **US-AD30** As an administrator, I want to turn a folder off, change its owner and members, and archive it with its retention date, so that folders follow the laboratory's rules.
- **US-AD31** As an administrator, I want to release a lock someone left, so that work on the file can go on.

### Report templates

- **US-AD36** As an administrator, I want to edit and version the templates of test reports, handover records, subcontract dispatches, quotations, invoices, payment receipts and reconciliation days in ONLYOFFICE and choose which versions are available, so that the laboratory's documents use its own approved layouts while issued files remain unchanged.

## II. Feature details

### 1. Catalog (US-AD01 to US-AD08, US-AD26 to US-AD28, US-AD41, US-AD44, US-AD45)

| Rule                 | Description                                                                                                                                      |
| -------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------ |
| Many links           | A test parameter can belong to several parameter groups and be tested on several sample types.                                                 |
| Lowest groups        | Parameters belong only to groups that have no sub-groups. A group that has parameters cannot be given sub-groups.                               |
| Main group           | Every parameter has one main group, which must be one of its groups. Reports per parameter group, such as revenue in E-commerce, count the parameter under its main group only. |
| Group tree           | A parameter group can have a parent group. Filtering by a group also finds the parameters of all its sub-groups. A group cannot be its own ancestor. |
| Sample type tree | Sample types form a tree of any depth. Filtering by a broad type also finds parameters explicitly offered on its narrower types. A type cannot be its own ancestor. Use narrower types when the material or form needs different technical settings; there is no separate matrix dimension. Parameter offerings, ways of testing, defaults, units, LOD and LOQ are configured explicitly for each type and are not inherited from its parent. |
| Way of testing | A way of testing combines one parameter, one testing method and the performing party: an in-house department or a subcontractor. Its applicability to each sample type holds the result unit, optional LOD and LOQ, and display precision. A way states whether its results are quantitative or descriptive, quantitative by default and locked once a result uses the way ([Results](../overview.md#results)), whether its results may be negative, off by default, and its standard turnaround: the working days its results take from sample receipt, including transport and processing for a subcontracted way. Every parameter and sample type still offered has exactly one default way. Methods and ways may exist outside the accreditation scope. |
| Offered ways | Offer only active ways explicitly applicable to the selected sample type. An in-house way needs at least one person of its department authorized for its parameter and, when it requires a machine, a suitable machine in use with valid calibration. A no-machine way does not need a machine. A subcontracted way needs an active subcontractor; its contract governs the outsourcing, so its accreditation is not checked. Any way needs a sampling requirement of its method for that exact sample type, so the samples it needs can be expected; without one it is not offered and says so. |
| Unavailable default | For a new order or an unaccepted quotation, show why its default is unavailable and list viable alternatives for Sales to choose explicitly. With no alternative, that parameter and sample type cannot be ordered. Never substitute silently. After acceptance, a different method requires a revised quotation and customer agreement; outsourcing to a subcontracted way with the same method does not. |
| Testing method | The code is the standard reference as printed in the scope, without surrounding parentheses, such as TCVN 6187-1:2009, or the laboratory's own code of an in-house method. A method has a title in each language. A new edition is a new method, not a version of the old method. Testing fields use the VILAS names Sinh, Hóa and Dược. |
| Method origin | A testing method is a standard, a method published by a standards body such as TCVN, QCVN, ISO, AOAC, SMEWW or USP, or an in-house method, the laboratory's own procedure; a new method is a standard. A method can link its official text, the address of its publication page starting with http:// or https://, and keeps the PDF of its text by the Legal record file rule. An in-house method names the published standard it refers to, such as TCVN 10912:2015; a standard names none, and making a method a standard clears it. A method can be saved and used without its text, but a standard with neither its official text nor its PDF, and an in-house method with neither a reference standard nor its PDF, show a warning on their form, are marked in the method list and are found by its Without official text filter. The method list can be filtered and grouped by origin and shows the origin and reference standard as optional columns. The testing screens show a method's steps, not its origin or its text. |
| Method subcontractors | A testing method that a subcontractor tests a parameter by lists those subcontractors on a Subcontractors tab, each with its code, name, accreditation number and accreditation expiry; opening a line opens the subcontractor. The tab is hidden while no subcontractor tests by the method. The list says who performs the method, not that the subcontractor is accredited for it. |
| Method steps         | A testing method has an ordered list of steps. A step has a number, how long it takes in minutes, what to do and an optional note, both in each language, and an optional location where it is done. Step numbers are unique within a method. The steps belong to the method, so every department and subcontractor way of testing that uses the method shows the same steps. A method without steps can be saved and used, but its form warns that it has no steps, the method list marks it and can be filtered to the methods without steps, and its ways of testing and the [testing screens](tester.md#8-standards-of-a-test-us-t37-us-t38) say so. |
| Location             | A location is any place in the company's premises, such as a floor, a working room, a manager's office, a meeting room, a bench, an area or a sampling point, with a unique code, a name in each language and an optional image. It can have a parent location, so locations form a tree of any depth, such as building, floor, room and bench, and can name the department that uses it. A location can be marked bookable, so people can book it on their calendar ([SH-11](../../shared.md#sh-11-schedules-and-reminders)). The administrator defines the layout; the system ships none. A location is not tied to a machine: it names any place work is done, such as a fume hood, a water point or a preparation room; stores and the locations inside them are Inventory stock locations. A location with an image is a map: each location inside it can be placed at a point on that image. The map shows the locations inside it at their points. |
| Accreditations, registrations and designations | One list and form, Accreditations, Registrations and Designations, holds every legal record that grants the laboratory a scope. A record has a number, an optional name in each language, a kind, an issuing body, a link to its official text, the page where its issuer publishes it, starting with http:// or https://, validity dates, which the list and form show with their year, an optional report mark, such as (*), and scope lines. Its kind is an accreditation (ISO/IEC 17025, the default), a testing activity registration, a designation by a ministry, an environmental monitoring eligibility or other; the list shows the kind and can be filtered and grouped by it. Each scope line names a testing method, its parameters and its sample types, at least one of each. A line without a parameter or a sample type, such as one carried over from a certificate that listed only methods or from a registration that covered a way of testing without a sample type, covers nothing: it shows the warning Missing parameter or sample type, and the record is found by the Lines to Confirm filter until the administrator completes it. A method may appear on several lines and several records. The form counts its scope lines and the distinct methods, parameters and sample types they cover. The form and the list show the record's status as a badge: Not Yet in Force before its first valid day, In Force, Expired after its last valid day, or Renewal Pending while it is marked so. The administrator marks Renewal Pending, with the form's Mark Renewal Pending button, on an active accreditation whose last valid day has passed while its renewal is under way, which keeps its tests unlocked and holds their reports ([Accreditation lapse](lab-head.md#14-accreditation-lapse-us-lh19)); Clear Renewal Pending removes the mark. The other kinds have no Renewal Pending. One set of permissions, on accreditations, registrations and designations, covers every kind. |
| Import from certificate | The administrator imports the scope lines with the standard code, optional title, parameters and sample types, choosing a testing field. An existing code links the existing method unchanged; a new code creates a method without steps. An omitted title defaults to the code, and other languages can be added later. A code may be on several rows; each row adds one scope line, and a line the certificate already has is not added again. A row without a code, a parameter or a sample type refuses the whole import. |
| Department           | An in-house pair of parameter and method names the department that tests it. Departments are maintained by the administrator (US-AD13). |
| Accreditation | Accreditation is determined on each sample test. Its way must be in-house, and a line of an active accreditation valid that day must cover its method, parameter and the sample type or one of its ancestors; a registration or designation does not make a test accredited. Validity is evaluated in the company time zone, including the last valid day; omitted date bounds are unbounded. Certificate changes and a daily job update the determination of the sample tests not yet approved or cancelled; an approved or cancelled test keeps the determination it had on that day. Each sample type of a way of testing shows whether it is accredited the same way. An archived certificate accredits nothing; a subcontracted test is not within the laboratory's accreditation scope. Accreditation scope inheritance does not create technical applicability for a child sample type. Customers order only accredited tests: an in-house way covered that day, or a subcontracted way, which its contract governs. The catalog shows a customer only what they can order, and a package only its parameters they can order, priced as their sum. Sales and the laboratory can order the rest; the order line marks it Not accredited, which the customer does not see, and says that its tests wait for the Lab Head's unlock. Once the laboratory has recorded a record whose kind locks, an in-house sample test is locked until the Lab Head unlocks it with a reason ([Lab head](lab-head.md#13-tests-outside-accreditation-us-lh18)) when no line of an active record of those kinds valid that day covers it; an unlocked test stays Not accredited. The kinds that lock are accreditation, testing activity registration and environmental monitoring eligibility: the law forbids testing outside a registration or an environmental monitoring eligibility, and the laboratory decides to test outside its accreditation only through the Lab Head. A test covered by any one of them is not locked. A designation or another record never locks; it only prints its mark. A subcontracted test is never locked. A test that only an expired accreditation with Renewal Pending covers is not locked; its report is held until quality assurance approves the lapse's risk assessment. |
| Detection limits | LOD and LOQ belong to the way of testing's applicability for one sample type, in that applicability's unit. Either or both may be absent; absence is not zero. A supplied value must be non-negative and LOD must not exceed LOQ when both are supplied. Invalid settings cannot be saved. Creating a result copies its unit, LOD and LOQ. Once used, an applicability's unit is locked; a different unit needs a replacement applicability configuration, not a different method or way. Changes are audited and never rewrite earlier result snapshots. |
| Codes                | Parameters, groups, sample types, subcontractors, customers, test requests and subcontract dispatches get a code from a sequence when none is typed, such as `CT.0001` for parameters, `NCT.0001` for groups, `LM.0001` for sample types, `TP.0001` for subcontractors, `KH.0001` for customers and `YC.26.11.0001` for test requests. Samples get their lab code from a sequence, such as `PTN.26.11.0001`. Test request and lab codes show the year and month, and are numbered again each month. The administrator can change the prefix and length; existing codes keep their value. A typed code must still be unique. |
| Sampling and storage | A sample type carries how to collect it, storage conditions, whether and for how many days it is kept after testing, and how it is disposed of. A sample type without instructions has none; it does not use its parent's. The amount to collect is not a property of the sample type: each testing method states it for the sample type in its sampling requirements, and the sample type lists them read-only. |
| Sampling requirements | Each testing method defines, for each sample type, the amount with its unit, container type and preservation condition needed: at most one requirement per method and sample type, with an amount above 0. Container type and preservation condition are text in each language; two requirements match when their English text is the same, ignoring case and spacing. Container type is an attribute, not a stock item. A sample type's narrower and broader types do not share its requirements. The expected-sample calculation groups compatible methods as described in [Reception](../overview.md#reception). |
| Packaging types | The list staff choose from when they record what the physical samples of a sample are handed over in, at collection and at the counter, such as bottle, jar or bag: a name in each language and an order in the list. The system ships common types; an archived type is no longer offered and stays on the records that use it. A packaging type is not a sampling requirement's container type, which describes what a method needs, nor an Inventory container. |
| Unit conversion | Each unit has a category and a factor to its reference unit. The system ships common units and suggests a new unit's category and factor for the administrator to confirm. Automatic conversion is only within one category. Once a unit is used on a result, its factor is locked; a changed factor requires a replacement unit. |
| Converted values | Within a category, conversion for comparison is suggested for the tester to confirm or edit. Across categories there is no automatic conversion: the tester enters the compared value, comparison unit and basis or reason. Keep the original measurement and audit the comparison and its changes. |
| Regulations | A regulation, such as QCVN 6-1:2010/BYT, has validity dates, which its list and form show with their year, and applies to named sample types and their descendants. New selections, choosing a regulation for a sample or an order's sample or changing the type of a sample that has one, must be active, in force and applicable; validity is evaluated in the company time zone, the last valid day is included and omitted date bounds are unbounded. Existing samples, and the samples a confirmed order creates from its accepted quotation, keep their reference and copied limits when it expires, with a warning. A limit is unique per regulation, parameter and sample type: numeric minimum, maximum or both with a unit, or text such as "Not detected". Zero is allowed and a numeric limit needs at least one bound. A limit may name its clause, such as "Table 1, item 12", in each language. A regulation names its issuing document, such as Circular 41/2018/TT-BYT, a link to its official text starting with https://, and the regulation that replaces it, never itself; the list shows all three. A limit's sample type is one the regulation names or a narrower type of one; a type that still has limits cannot be removed from the scope. Scope inherits; limit values do not. A child type without an explicit limit shows missing configuration, never a limit from another type: the regulation form lists each covered type that offers a parameter the regulation limits on another type, and a result shows that no limit applies. |
| Populate regulation rows | In a regulation form, select applicable sample types and add their explicitly offered parameters from the catalog in one action. Prepare one missing limit row per parameter and sample type; repeating the action adds no duplicate and preserves existing rows and limits. Suggest the unit from the catalog for the administrator to confirm. Leave numeric bounds and text limits for the administrator to enter; the action never infers regulatory limits. Rows remain form edits until saved, and incomplete limits cannot be saved. |
| Report mark | The report mark of a record, of any kind, is printed after the name of a parameter on the report when a scope line of the record covers the result's method, parameter and sample type or one of its ancestors, the record is active and the report's date is within its validity dates. A subcontracted result prints no mark. After its last valid day a record's mark is no longer printed. |
| Expiry warning       | Administrators are warned a number of days before a registration, designation, eligibility or other record expires and on the day it expires, its last valid day; an accreditation is renewed through Renewal Pending instead. The number of days is a system setting the administrator configures, 30 by default. A daily scheduled job sends the warnings through the mandatory `certificate.expiry` notification event, once before and once on that day; a renewed one is warned again before its new last valid day. |
| Legal record file | A regulation, an accreditation, registration or designation and a testing method each keep one PDF of the document itself. The form shows the file beside the record's fields and its lines, such as an accreditation's scope lines, when creating and when viewing, and the file stays in view while they scroll, so the entries can be checked against it; on a narrow window the file sits under the fields. Only a PDF is accepted, and a new file replaces the old one, which the record's history notes. A record without a file can be saved and used. A regulation and an accreditation, registration or designation without a file break the law: the form warns that the file is missing, the list marks it, and the list can be filtered to the records without a file. A testing method is warned about only when it also lacks its official text or reference standard, by the Method origin rule. Only people who work for the laboratory see the file. |
| Default replacement | Before archiving a default way, choose an active replacement for every parameter and sample type still offered. If no replacement exists, stop offering that pair first. Restoring a way never makes it the default automatically. |
| Permissions          | Creating, editing, archiving and deleting master data are permissions the administrator holds and can give to other roles and people. Everyone who works for the laboratory reads it. |
| Archiving            | Follows [Archiving and deleting](../../../business/archiving-and-deleting.md). Test parameters, parameter and method pairs and subcontractors are archived, never deleted. The Ways of Testing list on the parameter form archives and restores a pair with its Active toggle. Once a pair is archived, a new pair for the same parameter, method and subcontractor is allowed. |
| Deleting             | Units, unit categories, packaging types, testing fields, testing methods, parameter groups, sample types, regulations, accreditations, registrations and designations, locations, machines and chemicals can also be deleted when nothing refers to them, such as a sample type no parameter, sample or regulation names. |

Acceptance criteria:

- Creating a group, sample type, parameter, subcontractor or customer without a code fills the code from its sequence.
- Saving a code that already exists is refused with a message.
- A parameter in the sub-group Organophosphates appears when filtering by its parent group Pesticides.
- A parameter assigned to Cabbage appears when filtering by Vegetables.
- Making a group or sample type the parent of itself or of one of its ancestors is refused with a message.
- Adding a parameter to a group that has sub-groups, or a sub-group to a group that has parameters, is refused with a message.
- A parameter can be saved with several methods, groups and sample types, and the form shows them all.
- Saving a parameter whose main group is not one of its groups is refused with a message.
- A method can be saved with several steps, and the form lists them by step number.
- Saving two steps of one method with the same number, or a step without a number, how long or what to do, is refused with a message.
- Importing a list of 30 methods creates the ones that do not exist, links all 30 to the certificate, and leaves the 5 that already existed unchanged.
- Importing a row without a code creates nothing; omitting only the title uses the code as its title.
- A sample test is accredited only when a valid scope line covers its method, parameter and sample type or ancestor; a method match alone is insufficient.
- A subcontracted sample test is not in the laboratory's accreditation scope, even when its method is on a valid certificate.
- An in-house sample test that no valid scope line covers is locked until the Lab Head unlocks it; a subcontracted sample test is never locked.
- A method saved without steps shows the missing-steps warning on its form and is found by the list's Without steps filter; adding a step removes both.
- A negative result is refused unless its way of testing allows negative results.
- Changing whether a way's results are quantitative or descriptive is refused once a result uses the way.
- A regulation saved without a file shows the missing-file warning on its form and is found by the list's missing-file filter; uploading a PDF removes both.
- Uploading a file that is not a PDF to a legal record or a testing method is refused with a message.
- A new testing method is a standard; an in-house method keeps the standard it refers to, and making it a standard clears that reference.
- A standard saved with neither its official text nor its PDF, and an in-house method saved with neither a reference standard nor its PDF, show the missing-text warning on their form and are found by the method list's Without official text filter; adding the official text, the reference standard of an in-house method or a PDF removes both.
- A method's official text that is not a web address starting with http:// or https:// is refused.
- A new record of Accreditations, Registrations and Designations is an accreditation; its kind is shown on its form and its list, and the list can be filtered and grouped by kind.
- With an accreditation of lead on surface water only, a lead test on bottled water is locked; adding a testing activity registration or an environmental monitoring eligibility whose line covers lead on bottled water unlocks it without making it accredited, and a designation covering it leaves it locked.
- A laboratory whose only record is a designation locks no test.
- A designation with the mark (b) whose line covers E. coli on food prints (b) after E. coli on a food sample's report, not on a water sample's, and prints nothing once it has expired.
- Expiring or archiving an accreditation removes its contribution to sample-test accreditation; restoring a valid certificate recomputes it against the scope lines.
- An approved or cancelled sample test keeps its accreditation when a certificate expires or changes afterwards.
- A scope line without a parameter or a sample type covers nothing, shows the warning Missing parameter or sample type and its record is found by Lines to Confirm; saving a new or edited line without them is refused with a message.
- Importing a code on two rows with different parameters creates one method and two scope lines; importing the same row again adds nothing.
- A certificate can be saved with several scope lines and methods, and a method with several certificates.
- A location placed on its parent's image shows as a point on the parent's map.
- A location can be saved under a parent location, with or without a department and an image, and marked bookable or not.
- A location that a step, a sample, a machine, a booking or another module refers to cannot be deleted, only archived.
- A location cannot be its own ancestor, and two locations cannot share a code; both are refused with a message.
- A regulation's official text that is not a web address starting with http:// or https:// is refused, and a regulation cannot name itself as the one that replaces it.
- A regulation can give the same parameter different limits on two sample types, but cannot give that parameter and one type two limits.
- Adding parameters for selected applicable sample types prepares all missing parameter and sample-type rows in one action, with units for confirmation and limits left for entry.
- Repeating the action creates no duplicate and does not overwrite a limit already entered.
- A generated row without a valid numeric or text limit is refused on save, as a manually added row is.
- A child type without explicit technical applicability cannot be offered by inheriting its parent's way or default.
- A child type in a regulation's scope but without its own limit shows missing configuration.
- Choosing a regulation that is archived, not yet or no longer in force, or not applicable to the sample's type is refused; one whose last valid day is today is accepted.
- Removing a sample type that still has limits from a regulation's scope is refused with a message naming the limits.
- Negative LOD or LOQ, or LOD greater than LOQ, is refused; either limit may be absent.
- Changing catalog LOD or LOQ does not alter existing results; changing a used applicability's unit or a used conversion factor is refused.
- Archiving a default requires replacement for every active offering; restoring it does not reclaim any default.
- An archived record no longer appears when choosing records on a quotation or a parameter.
- A unit used by an active sample-type applicability cannot be archived or deleted; the message lists those configurations.
- A sample type that only finished samples use can be archived but not deleted.
- Saving an in-house pair without a department is refused.
- Saving the same parameter, method and subcontractor as a pair that is still active is refused. Once that pair is archived, the same combination can be saved again.
- A test parameter, a parameter and method pair or a subcontractor cannot be deleted, only archived, not even when nothing refers to it.
- The Ways of Testing list on the parameter form does not offer deleting a pair; a pair that is no longer used is archived with its Active toggle and can be restored the same way.

### 2. Machines and chemicals (US-AD09 to US-AD11, US-AD42, US-AD43)

| Rule            | Description                                                                                                                                   |
| --------------- | --------------------------------------------------------------------------------------------------------------------------------------------- |
| Machine         | A machine has a code, name, model, manufacturer, serial number, location and status: in use, under repair or retired. The location is chosen from the locations, such as the bench the machine stands on. Returning a machine to in use after a repair requires a calibration or maintenance record dated after the repair, or on its day and recorded after it. A machine in use is busy from the start of a booking on it until every booking sharing that interval has its result submitted, its measurement marked finished or is cancelled, and available otherwise. Busy is not unavailability: it returns no booking to the plan. A way that needs no machine has no machine to mark. |
| Service history | Each calibration, maintenance or repair is recorded with its date, who did it, its certificate or report number and when the next one is due. A planned service has no date until it is done, and may take the machine out of use for a downtime interval. A record can be edited, and the changes are kept in the audit trail. |
| Calibration | New bookings require a currently valid calibration, and a booking cannot end after the calibration validity. A machine never calibrated, or whose calibration has expired, cannot be booked until valid calibration is recorded. |
| Maintenance | A maintenance interval in days determines the next due date from completed maintenance. Planned maintenance reserves an unavailable time interval on the machine schedule. Once maintenance is overdue, new bookings are blocked until completion is recorded. |
| Machine use | Each link of a machine and a testing method gives the booking duration on that machine, covering preparation, measurement and time to repeat a failed measurement, and its capacity in samples, 1 by default. A way of testing needs a machine when its method is linked to at least one machine. Bookings whose ways use the same method share the machine only for exactly the same interval, up to that capacity; several parameters of one sample measured together take one place. For example, an ICP-MS linked to a metals method with capacity 20 measures Pb, Cd and As on 20 samples in one shared interval. A way that needs no machine has its own duration and capacity, with capacity 1 by default; its duration follows the total minutes of its method's steps whenever they change and can be adjusted, and a method without steps leaves it as entered; its bookings still reserve the tester and required locations. |
| Recalculating | Adding a machine in use with methods, changing a machine's status, archiving it or its maintenance interval, adding, changing or removing a link to a method, and recording, changing or deleting a calibration, maintenance or downtime recalculate at once the plans of the departments that use the machine's methods or have bookings on it, and the answers of open orders ([Machine changes](../../../specs/scheduling.md#machine-changes)). |
| Raw data | A machine marked Requires Raw Data sends a result measured on it from the web only once a file of its sample's folders is linked to the result ([Tester](tester.md#2-results-us-t05-to-us-t09-us-t17-us-t18-us-t22)). It is off for a new machine. |
| Chemical        | A chemical has a code, name, CAS number, formula, grade, storage conditions and the testing methods that use it. Stock, expiry, suppliers and how much of a chemical one test uses belong to the [Inventory module](../../../business/module-boundaries.md). |

Acceptance criteria:

- A machine with no current valid calibration, including one never calibrated, cannot be booked.
- A booking cannot overlap planned maintenance; overdue maintenance blocks new bookings until completed.
- Recording valid calibration clears its calibration block; booking still requires every maintenance and availability condition to hold.
- A machine that is under repair or retired cannot be chosen to run a test.
- Setting a repaired machine back to in use without a calibration or maintenance record dated after the repair is refused.
- A machine can be linked to a testing method only once; the link's duration is at least one minute and its capacity at least one sample.
- A testing method shows the chemicals it uses, and a chemical shows the methods that use it.
- A machine with a proposed, scheduled or running booking cannot be archived; once its bookings are done or cancelled, it can be archived.
- A machine that is in use, has any booking or service record, or is linked to a testing method cannot be deleted.
- A chemical cannot be deleted while a testing method uses it.
- Creating a calibrated machine in use linked to a testing method, linking a calibrated machine to that method, increasing a link's capacity or recording a valid calibration recalculates every department using the method: waiting and urgent tests take slots on the machine and their at-risk and outsourcing flags clear, while departments that do not use it are not recalculated.
- The Can be performed and In time answers and the expected return date of a draft order using that method turn yes or move earlier as soon as the machine and its link are saved.

### 3. Subcontractors (US-AD12)

A subcontractor is a company contact with the details the laboratory needs to send it work. Its name, address and people come from the contact.

| Rule                  | Description                                                                                       |
| --------------------- | ------------------------------------------------------------------------------------------------- |
| Contract governs | A subcontractor in use can be chosen on a parameter and method pair, outsourced to and sent dispatches under its contract. Its accreditation number and expiry are recorded for traceability; nothing checks them or warns about them. |
| Turnaround            | A subcontracted way of testing states its turnaround in days, transport and processing included. A dispatch's expected date is the date sent plus the longest turnaround of its ways of testing; the head may change it once the dispatch is sent. |
| Contact person        | A subcontractor has a default contact person, usually one of its people; any person contact is allowed. People with the subcontractor permission create and edit the subcontractor's own contact people. Archiving the default contact warns, and a draft dispatch to that subcontractor cannot be sent until another default contact is chosen. |
| Two roles             | A company may be both a customer and a subcontractor; a test of its own test request is never outsourced to it. |
| Parameters            | A subcontractor's form lists the parameters it tests in its Parameters tab: each of its ways of testing in use, by parameter, method and turnaround. On a saved subcontractor in use, whoever may create ways of testing adds one with Add a Parameter: a dialog opens the way with the subcontractor set and not changeable, to choose the parameter and method and enter the turnaround, negative results and sample types. Whoever may edit ways of testing opens a way of the list in the same dialog to change it. Both save only the way, so neither needs the permission to edit the subcontractor; everyone else reads the list. Ways are also added and changed on the parameter form. |
| Contract              | The laboratory keeps only a subcontractor's contract reference; contracts, their values and expiry are not managed. |
| Choosing the tester | Sales chooses a way of testing before quotation acceptance; otherwise its sample type's default is used. The customer sees a way on the quotation by its parameter and method only, never whether a department or a subcontractor performs it. Once accepted, changing the method requires a revised quotation and customer agreement; the head of department may outsource the test to a subcontracted way with the same parameter and method without the customer. When a department and a subcontractor test the parameter and sample type with the same method, the order keeps the default way if it uses that method, otherwise the in-house way. No portal page, quotation or report marks a test as performed by a subcontractor. Scheduling chooses resources for the agreed way. |

Acceptance criteria:

- A subcontractor in use can be chosen on a parameter and method pair whatever its accreditation expiry date.
- An archived subcontractor does not appear in selection lists, and saving a pair with one is refused with a message naming it.
- A person who may create and edit ways of testing, but not edit subcontractors, adds a parameter from a subcontractor's Parameters tab and then changes its turnaround there; the subcontractor's form lists the way with the new turnaround.
- A person without those permissions sees the Parameters tab without Add a Parameter and cannot open a way of it for editing.

### 4. People and signing (US-AD13 to US-AD16)

Follows [Approval and signing chain](../../../business/approval-and-signing-chain.md).

| Rule              | Description                                                                                                                       |
| ----------------- | --------------------------------------------------------------------------------------------------------------------------------- |
| Departments       | The administrator creates the laboratory's departments and puts people in them. Departments are Odoo's employee departments, and the head of a department is its manager. |
| Teams             | A department can be split into teams (tổ), each with its team lead. A team is a department under its department, and its manager is its team lead. A person can belong to one team of their department. |
| Person            | Each person has an Odoo employee. Their details are the employee's work contact. A person who signs in is linked to their Odoo user, which holds only the login. Internal users are created only through people; the administrator sees the internal users that no person links to, and links each one to a person or archives it. |
| Permissions       | A permission is an action on a document type: read, create, edit, archive, delete, sign, invoice or deliver. Each covers every record, only those of the person's department or only those of the person's team. |
| Roles             | A role is a set of permissions. The administrator assigns roles to people and can give a person extra permissions directly. A role can be given until a date, such as to a backup signer while no holder of an approval chain's top level is available; it is removed when that date ends, and both changes are recorded in the audit trail. |
| Approval chain    | Each document type has one chain for signing it and one for change requests on it.                                               |
| Levels            | A chain has levels signed in order. Each level names one of the roles that signs it, whether the signer must belong to the department that did the work, and whether it can reject. A person signs at most one level of a document version; the only exception is a Head of Department approving a result they entered. A document keeps the chain levels it had when its signing process started, with the first signature or rejection of its version; a changed chain applies only to signing processes started afterwards. Changing the role, position, department rule or rejection of a level that documents sign at, or removing it, archives the level, which those documents keep, and the chain gets a new level with the new values. |
| Task types        | Task types come with the modules, each with its trigger and the document and action its tasks open. The administrator chooses where new tasks go, a department queue, the holders of a role, the administrators or a person, and the default deadline. See [SH-10](../../shared.md#sh-10-tasks-and-to-do-list). |
| Archiving         | Follows [Archiving and deleting](../../../business/archiving-and-deleting.md). Roles are never archived. |
| Deleting          | The administrator can delete a department, team, person, role or approval chain when nothing refers to it: a department with no teams, people, parameter and method pairs or tasks; a team with no people; a person with no tasks, bookings or signatures; a role that no person holds and no approval level, archived ones included, or task type names; a chain none of whose levels has been signed. Deleting a person also removes their roles, a role its permissions, and a chain its levels. A level is deleted from its chain when no document signs at it, and archived otherwise. |

Acceptance criteria:

- A department created by the administrator can be named on a parameter and method pair.
- A document type cannot have two chains for the same purpose.
- A chain cannot have two levels in the same position.
- A person without a permission for an action, through a role or directly, cannot take it and does not see it in the interface.
- A permission given to a person directly adds to the permissions of their roles.
- A permission limited to the person's department hides the records of other departments.
- A permission limited to the person's team hides the records of other teams.
- A person's team must belong to their department.
- An internal user that no person links to is listed for the administrator, who links it to a person or archives it.
- A role given until a date is removed when that date ends, and both changes are in the audit trail.
- Changing a chain leaves the levels of a document whose signing has started unchanged.
- A department, person, role or approval chain that nothing refers to can be deleted.
- Deleting a department that has people, parameter and method pairs or tasks, or a role that a person holds or an approval level or task type names, is refused with a message listing them.
- A role cannot be archived; it is removed from people, approval levels and task types, then deleted.
- A person who has signed a document, or a chain with a signed level, cannot be deleted; the message lists the signatures.
- A task type cannot be created, archived or deleted on the screen; only its route, role and default deadline change.

### 5. Laboratory files (US-AD29 to US-AD31)

Follows [Laboratory files](../overview.md#laboratory-files).

| Rule        | Description |
| ----------- | ----------- |
| Devices     | Revoking a device stops its key at once; the person's folder memberships and other devices are kept. |
| Turning off | A folder that is turned off refuses uploads from everyone and still lets its members read and download. |
| Ownership   | Changing a folder's owner keeps the previous owner as a member. |
| Retention   | Archiving a folder sets its retention date from the retention period system parameter and keeps every version. |
| Review      | After that date, a daily job flags the folder for an administrator and gives the administrators' queue a Folder retention review task that opens the folder, due 24 hours later and done once an administrator approves the removal of its content. No stored bytes are removed without explicit administrator approval. |
| Removal     | Approval keeps version metadata and audit history, detaches eligible unsigned versions from their bytes, preserves signed content and content referenced by another version, then deletes only unreferenced bucket objects. |
| File signing | Versions of laboratory files are signed through the chain for signing laboratory file versions, which the administrator sets up with its levels before anyone signs a version; until then signing one is refused. |

Acceptance criteria:

- A revoked device cannot upload, download or list folders, and the person's other devices keep working.
- A turned-off folder refuses every upload and still lets its members download its files.
- Changing a folder's owner keeps the previous owner as a member.
- Archiving a folder sets its retention date and keeps every version.
- The daily retention job flags only archived folders whose retention date passed; it never removes content.
- Flagging a folder gives the administrators one review task, however often the job runs; approving the removal does it.
- Only a folder administrator can approve eligible content removal, and approval is recorded on the folder and in its audit trail.
- Approval preserves version numbers, hashes, sizes, authors, timestamps and signing history; signed versions remain downloadable.
- A version whose bytes were removed remains in file history, is marked unavailable, cannot be downloaded or restored, and retains its SHA-256 and size.
- Content still referenced by a version in any folder remains verified and downloadable; unreferenced content is marked removed and deleted from the bucket after approval.
- Releasing a lock lets others upload the file again and is recorded in the audit trail.

### 6. Report templates (US-AD36)

| Rule | Description |
| --- | --- |
| Document | A template prints one document: a test report, a handover record, a subcontract dispatch or, with E-commerce, a quotation, an invoice, a payment receipt or a reconciliation day. **Laboratory › Configuration › Document Templates** lists the templates of every document. [Document templates](../../../specs/document-templates.md) lists each document's bindings. |
| Template | Maintain DOCX templates for Vietnamese, English and bilingual documents. Edit, comment, co-edit and preview them in ONLYOFFICE. Template administration is a permission held by the administrator and assignable through roles. |
| Version | Save a draft, validate its required business-data bindings and preview it before making the version available. An available version is immutable; editing creates a new draft version. |
| Use | New reports use an available version matching their language, and a quotation the available version of its contact's language. Archiving stops its use for new drafts. Existing reports keep the exact template version and business data used for them. |
| History | Keep previous template versions and the reports that use them. A template change never regenerates an issued report. |

```mermaid
stateDiagram-v2
    [*] --> draft
    draft --> available: validate and make available
    available --> archived: stop use for new drafts
    available --> draft: create a separate new version
    archived --> [*]
```

Acceptance criteria:

- An administrator can edit and preview a template in the browser and make a saved, valid version available.
- A template missing required data bindings cannot be made available.
- Editing an available version creates another version and leaves reports using the earlier one unchanged.
- An archived version cannot be selected for a new draft, and its earlier reports remain readable.
- A person without template administration permission cannot change a template or its availability.

## III. Related documents

- [Laboratory overview](../overview.md)
- [E-commerce administrator](../../ecommerce_module/features/admin.md)
- [Approval and signing chain](../../../business/approval-and-signing-chain.md)
- [Module boundaries](../../../business/module-boundaries.md)
- [Database diagram](../../../infrastructure/database/laboratory/laboratory.prisma)
- [Glossaries](../../../glossaries.md)
- [Test reports](../../../specs/test-reports.md)
