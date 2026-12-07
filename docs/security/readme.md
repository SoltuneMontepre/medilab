# Security

What each role may do. Roles and their permissions are defined by administrators (see [People and signing](../functional/laboratory_module/features/admin.md#4-people-and-signing-us-ad13-to-us-ad16)); these documents state the permissions each role is set up with.

## Global rules

Rules that hold for everyone, whatever their roles and permissions:

- A signed document cannot be edited, archived or deleted ([SH-07](../functional/shared.md#sh-07-signed-documents-are-locked)).
- Signatures are never changed once given; only their withdrawal is recorded, once.
- Signatures, results, people who have signed a document, test parameters, parameter and method pairs, subcontractors, stock items and suppliers are never deleted. Audit entries are never deleted by anyone; only the cleanup job removes them after the audit retention period.
- Permissions are enforced in the API and interface for actions and records; the interface hides fields and controls according to their permission groups. The field access design and its limits are in [Permissions](../specs/permissions.md#field-access).
- A page never shows text taken from its address, such as an error message in the URL; every message it shows comes from the system.

## Permissions

A permission is an action on a document type: read, create, edit, archive, delete, sign, invoice or deliver, on every record, only those of the person's department or only those of the person's team. A role is a set of permissions. A person holds roles and can be given extra permissions directly. The administrator role is the exception: it holds every permission.

Odoo enforces permissions: each permission becomes Odoo groups and accesses, so the API and the interface follow it. Only administrators assign roles and permissions. [Permissions](../specs/permissions.md) specifies the mechanism.

One document per role, in `permissions/<role>.md`.

- [Accountant](permissions/accountant.md): invoices, payments, reconciliation and finance reporting in the Accounting app
- [Administrator](permissions/admin.md): every permission, as Odoo's default administrator
- [Head of department](permissions/head-of-department.md): the testing work of their department
- [Lab head](permissions/lab-head.md): the parameters each person is authorized to test, and the head of department's permissions on every department, including approving its bookings and plan revisions

## Related documents

- [Permissions](../specs/permissions.md)
- [Approval and signing chain](../business/approval-and-signing-chain.md)
- [Laboratory overview](../functional/laboratory_module/overview.md)
