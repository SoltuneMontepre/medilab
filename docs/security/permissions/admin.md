# Administrator

The administrator role is an exception to permission checks: it holds every permission on every record of every module, including those that come with new features. It is Odoo's default administrator; the Odoo user created with the database holds it.

The [global rules](../readme.md#global-rules) still hold for the administrator: a signed document cannot be edited, archived or deleted, signatures, results, people who have signed a document, test parameters, parameter and method pairs and subcontractors are never deleted, and audit entries are removed only by the cleanup job after the audit retention period.

## System

- Changes settings, including the urgency threshold, the due date safety margin and the reminder lead time, scheduled job schedules and the VNPT SmartCA configuration; every change is audited. Brevo is configured in the environment, not in the settings; see [Brevo](../../specs/brevo.md).
- Searches the audit trail, but cannot edit or remove an entry, and lists and downloads the archive files the cleanup job writes.
- Releases an editing lock that is stuck; this is audited.
- Runs a scheduled job by hand and retries a failed one.
- Turns digital signing on, refreshes the laboratory's certificate from VNPT SmartCA and receives its expiry and revocation alerts.
- Receives the expiry warnings of registrations, designations and eligibilities and sets how many days before their expiry they come.
- Cannot change a signed document.

## People and signing

- Sees the internal users that no person links to, and links each one to a person or archives it.
- Gives a person a role until a date, as a backup signer when no holder of an approval chain's top level is available; the role is removed when that date ends, and both changes are audited.

## Laboratory files

- Sees every computer signed in to the laboratory folders and revokes one; its person keeps their folders and other computers.
- Sees every laboratory folder with its members and sync rules, turns a folder off and on, changes its owner, who stays a member, and archives it with its retention date; an archived folder is only read, and its members can still be removed.
- Sees every laboratory file lock and releases one someone left, so others can save the file again; this is audited.
- Changes the retention period of archived folders and how long a laboratory file lock lasts in the settings.

## Onboarding

- Starts, cancels and reviews collection runs, and accepts, edits, rejects and reopens staged records.
- Refreshes the organisations of the sources by hand.
- Never sees the sources.

## Report templates

- Creates report templates for Vietnamese, English and bilingual reports, edits their draft version in the online editor, previews it with example data and makes it available once it holds every required binding; an available version never changes, and editing it starts a new draft version.
- Archives an available version, which new reports can no longer use; reports already using it keep it.
- Report templates and their DOCX files are opened with the template permissions, not with a membership of the Report Templates folder.

## Related documents

- [Security](../readme.md)
- [Laboratory administrator](../../functional/laboratory_module/features/admin.md)
- [E-commerce administrator](../../functional/ecommerce_module/features/admin.md)
- [Shared technical features](../../functional/shared.md)
