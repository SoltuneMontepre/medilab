# Database diagram

The physical ERD of the database design in the capstone report: one page in crow's foot notation, with one box per table and one line per foreign key. It draws the tables behind the entities of the [conceptual ERD](../erd-diagram/readme.md) of the Laboratory and E-commerce modules.

![Physical ERD](physical-erd.svg)

It has 76 tables and 179 lines. Measured on the drawn geometry, 309 pairs of lines cross, none within a crow's foot symbol, no two lines run side by side one track apart, no line passes through a box or bends more than twice, and 6 line names lie over something.

## Reading the diagram

- A box is a table: its name, without the `medilab_` prefix, then its key columns from [Tables](#tables). Other columns are left out.
- `PK` marks a primary key column, which is underlined, and `FK` a foreign key, followed by the table it points to. `UK` marks a unique column, and `UK1` the columns of a unique key of several columns, including those that are not keys on their own, such as `sequence`. `REF` marks a column that names a row of another table without a foreign key; see [References without a foreign key](#references-without-a-foreign-key).
- `?` after a column means it may be empty.
- A line is a foreign key between two drawn tables, from the table it points to, to the table that holds it. It is named after its column when the two tables are joined more than once or the table points to itself.
- The marks at each end say how many rows take part:

  | Mark                   | Meaning      | Where                                                                                                      |
  | ---------------------- | ------------ | ---------------------------------------------------------------------------------------------------------- |
  | two bars               | exactly one  | the referenced table, when the foreign key is required                                                     |
  | bar and circle         | zero or one  | the referenced table, when the foreign key may be empty; the holding table, when the foreign key is unique |
  | crow's foot and circle | zero or many | the holding table, otherwise                                                                               |

- A foreign key to a table that is not drawn has its row and no line.

## Tables drawn

- The table of each entity of the conceptual ERD. Entities that share a table are one box: `sale_order_line` holds OrderLine and OrderLineSelection, `account_move` holds Invoice and AdjustmentInvoice, and `res_partner` holds ContactPerson and the partner of each customer and subcontractor.
- The link tables of the many-to-many relationships between those tables.
- The tables a relationship of the conceptual ERD passes through: `report_template_version`, `hr_employee`, `hr_version`, `calendar_event`, `product_product`, `product_template`, `parameter_price`, `plan_revision_move` and `service_package_line`.
- `payment_request`, `request_party` and `order_sample`, which several of those tables point to.

Of an Odoo core table, such as `sale_order` or `res_partner`, the foreign keys drawn are those the MediLab modules add and those a relationship of the conceptual ERD passes through. `create_uid` and `write_uid`, which every table has, are left out. The other tables of the modules are not drawn.

## Sources

The keys are those of the Odoo models in `src/core/modules` and of the Odoo core models they extend, compared with the tables, foreign keys and unique indexes of a database installed from them. Where the [Prisma files](../../infrastructure/database) differ from the models, the models are drawn.

## Files

- [physical-erd.svg](physical-erd.svg) and [physical-erd.drawio](physical-erd.drawio): the diagram, written by [physical_erd.py](physical_erd.py).
- [layout.json](layout.json): the column and row of each table on the page.

## Drawing the diagram

Change a row of [Tables](#tables), then draw the diagram again:

```bash
uv run --no-project --with numpy python docs/reports/database-diagram/physical_erd.py --drawio <draw.io executable>
```

[physical_erd.py](physical_erd.py) reads the Tables table and layout.json, routes the lines with the router of the [conceptual ERD's script](../erd-diagram/erd_diagram.py), writes physical-erd.drawio and exports physical-erd.svg with draw.io desktop, whose executable on Windows is `C:\Program Files\draw.io\draw.io.exe`. It stops without writing when a key is not written as `MARK column → table` or layout.json does not hold exactly the tables, and prints the crossings, lines side by side, lines through a box, bends and names over something, measured on the geometry it draws.

A column is as wide as its widest box and a row as high as its highest one, with ten free tracks between them. After adding or removing a table, search new positions with `--relayout`; `--improve` refines the saved positions for `--rounds` rounds of `--minutes` minutes each. Both keep the tables of an area near each other.

## Tables

`Area` is the area of the conceptual ERD the table belongs to. Each key is its marks, its column, `?` when it may be empty and, for a foreign key, the table it points to.

| Table | Area | Keys |
| --- | --- | --- |
| test_parameter | Catalog | PK id; FK main_group_id → parameter_group; UK code |
| parameter_group | Catalog | PK id; FK parent_id? → parameter_group; UK code |
| sample_type | Catalog | PK id; FK parent_id? → sample_type; UK code |
| parameter_method | Catalog | PK id; FK parameter_id → test_parameter; FK method_id → testing_method; FK subcontractor_id? → subcontractor; FK department_id? → hr_department |
| testing_method | Catalog | PK id; FK field_id → testing_field; UK code |
| testing_method_step | Catalog | PK id; FK,UK1 method_id → testing_method; FK location_id? → location; UK1 sequence |
| sampling_requirement | Catalog | PK id; FK,UK1 method_id → testing_method; FK,UK1 sample_type_id → sample_type; FK unit_id → measurement_unit |
| testing_field | Catalog | PK id; UK code |
| measurement_unit | Catalog | PK id; FK category_id → unit_category; UK name |
| regulation | Catalog | PK id; UK code |
| regulation_limit | Catalog | PK id; FK,UK1 regulation_id → regulation; FK,UK1 parameter_id → test_parameter; FK,UK1 sample_type_id → sample_type; FK unit_id? → measurement_unit |
| accreditation_certificate | Catalog | PK id; UK code |
| accreditation_scope_line | Catalog | PK id; FK certificate_id → accreditation_certificate; FK method_id → testing_method |
| quality_registration | Catalog | PK id; UK code |
| hr_department | Resources | PK id |
| person | Resources | PK id; FK,UK employee_id → hr_employee; FK team_id? → hr_department; FK signature_attachment_id? → ir_attachment |
| machine | Resources | PK id; FK location_id? → location; FK result_file_format_id? → result_file_format; UK code |
| machine_service | Resources | PK id; FK machine_id → machine |
| location | Resources | PK id; FK parent_id? → location; FK department_id? → hr_department; FK image_attachment_id? → ir_attachment; UK code |
| subcontractor | Resources | PK id; FK,UK partner_id → res_partner; FK contact_person_id? → res_partner; UK code |
| machine_booking | Scheduling | PK id; FK machine_id? → machine; FK sample_test_id → sample_test; FK method_id? → testing_method; FK task_id? → task; FK department_id? → hr_department; FK person_id? → person; FK held_person_id? → person; FK,UK calendar_event_id? → calendar_event; FK booked_by_id? → person; FK requested_machine_id? → machine; FK preempted_by_id? → person; FK preempted_for_test_id? → sample_test |
| plan_revision | Scheduling | PK id; FK department_id → hr_department; FK urgent_booking_id? → machine_booking; FK urgent_machine_id? → machine; FK requested_by_id? → person |
| overtime | Scheduling | PK id; FK person_id → person; FK department_id? → hr_department |
| subcontract_dispatch | Scheduling | PK id; FK subcontractor_id → subcontractor; FK courier_id? → person; UK code |
| test_request | Testing | PK id; FK customer_id → customer; FK report_recipient_id? → res_partner; FK report_party_id? → request_party; UK code |
| handover_record | Testing | PK id; FK request_id → test_request; FK received_by_id → person; FK signature_attachment_id? → ir_attachment; FK staff_signature_attachment_id? → ir_attachment; FK signed_device_id? → laboratory_device; FK attachment_id? → ir_attachment; FK corrected_record_id? → handover_record; UK code |
| sample | Testing | PK id; FK request_id → test_request; FK sample_type_id → sample_type; FK regulation_id? → regulation; FK received_by_id? → person; FK packaging_type_id? → packaging_type; FK sampling_location_id? → location; FK recollection_requested_by_id? → person; FK disposed_by_id? → person; UK code |
| sample_test | Testing | PK id; FK sample_id → sample; FK parameter_id → test_parameter; FK parameter_method_id? → parameter_method; FK accepted_method_id? → parameter_method; FK cancelled_by_id? → person; FK marked_urgent_by_id? → person |
| sample_handover | Testing | PK id; FK,UK1 sample_id → sample; FK,UK1 department_id → hr_department; FK received_by_id? → person |
| test_result | Testing | PK id; FK sample_test_id → sample_test; FK parameter_method_id? → parameter_method; FK sample_type_id? → sample_type; FK regulation_id? → regulation; FK unit_id? → measurement_unit; FK limit_unit_id? → measurement_unit; FK entered_by_id → res_users; FK booking_id? → machine_booking; FK machine_id? → machine; FK,UK replaces_id? → test_result; FK created_by_device_id? → laboratory_device; FK source_version_id? → laboratory_file_version |
| sample_return | Testing | PK id; FK sample_id → sample; FK returned_by_id → person |
| test_report | Testing | PK id; FK,UK1 request_id → test_request; FK,UK replaces_id? → test_report; FK attachment_id? → ir_attachment; FK delivered_by_id? → person; FK template_version_id? → report_template_version; FK,UK draft_file_id? → laboratory_file; FK delivery_started_by_id? → person; UK code?; UK verification_token; UK1 version |
| report_template | Testing | PK id; FK,UK file_id? → laboratory_file |
| approval_chain | Approval | PK id; UK1 document_model; UK1 purpose |
| approval_level | Approval | PK id; FK chain_id → approval_chain; FK role_id → role |
| signature | Approval | PK id; FK level_id → approval_level; FK signer_id → person; FK signature_attachment_id? → ir_attachment; REF document_model; REF document_id |
| change_request | Approval | PK id; FK requested_by_id → person; FK report_change_request_id? → change_request; FK corrector_id? → person; UK code; REF document_model; REF document_id; REF new_document_id? |
| customer | Sales | PK id; FK,UK partner_id → res_partner; FK default_contact_id? → res_partner; FK duplicate_of_id? → customer; UK code |
| res_partner | Sales | PK id; FK parent_id? → res_partner |
| sale_order | Sales | PK id; FK user_id? → res_users; FK payment_request_id? → payment_request; FK customer_id? → res_partner; FK reordered_from_id? → sale_order; FK test_request_id? → test_request; FK priority_approved_by_id? → res_users; FK report_party_id? → request_party; FK invoice_party_id? → request_party; FK chosen_tax_id? → tax; FK order_tax_id? → tax |
| sale_order_line | Sales | PK id; FK product_id? → product_product; FK order_id → sale_order; FK linked_line_id? → sale_order_line; FK sample_id? → order_sample; FK sample_type_id? → sample_type; FK parameter_method_id? → parameter_method |
| quotation | Sales | PK id; FK,UK1 order_id → sale_order; FK,UK replaces_id? → quotation; FK advance_invoice_id? → account_move; FK attachment_id → ir_attachment; UK code; UK1 revision |
| service_package | Sales | PK id; FK currency_id → res_currency; FK regulation_id → regulation; FK tax_id → tax; UK code |
| order_template | Sales | PK id; FK customer_id → customer; FK source_order_id → sale_order |
| order_template_line | Sales | PK id; FK template_id → order_template; FK product_id → product_template |
| cancellation_request | Sales | PK id; FK order_id → sale_order; FK requested_by_id → res_users; FK decided_by_id? → res_users |
| support_request | Sales | PK id; FK customer_id → customer; FK order_id? → sale_order; FK opened_by_id → res_users; FK handled_by_id? → res_users; UK code |
| rating_rating | Sales | PK id; FK order_id? → sale_order; REF res_model?; REF res_id |
| account_move | Finance | PK id; FK reversed_entry_id? → account_move; FK order_id? → sale_order; FK payment_request_id? → payment_request; FK adjusted_invoice_id? → account_move; FK invoice_party_id? → request_party |
| account_payment | Finance | PK id; FK payment_request_id? → payment_request; FK reviewed_by_id? → res_users |
| tax | Finance | PK id; UK code |
| test_parameter_group_rel | Catalog | PK,FK group_id → parameter_group; PK,FK parameter_id → test_parameter |
| parameter_method_sample_type | Catalog | PK id; FK parameter_id → test_parameter; FK,UK1 parameter_method_id → parameter_method; FK,UK1 sample_type_id → sample_type; FK unit_id → measurement_unit; FK department_id? → hr_department |
| accreditation_scope_line_parameter_rel | Catalog | PK,FK line_id → accreditation_scope_line; PK,FK parameter_id → test_parameter |
| accreditation_scope_line_sample_type_rel | Catalog | PK,FK line_id → accreditation_scope_line; PK,FK sample_type_id → sample_type |
| regulation_sample_type_rel | Catalog | PK,FK regulation_id → regulation; PK,FK sample_type_id → sample_type |
| handover_record_sample | Testing | PK id; FK,UK1 record_id → handover_record; FK,UK1 sample_id → sample; FK packaging_type_id? → packaging_type |
| parameter_authorization | Resources | PK id; FK,UK1 person_id → person; FK,UK1 parameter_id → test_parameter |
| machine_method | Resources | PK id; FK,UK1 machine_id → machine; FK,UK1 method_id → testing_method |
| subcontract_dispatch_test_rel | Scheduling | PK,FK sample_test_id → sample_test; PK,FK dispatch_id → subcontract_dispatch |
| account_move__account_payment | Finance | PK,FK invoice_id → account_move; PK,FK payment_id → account_payment |
| quality_registration_parameter_method_rel | Catalog | PK,FK registration_id → quality_registration; PK,FK parameter_method_id → parameter_method |
| test_parameter_sample_type_rel | Catalog | PK,FK parameter_id → test_parameter; PK,FK sample_type_id → sample_type |
| service_package_sample_type_rel | Sales | PK,FK package_id → service_package; PK,FK sample_type_id → sample_type |
| report_template_version | Testing | PK id; FK,UK1 template_id → report_template; FK docx_version_id? → laboratory_file_version; FK preview_attachment_id? → ir_attachment; FK preview_docx_version_id? → laboratory_file_version; UK1 number |
| hr_employee | Resources | PK id; FK current_version_id? → hr_version; FK user_id? → res_users |
| hr_version | Resources | PK id; FK department_id? → hr_department |
| calendar_event | Scheduling | PK id; FK medilab_task_id? → task; FK location_id? → location; FK machine_booking_id? → machine_booking; FK step_id? → testing_method_step |
| product_product | Sales | PK id; FK product_tmpl_id → product_template; FK,UK chemical_id? → chemical; UK default_code? |
| product_template | Sales | PK id; FK,UK parameter_id? → test_parameter; FK,UK service_package_id? → service_package |
| parameter_price | Catalog | PK id; FK currency_id → res_currency; FK,UK parameter_id → test_parameter; FK tax_id → tax |
| plan_revision_move | Scheduling | PK id; FK,UK1 revision_id → plan_revision; FK,UK1 booking_id → machine_booking; FK department_id → hr_department; FK machine_id? → machine; FK previous_machine_id? → machine; FK approved_by_id? → person |
| service_package_line | Sales | PK id; FK,UK1 package_id → service_package; FK,UK1 parameter_id → test_parameter |
| payment_request | Finance | PK id; FK order_id → sale_order; FK,UK1 quotation_id → quotation; UK1 kind |
| request_party | Sales | PK id |
| order_sample | Sales | PK id; FK order_id → sale_order; FK sample_type_id → sample_type; FK regulation_id? → regulation |

## Unique keys not marked

These unique keys hold only on some rows, so the diagram does not mark them. Some tables have no other unique key, which does not mean that their rows are never unique.

| Table | Unique key | On the rows where |
| --- | --- | --- |
| parameter_method | (parameter_id, method_id, COALESCE(subcontractor_id, 0)) | active |
| parameter_method_sample_type | (parameter_id, sample_type_id) | is_default |
| approval_level | (chain_id, sequence) | active |
| test_result | (sample_test_id) | is_reported AND NOT is_replaced |
| test_result | (created_by_device_id, idempotency_key) | idempotency_key IS NOT NULL |
| report_template_version | (template_id) | state = 'draft' |
| cancellation_request | (order_id) | status = 'requested' |
| rating_rating | (res_id) | res_model = 'sale.order' AND consumed |

`machine_booking`, `overtime` and `calendar_event` also have exclusion constraints, which keep two rows of the same machine, person or location from overlapping in time. They are not drawn either.

## References without a foreign key

These columns name a row of another table by its model and its id, so the database holds no foreign key and the diagram draws no line.

| Table | Columns | Points to |
| --- | --- | --- |
| signature | document_model, document_id | The signed document: `test_result`, `test_report`, `change_request` or `sale_order`. A quotation is signed as its `sale_order` |
| change_request | document_model, document_id, new_document_id | The changed document and the one that replaces it: `test_result`, `test_report` or `sale_order`. A quotation is changed as its `sale_order` |
| rating_rating | res_model, res_id | The rated `sale_order`, which `order_id` also holds as a foreign key |

The salesperson of an order is `sale_order.user_id`, a foreign key to `res_users`, which is not drawn. That user is the one of a person's employee, `hr_employee.user_id`.

## Related documents

- [Reports](../readme.md)
- [Conceptual ERD](../erd-diagram/readme.md)
- [Prisma files](../../infrastructure/database)
- [Class diagrams](../class-diagram/readme.md)
