# Permissions

Stories: US-AD01 to US-AD13, US-AD15

## Goal

Departments, people, roles and permissions are records administrators maintain. This spec states how those records become Odoo groups and accesses, so that the API and the interface enforce every permission without code per feature, how the administrator holds every permission, and how a permission limited to the person's department is applied.

## Design

### Records and the Odoo objects they produce

| Record       | Odoo objects                                                                                   |
| ------------ | ---------------------------------------------------------------------------------------------- |
| `Permission` | One group and one access, created with the permission and deleted with it.                     |
| `Role`       | One group whose implied groups are the groups of the role's permissions.                       |
| `Person`     | The person's Odoo user holds the groups of the person's roles and of their direct permissions. |

A department is Odoo's `hr.department`, extended by the laboratory module. A person is the module's `medilab.person`, which delegates to an Odoo employee (`hr.employee`) with `_inherits`: the person's table holds their team, roles and direct permissions, and the employee their name, user, work contact and department. Roles and permissions are the module's own models.

A team is a department whose parent is its department, and its manager is the team lead. A team has no teams of its own, and a department that has teams cannot become a team. A person's team must be one of the teams of their department; moving the person to another department, also from Odoo's Employees app, leaves their team. Department choices on MediLab records offer departments only, and the team choice on a person offers the teams of their department only. Odoo's Departments screen lists departments and teams together; the Teams screen of the Employees app lists the teams only.

Odoo checks a user's groups transitively: a role group implies its permission groups, so a user holding the role group holds every access of those permissions. An access (Odoo's `ir.access`) gives its group one operation on a model, limited to the records of its domain; menus whose action model the user cannot read are hidden by Odoo. Generated groups have no privilege, so the user form shows them as independent extra rights, which matches permissions adding up.

### Permission

A permission is one action on one document type within one scope. Its code is derived from the three: the document type is the model name without `medilab.`, or, for an Odoo model, the name of its MediLab concept, such as `department` for `hr.department`. A MediLab model whose name an Odoo model's document type already has takes the prefix `lab_`, such as `lab_location` for `medilab.location`, because `location` is Inventory's stock locations. So a permission to edit people of the person's department is `person.edit.own_department`. No two permissions share the same document type, action and scope. The document type, action and scope cannot change once the permission exists; the name can.

| Action    | Operation of the access                                                 |
| --------- | ----------------------------------------------------------------------- |
| `read`    | `r`                                                                     |
| `create`  | `c`                                                                     |
| `edit`    | `u`                                                                     |
| `archive` | `u`; the shared mixin below limits it to the `active` field             |
| `delete`  | `d`                                                                     |
| `sign`    | none: the group alone marks who may sign; the signing feature checks it |
| `cancel` | none: on test requests only, the group marks who may cancel a request from its laboratory screen, as a last resort; cancelling from an order follows the order's rules |
| `invoice` | none: on orders only, the group marks who may create invoices from an order; the invoicing feature checks it |
| `deliver` | none: on test reports only, the group marks who records the delivery of an issued report, and without E-commerce starts it, and raises change requests on it; the delivery feature checks it |

| Scope            | Domain of the access                                                                        |
| ---------------- | ------------------------------------------------------------------------------------------- |
| `all`            | every record: `[(1, '=', 1)]`                                                               |
| `any_department` | records of any department: `[('department_id', '!=', False)]`                               |
| `own_department` | `[('department_id', 'in', user.employee_id.department_id.ids)]`                             |
| `own_team`       | `[('team_id', 'in', user.employee_id.person_team_id.ids)]`                                  |
| `own`            | `[('user_id', '=', user.id)]`                                                               |

The `any_department` scope holds every record that belongs to a department, without records that have none, such as tasks routed to commercial or accounting roles rather than to a department. It exists only for document types that have a `department_id` field.

The own scope holds the records whose `user_id` is the user, such as the orders a salesperson owns. It exists only for document types that have a `user_id` field; a module ships it for a document type when a role may be limited to its own records, and a module may widen its access, as the unclaimed order queue does.

