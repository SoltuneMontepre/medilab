# Database diagrams

The physical ERDs of Section IV.2 Database Design in the capstone report, in crow's foot notation. They are drawn from the Prisma files in [infrastructure/database](../../infrastructure/database) of the Laboratory, E-commerce and Onboarding modules, split into figures of 7 to 16 tables, so each is readable on one page. The [logical ERD overview](#logical-erd-overview) draws the entities of the conceptual ERD with the key columns of their tables, on one page.

## Reading a diagram

- A box is a table: its name, then its primary key, then its foreign keys and unique columns. Other columns are left out; Section 2.5 Table Descriptions of the report lists them.
- `PK` marks a primary key column, which is underlined, `FK` a foreign key and `UK` a unique column.
- A line joins the table a foreign key points to with the table that holds it. Its name is written next to it when two tables are joined more than once or a table points to itself.
- The marks at each end say how many rows take part:

  | Mark                   | Meaning      | Where                                                                                                      |
  | ---------------------- | ------------ | ---------------------------------------------------------------------------------------------------------- |
  | two bars               | exactly one  | the referenced table, when the foreign key is required                                                     |
  | bar and circle         | zero or one  | the referenced table, when the foreign key may be empty; the holding table, when the foreign key is unique |
  | crow's foot and circle | zero or many | the holding table, otherwise                                                                               |

- `→ table` after a foreign key names a table drawn in another figure.

Every table of the three modules is in exactly one figure. The tables of the inventory module are not drawn, as Section 2.5 does not describe them.

## Files

