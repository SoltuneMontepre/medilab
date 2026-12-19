# Demo data conventions

How the `sol_demo` module seeds data for demos and browser checks.

## Rules

- Every feature adds demo data to `src/core/modules/sol_demo` in the same change as the feature, so it can be shown and checked in the browser right after it is built.
- Demo data covers the feature's flows: at least one record in each status of its lifecycle, and the cases its acceptance criteria name, such as an expired lot or an overdue calibration.
- Records are realistic for a Vietnamese testing laboratory, in Vietnamese and English where the field is translatable. They never contain real customers' or people's data.
- The customer's name for a demo sample is a product a customer would send, with its brand, pack and lot, such as Nước khoáng La Vie 500 mL, lô 2411 or Cà phê rang xay Trung Nguyên 500 g, lô 0925. The brand appears only as a sample name: demo customers stay fictional companies and never carry a brand's name.
- People, companies and addresses are written in Vietnamese with diacritics, such as Đặng Thị Lan and Công ty TNHH Kiểm nghiệm Phương Bắc. Accreditation numbers are fictional and start at VILAS 9000, above the numbers BoA has issued.
- A `demo.<role>` user exists for every role, to check that role's screens. A role held in each department names the department instead, such as `demo.head_of_chemistry` and `demo.head_of_microbiology`. Their password is `demo`; a deployed environment can set another one with the `MEDILAB_DEMO_PASSWORD` environment variable at install.
- Every demo person keeps a signature of their name written by hand and a [signing authenticator](../specs/signatures.md) of the demo secret `MEDILABDEMOSIGNINGKEY234567ABCDE`. Add it as a key in an authenticator app, such as Google Authenticator, to sign as any demo user; browser checks compute its codes. A deployed environment can set another secret with the `MEDILAB_DEMO_SIGNING_SECRET` environment variable at install. The laboratory's own people never get the demo secret or a generated signature.
- Demo data creates departments, people and roles and gives them shipped permissions; it never creates a permission ([Module structure](module_structure.md#permissions)).
- `sol_demo` depends on every module it seeds data for. The other modules never depend on `sol_demo`.
- Files live in `data/<module>/<model>.xml`, where `<module>` is the module that defines the model, such as `data/sol_laboratory/test_parameter.xml`, `data/base/res_partner.xml` and `data/account/account_move.xml`. The manifest lists them in dependency order.
- While Inventory is out of scope ([Menus](../business/module-boundaries.md#menus)), `sol_demo` seeds none of its data and does not depend on it: no stock items, suppliers, purchase orders, stores, cost centres or recipes, and no storekeeper.
- A record that needs records loaded after it is completed in a later file, such as a team's lead set in `person.xml` once the people exist. An upgrade skips that completion for a record the same upgrade created, so a record that later data needs completed, such as a handover record signed before a return of its extras, is completed by a seeding function instead.
- Odoo loads a module's `i18n/vi.po` after its data files and before its `post_init_hook`. A record that copies the translated values of demo records, such as a sample's portions keeping the container and preservation of their sampling requirements, is made by a seeding function, so it copies their Vietnamese.
- Record XML ids are `demo_<model>_<short name>`, such as `demo_test_parameter_lead`. Records that seeding code creates in Python follow the same rule. The parent Odoo creates for a delegated record, such as a product's template, keeps the name Odoo gives it: the record's id followed by the parent model.
- Data files use `noupdate="1"`, so upgrading the module does not overwrite records changed during a demo. Function calls stay outside it, so every upgrade runs them: a seeding function, which adds only what is missing, or a call that records loaded after it need, such as flagging Odoo's stock location as the central store, because an upgrade leaves the records of other modules unchanged.
- A setting that makes a demo record refuse what seeding functions do, such as a machine that sends a result only with its raw data, is set after every seeding function. A seeded result has no raw data file, and the planner books whichever machine is free at the time the demo is seeded.
- A demo role's permissions are linked by a `write` function call outside the `noupdate` block of `role.xml`, not set on the role's record. Every upgrade links the permissions each role lists and unlinks none, so a database created before a permission was added gets it, and permissions given by hand stay.
- A scenario built through the business flow, such as a test request received, handed over and assigned, reaches an installed database through a migration that runs it in its own savepoint. A scenario the database refuses, because people changed the records it builds on, is logged and skipped, so it never stops the upgrade; on a fresh install the error stops the installation.
- Files stored in laboratory folders are generated in code, a PDF in Odoo's bundled Noto Sans and a PNG drawn with Pillow, a few kilobytes each, and are seeded only while the laboratory files bucket answers.
- The demo company has a fictitious tax code, address, telephone and `.example` e-mail, which quotations, invoices and reports print. Every demo person has a job title of their role.
- Vietnamese customers and contacts use Vietnamese. The browser tests sign in as An Phú (`portal.anphu`) and as the contacts of `demo.customer` and `demo.registered` and read English screens, so these stay in English.
- Every parameter a customer can order has a price, a turnaround on its ways and two authorized testers, and every subcontracted way in use has a cost.
- An upgrade gives an installed database the values the data files now hold only where a field is still empty or keeps the value the demo gave before. A record it adds may already exist there, made by hand: a seeding function looks for it by its natural key before creating it, and a data-file record with a unique key gets its XML id on the existing record in a `pre-migrate.py`, so loading the file does not create a second one.

## Laboratory catalog

Use 20 to 30 factual scope lines from VILAS 677 across Sinh and Hóa, a three-level sample-type example and at least one sample test outside the accreditation scope. Keep standard codes, analytes and LOQs; do not bundle VILAS 677's source PDF or its real contact details.

- A scope line keeps the method, analytes and materials of its VILAS 677 row, so a way of testing is accredited only on those materials. Two lines differ from their row: lead and cadmium by SMEWW 3113B and pH by TCVN 6492 also cover bottled water, the sample type of most demo flows.
- A way of testing a sample type uses the method the scope lists for that material: SMEWW methods for water, AOAC 999.11 and the H-coded methods for food. Its LOQ is the scope's; its LOD is one third of the LOQ, because the scope states none.
- Ways outside the scope are chlorpyrifos by EN 15662, in-house and subcontracted, pH of veterinary drugs by the Vietnamese Pharmacopoeia, and arsenic and lead by SMEWW 3120. Arsenic in domestic water is subcontracted by SMEWW 3120, so the domestic water heavy metals package, which follows QCVN 01-1:2024/BYT, can be ordered whole.
- A test outside the scope stays locked until a demo flow books or measures it, or the demo data has started its testing: the Lab Head unlocks it, with the customer's written agreement as the reason. The tests waiting to be booked stay locked, so the Lab Head has some to unlock.
- A subcontractor also tests with the methods of the default ways on water, so a test the customer accepted on a default way is outsourced without a revised quotation: lead by SMEWW 3113B and cadmium by SMEWW 3120 on bottled and domestic water, and coliforms and E. coli by TCVN 6187-1 on bottled, domestic and surface water. None is a default, so orders keep the in-house ways. No subcontractor tests lead by SMEWW 3113B on surface water, which keeps the test that waits for a revised quotation before it is outsourced.
- A regulation limit is the value its regulation prints. A limit that cannot be read from the regulation's text is not seeded. The result without a limit is arsenic on cabbage, on which QCVN 8-2:2011/BYT sets none.

Sample-type roots cover food, health supplements (TPBVSK), food additives, animal feed, water, cosmetics, food-contact packaging and veterinary drugs. These are sample types, not a separate product-group entity, and the model has no fixed tree depth. Bottled water is under Water › Drinking water. Testing fields use the VILAS names Sinh, Hóa and Dược; Dược and veterinary drugs have no scope line.

## Onboarding

The demo laboratory is a real one, VILAS 605, the food laboratory of C.P. Việt Nam: an administrator picks it by its accreditation number and collects its list from BoA, whose refresh updates the same organisation. Its list of accredited tests ships as `static/demo/vilas_605_scope.pdf`, BoA's PDF with the laboratory manager's name, telephone and email, its metadata, and its digital signatures with their signers' names, emails and certificates removed; uploaded as a run's scope file, it stages the same records without reaching BoA. The made-up organisations, numbered from VILAS 9901 under a turned-off source, keep the offline examples.

## Related documents

- [Module structure](module_structure.md)
- [Testing](testing.md)
- [Resolving an issue](../workflows/resolving-issue.md)