The team scope goes through the person's team: `team_id` on the person, one of the teams of the person's department. Access domains are evaluated as the user from their employee, so the employee carries `person_team_id`, the team of its person, read with full rights. The own-team scope exists only for document types that have a `team_id` field, and works as the own-department scope does: a record without a team belongs to nobody's team, and a person without a team sees no record through it.

Odoo combines the accesses of the groups a user holds with "or": a person holding `person.read.all` and `person.read.own_department` reads every person. The own-department scope exists only for document types that have a `department_id` field; creating such a permission for another document type is refused. A record without a department belongs to nobody's department, so an own-department permission does not show it, and a person without a department sees no record through it.

The generated group and access carry external identifiers of the laboratory module that are not updated on upgrade:

| Object | External identifier                   | Name                 |
| ------ | ------------------------------------- | -------------------- |
| Group  | `sol_laboratory.group_permission_<code>`  | `Permission: <code>` |
| Access | `sol_laboratory.access_permission_<code>` | `Permission: <code>` |

The dots of the code become underscores in the identifier. Because the identifiers are stable, views refer to a permission's group as any other group: a field or button with `groups="sol_laboratory.group_permission_person_sign_all"` is removed from the view for everyone else.

Every feature declares the permissions of its document types in its module's `data/permission_data.xml`: `read`, `create`, `edit` and `delete` for every document type, `archive` for a type that can be archived, `sign` for a type that is signed, each with scope `all`, the same actions with scope `own_department` for a type that has a department, and with scope `own_team` for a type that has a team. A document type lists the actions it has permissions for in `_permission_actions`, and a test walks every model that inherits the shared mixin below and fails when one of those actions has no scope-`all` permission, so a feature cannot lock the administrator out of a new document type.

The permission catalogue belongs to the modules: users read permissions, rename them and give them to roles and people, but never create or delete them on the screen, so the permission document type has only the `read` and `edit` permissions. A permission a module no longer needs is deleted by that module, and its access and group go with it, unless another access still uses its group, in which case the refusal names that access.