- [final](final): the picture of each diagram, named with its figure number in the report.
- [build.mjs](build.mjs): the figures with their tables, and the script that lays them out and writes the pictures.
- [schema.mjs](schema.mjs): reads the tables, keys and foreign keys from the Prisma files. Run on its own, it lists each table with its counts of columns, keys and foreign keys.
- [overview.svg](overview.svg) and [overview.drawio](overview.drawio): the logical ERD overview, written by [overview.py](overview.py); see [Drawing the overview](#drawing-the-overview).

## Changing a diagram

Change the Prisma files, or a figure's tables in `FIGURES` of `build.mjs`, then write the pictures from this folder:

```bash
node build.mjs
```

Give a figure number, such as `node build.mjs 4.2.1c`, to write only that picture. The build stops when a table is in two figures, in none, or no longer in the Prisma files.

It lays out each figure with the ELK layout library, top to bottom, tries several placements and row widths, and keeps the one that prints largest on a report page. It needs Node.js, npm, which fetches the ELK layout library on the first run, and Chrome or Edge, whose path `BROWSER` can give.

## Section 2.1 Laboratory core and testing operations

### Figure 4.2.1a Test catalog, parameters, sample types, units and methods

![Figure 4.2.1a Test catalog, parameters, sample types, units and methods](<final/Figure 4.2.1a Test catalog, parameters, sample types, units and methods.png>)

### Figure 4.2.1b Regulations, accreditation, equipment and locations

![Figure 4.2.1b Regulations, accreditation, equipment and locations](<final/Figure 4.2.1b Regulations, accreditation, equipment and locations.png>)

### Figure 4.2.1c Test requests, samples and chain of custody

![Figure 4.2.1c Test requests, samples and chain of custody](<final/Figure 4.2.1c Test requests, samples and chain of custody.png>)

### Figure 4.2.1d Testing tasks, machine scheduling and outsourcing

![Figure 4.2.1d Testing tasks, machine scheduling and outsourcing](<final/Figure 4.2.1d Testing tasks, machine scheduling and outsourcing.png>)

### Figure 4.2.1e Results, test reports, change requests and signing

![Figure 4.2.1e Results, test reports, change requests and signing](<final/Figure 4.2.1e Results, test reports, change requests and signing.png>)

## Section 2.2 Laboratory platform, RBAC and file sync

### Figure 4.2.2a Users, roles and permissions, audit trail and document locks

![Figure 4.2.2a Users, roles and permissions, audit trail and document locks](<final/Figure 4.2.2a Users, roles and permissions, audit trail and document locks.png>)

### Figure 4.2.2b Notifications, push delivery and scheduled jobs

![Figure 4.2.2b Notifications, push delivery and scheduled jobs](<final/Figure 4.2.2b Notifications, push delivery and scheduled jobs.png>)

### Figure 4.2.2c Laboratory file synchronization

![Figure 4.2.2c Laboratory file synchronization](<final/Figure 4.2.2c Laboratory file synchronization.png>)

## Section 2.3 E-commerce, invoicing and payments

### Figure 4.2.3a Orders, quotations, invoicing and payments

![Figure 4.2.3a Orders, quotations, invoicing and payments](<final/Figure 4.2.3a Orders, quotations, invoicing and payments.png>)

### Figure 4.2.3b Catalog, pricing, taxes and customer support

![Figure 4.2.3b Catalog, pricing, taxes and customer support](<final/Figure 4.2.3b Catalog, pricing, taxes and customer support.png>)

## Section 2.4 Onboarding crawler and staged records

### Figure 4.2.4 Onboarding crawler and staged records

![Figure 4.2.4 Onboarding crawler and staged records](<final/Figure 4.2.4 Onboarding crawler and staged records.png>)

## Logical ERD overview

[overview.svg](overview.svg): the 53 entities and the 95 lines of the [conceptual ERD overview](../erd-diagram/readme.md#overview), each entity at its place in that overview and with the key columns of the table that holds it. Measured on the drawn geometry, 30 pairs of lines cross, none within a crow's foot symbol, no two lines run side by side one track apart, no line passes through a box or bends more than twice, and 2 verbs lie over another line.

![Logical ERD overview](overview.svg)

### Reading the overview

- A box is an entity of the conceptual ERD: its English name, its Vietnamese name, then the table that holds it, without the `medilab_` prefix. When the entity is only some rows of a table, which rows follows in brackets.
- Below the rule are the key columns of that table, from [Keys](#keys). `PK` marks the primary key, which is underlined, and `FK` a foreign key, followed by the table it points to. `UK` marks a unique column. `UK1` marks the columns of a unique key of several columns, including those that are not keys on their own, such as `sequence`. Other columns are left out.
- A line is a relationship of the conceptual ERD, drawn and read as in its [Reading the diagrams](../erd-diagram/readme.md#reading-the-diagrams): its verb, its crow's foot symbols, and the dashed copies of Signature and ChangeRequest, which show their names only. A line is not a foreign key. A foreign key has a line only where the conceptual ERD draws that relationship, and [Lines without a foreign key](#lines-without-a-foreign-key) lists the lines that no key column of their two boxes holds.
- Each entity stands in its column and row of the conceptual overview, saved in [layout.json](../erd-diagram/layout.json). A column is as wide as its widest box and a row as high as its highest box, with the same ten free tracks between them as in the conceptual overview. A box is centred in its column and stands at the top of its row. The lines are routed by the rules of the conceptual overview.

### Sources

The keys are those of the Odoo models in `src/core/modules` and of the Odoo core models they extend. Where the [Prisma files](../../infrastructure/database) differ from the models, the models are drawn. Of an Odoo core table, only the columns the Prisma files describe are drawn; `create_uid` and `write_uid`, which every table has, are left out.

### Drawing the overview

Change a row of [Keys](#keys), or the tables or positions of the [conceptual ERD](../erd-diagram/readme.md), then draw the overview again:

```bash
uv run --no-project --with numpy python docs/reports/database-diagram/overview.py --drawio <draw.io executable>
```

[overview.py](overview.py) reads the Entities and Relationships tables of the conceptual ERD, its overview positions in layout.json and the Keys table below. It writes [overview.drawio](overview.drawio) and exports overview.svg with draw.io desktop, whose executable on Windows is `C:\Program Files\draw.io\draw.io.exe`. It stops without writing when an entity has no row in Keys or a key is not written as `MARK column → table`, and prints the crossings, lines side by side, lines through a box, bends and verbs over something, measured on the geometry it draws.

### Keys

`Rows` says which rows of a table are the entity, when they are not all of it. Each key is its marks, its column and, for a foreign key, the table it points to.

| Entity | Table | Rows | Keys |
| --- | --- | --- | --- |
| TestParameter | test_parameter | | PK id; FK main_group_id → parameter_group; UK code |
| ParameterGroup | parameter_group | | PK id; FK parent_id → parameter_group; UK code |
| SampleType | sample_type | | PK id; FK parent_id → sample_type; UK code |
| ParameterMethod | parameter_method | | PK id; FK parameter_id → test_parameter; FK method_id → testing_method; FK subcontractor_id → subcontractor; FK department_id → hr_department |
| TestingMethod | testing_method | | PK id; FK field_id → testing_field; UK code |
| TestingMethodStep | testing_method_step | | PK id; FK,UK1 method_id → testing_method; FK location_id → location; UK1 sequence |
| SamplingRequirement | sampling_requirement | | PK id; FK,UK1 method_id → testing_method; FK,UK1 sample_type_id → sample_type; FK unit_id → measurement_unit |
| TestingField | testing_field | | PK id; UK code |
| MeasurementUnit | measurement_unit | | PK id; FK category_id → unit_category; UK name |
| Regulation | regulation | | PK id; UK code |
| RegulationLimit | regulation_limit | | PK id; FK,UK1 regulation_id → regulation; FK,UK1 parameter_id → test_parameter; FK,UK1 sample_type_id → sample_type; FK unit_id → measurement_unit |
| AccreditationCertificate | accreditation_certificate | | PK id; UK code |
| AccreditationScopeLine | accreditation_scope_line | | PK id; FK certificate_id → accreditation_certificate; FK method_id → testing_method |
| QualityRegistration | quality_registration | | PK id; UK code |
| Department | hr_department | | PK id; FK parent_id → hr_department; FK manager_id → hr_employee |
| Person | person | | PK id; FK,UK employee_id → hr_employee; FK team_id → hr_department; FK signature_attachment_id → ir_attachment |
| Machine | machine | | PK id; FK location_id → location; FK result_file_format_id → result_file_format; UK code |
| MachineService | machine_service | | PK id; FK machine_id → machine |
| Location | location | | PK id; FK parent_id → location; FK department_id → hr_department; FK image_attachment_id → ir_attachment; UK code |
| Subcontractor | subcontractor | | PK id; FK,UK partner_id → res_partner; FK contact_person_id → res_partner; UK code |
| MachineBooking | machine_booking | | PK id; FK sample_test_id → sample_test; FK method_id → testing_method; FK machine_id → machine; FK requested_machine_id → machine; FK task_id → task; FK department_id → hr_department; FK person_id → person; FK held_person_id → person; FK booked_by_id → person; FK preempted_by_id → person; FK preempted_for_test_id → sample_test; FK,UK calendar_event_id → calendar_event |
| PlanRevision | plan_revision | | PK id; FK department_id → hr_department; FK urgent_booking_id → machine_booking; FK urgent_machine_id → machine; FK requested_by_id → person |
| OverTime | overtime | | PK id; FK person_id → person; FK department_id → hr_department |
| SubcontractDispatch | subcontract_dispatch | | PK id; FK subcontractor_id → subcontractor; FK courier_id → person; UK code |
| TestRequest | test_request | | PK id; FK customer_id → customer; FK report_recipient_id → res_partner; FK report_party_id → request_party; UK code |
| SampleCollection | handover_record | | PK id; FK request_id → test_request; FK received_by_id → person; FK signed_device_id → laboratory_device; FK corrected_record_id → handover_record; FK signature_attachment_id → ir_attachment; FK staff_signature_attachment_id → ir_attachment; FK attachment_id → ir_attachment; UK code |
| Sample | sample | | PK id; FK request_id → test_request; FK sample_type_id → sample_type; FK regulation_id → regulation; FK sampling_location_id → location; FK packaging_type_id → packaging_type; FK received_by_id → person; FK recollection_requested_by_id → person; FK disposed_by_id → person; UK code |
| SampleTest | sample_test | | PK id; FK sample_id → sample; FK parameter_id → test_parameter; FK parameter_method_id → parameter_method; FK accepted_method_id → parameter_method; FK cancelled_by_id → person; FK marked_urgent_by_id → person |
| SampleHandover | sample_handover | | PK id; FK,UK1 sample_id → sample; FK,UK1 department_id → hr_department; FK received_by_id → person |
| TestResult | test_result | | PK id; FK sample_test_id → sample_test; FK entered_by_id → res_users; FK booking_id → machine_booking; FK machine_id → machine; FK parameter_method_id → parameter_method; FK sample_type_id → sample_type; FK regulation_id → regulation; FK unit_id → measurement_unit; FK limit_unit_id → measurement_unit; FK,UK replaces_id → test_result; FK created_by_device_id → laboratory_device; FK source_version_id → laboratory_file_version |
| SampleReturn | sample_return | | PK id; FK sample_id → sample; FK returned_by_id → person |
| TestReport | test_report | | PK id; FK,UK1 request_id → test_request; FK,UK replaces_id → test_report; FK template_version_id → report_template_version; FK,UK draft_file_id → laboratory_file; FK delivered_by_id → person; FK delivery_started_by_id → person; FK attachment_id → ir_attachment; UK1 version; UK code; UK verification_token |
| ReportTemplate | report_template | | PK id; FK,UK file_id → laboratory_file |
| ApprovalChain | approval_chain | | PK id; UK1 document_model; UK1 purpose |
| ApprovalLevel | approval_level | | PK id; FK chain_id → approval_chain; FK role_id → role |
| Signature | signature | | PK id; FK level_id → approval_level; FK signer_id → person; FK signature_attachment_id → ir_attachment |
| ChangeRequest | change_request | | PK id; FK requested_by_id → person; FK report_change_request_id → change_request; UK code |
| Customer | customer | | PK id; FK,UK partner_id → res_partner; FK default_contact_id → res_partner; FK duplicate_of_id → customer; UK code |
| ContactPerson | res_partner | contacts | PK id; FK parent_id → res_partner |
| SaleOrder | sale_order | | PK id; FK customer_id → res_partner; FK partner_id → res_partner; FK user_id → res_users; FK test_request_id → test_request; FK reordered_from_id → sale_order; FK report_party_id → request_party; FK invoice_party_id → request_party; FK payment_request_id → payment_request; FK priority_approved_by_id → res_users; FK chosen_tax_id → tax; FK order_tax_id → tax |
| OrderLine | sale_order_line | linked_line_id empty | PK id; FK order_id → sale_order; FK product_id → product_product; FK sample_id → order_sample; FK sample_type_id → sample_type |
| OrderLineSelection | sale_order_line | parameter lines | PK id; FK linked_line_id → sale_order_line; FK product_id → product_product; FK parameter_method_id → parameter_method |
| Quotation | quotation | | PK id; FK,UK1 order_id → sale_order; FK advance_invoice_id → account_move; FK,UK replaces_id → quotation; FK attachment_id → ir_attachment; UK1 revision; UK code |
| ServicePackage | service_package | | PK id; FK regulation_id → regulation; FK tax_id → tax; FK currency_id → res_currency; UK code |
| OrderTemplate | order_template | | PK id; FK customer_id → customer; FK source_order_id → sale_order |
| OrderTemplateLine | order_template_line | | PK id; FK template_id → order_template; FK product_id → product_template |
| CancellationRequest | cancellation_request | | PK id; FK order_id → sale_order; FK requested_by_id → res_users; FK decided_by_id → res_users |
| SupportRequest | support_request | | PK id; FK customer_id → customer; FK order_id → sale_order; FK opened_by_id → res_users; FK handled_by_id → res_users; UK code |
| Feedback | rating_rating | res_model sale.order | PK id; FK order_id → sale_order; FK partner_id → res_partner; FK rated_partner_id → res_partner |
| Invoice | account_move | invoice_kind advance, final | PK id; FK order_id → sale_order; FK partner_id → res_partner; FK payment_request_id → payment_request; FK invoice_party_id → request_party |
| AdjustmentInvoice | account_move | invoice_kind adjustment | PK id; FK reversed_entry_id → account_move; FK adjusted_invoice_id → account_move |
| Payment | account_payment | | PK id; FK payment_request_id → payment_request; FK partner_id → res_partner; FK reviewed_by_id → res_users; FK payment_transaction_id → payment_transaction |
| Tax | tax | | PK id; UK code |

### Unique keys not drawn

These unique keys hold only on some rows, so the overview does not mark them. Some entities have no other unique key, which does not mean that their rows are never unique.

| Entity | Table | Unique key | On the rows where |
| --- | --- | --- | --- |
| ParameterMethod | parameter_method | (parameter_id, method_id, COALESCE(subcontractor_id, 0)) | active |
| ApprovalLevel | approval_level | (chain_id, sequence) | active |
| TestResult | test_result | (sample_test_id) | is_reported AND NOT is_replaced |
| TestResult | test_result | (created_by_device_id, idempotency_key) | idempotency_key IS NOT NULL |
| Feedback | rating_rating | (res_id) | res_model = 'sale.order' AND consumed |
| Invoice | account_move | (name, journal_id) | state = 'posted' AND name != '/' |

The Prisma files also mark `sale_order.name`, `account_payment.name` and `account_payment.payment_transaction_id` as unique, and one open cancellation request per order. The models have no such constraint, so they are not drawn.

### Lines without a foreign key

No key column of their two boxes holds these lines of the conceptual ERD as the conceptual ERD means them. The numbers are rows of its [Relationships](../erd-diagram/readme.md#relationships).

| # | Line | Held by |
| --- | --- | --- |
| 2 | TestParameter belongs to ParameterGroup | Link table `test_parameter_group_rel` |
| 7 | ParameterMethod explicitly applies to SampleType | Link table `parameter_method_sample_type`, with the unit, the department and the default way |
| 12 | AccreditationScopeLine covers TestParameter | Link table `accreditation_scope_line_parameter_rel` |
| 13 | AccreditationScopeLine covers SampleType | Link table `accreditation_scope_line_sample_type_rel` |
| 14 | Regulation applies to SampleType | Link table `regulation_sample_type_rel` |
| 19 | SampleCollection records actual samples of Sample | Link table `handover_record_sample` |
| 27 | ReportTemplate prepares TestReport | `test_report.template_version_id` → `report_template_version.template_id` |
| 28 | Department contains Person | The department of the person's employee, kept by Odoo on `hr_version`; `person.team_id` is their team |
| 29 | Person authorized by lab head for TestParameter | Link table `parameter_authorization` |
| 33 | Machine has duration and capacity for TestingMethod | Link table `machine_method` |
| 34 | MachineBooking reserves step intervals Location | `calendar_event` rows with `machine_booking_id`, `location_id` and `step_id` |
| 36 | PlanRevision moves MachineBooking | Link table `plan_revision_move` |
| 37 | PlanRevision approved by head of Department | `plan_revision_move.department_id`, one per move; `plan_revision.department_id` is the department whose plan was recalculated |
| 38 | SubcontractDispatch sends SampleTest | Link table `subcontract_dispatch_test_rel` |
| 43, 44 | Customer and Subcontractor have ContactPerson | `res_partner.parent_id` → the `res_partner` of the customer or subcontractor, their `partner_id` |
| 45 | Customer places SaleOrder | `sale_order.customer_id` → the customer's `res_partner`, its `partner_id` |
| 48 | OrderLineSelection of TestParameter | `sale_order_line.product_id` → `product_product` → `product_template.parameter_id` |
| 51 | OrderLine buys whole ServicePackage | `sale_order_line.product_id` → `product_product` → `product_template.service_package_id` |
| 52 | ServicePackage contains TestParameter | Link table `service_package_line` |
| 61 to 64 | TestResult, TestReport, Quotation and ChangeRequest are signed through Signature | `signature.document_model` and `document_id`, which name the document without a foreign key. A quotation is signed as its `sale.order` |
| 65 to 68 | TestResult, TestReport, Quotation and SaleOrder are changed through ChangeRequest | `change_request.document_model` and `document_id`, likewise. A quotation is changed as its `sale.order` |
| 73 | Invoice is paid by Payment | Link table `account_move__account_payment`: one payment can pay several invoices |
| 74 | Tax applies to TestParameter | `parameter_price.tax_id` on the price of the parameter, `parameter_price.parameter_id` |
| 79 | QualityRegistration covers ParameterMethod | Link table `quality_registration_parameter_method_rel` |
| 82 | Person is salesperson of SaleOrder | `sale_order.user_id` → `res_users`, the user of the person's `hr_employee` |
| 86, 87 | OrderTemplateLine for TestParameter and ServicePackage | `order_template_line.product_id` → `product_template.parameter_id` or `service_package_id` |

## Related documents

- [Reports](../readme.md)
- [Prisma files](../../infrastructure/database)
- [Conceptual ERD](../erd-diagram/readme.md)
- [Class diagrams](../class-diagram/readme.md)