Task types come with the modules in the same way: every internal user reads them, and only `edit` is a permission, for their route, role and default deadline. Tasks add two accesses that no permission carries: every internal user reads the tasks assigned to them and the open tasks of the queues they can claim from ([SH-10](../functional/shared.md#sh-10-tasks-and-to-do-list)). Claiming, starting and finishing their own tasks go through the task's buttons, which check the person and write with full rights.

Change requests have only the `read` and `sign` permissions, for the people who approve them. Whoever may edit a document type raises change requests on it: raising checks the `edit` permission on the document and creates the request with full rights. Nobody edits a test report, so whoever may deliver reports raises change requests on an issued one, with its `deliver` permission. Change requests add one access that no permission carries: every internal user reads the change requests they raised, to follow their status.

Subcontract dispatches add one access that no permission carries: every internal user reads the dispatches they carry as sample delivery staff. A subcontractor's people are portal users and hold no permission: the portal pages read the sent and received dispatches of their subcontractor with full rights, show the samples by lab code, sample type and parameter only, and enter the results of their outsourced tests. The report a subcontractor returned is read only with the dispatch `read` permission: neither the sample delivery staff carrying the dispatch nor a subcontractor's people read it.

Master data is read the same way: every internal user reads it, because test requests, samples and tasks show it to everyone who works for the laboratory. Its other actions are permissions, given to roles and people like any other. Test parameters, ways of testing and subcontractors have no `delete` permission, since they are archived, never deleted; a way of testing refuses deleting even with full rights, and only uninstalling the module removes it. The Ways of Testing list on the parameter form archives and restores a pair through its Active toggle. A subcontractor's Parameters tab adds and changes its ways of testing in a dialog that saves only the way, so the way's `create` and `edit` permissions are enough there, without the subcontractor's `edit`. Machine services, machines of testing methods, unavailable times of locations, sample types of ways of testing, regulation limits, testing method steps and accreditation scope lines have no `archive`, since they cannot be archived. A way of testing names the department that tests it in-house, or a subcontractor, and always one of the two, so its permissions also come with scope `own_department`, and so do those of its sample types, through the way's department; so do the permissions of locations, which can name the department that uses them. A subcontractor's name, tax ID, address, phone and email are held by its company contact, which only Odoo's contact managers may create or change; the subcontractor's `create` and `edit` permissions cover them, so they are written with full rights once the subcontractor's own permission is checked, and Odoo's rule that a record needs the same rights on the contact it delegates to does not apply to subcontractors. Linking a subcontractor to an existing contact needs the right to edit that contact. Customers work the same way: their `create` and `edit` permissions cover the customer's contact, its people and its logo.

Suppliers follow the same rule: a supplier's contact details are written with full rights once its own permission is checked. Stock items and suppliers have no `delete` permission, since they are archived, never deleted; Odoo's product managers cannot delete a stock item either. A stock item is an Odoo product, which Odoo lets only its product managers create or change. So an item and its template are created, changed and archived with full rights once the item's own permission is checked. Its minimum quantities, supplier items and use per test are written as the user, so their own permissions apply. Products that are not stock items, such as the ones E-commerce sells, keep Odoo's rights.

Purchase orders, receipts and lots are Odoo's records, which Odoo lets only its purchase and stock users change. Their document types are `purchase_order`, which is signed and has a department, so it also has the `sign` action and the own-department scope; `receipt`, on Odoo's pickings, whose generated accesses are narrowed to receipts because pickings also hold other operations; and `lot`, with `edit` only, because receipts create lots and every internal user reads them, as they read containers. Every internal user reads the lines, receipts and moves of the orders they can read, as the order's screen shows them, and the moves of a receipt follow the receipt. Odoo's lot form counts the orders and transfers of a lot; a count of documents the user cannot read is left out of it. Sending an order and validating a receipt make Odoo's receipts, moves, lots, containers and stock, so they run with full rights once the order's or the receipt's `edit` permission is checked. Administrators also hold Odoo's Inventory and Purchase manager groups, to configure warehouses and operation types, and every internal user holds Odoo's lots and storage locations groups, so receipts show each line's lot and the location it goes to.

The Odoo apps MediLab builds on ship groups of their own, such as the employee and calendar managers. MediLab users get access through permissions only; the apps' own groups are given to administrators through the administrator role. One access of an app stays for everyone: Odoo's `hr` app lets every internal user read every department, which its Directory needs. Odoo shows its Departments menu only to employee officers and department managers, listing the departments they manage; the department read permission shows the menu with every department. Creating, editing, archiving and deleting departments still take their permissions, also for a department's manager.

A permission is refused when its document type does not list its action in `_permission_actions`, when it is `archive` on a document type that cannot be archived, or when its document type does not inherit the shared mixin, since only the mixin tells editing from archiving.

### Role

A role holds permissions. Creating a role creates its group, `sol_laboratory.group_role_<code>`, named after the role and shown by the role's name in the reader's language; renaming the role renames the group; changing the role's permissions replaces the group's implied groups by the groups of those permissions; deleting the role deletes the group. A role code is lowercase letters, digits and underscores, starting with a letter, and cannot change once the role exists, because it names the role's group's external id; the name can change.

The **administrator** role ships with the module. Its group, `sol_laboratory.group_role_administrator`, implies Odoo's settings group and the manager group of Odoo's Employees app, so a person holding the role also configures Odoo and manages its employees. E-commerce adds Odoo's Billing group, which opens invoices, payments and reconciliation days. Every permission a module creates is added to the administrator role, so its group implies every permission group, including those of features added later. The role cannot be deleted or renamed, and no permission can be removed from it.

The administrator person delegates to the employee of Odoo's default administrator, the user created with the database: the employee Odoo's demo data gives that user, or otherwise one the module creates. They hold the administrator role, and they cannot be archived or deleted, lose the role or be given another user, also from Odoo's Employees app.

### Person

A person delegates to an Odoo employee, so the person form shows and writes the employee's fields. Their details are the employee's work contact, which Odoo's `hr` app keeps; their login is the employee's Odoo user. A person created for a user who already has an employee delegates to that employee. When a person is saved with a login and has no user yet, the Odoo user is created as an internal user and linked to the employee. A login belongs to one person, and the login of a person who signs in cannot be emptied; the person is archived instead. Passwords are set by Odoo administrators from the user form, which the person form opens.

Internal users are created only through people. A person creates their user and makes a linked user internal with full rights; creating an internal user, or making a portal user internal, with the caller's own rights is refused, also through RPC, from a group's users and from the groups a group implies, archived users included. Odoo's screens that would create one are hidden: New and Duplicate on the users screens, inviting users in the settings, and inviting or creating a user from an employee; an employee's invitation is also refused, because Odoo creates that user with full rights.

Administrators see the internal users that no person links to, archived people's users excepted, under Unlinked Users in the Employees app, to link each one to a person or archive it. Linking to a chosen person without a login gives them the user; linking without a person creates one from the user, which delegates to the user's employee when it has one. A user who has an employee is linked only that way, because an Odoo user has one employee per company.

An administrator can give a person a role until a date, such as a backup signer while no holder of an approval chain's top level is available. Each role until a date is a line on the person's Roles Until a Date page: a role the person does not hold yet and its last day, today or later in the laboratory's time zone. Adding the line adds the role to the person's roles; the hourly `role_grants.expire` job removes the line, and with it the role, once that last day has ended. Removing the line takes the role away, and taking the role away removes the line. The lines are written as the administrator, so giving a role until a date needs the same administrator rights as giving a role. The lines and the person's roles are audited, the lines in the person's history, so giving and removing the role are both in the audit trail.

The effective permissions of a person are those of their roles plus their direct permissions. Whenever a person is created, changes roles, direct permissions or user, or is deleted, including when an administrator changes or deletes their employee in Odoo's Employees app, the Odoo user's groups are set to the internal user group, the groups of the person's roles and the groups of their direct permissions. Only groups that belong to a role or a permission are added or removed; any other group of the user is left as it is. The synchronisation runs with full rights, because the authorisation that matters is the permission on the person record itself.

Only administrators grant access: the person's user, login, roles and direct permissions, and a role's permissions, are limited to the administrator group, so they are neither shown to nor writable by anyone else. Without this, a person allowed to edit people could move their user onto a person with stronger roles. Who holds a role or a permission is set from the person, and a role's permissions from the role; the reverse links on roles and permissions are read-only, because only the person and the role keep the users' groups in sync.

A person editor changes a person's details on the employee; Odoo's `hr` app writes the email and phone to the work contact, and the module writes the name, also when the employee is renamed in Odoo's Employees app. Linking an employee to another user or contact is limited to administrators, so a person editor cannot change the details of someone else's contact.

Archiving a person archives their Odoo user and employee, so they can no longer sign in and leave Odoo's Employees app; unarchiving the person restores both, and archiving the employee in Odoo's Employees app archives the person. Deleting a person keeps their employee; deleting an employee deletes its person first, which takes the permission to delete the person.

### Enforcement in the API

Accesses enforce `read`, `create` and `delete`, and their domain limits `create` to the person's department when that is the scope. `edit` and `archive` share Odoo's write operation, so the shared mixin `medilab.permission.mixin`, inherited by departments through their Odoo model, by people, by roles and permissions, by master data and by every document model of later features, splits them:

- Writing `active` needs the archive permission; writing any other field needs the edit permission.
- Each is checked against the records inside that action's scope, found from the permissions of the user's groups for the model and action, so a person with `edit` on every record and `archive` on their own department cannot archive another department's records, even though Odoo combines the two write accesses with "or".
- Without the archive permission, `active` is read-only for the user, which also keeps the interface from offering Archive. A user with `create` but without `archive` still creates records: the field keeps its default and is not written.
- The mixin offers `_has_permission(action)` and `_permission_domain(action)` to features with their own actions, such as signing.
- Permissions and roles inherit the mixin too, so their screens follow the same rules.

There is no administrator bypass in the mixin: the administrator holds every permission, and the restrictions, accesses without a group, hold for them. The signing feature (US-AD14) adds the rule that a signed document cannot be edited, archived or deleted to the same write and delete path, for everyone.

### Enforcement in the interface

| Element                         | Hidden by                                                                                     |
| ------------------------------- | --------------------------------------------------------------------------------------------- |
| Menu                            | Odoo hides a menu whose action opens a model the user cannot read.                            |
| Screen                          | The groups of its window action, counted as for a menu, also when it is opened by its address. |
| Record                          | The domains of the accesses: it is neither listed, found by search nor opened by its address. |
| Create, Delete buttons          | The view's root attributes, which Odoo sets from the accesses.                                |
| Edit                            | The same attribute, which the mixin also sets off when the edit permission is missing.        |
| Archive                         | The Archive action appears only while `active` is writable for the user.                      |
| Field, button, other view parts | `groups="sol_laboratory.group_permission_<code>"` on the view node.                               |

Odoo reads a window action with full rights when the interface loads it, from a menu, a button or the address, and uses its groups only to list it in the Action menu of a record. The laboratory module refuses loading a window action with groups to a user who holds none of them, counted as Odoo counts the groups of a menu: Technical Features count only in developer mode. Restoring breadcrumbs from an address goes through the same check, so a refused screen gives no name either. A button whose method returns the action gets it without the check; reloading that page checks it.

A screen whose menu has groups carries the same groups when someone can read its records without holding them, such as Invoices, Parameter Prices, the Audit Trail or Reports to Sign, so its address does not open a screen whose menu is hidden. A screen whose menus are archived, such as those of Inventory and Purchase, keeps opening from its address. Odoo's Settings screens for users, companies, apps, devices, sessions and IAP accounts carry the groups of their Settings menus. Email Templates stays open to every internal user, because Odoo's email composer opens it for them to manage their own templates.

Two menu-only work groups separate areas whose models every internal user or read-only role can read:

- `Laboratory work` (`sol_laboratory.group_laboratory_work`), implied by laboratory permissions (test requests, samples, results, test reports, catalog create/edit, dispatches, machine bookings and change-request approval) and by the administrator role, gates the Laboratory and Master Data apps and their screens.
- `Sales work` (`sol_commerce.group_sales_work`), implied by order create and edit permissions and by the administrator role, gates the Sales app, its screens and Sales Reports, while keeping read-only order links on invoices working for accountants.
- In the Reports app, Overview and the Finance section require `Laboratory work` or `Sales work`, so accountants keep finance reports under Accounting > Reporting without seeing the Reports app.

### Field access

This design uses the permissions an administrator assigns to a role or person; it has no separate administrator-managed rule per role and field. A field or view part with a permission group is shown only to a person who has that permission, directly or through a role. Editing a field also requires the applicable record-level `edit` permission and the record to be inside its scope. A permission group on a view controls that view element; it does not create a field-level API, export, report or e-mail restriction. Those paths continue to use the record-level permissions described above. A requirement to restrict a field across all those paths needs a separate design.

The permission groups below gate fields in the interface. Field names are the technical names used by the model. A field listed under multiple permissions is available to a person with any listed permission. Fields not listed here follow the record-level read and edit permissions; global rules and feature-specific restrictions still apply.

| Permission | Fields shown by the permission |
| ---------- | ------------------------------ |
| `customer.edit.all` | `citizen_id` |
| `expected_sampling.read.all` | `amount`, `container_type`, `expected_sample_count`, `expected_sampling`, `expected_sampling_ids`, `group_number`, `method_ids`, `preservation`, `unit_id` |
| `handover_record_sample.read.all` | `actual_count`, `condition`, `expected_count`, `extra_count`, `handover_line_ids`, `missing_count`, `packaging_type_id`, `record_id` |
| `laboratory_file_version.read.all` | `docx_version_id`, `preview_docx_version_id` |
| `laboratory_folder.create.all` | `laboratory_folder_count` |
| `laboratory_folder.edit.all` | `owner_id` |
| `person.read.all`, `person.read.own_department`, `person.read.own_team` | `name`, `team_person_ids`, `work_email`, `work_phone` |
| `report_template_version.read.all` | `made_available_at`, `number`, `preview_attachment_id`, `state`, `template_version_id`, `version_ids` |
| `sample_return.create.all` | `code`, `customer_sample_name`, `returnable`, `sample_ids`, `sample_type_id`, `status` |
| `sample_return.read.all` | `description`, `kind`, `return_ids`, `returned_at`, `returned_by_id`, `returned_to_name` |
| `signature.read.all` | `signature_ids` |
| `subcontract_dispatch.edit.all` | `report_file`, `report_filename` |
| `subcontract_dispatch.read.all` | `code`, `dispatch_ids`, `expected_date`, `sent_date`, `status`, `subcontractor_id` |
| `task.read.all` | `department_id` |
| `test_report_candidate.read.all` | `candidate_ids`, `create_date`, `create_uid`, `invalidated_reason`, `report_date`, `report_number`, `sha256`, `status`, `template_version_id` |
| `test_report_draft.read.all` | `create_date`, `create_uid`, `draft_ids`, `template_version_id` |
| `test_report.read.all` | `delivered_at`, `display_name`, `issued_at`, `language`, `report_ids`, `status`, `version` |
| `test_request.read.all` | `photo_ids` |
| `test_result.read.all` | `conclusion`, `entered_at`, `entered_by_id`, `is_reported`, `parameter_id`, `result_ids`, `sample_id`, `status`, `unit_id`, `value_display` |

The same permission may gate buttons or whole view sections as well as fields. This table lists only fields, not those other view elements. The customer of a sample remains hidden from testers as a fixed laboratory rule, regardless of their role permissions.

### Archiving and deleting

Departments and people follow [Archiving and deleting](../business/archiving-and-deleting.md); roles and permissions have no archive and are deleted once nothing refers to them. A role a person holds cannot be deleted, a department that people, teams or ways of testing name cannot be archived or deleted, a team that people belong to cannot be archived or deleted, and deleting a person removes them from their roles and takes the role and permission groups off their user.

Referring records are found with full rights, so records the user cannot see still block archiving or deleting. The refusal names only the records the user can read and gives the others as a count, so it reveals no hidden record.

A way of testing names the department that tests it in-house, or a subcontractor, and always one of the two, never both.

### Shipped, user and demo data

| Data                    | Records                                                       | Who creates it                                                                                                 |
| ----------------------- | ------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------- |
| Shipped with the module | Permissions, the administrator role, the administrator person | The module, on every install. Users choose among them and assign them; they cannot delete them on the screen.  |
| User data               | Departments, people, roles other than the administrator       | Administrators and the people they give the permissions to.                                                    |
| Demo data               | Departments, people with their users, roles, an internal user no person links to | Only the `sol_demo` module. It assigns shipped permissions to its roles and people and never creates a permission. |

### Lifecycle

Installing the module loads its permissions and generates their objects. Shipped permissions are loaded once and never overwritten by an upgrade, so a name an administrator changed stays; the generated objects stay as well, because their external identifiers are not updated. Uninstalling removes every record with an external identifier of the module: the accesses before the groups they refer to, then the groups.

### Document types of this feature

| Document type | Actions                             | Scopes              |
| ------------- | ----------------------------------- | ------------------- |
| Department    | read, create, edit, archive, delete | all                 |
| Person        | read, create, edit, archive, delete | all, own_department, own_team |
| Role          | read, create, edit, delete          | all                 |
| Permission    | read, edit                          | all                 |
| Role until a date | read, create, edit, delete      | all                 |

## Related documents

- [Security](../security/readme.md)
- [Administrator](../security/permissions/admin.md)
- [Laboratory administrator](../functional/laboratory_module/features/admin.md)
- [Archiving and deleting](../business/archiving-and-deleting.md)
- [Database diagram](../infrastructure/database/laboratory/laboratory.prisma)
- [Module structure](../conventions/module_structure.md)
- [Database conventions](../conventions/database.md)
